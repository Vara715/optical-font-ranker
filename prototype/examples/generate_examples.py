"""Deterministic generator for realistic text crop examples and benchmark cases."""

from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from optical_ranker.catalog import discover_default_fonts, parse_font_filename  # noqa: E402


@dataclass(frozen=True)
class BenchmarkSample:
    sample_id: str
    bucket: str
    transcript: str
    font_path: str
    true_family: str
    true_weight: int
    true_italic: bool
    in_catalog: bool
    image_path: str


def _render_crop(
    font_path: str,
    text: str,
    font_size: int,
    bg_rgb: tuple[int, int, int],
    fg_rgb: tuple[int, int, int],
    blur_radius: float = 0.0,
    jpeg_quality: int | None = None,
    noise_std: float = 0.0,
    gradient: bool = False,
    seed: int = 42,
) -> Image.Image:
    font = ImageFont.truetype(font_path, font_size)
    dummy = Image.new("RGB", (10, 10))
    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=font)
    tw = max(16, bbox[2] - bbox[0])
    th = max(12, bbox[3] - bbox[1])
    pad_x = max(8, font_size // 2)
    pad_y = max(6, font_size // 2)
    w = tw + pad_x * 2
    h = th + pad_y * 2

    if gradient:
        xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
        ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
        base = np.array(bg_rgb, dtype=np.float32)[None, None, :]
        shift = np.clip(base + (xs * 26.0 - 13.0) + (ys * 18.0 - 9.0), 0, 255).astype(np.uint8)
        img = Image.fromarray(np.broadcast_to(shift, (h, w, 3)).copy(), mode="RGB")
    else:
        img = Image.new("RGB", (w, h), bg_rgb)

    draw = ImageDraw.Draw(img)
    draw.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=font, fill=fg_rgb)

    if blur_radius > 0.0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    if noise_std > 0.0:
        rng = np.random.default_rng(seed)
        arr = np.asarray(img, dtype=np.float32)
        arr = np.clip(arr + rng.normal(0.0, noise_std, size=arr.shape), 0, 255).astype(np.uint8)
        img = Image.fromarray(arr, mode="RGB")

    if jpeg_quality is not None:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=jpeg_quality)
        buf.seek(0)
        img = Image.open(buf).convert("RGB")

    return img


def build_dataset(out_dir: Path) -> list[BenchmarkSample]:
    in_dir = out_dir / "inputs"
    in_dir.mkdir(parents=True, exist_ok=True)

    in_paths, held_out_paths = discover_default_fonts("/usr/share/fonts", include_held_out=False)
    by_name = {p.name: p for p in in_paths}
    held_by_name = {p.name: p for p in held_out_paths}

    transcripts = [
        "SUMMER $59",
        "Archive Edition",
        "Invoice #4082",
        "Open Studio",
        "25% OFF",
        "Typography",
    ]

    # Pick representative fonts across Sans, Serif, Mono, Regular, Light, Medium, Bold, Italic
    in_catalog_specs = [
        "NotoSans-Regular.ttf",
        "NotoSans-Bold.ttf",
        "NotoSans-Medium.ttf",
        "NotoSans-Light.ttf",
        "NotoSans-Italic.ttf",
        "NotoSerif-Regular.ttf",
        "NotoSerif-Bold.ttf",
        "LiberationSans-Regular.ttf",
        "LiberationSans-Bold.ttf",
        "LiberationSerif-Regular.ttf",
        "LiberationMono-Regular.ttf",
        "FreeSans.otf",
        "FreeSerif.otf",
        "Hack-Regular.ttf",
    ]
    in_fonts = [by_name[n] for n in in_catalog_specs if n in by_name]

    held_specs = [
        "AdwaitaSans-Regular.ttf",
        "AdwaitaSans-Italic.ttf",
        "AdwaitaMono-Regular.ttf",
        "AdwaitaMono-Bold.ttf",
        "FreeMono.otf",
        "NotoSerifDisplay-Regular.ttf",
        "NotoSerifDisplay-Bold.ttf",
    ]
    out_fonts = [held_by_name[n] for n in held_specs if n in held_by_name]

    samples: list[BenchmarkSample] = []
    idx = 0

    # Bucket 1: Clean digital UI / posters (12 samples)
    for k in range(12):
        fp = in_fonts[k % len(in_fonts)]
        txt = transcripts[k % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        bg = (248, 246, 241) if k % 2 == 0 else (20, 23, 30)
        fg = (18, 20, 26) if k % 2 == 0 else (242, 244, 248)
        img = _render_crop(str(fp), txt, 28 + (k % 3) * 6, bg, fg, seed=100 + k)
        out_p = in_dir / f"{idx:02d}_clean_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "clean_digital", txt, str(fp), fam, wt, it, True, str(out_p)))
        idx += 1

    # Bucket 2: Small UI text (10-13 px) — tests scale-adaptive core (10 samples)
    for k in range(10):
        fp = in_fonts[k % len(in_fonts)]
        txt = transcripts[(k + 1) % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        img = _render_crop(str(fp), txt, 11 + (k % 3), (255, 255, 255), (25, 28, 35), seed=200 + k)
        out_p = in_dir / f"{idx:02d}_small_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "small_ui", txt, str(fp), fam, wt, it, True, str(out_p)))
        idx += 1

    # Bucket 3: JPEG compressed posters/menus (Q=28..45) (10 samples)
    for k in range(10):
        fp = in_fonts[k % len(in_fonts)]
        txt = transcripts[(k + 2) % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        img = _render_crop(str(fp), txt, 26, (244, 238, 224), (24, 22, 20), jpeg_quality=28 + (k % 4) * 5, seed=300 + k)
        out_p = in_dir / f"{idx:02d}_jpeg_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "jpeg_compressed", txt, str(fp), fam, wt, it, True, str(out_p)))
        idx += 1

    # Bucket 4: Camera blur + sensor noise (10 samples)
    for k in range(10):
        fp = in_fonts[k % len(in_fonts)]
        txt = transcripts[(k + 3) % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        img = _render_crop(
            str(fp), txt, 30, (245, 243, 238), (28, 28, 32),
            blur_radius=0.85 + (k % 3) * 0.25, noise_std=4.5, seed=400 + k,
        )
        out_p = in_dir / f"{idx:02d}_blur_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "camera_blur", txt, str(fp), fam, wt, it, True, str(out_p)))
        idx += 1

    # Bucket 5: Textured / gradient low-contrast surfaces (10 samples)
    for k in range(10):
        fp = in_fonts[k % len(in_fonts)]
        txt = transcripts[(k + 4) % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        bg = (224, 214, 196) if k % 2 == 0 else (36, 44, 58)
        fg = (76, 70, 62) if k % 2 == 0 else (188, 196, 212)
        img = _render_crop(
            str(fp), txt, 28, bg, fg,
            blur_radius=0.5, noise_std=7.5, gradient=True, seed=500 + k,
        )
        out_p = in_dir / f"{idx:02d}_textured_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "textured_low_contrast", txt, str(fp), fam, wt, it, True, str(out_p)))
        idx += 1

    # Bucket 6: Out-of-catalog held-out fonts (8 samples) — evaluates Exact vs Close match calibration
    for k in range(8):
        fp = out_fonts[k % len(out_fonts)]
        txt = transcripts[k % len(transcripts)]
        fam, wt, it = parse_font_filename(fp)
        img = _render_crop(str(fp), txt, 30, (250, 249, 245), (20, 22, 28), seed=600 + k)
        out_p = in_dir / f"{idx:02d}_ooc_{fam}_{wt}.png"
        img.save(out_p)
        samples.append(BenchmarkSample(f"s{idx:02d}", "out_of_catalog", txt, str(fp), fam, wt, it, False, str(out_p)))
        idx += 1

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps([s.__dict__ for s in samples], indent=2))
    return samples


if __name__ == "__main__":
    ex_dir = ROOT / "examples"
    built = build_dataset(ex_dir)
    print(f"Generated {len(built)} deterministic samples in {ex_dir / 'inputs'}")
