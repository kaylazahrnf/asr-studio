"""
run_benchmark.py — Benchmark ASR (Whisper) terhadap transkrip acuan manual.

Menjalankan beberapa model pada sekumpulan audio, lalu membandingkan hasilnya
dengan transkrip acuan (ground truth). Logika transkripsi, normalisasi, dan
metrik berasal dari asr_core.py di folder utama, yaitu kode yang sama dengan
yang dipakai aplikasi.

Kemampuan utama:
  * Resume: setiap hasil (file x model x mode) disimpan ke cache, jadi run yang
    terputus bisa dilanjutkan dengan perintah yang sama.
  * WER makro (rata-rata antar file) dan mikro (level korpus) dilaporkan terpisah.
  * Paired bootstrap untuk selisih WER antar model dan efek initial prompt.
  * RTF, dialect recall, confusion pairs, dan deteksi halusinasi.
  * Error per file ditangkap; satu file rusak tidak membatalkan run.

Contoh (dari folder utama repositori):
    python benchmark/run_benchmark.py --audio-dir audio --gt-dir ground_truth \\
        --metadata metadata.csv --dry-run

Panduan lengkap, termasuk untuk Google Colab: benchmark/README.md
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# asr_core.py berada di folder utama repositori (satu tingkat di atas file ini).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import asr_core as core
except ImportError:  # pragma: no cover
    print("ERROR: asr_core.py tidak ditemukan. Jalankan skrip ini dari dalam "
          "repositori yang lengkap (asr_core.py ada di folder utama).")
    sys.exit(1)

try:
    import pandas as pd
except ImportError:
    print("Install pandas dulu: pip install pandas")
    sys.exit(1)

try:
    import numpy as np
except ImportError:
    print("Install numpy dulu: pip install numpy")
    sys.exit(1)


BENCHMARK_VERSION = "5.0"

CLARITY_LABEL = {
    "A": "A (tidak jelas)",
    "B": "B (sebagian jelas)",
    "C": "C (jelas)",
    "?": "? (belum dikategorikan)",
}

METADATA_COLUMNS = ["file_id", "gender", "clarity", "duration", "gt_status", "note"]


# ============================================================================
# LOGGING SEDERHANA (print + tulis ke file)
# ============================================================================
class Tee:
    """Tulis ke layar dan buffer sekaligus, supaya log run tersimpan."""

    def __init__(self) -> None:
        self.lines: List[str] = []

    def __call__(self, msg: str = "") -> None:
        print(msg, flush=True)
        self.lines.append(str(msg))

    def text(self) -> str:
        return "\n".join(self.lines)


# ============================================================================
# METADATA
# ============================================================================
def load_metadata(path: Optional[str], default_status: str) -> Dict[str, Dict[str, str]]:
    """Baca metadata dari CSV atau JSON. Kolom yang tidak ada diisi default."""
    meta: Dict[str, Dict[str, str]] = {}
    if not path:
        return meta

    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"File metadata tidak ditemukan: {p}\n"
            f"Buat dulu dengan: --init-metadata {p}"
        )

    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        rows = data if isinstance(data, list) else [
            {"file_id": k, **v} for k, v in data.items()
        ]
    else:
        df = pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        rows = df.to_dict("records")

    for row in rows:
        fid_raw = str(row.get("file_id", "")).strip()
        if not fid_raw:
            continue
        key = core.match_key(fid_raw)
        entry = meta.get(key, {})
        for col in ("gender", "clarity", "duration", "note", "gt_status"):
            val = str(row.get(col, "") or "").strip()
            if val:
                entry[col] = val
        entry.setdefault("gt_status", default_status)
        entry.setdefault("gender", "?")
        entry.setdefault("clarity", "?")
        entry.setdefault("note", "")
        entry.setdefault("duration", "")
        # normalisasi nilai
        entry["gt_status"] = entry["gt_status"].lower()
        if entry["gt_status"] not in {"final", "draft"}:
            entry["gt_status"] = default_status
        entry["clarity"] = entry["clarity"].upper()[:1] or "?"
        entry["gender"] = entry["gender"].upper()[:1] or "?"
        meta[key] = entry
    return meta


def write_metadata_template(path: str, pairs: List[Dict[str, Any]],
                            default_status: str, log: Tee) -> None:
    rows = []
    for job in pairs:
        rows.append({
            "file_id": job["file_id"],
            "gender": "",
            "clarity": "",
            "duration": core.format_hhmmss(job.get("audio_duration")),
            "gt_status": default_status,
            "note": "",
        })
    df = pd.DataFrame(rows, columns=METADATA_COLUMNS)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    log(f"\nTemplate metadata ditulis: {path}  ({len(rows)} baris)")
    log("Isi kolom gender (M/F), clarity (A/B/C), note, dan gt_status "
        "(final/draft), lalu jalankan lagi dengan --metadata " + path)


# ============================================================================
# PASANGAN AUDIO <-> GROUND TRUTH
# ============================================================================
GT_EXTENSIONS = {".json", ".txt", ".srt", ".vtt"}


def build_jobs(args, log: Tee) -> List[Dict[str, Any]]:
    """Kembalikan list job: {file_id, key, audio, gt, audio_duration}."""
    jobs: List[Dict[str, Any]] = []

    if args.audio and args.gt:
        jobs.append({"audio": str(Path(args.audio)), "gt": str(Path(args.gt))})

    elif args.audio_dir and args.gt_dir:
        audio_dir, gt_dir = Path(args.audio_dir), Path(args.gt_dir)
        if not audio_dir.is_dir():
            log(f"ERROR: folder audio tidak ada: {audio_dir}")
            sys.exit(1)
        if not gt_dir.is_dir():
            log(f"ERROR: folder ground truth tidak ada: {gt_dir}")
            sys.exit(1)

        audio_files = sorted(
            p for p in audio_dir.iterdir()
            if p.is_file() and p.suffix.lower() in core.AUDIO_EXTENSIONS
        )
        gt_files = [p for p in gt_dir.iterdir()
                    if p.is_file() and p.suffix.lower() in GT_EXTENSIONS]

        # index ground truth berdasarkan kunci longgar
        gt_index: Dict[str, Path] = {}
        for g in gt_files:
            gt_index.setdefault(core.match_key(g.name), g)

        log(f"Ditemukan {len(audio_files)} file audio, {len(gt_files)} file ground truth.")

        missing = []
        for a in audio_files:
            key = core.match_key(a.name)
            g = gt_index.get(key)
            if g is None:
                missing.append(a.name)
                continue
            jobs.append({"audio": str(a), "gt": str(g)})

        if missing:
            log(f"\n[PERINGATAN] {len(missing)} audio tanpa ground truth "
                f"(dilewati): {', '.join(missing[:10])}"
                + (" ..." if len(missing) > 10 else ""))

        used = {core.match_key(Path(j['audio']).name) for j in jobs}
        unused_gt = [g.name for k, g in gt_index.items() if k not in used]
        if unused_gt:
            log(f"[PERINGATAN] {len(unused_gt)} ground truth tanpa audio "
                f"(dilewati): {', '.join(unused_gt[:10])}"
                + (" ..." if len(unused_gt) > 10 else ""))
    else:
        log("Gunakan salah satu mode:")
        log("  --audio FILE.wav --gt FILE.json")
        log("  --audio-dir FOLDER --gt-dir FOLDER")
        sys.exit(1)

    # lengkapi id + durasi + validasi ground truth
    valid: List[Dict[str, Any]] = []
    for j in jobs:
        fid = core.extract_file_id(Path(j["audio"]).name)
        key = core.match_key(Path(j["audio"]).name)
        try:
            ref = core.load_ground_truth(j["gt"])
        except Exception as e:
            log(f"  SKIP {fid}: ground truth gagal dibaca -> {e}")
            continue
        if not core.normalize_text(ref):
            log(f"  SKIP {fid}: ground truth kosong ({Path(j['gt']).name})")
            continue
        j.update({
            "file_id": fid,
            "key": key,
            "reference": ref,
            "ref_words": len(core.normalize_text(ref).split()),
            "audio_duration": core.probe_duration(j["audio"]),
        })
        valid.append(j)

    # filter include/exclude
    if args.include:
        want = {core.match_key(x) for x in _split_list(args.include)}
        valid = [j for j in valid if j["key"] in want]
    if args.exclude:
        drop = {core.match_key(x) for x in _split_list(args.exclude)}
        valid = [j for j in valid if j["key"] not in drop]

    # buang duplikat id (mis. K1.wav dan K1_cleaned.wav sama-sama ada)
    seen: Dict[str, str] = {}
    deduped: List[Dict[str, Any]] = []
    for j in valid:
        if j["key"] in seen:
            log(f"  [PERINGATAN] id ganda '{j['file_id']}': "
                f"{Path(j['audio']).name} dilewati karena bentrok dengan "
                f"{Path(seen[j['key']]).name}")
            continue
        seen[j["key"]] = j["audio"]
        deduped.append(j)
    valid = deduped

    valid.sort(key=lambda j: j["file_id"])
    if args.limit:
        valid = valid[: args.limit]
    return valid


def _split_list(values: List[str]) -> List[str]:
    out: List[str] = []
    for v in values:
        out.extend(x for x in str(v).replace(";", ",").split(",") if x.strip())
    return [x.strip() for x in out]


# ============================================================================
# CACHE / RESUME
# ============================================================================
def cache_path(out_dir: Path, file_id: str, model: str, mode: str) -> Path:
    safe = f"{file_id}__{model}__{mode}".replace("/", "-").replace(" ", "_")
    return out_dir / "cache" / f"{safe}.json"


def read_cache(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def write_cache(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # atomic: tidak ada file cache setengah jadi


# ============================================================================
# BENCHMARK CORE
# ============================================================================
def run_benchmark(jobs: List[Dict[str, Any]], args, meta: Dict[str, Dict[str, str]],
                  norm_cfg: core.NormalizationConfig, vocab: set,
                  prompt_text: str, out_dir: Path, log: Tee) -> Tuple[List[Dict[str, Any]], Dict]:
    results: List[Dict[str, Any]] = []
    confusions: List[Dict[str, Any]] = []
    hypotheses: Dict[str, Dict[Tuple[str, str], str]] = {j["file_id"]: {} for j in jobs}

    modes = {"with": ["with"], "without": ["without"],
             "both": ["without", "with"]}[args.prompt_mode]

    total_tasks = len(jobs) * len(args.models) * len(modes)
    done = 0
    t_start = time.time()

    for model_name in args.models:
        if model_name not in core.KNOWN_WHISPER_MODELS:
            log(f"\n[INFO] '{model_name}' bukan nama model Whisper standar — "
                f"tetap dicoba (mungkin model lokal / HuggingFace).")

        # cek dulu: apakah semua task model ini sudah ada di cache?
        pending = [
            (j, m) for j in jobs for m in modes
            if not (args.resume and read_cache(cache_path(out_dir, j["file_id"], model_name, m)))
        ]
        if not pending:
            log(f"\n{'#' * 68}\n# {model_name}: semua hasil sudah ada di cache — "
                f"model tidak perlu di-load.\n{'#' * 68}")
            model = None
        else:
            log(f"\n{'#' * 68}\n# LOAD MODEL: {model_name}  "
                f"(backend={args.backend}, device={core.get_device()})\n{'#' * 68}")
            t0 = time.time()
            try:
                model = core.load_asr_model(model_name, backend=args.backend)
            except Exception as e:
                log(f"  GAGAL load model {model_name}: {e}")
                log("  Model ini dilewati, lanjut ke model berikutnya.")
                if args.fail_fast:
                    raise
                continue
            log(f"  Model siap dalam {time.time() - t0:.0f}s")

        for mode in modes:
            cfg = core.DecodeConfig(
                use_prompt=(mode == "with"),
                initial_prompt=prompt_text,
                temperature=tuple(args.temperature) if len(args.temperature) > 1
                else args.temperature[0],
                condition_on_previous_text=args.condition_prev,
                beam_size=args.beam_size,
                vad_filter=args.vad_filter,
            )
            log(f"\n[{model_name} | prompt={mode}]")

            for job in jobs:
                fid = job["file_id"]
                done += 1
                cpath = cache_path(out_dir, fid, model_name, mode)
                prefix = f"  ({done}/{total_tasks}) {fid:<12}"

                cached = read_cache(cpath) if args.resume else None
                if cached:
                    row = cached["row"]
                    results.append(row)
                    hypotheses[fid][(model_name, mode)] = cached.get("hypothesis", "")
                    for pr in cached.get("confusions", []):
                        confusions.append(pr)
                    log(f"{prefix} [cache] WER {row.get('wer')}%")
                    continue

                if model is None:  # tidak mungkin, tapi jaga-jaga
                    continue

                start = time.time()
                try:
                    out = core.transcribe(model, job["audio"], cfg, backend=args.backend)
                    hyp = out["text"]
                    elapsed = time.time() - start

                    res = core.compute_metrics(job["reference"], hyp, norm_cfg,
                                               vocab, return_pairs=True)
                    metrics, pairs = res if isinstance(res, tuple) else (res, [])
                    if metrics is None:
                        log(f"{prefix} SKIP (ground truth kosong)")
                        continue

                    halu = core.hallucination_report(hyp)
                    m = meta.get(job["key"], {})
                    dur = job.get("audio_duration")
                    row = {
                        "file_id": fid,
                        "model": model_name,
                        "backend": args.backend,
                        "prompt_mode": mode,
                        "gt_status": m.get("gt_status", args.default_status),
                        "gender": m.get("gender", "?"),
                        "clarity": m.get("clarity", "?"),
                        "duration_sec": dur,
                        "duration": m.get("duration") or core.format_hhmmss(dur),
                        "time_sec": round(elapsed, 1),
                        "rtf": round(elapsed / dur, 3) if dur else None,
                        **metrics,
                        "hallucination": bool(halu["hallucination"]),
                        "unique_ratio": halu["unique_ratio"],
                        "max_ngram_repeat": halu["max_ngram_repeat"],
                        "n_segments": len(out.get("segments", [])),
                        "error": "",
                        "note": m.get("note", ""),
                    }
                    results.append(row)
                    hypotheses[fid][(model_name, mode)] = hyp

                    conf_rows = [{"model": model_name, "prompt_mode": mode,
                                  "file_id": fid, "ref_word": a, "hyp_word": b}
                                 for a, b in pairs]
                    confusions.extend(conf_rows)

                    if not args.no_transcripts:
                        save_transcript(out_dir, model_name, mode, fid, hyp, out)

                    write_cache(cpath, {"row": row, "hypothesis": hyp,
                                        "confusions": conf_rows})

                    flags = ""
                    if metrics["empty_hyp"]:
                        flags += " [KOSONG]"
                    if halu["hallucination"]:
                        flags += " [HALUSINASI?]"
                    dr = metrics["dialect_recall"]
                    dr_s = f" | dialek {dr:.0f}%" if dr is not None else ""
                    log(f"{prefix} WER {metrics['wer']:6.2f}% | CER {metrics['cer']:6.2f}%"
                        f"{dr_s} | {elapsed:5.0f}s{flags}")

                except KeyboardInterrupt:
                    log("\nDihentikan pengguna. Hasil yang sudah selesai tetap "
                        "tersimpan di cache — jalankan lagi untuk melanjutkan.")
                    raise
                except Exception as e:
                    log(f"{prefix} ERROR: {e}")
                    if args.verbose:
                        log(traceback.format_exc())
                    if args.fail_fast:
                        raise
                    m = meta.get(job["key"], {})
                    results.append({
                        "file_id": fid, "model": model_name, "backend": args.backend,
                        "prompt_mode": mode,
                        "gt_status": m.get("gt_status", args.default_status),
                        "gender": m.get("gender", "?"), "clarity": m.get("clarity", "?"),
                        "duration_sec": job.get("audio_duration"),
                        "duration": m.get("duration", ""), "time_sec": 0, "rtf": None,
                        "wer": -1.0, "cer": -1.0, "hits": 0, "substitutions": 0,
                        "deletions": 0, "insertions": 0,
                        "ref_word_count": job["ref_words"], "hyp_word_count": 0,
                        "dialect_total": 0, "dialect_recalled": 0, "dialect_recall": None,
                        "empty_hyp": False, "hallucination": False,
                        "unique_ratio": None, "max_ngram_repeat": 0, "n_segments": 0,
                        "error": str(e)[:300], "note": m.get("note", ""),
                    })

        if model is not None:
            core.unload_model(model)
            model = None
            log(f"  Model {model_name} dibersihkan dari memori.")

    log(f"\nTotal waktu benchmark: {time.time() - t_start:.0f}s")

    if not args.no_transcripts:
        for job in jobs:
            hyps = hypotheses.get(job["file_id"], {})
            if hyps:
                save_comparison(out_dir, job, meta, hyps)

    return results, {"confusions": confusions}


def save_transcript(out_dir: Path, model: str, mode: str, file_id: str,
                    text: str, out: Dict[str, Any]) -> None:
    folder = out_dir / "transcripts" / f"{model}__{mode}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{file_id}.txt").write_text(text, encoding="utf-8")
    segs = out.get("segments", [])
    if segs:
        (folder / f"{file_id}.json").write_text(
            json.dumps(segs, ensure_ascii=False, indent=2), encoding="utf-8")


def save_comparison(out_dir: Path, job: Dict[str, Any],
                    meta: Dict[str, Dict[str, str]],
                    hyps: Dict[Tuple[str, str], str]) -> None:
    folder = out_dir / "comparisons"
    folder.mkdir(parents=True, exist_ok=True)
    fid = job["file_id"]
    m = meta.get(job["key"], {})
    lines = [f"# {fid}", ""]
    lines.append(
        f"**Durasi** {m.get('duration') or core.format_hhmmss(job.get('audio_duration')) or '?'} · "
        f"**Gender** {m.get('gender', '?')} · **Kejelasan** {m.get('clarity', '?')} · "
        f"**Status GT** {m.get('gt_status', '?')}"
    )
    if m.get("note"):
        lines.append(f"> {m['note']}")
    lines += ["", "## Ground Truth (koreksi manual)", "", job["reference"].strip(), ""]
    for (model, mode), hyp in sorted(hyps.items()):
        lines += [f"## {model} — prompt: {mode}", "", (hyp.strip() or "_(kosong)_"), ""]
    (folder / f"{fid}.md").write_text("\n".join(lines), encoding="utf-8")


# ============================================================================
# STATISTIK
# ============================================================================
def micro_wer(df: pd.DataFrame) -> float:
    """WER level korpus: total error / total kata referensi.
    Ini angka yang benar untuk 'WER keseluruhan sistem'."""
    ref = df["ref_word_count"].sum()
    if ref == 0:
        return float("nan")
    err = df[["substitutions", "deletions", "insertions"]].sum().sum()
    return round(100.0 * err / ref, 2)


def paired_bootstrap(df_a: pd.DataFrame, df_b: pd.DataFrame,
                     n_boot: int = 2000, seed: int = 0) -> Optional[Dict[str, float]]:
    """Bandingkan dua sistem pada file yang sama (paired bootstrap resampling).

    Return delta WER mikro (B - A), selang kepercayaan 95%, dan p-value
    satu arah (proporsi resample yang tidak menunjukkan perbaikan).
    """
    a = df_a.groupby("file_id")[["substitutions", "deletions", "insertions",
                                 "ref_word_count"]].sum()
    b = df_b.groupby("file_id")[["substitutions", "deletions", "insertions",
                                 "ref_word_count"]].sum()
    common = sorted(set(a.index) & set(b.index))
    if len(common) < 3:
        return None
    a, b = a.loc[common], b.loc[common]

    err_a = a[["substitutions", "deletions", "insertions"]].sum(axis=1).to_numpy(float)
    err_b = b[["substitutions", "deletions", "insertions"]].sum(axis=1).to_numpy(float)
    ref = a["ref_word_count"].to_numpy(float)

    def _wer(e, r):
        s = r.sum()
        return 100.0 * e.sum() / s if s else float("nan")

    observed = _wer(err_b, ref) - _wer(err_a, ref)

    rng = np.random.default_rng(seed)
    k = len(common)
    idx = rng.integers(0, k, size=(n_boot, k))
    deltas = np.empty(n_boot)
    for i in range(n_boot):
        s = idx[i]
        deltas[i] = _wer(err_b[s], ref[s]) - _wer(err_a[s], ref[s])
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    p = float(np.mean(deltas >= 0)) if observed < 0 else float(np.mean(deltas <= 0))
    return {"delta": round(observed, 2), "ci_low": round(float(lo), 2),
            "ci_high": round(float(hi), 2), "p": round(p, 4), "n_files": k}


# ============================================================================
# RINGKASAN
# ============================================================================
def _table(df: pd.DataFrame) -> str:
    return df.to_string()


def _md_table(df: pd.DataFrame) -> str:
    try:
        return df.to_markdown()
    except Exception:
        return "```\n" + df.to_string() + "\n```"


def summarize(results: List[Dict[str, Any]], extras: Dict[str, Any],
              args, norm_cfg: core.NormalizationConfig,
              out_dir: Path, log: Tee) -> Optional[pd.DataFrame]:
    if not results:
        log("\nTidak ada hasil untuk diringkas.")
        return None

    df = pd.DataFrame(results)
    md: List[str] = ["# Laporan Benchmark ASR", ""]

    def sect(title: str) -> None:
        log(f"\n\n{'=' * 68}\n{title}\n{'=' * 68}")
        md.append(f"\n## {title}\n")

    # ---- simpan CSV mentah lebih dulu (jangan sampai hilang) ----
    csv_path = out_dir / "benchmark_results.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    errors = df[df["wer"] < 0]
    valid_all = df[df["wer"] >= 0].copy()
    if valid_all.empty:
        log("\nSemua task gagal. Cek kolom 'error' di benchmark_results.csv.")
        return df

    # ---- 0. Konfigurasi run ----
    sect("KONFIGURASI RUN")
    cfg_lines = [
        f"Versi benchmark : {BENCHMARK_VERSION} (asr_core {core.__version__})",
        f"Backend         : {args.backend} · device: {core.get_device()}",
        f"Model           : {', '.join(args.models)}",
        f"Prompt mode     : {args.prompt_mode}",
        f"Temperature     : {tuple(args.temperature) if len(args.temperature) > 1 else args.temperature[0]}",
        f"condition_prev  : {args.condition_prev}",
        f"Normalisasi WER : {norm_cfg.describe()}",
        f"Jumlah file     : {valid_all['file_id'].nunique()}",
    ]
    for line in cfg_lines:
        log("  " + line)
    md.append("\n".join(f"- {l}" for l in cfg_lines))

    # ---- 1. Status ground truth ----
    final_ids = sorted(valid_all.loc[valid_all["gt_status"] == "final", "file_id"].unique())
    draft_ids = sorted(valid_all.loc[valid_all["gt_status"] == "draft", "file_id"].unique())
    sect("STATUS GROUND TRUTH")
    log(f"  FINAL ({len(final_ids)} file — dipakai untuk SEMUA kesimpulan): "
        f"{', '.join(final_ids) if final_ids else '(belum ada)'}")
    log(f"  DRAFT ({len(draft_ids)} file — preview saja): "
        f"{', '.join(draft_ids) if draft_ids else '(tidak ada)'}")
    md.append(f"- FINAL ({len(final_ids)}): {', '.join(final_ids) or '-'}\n"
              f"- DRAFT ({len(draft_ids)}): {', '.join(draft_ids) or '-'}")

    if not errors.empty:
        sect("TASK GAGAL")
        e = errors[["file_id", "model", "prompt_mode", "error"]]
        log(_table(e))
        md.append(_md_table(e))

    valid = valid_all[valid_all["gt_status"] == "final"].copy()
    if valid.empty:
        log("\n[PERINGATAN] Belum ada file berstatus 'final'. "
            "Analisis utama dilewati.")
        valid = valid_all.copy()
        md.append("\n> Catatan: tidak ada file berstatus final; angka di bawah "
                  "memakai seluruh file.\n")

    primary = "with" if "with" in set(valid["prompt_mode"]) else valid["prompt_mode"].iloc[0]
    sub = valid[valid["prompt_mode"] == primary]

    # ---- 2. WER per file per model ----
    sect(f"WER (%) PER FILE PER MODEL  [prompt={primary}, GT final]")
    pivot = sub.pivot_table(index="file_id", columns="model",
                            values="wer", aggfunc="mean").round(2)
    log(_table(pivot))
    md.append(_md_table(pivot))

    # ---- 3. Rata-rata WER: makro vs mikro ----
    sect("RATA-RATA WER PER MODEL (makro vs mikro)")
    rows = []
    for (mode, model), g in valid.groupby(["prompt_mode", "model"]):
        rows.append({
            "prompt": mode, "model": model,
            "WER_makro": round(g["wer"].mean(), 2),
            "WER_mikro": micro_wer(g),
            "CER_makro": round(g["cer"].mean(), 2),
            "dialect_recall": round(g["dialect_recall"].dropna().mean(), 2)
            if g["dialect_recall"].notna().any() else None,
            "RTF": round(g["rtf"].dropna().mean(), 3) if g["rtf"].notna().any() else None,
            "n_file": g["file_id"].nunique(),
        })
    avg = pd.DataFrame(rows).sort_values(["prompt", "WER_mikro"]).reset_index(drop=True)
    log(_table(avg))
    log("\n  makro = rata-rata WER antar file (tiap file berbobot sama)")
    log("  mikro = total error / total kata (file panjang berbobot lebih besar)")
    log("  RTF   = detik proses per detik audio (makin kecil makin cepat)")
    md.append(_md_table(avg))
    md.append("\n*makro* = rata-rata WER antar file; *mikro* = WER level korpus "
              "(total error / total kata). Laporkan keduanya.\n")

    # ---- 4. Peringkat & model terbaik ----
    sect(f"PERINGKAT MODEL  [prompt={primary}, GT final]")
    rank_rows = []
    for model in sorted(sub["model"].unique()):
        g = sub[sub["model"] == model]
        rank_rows.append({
            "model": model,
            "WER_makro": round(g["wer"].mean(), 2),
            "WER_mikro": micro_wer(g),
            "CER": round(g["cer"].mean(), 2),
            "dialect_recall": round(g["dialect_recall"].dropna().mean(), 2)
            if g["dialect_recall"].notna().any() else np.nan,
            "detik_per_file": round(g["time_sec"].mean(), 1),
            "halusinasi": int(g["hallucination"].sum()),
            "kosong": int(g["empty_hyp"].sum()),
        })
    rank = (pd.DataFrame(rank_rows).set_index("model")
            .sort_values("WER_mikro"))
    log(_table(rank))
    md.append(_md_table(rank))
    best_model = str(rank.index[0])
    log(f"\n  >>> MODEL TERBAIK: {best_model} "
        f"(WER mikro {rank.iloc[0]['WER_mikro']:.2f}%)")
    md.append(f"\n**Model terbaik: `{best_model}`** "
              f"(WER mikro {rank.iloc[0]['WER_mikro']:.2f}%).\n")

    # uji signifikansi antar model (vs model terbaik)
    if len(rank) > 1 and args.bootstrap > 0:
        log("\n  Uji paired bootstrap terhadap model terbaik "
            f"({args.bootstrap} resample):")
        boot_rows = []
        base = sub[sub["model"] == best_model]
        for other in rank.index[1:]:
            r = paired_bootstrap(base, sub[sub["model"] == other],
                                 args.bootstrap, args.seed)
            if r:
                boot_rows.append({"model": other, "delta_WER_vs_best": r["delta"],
                                  "CI95": f"[{r['ci_low']}, {r['ci_high']}]",
                                  "p": r["p"], "n_file": r["n_files"]})
                sig = "signifikan" if r["p"] < 0.05 else "tidak signifikan"
                log(f"    {other:<14} {r['delta']:+6.2f} poin  "
                    f"CI95 [{r['ci_low']:+.2f}, {r['ci_high']:+.2f}]  "
                    f"p={r['p']:.3f}  ({sig})")
        if boot_rows:
            md.append(_md_table(pd.DataFrame(boot_rows)))

    # ---- 5. Efek initial_prompt ----
    if {"with", "without"}.issubset(set(valid["prompt_mode"])):
        sect("EFEK initial_prompt (tanpa prompt -> dengan prompt)")
        eff_rows = []
        for model in sorted(valid["model"].unique()):
            w = valid[(valid.model == model) & (valid.prompt_mode == "with")]
            wo = valid[(valid.model == model) & (valid.prompt_mode == "without")]
            if w.empty or wo.empty:
                continue
            r = paired_bootstrap(wo, w, args.bootstrap, args.seed) if args.bootstrap else None
            row = {
                "model": model,
                "WER_tanpa": micro_wer(wo),
                "WER_dengan": micro_wer(w),
                "delta": round(micro_wer(w) - micro_wer(wo), 2),
                "dialek_tanpa": round(wo["dialect_recall"].dropna().mean(), 2)
                if wo["dialect_recall"].notna().any() else None,
                "dialek_dengan": round(w["dialect_recall"].dropna().mean(), 2)
                if w["dialect_recall"].notna().any() else None,
            }
            if r:
                row["CI95"] = f"[{r['ci_low']}, {r['ci_high']}]"
                row["p"] = r["p"]
            eff_rows.append(row)
        if eff_rows:
            eff = pd.DataFrame(eff_rows)
            log(_table(eff))
            log("\n  delta negatif = prompt MENURUNKAN WER (membantu).")
            log("  Perhatikan juga kolom dialek: prompt bisa menaikkan recall "
                "kosakata Jawa/Sunda walau WER total hampir sama.")
            md.append(_md_table(eff))
            md.append("\nDelta negatif = prompt menurunkan WER (membantu).\n")

    # ---- 6. Breakdown kejelasan & gender ----
    if sub["clarity"].nunique() > 1:
        sect(f"WER PER KATEGORI KEJELASAN  [prompt={primary}]")
        cat = sub.pivot_table(index="clarity", columns="model",
                              values="wer", aggfunc="mean").round(2)
        cat.index = [CLARITY_LABEL.get(str(i), str(i)) for i in cat.index]
        log(_table(cat))
        md.append(_md_table(cat))

    if sub["gender"].nunique() > 1:
        sect(f"WER PER GENDER  [prompt={primary}]")
        gen = sub.pivot_table(index="gender", columns="model",
                              values="wer", aggfunc="mean").round(2)
        log(_table(gen))
        md.append(_md_table(gen))

    # ---- 7. Detail error ----
    sect(f"DETAIL ERROR RATA-RATA PER MODEL  [prompt={primary}]")
    detail = sub.groupby("model")[["substitutions", "deletions", "insertions",
                                   "hyp_word_count", "ref_word_count",
                                   "time_sec"]].mean().round(1)
    log(_table(detail))
    log("\n  deletions tinggi -> model banyak melewatkan ucapan (audio pelan/teredam)")
    log("  insertions tinggi -> indikasi halusinasi / mengarang kata")
    md.append(_md_table(detail))

    # ---- 8. File tersulit ----
    sect(f"5 FILE DENGAN WER TERTINGGI  [{best_model}, prompt={primary}]")
    worst = (sub[sub["model"] == best_model]
             .sort_values("wer", ascending=False)
             .head(5)[["file_id", "wer", "cer", "clarity", "gender", "note"]]
             .reset_index(drop=True))
    log(_table(worst))
    md.append(_md_table(worst))

    # ---- 9. Confusion pairs ----
    confusions = extras.get("confusions", [])
    if confusions:
        cdf = pd.DataFrame(confusions)
        cdf.to_csv(out_dir / "confusion_pairs.csv", index=False, encoding="utf-8-sig")
        cbest = cdf[(cdf["model"] == best_model) & (cdf["prompt_mode"] == primary)]
        if not cbest.empty:
            sect(f"KATA YANG PALING SERING SALAH DIKENALI  [{best_model}]")
            top = (cbest.groupby(["ref_word", "hyp_word"]).size()
                   .reset_index(name="jumlah")
                   .sort_values("jumlah", ascending=False).head(20)
                   .reset_index(drop=True))
            log(_table(top))
            md.append(_md_table(top))
            md.append("\nDaftar lengkap ada di `confusion_pairs.csv`.\n")

    # ---- 10. Preview draft ----
    draft = valid_all[valid_all["gt_status"] == "draft"]
    if not draft.empty:
        sect("PREVIEW GT DRAFT — JANGAN DIKUTIP SEBAGAI HASIL")
        pv = draft[draft["prompt_mode"] == primary].pivot_table(
            index="file_id", columns="model", values="wer", aggfunc="mean").round(2)
        log(_table(pv))
        log("\n  Ground truth file-file ini belum final, angkanya belum reliabel.")

    # ---- 11. Simpan ----
    summary_path = out_dir / "benchmark_summary.txt"
    report_path = out_dir / "benchmark_report.md"
    summary_path.write_text(log.text(), encoding="utf-8")
    report_path.write_text("\n".join(md), encoding="utf-8")

    summary_csv = out_dir / "benchmark_summary.csv"
    avg.to_csv(summary_csv, index=False, encoding="utf-8-sig")

    print(f"\n\nFile output di: {out_dir}")
    for name, desc in [
        ("benchmark_results.csv", "semua metrik mentah"),
        ("benchmark_summary.csv", "ringkasan per model"),
        ("benchmark_summary.txt", "log lengkap run ini"),
        ("benchmark_report.md", "versi Markdown untuk laporan"),
        ("confusion_pairs.csv", "kata yang sering salah dikenali"),
        ("transcripts/", "hasil transkrip per model"),
        ("comparisons/", "ground truth vs hasil per file"),
    ]:
        print(f"  - {name:<24} {desc}")
    return df


# ============================================================================
# CLI
# ============================================================================
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Benchmark WER model ASR terhadap ground truth manual",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    g_in = p.add_argument_group("input")
    g_in.add_argument("--audio", help="Path satu file audio")
    g_in.add_argument("--gt", help="Path satu file ground truth")
    g_in.add_argument("--audio-dir", help="Folder berisi audio")
    g_in.add_argument("--gt-dir", help="Folder berisi ground truth")
    g_in.add_argument("--metadata", help="CSV/JSON metadata per file "
                                         "(file_id,gender,clarity,duration,gt_status,note)")
    g_in.add_argument("--init-metadata", metavar="PATH",
                      help="Buat template metadata dari file yang terdeteksi lalu keluar")
    g_in.add_argument("--include", nargs="+", default=None,
                      help="Hanya proses file_id ini (mis. K1 K2 P3)")
    g_in.add_argument("--exclude", nargs="+", default=None,
                      help="Lewati file_id ini")
    g_in.add_argument("--limit", type=int, default=0,
                      help="Batasi jumlah file (0 = semua)")

    g_m = p.add_argument_group("model & decoding")
    g_m.add_argument("--models", nargs="+", default=["small", "medium", "large-v3"])
    g_m.add_argument("--backend", choices=["whisper", "faster-whisper"], default="whisper")
    g_m.add_argument("--prompt-mode", choices=["with", "without", "both"], default="both")
    g_m.add_argument("--prompt-file", help="File .txt berisi initial_prompt custom")
    g_m.add_argument("--temperature", nargs="+", type=float,
                     default=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
                     help="Daftar temperature fallback (anti-halusinasi). "
                          "Beri satu angka untuk greedy murni.")
    g_m.add_argument("--beam-size", type=int, default=None,
                     help="Beam search (kosongkan untuk greedy)")
    g_m.add_argument("--condition-prev", action="store_true",
                     help="Aktifkan condition_on_previous_text (default OFF)")
    g_m.add_argument("--vad-filter", action="store_true",
                     help="VAD filter (hanya untuk backend faster-whisper)")

    g_n = p.add_argument_group("normalisasi & metrik")
    g_n.add_argument("--numbers-to-words", action="store_true",
                     help="Ubah angka jadi kata sebelum hitung WER")
    g_n.add_argument("--remove-fillers", action="store_true",
                     help="Buang eh/hmm/emm sebelum hitung WER")
    g_n.add_argument("--keep-hyphen", action="store_true",
                     help="Jangan pecah kata berimbuhan ulang (ngolok-ngolok)")
    g_n.add_argument("--variant-map", help="JSON {'gak':'nggak'} untuk menyamakan varian ejaan")
    g_n.add_argument("--dialect-vocab", help="File .txt/.json kosakata dialek untuk dialect recall")
    g_n.add_argument("--bootstrap", type=int, default=2000,
                     help="Jumlah resample paired bootstrap (0 = matikan)")

    g_o = p.add_argument_group("output & eksekusi")
    g_o.add_argument("--out-dir", default="benchmark_output")
    g_o.add_argument("--default-status", choices=["final", "draft"], default="final",
                     help="Status ground truth untuk file yang tidak ada di metadata")
    g_o.add_argument("--no-resume", dest="resume", action="store_false",
                     help="Abaikan cache, hitung ulang semuanya")
    g_o.add_argument("--no-transcripts", action="store_true",
                     help="Jangan simpan transkrip & perbandingan")
    g_o.add_argument("--dry-run", action="store_true",
                     help="Tampilkan rencana kerja tanpa menjalankan model")
    g_o.add_argument("--fail-fast", action="store_true",
                     help="Berhenti pada error pertama (default: lanjut)")
    g_o.add_argument("--seed", type=int, default=0)
    g_o.add_argument("--verbose", action="store_true")
    p.set_defaults(resume=True)
    return p


def main() -> None:
    args = build_parser().parse_args()
    log = Tee()

    core.set_seed(args.seed)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    log(f"run_benchmark {BENCHMARK_VERSION} — {time.strftime('%Y-%m-%d %H:%M:%S')}")

    jobs = build_jobs(args, log)
    if not jobs:
        log("\nTidak ada pasangan audio + ground truth yang valid. Berhenti.")
        sys.exit(1)

    if args.init_metadata:
        write_metadata_template(args.init_metadata, jobs, args.default_status, log)
        return

    meta = load_metadata(args.metadata, args.default_status)
    norm_cfg = core.NormalizationConfig(
        split_hyphen=not args.keep_hyphen,
        numbers_to_words=args.numbers_to_words,
        remove_fillers=args.remove_fillers,
        variant_map={k.lower(): v.lower() for k, v in
                     (core.load_json_if_exists(args.variant_map) or {}).items()},
    )
    vocab = core.load_vocab_file(args.dialect_vocab)
    prompt_text = core.load_prompt_file(args.prompt_file)

    modes = {"with": 1, "without": 1, "both": 2}[args.prompt_mode]
    n_final = sum(1 for j in jobs
                  if meta.get(j["key"], {}).get("gt_status", args.default_status) == "final")

    log("\nRENCANA KERJA")
    log(f"  File            : {len(jobs)} ({n_final} final, {len(jobs) - n_final} draft)")
    log(f"  Model           : {', '.join(args.models)}")
    log(f"  Prompt mode     : {args.prompt_mode} ({modes}x per file)")
    log(f"  Total task       : {len(jobs) * len(args.models) * modes}")
    log(f"  Backend/device  : {args.backend} / {core.get_device()}")
    log(f"  Normalisasi WER : {norm_cfg.describe()}")
    log(f"  Output          : {out_dir.resolve()}")

    plan = pd.DataFrame([{
        "file_id": j["file_id"],
        "audio": Path(j["audio"]).name,
        "ground_truth": Path(j["gt"]).name,
        "kata_GT": j["ref_words"],
        "durasi": core.format_hhmmss(j.get("audio_duration")),
        "status": meta.get(j["key"], {}).get("gt_status", args.default_status),
        "clarity": meta.get(j["key"], {}).get("clarity", "?"),
    } for j in jobs])
    log("\n" + plan.to_string(index=False))

    total_ref = plan["kata_GT"].sum()
    log(f"\n  Total kata ground truth: {total_ref:,}")

    if args.dry_run:
        log("\n--dry-run aktif: model tidak dijalankan. "
            "Periksa tabel di atas, lalu jalankan ulang tanpa --dry-run.")
        return

    (out_dir / "run_config.json").write_text(
        json.dumps({"version": BENCHMARK_VERSION, "args": vars(args),
                    "normalization": norm_cfg.describe(),
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        results, extras = run_benchmark(jobs, args, meta, norm_cfg, vocab,
                                        prompt_text, out_dir, log)
    except KeyboardInterrupt:
        sys.exit(130)

    summarize(results, extras, args, norm_cfg, out_dir, log)


if __name__ == "__main__":
    main()
