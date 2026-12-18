"""Image, mask, gradient, and typography similarity metrics."""

from __future__ import annotations

import numpy as np


def compute_mask_iou(a: np.ndarray, b: np.ndarray) -> float:
    """Compute binary Jaccard IoU between two [0, 1] or boolean arrays of equal shape."""
    a_bool = a > 0.5
    b_bool = b > 0.5
    inter = int(np.logical_and(a_bool, b_bool).sum())
    union = int(np.logical_or(a_bool, b_bool).sum())
    if union == 0:
        return 0.0
    return float(inter / union)


def compute_soft_dice(a: np.ndarray, b: np.ndarray) -> float:
    """Compute continuous Dice similarity between two float [0, 1] masks."""
    a_f = np.clip(a.astype(np.float32), 0.0, 1.0)
    b_f = np.clip(b.astype(np.float32), 0.0, 1.0)
    denom = float(a_f.sum() + b_f.sum())
    if denom < 1e-6:
        return 0.0
    return float(2.0 * np.sum(a_f * b_f) / denom)


def sobel_gradients(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Compute 3x3 Sobel x and y gradients on a float32 2D array."""
    p = np.pad(img.astype(np.float32), 1, mode="edge")
    gx = (
        (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    )
    gy = (
        (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    )
    return gx, gy


def compute_gradient_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute edge-orientation cosine similarity weighted by edge magnitude."""
    gx_a, gy_a = sobel_gradients(a)
    gx_b, gy_b = sobel_gradients(b)
    mag_a = np.hypot(gx_a, gy_a)
    mag_b = np.hypot(gx_b, gy_b)
    # Cosine alignment of gradient vectors weighted by combined edge energy
    dot = np.sum(gx_a * gx_b + gy_a * gy_b)
    norm = float(np.sqrt(np.sum(mag_a ** 2) * np.sum(mag_b ** 2)))
    if norm < 1e-6:
        return 0.0
    return float(max(0.0, dot / norm))


def compute_ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Compute global structural similarity (SSIM) on normalized [0, 1] 2D arrays."""
    x = a.astype(np.float64)
    y = b.astype(np.float64)
    c1 = 0.01 ** 2
    c2 = 0.03 ** 2
    mu_x = float(x.mean())
    mu_y = float(y.mean())
    var_x = float(x.var())
    var_y = float(y.var())
    cov = float(np.mean((x - mu_x) * (y - mu_y)))
    num = (2.0 * mu_x * mu_y + c1) * (2.0 * cov + c2)
    den = (mu_x ** 2 + mu_y ** 2 + c1) * (var_x + var_y + c2)
    if den < 1e-12:
        return 0.0
    return float(np.clip(num / den, -1.0, 1.0))


def compute_ncc(a: np.ndarray, b: np.ndarray) -> float:
    """Compute zero-mean normalized cross-correlation in [-1, 1]."""
    x = a.astype(np.float32) - float(a.mean())
    y = b.astype(np.float32) - float(b.mean())
    denom = float(np.sqrt(np.sum(x * x) * np.sum(y * y)))
    if denom < 1e-6:
        return 0.0
    return float(np.sum(x * y) / denom)


def compute_tv_stroke_width(alpha: np.ndarray) -> float:
    """Estimate sub-pixel stroke width via ink-mass to total-variation ratio.

    Conserves ink mass under anti-aliasing and small-scale quantization (8-14px),
    avoiding discrete 1px-vs-2px rounding jumps.
    """
    a = np.clip(alpha.astype(np.float32), 0.0, 1.0)
    dx = float(np.abs(np.diff(a, axis=1, prepend=0.0, append=0.0)).sum())
    dy = float(np.abs(np.diff(a, axis=0, prepend=0.0, append=0.0)).sum())
    mass = float(a.sum())
    if mass < 1e-3:
        return 1.0
    w_x = (2.0 * mass) / max(1e-3, dx)
    w_y = (2.0 * mass) / max(1e-3, dy)
    return float(0.65 * w_x + 0.35 * w_y)
