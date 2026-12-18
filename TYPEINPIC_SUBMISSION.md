# TypeInPic AI / ML Engineer Intern Assessment — Reference Submission

**Target Product:** [TypeInPic](https://typeinpic.com) (`https://typeinpic.com/studio`)  
**Audit Window:** December 17–18, 2026  
**Prototype Package:** [`prototype/`](prototype/README.md)  

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Product Overview](#2-product-overview)
3. [Product Investigation](#3-product-investigation)
4. [Verified Bug Reports](#4-verified-bug-reports)
5. [Competitive Intelligence](#5-competitive-intelligence)
6. [Competitor Comparison](#6-competitor-comparison)
7. [Market Opportunities](#7-market-opportunities)
8. [Independent Product Opinion](#8-independent-product-opinion)
9. [Proposed Technical Improvement](#9-proposed-technical-improvement)
10. [Prototype and Implementation](#10-prototype-and-implementation)
11. [Evaluation and Results](#11-evaluation-and-results)
12. [First 30-Day Plan](#12-first-30-day-plan)
13. [Decision-Making Responses](#13-decision-making-responses)
14. [References and Appendix](#14-references-and-appendix)

---

## 1. Executive Summary

Between December 17 and December 18, 2026, I investigated [TypeInPic](https://typeinpic.com) (`https://typeinpic.com/studio`) across its public landing, guide, blog, pricing, comparison, legal, and localized pages, inspected its client JavaScript bundles and response headers, tested the authenticated Studio editor end to end using both complimentary signup credits on custom ground-truthed files, benchmarked seven competitors, and built an offline two-stage optical font ranker in [`prototype/`](prototype/README.md).

Two engineering strengths in the current production system are immediately apparent. First, untouched pixel isolation on raster exports holds up under byte-level inspection: on a `1400×1000` composite poster JPEG edited across five text regions, **1,291,158 out of 1,291,158 pixels outside the edited bounding boxes** returned unchanged in the exported PNG (`max_diff = 0`). Second, localized baseline rotation inside tilted table cells keeps adjacent `1 px` table rules sharp without blurring borders.

Four practical weaknesses currently hurt edit reliability and user trust:

1. **Cluster-propagated font matching fails on mixed layouts and runs 6.2 s–25.9 s live.** Instead of ranking each line independently, Studio assigned all 15 poster layers and all 18 scanned-PDF layers to only two shared `candidatePosteriors` profiles per file. That forced serif prices (`$4.50`), monospace codes (`SKU -4082`), and Devanagari text (`नया संग्रह 2026`) into sans fonts (`Noto Sans` or `Open Sans 700`) tagged `EXACT`, while running 9×–38× slower than the `678 ms warm` benchmark advertised on TypeInPic's own engineering blog ([`blog_optical.html`](evidence/blog_optical.html)).
2. **A 3.0° scan skew breaks single lines and causes overlapping edits.** A mild tilt split `"NORTHSTAR SUPPLY CO."` into three right-to-left fragments (`SUPPLY`, `CO.`, `NORTHSTAR`). Editing `"NORTHSTAR"` to `"SOUTHSTAR SUPPLY LLC"` rendered straight over untouched `"SUPPLY CO."` in the final PDF, while a `~2.5°` UI rotation threshold snapped `$149.00 -> $175.00` (`-2.44°` measured skew) flat to `0°` inside a tilted table.
3. **Export state bugs and bitmap-only PDFs hurt completion confidence.** Initial PNG export attempts returned HTTP `200` with `{"status": "reconstruction-failed"}` or surfaced `Export refused: server-export-unavailable` before working on retry. PDF export locks out image formats and outputs a rasterized image PDF v1.4 (`0` embedded fonts, empty `pdftotext`, and `1414×2000 pts` point sizing).
4. **Legacy branding (`textora`) and billing/auth copy discrepancies linger.** The old codename still shows up in `textora_session`, IndexedDB (`textora-editor`), `localStorage`, and invalid-project errors, while `/pricing`, `/compare`, `/refunds`, and `/guide` disagree on entry prices, USD availability, promo codes, and sign-in steps.

To address the optical font bottleneck directly without modifying production, I built [`optical_ranker`](prototype/src/optical_ranker/), a standalone pure-Python coarse-to-fine font similarity ranker tested over 54 installed system Latin cuts plus 8 out-of-catalog cuts across 60 degraded crops. Compared with a brute-force Otsu + IoU/NCC baseline, it lifts **Top-1 family accuracy from 65.38% to 84.62%**, removes **`400 -> >=600` weight drift (`44.44% -> 0.00%`)**, increases **mean SSIM from 0.5374 to 0.8282**, reduces **peak memory by 53.7%** (`2.05 MB -> 0.95 MB`), and speeds up matching **1.86×** (`63.81 ms -> 34.23 ms`), while rejecting **75.0%** of out-of-catalog fonts as `Close match` / `Uncertain` (`0.8261` calibration F1).

---

## 2. Product Overview

TypeInPic is a browser-based image and flattened-PDF text editor built with Next.js App Router on Vercel (`bom1` edge observed). From inspecting public disclosures ([`privacy.html`](evidence/privacy.html), [`terms.html`](evidence/terms.html), [`refunds.html`](evidence/refunds.html)), HTTP headers ([`studio_headers.txt`](evidence/studio_headers.txt)), and compiled client bundles ([`studio_page.js`](evidence/studio_page.js)), the production architecture works as follows:

- **Account & Credit Ledger:** Scrypt-hashed email/password credentials, 6-digit email verification code on signup, and optional Google OAuth backed by PostgreSQL (`storageMode: postgres`) and session cookie `textora_session`. New accounts start with **2 complimentary upload credits** (`1 credit = 1 uploaded image or analyzed PDF page`; re-edits and exports are free).
- **OCR, Typography & Synthesis Backend:** According to [`privacy.html`](evidence/privacy.html), **Google Cloud Vision** handles OCR text detection. Client actions hit backend routes `/api/process-image`, `/api/region/prepare`, `/api/typography/render`, `/api/v1/exactness`, `/api/v1/fonts/file/*`, `/api/v1/translate`, and `/api/export`. Temporary server uploads are documented as auto-deleted after processing or within a 7-day saved-project window.
- **Client Workspace & Persistence:** Editing runs inside an HTML5 double-canvas workspace (`preview-base-canvas`, `preview-overlay-canvas`) using Zustand-style client stores (`useAuthStore`, `useEditorStore`), persisting local drafts in browser IndexedDB (`textora-editor`) scoped by user ID in `localStorage`, plus portable `.typeinpic.json` file exports/imports.
- **Commercial Checkout:** **Razorpay** handles paid credit packs in INR on public `/pricing` (and both `₹ INR` and `$ USD` inside Studio's `Buy credits` modal).

---

## 3. Product Investigation

All tests ran between December 17 and December 18, 2026 in Playwright Chromium Headless `160.0.8195.19` (Linux `x86_64`) across desktop (`1440×900`) and mobile (`390×844`) viewports, plus `curl` HTTP checks. To respect the **2 free upload credit ceiling** (`do not make purchases`), testing was planned cleanly around two maximally dense ground-truthed files plus unauthenticated and `0`-credit flows.

### 3.1 Coverage by Audit Module (`A`–`J`)

| Module | What Was Tested & Observed | What Could Not Be Tested (With Reason) |
| :--- | :--- | :--- |
| **A. Website & UX** | Inspected landing, studio, pricing, compare, guide, blog, careers, legal, `/hi`, `robots.txt`, `sitemap.xml`, `sw.js`, and 404 pages on `1440×900` and `390×844` (including interactive dropdowns, dark mode, live preview widget). | Browser sessions used `service_workers="block"` during automation so Next chunk routing remained clean; raw `/sw.js` inspection confirmed static caching rules separately ([`sw.js`](evidence/sw.js)). |
| **B. Authentication** | Verified invalid login error handling (`HTTP 401`, `"Invalid email or password."`), live email+password signup with 6-digit OTP verification (`HTTP 200`), persistent reload cookie (`textora_session`), and clean `Sign out` flow. | Did not complete a live `"Forgot password?"` reset email submission or Google OAuth browser flow (avoided unnecessary third-party auth automation; UI elements verified). |
| **C. Dashboard** | Probed `/dashboard`, `/projects`, `/account`, `/history` (all return `HTTP 404`), inspected `header-account-trigger` dropdown, verified local `Recent Projects` cards (`draft-thumb-*`), `.typeinpic.json` import/export, and signed-out draft isolation. | Multi-device account cloud sync could not pass because no server project dashboard exists in the product. |
| **D. Upload & Processing** | Spent Credit #1 on portrait/landscape raster test [`test_01_composite_poster.jpg`](#32-controlled-live-tests-credits-1--2) (`1400×1000` JPEG, `10,627.6 ms`) and Credit #2 on tilted scan [`test_02_scanned_invoice.pdf`](#32-controlled-live-tests-credits-1--2) (`1240×1754` portrait PDF, `25,063.3 ms`). | Separate upload runs for standalone PNG, WebP, 4K `>10 MB` photos, natural camera photographs, and multi-page 10–40 page PDFs could not run inside the 2-credit free cap (`0` credits left after Tests 1–2). |
| **E. OCR & Detection** | Measured precision, recall, CER, and word ordering across bold/regular/small `14 px` text, Gaussian blur (`0.45 px`, `0.85 px`), textured paper grain, `+11.5°` rotated badge, `-3.0°` scan tilt, closely ruled tables, mixed scripts (`Latin + Devanagari`), and tight hyphen spacing. | Real outdoor perspective street signage and curved bottles were outside synthetic 2D crops (note perspective transforms exist as box skew fields in JSON schema). |
| **F. Font Matching** | Tested `Identify font` live across 8 layers (`NotoSans-Bold`, `NotoSans-Regular`, `NotoSerif-Regular`, `LiberationSerif-Bold`, `LiberationMono-Regular`, `FreeSansBold`, `NotoSansDevanagari`), inspecting stored `candidatePosteriors` and `verificationTier` in `.typeinpic.json`. | Manual `.ttf`/`.otf` custom font upload (`/api/register-font`) and Local Font Access API permission prompts were inspected in `studio_page.js` rather than uploaded as proprietary third-party font files. |
| **G. Background Reconstruction** | Tested solid gradient fills, coffee-menu paper noise grain, `1 px` table border preservation under price/label swaps, and blur mismatch on `"Edición Única 2026"` below blurred `"AVAWW"`. | `Erase` tab (`rail-tab-removal`: brush, circle, lasso watermark removal) over complex photographic textures was not tested destructively on our 2 projects before clean export comparisons. |
| **H. Preview & Export** | Compared input source -> live canvas preview -> `Wipe` comparison -> final downloaded PNG (`686,837 B`), JPG (`194,923 B`), WebP (`111,062 B`), PDF (`365,603 B` inspected via `pdfinfo`/`pdffonts`/`pdftotext`/`pdftoppm`), and `.typeinpic.json`. | Poster PDF export clicked in `task-572` remained stuck on `Preparing Download…` without finishing inside the wait window; PDF export succeeded cleanly on Credit #2's `.pdf` project. |
| **I. Credits & Payments** | Verified credit decrement (`2 -> 1 -> 0`), free re-editing and downloading at `1` and `0` credits, `upload-credits-gate` banner at `0` credits, public `/pricing` Razorpay UI, and Studio `Buy credits` modal (`₹ INR \| $ USD` + promo input). | No actual Razorpay payment or live credit refund transaction was executed (forbidden by assessment rules). |
| **J. Mobile & Performance** | Audited mobile DOM overflow, `3-tab` Studio mobile editor dock (`390×844`), canvas framing, and API response timings across font fetches, typography renders, translate, and exports. | Device thermal/heap profiling on 40-page PDFs could not run inside 2 credits. |

---

### 3.2 Controlled Live Tests (Credits #1 & #2)

I generated two ground-truthed files so every OCR string, font cut, point size, rotation angle, and untouched pixel could be measured objectively rather than judged by eye:

1. **Credit #1 — `test_01_composite_poster.jpg` (`1400×1000` landscape JPEG, `121,731` bytes):** Noise-textured warm paper background, `NotoSans-Bold 58px` headline (`"SUMMER SALE $89"`), `NotoSans-Regular 32px` subhead (`"Archive Edition Collection 2026"`), `LiberationSans-Regular 14px` footnote (`"Valid through Dec 31 - Storewide terms apply"`), ruled 1px coffee table mixing `NotoSerif-Regular 28px` and `LiberationMono-Regular 24px` (`"SKU-4082"`), `+11.5°` rotated `FreeSansBold 34px` blue pill (`"LIMITED EDITION"`), Gaussian-blurred `0.85 px` lines (`"AVAWW Kerning & Blur Check"`, `"Edicion Especial 2026"`), and Devanagari script (`"नया संग्रह 2026"` in `NotoSansDevanagari-Regular 28px`).
2. **Credit #2 — `test_02_scanned_invoice.pdf` (`1240×1754` portrait A4 PDF scan, `109,894` bytes):** Rendered with `3.0°` counterclockwise tilt, `0.45 px` Gaussian blur, and paper grain, mixing `LiberationSerif-Bold 44px` (`"NORTHSTAR SUPPLY CO."`), `NotoSans-Regular 26px` / `NotoSans-Bold 28px` descriptions, and `LiberationMono-Regular 24px` currency figures inside a hairline table.

#### Quantitative OCR, Latency & Pixel Integrity Summary

| Metric | Credit #1 — Poster (`JPG`) | Credit #2 — Tilted Scan (`PDF`) |
| :--- | :--- | :--- |
| **Upload -> Editor Ready Latency** | `10,627.6 ms` (`15` layers detected) | `25,063.3 ms` (`18` layers detected) |
| **Canvas Dimensions / Deskew** | `1400×1000 px` (exact 1:1) | `1414×2000 px` (`adjust_deskew_val = "0"`, no auto-straighten) |
| **Region & Word Recall / Precision** | **100% recall** (`14/14` source lines, `41/41` words incl. Hindi); `+11.5°` badge split into `EDITION` + `LIMITED` | **100% recall** (`12/12` source lines, `28` GT tokens; hyphen spaces dropped); 4 lines fragmented into 9 pieces (`18` total layers) |
| **OCR Reading-Order CER** | `5.20%` (`14/269` chars: `-Storewide`, `SKU -4082`, reversed `EDITION LIMITED`) | `12.62%` (`26/206` chars: `-Flattened` + right-to-left fragment sort `SUPPLY`, `CO.`, `NORTHSTAR`) |
| **Font Match Latency** | `6.24 s` (`$4.50`), `20.57 s` (`SUMMER SALE $89`), `25.93 s` (`SKU -4082`) | `8.03 s` (`NORTHSTAR`), `9.08 s` (`$99.00`) |
| **Untouched Pixel Integrity** | **PNG:** **100.00% bit-exact** (`0 / 1,291,158` px > 0 diff); **JPG:** `99.28% <= 5` (`mean_diff 0.246`); **WebP:** `99.19% <= 5` (`mean_diff 1.562`) | Preserved table hairline borders around `$125.00`, `$175.00`, `Balance Due`; full-page `diff` not symmetric because output rotated `-3°` text collisions |
| **Export Deliverables** | PNG (`686,837 B`), JPG (`194,923 B`), WebP (`111,062 B`), `.typeinpic.json` (`4,254,754 B`) | PDF (`365,603 B` PDF 1.4 bitmap wrapper, `0` embedded fonts, empty `pdftotext`), `.typeinpic.json` (`5,963,162 B`) |

#### Live Font Matching vs. Ground Truth (From Exported `.typeinpic.json` Telemetry)

| Layer Text (Source) | Ground Truth | Live Match (`Identify font`) & UI Badge | Top-5 Returned Candidates | Failure Pattern |
| :--- | :--- | :--- | :--- | :--- |
| `SUMMER SALE $89` (Poster) | `NotoSans-Bold 58px` | `Open Sans 700` — `EXACT` (`20.57 s`) | `Open Sans 92%`, `Noto Sans 91%`, `Libre Baskerville 70%`, `Liberation Sans 68%`, `IBM Plex Serif 68%` | Ranked `Open Sans` above `Noto Sans` even though `noto_sans/700` exists on `/api/v1/fonts/file/noto_sans/700`. |
| `Archive Edition Collection 2026` (Poster) | `NotoSans-Regular 32px` | `Open Sans 700` — `EXACT` (Cluster 0) | Identical Cluster 0 posteriors (`0.9179`) | **Regular -> Bold (`400 -> 700`) weight drift:** edited `"Winter Edition Release 2026"` became visibly bold. |
| `$4.50` / `Espresso Latte` (Poster) | `NotoSerif-Regular 28px` | `Noto Sans 400` (`76%`, `$4.50`) / `Open Sans 700` (`Espresso`) (`6.24 s`) | `Noto Sans 76%`, `Carlito 75%`, `Liberation Sans 75%`, `DM Sans 68%`, `Google Sans 68%` | **0% Serif recall:** top-5 candidates on serif digits `$4.50` were 100% sans-serif. |
| `SKU -4082` (Poster) | `LiberationMono-Regular 24px` | `Noto Sans 400` — `EXACT` (Cluster 1) | Identical Cluster 1 posteriors (`0.7608`) | Monospace code received proportional sans via Cluster 1 propagation. |
| `नया संग्रह 2026` (Poster) | `NotoSansDevanagari-Regular 28px` | `Open Sans 700` — `EXACT` (Cluster 0) | Identical Cluster 0 posteriors (`0.9179`) | Latin-only `Open Sans 700` marked `EXACT` on Devanagari glyphs. |
| `NORTHSTAR` (3° PDF) | `LiberationSerif-Bold 44px` | `SF Pro Display 600` — `Close match` (`61%`, `8.03 s`) | `SF Pro Display 61%`, `DM Serif Display 61%`, `Google Sans 60%`, `Noto Sans JP 60%`, `Outfit 60%` | Serif lost top slot to sans `SF Pro Display`; size inflated `43.82px -> 51.62px`. |
| `$99.00` (3° PDF) | `LiberationMono-Regular 24px` | `Poppins 700` — `Close match` (`66%`, `9.08 s`) | `Poppins 66%`, `DM Sans 65%`, `Work Sans 64%`, `SF Pro Display 63%`, `Arimo 63%` | **400 -> 700 weight drift** plus zero monospace candidates in top-5. |

| Recent Projects Cache (`test_01`) | Live Serif -> Sans Match (`$4.50`) | Poster Wipe Comparison (`test_01`) |
| :---: | :---: | :---: |
| ![Recent Projects Card](evidence/studio_test1_recent_projects.png) | ![Live Font Match on $4.50](evidence/studio_test1_font_match.png) | ![Poster Wipe Compare](evidence/studio_test1_wipe_compare.png) |

| Final Exported Poster PNG (`1400×1000`) | Exported Tilted PDF Page 1 (`1414×2000` Rasterized) |
| :---: | :---: |
| ![Exported Edited Poster PNG](evidence/studio_test1_exported.png) | ![Exported Tilted PDF Page 1](evidence/studio_test2_exported_pdf_page1.png) |

Look closely at those two exported deliverables side by side: on the poster PNG, `"WINTER SALE $49"`, `"Winter Edition Release 2026"`, `"$6.75"`, `"Reserva de infusión en frío"`, and `"Edición Única 2026"` leave all table borders and background pixels intact, though `"Edición Única 2026"` stands out as razor-sharp and bold beneath the blurry (`0.85 px`) `"AVAWW"` line and `"Winter Edition"` turns bold (`700` vs original `400`). On the tilted invoice PDF, `"SOUTHSTAR SUPPLY LLC"` overlaps directly onto untouched `"SUPPLY CO."` (`BUG-02`), while `$175.00` (`measuredRotation: -2.44°`) sits horizontal above a `-3°` tilted rule right below `$125.00` (`BUG-03`).

---

## 4. Verified Bug Reports

Every defect below was directly reproduced during this audit. Root causes marked *(Hypothesis)* reflect black-box inference supported by client JS inspection (`studio_page.js`) and JSON exports.

### `BUG-01`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-01` |
| **Module** | Export Pipeline (`H. Preview and Export`) |
| **Title** | First `POST /api/export` call returns HTTP `200` `reconstruction-failed`, and UI shows `Export refused: server-export-unavailable` with locked CTA |
| **Environment** | Playwright Chromium Headless `160.0.8195.19`, Linux `x86_64`, `1440×900` |
| **Preconditions** | Signed-in session with edited `test_01_composite_poster.jpg` loaded in `/studio` |
| **Reproduction steps** | 1. Edit 4–5 layers on Poster #1.<br>2. Click `Export` -> select `PNG` -> click `Download PNG`.<br>3. Observe network log and modal state across first and follow-up format clicks (`JPG`, `WEBP`, `PDF`). |
| **Expected result** | Download starts reliably on first click, or any per-layer blocker renders a specific recovery prompt without disabling other format exports. |
| **Actual result** | In `debug_export2.json`, click 1 (`POST /api/export`, `12.93 s`) returned HTTP `200` with `{"status": "reconstruction-failed"}` before click 2 (`12.73 s`) returned `status: "success"` and downloaded PNG (`686,837 B`). In `run_credit_1_step2.py`, clicking `Download PNG` surfaced `Export refused: server-export-unavailable`, leaving `JPG`/`WEBP`/`PDF` buttons stuck on disabled `Preparing Download…`. |
| **Severity** | **High** |
| **Evidence** | [`studio_test1_export_modal.png`](evidence/studio_test1_export_modal.png), [`studio_page.js`](evidence/studio_page.js) |
| **Root cause** | *(Verified in client bundle + hypothesis on backend)* In `studio_page.js`, `ed()` returns `null` if `dataUrl` is missing/invalid before reading `reconstructionFailure`, causing caller `eo()` to throw generic `"server-export-unavailable"`; backend `POST /api/export` appears race-sensitive to asynchronous `/api/region/prepare` or `/api/typography/render` layer readiness on initial export. |
| **Suggested fix** | Auto-retry transient `reconstruction-failed` responses once after awaiting `flushAuthoritativeRenders()`, propagate server per-layer failure reasons cleanly before returning `null`, and reset loading state in a `finally` block so `export-download-cta` never stays stuck disabled. |

### `BUG-02`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-02` |
| **Module** | OCR Line Grouping & Text Replacement (`E. OCR`, `F. Replacement`) |
| **Title** | Mild `3.0°` scan tilt fragments lines right-to-left and lets expanded edits overlap adjacent untouched words |
| **Environment** | Chromium `160`, `1440×900`, [`test_02_scanned_invoice.pdf`](evidence/studio_test2_pdf_loaded.png) |
| **Preconditions** | Upload any slightly skewed invoice/scan (`~3.0°` tilt) or angled badge (`+11.5°`) |
| **Reproduction steps** | 1. Upload `test_02_scanned_invoice.pdf`.<br>2. Observe left layer list order for `"NORTHSTAR SUPPLY CO."` and `"Quarterly Statement - Flattened Scan"`.<br>3. Edit `"NORTHSTAR"` -> `"SOUTHSTAR SUPPLY LLC"` and export PDF. |
| **Expected result** | Words sharing the same tilted baseline stay grouped as one line (`"NORTHSTAR SUPPLY CO."`), or longer text warns/wraps instead of printing across neighboring untouched layers. |
| **Actual result** | Single lines fractured into 2–3 separate word layers ordered right-to-left (`["SUPPLY", "CO.", "NORTHSTAR"]`, `["Scan", "Quarterly", "Statement -Flattened"]`), raising reading-order CER to `12.62%`. Editing `"NORTHSTAR"` wrote `"SOUTHSTAR SUPPLY LLC"` directly over `"SUPPLY CO."` in the exported PDF. Similarly, `+11.5°` `"LIMITED EDITION"` split into `["EDITION", "LIMITED"]`. |
| **Severity** | **High** |
| **Evidence** | [`studio_test2_pdf_loaded.png`](evidence/studio_test2_pdf_loaded.png), [`studio_test2_edited_preview.png`](evidence/studio_test2_edited_preview.png), [`studio_test2_exported_pdf_page1.png`](evidence/studio_test2_exported_pdf_page1.png) |
| **Root cause** | *(Hypothesis)* OCR line clustering and top-to-bottom sorting use raw axis-aligned image `y`-coordinates without projecting word centroids onto the dominant document skew vector, leaving tilted right-end words (`SUPPLY`, `Scan`) with slightly smaller raw `y` values above left-start words, and `render` composites each layer blindly over its own patch with zero sibling bounding-box collision checks. |
| **Suggested fix** | Fit document median skew from polygon slopes (`measuredRotation`), merge lines in deskewed coordinate space (without modifying background pixels), and check sibling bounding-box intersections in canvas space before rendering expanded edits. |

### `BUG-03`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-03` |
| **Module** | Geometry / Alignment (`F. Font Matching and Replacement`) |
| **Title** | Hard `~2.5°` UI rotation snap snaps some table cells to `0°` while keeping neighbors at `-3°` |
| **Environment** | Chromium `160`, `1440×900`, [`test_02_scanned_invoice p.typeinpic.json`](evidence/studio_test2_exported_pdf_page1.png) |
| **Preconditions** | Scan with measured line tilts straddling `±2.5°` |
| **Reproduction steps** | 1. Edit `"$99.00"` (`measuredRotation: -3.58°`) -> `"$125.00"` and `"$149.00"` (`measuredRotation: -2.44°`) -> `"$175.00"` in the same table.<br>2. Export PDF and inspect row baselines relative to the bottom table rule. |
| **Expected result** | Consistent baseline tilt across cells in the same table structure. |
| **Actual result** | Layers with `\|measuredRotation\| <= 2.44°` (`Amount` `-2.22°`, `Line Item Description` `-2.18°`, `$50.00` `-2.31°`, `$149.00` `-2.44°`) had `box.rotation` snapped to `0°` (`snapForUI: true`), while neighbors (`Total Due` `-2.69°`, `$99.00` `-3.58°`) kept their tilt. `$175.00` prints dead horizontal inside a tilted row. |
| **Severity** | **High** |
| **Evidence** | [`studio_test2_exported_pdf_page1.png`](evidence/studio_test2_exported_pdf_page1.png) |
| **Root cause** | *(Verified JSON + hypothesis)* A per-layer heuristic snaps `|measuredRotation| <= 2.5°` to `0°` independently per box, rather than checking page/block skew consensus across adjacent regions. |
| **Suggested fix** | Compute page/block median skew; snap to `0°` only if document-wide median angle is near `<= 0.5°`, otherwise propagate continuous local tilt smoothly across aligned cells. |

### `BUG-04`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-04` |
| **Module** | Optical Font Matching (`F. Font Matching`) |
| **Title** | Two-cluster font propagation overwrites Serif, Monospace, Regular weights, and Devanagari with Sans `EXACT` labels |
| **Environment** | Chromium `160`, `/studio` (`test_01_composite_poster.jpg`, `test_02_scanned_invoice.pdf`) |
| **Preconditions** | Document containing multiple font families (Serif + Sans + Monospace) or weights (`400` + `700`) |
| **Reproduction steps** | 1. Upload Poster #1 and click `Identify font` on `"SUMMER SALE $89"` and `"$4.50"`.<br>2. Inspect `Style` inspector across `"Archive Edition Collection 2026"`, `"SKU -4082"`, `"नया संग्रह 2026"`, and inspect `.typeinpic.json`.<br>3. Repeat on PDF #2 (`"NORTHSTAR"`, `"$99.00"`). |
| **Expected result** | Separate per-layer visual font verification distinguishing Serif (`Noto Serif` / `Liberation Serif`), Monospace (`Liberation Mono`), Regular `400` vs. Bold `700`, and non-Latin Unicode scripts (`Devanagari`). |
| **Actual result** | Every matched layer on Poster #1 shared one of only 2 identical `candidatePosteriors` profiles (`Open Sans 700 0.9179` or `Noto Sans 400 0.7608`); all 18 PDF #2 layers shared one of 2 profiles (`SF Pro Display 600` or `Poppins 700`). Serif `$4.50`, monospace `$99.00`, and Hindi `"नया संग्रह 2026"` failed completely (`0%` serif/mono recall; `400 -> 700` bold drift on subheads and `$99.00`). |
| **Severity** | **High** |
| **Evidence** | [`studio_test1_font_match.png`](evidence/studio_test1_font_match.png), [`studio_test2_font_match.png`](evidence/studio_test2_font_match.png) |
| **Root cause** | *(Verified JSON + hypothesis)* Backend/client groups regions into ~2 coarse visual clusters and broadcasts one shared posterior vector across unrelated scripts, serif classes, and stroke weights; Otsu/stroke-density inflation also favors geometric sans and heavy weights under blur. |
| **Suggested fix** | Run per-region coarse-to-fine matching (`prototype/`), enforce Unicode block script gating before ranking, and replace `EXACT` badges with `Close match` when composite score `< 0.745` or gradient similarity `< 0.58`. |

### `BUG-05`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-05` |
| **Module** | Performance & Canvas Sync (`F. Font Matching`, `J. Performance`) |
| **Title** | Live `Identify font` calls take `6.24 s–25.93 s` (vs. `<1 s` blog claim) and canvas briefly renders stale pixels behind sidebar edits |
| **Environment** | Chromium `160`, desktop `1440×900` |
| **Preconditions** | Document open in `/studio` |
| **Reproduction steps** | 1. Select individual text layers (`$4.50`, `NORTHSTAR`, `$99.00`, `SUMMER SALE $89`, `SKU -4082`) and click `Identify font`.<br>2. Measure wall-clock completion until `font-candidate-strip` unlocks and compare against [`blog_optical.html`](evidence/blog_optical.html). |
| **Expected result** | Sub-1-second warm font match consistent with published benchmarks (`678 ms warm`). |
| **Actual result** | Observed completion times: `6.24 s` (`$4.50`), `8.03 s` (`NORTHSTAR`), `9.08 s` (`$99.00`), `20.57 s` (`SUMMER SALE $89`), and `25.93 s` (`SKU -4082`). Multiple `.ttf` binary downloads and `/api/typography/render` round-trips stall the UI, and during transient `region/prepare` lag the sidebar shows new text while the canvas displays old source text next to an 8 px blue dot. |
| **Severity** | **Medium** |
| **Evidence** | [`blog_optical.html`](evidence/blog_optical.html), [`studio_test1_edited_preview.png`](evidence/studio_test1_edited_preview.png) |
| **Root cause** | *(Observed API trace + hypothesis)* Client downloads full `.ttf` binaries across cluster candidates and invokes synchronous server typography renders before completing the click lifecycle, compounding network latency over the pure-CPU score cited on the blog. |
| **Suggested fix** | Ship lightweight compact JSON font metrics upfront so Stage 1 prunes locally with zero font downloads, fetch only the single top candidate over CDN immutable cache, and surface an explicit `"Syncing patch…"` badge on the canvas artboard during network lag. |

### `BUG-06`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-06` |
| **Module** | PDF Export (`H. Preview and Export`) |
| **Title** | PDF export locks out image formats and outputs a raster-only PDF with `0` embedded fonts and pixel dimensions (`1414×2000 pts`) |
| **Environment** | `test_02_scanned_invoice.pdf` exported to `typeinpic_export_1797592349571.pdf`, inspected with `pdfinfo`, `pdffonts`, `pdftotext` |
| **Preconditions** | Upload any `.pdf` file and open `Export Document` |
| **Reproduction steps** | 1. Edit PDF in Studio and open `Export Document`.<br>2. Note `export-pdf-only-badge` hides `PNG`/`JPG`/`WEBP`.<br>3. Download PDF and run `pdfinfo`, `pdffonts`, `pdftotext`. |
| **Expected result** | Standard A4 physical scale (`~595×842 pts`), selectable/searchable text layer or clear rasterization notice, plus optional image export. |
| **Actual result** | Modal forces `PDF export only`, and the exported PDF v1.4 reports `Page size: 1414 x 2000 pts` (`~19.6" x 27.8"`), `0` embedded fonts (`pdffonts` empty), and blank `pdftotext` output. |
| **Severity** | **Medium** |
| **Evidence** | [`studio_test2_export_modal.png`](evidence/studio_test2_export_modal.png), [`studio_test2_exported_pdf_page1.png`](evidence/studio_test2_exported_pdf_page1.png) |
| **Root cause** | *(Verified in `studio_page.js` + `pdfinfo`)* `ExportModal` sets `isPdfOnly = /\.pdf$/i.test(fileName)` and server `/api/export` flattens edited canvases into an image XObject sized directly 1:1 in PDF points without embedding an invisible OCR/edit text layer. |
| **Suggested fix** | Divide canvas pixels by target DPI (`72 / sourceDpi`) when setting PDF MediaBox dimensions, paint invisible `renderMode=3` text spans over background pixels for `Ctrl+F`/copy-paste, and allow `PNG`/`JPG` exports on single-page PDFs. |

### `BUG-07`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-07` |
| **Module** | Client Bundle & Auth Storage (`A. UX`, `B. Auth`, `C. Dashboard`) |
| **Title** | Legacy internal codename `textora` leaks across auth cookies, IndexedDB, `localStorage`, and invalid-project UI errors |
| **Environment** | Chromium `160`, `/studio` (`studio_page.js`, `landing_page.js`) |
| **Preconditions** | Open `/studio` or load an invalid JSON via `Open project` |
| **Reproduction steps** | 1. Sign in to `/studio` and inspect `document.cookie`, IndexedDB databases, and `localStorage` keys.<br>2. Click `Open project` (`open-project-btn`) and select a non-project JSON file. |
| **Expected result** | Consistent `typeinpic` brand identifiers across user-visible error dialogs and browser storage. |
| **Actual result** | Browser sets cookie `textora_session`, IndexedDB `textora-editor`, `localStorage` keys (`textora:draft-owners:v1`, `textora.analysis-jobs.v1`, `textora-theme`), dispatches `textora:add-text-layer`, and prints `"Not a Textora project (missing-fields)"` in red UI alert (`18` occurrences of `textora` in `studio_page.js`). |
| **Severity** | **Medium** |
| **Evidence** | [`studio_bad_project_textora_bug.png`](evidence/studio_bad_project_textora_bug.png), [`studio_page.js`](evidence/studio_page.js) |
| **Root cause** | Incomplete project rebrand from original codename `Textora` to `TypeInPic` in frontend constants and auth cookie settings. |
| **Suggested fix** | Update error copy to `"Not a TypeInPic project"`, alias cookie/storage migration helpers safely so existing sessions/drafts stay valid during transition. |

### `BUG-08`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-08` |
| **Module** | Pricing & Billing Funnel (`A. Website`, `I. Credits and Payments`) |
| **Title** | Currency switcher, promo code field, floor price, and refund wording conflict across `/pricing`, `/compare`, `/refunds`, and Studio modal |
| **Environment** | Chromium `160` + HTTP fetches of [`pricing.html`](evidence/pricing.html), [`compare.html`](evidence/compare.html), [`refunds.html`](evidence/refunds.html) |
| **Preconditions** | Any visitor inspecting public pricing vs. authenticated in-studio `Buy credits` |
| **Reproduction steps** | 1. Open `/pricing` (`₹159 -> ₹111` 5-gen micro pack, `₹349` Starter, INR-only, no promo input).<br>2. Open `/compare` (`"from ₹99"`) and `/refunds` (`"Failed Uploads"`).<br>3. Sign in to `/studio` and open `Buy credits` modal. |
| **Expected result** | Consistent floor price, matching USD/INR switcher availability, and consistent refund trigger terminology. |
| **Actual result** | Studio `Buy credits` exposes both a `₹ INR \| $ USD` toggle and `"Have a promo code?"` missing from public `/pricing`; `/compare` states `"from ₹99"` while `/pricing` holiday minimum pack shows `₹111` for 5 gens (or custom 3-credit slider); `/pricing` says `"Auto-refund on failed exports"` whereas `/refunds` restricts auto-refunds to `"Failed Uploads"` (exports are free). |
| **Severity** | **Medium** |
| **Evidence** | [`pricing_desktop.png`](evidence/pricing_desktop.png), [`studio_buy_credits_modal.png`](evidence/studio_buy_credits_modal.png), [`refunds.html`](evidence/refunds.html) |
| **Root cause** | Static marketing copy in `/compare` and `/pricing` drifted out of sync with the authenticated checkout component inside `studio_page.js`. |
| **Suggested fix** | Extract a single shared pricing configuration module (`INR` + `USD` toggle, promo toggle, canonical refund text `"failed uploads"`) rendered across both `/pricing` and the Studio modal. |

### `BUG-09`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-09` |
| **Module** | Security Headers & Crawl Rules (`A. Website`) |
| **Title** | Permissive `access-control-allow-origin: *`, `'unsafe-eval'` CSP, and `/studio` crawlable in `robots.txt` |
| **Environment** | HTTP `GET`/`HEAD` inspection ([`studio_headers.txt`](evidence/studio_headers.txt), [`robots.txt`](evidence/robots.txt)) |
| **Preconditions** | Public request to `/` or `/studio` |
| **Reproduction steps** | Check response headers with `curl -I https://typeinpic.com/studio` and inspect `/robots.txt`. |
| **Expected result** | Origin-scoped CORS headers, strict nonce-based script CSP without `'unsafe-eval'`, and `Disallow: /studio` if workspace routes shouldn't clutter search/API discovery. |
| **Actual result** | Both landing and `/studio` emit `access-control-allow-origin: *` alongside `script-src 'self' 'unsafe-inline' 'unsafe-eval' ...`; `robots.txt` leaves `/studio` open to indexing (`Disallow` only covers `/api/`). |
| **Severity** | **Medium** |
| **Evidence** | [`studio_headers.txt`](evidence/studio_headers.txt), [`robots.txt`](evidence/robots.txt) |
| **Root cause** | Permissive default Next/Vercel response headers kept from prototyping stages. |
| **Suggested fix** | Restrict CORS `Access-Control-Allow-Origin` to `https://typeinpic.com`, replace `'unsafe-eval'`/`'unsafe-inline'` with request nonces where Next/Razorpay permits. |

### `BUG-10`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-10` |
| **Module** | Account Workspace & Gate UX (`C. Dashboard`, `I. Credits`) |
| **Title** | Common dashboard routes return `404`, and `Open File` CTA stays visually active at `0 credits` |
| **Environment** | Authenticated desktop Chromium `160` at `0 credits` and `2 credits` |
| **Preconditions** | Signed-in account on `/studio` |
| **Reproduction steps** | 1. Navigate to `/dashboard`, `/projects`, `/account`, `/history`.<br>2. Exhaust free credits (`0 credits`) and return to `/studio`. |
| **Expected result** | Either a cloud project hub or clear local-only indicator; upload CTA visually disabled or converted into `Buy Credits` when balance is `0`. |
| **Actual result** | All four routes return `404` (`404_desktop.png`); `header-account-trigger` only displays credits + `Sign out`. At `0 credits`, `Open File` remains dark/active above the `"0 credits left. Buy credits to upload a new image or PDF page."` banner. |
| **Severity** | **Medium** |
| **Evidence** | [`studio_account_menu.png`](evidence/studio_account_menu.png), [`studio_zero_credits_gate.png`](evidence/studio_zero_credits_gate.png), [`404_desktop.png`](evidence/404_desktop.png) |
| **Root cause** | Intentionally browser-local IndexedDB architecture (`textora-editor`) without a server-side workspace route or conditional button swap on the upload dropzone. |
| **Suggested fix** | Turn `Open File` into `Buy Credits to Upload` (or show an explicit `"Local drafts only"` helper) at `0 credits`, leaving `.typeinpic.json` and `Recent Projects` clearly open for free re-edits. |

### `BUG-11`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-11` |
| **Module** | Documentation & Auth Onboarding (`A. UX`, `B. Auth`) |
| **Title** | `/guide` states Sign-In uses a 6-digit OTP when live Sign-In requires Email + Password, and unauthenticated pricing CTAs lose pack selection |
| **Environment** | Chromium `160`, [`guide.html`](evidence/guide.html), [`pricing_buy_unauth_desktop.png`](evidence/pricing_buy_unauth_desktop.png) |
| **Preconditions** | Unauthenticated visitor reading `/guide` or clicking `Get Starter Pack` on `/pricing` |
| **Reproduction steps** | 1. Compare `/guide` Step 01 against `/studio` `Sign in` modal.<br>2. Click `Get Starter Pack` logged out on `/pricing`. |
| **Expected result** | Guide accurately states Sign Up uses 6-digit OTP while Sign In uses password; pack CTA preserves intended pack across auth. |
| **Actual result** | `/guide` reads `"Sign in free with Google or Email + 6-digit OTP"`, conflicting with the password-based Sign-In modal; clicking `Get Starter Pack` logged out opens a generic `"Create your TypeInPic account"` form without indicating pack continuation. |
| **Severity** | **Low** |
| **Evidence** | [`guide.html`](evidence/guide.html), [`studio_signin_modal_desktop.png`](evidence/studio_signin_modal_desktop.png), [`pricing_buy_unauth_desktop.png`](evidence/pricing_buy_unauth_desktop.png) |
| **Root cause** | Documentation text was written when OTP login was planned/used for signup and never updated for password login; auth modal ignores query/context pack IDs. |
| **Suggested fix** | Clarify `/guide` copy (`"Create an account with 6-digit email verification or Google"`) and pass `pendingPackId` into auth state so checkout opens post-signup. |

### `BUG-12`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-12` |
| **Module** | Layer Actions (`E. OCR`, `G. Reconstruction` Utilities) |
| **Title** | Quick action `Polish` (`"Clean OCR spacing & formatting"`) leaves common `-Word` OCR spacing defects untouched |
| **Environment** | Chromium `160`, Poster #1 in `/studio` |
| **Preconditions** | OCR line containing missing space around separator (`"Valid through Dec 31 -Storewide terms apply"`) |
| **Reproduction steps** | Select layer `"Valid through Dec 31 -Storewide terms apply"` -> click `Polish` -> wait 4 seconds -> inspect row text and network requests. |
| **Expected result** | Normalizes `" -Storewide"` -> `" - Storewide"` (or reports no changes cleanly). |
| **Actual result** | Text remained `"Valid through Dec 31 -Storewide terms apply"` (`credit1_step2.json`) and sent no backend polish API call. |
| **Severity** | **Low** |
| **Evidence** | [`studio_test1_initial_editor.png`](evidence/studio_test1_initial_editor.png) |
| **Root cause** | *(Hypothesis)* Client regex rules behind `Polish` handle double spaces / smart quotes cleanly but miss asymmetrical hyphen spacing (`\s-[A-Za-z]` / `[A-Z]\s-\d`). |
| **Suggested fix** | Extend deterministic spacing rules (`r'\s-([A-Za-z])' -> ' - \1'` and SKU hyphen gluing) and display brief toast feedback when zero changes apply. |

### `BUG-13`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-13` |
| **Module** | Localization (`A. Website and UX`) |
| **Title** | `/hi` (Hindi) renders Hindi hero sections beneath untranslated English top navigation |
| **Environment** | Chromium `160`, `1440×900`, `https://typeinpic.com/hi` |
| **Preconditions** | Navigate to `https://typeinpic.com/hi` |
| **Reproduction steps** | Open `/hi` and inspect top navbar items and CTA labels. |
| **Expected result** | Translated navigation labels alongside localized body copy. |
| **Actual result** | Hero copy and workflow steps display clean Hindi, while navbar (`Features`, `How It Works`, `Use Cases`, `Pricing`, `Blog`, `Resources`, `Open Studio`) remains English. |
| **Severity** | **Low** |
| **Evidence** | [`hi_desktop.png`](evidence/hi_desktop.png) |
| **Root cause** | Shared global navigation shell is hardcoded in English across locale routes (`/hi`, `/es`, `/pt`, `/id`). |
| **Suggested fix** | Bind top navigation strings and route links cleanly to the active i18n dictionary. |

### `BUG-14`
| Field | Details |
| :--- | :--- |
| **ID** | `BUG-14` |
| **Module** | Careers & Mobile Studio Viewport (`A. Website`, `J. Mobile`) |
| **Title** | Static `/careers` page has `0` `mailto:` links, and mobile initial editor zoom slightly clips landscape posters on the left |
| **Environment** | Chromium `160` at `390×844` (mobile) and [`careers.html`](evidence/careers.html) |
| **Preconditions** | Open `/careers` or open `1400×1000` Poster #1 at `390×844` |
| **Reproduction steps** | 1. Inspect `/careers` HTML `mailto:` count.<br>2. Open Poster #1 on `390×844` viewport without zooming manually. |
| **Expected result** | Explicit email/form target on `/careers`; `fit-to-screen` centers full image width on mobile load. |
| **Actual result** | Zero `mailto:` destinations appear in static `/careers` HTML (modal/client-driven apply buttons); mobile editor loaded with left edge of `"SUMMER SALE $89"` cropped to `"ALE $89"`, though horizontal page overflow was `0 px` and the 3-tab bottom bar (`Layers`, `Edit Style`, `Tools`) stayed clean. |
| **Severity** | **Low** |
| **Evidence** | [`careers_desktop.png`](evidence/careers_desktop.png), [`studio_test1_mobile_editor.png`](evidence/studio_test1_mobile_editor.png) |
| **Root cause** | Initial viewport scale/center offsets on `<480 px` screens don't re-trigger `centerCanvas()` after panel layout mounts. |
| **Suggested fix** | Trigger `fitToScreen()` + `centerCanvas()` once initial image dimensions hydrate on mobile (`< 768 px`), and surface `support@typeinpic.com` or an inline `/careers` application URL cleanly. |

---

## 5. Competitive Intelligence

Research completed December 17–18, 2026 across 7 competitors (`PhoText` and `ReWords.AI` mandatory, plus `Canva`, `Photopea`, `Adobe Photoshop`, `Cleanup.pictures`, and `ABBYY FineReader PDF`). Where CDN bot protections returned HTTP `403` to bare `curl` (`Canva`, `Adobe` pricing/help), verified facts combine reachable `200 OK` product pages (`adobe.com/products/photoshop.html`, `pdf.abbyy.com`) with search-indexed official documentation rather than unverified guesses.

| Attribute | **TypeInPic** (Baseline) | **PhoText** | **ReWords.AI** | **Canva Magic Studio (`Grab Text`)** | **Photopea** | **Adobe Photoshop (`Match Font` / Gen Fill)** | **Cleanup.pictures** | **ABBYY FineReader PDF** |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Relationship** | Subject | **Direct competitor** | **Direct competitor** | **Adjacent + Direct overlap** (`Grab Text`) | **Adjacent tool** (full PSD browser editor) | **Adjacent + Direct pro standard** (`Match Font`) | **Adjacent sub-step** (inpaint erase only) | **Adjacent enterprise PDF/OCR tool** |
| **1. Product positioning** | Instant optical font-matched text editor keeping 1:1 original pixels outside masks | AI-powered online screenshot/image text editor (`phoText`) | Photo & screenshot text editor (`Edit Text in Image, Same Font`) | All-in-one visual design platform with AI `Grab Text` tool | Free browser clone of Adobe Photoshop (`Runs Everywhere, Fully Local`) | Industry-standard creative imaging suite (desktop, web, mobile) | Single-purpose AI object, defect & text remover | Enterprise PDF digitization, OCR comparison & document workflow |
| **2. Main use cases** | Updating prices, dates, posters, screenshots, menus, scans | Quick screenshot, meme, and photo text swaps | Social graphics, posters, signage, multi-box edits (`140k+` creators claimed) | Social posts, presentations, marketing flyer repurposing | Full layered graphic editing, PSD/PDF edits without CC install | Commercial retouching, compositing, print, brand design | Erasing watermarks, dates, people, text before re-editing elsewhere | Editing, redacting, comparing & converting legal/finance PDFs |
| **3. Text editing** | Click line/word or paragraph reflow, style sliders, translate, add boxes | Click detected text to edit, remove, or translate | Edit multiple detected text boxes per image in one credit | `Grab Text` pulls raster text into movable editable Canva layers | Manual clone-stamp/inpaint + standard Type layer tool | Manual Content-Aware/Gen Fill erase + Type layer | Removal only (cannot type or re-render replacement text) | Direct line/paragraph editing inside scanned & native PDFs |
| **4. OCR capabilities** | **Google Cloud Vision** per [`privacy.html`](evidence/privacy.html); 100% word recall on tests; splits on `3°` skew | Cloud AI text detection (`Copy Text from Image`) | Automatic scan & bounding-box detection | Integrated Magic Studio OCR extraction inside `Grab Text` | None automated for inline flattened image retyping (manual layers) | Optical recognition strictly inside rectangular marquee for `Match Font` | None (manual brush segmentation) | Industry-standard desktop C++ OCR (`190+` languages + tables) |
| **5. Typography preservation** | `Identify font` over server `.ttf` catalog (2-cluster bug dropped serif/mono to `0%` in tests; slow `6–26s`) | Claims `"Identify Fonts"`, quality unverified without login | Claims `"keep the same font, color and background"` | Substitutes closest Canva Pro/Free font family | Manual font search + user uploads `.ttf`/`.otf` into browser | `Type > Match Font` compares marquee pixels against installed + Adobe Fonts | N/A | Matches/embeds fonts inside native PDF containers |
| **6. Background reconstruction** | Region clean patches (`100.00%` exact untouched pixels on PNG); weak blur matching on soft photos | AI diffusion/inpainting (`Edit Text`, `Remove Text`) | AI background fill under editable text regions | AI regenerates clean background under lifted text spans | Manual Healing Brush, Clone Stamp, Patch, Content-Aware Fill | Generative Fill / Content-Aware Fill inside masked regions | LaMa-style neural inpainting inside brushed areas | Preserves document page layout & binary scan backgrounds |
| **7. Supported languages** | UI supports EN/HI/ES/PT/ID; OCR handled Devanagari cleanly; font matcher Latin-skewed | English UI + Translate tool claimed | English-centric SaaS UI | Broad Latin support (`Grab Text` best on Latin per Canva docs) | Multi-language UI + arbitrary Unicode fonts loaded by user | Adobe `Match Font` docs specify **Latin scripts only** | Script-agnostic brush mask | **190+ OCR languages** (Latin, Cyrillic, CJK, Arabic, Indic) |
| **8. Export formats** | `PNG`, `JPG`, `WebP`, `PDF` (image PDFs locked to `PDF export only`, bitmap PDF v1.4) | Claims `JPG`, `PNG`, `WEBP`, `PDF`, Image<->PDF tools | Raster image export (high-res focus) | `PNG`, `JPG`, `PDF`, `SVG` (Pro), `PPTX`, `MP4` | `PSD`, `PNG`, `JPG`, `WEBP`, `SVG`, `PDF`, `TIFF`, etc. | `PSD`, `PNG`, `JPG`, `TIFF`, `PDF` (layered + vector type) | `PNG` / `JPG` (free capped at **720 px** width; HD unlocked on Pro) | `Searchable PDF`, `Word`, `Excel`, `PowerPoint`, `ePub`, `HTML` |
| **9. Pricing** (Dec 17–18, 2026) | **INR packs:** `₹349`/25 (`₹14`), `₹979`/100 (`₹9.8`), `₹2,099`/300 (`₹7`), `₹159->₹111`/5; `$ USD` option in Studio | Dedicated `/pricing` returned `404`; homepage snippets list `$69`, `$99` | **PAYG:** `$6.99`/10 (`$0.69`), `$9.99`/20 (`$0.49`), `$19.99`/50 (`$0.39`); **Monthly subs:** `$6.99–$19.99/mo` (`$0.16–$0.34/img` annual/mo) | **Canva Free:** trial AI limits.<br>**Canva Pro:** ~`$10–$15/mo` (`~$120–$144/yr` by region) | **Free** (ad-supported unlimited local edits); paid ad-free Premium tier | Single App ~`$22.99/mo` (annual billed monthly); Photography Plan ~`$19.99/mo` | **Free** (720 px cap); **Pro:** `$3/mo` billed yearly (`$36/yr`), `$5/mo` monthly | Win Standard ~`$99/yr` (`$16/mo`); Corporate ~`$165/yr` (`$24/mo`); Mac ~`$69/yr` |
| **10. Monetization** | One-time non-expiring credit packs (`1 cr/upload`, free re-edits) | Freemium + paid tiers (unclear due to 404 pricing page) | Hybrid: PAYG packs + Monthly/Annual credit subscriptions | SaaS recurring subscription + team seats | Display ads + low-friction Premium subscription | Recurring Creative Cloud subscription + enterprise seats | Monthly/Annual SaaS + API credits | Recurring yearly desktop/volume SaaS licenses |
| **11. Strengths** | Exact byte-level preservation outside masks, tilted table cell alignment, PAYG with zero subscription | Multi-tool bundle (`Remove`, `Translate`, `Photo Scanner`, `Resize`) on one landing page | Clear `$` PAYG pricing + `"1 credit edits unlimited boxes"` + online `History` tab | Best full template design ecosystem; clean `Grab Text` workflow inside Canva docs | **100% browser local CPU/GPU**, zero file uploads, PSD + multi-layer control free | Unmatched precision, layered PSD + Adobe Fonts sync + Illustrator/InDesign interoperability | Fastest 1-click object/text erasure at `$3/mo` | Best multi-page PDF OCR, table extraction, and legal doc comparison |
| **12. Weaknesses** | `6–26s` live font waits, 2-cluster serif/mono misses, `3°` skew collisions, raster-only PDFs, no project hub | `/pricing` 404 hurts trust; AI inpaint blurs nearby background textures | Higher cost per image (`$0.39–$0.69` PAYG vs TypeInPic `₹7–₹14` = `~$0.08–$0.17`), image-focused (no 40p PDF studio) | Pro subscription paywall; regenerates pixels & alters fonts/layout on export | Steep manual clone-stamping + font-hunting curve (`10–15 min` vs `30s`) | `$23/mo` recurring lock-in; `Match Font` Latin-only & heavyweight UI for a 10-second typo edit | Cannot type replacement text at all | Expensive yearly sub (`$69–$165`); weak at photographic posters, shadows, textures |
| **13. Customer value prop** | *"Swap text in any photo/PDF in 30s at 1:1 original quality without subscriptions"* | *"All-in-one AI image text toolkit"* | *"Fix photo/poster text keeping the exact look in seconds"* | *"Lift text out of screenshots directly into Canva designs"* | *"Full Photoshop power free in any browser with privacy"* | *"Professional creative control from pixel retouch to vector print"* | *"Remove unwanted objects & text in one brush stroke"* | *"Turn scanned paperwork into reliable editable Office/PDF files"* |

---

## 6. Competitor Comparison

The matrix highlights clear structural differences across accuracy, workflow speed, and pricing:

- **What competitors do better than TypeInPic:** **ReWords.AI** has an online `History` workspace tab and transparent USD PAYG/subscription pricing with no `404` policy confusion; **Photoshop** cleanly handles complex layered PSDs, curves, and Adobe Fonts sync without 2-cluster overfitting; **Canva** converts extracted elements into full reusable templates; **Photopea** processes files 100% locally in-browser with zero cloud privacy exposure or per-upload credit friction; **ABBYY FineReader** outputs searchable, font-embedded multi-page PDFs with true layout tables; and **Cleanup.pictures** charges just `$3/mo` for unlimited HD erasures.
- **Where TypeInPic can differentiate:** **1:1 bit-exact pixel preservation outside edited boxes** (proved live on Poster #1: `0` changed pixels across `1.29M` untouched pixels) paired with **true pay-as-you-go INR/USD credit packs (`₹7–₹14` per page) with free re-edits**. Most AI tools (`Canva`, generic diffusion) slightly mutate surrounding background grain and compression blocks; manual tools (`Photoshop`, `Photopea`) require 10+ minutes of masking and font hunting.
- **Missing capabilities in TypeInPic today:** Per-region serif/monospace/non-Latin optical accuracy, skew-normalized line merging without collision (`BUG-02`/`03`), searchable/vector text layers in exported PDFs (`BUG-06`), blur/noise matching so replacement glyphs blend into soft photos, and a simple cross-device project history tab (`BUG-10`).
- **Underserved segments:** Indian/SMB shopkeepers, e-commerce sellers updating Hindi + English pricing flyers and menus via UPI (`₹7–₹14` vs. `$23/mo` Photoshop), and operations/finance teams editing one total or date on a scanned invoice without installing heavy desktop software.
- **Why customers would pay for TypeInPic:** A one-time `₹349` pack (`25` uploads, never expires) beats `$22.99/mo` Adobe Creative Cloud or `$10–$15/mo` Canva Pro whenever a user edits a handful of posters, receipts, or PDF pages per month and cares that stamps, borders, and faces stay untouched.
- **Why users choose established alternatives:** Anyone already paying for Canva Pro/Photoshop sticks with one workflow; enterprise teams needing searchable legal PDFs (`pdftotext`-compliant) choose ABBYY/Acrobat; and users burned once by `Open Sans 700` replacing serif pricing or `"SOUTHSTAR SUPPLY LLC"` colliding over `"SUPPLY CO."` lose confidence and fall back to Photopea/Photoshop.

---

## 7. Market Opportunities

### Opportunity 1 — Skew-Normalized OCR Line Assembly & Collision Guard
- **Customer problem:** Real smartphone scans rarely sit at `0.0°`. At just `3.0°` tilt (`test_02_scanned_invoice.pdf`), single lines shatter into reversed fragments (`SUPPLY` / `CO.` / `NORTHSTAR`), causing replacement text to overlap untouched words while `$175.00` snaps horizontal next to `-3°` rows.
- **Existing market gap:** Pure image inpainters ignore line structure altogether, while OCR tools like FineReader reflow documents onto plain white pages instead of editing inside the original tilted scan pixels.
- **Proposed feature:** Fit dominant document skew from median polygon angles (`measuredRotation`), rotate word coordinates onto that axis strictly during OCR line grouping (never touching source background pixels), eliminate the `~2.5°` UI zero-snap cliff inside tables, and add automatic box-collision checking before commit.
- **Technical feasibility:** **High.** All `measuredRotation` scalars already exist inside layer JSON metadata (`test_02_scanned_invoice p.typeinpic.json`); this is a geometric pre-pass plus canvas boundary check.
- **Differentiation:** Enables genuine click-to-edit on real phone-photographed receipts, bills, and crooked restaurant menus where competitors either refuse or smear text.
- **Monetization potential:** Directly protects credit retention on first-time users testing smartphone photos instead of pristine PNG screenshots.
- **Implementation difficulty:** **Low–Medium** (Week 2 engineering sprint).

### Opportunity 2 — Per-Region Script-Gated Optical Font & Weight Ranker (`optical_ranker`)
- **Customer problem:** Today `Identify font` takes `6.2 s–25.9 s`, clusters heterogeneous fonts together, misses serifs (`$4.50`, `NORTHSTAR`) and monospace (`SKU -4082`, `$99.00`), drifts regular (`400`) into bold (`700`), and marks Latin `Open Sans 700` as `EXACT` on Hindi text.
- **Existing market gap:** Adobe Photoshop `Match Font` explicitly only supports **Latin** scripts, Canva substitutes generic library fonts, and ReWords hides matching controls. No lightweight browser editor gives fast, honest script-aware optical matching + weight stability.
- **Proposed feature:** Replace 2-cluster propagation with per-layer coarse-to-fine ranking (`optical_ranker` TV stroke-width + Sobel gradient cosine + ±1 px alignment), run a sub-millisecond Unicode script filter (`Latin` vs. `Devanagari` vs. `CJK`/`Arabic`) before Stage 1, cache font metric metadata once per session so zero unneeded `.ttf` files download, and surface honest `Exact match` / `Close match` / `Upload .ttf` labels.
- **Technical feasibility:** **High.** Proven offline in [`prototype/`](prototype/README.md) (`34.23 ms` mean, `0.95 MB` peak memory, `0.00%` `400 -> >=600` drift).
- **Differentiation:** Matches TypeInPic's `sub-1s` engineering blog promise in live Studio UX and turns regional multi-script documents (India/SEA SMBs) into a defensible wedge.
- **Monetization potential:** Higher export satisfaction lifts free-to-Starter-Pack (`₹349`) conversion and differentiates Pro/Studio packs (`₹979`/`₹2,099`).
- **Implementation difficulty:** **Medium** (Week 3 rollout behind a feature flag).

### Opportunity 3 — Print-Scaled Searchable PDF Export & Light Project History
- **Customer problem:** Uploaded PDFs lock export to bitmap-only PDFs (`1414×2000 pts`, `0` selectable text, `0` embedded fonts), and local-only IndexedDB drafts vanish on a second computer or incognito tab while `/dashboard` returns `404`.
- **Existing market gap:** Browser raster editors (Photopea, ReWords, PhoText) flatten PDFs or lack PDF multi-page editing; ABBYY/Acrobat charge `$69–$165+/yr` subscriptions.
- **Proposed feature:** Keep original PDF physical MediaBox scaling (`72 / sourceDpi`), embed an invisible searchable text layer (`renderMode=3`) over the pixel-preserved page raster, optionally allow `PNG`/`JPG` export for single-page PDFs, and persist lightweight JSON layer state (without storing redundant uncompressed images long-term) for signed-in history inside `/studio`.
- **Technical feasibility:** **Medium–High.** All OCR word boxes and edited spans are already computed in `.typeinpic.json` (`~5 MB` with plates, `<150 KB` layer metadata alone).
- **Differentiation:** Bridges raster photo preservation and searchable PDF usability under a pay-as-you-go credit model.
- **Monetization potential:** Unlocks `10–40` page Pro/Studio packs (`₹979`/`₹2,099`) for accountants, legal ops, and students who currently bounce once `pdftotext` returns blank.
- **Implementation difficulty:** **Medium** (Week 4 milestone).

---

## 8. Independent Product Opinion

**1. Would you personally use TypeInPic?**  
Yes, specifically for quick edits on flat PNG/JPEG posters, social screenshots, and table figures where untouched borders matter—because setting up masks and font guesses in Photopea or GIMP for one typo takes five times longer. I would **not** trust it right now for multi-script posters, formal serif certificates, tilted smartphone receipts, or official searchable PDFs without fixing `BUG-02`–`BUG-06` first.

**2. Would you pay for it?**  
For personal casual use (`2–5` images a year), two free credits cover occasional needs, or I'd use Photopea for free. For recurring freelance, e-commerce menu updates, or studio work (`25–100` edits across months), yes: the `₹349` Starter (`₹14/gen`) or `₹979` Pro (`₹9.8/gen`) one-time non-expiring packs are reasonably priced and avoid `$12–$23/mo` subscription waste, **assuming** serif/monospace font matching and export retries (`BUG-01`, `BUG-04`) work cleanly on first click.

**3. What is its biggest weakness?**  
The gap between what the interface *promises* (`Matched · Open Sans 92%`, `"sub-1s optical matching"`, `"Multi-page PDF editing"`) and what happens on real heterogeneous or slightly tilted files: 2-cluster sans overfitting (`0%` serif/mono recall live), `6–26 s` font wait times, line fragmentation + text collision on a routine `3.0°` scan tilt, and HTTP `200 reconstruction-failed` / `server-export-unavailable` export failures.

**4. What could prevent a first-time user from returning?**  
Burning one of only **2 free signup credits** on a slightly crooked smartphone receipt (`test_02`), waiting `25 seconds` to load + `9 seconds` per font click, getting bold geometric sans over a serif/mono table, watching a single edited word collide onto its untouched neighbor (`SOUTHSTAR SUPPLY LLC`), and then hitting `"Export refused: server-export-unavailable"` or receiving a flat unsearchable `19"×27"` bitmap PDF. Notice a new user who spends both credits discovering these quirks hits a paywall before experiencing a clean end-to-end win.

**5. Which feature should be built first?**  
Ship **reliable export recovery (`BUG-01`) + skew-normalized OCR line grouping with collision protection (`BUG-02`, `BUG-03`)** ahead of anything else, closely followed by replacing 2-cluster font propagation with per-layer optical ranking (`BUG-04`, `BUG-05`). Fixing `BUG-01`–`BUG-03` directly saves wasted user credits immediately with small code changes; upgrading the ranker turns the core differentiator from fragile into repeatable.

**6. What would you remove or simplify?**  
Remove or hide broken/confusing dead ends right away: replace the static `Polish` button if it leaves `-Storewide` unchanged (`BUG-12`) with deterministic regex spacing cleanup, drop the legacy `textora` error strings and cookie/IDB names (`BUG-07`), align `/guide` and `/compare` copy (`BUG-08`, `BUG-11`), and remove the active dark `Open File` button above the `0 credits left` wall so it doesn't invite a dead click (`BUG-10`).

**7. What is the biggest business-model concern?**  
Two unit-economics risks stand out. First, `1 credit per upload` gives unlimited **free** server-side re-edits, `/api/typography/render` synthesis, `/api/v1/translate` LLM calls, and multi-format `/api/export` downloads forever. On heavy `40-page` PDFs (`₹7/page` = `₹280`), a power user running repeated whole-document translations and server exports can push inference/compute costs past gross margin unless translations are capped per credit and repeat exports shift to client WebAssembly/Canvas where possible. Second, because accounts get only `2` one-time credits and `/dashboard` doesn't sync history across devices, casual users either churn if credit #1 fails on a tilted receipt or re-create burner accounts.

**8. Does the product have a realistic market opportunity?**  
**Yes, a clear niche if execution catches up to the positioning.** Adobe Photoshop (`$23/mo`, Latin-only `Match Font`) and ABBYY FineReader (`$99–$165/yr`) overcharge occasional users; Canva Pro and diffusion editors mutate untouched pixels and force monthly recurring plans. Pay-as-you-go INR + USD packs (`$0.08–$0.17/image` at volume vs. ReWords's `$0.39–$0.69` PAYG) backed by provable bit-exact pixel isolation outside edits addresses real price-sensitive SMB, e-commerce, and documentation workflows—provided font accuracy, skew handling, and export reliability hit production bar.

---

## 9. Proposed Technical Improvement

Among the candidate engineering areas listed in the assessment scope (OCR scoring, detection, typography matching, background inpainting, quality validation, latency, recovery), **Typography Similarity Ranking (`Identical Font & Weight Accuracy + Calibration`)** delivers the highest measurable leverage for an AI/ML Engineer Intern:

- **Direct product pain observed:** Live Studio font clicks took `6.24 s–25.93 s` (`BUG-05`), failed on serif (`$4.50`, `NORTHSTAR`) and monospace (`SKU -4082`, `$99.00`), drifted regular (`400`) strokes into bold (`700`) on blurred/regular crops, labeled Devanagari `Open Sans 700 EXACT` (`BUG-04`), and relied on 2-cluster approximations rather than per-layer visual verification.
- **Technical feasibility:** A two-stage coarse-to-fine ranker runs purely on lightweight `numpy` + `Pillow` CPU arrays (`<1 MB` peak memory, `~34 ms` per crop) without altering production servers or GPU budgets, directly generalizing to TypeInPic's `/api/v1/fonts` pipeline.
- **Clear measurable targets:** Cut `400 -> >=600` weight drift from `~44%` toward `0%`, lift family + weight accuracy on JPEG compression and camera blur, keep warm latency well under `<50 ms`, and reject out-of-catalog fonts instead of stamping `EXACT`.

---

## 10. Prototype and Implementation

I built a standalone, self-contained package at [`prototype/`](prototype/README.md) (`optical_ranker`, dependencies listed in [`requirements.txt`](prototype/requirements.txt): `numpy>=1.26.0`, `pillow>=10.0.0`, `pytest>=8.0.0`). It compares a naive Otsu + brute-force baseline against a four-part optical matching pipeline tested against **54 real Linux system Latin font cuts** (Noto, Liberation, FreeSerif/FreeSans, Carlito, Hack, etc.) plus **8 held-out out-of-catalog cuts** (`AdwaitaSans`, `AdwaitaMono`, `FreeMono`, `NotoSerifDisplay`).

### 10.1 System Architecture & Modules ([`prototype/src/optical_ranker/`](prototype/src/optical_ranker/))

| File | Responsibility | Key Implementation Details |
| :--- | :--- | :--- |
| [`catalog.py`](prototype/src/optical_ranker/catalog.py) | Font discovery & compact precomputation | `FontCatalog.from_paths` parses `.ttf`/`.otf` weight (`100–900`) & italic tags, caches `FreeType` handles (`load_pil_font`), and stores lightweight per-cut geometric priors (`stem_per_em`, `fill_density`, `probe_aspect`, `is_mono`). |
| [`features.py`](prototype/src/optical_ranker/features.py) | Background-aware feature & stroke-core extractor | `extract_query_features` samples a `2 px` border ring to compute background median + `90th`-percentile MAD noise floor (`×1.25`), estimates Laplacian sharpness (`< 0.012`) & edge halo fraction (`> 0.85`) to adapt foreground thresholding (`0.25 -> 0.44`), isolates stroke cores with **scale-adaptive switching** at `h = 16 px` (`h >= 16`: 4-connected erosion + `gamma=1.55` under blur; `h < 16`: 42nd-percentile mask + `gamma=1.25` to avoid hollowing `1 px` stems), and measures horizontal shear projection variance (`-0.12` to `+0.28`) for italic detection (`shear >= 0.14`). |
| [`metrics.py`](prototype/src/optical_ranker/metrics.py) | Differentiable & continuous verification metrics | Computes IoU, Soft Dice, Sobel gradient orientation cosine similarity (`compute_gradient_similarity`), SSIM, NCC, and continuous sub-pixel **Total-Variation stroke width** (`2 * sum(alpha) / sum(\|gx\| + \|gy\|)` via `compute_tv_stroke_width`). |
| [`baseline.py`](prototype/src/optical_ranker/baseline.py) | Brute-force baseline matcher | Global Otsu foreground extraction + linear brute-force rasterization of all `54` cuts scoring `0.55 * IoU + 0.45 * NCC`. |
| [`improved.py`](prototype/src/optical_ranker/improved.py) | Two-stage weight-guarded ranker (`ImprovedFontMatcher`) | **Stage 1 (`_coarse_score_cut`):** Fast vector `getbbox` aspect ratio + weight-guarded stroke error (`0.44 * stroke_dist + 0.30 * aspect_dist + 0.12 * density_dist + italic_penalty`) applying an asymmetric **`1.45×` upward penalty** when `expected_sr > query_stroke_ratio` under suspected blur/small text. Prunes `54` cuts -> Top `K = 10` (`~81%` scan reduction).<br>**Stage 2 (`_best_subpixel_alignment`):** Renders Top-10 cuts, tests `±1 px` shifts, and optimizes `italic_factor * (0.42 * SoftDice + 0.36 * SobelGradientCosine + 0.22 * StrokeAgreement)`, outputting calibrated `Exact match` only when `composite >= 0.745` and `gradient_sim >= 0.58` (else `Close match` / `Uncertain`). |
| [`cli.py`](prototype/src/optical_ranker/cli.py) | CLI comparison runner | Runs baseline vs. improved matching on any cropped text PNG/JPG/WebP image with `--image` and `--text`. |

### 10.2 What This Prototype Explicitly Leaves Outside Scope (Limitations)

- **No production Studio backend/font corpus access:** Evaluated on `54` local system Linux Latin `.ttf`/`.otf` cuts (`NotoSans`, `NotoSerif`, `Liberation`, `Free`, `Hack`, `Carlito`), not TypeInPic's full `210+` proprietary server corpus (`SF Pro Display`, `Google Sans`, `Aptos`).
- **Latin-only evaluation:** As seen in Credit #1 (`"नया संग्रह 2026"`), handling Devanagari/CJK/Arabic reliably requires an upstream Unicode script filter and script-specific vertical zone priors (headline shirorekha bar vs. matras) not yet trained into this Latin prototype.
- **Rectified upright / mildly italicized crops:** Assumes line detection/rectification occurs upstream (`±16°` shear handled cleanly, extreme 45° warp or curved bottle paths require perspective unwarping first).
- **Tight clone ambiguity at `<=13 px`:** Metric clones like `LiberationSans` vs. `FreeSans` coalesce inside 1-pixel bitmap grids at small UI heights (`small_ui` trade-off detailed below).

---

## 11. Evaluation and Results

All tests and benchmarks were executed deterministically using [`examples/generate_examples.py`](prototype/examples/generate_examples.py), [`benchmarks/run_benchmark.py`](prototype/benchmarks/run_benchmark.py), [`benchmarks/results.json`](prototype/benchmarks/results.json), and [`tests/test_ranker.py`](prototype/tests/test_ranker.py) on `60` synthetic-degraded crops across `6` buckets (`52` in-catalog + `8` out-of-catalog cuts).

### 11.1 Aggregate Baseline vs. Improved Comparison

| Metric | Naive Baseline (Otsu + IoU/NCC) | Improved (`optical_ranker`) | Change |
| :--- | :---: | :---: | :--- |
| **Top-1 Family Accuracy** (`52` in-catalog) | `65.38%` | **`84.62%`** | **+19.24 pp** |
| **Top-3 Family Recall** (`52` in-catalog) | `75.00%` | **`94.23%`** | **+19.23 pp** |
| **Exact Weight Accuracy** (`52` in-catalog) | `46.15%` | **`84.62%`** | **+38.47 pp** |
| **Exact Family + Weight Cut Accuracy** | `40.38%` | **`71.15%`** | **+30.77 pp** |
| **Regular (`400`) -> Bold (`>=600`) Drift** | `44.44%` | **`0.00%`** | **-44.44 pp (eliminated)** |
| **Mean Rendering Alignment SSIM** (`60` all) | `0.5374` | **`0.8282`** | **+0.2908** |
| **Warm Latency (Mean / P50 / P95 ms)** | `63.81 / 60.63 / 90.55 ms` | **`34.23 / 33.89 / 43.92 ms`** | **1.86× mean (2.06× P95)** |
| **Peak Memory (`tracemalloc`)** | `2.05 MB` | **`0.95 MB`** | **-53.7%** |
| **OOC Non-Exact Rejection Rate** (`0.745 / 0.58`) | N/A | **`75.00%`** (`6/8` rejected; Calib F1 `0.8261`) | Prevents false `Exact` claims |

### 11.2 Per-Bucket Results & Visual Side-by-Side Proof

| Condition Bucket (Count) | Baseline -> Improved Top-1 Family | Baseline -> Improved Exact Weight | Baseline -> Improved Bold Drift | Baseline -> Improved SSIM | Mean Speedup |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `clean_digital` (12) | `91.67% -> 100.00%` | `75.00% -> 100.00%` | `0.00% -> 0.00%` | `0.8255 -> 0.9134` | `1.77×` |
| `small_ui` (10) | `80.00% -> 70.00%` | `50.00% -> 80.00%` | `40.00% -> 0.00%` | `0.6886 -> 0.7131` | `1.68×` |
| `jpeg_compressed` (10) | `40.00% -> 80.00%` | `0.00% -> 100.00%` | `100.00% -> 0.00%` | `0.2792 -> 0.8669` | `1.73×` |
| `camera_blur` (10) | `10.00% -> 70.00%` | `30.00% -> 50.00%` | `100.00% -> 0.00%` | `-0.0383 -> 0.8440` | `2.44×` |
| `textured_low_contrast` (10) | `100.00% -> 100.00%` | `70.00% -> 90.00%` | `0.00% -> 0.00%` | `0.8335 -> 0.8897` | `1.91×` |
| `out_of_catalog` (8) | N/A | N/A | N/A | `0.5887 -> 0.6991` | `1.61×` |

Note the honest failure trade-off on **`small_ui` (`10–14 px`)**: removing `40%` bold weight drift raised Exact Weight accuracy (`50% -> 80%`) while lowering Top-1 Family from `80%` to `70%` (`in_catalog_exact_rate_pct` dropped to `30.0%`). At `11 px`, single-pixel sans families (`NotoSans` vs. `LiberationSans`) collide closely enough that strict stroke-width agreement trades off marginal family separation to guarantee zero weight inflation and honest `"Close match"` badges.

| JPEG Compression (`0% -> 100%` Weight, `40% -> 80%` Family) | Camera Blur (`10% -> 70%` Family, `-0.038 -> 0.844` SSIM) | Out-of-Catalog Honesty (`75%` Non-Exact Gate) |
| :---: | :---: | :---: |
| ![JPEG compression comparison](prototype/examples/outputs/compare_jpeg_compressed.png) | ![Camera blur comparison](prototype/examples/outputs/compare_camera_blur.png) | ![Out of catalog comparison](prototype/examples/outputs/compare_out_of_catalog.png) |

**CLI Verification (`examples/inputs/22_jpeg_NotoSans_400.png`, `--text "Invoice #4082"`):**
- Baseline predicted `NotoSans 900 Italic` (`score 0.4088`, `SSIM 0.3243`, `56.8 ms`)
- Improved predicted `NotoSans 400 Exact match` (`conf 0.7647`, `dice 0.6786`, `grad_sim 0.8486`, `stroke_agree 0.7918`, `24.84 ms`)
- Automated unit & integration tests: `pytest -p no:cacheprovider -v tests/test_ranker.py` -> **8/8 passed (`0.74 s`)**.

---

## 12. First 30-Day Plan

As an AI/ML Engineer Intern onboarding onto a fast-moving remote team, realistic milestones depend on getting read access to the production font service, OCR pipeline logs, and export worker before changing live inference paths.

### Week 1 — Architecture Understanding, Issue Reproduction & Evaluation Dataset
- **Deliverable:** Local development setup running; minimal reproducible CI fixtures mirroring `test_01` (mixed typography poster) + `test_02` (`3.0°` skewed PDF invoice) + trace logs capturing `BUG-01` (`reconstruction-failed` / `server-export-unavailable`), `BUG-02` (tilted line splits), and live `Identify font` latency bottlenecks (`6–26 s`).
- **Success criteria:** Every major bug from Section 4 reproduces deterministically on staging/local; automated harness logs OCR CER, `400 -> 700` drift rate, untouched pixel diff (`<= 0`), and P50/P95 export & font latencies.
- **Dependencies:** Repo access, staging API keys (Cloud Vision / PostgreSQL / sample font catalog), existing test suite onboarding.
- **Risks:** Local machine missing production font weights or C libraries; Cloud Vision sandbox quota limits.
- **Validation method:** CI run producing deterministic JSON baseline metrics across >=60 real/synthetic samples.

### By Day 15 — First Measurable Improvement & Automated Regression Gate
- **Deliverable:** Two targeted fixes merged behind feature flags or staging: (a) skew-normalized OCR word projection + removing the `2.5°` `snapForUI` cliff (`BUG-02`, `BUG-03`) + collision guard warning, and (b) fixing `ed()` export error propagation & automatic single retry (`BUG-01`), plus removing `textora` naming leaks (`BUG-07`).
- **Success criteria:** `3.0°` test invoice keeps `"NORTHSTAR SUPPLY CO."` grouped as one line with `0` word overlaps on `"SOUTHSTAR SUPPLY LLC"`, table rows align consistently without `0°` outlier rows, and `Export refused: server-export-unavailable` false triggers drop near `0%` on transient lag.
- **Dependencies:** Senior review on geometry bounds and `ExportModal` error schema changes.
- **Risks:** Changing OCR line-merge projection might accidentally merge two tightly spaced side-by-side table columns (`Espresso Latte` and `$4.50`).
- **Validation method:** Columnar table fixtures verifying horizontal gap thresholds prevent cross-column merges while preserving skewed single-line merges.

### By Day 30 — Ship Upgraded Optical Matcher & Evaluation Pipeline
- **Deliverable:** Replace 2-cluster posterior sharing with per-region Stage-1/Stage-2 optical font ranking (`optical_ranker` geometry + Sobel gradient cosine + TV stroke guard), Unicode script filtering (Latin vs. Devanagari/CJK/Arabic), precomputed session font-metric JSON, calibrated `Exact` / `Close match` disclosures, and an internal P50/P95 accuracy/latency evaluation report + prioritized Month-2 backlog (searchable PDF `renderMode=3` text layers, blur-sigma rendering matching).
- **Success criteria:** Serif/monospace top-1 accuracy jumps cleanly from observed baseline toward `>= 80%` on staging test sets, `Regular -> Bold` drift drops below `<= 2%`, live `Identify font` median wall-clock drops under `<= 1.5 s` end-to-end (matching cached CDN fonts), and `0` regressions on `100%` untouched pixel preservation outside edited masks.
- **Dependencies:** Production font catalog metric extraction job (precomputing `stem_per_em`, `fill_density` once at deploy/ingest), CDN cache headers on `/api/v1/fonts/file/*`.
- **Risks:** Unseen custom brand fonts triggering user confusion if too many drop into `Uncertain` without clear `"Upload .ttf"` CTAs; high CPU load if large PDFs run per-layer matching eagerly instead of on-click/viewport priority.
- **Validation method:** Shadow-mode / A-B accuracy comparison against old cluster matching across real staging samples + automated PR regression gate blocking any weight-drift or pixel-integrity violation.

### Ownership Boundaries
- **Independently owned:** Building evaluation datasets/scripts, tuning thresholds offline in `optical_ranker`, adding regression tests (`pytest`/Playwright), fixing spacing/locale/copy bugs (`BUG-07`, `BUG-12`, `BUG-13`), writing benchmark reports.
- **Team support needed:** Staging environment access, Cloud Vision cost limits/fixtures, CDN caching setup for `/api/v1/fonts/file/*`, existing telemetry schemas.
- **Requires senior engineering review:** Changes touching `/api/export` server compositors, PDF `renderMode=3` output streams, OCR line clustering thresholds affecting live user canvases, auth cookies/ledger schemas (`textora_session`), and feature-flag rollouts.

---

## 13. Decision-Making Responses

**1. You discover a critical bug, but fixing it could break another part of the application. What do you do?**  
Stop before touching main logic and isolate the blast radius. First write a minimal failing test reproducing the critical bug (for instance, changing OCR line merging to fix `"NORTHSTAR SUPPLY CO."` splitting at `3°` risks merging adjacent table columns like `"Espresso Latte"` and `"$4.50"`). Next, write guard tests covering the adjacent behavior (`column gap > space threshold` stays separate), guard the change behind a reversible feature flag or scoped condition, run the full regression suite on both cases, and review the diff + test trade-offs with a senior engineer before deploying globally.

**2. You disagree with a technical decision made by your senior. How do you handle it?**  
Keep the conversation grounded in measurable evidence rather than taste or ego. Reproduce the trade-off on a small test slice first—for example, if a senior prefers keeping global 2-cluster font propagation for speed while I see it crushing serif/mono recall, I would run a 30-sample comparison showing exact failure screenshots, P95 latency (`~34 ms` per region vs. cluster savings), and memory usage (`0.95 MB`). Present the numbers plainly alongside risks of *both* approaches, highlight constraints I might be missing (e.g., server CPU caps), and once we align on priorities, commit fully to executing whichever decision the team ships.

**3. You finish assigned tasks early and notice an unrequested improvement. What happens next?**  
Quickly check priority and maintenance cost before coding anything large. If it is a tiny zero-risk polish tied directly to current work (like fixing missing `-Storewide` spacing tests or a dead typo in copy), handle it in a clean separate PR so reviews stay focused. If it involves architecture or schema changes (like adding `renderMode=3` searchable PDF text layers or migrating `textora_session` cookies), prototype/scope it in a concise note—problem observed, estimated effort, user impact, and risk—ask whether it belongs in the sprint or backlog, and avoid dropping unreviewed complexity onto production.

**4. You have limited time and three simultaneous problems. How do you prioritize?**  
Triage strictly by **user severity, credit/data loss, and workaround availability**:
- *P0 (Fix immediately):* Broken core revenue/completion or data/credit loss—for example, `Export refused: server-export-unavailable` locking users out of downloading after spending credits (`BUG-01`), or silent text collisions/corruption (`BUG-02`).
- *P1 (Next up):* Core quality degradation with partial manual workarounds—like slow/mismatched `Identify font` (`6–26 s` + wrong weight `BUG-04`/`05`), where users can manually swap font/weight in Style until shipped.
- *P2 (Defer cleanly):* Cosmetic or low-frequency polish—like untranslated `/hi` navbar strings (`BUG-13`) or static `/careers` link cleanup (`BUG-14`). Communicate upfront what gets deferred and why so stakeholders aren't surprised.

**5. Two weeks into development, your proposed solution is clearly not working. What do you do?**  
Surface the miss early rather than tuning parameters blindly for another week hoping numbers improve. Bring concrete diagnostic proof to the team showing *where* it fails (for example, seeing our prototype's `11 px` small-UI accuracy plateau at `70%` vs `80%` baseline, or noticing latency only improves offline while `.ttf` downloads dominate network time), preserve whatever sub-components *did* prove useful (like clean border background noise filtering and telemetry fixtures), propose a simplified fallback or pivot backed by data, and reset Week 3–4 milestones honestly around what actually works.

---

## 14. References and Appendix

### Inspected Live Endpoints & Captures
- **TypeInPic Public & Docs:** [`landing.html`](evidence/landing.html) (`https://typeinpic.com`), [`studio.html`](evidence/studio.html) (`https://typeinpic.com/studio`), [`pricing.html`](evidence/pricing.html) (`https://typeinpic.com/pricing`), [`compare.html`](evidence/compare.html) (`https://typeinpic.com/compare`), [`guide.html`](evidence/guide.html) (`https://typeinpic.com/guide`), [`blog_optical.html`](evidence/blog_optical.html) (`https://typeinpic.com/blog/how-optical-font-matching-works`), [`careers.html`](evidence/careers.html) (`https://typeinpic.com/careers`), [`privacy.html`](evidence/privacy.html) (`https://typeinpic.com/privacy`), [`terms.html`](evidence/terms.html) (`https://typeinpic.com/terms`), [`refunds.html`](evidence/refunds.html) (`https://typeinpic.com/refunds`), `https://typeinpic.com/hi`, [`robots.txt`](evidence/robots.txt), [`sw.js`](evidence/sw.js), [`studio_headers.txt`](evidence/studio_headers.txt).
- **Direct HTML Fetches (`curl` 200 OK except noted, Dec 17–18, 2026):** PhoText (`https://photext.ai`, [`comp_photext.html`](evidence/comp_photext.html); `/pricing` 404 in [`comp_photext_pricing.html`](evidence/comp_photext_pricing.html)), ReWords.AI (`https://rewords.ai`, [`comp_rewords.html`](evidence/comp_rewords.html); `https://rewords.ai/pricing`, [`comp_rewords_pricing.html`](evidence/comp_rewords_pricing.html)), Photopea (`https://www.photopea.com`, [`comp_photopea.html`](evidence/comp_photopea.html)), Cleanup.pictures (`https://cleanup.pictures`, [`comp_cleanup.html`](evidence/comp_cleanup.html)), ABBYY FineReader PDF (`https://pdf.abbyy.com/`, `https://pdf.abbyy.com/pricing/`).
- **Web Search Indexed Official Docs (HTTP `403` to bare `curl`, Dec 17–18, 2026):** Canva Pricing & Magic Studio `Grab Text` (`https://www.canva.com/pricing/`, `https://www.canva.com/help/grab-text/`), Adobe Photoshop & `Match Font` (`https://www.adobe.com/products/photoshop.html` HTTP `200`; `https://www.adobe.com/products/photoshop/pricing.html`, `https://helpx.adobe.com/photoshop/using/match-font.html` HTTP `403` to curl).

### Reproducing the Prototype & Tests Locally
```bash
cd prototype
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate 60 deterministic crops (requires Linux system fonts in /usr/share/fonts)
PYTHONPATH=src python3 examples/generate_examples.py

# 2. Run 60-sample baseline vs. improved benchmark & write results.json + side-by-side PNGs
PYTHONPATH=src python3 benchmarks/run_benchmark.py

# 3. Inspect a single sample via CLI
PYTHONPATH=src python3 -m optical_ranker.cli \
  --image examples/inputs/22_jpeg_NotoSans_400.png --text "Invoice #4082"

# 4. Run full automated unit test suite (8 tests)
PYTHONPATH=src pytest -v tests/test_ranker.py
```

### Reflection (Assessor Note)
If I had another week beyond the two complimentary credits, I would run three extra tests I stayed clear of to stay within the free tier: memory profiling a 25–40 page PDF inside IndexedDB (`textora-editor`) to find browser heap pressure limits, testing the `Erase` brush/circle/lasso tools over repeating fabric textures and diagonal watermarks, and adding blur-sigma estimation so replacement glyphs on soft camera captures blend visually rather than standing out razor-sharp beside out-of-focus neighbors. Generating ground-truthed images before entering `/studio` proved essential here—without inspecting `.typeinpic.json` posteriors, `pdftotext`, and untouched pixel counts directly, it would have been easy to accept `Matched · Open Sans 92%` at face value.
