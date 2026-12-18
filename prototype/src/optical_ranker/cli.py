"""Command-line interface for testing optical font & weight matching on image crops."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

from .baseline import BaselineFontMatcher
from .catalog import FontCatalog, discover_default_fonts
from .improved import ImprovedFontMatcher


def main() -> None:
    parser = argparse.ArgumentParser(description="Optical Font & Weight Similarity Ranker CLI")
    parser.add_argument("--image", required=True, help="Path to text crop image (PNG/JPG/WebP)")
    parser.add_argument("--text", required=True, help="Transcript text shown in the crop")
    parser.add_argument("--fonts-dir", default="/usr/share/fonts", help="Root folder containing .ttf/.otf files")
    parser.add_argument("--mode", choices=("improved", "baseline", "both"), default="both")
    args = parser.parse_args()

    in_paths, _ = discover_default_fonts(args.fonts_dir, include_held_out=False)
    catalog = FontCatalog.from_paths(in_paths)
    img = Image.open(Path(args.image))

    out: dict = {"image": args.image, "transcript": args.text, "catalog_size": len(catalog)}

    if args.mode in ("baseline", "both"):
        b = BaselineFontMatcher(catalog).match(img, args.text)
        out["baseline"] = {
            "family": b.best_cut.family,
            "weight": b.best_cut.weight,
            "italic": b.best_cut.italic,
            "score": round(b.score, 4),
            "ssim": round(b.ssim, 4),
            "latency_ms": round(b.latency_ms, 2),
        }

    if args.mode in ("improved", "both"):
        imp = ImprovedFontMatcher(catalog).match(img, args.text)
        out["improved"] = {
            "family": imp.best_cut.family,
            "weight": imp.best_cut.weight,
            "italic": imp.best_cut.italic,
            "match_tier": imp.match_tier,
            "confidence": round(imp.confidence, 4),
            "margin_vs_second_family": round(imp.margin_vs_second_family, 4),
            "candidates_fine": imp.candidates_evaluated_fine,
            "latency_ms": round(imp.latency_ms, 2),
            "top_3": [
                {
                    "cut_id": c.cut.cut_id,
                    "score": round(c.composite_score, 4),
                    "dice": round(c.soft_dice, 4),
                    "grad_sim": round(c.gradient_sim, 4),
                    "stroke_agree": round(c.stroke_agreement, 4),
                }
                for c in imp.top_k[:3]
            ],
        }

    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
