"""Improved Two-Stage Coarse-to-Fine Optical Font & Weight Similarity Ranker."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .catalog import FontCatalog, FontCut, load_pil_font, render_text_mask
from .features import QueryFeatures, extract_query_features
from .metrics import compute_gradient_similarity, compute_soft_dice, compute_ssim, compute_tv_stroke_width


@dataclass(frozen=True)
class RankedCandidate:
    """Detailed verification result for a single candidate font cut."""

    cut: FontCut
    composite_score: float
    soft_dice: float
    gradient_sim: float
    stroke_agreement: float
    ssim: float
    coarse_distance: float


@dataclass(frozen=True)
class MatchPrediction:
    """Structured prediction output including Exact vs Close match disclosure."""

    best_cut: FontCut
    match_tier: str  # "Exact match" | "Close match" | "Uncertain"
    confidence: float
    margin_vs_second_family: float
    query_stroke_ratio: float
    query_is_italic: bool
    candidates_evaluated_coarse: int
    candidates_evaluated_fine: int
    latency_ms: float
    top_k: list[RankedCandidate]


def _resize_float(mask: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    pil = Image.fromarray(np.clip(mask * 255.0, 0, 255).astype(np.uint8), mode="L")
    resized = pil.resize((max(1, target_w), max(1, target_h)), Image.Resampling.BILINEAR)
    return np.asarray(resized, dtype=np.float32) / 255.0


def _best_subpixel_alignment(
    q_alpha: np.ndarray,
    c_mask: np.ndarray,
) -> tuple[float, float, float]:
    """Search +-1px offsets to maximize Soft Dice + Gradient Similarity without blur drift."""
    qh, qw = q_alpha.shape
    best_dice = -1.0
    best_grad = 0.0
    best_ssim = 0.0
    base_aligned = _resize_float(c_mask, qw, qh)

    for dy, dx in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        shifted = np.zeros_like(base_aligned)
        sy0 = max(0, dy)
        sy1 = min(qh, qh + dy)
        cy0 = max(0, -dy)
        cy1 = cy0 + (sy1 - sy0)
        sx0 = max(0, dx)
        sx1 = min(qw, qw + dx)
        cx0 = max(0, -dx)
        cx1 = cx0 + (sx1 - sx0)
        if sy1 > sy0 and sx1 > sx0:
            shifted[sy0:sy1, sx0:sx1] = base_aligned[cy0:cy1, cx0:cx1]
        dice = compute_soft_dice(q_alpha, shifted)
        if dice > best_dice:
            best_dice = dice
            best_grad = compute_gradient_similarity(q_alpha, shifted)
            best_ssim = compute_ssim(q_alpha, shifted)

    return float(best_dice), float(best_grad), float(best_ssim)


class ImprovedFontMatcher:
    """Two-stage coarse-to-fine matcher with scale-adaptive weight-drift protection."""

    def __init__(
        self,
        catalog: FontCatalog,
        coarse_top_k: int = 10,
        exact_score_threshold: float = 0.745,
        exact_grad_threshold: float = 0.58,
    ):
        self.catalog = catalog
        self.coarse_top_k = max(3, coarse_top_k)
        self.exact_score_threshold = exact_score_threshold
        self.exact_grad_threshold = exact_grad_threshold

    def _coarse_score_cut(
        self,
        qf: QueryFeatures,
        cut: FontCut,
        transcript: str,
        est_size: int,
    ) -> tuple[float, float]:
        """Compute fast geometry + weight-guarded distance without pixel rendering."""
        font = load_pil_font(str(cut.path), est_size)
        bbox = font.getbbox(transcript)
        adv_w = max(1.0, float(bbox[2] - bbox[0]))
        adv_h = max(1.0, float(bbox[3] - bbox[1]))
        cand_aspect = adv_w / adv_h
        aspect_dist = abs(cand_aspect - qf.aspect_ratio) / max(0.5, qf.aspect_ratio)

        # Normalize expected stroke ratio to the exact transcript bounding height
        expected_sr = float((cut.stem_per_em * est_size) / adv_h)

        # Asymmetric upward weight guard: penalize jumping to heavier weight under blur/small text
        blur_suspected = (qf.halo_fraction > 0.75) or (qf.height_px < 16) or (qf.blur_score < 0.01)
        s_diff = expected_sr - qf.stroke_ratio
        if s_diff > 0 and blur_suspected:
            stroke_dist = (s_diff * 1.45) / max(0.04, qf.stroke_ratio)
        else:
            stroke_dist = abs(s_diff) / max(0.04, qf.stroke_ratio)

        density_dist = abs(cut.fill_density - qf.core_fill_density)
        italic_penalty = 0.0 if (cut.italic == qf.is_italic) else 0.75
        dist = float(
            0.44 * stroke_dist
            + 0.30 * aspect_dist
            + 0.12 * density_dist
            + italic_penalty
        )
        return dist, expected_sr

    def match(self, image: Image.Image | np.ndarray, transcript: str) -> MatchPrediction:
        t0 = time.perf_counter()
        qf = extract_query_features(image)
        est_size = max(10, int(round(qf.height_px * 1.18)))

        # Stage 1: Coarse typographic funnel across catalog metadata
        coarse_ranked = []
        for cut in self.catalog.cuts:
            c_dist, exp_sr = self._coarse_score_cut(qf, cut, transcript, est_size)
            coarse_ranked.append((cut, c_dist, exp_sr))
        coarse_ranked.sort(key=lambda item: item[1])
        shortlist = coarse_ranked[: min(self.coarse_top_k, len(coarse_ranked))]

        # Stage 2: Fine sub-pixel alignment + gradient & stroke-width verification
        render_size = max(10, int(round(qf.height_px * (1.05 if qf.height_px < 16 else 1.15))))
        blur_suspected = (qf.halo_fraction > 0.85) or (qf.blur_score < 0.012)
        q_target = np.power(qf.tight_alpha, 1.45) if blur_suspected else qf.tight_alpha

        candidates: list[RankedCandidate] = []
        for cut, c_dist, _ in shortlist:
            cand_mask, (_, ch) = render_text_mask(cut.path, transcript, font_size=render_size)
            dice, grad_sim, ssim = _best_subpixel_alignment(q_target, cand_mask)

            cand_sr = compute_tv_stroke_width(cand_mask) / max(1.0, float(ch))
            diff = cand_sr - qf.stroke_ratio
            eff_diff = diff * 1.40 if (diff > 0 and blur_suspected) else abs(diff)
            stroke_agree = float(math.exp(-eff_diff / 0.055))

            italic_factor = 1.0 if (cut.italic == qf.is_italic) else 0.72
            composite = italic_factor * (
                0.42 * dice + 0.36 * grad_sim + 0.22 * stroke_agree
            )
            candidates.append(
                RankedCandidate(
                    cut=cut,
                    composite_score=float(composite),
                    soft_dice=dice,
                    gradient_sim=grad_sim,
                    stroke_agreement=stroke_agree,
                    ssim=ssim,
                    coarse_distance=c_dist,
                )
            )

        candidates.sort(key=lambda r: r.composite_score, reverse=True)
        best = candidates[0]

        # Margin against top runner-up from a *different* font family
        second_fam_score = 0.0
        for cand in candidates[1:]:
            if cand.cut.family != best.cut.family:
                second_fam_score = cand.composite_score
                break
        margin = float(best.composite_score - second_fam_score)

        # Calibrated Exact vs Close disclosure
        if (
            best.composite_score >= self.exact_score_threshold
            and best.gradient_sim >= self.exact_grad_threshold
        ):
            tier = "Exact match"
        elif best.composite_score >= 0.45:
            tier = "Close match"
        else:
            tier = "Uncertain"

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return MatchPrediction(
            best_cut=best.cut,
            match_tier=tier,
            confidence=float(best.composite_score),
            margin_vs_second_family=margin,
            query_stroke_ratio=qf.stroke_ratio,
            query_is_italic=qf.is_italic,
            candidates_evaluated_coarse=len(self.catalog.cuts),
            candidates_evaluated_fine=len(shortlist),
            latency_ms=float(latency_ms),
            top_k=candidates[:5],
        )
