# Optical Font & Weight Similarity Ranker (Prototype)

A lightweight, reproducible prototype addressing **regular-to-bold weight drift**, **coarse-to-fine pruning latency**, and **Exact vs. Close match calibration** in flattened-image typography matching.

## Why This Matters for TypeInPic
TypeInPic's optical pipeline replaces text inside flattened images using verified font binaries instead of diffusion redraws. As documented in TypeInPic's engineering notes (`typeinpic.com/blog/how-optical-font-matching-works`), two recurring bottlenecks govern perceived visual quality and responsiveness:
1. **Weight Drift (400 Regular -> 600/700 Bold):** Global thresholding (Otsu) over anti-aliased, JPEG-compressed, or Gaussian-blurred crops inflates foreground ink masks, causing pixel-IoU/NCC matchers to pick heavier weights (`500`/`700`/`900`) over `400 Regular`.
2. **Linear Catalog Scan Latency & Match Honesty:** Brute-force rasterizing every font cut scales linearly (`O(N)`) with catalog size, while proprietary/unseen fonts require calibrated thresholds to avoid falsely labeling a substitute as an `"Exact match"`.

## Architecture
- **`src/optical_ranker/catalog.py`**: Discovers servable `.ttf`/`.otf` cuts, parses family/weight/italic metadata, and caches canonical geometric signatures (`stem_per_em`, `is_mono`, `fill_density`).
- **`src/optical_ranker/features.py`**: Border-ring background estimation (handles dark-on-light and light-on-dark), noise-floor alpha normalization, blur/halo detection, scale-adaptive stroke-core thresholding (protects 10–15px small UI text from destructive 3x3 erosion), vectorized italic shear detection, and continuous **total-variation (TV) sub-pixel stroke-width estimation**.
- **`src/optical_ranker/baseline.py`**: Baseline naive optical matcher (global Otsu foreground + linear full-catalog template IoU/NCC).
- **`src/optical_ranker/improved.py`**:
  - **Stage 1 (Coarse Funnel):** Microsecond advance-width bounding-box check (`getbbox`) + slant match + asymmetric blur-guarded stroke-width filter prunes 54 cuts down to top-10 candidates (`~81%` search reduction).
  - **Stage 2 (Fine Verification):** ±1 px sub-pixel alignment optimizing **Soft Dice**, **Sobel Gradient Orientation Cosine Similarity**, and **Transcript-Matched TV Stroke-Width Agreement**, with calibrated `"Exact match"` / `"Close match"` / `"Uncertain"` disclosure.
- **`src/optical_ranker/metrics.py`**: IoU, Soft Dice, Sobel gradient cosine similarity, global SSIM, NCC, and continuous TV stroke-width (`2 * mass / total_variation`).

## Setup & Dependencies
Requires Python 3.10+ and real system `.ttf`/`.otf` font binaries (tested with `/usr/share/fonts` containing 54 in-catalog Latin cuts + held-out out-of-catalog cuts on Linux).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Dependencies (`requirements.txt`):
- `numpy>=1.26.0`
- `pillow>=10.0.0`
- `pytest>=8.0.0`

## Usage

### 1. Run CLI on Any Text Crop
```bash
PYTHONPATH=src python3 -m optical_ranker.cli \
  --image examples/inputs/22_jpeg_NotoSans_400.png \
  --text "Invoice #4082" \
  --mode both
```

### 2. Regenerate Sample Inputs & Run Full Benchmark
```bash
python3 examples/generate_examples.py
python3 benchmarks/run_benchmark.py
```
This evaluates 60 deterministic samples across 6 buckets (`clean_digital`, `small_ui`, `jpeg_compressed`, `camera_blur`, `textured_low_contrast`, `out_of_catalog`), writing full JSON metrics to `benchmarks/results.json` and visual side-by-side comparison PNGs to `examples/outputs/`.

### 3. Run Unit & Integration Tests
```bash
pytest -v tests/test_ranker.py
```

## Measured Benchmark Summary (60 Samples, 54 In-Catalog Cuts)
| Metric | Baseline (Otsu + Brute-Force) | Improved (TV Stroke-Core + 2-Stage) | Delta |
|---|---:|---:|---:|
| Top-1 Family Accuracy (in-catalog) | 65.38% | **84.62%** | +19.24 pp |
| Top-3 Family Recall (in-catalog) | 75.00% | **94.23%** | +19.23 pp |
| Exact Weight Accuracy (in-catalog) | 46.15% | **84.62%** | +38.47 pp |
| Exact Cut (Family+Weight) Accuracy | 40.38% | **71.15%** | +30.77 pp |
| Regular(400)→Bold(≥600) Drift Rate | 44.44% | **0.00%** | **-44.44 pp** |
| Mean Structural SSIM | 0.5374 | **0.8282** | +0.2908 |
| Mean Warm Query Latency (ms) | 63.81 ms | **34.23 ms** | **1.86x faster** |
| P50 Warm Query Latency (ms) | 60.63 ms | **33.89 ms** | **1.79x faster** |
| P95 Warm Query Latency (ms) | 90.55 ms | **43.92 ms** | **2.06x faster** |
| Peak Traced Memory (`tracemalloc`) | 2.05 MB | **0.95 MB** | -53.7% |
| Exact vs. Close Calibration F1 | N/A | **0.8261** | 75.0% OOC rejected |

## Known Limitations
- **Script Scope:** Tested on Latin `.ttf`/`.otf` fonts; non-Latin scripts (Devanagari, CJK, Arabic) require script-specific stroke-density priors and diacritic-aware vertical banding.
- **Extreme Perspective / Curved Text:** Assumes upright or moderately slanted (`≤16°`) crop geometry; perspective-warped signage requires upstream homography rectification before ranking.
- **Font Family Clones:** Metric-compatible families (e.g., `LiberationSans` vs. `FreeSans`, or `AdwaitaSans` vs. `FreeSans`) share closely matched glyph proportions and remain challenging at ≤13 px.
