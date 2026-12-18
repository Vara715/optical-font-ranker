"""Automated test suite for Optical Font & Weight Similarity Ranker."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from optical_ranker.baseline import BaselineFontMatcher  # noqa: E402
from optical_ranker.catalog import FontCatalog, discover_default_fonts, parse_font_filename  # noqa: E402
from optical_ranker.features import extract_query_features  # noqa: E402
from optical_ranker.improved import ImprovedFontMatcher  # noqa: E402


@pytest.fixture(scope="module")
def catalog() -> FontCatalog:
    in_paths, _ = discover_default_fonts("/usr/share/fonts", include_held_out=False)
    assert len(in_paths) >= 15, "Expected system Latin fonts in /usr/share/fonts"
    return FontCatalog.from_paths(in_paths)


def _make_sample(font_path: Path, text: str, size: int = 32, blur: float = 0.0) -> Image.Image:
    font = ImageFont.truetype(str(font_path), size)
    img = Image.new("RGB", (400, 90), (248, 246, 241))
    ImageDraw.Draw(img).text((20, 20), text, font=font, fill=(18, 20, 26))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))
    return img


def test_parse_font_filename_variants() -> None:
    assert parse_font_filename(Path("NotoSans-Regular.ttf")) == ("NotoSans", 400, False)
    assert parse_font_filename(Path("NotoSans-BoldItalic.ttf")) == ("NotoSans", 700, True)
    assert parse_font_filename(Path("FreeSansBoldOblique.otf")) == ("FreeSans", 700, True)
    assert parse_font_filename(Path("FreeSerif.otf")) == ("FreeSerif", 400, False)


def test_clean_noto_sans_regular_matches_exact(catalog: FontCatalog) -> None:
    cut = next(c for c in catalog.cuts if c.family == "NotoSans" and c.weight == 400 and not c.italic)
    img = _make_sample(cut.path, "Archive Edition", size=34)
    pred = ImprovedFontMatcher(catalog).match(img, "Archive Edition")
    assert pred.best_cut.family == "NotoSans"
    assert pred.best_cut.weight == 400
    assert pred.match_tier == "Exact match"


def test_blurred_regular_prevents_bold_weight_drift(catalog: FontCatalog) -> None:
    cut = next(c for c in catalog.cuts if c.family == "NotoSans" and c.weight == 400 and not c.italic)
    img = _make_sample(cut.path, "SUMMER $59", size=32, blur=1.0)
    pred = ImprovedFontMatcher(catalog).match(img, "SUMMER $59")
    assert pred.best_cut.weight < 600, f"Unexpected bold drift to weight {pred.best_cut.weight}"


def test_small_11px_text_retains_valid_core_mask() -> None:
    in_paths, _ = discover_default_fonts("/usr/share/fonts", include_held_out=False)
    reg = next(p for p in in_paths if "NotoSans-Regular" in p.name)
    img = _make_sample(reg, "11px Label", size=11)
    qf = extract_query_features(img)
    assert qf.core_mask.sum() > 10
    assert 0.05 < qf.stroke_ratio < 0.40


def test_light_on_dark_polarity_supported(catalog: FontCatalog) -> None:
    cut = next(c for c in catalog.cuts if c.family == "LiberationSans" and c.weight == 700 and not c.italic)
    font = ImageFont.truetype(str(cut.path), 32)
    img = Image.new("RGB", (340, 80), (16, 18, 24))
    ImageDraw.Draw(img).text((20, 20), "DARK MODE", font=font, fill=(240, 242, 246))
    pred = ImprovedFontMatcher(catalog).match(img, "DARK MODE")
    assert pred.best_cut.weight == 700
    assert pred.best_cut.family == "LiberationSans"


def test_coarse_to_fine_evaluates_fewer_candidates_than_baseline(catalog: FontCatalog) -> None:
    cut = catalog.cuts[0]
    img = _make_sample(cut.path, "Speed Check", size=28)
    b = BaselineFontMatcher(catalog).match(img, "Speed Check")
    imp = ImprovedFontMatcher(catalog, coarse_top_k=6).match(img, "Speed Check")
    assert imp.candidates_evaluated_fine <= 6
    assert imp.candidates_evaluated_fine < b.candidates_evaluated


def test_out_of_catalog_font_labeled_close_or_uncertain(catalog: FontCatalog) -> None:
    _, held_out = discover_default_fonts("/usr/share/fonts", include_held_out=False)
    ooc_path = next(p for p in held_out if "FreeMono" in p.name or "AdwaitaSans-Regular" in p.name)
    img = _make_sample(ooc_path, "SUMMER $59", size=30)
    pred = ImprovedFontMatcher(catalog).match(img, "SUMMER $59")
    assert pred.match_tier in ("Close match", "Uncertain")


def test_cli_runs_end_to_end(tmp_path: Path, catalog: FontCatalog) -> None:
    import json
    import subprocess

    cut = next(c for c in catalog.cuts if c.family == "NotoSans" and c.weight == 400 and not c.italic)
    sample_path = tmp_path / "cli_crop.png"
    _make_sample(cut.path, "Open Studio", size=30).save(sample_path)
    env = {"PYTHONPATH": str(ROOT / "src")}
    proc = subprocess.run(
        [sys.executable, "-m", "optical_ranker.cli", "--image", str(sample_path), "--text", "Open Studio"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    data = json.loads(proc.stdout)
    assert data["improved"]["family"] == "NotoSans"
    assert data["improved"]["weight"] == 400
