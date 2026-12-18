"""Baseline brute-force optical font matcher (reproduces O(N) latency and weight drift)."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .catalog import FontCatalog, FontCut, render_text_mask
from .features import extract_baseline_otsu_tight
from .metrics import compute_mask_iou, compute_ncc, compute_ssim


@dataclass(frozen=True)
class BaselinePrediction:
    """Prediction output from the naive brute-force baseline matcher."""

    best_cut: FontCut
    score: float
    ssim: float
    candidates_evaluated: int
    latency_ms: float
    top_k: list[tuple[FontCut, float]]


def _resize_mask(mask: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Resize float [0, 1] mask to exact target (W, H) via bilinear interpolation."""
    pil = Image.fromarray(np.clip(mask * 255.0, 0, 255).astype(np.uint8), mode="L")
    resized = pil.resize((max(1, target_w), max(1, target_h)), Image.Resampling.BILINEAR)
    return np.asarray(resized, dtype=np.float32) / 255.0


class BaselineFontMatcher:
    """Naive baseline: Otsu foreground + linear brute-force scan with IoU/NCC."""

    def __init__(self, catalog: FontCatalog):
        self.catalog = catalog

    def match(self, image: Image.Image | np.ndarray, transcript: str) -> BaselinePrediction:
        t0 = time.perf_counter()
        q_mask, q_h, q_w = extract_baseline_otsu_tight(image)
        render_size = max(12, int(round(q_h * 1.15)))

        scored: list[tuple[FontCut, float, float]] = []
        for cut in self.catalog.cuts:
            cand_mask, _ = render_text_mask(cut.path, transcript, font_size=render_size)
            aligned = _resize_mask(cand_mask, q_w, q_h)
            iou = compute_mask_iou(q_mask, aligned)
            ncc = max(0.0, compute_ncc(q_mask, aligned))
            ssim = compute_ssim(q_mask, aligned)
            score = 0.55 * iou + 0.45 * ncc
            scored.append((cut, float(score), float(ssim)))

        scored.sort(key=lambda item: item[1], reverse=True)
        best_cut, best_score, best_ssim = scored[0]
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return BaselinePrediction(
            best_cut=best_cut,
            score=best_score,
            ssim=best_ssim,
            candidates_evaluated=len(self.catalog.cuts),
            latency_ms=float(latency_ms),
            top_k=[(c, s) for c, s, _ in scored[:5]],
        )
