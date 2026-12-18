# Seasonal iron–arsenic coupling and decadal freshening in coastal Bangladesh groundwater

Reproduction package for the manuscript *"Seasonal iron–arsenic coupling and
decadal freshening in coastal Bangladesh groundwater: a comparability-audited
repeat-sampling study"* (resubmitted to *Scientific Reports*). It reproduces
every statistic, table and figure in the revised manuscript and its
Supplementary Information, starting from the source data.

This revision supersedes an earlier version of the paper titled *"A
regime-specific mechanism portfolio for arsenic mobilization in coastal
Bangladesh"*. The analysis steps behind that version are kept in the pipeline
for transparency and are flagged **`W` withdrawn** (see §3). The code as first
submitted is tagged `v1-natwater-submission`.

- **Code**: this repository (single entry point `paper4_pipeline.py`).
- **Data**: archived on Zenodo, https://doi.org/10.5281/zenodo.25401280
  (`data/` below). Unpack it into the repo root. Concept DOI for all versions:
  10.5281/zenodo.21176218.

---

## 1. What's here

```
paper4_pipeline.py     single-file pipeline: all numbered analysis steps + config
requirements.txt       pinned Python 3.11 environment
README.md              this file
ENVIRONMENT.md         platform notes, GEE / PHREEQC caveats, runtimes
VERIFICATION.md        manuscript number -> reproduced value, side by side
data/                  (from Zenodo) raw + processed inputs
  raw/
    bangladesh/        2012-13 BWDB records, harmonized 2012-13 and 2020-21
                       tables, matched-well table, PHREEQC table
    gis/               bgd_districts.geojson: NOT shipped (GADM licence);
                       download it yourself, see section 4
    phreeqc/           wateq4f.dat                         (withdrawn steps)
    brgm_ades/         BRGM ADES (France) paired-well vectors (withdrawn steps)
    usgs_nwis/         USGS NWIS (USA) per-state results     (withdrawn steps)
  processed/           tier cohorts, GEE drivers, PHREEQC SIs
output/                created on run: tables/ and figures/
tools/
  build_single_file.py how paper4_pipeline.py is assembled from scripts/
  manifest.md          which step makes which table / figure
```

## 2. Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python paper4_pipeline.py --list          # all steps + statuses
python paper4_pipeline.py --all --active  # revised-manuscript pipeline (recommended)
python paper4_pipeline.py --step 36       # one step
```

Outputs land in `output/tables/` (CSV, plus the LaTeX fragments of
Supplementary Tables S1–S12) and `output/figures/` (Figs 1–4, Fig. S1).
Override the data / output roots with `PAPER4_DATA_ROOT` / `PAPER4_OUTPUT_ROOT`.

## 3. Pipeline and the revised manuscript

| Step | What it does | Manuscript |
|-----:|--------------|------------|
| 01–03 | Cohort build (Tier B seasonal 2020–21; Tier C decadal 2012–13 vs 2021), zone assignment, QC | Methods: cohort construction |
| 12–13 | Baseline classifiers (the earlier version's RF; re-checked in 37) | SI Note 1 |
| 35 | Comparability audit: cohort flow, sampling calendar, charge-balance error, season-matched paired change, arsenic field-kit intervals | Results: comparability; Fig. 2; Tables S1, S2, S7 |
| 36 | PCMCI+ (contemporaneous) primary specification, eight-specification grid, spatial-block bootstrap, permutation null, zone and depth heterogeneity | Results: seasonal arsenic links; Fig. 3a–b; Tables S3–S5 |
| 37, 37n | Classifier audit: persistence baseline, leave-zone-out vs spatial-block AUC, SHAP against a within-zone permutation null (100 and 1000 draws) | Results: endpoint classification; Fig. S1; Table S9; SI Note 1 |
| 38 | Ion ratios (Na/Cl, base-exchange index, CAI-1), season-matched decadal comparisons | Results: decadal change; Fig. 4; Tables S8, S12 |
| 39, 39c | Log-ratio vs difference form of change (method-bias check); repeat on charge-balance-passing wells | Fig. 3c; Table S6 |
| 40 | Figures 1–4 and Fig. S1 | — |
| 41 | Supplementary Tables S1–S12 | — |

Step statuses in `--list`:

- **(active)**: part of the revised manuscript; run by `--all --active`.
- **`W` withdrawn**: analyses of the earlier version that the revised paper
  withdraws (zone-stratified PCMCI portfolio, MAGNET classifier and
  three-way attribution, PHREEQC saturation indices, 2030 projection,
  BRGM / NWIS external transfer, and their figures). The reasons are given in
  the manuscript Methods ("Analyses withdrawn from the earlier version") and
  SI Notes 1–2. Skipped by `--active`.
- **`D` deprecated**: ablation branches of the earlier version. Skipped by `--active`.
- **`P` provenance**: regenerates a file already shipped in `data/processed/`
  and needs an external service (07 PHREEQC engine; 09–11 Google Earth
  Engine). Skipped unless `--include-provenance`.
- **`K` packaging**: journal-portal figure merge for the earlier submission.

## 4. Data sources and licensing

- **2020–21 Bangladesh campaigns**: Zenodo `10.5281/zenodo.19148957`.
- **2012–13 BWDB coastal monitoring network**: Bangladesh Water Development
  Board and Institute of Water Modelling (2013), *Hydro-geological study and
  mathematical modelling to identify sites for installation of observation
  well nests …*, Final Report Vol-1 (Main Report) and Vol-5 (Water Quality),
  BWDB, Dhaka. Data portal: http://www.hydrology.bwdb.gov.bd/
- **District boundaries** (Fig. 1 only): GADM 4.1, Bangladesh level 2
  (https://gadm.org). The GADM licence does not permit redistribution, so the
  file is not in the Zenodo archive. Download the level-2 GeoJSON for
  Bangladesh and save it as `data/raw/gis/bgd_districts.geojson` before
  running step 40.
- **BRGM ADES** (France), https://ades.eaufrance.fr/; **USGS NWIS** (USA),
  https://waterdata.usgs.gov/nwis (withdrawn steps only).

Code released under the MIT License (see `LICENSE`).

## 5. Citation

Please cite the manuscript (citation to be added at acceptance) and the
2020–21 data deposit (`10.5281/zenodo.19148957`).
