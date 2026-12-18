"""Font catalog discovery, metadata parsing, and cached glyph indexing."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .metrics import compute_tv_stroke_width

WEIGHT_MAP = {
    "thin": 100,
    "hairline": 100,
    "extralight": 200,
    "ultralight": 200,
    "light": 300,
    "regular": 400,
    "normal": 400,
    "book": 400,
    "medium": 500,
    "semibold": 600,
    "demibold": 600,
    "bold": 700,
    "extrabold": 800,
    "ultrabold": 800,
    "black": 900,
    "heavy": 900,
}


@dataclass(frozen=True)
class FontCut:
    """Represents a single servable .ttf/.otf font cut."""

    cut_id: str
    family: str
    weight: int
    italic: bool
    path: Path
    is_mono: bool = False
    stroke_ratio: float = 0.14
    stem_per_em: float = 0.09
    fill_density: float = 0.25
    probe_aspect: float = 1.0
    slant_deg: float = 0.0
    extra: dict = field(default_factory=dict, compare=False, repr=False)


def parse_font_filename(path: Path) -> tuple[str, int, bool]:
    """Infer font family, numeric CSS weight (100-900), and italic flag from filename."""
    stem = path.stem
    parts = stem.split("-", 1)
    if len(parts) == 2:
        family_raw, style_raw = parts
    else:
        # Handle names like LiberationSans-BoldItalic or FreeSansBoldOblique
        m = re.match(
            r"^([A-Za-z0-9]+?)(BoldItalic|BoldOblique|Bold|Italic|Oblique|Regular)$",
            stem,
        )
        if m:
            family_raw, style_raw = m.group(1), m.group(2)
        else:
            family_raw, style_raw = stem, "Regular"

    style_low = style_raw.lower()
    italic = ("italic" in style_low) or ("oblique" in style_low)
    cleaned = style_low.replace("italic", "").replace("oblique", "").strip("_- ")
    weight = WEIGHT_MAP.get(cleaned, 400) if cleaned else 400
    return family_raw, weight, italic


@lru_cache(maxsize=256)
def load_pil_font(path_str: str, size: int) -> ImageFont.FreeTypeFont:
    """Load and cache a FreeType font cut at integer pixel size."""
    return ImageFont.truetype(path_str, max(6, int(size)))


def render_text_mask(
    font_path: str | Path,
    text: str,
    font_size: int = 36,
    pad: int = 4,
) -> tuple[np.ndarray, tuple[int, int]]:
    """Render tight anti-aliased alpha mask [0, 1] for a given transcript and font."""
    font = load_pil_font(str(font_path), font_size)
    # Measure generous canvas first so ascenders/descenders/italics never clip
    est_w = max(64, int(len(text) * font_size * 1.15) + pad * 4)
    est_h = max(48, int(font_size * 2.2) + pad * 4)
    img = Image.new("L", (est_w, est_h), 0)
    draw = ImageDraw.Draw(img)
    draw.text((pad * 2, pad * 2), text, font=font, fill=255)
    arr = np.asarray(img, dtype=np.float32) / 255.0

    ys, xs = np.where(arr > 0.04)
    if len(ys) == 0 or len(xs) == 0:
        return np.zeros((16, 16), dtype=np.float32), (16, 16)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    tight = arr[y0:y1, x0:x1]
    return tight, (tight.shape[1], tight.shape[0])


def measure_stroke_width_ratio(mask: np.ndarray) -> float:
    """Estimate horizontal stroke thickness normalized by mask height."""
    binary = mask > 0.48
    h, w = binary.shape
    if h < 4 or w < 4:
        return 0.14
    runs: list[int] = []
    # Measure horizontal dark runs across central band (avoids serif tips at top/bottom)
    r_start = max(0, int(h * 0.18))
    r_end = min(h, int(h * 0.85))
    for row in binary[r_start:r_end]:
        in_run = False
        cur = 0
        for val in row:
            if val:
                cur += 1
                in_run = True
            elif in_run:
                runs.append(cur)
                cur = 0
                in_run = False
        if in_run:
            runs.append(cur)
    if not runs:
        return 0.14
    # Lower 40th-60th percentile captures true stem thickness rather than wide crossbars
    stem_px = float(np.percentile(runs, 45))
    return float(stem_px / max(1.0, float(h)))


def _measure_font_cut_signature(path: Path) -> tuple[bool, float, float, float, float]:
    """Compute canonical reference signatures for a font cut once at index build time."""
    probe = "Hamburgefonstiv"
    probe_size = 40
    mask, (w, h) = render_text_mask(path, probe, font_size=probe_size)
    tv_w = compute_tv_stroke_width(mask)
    stroke_ratio = float(tv_w / max(1.0, float(h)))
    stem_per_em = float(tv_w / float(probe_size))
    fill_density = float(mask.mean())
    probe_aspect = float(w / max(1.0, float(h)))

    f40 = load_pil_font(str(path), probe_size)
    w_i = float(f40.getlength("iiii"))
    w_m = float(f40.getlength("MMMM"))
    is_mono = abs(w_m - w_i) / max(1.0, w_m) < 0.08
    return is_mono, stroke_ratio, stem_per_em, fill_density, probe_aspect


class FontCatalog:
    """In-memory indexed font catalog supporting fast coarse pruning and rendering."""

    def __init__(self, cuts: list[FontCut]):
        self.cuts = cuts

    @classmethod
    def from_paths(cls, font_paths: list[Path]) -> "FontCatalog":
        cuts: list[FontCut] = []
        for path in sorted(font_paths):
            family, weight, italic = parse_font_filename(path)
            is_mono, stroke_ratio, stem_per_em, fill_density, probe_aspect = _measure_font_cut_signature(path)
            cut_id = f"{family}-{weight}{'-italic' if italic else ''}"
            cuts.append(
                FontCut(
                    cut_id=cut_id,
                    family=family,
                    weight=weight,
                    italic=italic,
                    path=path,
                    is_mono=is_mono,
                    stroke_ratio=stroke_ratio,
                    stem_per_em=stem_per_em,
                    fill_density=fill_density,
                    probe_aspect=probe_aspect,
                )
            )
        return cls(cuts)

    def __len__(self) -> int:
        return len(self.cuts)


DEFAULT_CATALOG_FAMILIES = (
    "NotoSans-",
    "NotoSerif-",
    "NotoSansMono-",
    "LiberationSans",
    "LiberationSerif",
    "LiberationMono",
    "FreeSans",
    "FreeSerif",
    "Hack-",
)

HELD_OUT_FAMILIES = (
    "AdwaitaSans",
    "AdwaitaMono",
    "FreeMono",
    "NotoSerifDisplay-",
)


def discover_default_fonts(
    fonts_dir: str | Path = "/usr/share/fonts",
    include_held_out: bool = False,
) -> tuple[list[Path], list[Path]]:
    """Discover curated in-catalog Latin fonts and held-out out-of-catalog fonts."""
    root = Path(fonts_dir)
    if not root.exists():
        return [], []
    all_files = sorted(list(root.rglob("*.ttf")) + list(root.rglob("*.otf")))
    in_catalog: list[Path] = []
    held_out: list[Path] = []
    for p in all_files:
        name = p.name
        if any(name.startswith(pref) for pref in DEFAULT_CATALOG_FAMILIES):
            in_catalog.append(p)
        elif any(name.startswith(pref) for pref in HELD_OUT_FAMILIES):
            held_out.append(p)
    if include_held_out:
        return in_catalog + held_out, held_out
    return in_catalog, held_out
