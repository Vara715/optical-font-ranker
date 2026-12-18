"""Reproducible benchmark comparing Baseline vs Improved Optical Font & Weight Ranker."""

from __future__ import annotations

import json
import sys
import tracemalloc
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples"))

from generate_examples import BenchmarkSample, build_dataset  # noqa: E402
from optical_ranker.baseline import BaselineFontMatcher  # noqa: E402
from optical_ranker.catalog import FontCatalog, discover_default_fonts, render_text_mask  # noqa: E402
from optical_ranker.improved import ImprovedFontMatcher  # noqa: E402


def _save_visual_comparison(
    sample: BenchmarkSample,
    img: Image.Image,
    base_cut,
    imp_pred,
    out_path: Path,
) -> None:
    """Save side-by-side comparison strip: Input | Baseline | Improved."""
    w, h = img.size
    panel_w = max(w + 24, 240)
    panel_h = max(h + 44, 90)
    canvas = Image.new("RGB", (panel_w * 3, panel_h), (250, 249, 245))
    draw = ImageDraw.Draw(canvas)

    # Paste input crop
    canvas.paste(img, (12, 32))
    draw.text((12, 8), f"Input ({sample.true_family} {sample.true_weight})", fill=(20, 22, 28))

    # Render baseline prediction preview
    b_font = ImageFont.truetype(str(base_cut.path), 24)
    b_it = " Italic" if base_cut.italic else ""
    draw.text((panel_w + 12, 8), f"Base: {base_cut.family} {base_cut.weight}{b_it}", fill=(165, 35, 35))
    draw.text((panel_w + 12, 36), sample.transcript, font=b_font, fill=(20, 22, 28))

    # Render improved prediction preview
    i_cut = imp_pred.best_cut
    i_font = ImageFont.truetype(str(i_cut.path), 24)
    i_it = " Italic" if i_cut.italic else ""
    draw.text(
        (panel_w * 2 + 12, 8),
        f"Imp: {i_cut.family} {i_cut.weight}{i_it} ({imp_pred.match_tier})",
        fill=(22, 95, 58),
    )
    draw.text((panel_w * 2 + 12, 36), sample.transcript, font=i_font, fill=(20, 22, 28))
    canvas.save(out_path)


def _summarize(rows: list[dict], in_cat_rows: list[dict], ooc_rows: list[dict]) -> dict:
    def pct(num: int, den: int) -> float:
        return round(100.0 * num / den, 2) if den else 0.0

    # Regular(400) -> Bold(>=600) weight drift rate on in-catalog Regular(400) samples
    reg_in = [r for r in in_cat_rows if r["true_weight"] == 400]
    base_drift = sum(1 for r in reg_in if r["base_weight"] >= 600)
    imp_drift = sum(1 for r in reg_in if r["imp_weight"] >= 600)

    # Exact-vs-Close calibration accuracy (in-catalog should be "Exact match", OOC should NOT be "Exact match")
    tp = sum(1 for r in in_cat_rows if r["imp_tier"] == "Exact match")
    fn = sum(1 for r in in_cat_rows if r["imp_tier"] != "Exact match")
    fp = sum(1 for r in ooc_rows if r["imp_tier"] == "Exact match")
    tn = sum(1 for r in ooc_rows if r["imp_tier"] != "Exact match")
    cal_prec = tp / max(1, tp + fp)
    cal_rec = tp / max(1, tp + fn)
    cal_f1 = 2 * cal_prec * cal_rec / max(1e-9, cal_prec + cal_rec)

    base_lats = [r["base_latency_ms"] for r in rows]
    imp_lats = [r["imp_latency_ms"] for r in rows]

    return {
        "total_samples": len(rows),
        "in_catalog_samples": len(in_cat_rows),
        "out_of_catalog_samples": len(ooc_rows),
        "baseline": {
            "top1_family_accuracy_pct": pct(sum(r["base_fam_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "top3_family_recall_pct": pct(sum(r["base_top3_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "exact_weight_accuracy_pct": pct(sum(r["base_wt_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "exact_cut_accuracy_pct": pct(sum(r["base_cut_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "regular_to_bold_drift_pct": pct(base_drift, len(reg_in)),
            "mean_ssim": round(float(np.mean([r["base_ssim"] for r in rows])), 4),
            "p50_latency_ms": round(float(np.percentile(base_lats, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(base_lats, 95)), 2),
            "mean_latency_ms": round(float(np.mean(base_lats)), 2),
        },
        "improved": {
            "top1_family_accuracy_pct": pct(sum(r["imp_fam_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "top3_family_recall_pct": pct(sum(r["imp_top3_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "exact_weight_accuracy_pct": pct(sum(r["imp_wt_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "exact_cut_accuracy_pct": pct(sum(r["imp_cut_ok"] for r in in_cat_rows), len(in_cat_rows)),
            "regular_to_bold_drift_pct": pct(imp_drift, len(reg_in)),
            "mean_ssim": round(float(np.mean([r["imp_ssim"] for r in rows])), 4),
            "p50_latency_ms": round(float(np.percentile(imp_lats, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(imp_lats, 95)), 2),
            "mean_latency_ms": round(float(np.mean(imp_lats)), 2),
            "exact_close_calibration_f1": round(float(cal_f1), 4),
            "ooc_rejection_rate_pct": pct(tn, len(ooc_rows)),
            "in_catalog_exact_rate_pct": pct(tp, len(in_cat_rows)),
        },
        "speedup_mean_x": round(float(np.mean(base_lats) / max(0.01, float(np.mean(imp_lats)))), 2),
    }


def main() -> None:
    ex_dir = ROOT / "examples"
    out_img_dir = ex_dir / "outputs"
    out_img_dir.mkdir(parents=True, exist_ok=True)
    samples = build_dataset(ex_dir)

    in_paths, _ = discover_default_fonts("/usr/share/fonts", include_held_out=False)
    catalog = FontCatalog.from_paths(in_paths)
    baseline = BaselineFontMatcher(catalog)
    improved = ImprovedFontMatcher(catalog, coarse_top_k=8)

    # Warm up PIL font cache once on first sample
    warmup_img = Image.open(samples[0].image_path)
    _ = baseline.match(warmup_img, samples[0].transcript)
    _ = improved.match(warmup_img, samples[0].transcript)

    rows = []
    # Measure peak memory of baseline vs improved across full pass
    tracemalloc.start()
    b_results = []
    for s in samples:
        img = Image.open(s.image_path)
        b_results.append((s, baseline.match(img, s.transcript)))
    _, b_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    tracemalloc.start()
    i_results = []
    for s in samples:
        img = Image.open(s.image_path)
        i_results.append((s, improved.match(img, s.transcript)))
    _, i_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    saved_visuals = set()
    for (s, b_pred), (_, i_pred) in zip(b_results, i_results):
        img = Image.open(s.image_path)
        if s.bucket not in saved_visuals:
            _save_visual_comparison(
                s, img, b_pred.best_cut, i_pred, out_img_dir / f"compare_{s.bucket}.png"
            )
            saved_visuals.add(s.bucket)

        rows.append(
            {
                "sample_id": s.sample_id,
                "bucket": s.bucket,
                "in_catalog": s.in_catalog,
                "true_family": s.true_family,
                "true_weight": s.true_weight,
                "true_italic": s.true_italic,
                "base_family": b_pred.best_cut.family,
                "base_weight": b_pred.best_cut.weight,
                "base_fam_ok": b_pred.best_cut.family == s.true_family,
                "base_top3_ok": any(c.family == s.true_family for c, _ in b_pred.top_k[:3]),
                "base_wt_ok": b_pred.best_cut.weight == s.true_weight,
                "base_cut_ok": (b_pred.best_cut.family == s.true_family and b_pred.best_cut.weight == s.true_weight),
                "base_ssim": b_pred.ssim,
                "base_latency_ms": b_pred.latency_ms,
                "imp_family": i_pred.best_cut.family,
                "imp_weight": i_pred.best_cut.weight,
                "imp_tier": i_pred.match_tier,
                "imp_conf": round(i_pred.confidence, 4),
                "imp_fam_ok": i_pred.best_cut.family == s.true_family,
                "imp_top3_ok": any(c.cut.family == s.true_family for c in i_pred.top_k[:3]),
                "imp_wt_ok": i_pred.best_cut.weight == s.true_weight,
                "imp_cut_ok": (i_pred.best_cut.family == s.true_family and i_pred.best_cut.weight == s.true_weight),
                "imp_ssim": i_pred.top_k[0].ssim,
                "imp_latency_ms": i_pred.latency_ms,
            }
        )

    in_cat = [r for r in rows if r["in_catalog"]]
    ooc = [r for r in rows if not r["in_catalog"]]
    overall = _summarize(rows, in_cat, ooc)
    overall["catalog_cuts"] = len(catalog)
    overall["baseline_peak_mem_mb"] = round(b_peak / (1024 * 1024), 2)
    overall["improved_peak_mem_mb"] = round(i_peak / (1024 * 1024), 2)

    by_bucket = {}
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["bucket"]].append(r)
    for b_name, b_rows in grouped.items():
        b_in = [r for r in b_rows if r["in_catalog"]]
        b_ooc = [r for r in b_rows if not r["in_catalog"]]
        by_bucket[b_name] = _summarize(b_rows, b_in, b_ooc)

    output = {"overall": overall, "by_bucket": by_bucket, "samples": rows}
    res_path = ROOT / "benchmarks" / "results.json"
    res_path.write_text(json.dumps(output, indent=2))
    print(json.dumps({"overall": overall, "by_bucket": by_bucket}, indent=2))


if __name__ == "__main__":
    main()
