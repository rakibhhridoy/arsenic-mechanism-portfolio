# Environment & runtime notes

## Tested platform
- macOS (Darwin 24.x), Apple silicon, **CPU only** (no GPU required)
- Python 3.11.15 (Anaconda)
- Package versions pinned in `requirements.txt`

## Approximate per-step runtime (CPU)
| Step(s) | Wall time |
|---|---|
| 01–03 cohort + EDA | seconds each |
| 04 pooled PCMCI | ~30 s |
| 05 robustness (200 boots + NOTEARS) | ~2–4 min |
| 06 zone-stratified PCMCI (100 boots ×4 zones ×2 scales) | ~2–4 min |
| 07 PHREEQC (2,380 well-states) | ~1–2 min |
| 08 SI-augmented PCMCI | ~1 min |
| 12–13 baselines | ~1 min each |
| 18 MAGNET classifier (LOZO ×4 × 5 seeds) | ~5–15 min |
| 22b–26 external transfer | ~1–2 min each |
| 27–34 figure rebuilds | seconds each |

A full `--all` run is on the order of 30–45 min on a laptop CPU.

## Two steps with external dependencies

### Step 10 — Google Earth Engine driver extraction
`step_10` calls `ee.Initialize(project="ee-arsenicbd")` and pulls Sentinel-2
spectral indices + weather summaries per well. This needs:
- an authenticated Earth Engine account (`earthengine authenticate`), and
- the project id changed to **your own** GEE project.

You do **not** need to run it: the extracted driver tables are shipped as
`data/processed/drivers_gee_wide.parquet` and `drivers_gee_long.parquet`, and
every downstream step reads those.

### Step 07 — PHREEQC speciation
`step_07` uses `phreeqpy`, which bundles the IPhreeqc shared library, plus the
`data/raw/phreeqc/wateq4f.dat` thermodynamic database. It re-runs cleanly once
`phreeqpy` installs. If installation fails on your platform, the speciation
outputs are shipped as `data/processed/*_phreeqc_si_long.parquet`.

## Determinism
`RANDOM_SEED = 42` is set for numpy / scikit-learn / xgboost / PCMCI bootstrap,
giving bit-reproducible results for steps 01–13 and 22b–26. The torch-based
MAGNET steps (18, 19, 20b's IG, 21/21b) average 5 fixed seeds per fold but can
vary at the ±0.01 AUC level across BLAS backends / hardware — see
`VERIFICATION.md`.

## Output location
Tables → `output/tables/*.csv` (+ a few `*.parquet`), figures →
`output/figures/*.png`. Override roots with `PAPER4_DATA_ROOT` /
`PAPER4_OUTPUT_ROOT`.
