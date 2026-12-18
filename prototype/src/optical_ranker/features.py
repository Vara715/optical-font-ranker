"""Background-aware ink extraction, scale-adaptive stroke-core analysis, and slant estimation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from .metrics import compute_tv_stroke_width


@dataclass(frozen=True)
class QueryFeatures:
    """Normalized visual and typographic features extracted from a text image crop."""

    soft_alpha: np.ndarray
    tight_alpha: np.ndarray
    core_mask: np.ndarray
    height_px: int
    width_px: int
    aspect_ratio: float
    stroke_ratio: float
    core_fill_density: float
    halo_fraction: float
    blur_score: float
    is_italic: bool
    slant_shear: float
    dark_on_light: bool


def to_grayscale_float(image: Image.Image | np.ndarray) -> np.ndarray:
    """Convert PIL Image or NumPy array to float32 grayscale in [0, 1]."""
    if isinstance(image, Image.Image):
        arr = np.asarray(image.convert("L"), dtype=np.float32) / 255.0
        return arr
    arr = np.asarray(image, dtype=np.float32)
    if arr.ndim == 3:
        arr = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    if arr.max() > 1.5:
        arr = arr / 255.0
    return np.clip(arr, 0.0, 1.0)


def otsu_threshold(gray: np.ndarray) -> float:
    """Compute classic global Otsu threshold on [0, 1] grayscale image."""
    hist, bin_edges = np.histogram(gray.ravel(), bins=256, range=(0.0, 1.0))
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total < 1.0:
        return 0.5
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    weight1 = np.cumsum(hist)
    weight2 = total - weight1
    mean1 = np.cumsum(hist * bin_centers) / np.maximum(weight1, 1e-12)
    mean2 = (np.cumsum((hist * bin_centers)[::-1]) / np.maximum(weight2[::-1], 1e-12))[::-1]
    between = weight1[:-1] * weight2[1:] * (mean1[:-1] - mean2[1:]) ** 2
    idx = int(np.argmax(between))
    return float(bin_centers[idx])


def _erode4(mask: np.ndarray) -> np.ndarray:
    """Fast 4-connected morphological erosion without external OpenCV dependency."""
    p = np.pad(mask, 1, mode="constant", constant_values=False)
    return mask & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]


def _estimate_slant_shear(tight_alpha: np.ndarray) -> tuple[float, bool]:
    """Estimate italic slant via vectorized horizontal shear projection variance."""
    h, w = tight_alpha.shape
    if h < 8 or w < 8:
        return 0.0, False
    ys = np.arange(h, dtype=np.float32) - (h - 1) / 2.0
    xs_base = np.arange(w, dtype=np.int32)[None, :]
    shears = (-0.12, -0.05, 0.0, 0.08, 0.16, 0.22, 0.28)
    scores: dict[float, float] = {}
    best_shear = 0.0
    best_var = -1.0
    for sh in shears:
        dxs = np.rint(sh * ys).astype(np.int32)[:, None]
        src_x = xs_base - dxs
        valid = (src_x >= 0) & (src_x < w)
        clipped = np.clip(src_x, 0, w - 1)
        row_idx = np.arange(h, dtype=np.int32)[:, None]
        shifted = np.where(valid, tight_alpha[row_idx, clipped], 0.0)
        var = float(np.var(shifted.sum(axis=0)))
        scores[sh] = var
        if var > best_var:
            best_var = var
            best_shear = sh

    upright_var = scores[0.0]
    is_italic = (best_shear >= 0.14) and (best_var > upright_var * 1.07)
    return float(best_shear), bool(is_italic)


def _estimate_laplacian_sharpness(gray: np.ndarray) -> float:
    """Measure normalized Laplacian variance (lower values indicate blur)."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 1.0
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * gray[1:-1, 1:-1]
    )
    return float(np.var(lap))


def extract_query_features(image: Image.Image | np.ndarray) -> QueryFeatures:
    """Extract normalized foreground alpha, scale-adaptive stroke core, and geometry."""
    gray = to_grayscale_float(image)
    h_img, w_img = gray.shape

    # Estimate background from 2px perimeter ring (robust against interior text coverage)
    pad = min(2, max(1, min(h_img, w_img) // 8))
    border = np.concatenate(
        [
            gray[:pad, :].ravel(),
            gray[-pad:, :].ravel(),
            gray[:, :pad].ravel(),
            gray[:, -pad:].ravel(),
        ]
    )
    bg_val = float(np.median(border))
    p3 = float(np.percentile(gray, 3))
    p97 = float(np.percentile(gray, 97))
    dark_on_light = abs(bg_val - p3) >= abs(p97 - bg_val)

    diff = np.maximum(0.0, bg_val - gray) if dark_on_light else np.maximum(0.0, gray - bg_val)

    # Background noise floor from outer border MAD so textured paper doesn't leak into alpha
    border_diff = np.abs(border - bg_val)
    noise_floor = float(np.percentile(border_diff, 90)) * 1.25
    active = diff[diff > noise_floor]
    peak = float(np.percentile(active, 96)) if active.size > 12 else float(diff.max())
    denom = max(0.06, peak - noise_floor)
    soft_alpha = np.clip((diff - noise_floor) / denom, 0.0, 1.0).astype(np.float32)

    # Compute blur/halo metrics
    fg_loose = soft_alpha > 0.25
    fg_mid = soft_alpha > 0.48
    halo_pixels = int(np.logical_and(soft_alpha > 0.22, soft_alpha < 0.72).sum())
    mid_count = max(1, int(fg_mid.sum()))
    halo_fraction = float(halo_pixels / mid_count)
    blur_score = _estimate_laplacian_sharpness(gray)

    # Adaptive ink threshold: raise threshold slightly under heavy blur halo to prevent stroke inflation
    is_blurred = (halo_fraction > 0.85) or (blur_score < 0.012)
    ink_thresh = 0.44 if is_blurred else 0.25
    fg_tight = soft_alpha > ink_thresh
    ys, xs = np.where(fg_tight)
    if len(ys) == 0 or len(xs) == 0:
        ys, xs = np.where(soft_alpha > 0.20)
    if len(ys) == 0 or len(xs) == 0:
        empty = np.zeros((16, 16), dtype=np.float32)
        return QueryFeatures(
            soft_alpha=soft_alpha,
            tight_alpha=empty,
            core_mask=empty > 0.5,
            height_px=16,
            width_px=16,
            aspect_ratio=1.0,
            stroke_ratio=0.14,
            core_fill_density=0.25,
            halo_fraction=halo_fraction,
            blur_score=blur_score,
            is_italic=False,
            slant_shear=0.0,
            dark_on_light=dark_on_light,
        )

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    tight_alpha = soft_alpha[y0:y1, x0:x1]
    h_box, w_box = tight_alpha.shape

    # Scale-adaptive stroke-core extraction & continuous sub-pixel TV stroke width
    if h_box >= 16:
        base_bin = tight_alpha > 0.48
        eroded = _erode4(base_bin)
        core_mask = (tight_alpha > 0.56) if eroded.sum() >= 0.15 * max(1, base_bin.sum()) else base_bin
        # Under camera blur, gamma-sharpen (>1.0) suppresses Gaussian blur skirts without hard clipping
        stroke_src = np.power(tight_alpha, 1.55) if is_blurred else tight_alpha
    else:
        pos = tight_alpha[tight_alpha > 0.25]
        high_th = float(np.percentile(pos, 42)) if pos.size > 4 else 0.52
        core_mask = tight_alpha > max(0.45, high_th)
        # Small 10-15px strokes carry wide AA skirts relative to 1px stem; mild gamma=1.25 normalizes AA halo
        stroke_src = np.power(tight_alpha, 1.25)

    stroke_ratio = float(compute_tv_stroke_width(stroke_src) / max(1.0, float(h_box)))

    slant_shear, is_italic = _estimate_slant_shear(tight_alpha)
    return QueryFeatures(
        soft_alpha=soft_alpha,
        tight_alpha=tight_alpha,
        core_mask=core_mask,
        height_px=h_box,
        width_px=w_box,
        aspect_ratio=float(w_box / max(1.0, float(h_box))),
        stroke_ratio=stroke_ratio,
        core_fill_density=float(tight_alpha.mean()),
        halo_fraction=halo_fraction,
        blur_score=blur_score,
        is_italic=is_italic,
        slant_shear=slant_shear,
        dark_on_light=dark_on_light,
    )


def extract_baseline_otsu_tight(image: Image.Image | np.ndarray) -> tuple[np.ndarray, int, int]:
    """Naive baseline foreground extractor using global Otsu thresholding."""
    gray = to_grayscale_float(image)
    h_img, w_img = gray.shape
    pad = min(2, max(1, min(h_img, w_img) // 8))
    border = np.concatenate(
        [
            gray[:pad, :].ravel(),
            gray[-pad:, :].ravel(),
            gray[:, :pad].ravel(),
            gray[:, -pad:].ravel(),
        ]
    )
    bg_val = float(np.median(border))
    th = otsu_threshold(gray)
    dark_on_light = bg_val > th
    binary = (gray < th) if dark_on_light else (gray > th)
    ys, xs = np.where(binary)
    if len(ys) == 0 or len(xs) == 0:
        return np.zeros((16, 16), dtype=np.float32), 16, 16
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    tight = binary[y0:y1, x0:x1].astype(np.float32)
    return tight, tight.shape[0], tight.shape[1]
