# Provenance manifest — manuscript artefact → pipeline step

Maps every main-text and Extended Data figure/table in the manuscript to the
`paper4_pipeline.py` step(s) that produce it, plus the key in-text statistics.
Run a step with `python paper4_pipeline.py --step <id>`.

## Main-text figures

| Manuscript figure | File(s) | Producing step(s) |
|---|---|---|
| Fig 1a — paired PHREEQC ΔSI (P2) | `ph_F02_paired_si_changes.png` | 07 → restyled by 29 |
| Fig 1b — three-way attribution heatmap (H2) | `in_F04_attribution_heatmap_noAs.png` | 20b → restyled by 33 |
| Fig 2a — zone × ΔAs-parent stability heatmap (H1) | `zs_F01_zone_as_parents_heatmap.png` | 06 |
| Fig 2b — pooled seasonal/decadal DAGs (H1) | `ce_F01_seasonal_dag.png`, `ce_F02_decadal_dag.png` | 04 → restyled by 28 |
| Fig 3a — two-continent transfer bars (H3) | `xt_F15_two_continent_summary.png` | 24 + 26 → 27/31 |
| Fig 3b — BRGM + NWIS ROC (H3) | `xt_F05_brgm_fixed_roc.png`, `xt_F08_nwis_roc.png` | 22b, 23 → 27 |
| Fig 4 — BRGM attribution mismatch + 2030 projection | `xt_F13_attribution_comparison.png` | 25 (+ 21b for panel b) |

## Extended Data figures

| ED figure | File | Step |
|---|---|---|
| ED Fig 1 — pooled bootstrap stability (200×) | `cr_F01_bootstrap_stability_as_parents.png` | 05 |
| ED Fig 2 — α-level sensitivity | `cr_F02_alpha_sensitivity.png` | 05 |
| ED Fig 3 — SI-augmented PCMCI DAG | `pi_F01_si_augmented_dag.png` | 08 |
| ED Fig 4 — baseline classifier ROC | `bl_F03_roc_curves.png` | 13 |
| ED Fig 5 — MAGNET classifier ROC | `mg_F14_cls_roc.png` | 18 |
| ED Fig 6 — NWIS regime-stratified transfer | `xt_F11_…`, `xt_F12_…` | 24 |

## Extended Data tables

| ED table | Source CSV | Step |
|---|---|---|
| ED Table 1 — LOZO classifier metrics | `mg_T13_cls_metrics.csv`, `bl_T04…` | 18, 13 |
| ED Table 2 — 2030 projection caveats | `pj_T07_caveats.csv` | 21b |
| ED Table 3 — As-leakage diagnostic | `in_T05_top3_per_zone_noAs.csv` + 20 (As-incl.) | 20b, 20 |

## Key in-text statistics → step

| Statistic (manuscript) | Step | Output table |
|---|---|---|
| Cohort sizes 868 / 227 / 860(866) / 235 | 01 | `cohort_summary.csv` |
| Decadal ΔCl −42, ΔHCO₃ +65, ΔPO₄ +0.45, ΔSO₄ +2.25, ΔTDS +199 | 03 | `eda_T02_decadal_wilcoxon.csv` |
| Zone seasonal stabilities (Z1 Fe 88%, Z4 PO₄ 92%, …) | 06 | `zs_T02_zone_stratified_bootstrap.csv` |
| Zone decadal portfolios (Z1 Fe 55%; Z2 EC/TDS 52%; Z3 HCO₃ 57%/PO₄ 55%) | 06 | `zs_T02_zone_stratified_bootstrap.csv` |
| PHREEQC ΔSI: Hydroxyapatite +1.95, Calcite +0.36, Fe(OH)₃ −0.28, Halite −0.17 | 07 | `ph_T02_paired_si_changes.csv` |
| RF baseline LOZO AUC 0.76 / 0.82 | 13 | `bl_T05_classification_summary.csv` |
| MAGNET LOZO AUC 0.71 / 0.81 | 18 | `mg_T14_cls_summary.csv` |
| H2 9/12 PCMCI top-3 recovered; Z3 convergence | 20b | `in_T06_method_overlap_noAs.csv` |
| BRGM transfer AUC 0.36 (WHO) / 0.51 (BD), n=17,938 | 22b | `xt_T04_brgm_fixed_metrics.csv` |
| NWIS per-state AUC (LA 0.86, UT 0.45), n=1,211 | 23 | `xt_T08_nwis_per_region_summary.csv` |
| NWIS regime AUCs (LMA 0.84, …) | 24 | `xt_T10_nwis_regime_stratified_auc.csv` |
| BRGM PCMCI portfolio, PO₄ partial-r −0.02 (p=0.58) | 25 | `xt_T12_brgm_pcmci_as_parents.csv` |
| Two-continent: Paris 0.29, Languedoc 0.29 | 26 | `xt_T16_brgm_regime_stratified_auc.csv` |

## Step dependencies worth noting

- **21 → 21b**: step 21 computes the per-well 2030 projection (`pj_T03`); step
  21b reframes it into the headline rank-based P1 result. Step 21 is therefore
  `active` even though the manuscript deprecates its *raw probabilities*.
- **24, 26 → 27**: the regime-stratified transfer tables (`xt_T10`, `xt_T16`)
  feed the two-continent figure rebuild in step 27.
- **06 → 20b, 25**: the zone-stratified PCMCI tables (`zs_T01/02`) feed the
  three-way attribution (20b) and the Bangladesh↔BRGM comparison (25).

## Notes on bootstrap counts

- Pooled PCMCI robustness (step 05, ED Fig 1) uses **200** resamples.
- Zone-stratified PCMCI (step 06, Fig 2a + in-text per-zone %) uses **100**
  resamples. The published per-zone stabilities (88 %, 92 %, …) were generated
  at 100. Methods M3's "200 … per cohort" describes the pooled run; see
  `VERIFICATION.md`.

## Scientific Reports resubmission (steps 35-41)

| Manuscript item | Step | Output |
|---|---|---|
| Fig. 1 study area | 40 | `rv_F1_study_area.png` |
| Fig. 2 comparability (calendar, CBE, Na/Cl, As intervals) | 35, 38, 40 | `ca_T02`, `ca_T03`, `ir_T04`, `ca_T07` -> `rv_F2_comparability.png` |
| Fig. 3 seasonal links (stability heatmap, Fe/PO4 forest, log-ratio) | 36, 39, 40 | `pp_T02`, `pp_T03`, `lr_T02` -> `rv_F3_seasonal_links.png` |
| Fig. 4 decadal change (ΔCl by pairing, Na/Cl, BEX) | 35, 38, 40 | `ca_T05`, `ir_T04` -> `rv_F4_decadal_change.png` |
| Fig. S1 classifier audit | 37, 40 | `cr_T02` -> `rv_S1_classifier.png` |
| Tables S1, S2, S7 | 35, 41 | `ca_T01`, `ca_T03`, `ca_T05` |
| Tables S3-S5 | 36, 41 | `pp_T01`-`pp_T03` |
| Table S6 | 39, 39c, 41 | `lr_T0*`, `lr_T0*_cbe` |
| Tables S8, S12 | 38, 41 | `ir_T01`, `ir_T02`, `ir_T04` |
| Table S9, SI Note 1 | 37, 37n, 41 | `cr_T0*`, `cr_T0*_null1000` |
| Table S10 (transfer audit) | 41 | static table documenting unit/code errors in withdrawn steps 22b-26 |
| Table S11 | 41 | from `tier_B_seasonal_wide.parquet` |

Dependencies: 36 writes `tier_C_decadal_wide_v2.parquet`, read by 38, 40, 41.
37 reads `bl_T05` (step 13) for its reproduction check and `pp_T02` (step 36).

## Earlier version (steps 01-34)

See the tables above this section for the earlier version's artefacts (now flagged withdrawn where applicable).
