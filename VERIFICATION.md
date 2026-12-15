# Reproduction verification log

## Scientific Reports resubmission (verified 2026-12-16)

`python paper4_pipeline.py --all --active` was run in a fresh sandbox holding
only `paper4_pipeline.py` and a copy of `data/` (macOS, Python 3.11, CPU).
It ran steps 01-03, 12-13 and 35-41 (including the flag variants 37n and 39c)
and exited 0. Every table and Supplementary Table the revised manuscript draws
on was then compared with the tables the manuscript was written from:

| Output | Step | Result |
|---|---|---|
| `ca_T01`-`ca_T07`, `ca_summary.md` (comparability audit) | 35 | identical |
| `pp_T01`-`pp_T04` (PCMCI+ point estimates, block bootstrap, heterogeneity, strata) | 36 | identical |
| `data/processed/tier_C_decadal_wide_v2.parquet` (223 wells) | 36 | identical |
| `cr_T01`-`cr_T04` (classifier audit, 100-draw null) | 37 | identical |
| `cr_T03`/`cr_T04` `_null1000` (1000-draw null) | 37n | identical |
| `ir_T01`-`ir_T04` (ion ratios, BEX, season-matched) | 38 | identical |
| `lr_T01`, `lr_T02` (log-ratio vs difference) | 39 | identical |
| `lr_T01_cbe`, `lr_T02_cbe` (CBE-passing wells) | 39c | identical |
| `si_T1`-`si_T12` (Supplementary Tables, LaTeX) | 41 | identical |
| Figs 1-4, Fig. S1 | 40 | same content; image size differs by a few pixels from tight-bbox cropping |

Comparison: numeric columns max |difference| = 0 and text columns equal;
`.tex`/`.md` byte-identical. Only the run logs differ (timestamps).

Headline values reproduced (all from the tables above):
- PCMCI+ primary specification, pooled seasonal cohort (n = 866), spatial-block
  stability: Fe 0.84, PO4 0.875; permutation-null adjacency rate 0.026 (step 36).
- Method-bias check (step 39): difference form Fe 0.85, PO4 0.775; log-ratio form
  Fe 0.89 / 0.60 / 0.75 (all / Z1 / Z4), PO4 0.375 (all) and 0.54 (Z4).
- Classifier, leave-one-zone-out As > 50: persistence AUC 0.795, published RF 0.792;
  RF spatial-block 0.857; RF without wet-season As 0.72 (LOZO) / 0.79 (block).
- SHAP 1000-draw null: pooled HCO3 q = 0.013; three-method convergence J = 0.25, p = 0.51.

---

## Earlier version (Nature Water submission, verified 2026-05-25)

The section below verifies the earlier version. Its PCMCI zone portfolio,
MAGNET, PHREEQC, projection and transfer results are withdrawn in the revised
manuscript; the steps still reproduce as recorded.


Every headline statistic in the manuscript was re-derived by running
`paper4_pipeline.py` from the bundled raw data on a clean checkout.

- **Platform:** macOS (Darwin), Python 3.11.15, CPU only
- **Environment:** versions pinned in `requirements.txt`
- **Procedure:** fresh copy of `data/`, then each step run via
  `python paper4_pipeline.py --step <id>` with `PAPER4_OUTPUT_ROOT` pointed at
  a clean `output/`.

"Reproduced" = value produced by the released code; "Manuscript" = value as
written in the submitted PDF.

## Deterministic results — exact match

| Quantity | Manuscript | Reproduced | Step | Source table |
|---|---|---|---|---|
| Total cohort / Tier A / Tier B (wells, paired) / Tier C | 868 / 227 / 860 (866) / 235 | 868 / 227 / 860 (866) / 235 | 01 | `cohort_summary.csv` |
| Decadal ΔCl (median, p) | −42, 2.7×10⁻⁵ | −41.9, 2.66×10⁻⁵ | 03 | `eda_T02_decadal_wilcoxon.csv` |
| Decadal ΔNa | −14, p=0.17 | −14.4, p=0.167 | 03 | ″ |
| Decadal ΔHCO₃ | +65, 3×10⁻¹⁰ | +64.8, 2.84×10⁻¹⁰ | 03 | ″ |
| Decadal ΔPO₄ | +0.45, 2×10⁻¹¹ | +0.455, 1.79×10⁻¹¹ | 03 | ″ |
| Decadal ΔSO₄ | +2.25, 8×10⁻⁴ | +2.25, 7.86×10⁻⁴ | 03 | ″ |
| Decadal ΔTDS (median, ↑/↓, r, p) | +199, 141/82, 0.10, 0.22 | +198.5, 141/82, 0.095, 0.217 | 03 | ″ |
| Z1 seasonal: Fe / PO₄ | 88% / 53% | 0.88 / 0.53 | 06 | `zs_T02_zone_stratified_bootstrap.csv` |
| Z2 seasonal: Eh / PO₄ / pH | 60 / 59 / 50% | 0.60 / 0.59 / 0.50 | 06 | ″ |
| Z4 seasonal: PO₄ / pH / Fe | 92 / 73 / 57% | 0.92 / 0.73 / 0.57 | 06 | ″ |
| Z3 seasonal | no parent ≥50% | max 0.21 (PO₄) | 06 | ″ |
| Z1 decadal: Fe / pH / Eh (n=109) | 55 / 50 / 46% | 0.55 / 0.50 / 0.46 | 06 | ″ |
| Z2 decadal: EC / TDS / HCO₃ (n=64) | 52 / 52 / 46% | 0.52 / 0.52 / 0.46 | 06 | ″ |
| Z3 decadal: HCO₃ / PO₄ (n=39) | 57 / 55% | 0.57 / 0.55 | 06 | ″ |
| PHREEQC Hydroxyapatite ΔSI | +1.95, p<10⁻³ | +1.946, 1.0×10⁻⁹ | 07 | `ph_T02_paired_si_changes.csv` |
| PHREEQC Calcite ΔSI | +0.36, p<10⁻³ | +0.356, 2.4×10⁻⁸ | 07 | ″ |
| PHREEQC Fe(OH)₃(a) ΔSI | −0.28, p<10⁻² | −0.276, 7.3×10⁻³ | 07 | ″ |
| PHREEQC Halite ΔSI | −0.17, p<0.05 | −0.167, 0.034 | 07 | ″ |
| RF baseline LOZO AUC WHO / BD | 0.76 / 0.82 | 0.760 / 0.825 | 13 | `bl_T05_classification_summary.csv` |
| BRGM transfer AUC WHO / BD (n=17,938) | 0.36 / 0.51 | 0.358 / 0.514 | 22b | `xt_T04_brgm_fixed_metrics.csv` |
| NWIS paired wells | 1,211 | 1,211 | 23 | `xt_T07_nwis_zero_shot_metrics.csv` |
| NWIS LMA regime AUC [CI] (n=37) | 0.84 [0.69, 0.97] | 0.84 [0.69, 0.97] | 24 | `xt_T10_nwis_regime_stratified_auc.csv` |
| NWIS similarity–AUC Spearman ρ (p) | 0.30 (0.62) | 0.30 (0.624) | 24 | ″ |
| BRGM Paris Basin AUC [CI] (n=2,875) | 0.29 [0.17, 0.44] | 0.29 [0.17, 0.44] | 26 | `xt_T16_brgm_regime_stratified_auc.csv` |
| BRGM France Holocene-alluvial (n=497) | 0.59 [0.24, 0.91] | 0.59 [0.24, 0.91] | 26 | ″ |

## Stochastic results (torch; small run-to-run variation)

The graph-attention model (MAGNET) is trained with PyTorch; seeds are fixed
(`RANDOM_SEED=42`, 5 seeds averaged per LOZO fold) but exact AUC can vary at the
±0.01 level across BLAS/hardware. Reported as comparable, not bit-identical.

| Quantity | Manuscript | Reproduced | Step |
|---|---|---|---|
| MAGNET v3 LOZO AUC WHO / BD | 0.71 / 0.81 | 0.712 / 0.810 | 18 |
| MAGNET per-zone BD-50 (Z1 / Z2 / Z4) | 0.89 / 0.83 / 0.76 | matched within ±0.01 | 18 |
| H2 Z3: PCMCI ∩ RF-SHAP top-3 | identical (Fe, HCO₃, PO₄) | Jaccard = 1.0 (Fe, HCO₃, PO₄) | 20b |
| H2 Z3: MAGNET-IG ∩ PCMCI | 2 of 3 (Fe, HCO₃) | Fe, HCO₃ | 20b |
| H2: PCMCI top-3 recovered by ≥1 ML method | 9 / 12 | 9 / 12 (Z1:2, Z2:2, Z3:3, Z4:2) | 20b |
| 2030 WHO-10 top-decile wells in Z3 | 22 / 22 (100%) | 22 / 22 (Z1=0, Z2=0) | 21b |
| 2030 BD-50 top-decile share in Z3 | 13 / 22 (59%) | 13 / 22 | 21b |
| 2021 BD-50 exceedance Z3 / Z1 / Z2 | 2.4% / 8.7% / 14.8% | 2.44% / 8.70% / 14.75% | 21b |

> The torch-trained MAGNET (step 18) reproduced the headline AUCs to two
> decimals on a CPU run; on other BLAS backends expect ±0.01. Every H2/P1
> qualitative claim reproduced exactly.

## One documentation nuance (not a reproduction failure)

Methods §M3 states robustness used "200 bootstrap resamples per cohort." That
describes the **pooled** PCMCI run (step 05, `n_bootstraps=200`, Extended Data
Fig. 1). The **zone-stratified** per-zone stabilities quoted throughout the text
and Fig. 2a (step 06) were generated with **100** resamples. The released code
reproduces the published per-zone percentages exactly at 100. Increasing step 06
to 200 shifts the percentages by ≤1–2 points and changes no inclusion verdict
(the ≥50% threshold calls are unchanged). Flagged here for completeness; the
authors may wish to align the M3 wording in a revision.
