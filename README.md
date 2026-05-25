# A regime-specific mechanism portfolio for arsenic mobilization in coastal Bangladesh

Reproduction package for the manuscript submitted to *Nature Water*
(NATWATER-26-1666). This repository reproduces **every headline statistic,
table, and figure** in the paper, starting from the raw source data.

- **Code** → this repository (single entry point: `paper4_pipeline.py`).
- **Data** → archived on Zenodo (`data/` below); unpack it into the repo root.

---

## 1. What's here

```
paper4_pipeline.py     ← single-file pipeline: all 37 analysis steps + config
requirements.txt       ← pinned Python 3.11 environment
README.md              ← this file
ENVIRONMENT.md         ← platform notes, GEE / PHREEQC caveats, runtimes
data/                  ← (from Zenodo) raw + processed inputs, ~47 MB
  raw/
    bangladesh/        ← Paper-3 harmonized + matched-well + PHREEQC tables
    phreeqc/           ← wateq4f.dat thermodynamic database
    brgm_ades/         ← BRGM ADES (France) paired-well vectors
    usgs_nwis/         ← 51 USGS NWIS (USA) per-state result parquets
  processed/           ← pre-computed tier cohorts, GEE drivers, PHREEQC SIs
output/                ← created on run: tables/ and figures/
tools/
  build_single_file.py ← how paper4_pipeline.py was assembled from scripts/
  manifest.md          ← provenance: which step makes which table/figure
```

The 34 original numbered scripts plus `config.py` / `zone_config.py` were
concatenated into `paper4_pipeline.py`; `tools/build_single_file.py` documents
that transform exactly.

## 2. Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python paper4_pipeline.py --list          # show all steps + statuses
python paper4_pipeline.py --all --active  # run the full headline pipeline (recommended)
python paper4_pipeline.py --all           # also run deprecated ablation branches
python paper4_pipeline.py --step 06       # run a single step
python paper4_pipeline.py --from 12       # run from step 12 onward
```

Outputs land in `output/tables/*.csv` and `output/figures/*.png`. Override the
data/output roots with the `PAPER4_DATA_ROOT` / `PAPER4_OUTPUT_ROOT`
environment variables.

## 3. Pipeline layers (maps to the paper's Methods M1–M9)

| Steps | Layer / result | Paper section |
|------:|----------------|---------------|
| 01–03 | Cohort build, zone/QC, bulk-change EDA | M1, Results §1 |
| 04–06, 08 | PCMCI causal discovery + zone stratification (**H1**) | M3, Results §2–4 |
| 07 | PHREEQC saturation indices (**P2**) | M2, Results §1 |
| 09–11 | Well coordinates + GEE driver extraction | M4 inputs |
| 12–13 | Regression + classification baselines | M7 |
| 14–19 | MAGNET architecture progression (14–17, 19 deprecated) | M4 |
| 18 | MAGNET v3 endpoint classifier (headline) | M4–M6 |
| 20b | Three-way attribution convergence (**H2**) | M5, Results §5 |
| 21b | 2030 rank projection (**P1**) | M8, Results §7 |
| 22b–26 | Cross-regime transfer: BRGM + NWIS (**H3**) | M9, Results §6 |
| 27–34 | Manuscript figure rebuilds + packaging | — |

Each step carries a status, shown in `--list`:

- **(active)** — part of the headline pipeline; run by `--all` and `--active`.
- **`P` provenance** — regenerates a file already shipped in `data/processed/`
  and needs an external service or the raw `.bak` input (07 PHREEQC engine;
  09–11 Google Earth Engine driver build). Skipped by `--all` unless you pass
  `--include-provenance`.
- **`D` deprecated** — ablation branch retained for transparency (As-included
  leakage variants; MAGNET pretraining recipes that hurt performance).
  Documented in the paper as negative results / diagnostics, **not** used for
  any headline claim. Run by `--all`; skipped by `--active`.
- **`K` packaging** — composes the main figures into `Figure_1–4.png` for the
  journal upload portal (step 32). Produces no scientific result and needs the
  manuscript figure folder; always skipped by `--all`, run explicitly with
  `--step 32`.

`python paper4_pipeline.py --all --active` runs the complete headline pipeline
(active steps only) end-to-end from the shipped `data/processed/` inputs.

Note: step 21 (raw-probability 2030 projection) is **active** because step 21b
reframes its per-well output into the headline rank-based projection (P1);
the manuscript deprecates the *raw probabilities*, not the compute step.

## 4. Two steps that need external services (outputs pre-shipped)

The pipeline is fully reproducible **without** these two steps, because their
outputs are bundled in `data/processed/`:

- **Step 10 — GEE driver extraction** needs a Google Earth Engine account
  (`ee.Initialize`). The extracted Sentinel-2 / weather driver tables are
  shipped as `data/processed/drivers_gee_*.parquet`.
- **Step 07 — PHREEQC speciation** needs the `phreeqpy` engine (bundled
  IPhreeqc shared library). It re-runs cleanly if `phreeqpy` installs; the
  saturation-index outputs are also shipped as
  `data/processed/*_phreeqc_si_long.parquet`.

## 5. Reproduction status

Headline numbers verified to reproduce from the raw sources on a clean run
(macOS, Python 3.11, CPU) — see `VERIFICATION.md` for the side-by-side table.

## 6. Data sources & licensing

- **Bangladesh cohort** — 2020/2021 field campaigns (Paper 1 of this series,
  Zenodo `10.5281/zenodo.19148957`) joined to the 2012–2013 BWDB monitoring
  baseline (Bangladesh Water Development Board NWRD,
  http://www.hydrology.bwdb.gov.bd/). Entered here via the Paper-3 harmonized
  tables in `data/raw/bangladesh/`.
- **BRGM ADES** (France) — public, https://ades.eaufrance.fr/
- **USGS NWIS** (USA) — public, https://waterdata.usgs.gov/nwis
- **WATEQ4F** thermodynamic database — distributed with PHREEQC (USGS).

Code released under the MIT License (see `LICENSE`).

## 7. Citation

If you use this code or data, please cite the manuscript (citation block to be
finalised at acceptance) and the Paper 1 data deposit
(`10.5281/zenodo.19148957`).
