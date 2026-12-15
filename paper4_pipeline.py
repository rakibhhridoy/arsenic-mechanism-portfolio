#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
paper4_pipeline.py
==================
Single-file analysis pipeline for:

  "Seasonal iron-arsenic coupling and decadal freshening in coastal Bangladesh
   groundwater: a comparability-audited repeat-sampling study"
  (Scientific Reports resubmission; supersedes the earlier "regime-specific
   mechanism portfolio" version, whose steps are kept and flagged 'withdrawn')

This file concatenates the project's numbered analysis scripts (01-41) plus the
two shared config modules into ONE module. Each original script is exposed as
a `step_<id>()` function (run in its own namespace to avoid helper-name
collisions). Shared paths / constants are module-level globals below.

USAGE
-----
    python paper4_pipeline.py --list              # list all steps
    python paper4_pipeline.py --step 06           # run one step
    python paper4_pipeline.py --from 12           # run that step onward
    python paper4_pipeline.py --all               # run the whole pipeline
    python paper4_pipeline.py --all --active      # resubmission analyses only
                                                  # (skips deprecated + withdrawn)

DATA LAYOUT (override root with env var PAPER4_DATA_ROOT)
    data/raw/bangladesh/{new_harmonized,old_harmonized,matched_wells_zoned,
                         T10_phreeqc_speciation,water_quality_2012_2013}.csv
    data/raw/gis/bgd_districts.geojson
    data/raw/phreeqc/wateq4f.dat
    data/raw/brgm_ades/ades_vectors.parquet
    data/raw/usgs_nwis/*_results.parquet
    data/processed/*.parquet     # pre-computed GEE-driver + PHREEQC outputs
Outputs -> ./output (override with PAPER4_OUTPUT_ROOT): output/{tables,figures}

NON-RERUNNABLE STEPS (outputs are shipped in data/processed/ so the rest of the
pipeline is fully reproducible without them):
    step 10  needs a Google Earth Engine account (ee.Initialize)
    step 07  needs the PHREEQC engine via `phreeqpy` (IPhreeqc shared lib)

DEPENDENCIES: see requirements.txt. Heavy steps (PCMCI bootstrap, MAGNET
training) take minutes each; deep-learning steps benefit from a GPU but run on
CPU.
"""
from __future__ import annotations
import os
import sys
import argparse
from pathlib import Path

# ============================================================================
# Shared configuration  (was scripts/config.py + scripts/zone_config.py,
# with external-drive paths rewired to the bundled `data/` folder)
# ============================================================================
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get("PAPER4_DATA_ROOT", PROJECT_ROOT / "data"))
OUTPUT_ROOT = Path(os.environ.get("PAPER4_OUTPUT_ROOT", PROJECT_ROOT / "output"))

PROCESSED_DIR = DATA_ROOT / "processed"
EXTERNAL_DIR = DATA_ROOT / "external"
RAW_BANGLADESH = DATA_ROOT / "raw" / "bangladesh"
OUTPUT_DIR = OUTPUT_ROOT
TABLE_DIR = OUTPUT_ROOT / "tables"
FIGURE_DIR = OUTPUT_ROOT / "figures"
SUBMISSION_DIR = PROJECT_ROOT / "Draft" / "NatureWaterSubmission"
for _d in [PROCESSED_DIR, EXTERNAL_DIR, TABLE_DIR, FIGURE_DIR, SUBMISSION_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# Aliases for the short path names some scripts used locally. Defining them
# once here means the per-step functions resolve to these shared globals
# (and honour PAPER4_DATA_ROOT / PAPER4_OUTPUT_ROOT) instead of re-deriving
# their own ROOT from __file__.
ROOT = PROJECT_ROOT
PROC_DIR = PROCESSED_DIR
FIG_DIR = FIGURE_DIR

# Raw-source pointers (originally on an external drive; now bundled under data/raw)
PAPER3_TABLES = RAW_BANGLADESH
PAPER3_DATA = RAW_BANGLADESH
OLD_2012_2013 = RAW_BANGLADESH / "water_quality_2012_2013.csv"
GIS_DISTRICTS = DATA_ROOT / "raw" / "gis" / "bgd_districts.geojson"
NEW_HARMONIZED = RAW_BANGLADESH / "new_harmonized.csv"
MATCHED_WELLS_ZONED = RAW_BANGLADESH / "matched_wells_zoned.csv"
PHREEQC_TABLE = RAW_BANGLADESH / "T10_phreeqc_speciation.csv"
PHREEQC_DATABASE = DATA_ROOT / "raw" / "phreeqc" / "wateq4f.dat"
BRGM_ADES = DATA_ROOT / "raw" / "brgm_ades" / "ades_vectors.parquet"
NWIS_DIR = DATA_ROOT / "raw" / "usgs_nwis"

DEPTH_BINS = [0, 50, 150, 500]
DEPTH_LABELS = ["Shallow (<50m)", "Medium (50-150m)", "Deep (>150m)"]

GEOCHEM_PARAMS = [
    "As", "Fe", "Mn", "PO4", "pH", "Eh", "EC", "TDS",
    "Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3",
]
SALINITY_BLOCK = ["Na", "Cl", "EC", "TDS", "Salinity"]
REDOX_BLOCK = ["As", "Fe", "Mn", "PO4", "pH", "Eh"]
HEADLINE_PARAMS = ["As", "Fe", "Mn", "PO4", "EC", "TDS", "Cl", "Na"]

CBE_THRESHOLD_PCT = 10.0
WHO_LIMITS = {"As": 10.0, "Mn": 0.4, "Fe": 0.3}
BD_LIMITS = {"As": 50.0, "Mn": 0.1, "Fe": 1.0}
RANDOM_SEED = 42

# --- zone configuration (was scripts/zone_config.py) ---
ZONE_MAP = {
    "Satkhira": "Z1_Ganges_Tidal", "Khulna": "Z1_Ganges_Tidal",
    "Bagerhat": "Z1_Ganges_Tidal", "Jashore": "Z1_Ganges_Tidal",
    "Narail": "Z1_Ganges_Tidal", "Barguna": "Z1_Ganges_Tidal",
    "Patuakhali": "Z1_Ganges_Tidal", "Pirojpur": "Z1_Ganges_Tidal",
    "Jhalokathi": "Z1_Ganges_Tidal", "Barishal": "Z1_Ganges_Tidal",
    "Bhola": "Z2_Meghna_Estuarine", "Noakhali": "Z2_Meghna_Estuarine",
    "Laksmipur": "Z2_Meghna_Estuarine", "Chandpur": "Z2_Meghna_Estuarine",
    "Feni": "Z2_Meghna_Estuarine", "Gopalganj": "Z2_Meghna_Estuarine",
    "Shariatpur": "Z2_Meghna_Estuarine",
    "Chattogram": "Z3_Chittagong_Coastal", "Cox's Bazar": "Z3_Chittagong_Coastal",
    "Cox'S Bazar": "Z3_Chittagong_Coastal",
}
ZONE_LABELS = {
    "Z1_Ganges_Tidal": "Ganges Tidal Floodplain",
    "Z2_Meghna_Estuarine": "Meghna Estuarine Floodplain",
    "Z3_Chittagong_Coastal": "Chittagong Coastal Plain",
    "Z4_Inland": "Inland (extended Tier B coverage)",
}
ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
              "Z3_Chittagong_Coastal", "Z4_Inland"]


def assign_zone(district):
    if district is None:
        return None
    return ZONE_MAP.get(district, "Z4_Inland")


# ============================================================================
# Pipeline steps  (one function per original script)
# ============================================================================


# ----------------------------------------------------------------------------
# Step 01 [active] — Build three-tier cohort (Tier A/B/C) from Paper-3 sources
# source: scripts/01_build_cohorts.py
# ----------------------------------------------------------------------------
def step_01():
    """
    Paper 4 / Step 1 — Build the three-tier cohort from Paper 1 + Paper 3 data.

    Tiers
    -----
    Tier B  ~881 wells, 2 epochs (2020 wet, 2021 dry), 66 districts
            Source: Paper 3 new_harmonized.csv (already-harmonized Paper 1 raw)
            Use: PRIMARY DL training cohort

    Tier C  235 wells, 2 epochs (2012-13, 2021 dry), 18 coastal districts
            Source: Paper 3 matched_wells_zoned.csv (zone-tagged, CBE-flagged)
            Use: decadal-change targets, 2030 projection inputs

    Tier A  ~225 wells with FULL 3-epoch trajectories (2012-13, 2020 wet,
            2021 dry). Intersection of Tier B IDs with Tier C 2012-13 IDs.
            Use: scaling-test validation, sequence-aware fine-tuning

    Outputs (data/processed/)
    -------------------------
    tier_B_seasonal_long.parquet     long form, one row per well-epoch
    tier_B_seasonal_wide.parquet     wide form, one row per well, with deltas
    tier_C_decadal_long.parquet      long form (already a copy of zoned matched)
    tier_C_decadal_wide.parquet      wide form, with deltas
    tier_A_three_epoch_long.parquet  long form, one row per well-epoch (3 rows/well)
    tier_A_three_epoch_wide.parquet  wide form, with both seasonal AND decadal deltas
    cohort_summary.csv               counts by tier, zone, depth bin, parameter coverage
    """

    from pathlib import Path
    import re
    import sys

    import numpy as np
    import pandas as pd


    GEOCHEM_PRESENT_NEW = ["As", "Fe", "Mn", "PO4", "pH", "Eh", "EC", "TDS",
                          "Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3"]
    META_COLS = ["ID_norm", "ID_norm_p4", "District", "Upazila",
                 "Latitude", "Longitude", "Depth", "Depth_bin", "Depth_bin_p4"]


    def normalize_id(x):
        if pd.isna(x):
            return None
        s = str(x).upper().strip()
        s = re.sub(r"[-/_ ]+", "", s)
        return s


    def assign_depth_bin(depth):
        if pd.isna(depth):
            return None
        for lo, hi, label in zip(DEPTH_BINS[:-1], DEPTH_BINS[1:], DEPTH_LABELS):
            if lo <= depth < hi:
                return label
        return DEPTH_LABELS[-1]


    def compute_cbe(row):
        """Charge-balance error in % (Hounslow / Appelo & Postma convention).
        CBE = 100 * (sum cations - sum anions) / (sum cations + sum anions),
        with charges in meq/L. Returns NaN if any required ion is missing."""
        EW = {"Ca": 20.04, "Mg": 12.15, "Na": 22.99, "K": 39.10,
              "HCO3": 61.02, "Cl": 35.45, "SO4": 48.03, "NO3": 62.00}
        try:
            cations = (row["Ca"] / EW["Ca"] + row["Mg"] / EW["Mg"]
                       + row["Na"] / EW["Na"] + row["K"] / EW["K"])
            anions = (row["HCO3"] / EW["HCO3"] + row["Cl"] / EW["Cl"]
                      + row["SO4"] / EW["SO4"] + row["NO3"] / EW["NO3"])
        except (TypeError, KeyError):
            return np.nan
        if pd.isna(cations) or pd.isna(anions) or (cations + anions) == 0:
            return np.nan
        return 100.0 * (cations - anions) / (cations + anions)


    # ------------------------------------------------------------------ TIER B
    print("=" * 70)
    print("Tier B — seasonal pairs from Paper 3 new_harmonized.csv")
    print("=" * 70)

    nh = pd.read_csv(NEW_HARMONIZED, low_memory=False)
    print(f"  loaded {len(nh):,} rows; ID_norm unique = {nh['ID_norm'].nunique()}")
    print(f"  Season counts: {nh['Season'].value_counts().to_dict()}")

    # Rebuild ID_norm using our normalize_id (defensive — Paper 3 may use a slightly
    # different scheme; keep both columns for traceability)
    nh["ID_norm_p4"] = nh["ID_norm"].apply(normalize_id)
    nh["Depth_bin_p4"] = nh["Depth"].apply(assign_depth_bin)

    # pair_key for Tier B = (ID_norm_p4, Depth_bin_p4) — depth bin is constant
    # per well in Paper 1 raw (no nested wells), but keep for symmetry with Tier C
    nh["pair_key"] = nh["ID_norm_p4"].astype(str) + "_" + nh["Depth_bin_p4"].astype(str)

    wet = nh[nh["Season"] == "Wet"].copy()
    dry = nh[nh["Season"] == "Dry"].copy()
    print(f"  wet rows: {len(wet)}, dry rows: {len(dry)}")

    # A small number of wells have multiple records per season (re-sampling). Aggregate.
    def collapse(df, season_label):
        agg = {c: "first" for c in META_COLS if c in df.columns}
        for p in GEOCHEM_PRESENT_NEW:
            if p in df.columns:
                agg[p] = "median"
        if "Salinity" in df.columns:
            agg["Salinity"] = "median"
        if "Date" in df.columns:
            agg["Date"] = "first"
        out = df.groupby("pair_key", as_index=False).agg(agg)
        out["Epoch"] = season_label
        return out

    wet_g = collapse(wet, "2020_wet")
    dry_g = collapse(dry, "2021_dry")

    paired_keys = sorted(set(wet_g["pair_key"]) & set(dry_g["pair_key"]))
    print(f"  Tier B paired wells (wet ∩ dry): {len(paired_keys)}")

    tier_B_long = pd.concat(
        [wet_g[wet_g["pair_key"].isin(paired_keys)],
         dry_g[dry_g["pair_key"].isin(paired_keys)]],
        ignore_index=True,
    ).sort_values(["pair_key", "Epoch"]).reset_index(drop=True)
    tier_B_long["Tier"] = "B"
    tier_B_long["CBE_pct"] = tier_B_long.apply(compute_cbe, axis=1)

    # Wide form with seasonal deltas (dry - wet, i.e. post-monsoon to pre-monsoon
    # depletion / accumulation signal)
    def make_wide_seasonal(long, old_label, new_label, suffix_old, suffix_new):
        old = long[long["Epoch"] == old_label].set_index("pair_key")
        new = long[long["Epoch"] == new_label].set_index("pair_key")
        keep_meta = [c for c in META_COLS if c in old.columns]
        chem_cols = [c for c in GEOCHEM_PRESENT_NEW + ["Salinity"] if c in old.columns]
        wide = old[keep_meta].copy()
        for c in chem_cols:
            wide[f"{c}_{suffix_old}"] = old[c]
            wide[f"{c}_{suffix_new}"] = new[c]
            wide[f"d{c}_{suffix_new}_minus_{suffix_old}"] = new[c] - old[c]
        wide["CBE_pct_" + suffix_old] = old.get("CBE_pct")
        wide["CBE_pct_" + suffix_new] = new.get("CBE_pct")
        return wide.reset_index()

    tier_B_wide = make_wide_seasonal(tier_B_long, "2020_wet", "2021_dry", "wet", "dry")
    print(f"  Tier B wide rows: {len(tier_B_wide)}")

    tier_B_long.to_parquet(PROCESSED_DIR / "tier_B_seasonal_long.parquet", index=False)
    tier_B_wide.to_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet", index=False)
    print(f"  Saved: tier_B_seasonal_long.parquet  ({len(tier_B_long):,} rows)")
    print(f"  Saved: tier_B_seasonal_wide.parquet  ({len(tier_B_wide):,} rows)")


    # ------------------------------------------------------------------ TIER C
    print("=" * 70)
    print("Tier C — decadal pairs from Paper 3 matched_wells_zoned.csv")
    print("=" * 70)

    mw = pd.read_csv(MATCHED_WELLS_ZONED, low_memory=False)
    mw["ID_norm_p4"] = mw["ID_norm"].apply(normalize_id)
    print(f"  loaded {len(mw):,} rows; pair_key unique = {mw['pair_key'].nunique()}")
    print(f"  Period counts: {mw['Period'].value_counts().to_dict()}")
    print(f"  Zone counts: {mw['Zone'].value_counts().to_dict()}")

    # Already in long form (one row per well-epoch). Just standardize Epoch label
    mw["Epoch"] = mw["Period"].map({"2012-2013": "2012_2013", "2020-2021": "2021_dry"})
    tier_C_long = mw.copy()
    tier_C_long["Tier"] = "C"

    # Compute CBE consistently (Paper 3's CBE uses a different formula and includes
    # CO3; ours uses Hounslow on the harmonized 16-param suite for cross-tier
    # comparability). Keep both: rename existing → CBE_paper3, add CBE_pct (ours).
    tier_C_long = tier_C_long.rename(columns={"CBE": "CBE_paper3", "CBE_flag": "CBE_flag_paper3"})
    tier_C_long["CBE_pct"] = tier_C_long.apply(compute_cbe, axis=1)

    # Wide form with decadal deltas (2021 dry - 2012-13)
    old = tier_C_long[tier_C_long["Epoch"] == "2012_2013"].set_index("pair_key")
    new = tier_C_long[tier_C_long["Epoch"] == "2021_dry"].set_index("pair_key")
    common = sorted(set(old.index) & set(new.index))
    old, new = old.loc[common], new.loc[common]

    keep_meta = [c for c in ["ID_norm_p4", "District", "Upazila", "Latitude",
                              "Longitude", "Depth", "Depth_bin", "Zone"] if c in old.columns]
    chem_cols = [c for c in GEOCHEM_PRESENT_NEW + ["Salinity"] if c in old.columns]
    tier_C_wide = old[keep_meta].copy()
    for c in chem_cols:
        tier_C_wide[f"{c}_2012"] = old[c]
        tier_C_wide[f"{c}_2021dry"] = new[c]
        tier_C_wide[f"d{c}_decadal"] = new[c] - old[c]
    tier_C_wide["CBE_pct_2012"] = old.get("CBE_pct")
    tier_C_wide["CBE_pct_2021dry"] = new.get("CBE_pct")
    tier_C_wide = tier_C_wide.reset_index()
    print(f"  Tier C paired pair_keys: {len(tier_C_wide)} (235 wells × 3 depth bins → 705)")

    tier_C_long.to_parquet(PROCESSED_DIR / "tier_C_decadal_long.parquet", index=False)
    tier_C_wide.to_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet", index=False)
    print(f"  Saved: tier_C_decadal_long.parquet  ({len(tier_C_long):,} rows)")
    print(f"  Saved: tier_C_decadal_wide.parquet  ({len(tier_C_wide):,} rows)")


    # ------------------------------------------------------------------ TIER A
    print("=" * 70)
    print("Tier A — 3-epoch trajectories (Tier B ∩ Tier C 2012-13)")
    print("=" * 70)

    # Tier C identifies wells that exist in 2012-13. Tier B identifies wells with
    # wet+dry 2020-21 records. The intersection — by ID_norm — is Tier A.
    # Note: Tier C uses pair_key = ID_norm_Depth_bin (3 depth bins per well in
    # nested-well design). Tier B uses pair_key = ID_norm_p4_Depth_bin where
    # depth bin is per-well (no nested design). We match at the ID_norm level.

    tier_C_2012_ids = set(tier_C_long.loc[tier_C_long["Epoch"] == "2012_2013",
                                          "ID_norm_p4"].dropna().unique())
    tier_B_ids = set(tier_B_long["ID_norm_p4"].dropna().unique())
    tier_A_ids = sorted(tier_C_2012_ids & tier_B_ids)
    print(f"  Tier C 2012-13 IDs: {len(tier_C_2012_ids)}")
    print(f"  Tier B IDs:        {len(tier_B_ids)}")
    print(f"  Tier A intersect:  {len(tier_A_ids)}")

    # Long form: 3 rows per well (2012_2013, 2020_wet, 2021_dry).
    # We pull from tier_C_long (for 2012_2013) and tier_B_long (for 2020_wet,
    # 2021_dry). For nested-well wells in Tier C, take the depth-bin mean per
    # well so each well has ONE 2012 row that aligns with the per-well Tier B
    # rows. (Depth bin information remains in tier_C_long for analyses that
    # need it.)
    shared_chem = [c for c in GEOCHEM_PRESENT_NEW + ["Salinity"]
                   if c in tier_C_long.columns and c in tier_B_long.columns]

    tier_C_2012_per_well = (
        tier_C_long[(tier_C_long["Epoch"] == "2012_2013")
                    & (tier_C_long["ID_norm_p4"].isin(tier_A_ids))]
        .groupby("ID_norm_p4", as_index=False)
        .agg({**{c: "median" for c in shared_chem},
              "District": "first", "Upazila": "first",
              "Latitude": "median", "Longitude": "median",
              "Depth": "median", "Zone": "first", "CBE_pct": "median"})
    )
    tier_C_2012_per_well["Epoch"] = "2012_2013"
    tier_C_2012_per_well["Tier"] = "A"

    tier_B_for_A = tier_B_long[tier_B_long["ID_norm_p4"].isin(tier_A_ids)].copy()
    tier_B_for_A["Tier"] = "A"
    keep_b = ["ID_norm_p4", "District", "Upazila", "Latitude", "Longitude",
              "Depth", "Epoch", "Tier", "CBE_pct"] + shared_chem
    keep_b = [c for c in keep_b if c in tier_B_for_A.columns]
    tier_B_for_A = tier_B_for_A[keep_b]

    # Combine
    tier_A_long = pd.concat([
        tier_C_2012_per_well[[c for c in keep_b if c in tier_C_2012_per_well.columns]],
        tier_B_for_A,
    ], ignore_index=True).sort_values(["ID_norm_p4", "Epoch"]).reset_index(drop=True)
    print(f"  Tier A long rows: {len(tier_A_long)}  ({len(tier_A_ids)} wells × 3 epochs would be {len(tier_A_ids) * 3})")

    # Wide form: one row per well, both seasonal and decadal deltas
    def pivot_epoch(long, ids, epoch, suffix):
        sub = long[(long["ID_norm_p4"].isin(ids)) & (long["Epoch"] == epoch)].copy()
        sub = sub.set_index("ID_norm_p4")
        return sub[[c for c in shared_chem if c in sub.columns]].add_suffix(f"_{suffix}")

    p2012 = pivot_epoch(tier_A_long, tier_A_ids, "2012_2013", "2012")
    pwet = pivot_epoch(tier_A_long, tier_A_ids, "2020_wet", "wet")
    pdry = pivot_epoch(tier_A_long, tier_A_ids, "2021_dry", "dry")

    meta = (tier_A_long[tier_A_long["Epoch"] == "2021_dry"]
            .set_index("ID_norm_p4")
            [[c for c in ["District", "Upazila", "Latitude", "Longitude", "Depth"]
              if c in tier_A_long.columns]])

    tier_A_wide = meta.join([p2012, pwet, pdry], how="inner")
    for c in shared_chem:
        if f"{c}_wet" in tier_A_wide.columns and f"{c}_2012" in tier_A_wide.columns:
            tier_A_wide[f"d{c}_decadal"] = tier_A_wide[f"{c}_dry"] - tier_A_wide[f"{c}_2012"]
        if f"{c}_dry" in tier_A_wide.columns and f"{c}_wet" in tier_A_wide.columns:
            tier_A_wide[f"d{c}_seasonal"] = tier_A_wide[f"{c}_dry"] - tier_A_wide[f"{c}_wet"]
    tier_A_wide = tier_A_wide.reset_index()
    print(f"  Tier A wide rows: {len(tier_A_wide)}")

    tier_A_long.to_parquet(PROCESSED_DIR / "tier_A_three_epoch_long.parquet", index=False)
    tier_A_wide.to_parquet(PROCESSED_DIR / "tier_A_three_epoch_wide.parquet", index=False)
    print(f"  Saved: tier_A_three_epoch_long.parquet  ({len(tier_A_long):,} rows)")
    print(f"  Saved: tier_A_three_epoch_wide.parquet  ({len(tier_A_wide):,} rows)")


    # ------------------------------------------------------------------ SUMMARY
    print("=" * 70)
    print("Cohort summary")
    print("=" * 70)

    def coverage(df, params):
        return {p: int(df[p].notna().sum()) for p in params if p in df.columns}

    summary_rows = []
    for tier_name, long_df in [("A", tier_A_long), ("B", tier_B_long), ("C", tier_C_long)]:
        for epoch, sub in long_df.groupby("Epoch"):
            row = {
                "Tier": tier_name,
                "Epoch": epoch,
                "n_rows": len(sub),
                "n_wells": sub["ID_norm_p4"].nunique() if "ID_norm_p4" in sub.columns else sub["ID_norm"].nunique(),
                "n_districts": sub["District"].nunique(),
            }
            if "Zone" in sub.columns:
                row["n_zones"] = sub["Zone"].nunique()
            cov = coverage(sub, GEOCHEM_PRESENT_NEW)
            for p, n in cov.items():
                row[f"n_{p}"] = n
            summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)
    summary.to_csv(TABLE_DIR / "cohort_summary.csv", index=False)
    print(summary.to_string(index=False))
    print(f"\n  Saved: cohort_summary.csv")
    print("=" * 70)
    print("Done.")


# ----------------------------------------------------------------------------
# Step 02 [active] — Zone assignment + QC (CBE, coverage, dedup)
# source: scripts/02_zone_assignment_qc.py
# ----------------------------------------------------------------------------
def step_02():
    """
    Paper 4 / Step 2 — Zone assignment + Tier A deduplication + QC report.

    Tasks
    -----
    1. Tag every well in Tiers A and B with a Zone column using ZONE_MAP
       (Tier C already has Zone from Paper 3). Non-coastal districts in
       Tier B get tagged Z4_Inland.
    2. Deduplicate Tier A wells where multiple sample dates yielded
       multiple long-form rows per epoch (collapse to median per ID per
       epoch), and rebuild Tier A wide form so it is one row per well.
    3. Produce a QC report covering: zone × tier × epoch counts, CBE
       pass/fail counts, missing-parameter counts, and lat/lon validity.

    Outputs (data/processed/, overwriting where applicable)
    -------
    tier_A_three_epoch_long.parquet   updated with Zone, deduplicated
    tier_A_three_epoch_wide.parquet   updated with Zone, one row per well
    tier_B_seasonal_long.parquet      updated with Zone
    tier_B_seasonal_wide.parquet      updated with Zone

    output/tables/
    qc_zone_distribution.csv          tier × epoch × zone counts
    qc_cbe_summary.csv                CBE pass/fail by tier × epoch
    qc_coverage_by_zone.csv           parameter coverage stratified by zone
    qc_dropped_rows_log.csv           Tier A duplicates that were collapsed
    """

    from pathlib import Path
    import sys

    import numpy as np
    import pandas as pd


    CHEM = ["As", "Fe", "Mn", "PO4", "pH", "Eh", "EC", "TDS",
            "Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3", "Salinity"]


    def add_zone(df):
        if "District" not in df.columns:
            return df
        df = df.copy()
        df["Zone"] = df["District"].apply(assign_zone)
        return df


    # --------------------------------------------------------------------- LOAD
    print("=" * 70)
    print("Loading existing tier files")
    print("=" * 70)

    A_long = pd.read_parquet(PROCESSED_DIR / "tier_A_three_epoch_long.parquet")
    A_wide = pd.read_parquet(PROCESSED_DIR / "tier_A_three_epoch_wide.parquet")
    B_long = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_long.parquet")
    B_wide = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C_long = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_long.parquet")
    C_wide = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    print(f"  A long {A_long.shape}, wide {A_wide.shape}")
    print(f"  B long {B_long.shape}, wide {B_wide.shape}")
    print(f"  C long {C_long.shape}, wide {C_wide.shape}")


    # ------------------------------------------------------------ ZONE ASSIGNMENT
    print("=" * 70)
    print("Adding Zone column to Tier A and Tier B")
    print("=" * 70)
    A_long = add_zone(A_long)
    B_long = add_zone(B_long)

    zone_dist_B = B_long["Zone"].value_counts().to_dict()
    zone_dist_A = A_long["Zone"].value_counts().to_dict()
    print(f"  Tier A long zones: {zone_dist_A}")
    print(f"  Tier B long zones: {zone_dist_B}")
    n_z4_districts = B_long.loc[B_long["Zone"] == "Z4_Inland", "District"].nunique()
    print(f"  Tier B inland-extended districts (Z4): {n_z4_districts}")


    # ----------------------------------------------- TIER A DEDUP + WIDE REBUILD
    print("=" * 70)
    print("Deduplicating Tier A long form and rebuilding wide form")
    print("=" * 70)
    print(f"  before dedup: {len(A_long)} rows, "
          f"{(A_long.groupby(['ID_norm_p4', 'Epoch']).size() > 1).sum()} duplicate (well, epoch) groups")

    dup_groups = (A_long.groupby(["ID_norm_p4", "Epoch"])
                  .size().reset_index(name="n_records"))
    dup_log = dup_groups[dup_groups["n_records"] > 1].copy()
    dup_log.to_csv(TABLE_DIR / "qc_dropped_rows_log.csv", index=False)
    print(f"  collapsed {len(dup_log)} (well, epoch) groups with >1 record")
    print(f"  saved log: qc_dropped_rows_log.csv")

    # Collapse per (well, epoch): median for chemistry, first for metadata
    agg = {c: "median" for c in CHEM if c in A_long.columns}
    agg["CBE_pct"] = "median"
    for meta in ["District", "Upazila", "Tier", "Zone"]:
        if meta in A_long.columns:
            agg[meta] = "first"
    for meta in ["Latitude", "Longitude", "Depth"]:
        if meta in A_long.columns:
            agg[meta] = "median"

    A_long_dedup = (A_long.groupby(["ID_norm_p4", "Epoch"], as_index=False)
                    .agg(agg)
                    .sort_values(["ID_norm_p4", "Epoch"])
                    .reset_index(drop=True))
    print(f"  after dedup: {len(A_long_dedup)} rows "
          f"(should be ~{A_long['ID_norm_p4'].nunique()} wells x 3 epochs = "
          f"{A_long['ID_norm_p4'].nunique() * 3})")

    # Rebuild wide form
    def pivot_epoch(df, epoch, suffix):
        sub = df[df["Epoch"] == epoch].set_index("ID_norm_p4")
        chem_present = [c for c in CHEM if c in sub.columns]
        return sub[chem_present].add_suffix(f"_{suffix}")

    p2012 = pivot_epoch(A_long_dedup, "2012_2013", "2012")
    pwet  = pivot_epoch(A_long_dedup, "2020_wet",  "wet")
    pdry  = pivot_epoch(A_long_dedup, "2021_dry",  "dry")

    meta_cols = [c for c in ["District", "Upazila", "Latitude", "Longitude",
                              "Depth", "Zone"] if c in A_long_dedup.columns]
    meta = (A_long_dedup[A_long_dedup["Epoch"] == "2021_dry"]
            .set_index("ID_norm_p4")[meta_cols])

    # Inner join on three epochs ensures every well has all three time points
    A_wide_new = meta.join([p2012, pwet, pdry], how="inner")
    for c in CHEM:
        if f"{c}_2012" in A_wide_new.columns and f"{c}_dry" in A_wide_new.columns:
            A_wide_new[f"d{c}_decadal"] = A_wide_new[f"{c}_dry"] - A_wide_new[f"{c}_2012"]
        if f"{c}_wet" in A_wide_new.columns and f"{c}_dry" in A_wide_new.columns:
            A_wide_new[f"d{c}_seasonal"] = A_wide_new[f"{c}_dry"] - A_wide_new[f"{c}_wet"]
    A_wide_new = A_wide_new.reset_index()
    print(f"  Tier A wide rebuilt: {len(A_wide_new)} rows  "
          f"(one per well with full 3-epoch trajectory)")

    # Add Zone column to Tier B wide
    if "District" in B_wide.columns:
        B_wide = B_wide.copy()
        B_wide["Zone"] = B_wide["District"].apply(assign_zone)


    # ----------------------------------------------------------- WRITE OUTPUTS
    A_long_dedup.to_parquet(PROCESSED_DIR / "tier_A_three_epoch_long.parquet", index=False)
    A_wide_new.to_parquet(PROCESSED_DIR / "tier_A_three_epoch_wide.parquet", index=False)
    B_long.to_parquet(PROCESSED_DIR / "tier_B_seasonal_long.parquet", index=False)
    B_wide.to_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet", index=False)
    print(f"  rewrote: tier_A_three_epoch_long.parquet  ({len(A_long_dedup):,} rows)")
    print(f"  rewrote: tier_A_three_epoch_wide.parquet  ({len(A_wide_new):,} rows)")
    print(f"  rewrote: tier_B_seasonal_long.parquet     ({len(B_long):,} rows)")
    print(f"  rewrote: tier_B_seasonal_wide.parquet     ({len(B_wide):,} rows)")


    # ------------------------------------------------------------------ QC TABLES
    print("=" * 70)
    print("QC reports")
    print("=" * 70)

    # Zone distribution
    rows = []
    for tier, df in [("A", A_long_dedup), ("B", B_long), ("C", C_long)]:
        if "Zone" not in df.columns:
            continue
        for (epoch, zone), sub in df.groupby(["Epoch", "Zone"]):
            rows.append({
                "Tier": tier, "Epoch": epoch, "Zone": zone,
                "n_rows": len(sub),
                "n_wells": sub["ID_norm_p4"].nunique() if "ID_norm_p4" in sub.columns
                           else sub.get("ID_norm", pd.Series()).nunique(),
                "n_districts": sub["District"].nunique(),
            })
    zone_dist = pd.DataFrame(rows)
    zone_dist.to_csv(TABLE_DIR / "qc_zone_distribution.csv", index=False)
    print("\nZone distribution (qc_zone_distribution.csv):")
    print(zone_dist.to_string(index=False))

    # CBE summary
    rows = []
    for tier, df in [("A", A_long_dedup), ("B", B_long), ("C", C_long)]:
        if "CBE_pct" not in df.columns:
            continue
        for epoch, sub in df.groupby("Epoch"):
            cbe = sub["CBE_pct"]
            n_total = len(sub)
            n_have = cbe.notna().sum()
            n_pass = ((cbe.abs() <= CBE_THRESHOLD_PCT) & cbe.notna()).sum()
            n_fail = ((cbe.abs() > CBE_THRESHOLD_PCT) & cbe.notna()).sum()
            rows.append({
                "Tier": tier, "Epoch": epoch,
                "n_total": n_total,
                "CBE_computed": n_have,
                f"CBE_PASS_(|<{CBE_THRESHOLD_PCT}%|)": n_pass,
                f"CBE_FAIL_(|>{CBE_THRESHOLD_PCT}%|)": n_fail,
                "median_CBE_pct": float(cbe.median()) if n_have else np.nan,
            })
    cbe = pd.DataFrame(rows)
    cbe.to_csv(TABLE_DIR / "qc_cbe_summary.csv", index=False)
    print("\nCBE summary (qc_cbe_summary.csv):")
    print(cbe.to_string(index=False))

    # Coverage by zone
    rows = []
    for tier, df in [("A", A_long_dedup), ("B", B_long), ("C", C_long)]:
        if "Zone" not in df.columns:
            continue
        for (epoch, zone), sub in df.groupby(["Epoch", "Zone"]):
            row = {"Tier": tier, "Epoch": epoch, "Zone": zone, "n": len(sub)}
            for p in ["As", "Fe", "Mn", "PO4", "EC", "TDS", "Cl", "Na"]:
                if p in sub.columns:
                    row[f"n_{p}"] = sub[p].notna().sum()
            rows.append(row)
    cov = pd.DataFrame(rows)
    cov.to_csv(TABLE_DIR / "qc_coverage_by_zone.csv", index=False)
    print("\nHeadline-parameter coverage by zone (qc_coverage_by_zone.csv):")
    print(cov.to_string(index=False))

    print("\n" + "=" * 70)
    print("Done.")


# ----------------------------------------------------------------------------
# Step 03 [active] — EDA: seasonal/decadal Wilcoxon, zone deltas, salinity-redox
# source: scripts/03_eda_change_distributions.py
# ----------------------------------------------------------------------------
def step_03():
    """
    Paper 4 / Step 3 — Exploratory analysis of seasonal and decadal deltas.

    Goal
    ----
    Before investing in driver-layer downloads or PHREEQC extension, sanity-check
    that the salinity-redox coupling story is visible in raw deltas.

    Tests
    -----
    1. Wilcoxon signed-rank on each parameter at:
         - seasonal scale (Tier B, n~866; dry - wet)
         - decadal scale  (Tier C, n~235; 2021dry - 2012-13)
         - 3-epoch wells  (Tier A, n=227, both deltas on the same wells)
       Match Paper 3's rigor: rank-biserial r effect size, Hodges-Lehmann
       estimator, bootstrap BCa CI, Bonferroni correction.

    2. Spearman rank correlations of Delta-As against Delta-{Cl, Na, EC, TDS,
       PO4, Fe, Mn} at both scales. The HEADLINE diagnostic: which Δ-driver
       correlates with Δ-As, and is it the same set at both scales?

    3. Zone-stratified delta means with bootstrap CIs.

    Outputs
    -------
    output/tables/
      eda_T01_seasonal_wilcoxon.csv
      eda_T02_decadal_wilcoxon.csv
      eda_T03_zone_stratified_deltas.csv
      eda_T04_salinity_redox_correlations.csv

    output/figures/
      eda_F01_delta_distributions.png       histograms of Δ for headline params
      eda_F02_before_after_decadal.png      connected dot 2012→2021dry, by zone
      eda_F03_before_after_seasonal.png     connected dot wet→dry, by zone
      eda_F04_salinity_redox_scatter.png    Δ-As vs Δ-{Cl, Na, EC, PO4, Fe}
      eda_F05_zone_delta_boxplots.png       boxplots of Δ-As, Δ-Cl, Δ-PO4 by zone
    """

    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy import stats

    warnings.filterwarnings("ignore")

    np.random.seed(RANDOM_SEED)

    HEADLINE = ["As", "Fe", "Mn", "PO4", "EC", "TDS", "Cl", "Na"]
    SALINITY = ["Cl", "Na", "EC", "TDS", "Salinity"]
    REDOX = ["As", "Fe", "Mn", "PO4", "Eh", "pH"]
    ALPHA = 0.05
    N_BOOT = 2000


    # --------------------------------------------------------------- STATISTICS
    def rank_biserial(W, n_nonzero):
        if n_nonzero == 0:
            return 0.0
        return 1 - 2 * W / (n_nonzero * (n_nonzero + 1) / 2)


    def effect_label(r):
        a = abs(r)
        if a < 0.10: return "negligible"
        if a < 0.30: return "small"
        if a < 0.50: return "medium"
        return "large"


    def hodges_lehmann(diff):
        n = len(diff)
        if n > 800:
            idx = np.random.choice(n, 800, replace=False)
            diff = diff[idx]
            n = 800
        walsh = []
        for i in range(n):
            for j in range(i, n):
                walsh.append((diff[i] + diff[j]) / 2.0)
        return float(np.median(walsh))


    def boot_median_ci(diff, n_boot=N_BOOT, alpha=ALPHA):
        n = len(diff)
        if n < 5:
            return np.nan, np.nan
        boots = np.array([np.median(np.random.choice(diff, n, replace=True))
                          for _ in range(n_boot)])
        lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
        return float(lo), float(hi)


    def wilcoxon_table(wide, params, suffix, label):
        rows = []
        n_tests = len(params)
        bonf = ALPHA / n_tests
        for p in params:
            col = f"d{p}_{suffix}"
            if col not in wide.columns:
                continue
            diff = wide[col].dropna().values
            if len(diff) < 10:
                continue
            try:
                W, pval = stats.wilcoxon(diff, alternative="two-sided",
                                         zero_method="wilcox")
            except ValueError:
                W, pval = 0.0, 1.0
            n_nonzero = int(np.sum(diff != 0))
            rbc = rank_biserial(W, n_nonzero)
            hl = hodges_lehmann(diff) if len(diff) <= 800 else float(np.median(diff))
            ci_lo, ci_hi = boot_median_ci(diff)
            rows.append({
                "Cohort": label,
                "Parameter": p,
                "n": len(diff),
                "median_delta": float(np.median(diff)),
                "HL_estimate": hl,
                "Boot_CI_lo": ci_lo,
                "Boot_CI_hi": ci_hi,
                "Wilcoxon_W": float(W),
                "Wilcoxon_p": float(pval),
                "Bonferroni_sig": bool(pval < bonf),
                "Rank_biserial_r": float(rbc),
                "Effect_size": effect_label(rbc),
                "n_increase": int(np.sum(diff > 0)),
                "n_decrease": int(np.sum(diff < 0)),
            })
        return pd.DataFrame(rows)


    # --------------------------------------------------------------- LOAD DATA
    print("Loading processed cohorts")
    A_wide = pd.read_parquet(PROCESSED_DIR / "tier_A_three_epoch_wide.parquet")
    B_wide = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C_wide = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    print(f"  A: {A_wide.shape}, B: {B_wide.shape}, C: {C_wide.shape}")

    # Tier B's delta column convention from script 01: ddry_minus_wet
    # Standardise to "dX_seasonal" for symmetry with Tier A
    for c in list(B_wide.columns):
        if c.startswith("d") and c.endswith("_dry_minus_wet"):
            param = c[1:-len("_dry_minus_wet")]
            B_wide.rename(columns={c: f"d{param}_seasonal"}, inplace=True)


    # --------------------------------------------------- WILCOXON: SEASONAL B
    print("=" * 70)
    print("Wilcoxon: SEASONAL deltas (Tier B, dry - wet)")
    print("=" * 70)
    T01 = wilcoxon_table(B_wide, HEADLINE + ["pH", "Eh", "HCO3", "SO4", "NO3"],
                        "seasonal", "TierB_seasonal")
    T01.to_csv(TABLE_DIR / "eda_T01_seasonal_wilcoxon.csv", index=False)
    print(T01.to_string(index=False))


    # --------------------------------------------------- WILCOXON: DECADAL C
    print("=" * 70)
    print("Wilcoxon: DECADAL deltas (Tier C, 2021dry - 2012)")
    print("=" * 70)
    T02 = wilcoxon_table(C_wide, HEADLINE + ["pH", "Eh", "HCO3", "SO4", "NO3"],
                        "decadal", "TierC_decadal")
    T02.to_csv(TABLE_DIR / "eda_T02_decadal_wilcoxon.csv", index=False)
    print(T02.to_string(index=False))


    # ------------------------------------------------ WILCOXON: TIER A 3-EPOCH
    print("=" * 70)
    print("Wilcoxon: Tier A 3-epoch wells (decadal AND seasonal on same wells)")
    print("=" * 70)
    A_decadal = wilcoxon_table(A_wide, HEADLINE + ["pH", "Eh", "HCO3", "SO4", "NO3"],
                              "decadal", "TierA_decadal")
    A_seasonal = wilcoxon_table(A_wide, HEADLINE + ["pH", "Eh", "HCO3", "SO4", "NO3"],
                               "seasonal", "TierA_seasonal")
    T03 = pd.concat([A_decadal, A_seasonal], ignore_index=True)
    T03.to_csv(TABLE_DIR / "eda_T03_tier_A_wilcoxon.csv", index=False)
    print(T03.to_string(index=False))


    # ---------------------------------------------- ZONE-STRATIFIED DELTA STATS
    print("=" * 70)
    print("Zone-stratified delta means (Tier C decadal + Tier B seasonal)")
    print("=" * 70)
    rows = []
    for label, wide, suffix in [("TierC_decadal", C_wide, "decadal"),
                                 ("TierB_seasonal", B_wide, "seasonal")]:
        if "Zone" not in wide.columns:
            continue
        for zone, sub in wide.groupby("Zone"):
            for p in HEADLINE:
                col = f"d{p}_{suffix}"
                if col not in sub.columns:
                    continue
                diff = sub[col].dropna().values
                if len(diff) < 5:
                    continue
                ci_lo, ci_hi = boot_median_ci(diff)
                rows.append({
                    "Cohort": label, "Zone": zone, "Parameter": p,
                    "n": len(diff),
                    "median_delta": float(np.median(diff)),
                    "Boot_CI_lo": ci_lo, "Boot_CI_hi": ci_hi,
                    "n_increase": int(np.sum(diff > 0)),
                    "n_decrease": int(np.sum(diff < 0)),
                })
    T04 = pd.DataFrame(rows)
    T04.to_csv(TABLE_DIR / "eda_T04_zone_stratified_deltas.csv", index=False)
    print(f"  {len(T04)} (cohort, zone, parameter) rows")
    print(T04.head(20).to_string(index=False))


    # ---------------------------- SALINITY-REDOX CORRELATION (HEADLINE TEST)
    print("=" * 70)
    print("Spearman correlations of Δ-As vs Δ-salinity / Δ-redox  (HEADLINE)")
    print("=" * 70)
    rows = []

    def spearman_safe(x, y):
        mask = (~pd.isna(x)) & (~pd.isna(y))
        if mask.sum() < 10:
            return np.nan, np.nan, int(mask.sum())
        rho, p = stats.spearmanr(x[mask], y[mask])
        return float(rho), float(p), int(mask.sum())


    for label, wide, suffix in [
        ("TierC_decadal",   C_wide, "decadal"),
        ("TierB_seasonal",  B_wide, "seasonal"),
        ("TierA_decadal",   A_wide, "decadal"),
        ("TierA_seasonal",  A_wide, "seasonal"),
    ]:
        as_col = f"dAs_{suffix}"
        if as_col not in wide.columns:
            continue
        for p in ["Cl", "Na", "EC", "TDS", "Salinity", "PO4", "Fe", "Mn", "HCO3", "SO4"]:
            ycol = f"d{p}_{suffix}"
            if ycol not in wide.columns:
                continue
            rho, pval, n = spearman_safe(wide[as_col].values, wide[ycol].values)
            rows.append({"Cohort": label, "Driver": f"d{p}", "n": n,
                         "Spearman_rho": rho, "p_value": pval,
                         "block": "salinity" if p in SALINITY else
                                  ("redox" if p in REDOX else "buffer")})

    T05 = pd.DataFrame(rows)
    T05["sig"] = T05["p_value"].apply(lambda p: "***" if p < 0.001 else
                                      "**" if p < 0.01 else
                                      "*" if p < 0.05 else "")
    T05.to_csv(TABLE_DIR / "eda_T05_salinity_redox_correlations.csv", index=False)
    print(T05.to_string(index=False))


    # ============================================================== FIGURES
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})


    # F01 -- delta distributions for headline params, two scales overlaid
    print("\nFigure F01: delta distributions")
    fig, axes = plt.subplots(2, 4, figsize=(11, 5.5))
    for ax, p in zip(axes.flat, HEADLINE):
        seas = B_wide.get(f"d{p}_seasonal", pd.Series()).dropna().values
        deca = C_wide.get(f"d{p}_decadal", pd.Series()).dropna().values
        if len(seas):
            ax.hist(seas, bins=30, density=True, alpha=0.5, label=f"seasonal n={len(seas)}",
                    color="#3498db", edgecolor="white")
        if len(deca):
            ax.hist(deca, bins=30, density=True, alpha=0.5, label=f"decadal n={len(deca)}",
                    color="#c0392b", edgecolor="white")
        ax.axvline(0, color="black", linewidth=0.6, linestyle="--")
        ax.set_xlabel(f"Δ{p}")
        ax.set_title(p, fontweight="bold")
        ax.legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "eda_F01_delta_distributions.png")
    plt.close()


    # F02 -- before/after decadal (Tier C 2012 -> 2021 dry), zone-stratified
    print("Figure F02: before/after decadal by zone")
    zones_present = [z for z in ZONE_ORDER if z != "Z4_Inland"
                     and (C_wide["Zone"] == z).any()]
    fig, axes = plt.subplots(len(zones_present), 4, figsize=(11, 2.5 * len(zones_present)),
                             sharex=True)
    if len(zones_present) == 1:
        axes = axes.reshape(1, -1)
    for i, z in enumerate(zones_present):
        sub = C_wide[C_wide["Zone"] == z]
        for j, p in enumerate(["As", "Cl", "PO4", "Fe"]):
            ax = axes[i, j]
            old_col, new_col = f"{p}_2012", f"{p}_2021dry"
            if old_col not in sub.columns or new_col not in sub.columns:
                ax.axis("off"); continue
            for _, r in sub.iterrows():
                if pd.notna(r[old_col]) and pd.notna(r[new_col]):
                    ax.plot([0, 1], [r[old_col], r[new_col]],
                            color="#666", alpha=0.10, linewidth=0.5)
            med_old = sub[old_col].median()
            med_new = sub[new_col].median()
            ax.plot([0, 1], [med_old, med_new], "o-",
                    color="#c0392b", linewidth=2.5, markersize=6)
            ax.set_xticks([0, 1]); ax.set_xticklabels(["2012-13", "2021 dry"])
            if i == 0: ax.set_title(p, fontweight="bold")
            if j == 0: ax.set_ylabel(f"{ZONE_LABELS[z]}\n", fontsize=8)
            if p == "As": ax.set_yscale("symlog", linthresh=1)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "eda_F02_before_after_decadal.png")
    plt.close()


    # F03 -- before/after seasonal (Tier B wet -> dry), zone-stratified
    print("Figure F03: before/after seasonal by zone")
    zones_B = [z for z in ZONE_ORDER if (B_wide["Zone"] == z).any()]
    fig, axes = plt.subplots(len(zones_B), 4, figsize=(11, 2.5 * len(zones_B)),
                             sharex=True)
    for i, z in enumerate(zones_B):
        sub = B_wide[B_wide["Zone"] == z]
        for j, p in enumerate(["As", "Cl", "PO4", "Fe"]):
            ax = axes[i, j]
            old_col, new_col = f"{p}_wet", f"{p}_dry"
            if old_col not in sub.columns or new_col not in sub.columns:
                ax.axis("off"); continue
            for _, r in sub.iterrows():
                if pd.notna(r[old_col]) and pd.notna(r[new_col]):
                    ax.plot([0, 1], [r[old_col], r[new_col]],
                            color="#666", alpha=0.05, linewidth=0.4)
            med_old = sub[old_col].median()
            med_new = sub[new_col].median()
            ax.plot([0, 1], [med_old, med_new], "o-",
                    color="#3498db", linewidth=2.5, markersize=6)
            ax.set_xticks([0, 1]); ax.set_xticklabels(["wet 2020", "dry 2021"])
            if i == 0: ax.set_title(p, fontweight="bold")
            if j == 0: ax.set_ylabel(f"{ZONE_LABELS[z]}\n(n={len(sub)})", fontsize=8)
            if p == "As": ax.set_yscale("symlog", linthresh=1)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "eda_F03_before_after_seasonal.png")
    plt.close()


    # F04 -- HEADLINE: ΔAs vs Δ-salinity-redox at both scales
    print("Figure F04: salinity-redox coupling scatter")
    drivers = ["Cl", "Na", "EC", "PO4", "Fe", "Mn"]
    fig, axes = plt.subplots(2, 6, figsize=(15, 5.5), sharey="row")
    for col, drv in enumerate(drivers):
        # Decadal (Tier C)
        ax = axes[0, col]
        x = C_wide.get(f"d{drv}_decadal", pd.Series()).values
        y = C_wide.get("dAs_decadal", pd.Series()).values
        mask = (~pd.isna(x)) & (~pd.isna(y))
        if mask.sum() > 5:
            ax.scatter(x[mask], y[mask], s=8, alpha=0.4, color="#c0392b")
            rho, pv = stats.spearmanr(x[mask], y[mask])
            ax.set_title(f"Δ{drv}  (decadal)\nρ={rho:+.2f}  n={mask.sum()}",
                         fontsize=8, fontweight="bold")
        ax.axhline(0, color="black", lw=0.4); ax.axvline(0, color="black", lw=0.4)
        if col == 0: ax.set_ylabel("ΔAs decadal")

        # Seasonal (Tier B)
        ax = axes[1, col]
        x = B_wide.get(f"d{drv}_seasonal", pd.Series()).values
        y = B_wide.get("dAs_seasonal", pd.Series()).values
        mask = (~pd.isna(x)) & (~pd.isna(y))
        if mask.sum() > 5:
            ax.scatter(x[mask], y[mask], s=6, alpha=0.25, color="#3498db")
            rho, pv = stats.spearmanr(x[mask], y[mask])
            ax.set_title(f"Δ{drv}  (seasonal)\nρ={rho:+.2f}  n={mask.sum()}",
                         fontsize=8, fontweight="bold")
        ax.axhline(0, color="black", lw=0.4); ax.axvline(0, color="black", lw=0.4)
        ax.set_xlabel(f"Δ{drv}")
        if col == 0: ax.set_ylabel("ΔAs seasonal")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "eda_F04_salinity_redox_scatter.png")
    plt.close()


    # F05 -- zone-stratified delta boxplots
    print("Figure F05: zone-stratified delta boxplots")
    fig, axes = plt.subplots(2, 4, figsize=(12, 6))
    for row_idx, (label, wide, suffix, color) in enumerate([
        ("Decadal (Tier C)", C_wide, "decadal", "#c0392b"),
        ("Seasonal (Tier B)", B_wide, "seasonal", "#3498db"),
    ]):
        zones_here = [z for z in ZONE_ORDER if z in wide["Zone"].unique()]
        for j, p in enumerate(["As", "Cl", "PO4", "Fe"]):
            ax = axes[row_idx, j]
            col = f"d{p}_{suffix}"
            if col not in wide.columns:
                ax.axis("off"); continue
            data = [wide[wide["Zone"] == z][col].dropna().values for z in zones_here]
            bp = ax.boxplot(data, labels=[z.split("_")[0] for z in zones_here],
                            patch_artist=True, showfliers=False, widths=0.6)
            for patch in bp["boxes"]:
                patch.set_facecolor(color); patch.set_alpha(0.5)
            ax.axhline(0, color="black", linewidth=0.4)
            ax.set_title(f"Δ{p} — {label}", fontsize=9, fontweight="bold")
            if p == "As":
                ax.set_yscale("symlog", linthresh=1)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "eda_F05_zone_delta_boxplots.png")
    plt.close()


    print("=" * 70)
    print(f"Saved tables to {TABLE_DIR}")
    print(f"Saved figures to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 04 [withdrawn] — Layer 2: pooled PCMCI DAGs + pre-registered hypothesis tests
# source: scripts/04_causal_discovery.py
# ----------------------------------------------------------------------------
def step_04():
    """
    Paper 4 / Step 5 — Causal discovery at TWO scales (PCMCI+, contemporaneous).

    We treat each well's delta-vector as one sample and run PCMCI+ with
    tau_max=0, i.e. a PC-stable-style search over contemporaneous variables with
    conditional-independence tests (ParCorr) and collider/orientation rules.
    Output is a partially directed graph (CPDAG) at each scale: links are either
    oriented ('-->') or adjacent with the direction not identifiable from the data
    ('o-o'; 'x-x' = conflicting orientation).  We then compute agreement metrics to
    quantify scale-invariance.

    Why PCMCI+ and not run_pcmci: run_pcmci conditions only on *lagged* parents.
    With tau_max=0 there are none, so every contemporaneous link is tested with an
    empty conditioning set -- the MCI values equal the marginal correlations and
    indirect associations survive as "edges".  (Verified 2026-09-25; the previous
    version of this script and its outputs are in backup_pre_pcmciplus_20260925/.)

    Edge tables keep the columns parent, child, partial_corr, p_value, Cohort for
    downstream scripts, plus `link`:
      '-->'        oriented parent -> child (one row)
      'o-o'/'x-x'  adjacency, direction not identified (two rows, one per
                   direction, so filters such as child == "As" still find it)

    Pre-registered hypotheses (see paper4_outline.txt)
      H1  PO4 -> As edge present at BOTH seasonal and decadal scales
      H2  Fe  -> As edge present at BOTH scales
      H3  Cl, Na, EC -> As edges ABSENT at both scales

    Outputs (output/tables/)
      ce_T01_seasonal_dag_edges.csv          all surviving edges, Tier B
      ce_T02_decadal_dag_edges.csv           all surviving edges, Tier C
      ce_T03_dag_agreement.csv               edge-set agreement metrics
      ce_T04_hypothesis_tests.csv            pre-registered hypothesis evaluation
      ce_T05_as_drivers_summary.csv          all candidate drivers of Δ-As ranked

    Outputs (output/figures/)
      ce_F01_seasonal_dag.png                graphviz-style DAG, Tier B
      ce_F02_decadal_dag.png                 DAG, Tier C
      ce_F03_dag_overlap.png                 union DAG with edge-presence colouring
      ce_F04_as_driver_strengths.png         bar chart of Δ-As parents at each scale
    """

    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    import networkx as nx

    from tigramite.pcmci import PCMCI
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite import data_processing as pp

    warnings.filterwarnings("ignore")

    np.random.seed(RANDOM_SEED)

    # Variables in the causal graph.  Order is fixed for cross-scale comparability.
    VARS = [
        "As", "Fe", "Mn", "PO4", "pH", "Eh",          # redox block
        "Cl", "Na", "EC", "TDS",                       # salinity block (the test)
        "HCO3", "SO4", "NO3",                          # anthropogenic-loading block
        "Ca", "Mg", "K",                               # buffer cations
    ]
    TARGET = "As"
    ALPHA = 0.01
    MAX_COND = 4

    # Pre-registered hypothesis edges (driver -> As)
    H1_PARENTS = ["PO4"]            # H1: must be present at both scales
    H2_PARENTS = ["Fe"]             # H2: must be present at both scales
    H3_PARENTS = ["Cl", "Na", "EC"]  # H3: must be absent at both scales


    def build_delta_matrix(wide, suffix):
        """Pull dX_<suffix> columns into an (n, p) ndarray and a feature list.

        Tier B was written by script 01 with delta columns named
        'dX_dry_minus_wet'.  Tier C uses 'dX_decadal'.  Accept either form
        when caller passes suffix='seasonal' so the same code works for both.
        """
        candidates = []
        for v in VARS:
            col = f"d{v}_{suffix}"
            if col in wide.columns:
                candidates.append((v, col))
                continue
            # Fallback for Tier B's original naming
            if suffix == "seasonal":
                alt = f"d{v}_dry_minus_wet"
                if alt in wide.columns:
                    candidates.append((v, alt))
                    continue
        var_order = [v for v, _ in candidates]
        cols = [c for _, c in candidates]
        sub = wide[cols].dropna(axis=0, how="any")
        return sub.values, var_order, sub.index


    def run_pcmci(X, var_names, alpha=ALPHA, max_cond=MAX_COND):
        """PCMCI+ with tau_max=0: contemporaneous PC-stable-style causal discovery."""
        # Tigramite expects shape (T, N) — we use rows-as-time = wells-as-samples
        # and tau_max=0, which means the algorithm does not look back in time at all.
        dataframe = pp.DataFrame(X, var_names=var_names)
        pcmci = PCMCI(dataframe=dataframe,
                      cond_ind_test=ParCorr(significance="analytic"),
                      verbosity=0)
        results = pcmci.run_pcmciplus(tau_min=0, tau_max=0, pc_alpha=alpha,
                                      max_conds_dim=max_cond)
        # graph[i, j, 0]: '' none, '-->' i->j, '<--' j->i, 'o-o' adjacent but
        # unoriented, 'x-x' conflicting orientation.  val/p are from the
        # conditional-independence test that decided the link.
        graph = results["graph"][:, :, 0]
        p_mat = results["p_matrix"][:, :, 0]
        val_mat = results["val_matrix"][:, :, 0]
        return graph, val_mat, p_mat


    def edges_from_graph(graph, val_mat, p_mat, var_names):
        """Rows (parent, child, partial_corr, p_value, link) for every link in the graph.

        Oriented links give one row.  Unoriented / conflicting links give one row
        per direction, flagged by `link`, so they are never read as oriented.
        """
        edges = []
        n = len(var_names)
        for i in range(n):
            for j in range(n):
                if i == j or graph[i, j] in ("", "<--"):   # '<--' is emitted as j -> i
                    continue
                edges.append({
                    "parent": var_names[i],
                    "child": var_names[j],
                    "partial_corr": float(val_mat[i, j]),
                    "p_value": float(p_mat[i, j]),
                    "link": graph[i, j],
                })
        cols = ["parent", "child", "partial_corr", "p_value", "link"]
        return pd.DataFrame(edges, columns=cols).sort_values("p_value").reset_index(drop=True)


    def edge_set(df):
        return set(zip(df["parent"], df["child"]))


    def skeleton_set(df):
        """Unordered adjacencies (ignores orientation)."""
        return {frozenset(p) for p in zip(df["parent"], df["child"])}


    def oriented_set(df):
        return set(zip(df.loc[df["link"] == "-->", "parent"],
                       df.loc[df["link"] == "-->", "child"]))


    # ---------------------------------------------------------------- LOAD DATA
    print("=" * 70)
    print("Loading wide cohort files")
    print("=" * 70)
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")

    # Tier B: delta columns are dX_seasonal (set in script 03).  Already there.
    # Tier C: delta columns are dX_decadal (set in script 01).
    X_seas, vars_seas, idx_seas = build_delta_matrix(B, "seasonal")
    X_deca, vars_deca, idx_deca = build_delta_matrix(C, "decadal")
    print(f"  Seasonal X: {X_seas.shape}  vars: {len(vars_seas)}")
    print(f"  Decadal  X: {X_deca.shape}  vars: {len(vars_deca)}")
    assert vars_seas == vars_deca, "Variable order must match across scales"


    # ----------------------------------------------------------------- PCMCI
    print("=" * 70)
    print(f"PCMCI+ seasonal (Tier B)  alpha={ALPHA}  max_cond={MAX_COND}")
    print("=" * 70)
    g_seas, val_seas, p_seas = run_pcmci(X_seas, vars_seas)
    edges_seas = edges_from_graph(g_seas, val_seas, p_seas, vars_seas)
    edges_seas["Cohort"] = "TierB_seasonal"
    print(f"  adjacencies: {len(skeleton_set(edges_seas))}  "
          f"(oriented: {len(oriented_set(edges_seas))})")

    print("=" * 70)
    print(f"PCMCI+ decadal  (Tier C)  alpha={ALPHA}  max_cond={MAX_COND}")
    print("=" * 70)
    g_deca, val_deca, p_deca = run_pcmci(X_deca, vars_deca)
    edges_deca = edges_from_graph(g_deca, val_deca, p_deca, vars_deca)
    edges_deca["Cohort"] = "TierC_decadal"
    print(f"  adjacencies: {len(skeleton_set(edges_deca))}  "
          f"(oriented: {len(oriented_set(edges_deca))})")

    edges_seas.to_csv(TABLE_DIR / "ce_T01_seasonal_dag_edges.csv", index=False)
    edges_deca.to_csv(TABLE_DIR / "ce_T02_decadal_dag_edges.csv", index=False)
    print(f"  saved: ce_T01_seasonal_dag_edges.csv ({len(edges_seas)} rows)")
    print(f"  saved: ce_T02_decadal_dag_edges.csv  ({len(edges_deca)} rows)")


    # --------------------------------------------------------- DAG AGREEMENT
    print("=" * 70)
    print("DAG-agreement / scale-invariance metric")
    print("=" * 70)
    # Agreement is measured on the SKELETON (adjacencies), because orientation is
    # only partly identifiable; oriented agreement is reported separately.
    S = skeleton_set(edges_seas)
    D = skeleton_set(edges_deca)
    shared_adj = S & D
    union = S | D
    jaccard = len(shared_adj) / len(union) if union else 0.0
    # `both` holds the (parent, child) rows whose adjacency is shared, used below and
    # for highlighting in the figures.
    both = {e for e in edge_set(edges_seas) | edge_set(edges_deca) if frozenset(e) in shared_adj}
    OS, OD = oriented_set(edges_seas), oriented_set(edges_deca)
    o_union = OS | OD

    agreement_rows = [
        {"metric": "n_edges_seasonal", "value": len(S)},
        {"metric": "n_edges_decadal", "value": len(D)},
        {"metric": "n_edges_both", "value": len(shared_adj)},
        {"metric": "n_edges_seasonal_only", "value": len(S - D)},
        {"metric": "n_edges_decadal_only", "value": len(D - S)},
        {"metric": "Jaccard_index", "value": round(jaccard, 4)},
        {"metric": "n_oriented_seasonal", "value": len(OS)},
        {"metric": "n_oriented_decadal", "value": len(OD)},
        {"metric": "n_oriented_both_same_direction", "value": len(OS & OD)},
        {"metric": "Jaccard_oriented", "value": round(len(OS & OD) / len(o_union), 4) if o_union else 0.0},
    ]
    agree_df = pd.DataFrame(agreement_rows)
    agree_df.to_csv(TABLE_DIR / "ce_T03_dag_agreement.csv", index=False)
    print(agree_df.to_string(index=False))

    # Print the 10 most-significant cross-scale-stable edges
    shared_df = (edges_seas[edges_seas.apply(lambda r: (r.parent, r.child) in both, axis=1)]
                 .merge(edges_deca, on=["parent", "child"], suffixes=("_seas", "_deca"))
                 .sort_values("p_value_deca")
                 .head(15))
    print("\nTop cross-scale-stable edges (lowest decadal p):")
    print(shared_df[["parent", "child", "link_seas", "partial_corr_seas", "p_value_seas",
                     "link_deca", "partial_corr_deca", "p_value_deca"]].to_string(index=False))


    # ----------------------------------------------- HYPOTHESIS EVALUATION
    print("=" * 70)
    print("Pre-registered hypothesis evaluation")
    print("=" * 70)

    def edge_present(edges_df, parent, child):
        """Present = a link compatible with parent -> child ('-->' or unoriented).

        Also returns the link type between the two variables in either direction,
        so a reversed orientation (child -> parent) is visible in the table.
        """
        rows = edges_df[(edges_df["parent"] == parent) & (edges_df["child"] == child)]
        rev = edges_df[(edges_df["parent"] == child) & (edges_df["child"] == parent)]
        link = (rows.iloc[0]["link"] if not rows.empty
                else "<-- (reversed)" if not rev.empty else "")
        if rows.empty:
            return False, np.nan, np.nan, link
        r = rows.iloc[0]
        return True, float(r["partial_corr"]), float(r["p_value"]), link

    hyp_rows = []
    for hyp, expected, parents in [
        ("H1: PO4 -> As (expect PRESENT both scales)", True,  H1_PARENTS),
        ("H2: Fe  -> As (expect PRESENT both scales)", True,  H2_PARENTS),
        ("H3a: Cl -> As (expect ABSENT both scales)",  False, ["Cl"]),
        ("H3b: Na -> As (expect ABSENT both scales)",  False, ["Na"]),
        ("H3c: EC -> As (expect ABSENT both scales)",  False, ["EC"]),
    ]:
        for parent in parents:
            seas_ok, seas_r, seas_p, seas_link = edge_present(edges_seas, parent, TARGET)
            deca_ok, deca_r, deca_p, deca_link = edge_present(edges_deca, parent, TARGET)
            if expected:
                verdict = ("CONFIRMED" if (seas_ok and deca_ok)
                           else "PARTIAL" if (seas_ok or deca_ok)
                           else "FAILED")
            else:
                verdict = ("CONFIRMED" if (not seas_ok and not deca_ok)
                           else "PARTIAL" if (not seas_ok or not deca_ok)
                           else "FAILED")
            hyp_rows.append({
                "hypothesis": hyp,
                "parent": parent, "child": TARGET,
                "seasonal_present": seas_ok, "seasonal_link": seas_link,
                "seasonal_partial_r": seas_r, "seasonal_p": seas_p,
                "decadal_present": deca_ok, "decadal_link": deca_link,
                "decadal_partial_r": deca_r, "decadal_p": deca_p,
                "verdict": verdict,
            })
    hyp_df = pd.DataFrame(hyp_rows)
    hyp_df.to_csv(TABLE_DIR / "ce_T04_hypothesis_tests.csv", index=False)
    print(hyp_df.to_string(index=False))


    # ----------------------------------------------- AS DRIVERS RANKED
    print("=" * 70)
    print(f"All links into Δ-{TARGET} (oriented '-->' or unoriented 'o-o') ranked by significance")
    print("=" * 70)
    def as_parents(edges_df, label):
        sub = edges_df[edges_df["child"] == TARGET].copy()
        sub["Cohort"] = label
        return sub

    drv = pd.concat([as_parents(edges_seas, "TierB_seasonal"),
                     as_parents(edges_deca, "TierC_decadal")], ignore_index=True)
    drv = drv.sort_values(["Cohort", "p_value"]).reset_index(drop=True)
    drv.to_csv(TABLE_DIR / "ce_T05_as_drivers_summary.csv", index=False)
    print(drv.to_string(index=False))


    # ============================================================== FIGURES
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})

    VAR_BLOCK = {v: "redox" for v in ["As", "Fe", "Mn", "PO4", "pH", "Eh"]}
    VAR_BLOCK.update({v: "salinity" for v in ["Cl", "Na", "EC", "TDS"]})
    VAR_BLOCK.update({v: "anthropogenic" for v in ["HCO3", "SO4", "NO3"]})
    VAR_BLOCK.update({v: "buffer" for v in ["Ca", "Mg", "K"]})
    BLOCK_COLOR = {"redox": "#c0392b", "salinity": "#3498db",
                   "anthropogenic": "#27ae60", "buffer": "#f39c12"}

    def draw_dag(edges_df, vars_, title, path, highlight_set=None):
        G = nx.DiGraph()      # oriented links ('-->')
        U = nx.Graph()        # unoriented / conflicting links ('o-o', 'x-x'), drawn once without arrows
        for v in vars_:
            G.add_node(v); U.add_node(v)
        for _, r in edges_df.iterrows():
            attrs = dict(weight=abs(r["partial_corr"]), sign=np.sign(r["partial_corr"]))
            if r["link"] == "-->":
                G.add_edge(r["parent"], r["child"], **attrs)
            else:
                U.add_edge(r["parent"], r["child"], **attrs)

        # Layout: redox on top, salinity left, anthro right, buffer bottom
        pos = {}
        blocks = {"redox": [], "salinity": [], "anthropogenic": [], "buffer": []}
        for v in vars_:
            blocks[VAR_BLOCK[v]].append(v)
        for i, v in enumerate(blocks["redox"]):
            pos[v] = (i - len(blocks["redox"]) / 2, 1.5)
        for i, v in enumerate(blocks["salinity"]):
            pos[v] = (-2.5, -i + len(blocks["salinity"]) / 2)
        for i, v in enumerate(blocks["anthropogenic"]):
            pos[v] = (2.5, -i + len(blocks["anthropogenic"]) / 2)
        for i, v in enumerate(blocks["buffer"]):
            pos[v] = (i - len(blocks["buffer"]) / 2, -1.5)

        fig, ax = plt.subplots(figsize=(9, 6))
        node_colors = [BLOCK_COLOR[VAR_BLOCK[v]] for v in vars_]
        nx.draw_networkx_nodes(G, pos, nodelist=vars_, node_color=node_colors,
                               node_size=900, alpha=0.85, ax=ax)
        nx.draw_networkx_labels(G, pos, font_size=9, font_weight="bold",
                                font_color="white", ax=ax)
        all_w = [d["weight"] for *_, d in G.edges(data=True)] + [d["weight"] for *_, d in U.edges(data=True)]
        wmax = max(all_w) if all_w else 1.0
        for H, directed in [(G, True), (U, False)]:
            if not len(H.edges()):
                continue
            widths = [0.5 + 4 * (H[u][v]["weight"] / wmax) for u, v in H.edges()]
            edge_colors = ["#27ae60" if H[u][v]["sign"] > 0 else "#7f8c8d"
                           for u, v in H.edges()]
            if highlight_set is not None:
                edge_colors = ["#e67e22" if ((u, v) in highlight_set or (v, u) in highlight_set) else c
                               for (u, v), c in zip(H.edges(), edge_colors)]
            kw = dict(arrowsize=14, connectionstyle="arc3,rad=0.08") if directed else dict(style="dashed")
            nx.draw_networkx_edges(H, pos, width=widths, edge_color=edge_colors,
                                   alpha=0.7, ax=ax, **kw)

        # Legend (block colours)
        handles = [plt.Line2D([0], [0], marker="o", color="w",
                               markerfacecolor=col, markersize=10, label=blk)
                   for blk, col in BLOCK_COLOR.items()]
        handles += [
            plt.Line2D([0], [0], color="#27ae60", lw=2, label="positive partial r"),
            plt.Line2D([0], [0], color="#7f8c8d", lw=2, label="negative partial r"),
            plt.Line2D([0], [0], color="k", lw=1.5, ls="--", label="unoriented (o-o)"),
        ]
        if highlight_set is not None:
            handles.append(plt.Line2D([0], [0], color="#e67e22", lw=2,
                                      label="cross-scale stable"))
        ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=True)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_axis_off()
        plt.tight_layout()
        plt.savefig(path)
        plt.close()


    print("\nFigure F01: seasonal DAG")
    draw_dag(edges_seas, vars_seas,
             f"Causal graph (PCMCI+) — Tier B seasonal (n={X_seas.shape[0]}, α={ALPHA})",
             FIGURE_DIR / "ce_F01_seasonal_dag.png",
             highlight_set=both)

    print("Figure F02: decadal DAG")
    draw_dag(edges_deca, vars_deca,
             f"Causal graph (PCMCI+) — Tier C decadal (n={X_deca.shape[0]}, α={ALPHA})",
             FIGURE_DIR / "ce_F02_decadal_dag.png",
             highlight_set=both)


    print("Figure F03: edge-presence overlay")
    fig, ax = plt.subplots(figsize=(7, 6))
    n = len(vars_seas)
    overlay = np.zeros((n, n), dtype=int)  # 0 none, 1 seasonal only, 2 decadal only, 3 both
    idx = {v: i for i, v in enumerate(vars_seas)}
    for _, r in edges_seas.iterrows():
        overlay[idx[r["parent"]], idx[r["child"]]] |= 1
    for _, r in edges_deca.iterrows():
        overlay[idx[r["parent"]], idx[r["child"]]] |= 2
    cmap = plt.cm.colors.ListedColormap(["white", "#3498db", "#c0392b", "#e67e22"])
    ax.imshow(overlay, cmap=cmap, vmin=0, vmax=3)
    ax.set_xticks(range(n)); ax.set_yticks(range(n))
    ax.set_xticklabels(vars_seas, rotation=90, fontsize=8)
    ax.set_yticklabels(vars_seas, fontsize=8)
    ax.set_xlabel("child"); ax.set_ylabel("parent")
    ax.set_title(f"Edge presence by scale  (skeleton Jaccard = {jaccard:.2f})",
                 fontweight="bold")
    handles = [plt.Rectangle((0,0),1,1, color=c, label=l) for c, l in [
        ("#3498db", "Seasonal only"),
        ("#c0392b", "Decadal only"),
        ("#e67e22", "Both (scale-invariant)")
    ]]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.02, 1.0),
              fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "ce_F03_dag_overlap.png")
    plt.close()


    print("Figure F04: As-driver bars")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, (cohort_label, edges_df, color) in zip(axes, [
        ("Tier B seasonal", edges_seas, "#3498db"),
        ("Tier C decadal", edges_deca, "#c0392b"),
    ]):
        sub = edges_df[edges_df["child"] == TARGET].sort_values("partial_corr",
                                                                key=abs,
                                                                ascending=True)
        if len(sub):
            ax.barh(sub["parent"], sub["partial_corr"], color=color, alpha=0.7,
                    edgecolor="black")
            for i, (parent, val, pv) in enumerate(zip(sub["parent"],
                                                       sub["partial_corr"],
                                                       sub["p_value"])):
                sig = ("***" if pv < 0.001 else
                       "**" if pv < 0.01 else
                       "*" if pv < 0.05 else "")
                ax.text(val, i, f"  {sig}", va="center", fontsize=8)
        ax.axvline(0, color="black", lw=0.5)
        ax.set_xlabel("partial correlation -> Δ-As")
        ax.set_title(f"{cohort_label}", fontweight="bold")
    plt.suptitle(f"Δ-As neighbours at each scale (PCMCI+ tau=0, α={ALPHA}; o-o = direction not identified)",
                 fontweight="bold")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "ce_F04_as_driver_strengths.png")
    plt.close()

    print("=" * 70)
    print(f"Tables saved to {TABLE_DIR}")
    print(f"Figures saved to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 05 [withdrawn] — PCMCI robustness: 200-bootstrap, alpha sweep, NOTEARS triangulation
# source: scripts/05_causal_robustness.py
# ----------------------------------------------------------------------------
def step_05():
    """
    Paper 4 / Step 5b — Robustness checks for the PCMCI causal-discovery results.

    Runs three sanity checks before we lock the "mechanism switch across scales"
    finding into the paper outline.

    (a) Bootstrap PCMCI for the As-parent edges
        - 200 bootstrap resamples per scale
        - Re-fit PCMCI on each resample, record presence of every (parent -> As)
          edge.  This gives an edge-stability frequency in [0, 1].
        - An edge that appears in the original PCMCI output AND has bootstrap
          frequency > 0.5 is "robust"; > 0.8 is "highly robust".

    (b) Alpha sensitivity
        - Re-fit PCMCI at alpha = 0.05, 0.01, 0.001 on both scales
        - Track which As-parent edges appear at each alpha
        - Edges that survive even at alpha = 0.001 are the strongest claims

    (c) NOTEARS cross-check
        - Linear NOTEARS DAG learning (gCastle implementation)
        - Compare the As-parent set to PCMCI's
        - High agreement = method-independent finding; low = method-sensitive

    Outputs (output/tables/)
      cr_T01_bootstrap_as_parents_seasonal.csv
      cr_T02_bootstrap_as_parents_decadal.csv
      cr_T03_alpha_sensitivity_as_parents.csv
      cr_T04_notears_edges_seasonal.csv
      cr_T05_notears_edges_decadal.csv
      cr_T06_method_agreement_summary.csv

    Outputs (output/figures/)
      cr_F01_bootstrap_stability_as_parents.png
      cr_F02_alpha_sensitivity.png
      cr_F03_pcmci_vs_notears_overlap.png
    """

    from pathlib import Path
    import sys
    import logging
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt

    from tigramite.pcmci import PCMCI
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite import data_processing as pp

    # Silence gCastle / TF chatter
    logging.getLogger("castle").setLevel(logging.ERROR)
    warnings.filterwarnings("ignore")
    import os
    os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
    from castle.algorithms import Notears


    np.random.seed(RANDOM_SEED)

    VARS = [
        "As", "Fe", "Mn", "PO4", "pH", "Eh",
        "Cl", "Na", "EC", "TDS",
        "HCO3", "SO4", "NO3",
        "Ca", "Mg", "K",
    ]
    TARGET = "As"
    TARGET_IDX = VARS.index(TARGET)
    N_BOOT = 200
    ALPHAS = [0.05, 0.01, 0.001]


    def build_delta_matrix(wide, suffix):
        candidates = []
        for v in VARS:
            col = f"d{v}_{suffix}"
            if col in wide.columns:
                candidates.append((v, col)); continue
            if suffix == "seasonal":
                alt = f"d{v}_dry_minus_wet"
                if alt in wide.columns:
                    candidates.append((v, alt)); continue
        var_order = [v for v, _ in candidates]
        cols = [c for _, c in candidates]
        sub = wide[cols].dropna(axis=0, how="any")
        return sub.values, var_order, sub.index


    def pcmci_as_parents(X, var_names, alpha):
        """Run PCMCI(tau_max=0) and return set of (parent_idx, partial_corr, p)
        tuples for parents of TARGET."""
        df = pp.DataFrame(X, var_names=var_names)
        pc = PCMCI(dataframe=df,
                   cond_ind_test=ParCorr(significance="analytic"),
                   verbosity=0)
        res = pc.run_pcmci(tau_min=0, tau_max=0, pc_alpha=alpha,
                           max_conds_dim=4)
        p_mat = res["p_matrix"][:, :, 0]
        val_mat = res["val_matrix"][:, :, 0]
        parents = []
        for i, name in enumerate(var_names):
            if i == TARGET_IDX:
                continue
            if p_mat[i, TARGET_IDX] < alpha:
                parents.append((name, float(val_mat[i, TARGET_IDX]),
                                float(p_mat[i, TARGET_IDX])))
        return parents


    def pcmci_full_edges(X, var_names, alpha):
        """Run PCMCI and return dataframe of ALL surviving edges."""
        df = pp.DataFrame(X, var_names=var_names)
        pc = PCMCI(dataframe=df,
                   cond_ind_test=ParCorr(significance="analytic"),
                   verbosity=0)
        res = pc.run_pcmci(tau_min=0, tau_max=0, pc_alpha=alpha,
                           max_conds_dim=4)
        p_mat = res["p_matrix"][:, :, 0]
        val_mat = res["val_matrix"][:, :, 0]
        rows = []
        n = len(var_names)
        for i in range(n):
            for j in range(n):
                if i != j and p_mat[i, j] < alpha:
                    rows.append({"parent": var_names[i], "child": var_names[j],
                                 "partial_corr": float(val_mat[i, j]),
                                 "p_value": float(p_mat[i, j])})
        return pd.DataFrame(rows)


    def notears_edges(X, var_names, w_threshold=0.1):
        """Linear NOTEARS DAG learning.  Returns surviving edges with weights."""
        nt = Notears()
        nt.learn(X)
        W = nt.weight_causal_matrix if hasattr(nt, "weight_causal_matrix") else nt.causal_matrix
        W = np.asarray(W, dtype=float)
        rows = []
        for i, parent in enumerate(var_names):
            for j, child in enumerate(var_names):
                if i == j:
                    continue
                w = float(W[i, j])
                if abs(w) > w_threshold:
                    rows.append({"parent": parent, "child": child,
                                 "weight": w, "abs_weight": abs(w)})
        return pd.DataFrame(rows).sort_values("abs_weight", ascending=False).reset_index(drop=True)


    # ---------------------------------------------------------------- LOAD DATA
    print("=" * 70)
    print("Loading wide cohorts")
    print("=" * 70)
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    X_seas, vars_seas, _ = build_delta_matrix(B, "seasonal")
    X_deca, vars_deca, _ = build_delta_matrix(C, "decadal")
    print(f"  seasonal X: {X_seas.shape}, decadal X: {X_deca.shape}")
    assert vars_seas == vars_deca == VARS


    # ============================================================ (a) BOOTSTRAP
    def bootstrap_as_parents(X, var_names, n_boot, alpha=0.01, label=""):
        """Resample wells with replacement; for each bootstrap, record which
        variables PCMCI lists as parents of As at the given alpha."""
        n = X.shape[0]
        counts = {v: 0 for v in var_names if v != TARGET}
        pcorr_sum = {v: 0.0 for v in var_names if v != TARGET}
        pcorr_n = {v: 0 for v in var_names if v != TARGET}
        rng = np.random.default_rng(RANDOM_SEED)
        for b in range(n_boot):
            idx = rng.integers(0, n, size=n)
            Xb = X[idx]
            try:
                parents = pcmci_as_parents(Xb, var_names, alpha)
            except Exception as e:
                print(f"    bootstrap {b}: error {e}")
                continue
            for name, val, p in parents:
                counts[name] += 1
                pcorr_sum[name] += val
                pcorr_n[name] += 1
            if (b + 1) % 25 == 0:
                print(f"    {label}: {b+1}/{n_boot} bootstraps complete")
        rows = []
        for v in var_names:
            if v == TARGET:
                continue
            c = counts[v]
            rows.append({
                "parent": v,
                "n_appearances": c,
                "n_bootstraps": n_boot,
                "stability_freq": c / n_boot,
                "mean_partial_corr_when_present": (pcorr_sum[v] / pcorr_n[v]
                                                    if pcorr_n[v] else np.nan),
            })
        return pd.DataFrame(rows).sort_values("stability_freq",
                                              ascending=False).reset_index(drop=True)


    print("=" * 70)
    print(f"(a) Bootstrap PCMCI on Δ-As parents (n_boot={N_BOOT}, alpha=0.01)")
    print("=" * 70)
    print("  -> seasonal (Tier B) ...")
    boot_seas = bootstrap_as_parents(X_seas, VARS, N_BOOT, alpha=0.01,
                                     label="seasonal")
    boot_seas.to_csv(TABLE_DIR / "cr_T01_bootstrap_as_parents_seasonal.csv", index=False)
    print(boot_seas.to_string(index=False))

    print("\n  -> decadal (Tier C) ...")
    boot_deca = bootstrap_as_parents(X_deca, VARS, N_BOOT, alpha=0.01,
                                     label="decadal")
    boot_deca.to_csv(TABLE_DIR / "cr_T02_bootstrap_as_parents_decadal.csv", index=False)
    print(boot_deca.to_string(index=False))


    # ============================================================ (b) ALPHA SWEEP
    print("=" * 70)
    print(f"(b) Alpha sensitivity for Δ-As parents (alphas = {ALPHAS})")
    print("=" * 70)
    rows = []
    for cohort_label, X, var_names in [("TierB_seasonal", X_seas, vars_seas),
                                        ("TierC_decadal", X_deca, vars_deca)]:
        for alpha in ALPHAS:
            parents = pcmci_as_parents(X, var_names, alpha)
            for name, val, pv in parents:
                rows.append({
                    "Cohort": cohort_label,
                    "alpha": alpha,
                    "parent": name,
                    "partial_corr": val,
                    "p_value": pv,
                })
            print(f"  {cohort_label}  alpha={alpha}  parents: "
                  f"{[p[0] for p in parents]}")
    alpha_df = pd.DataFrame(rows)
    alpha_df.to_csv(TABLE_DIR / "cr_T03_alpha_sensitivity_as_parents.csv", index=False)


    # ============================================================ (c) NOTEARS
    print("=" * 70)
    print("(c) NOTEARS cross-check")
    print("=" * 70)

    # Standardise before NOTEARS (linear method, scale-sensitive)
    def zscore(X):
        m = X.mean(axis=0); s = X.std(axis=0); s[s == 0] = 1
        return (X - m) / s

    print("  -> seasonal ...")
    nt_seas = notears_edges(zscore(X_seas), VARS, w_threshold=0.1)
    nt_seas["Cohort"] = "TierB_seasonal"
    nt_seas.to_csv(TABLE_DIR / "cr_T04_notears_edges_seasonal.csv", index=False)
    print(f"     NOTEARS seasonal edges (|w|>0.1): {len(nt_seas)}")
    print(nt_seas[nt_seas["child"] == TARGET].to_string(index=False))

    print("\n  -> decadal ...")
    nt_deca = notears_edges(zscore(X_deca), VARS, w_threshold=0.1)
    nt_deca["Cohort"] = "TierC_decadal"
    nt_deca.to_csv(TABLE_DIR / "cr_T05_notears_edges_decadal.csv", index=False)
    print(f"     NOTEARS decadal edges (|w|>0.1): {len(nt_deca)}")
    print(nt_deca[nt_deca["child"] == TARGET].to_string(index=False))


    # ============================================================ AGREEMENT SUMMARY
    print("=" * 70)
    print("Method-agreement summary on Δ-As parents")
    print("=" * 70)

    # PCMCI's original (alpha=0.01) parents
    pcmci_seas_parents = set(p[0] for p in pcmci_as_parents(X_seas, VARS, 0.01))
    pcmci_deca_parents = set(p[0] for p in pcmci_as_parents(X_deca, VARS, 0.01))

    # NOTEARS' parents
    nt_seas_parents = set(nt_seas[nt_seas["child"] == TARGET]["parent"])
    nt_deca_parents = set(nt_deca[nt_deca["child"] == TARGET]["parent"])

    # Bootstrap-robust (>=0.5 frequency)
    boot_seas_robust = set(boot_seas[boot_seas["stability_freq"] >= 0.5]["parent"])
    boot_deca_robust = set(boot_deca[boot_deca["stability_freq"] >= 0.5]["parent"])

    summary = []
    for label, pcmci_set, notears_set, boot_set in [
        ("seasonal (Tier B)", pcmci_seas_parents, nt_seas_parents, boot_seas_robust),
        ("decadal  (Tier C)", pcmci_deca_parents, nt_deca_parents, boot_deca_robust),
    ]:
        all_methods = pcmci_set & notears_set & boot_set
        summary.append({
            "Cohort": label,
            "PCMCI_parents": ", ".join(sorted(pcmci_set)) or "(none)",
            "NOTEARS_parents": ", ".join(sorted(notears_set)) or "(none)",
            "Bootstrap_robust_parents (>=50%)": ", ".join(sorted(boot_set)) or "(none)",
            "Triple_intersection": ", ".join(sorted(all_methods)) or "(none)",
        })
    agree = pd.DataFrame(summary)
    agree.to_csv(TABLE_DIR / "cr_T06_method_agreement_summary.csv", index=False)
    print(agree.to_string(index=False))


    # =============================================================== FIGURES
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})

    # F01 bootstrap stability
    print("\nFigure F01: bootstrap stability bar charts")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharex=True)
    for ax, df, color, label in [
        (axes[0], boot_seas, "#3498db", "Seasonal (Tier B)"),
        (axes[1], boot_deca, "#c0392b", "Decadal (Tier C)"),
    ]:
        sub = df[df["stability_freq"] > 0.05].sort_values("stability_freq")
        ax.barh(sub["parent"], sub["stability_freq"], color=color, alpha=0.75,
                edgecolor="black")
        ax.axvline(0.5, color="black", linestyle="--", linewidth=0.8,
                   label="50% (robust)")
        ax.axvline(0.8, color="red", linestyle="--", linewidth=0.8,
                   label="80% (highly robust)")
        ax.set_xlim(0, 1)
        ax.set_xlabel(f"bootstrap stability frequency (n={N_BOOT})")
        ax.set_title(f"{label}: Δ-As parents", fontweight="bold")
        ax.legend(loc="lower right", fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "cr_F01_bootstrap_stability_as_parents.png")
    plt.close()


    # F02 alpha sensitivity
    print("Figure F02: alpha sensitivity")
    piv = (alpha_df.assign(present=1)
           .pivot_table(index=["Cohort", "parent"], columns="alpha", values="present",
                        fill_value=0))
    piv = piv.reindex(columns=ALPHAS, fill_value=0)
    piv = piv.reset_index()

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=False)
    for ax, cohort, color in [(axes[0], "TierB_seasonal", "#3498db"),
                              (axes[1], "TierC_decadal", "#c0392b")]:
        sub = piv[piv["Cohort"] == cohort].set_index("parent")[ALPHAS]
        if len(sub) == 0:
            ax.text(0.5, 0.5, "no parents", ha="center", va="center"); continue
        sub = sub.sort_values(ALPHAS, ascending=False)
        im = ax.imshow(sub.values, aspect="auto", cmap="Blues",
                       vmin=0, vmax=1)
        ax.set_xticks(range(len(ALPHAS))); ax.set_xticklabels([f"α={a}" for a in ALPHAS])
        ax.set_yticks(range(len(sub))); ax.set_yticklabels(sub.index, fontsize=8)
        ax.set_title(f"{cohort.replace('_', ' ')}", fontweight="bold")
        for i in range(len(sub)):
            for j in range(len(ALPHAS)):
                if sub.values[i, j]:
                    ax.text(j, i, "•", ha="center", va="center",
                            color="white", fontsize=14, fontweight="bold")
    plt.suptitle("Δ-As parents by significance threshold", fontweight="bold")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "cr_F02_alpha_sensitivity.png")
    plt.close()


    # F03 PCMCI vs NOTEARS overlap (As parents)
    print("Figure F03: PCMCI vs NOTEARS agreement")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, cohort_label, pcmci_set, notears_set in [
        (axes[0], "Seasonal (Tier B)", pcmci_seas_parents, nt_seas_parents),
        (axes[1], "Decadal (Tier C)",  pcmci_deca_parents, nt_deca_parents),
    ]:
        only_p = pcmci_set - notears_set
        only_n = notears_set - pcmci_set
        both = pcmci_set & notears_set
        # Render as text
        ax.text(0.05, 0.85, "PCMCI only",  fontweight="bold", color="#3498db",
                transform=ax.transAxes)
        ax.text(0.05, 0.78, ", ".join(sorted(only_p)) or "(none)",
                transform=ax.transAxes)
        ax.text(0.05, 0.60, "Both methods", fontweight="bold", color="#27ae60",
                transform=ax.transAxes)
        ax.text(0.05, 0.53, ", ".join(sorted(both)) or "(none)",
                transform=ax.transAxes)
        ax.text(0.05, 0.35, "NOTEARS only", fontweight="bold", color="#c0392b",
                transform=ax.transAxes)
        ax.text(0.05, 0.28, ", ".join(sorted(only_n)) or "(none)",
                transform=ax.transAxes)
        ax.set_title(cohort_label, fontweight="bold")
        ax.set_axis_off()
    plt.suptitle("Δ-As parents: PCMCI vs NOTEARS agreement", fontweight="bold")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "cr_F03_pcmci_vs_notears_overlap.png")
    plt.close()

    print("=" * 70)
    print(f"Tables saved to {TABLE_DIR}")
    print(f"Figures saved to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 06 [withdrawn] — Zone-stratified PCMCI (H1 mechanism portfolio)
# source: scripts/06_zone_stratified_pcmci.py
# ----------------------------------------------------------------------------
def step_06():
    """
    Paper 4 / Step 5c — Zone-stratified PCMCI on Δ-As parents.

    Question this answers
    ---------------------
    The pooled decadal PCMCI surfaced HCO3 -> As as the only Δ-As parent, but
    with marginal robustness (53% bootstrap, α=0.01 only).  Is that signal
    concentrated in one zone (eg Z1 Ganges Tidal, the oldest delta with the
    most cumulative anthropogenic loading), or is it weak everywhere?

    Same question for the bulletproof seasonal Fe -> As / PO4 -> As edges:
    do they hold in every zone, or are they coastal-only?

    Method
    ------
    Re-fit PCMCI separately within each zone, at α = 0.05 and α = 0.01,
    with a 100-iteration bootstrap inside each zone for stability.

    Outputs (output/tables/)
      zs_T01_zone_stratified_as_parents.csv      one row per (cohort, zone, parent)
      zs_T02_zone_stratified_bootstrap.csv       bootstrap stability per zone

    Outputs (output/figures/)
      zs_F01_zone_as_parents_heatmap.png         which parents in which zones
      zs_F02_zone_bootstrap_heatmap.png          bootstrap stability heatmap
    """

    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt

    from tigramite.pcmci import PCMCI
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite import data_processing as pp

    warnings.filterwarnings("ignore")

    np.random.seed(RANDOM_SEED)

    VARS = [
        "As", "Fe", "Mn", "PO4", "pH", "Eh",
        "Cl", "Na", "EC", "TDS",
        "HCO3", "SO4", "NO3",
        "Ca", "Mg", "K",
    ]
    TARGET = "As"
    TARGET_IDX = VARS.index(TARGET)
    ALPHAS = [0.05, 0.01]
    N_BOOT = 100
    MIN_N_PER_ZONE = 30


    def build_delta_matrix(wide, suffix):
        candidates = []
        for v in VARS:
            col = f"d{v}_{suffix}"
            if col in wide.columns:
                candidates.append((v, col)); continue
            if suffix == "seasonal":
                alt = f"d{v}_dry_minus_wet"
                if alt in wide.columns:
                    candidates.append((v, alt)); continue
        var_order = [v for v, _ in candidates]
        cols = [c for _, c in candidates]
        sub = wide[cols].dropna(axis=0, how="any")
        return sub.values, var_order, sub.index


    def pcmci_as_parents(X, var_names, alpha):
        df = pp.DataFrame(X, var_names=var_names)
        pc = PCMCI(dataframe=df,
                   cond_ind_test=ParCorr(significance="analytic"),
                   verbosity=0)
        res = pc.run_pcmci(tau_min=0, tau_max=0, pc_alpha=alpha,
                           max_conds_dim=4)
        p_mat = res["p_matrix"][:, :, 0]
        val_mat = res["val_matrix"][:, :, 0]
        parents = []
        for i, name in enumerate(var_names):
            if i == TARGET_IDX:
                continue
            if p_mat[i, TARGET_IDX] < alpha:
                parents.append((name, float(val_mat[i, TARGET_IDX]),
                                float(p_mat[i, TARGET_IDX])))
        return parents


    def bootstrap_zone_as_parents(X, var_names, n_boot, alpha):
        n = X.shape[0]
        counts = {v: 0 for v in var_names if v != TARGET}
        rng = np.random.default_rng(RANDOM_SEED)
        for _ in range(n_boot):
            idx = rng.integers(0, n, size=n)
            try:
                parents = pcmci_as_parents(X[idx], var_names, alpha)
            except Exception:
                continue
            for name, _, _ in parents:
                counts[name] += 1
        return {v: counts[v] / n_boot for v in counts}


    # ---------------------------------------------------------------- LOAD DATA
    print("=" * 70)
    print("Loading wide cohorts (with Zone column)")
    print("=" * 70)
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    print(f"  Tier B zones: {B['Zone'].value_counts().to_dict()}")
    print(f"  Tier C zones: {C['Zone'].value_counts().to_dict()}")


    # ---------------------------------------------------- ZONE-STRATIFIED PCMCI
    results_rows = []
    boot_rows = []

    for cohort_label, wide, suffix in [("TierB_seasonal", B, "seasonal"),
                                        ("TierC_decadal", C, "decadal")]:
        print("=" * 70)
        print(f"Zone-stratified PCMCI: {cohort_label}")
        print("=" * 70)
        for zone in ZONE_ORDER:
            zone_wide = wide[wide["Zone"] == zone]
            if len(zone_wide) < MIN_N_PER_ZONE:
                print(f"  {zone}: skipped (n={len(zone_wide)} < {MIN_N_PER_ZONE})")
                continue
            X, var_names, _ = build_delta_matrix(zone_wide, suffix)
            if X.shape[0] < MIN_N_PER_ZONE:
                print(f"  {zone}: skipped after NA drop (n={X.shape[0]})")
                continue
            print(f"\n  -- {zone} (n={X.shape[0]}) --")

            # PCMCI at each alpha
            for alpha in ALPHAS:
                parents = pcmci_as_parents(X, var_names, alpha)
                if not parents:
                    print(f"     alpha={alpha}: (no Δ-As parents)")
                else:
                    print(f"     alpha={alpha}: " +
                          ", ".join(f"{p[0]}(r={p[1]:+.2f},p={p[2]:.3f})"
                                    for p in parents))
                for name, val, pv in parents:
                    results_rows.append({
                        "Cohort": cohort_label, "Zone": zone, "n": X.shape[0],
                        "alpha": alpha, "parent": name,
                        "partial_corr": val, "p_value": pv,
                    })

            # Bootstrap stability at alpha=0.01
            print(f"     bootstrap (n_boot={N_BOOT}, alpha=0.01)...", end=" ", flush=True)
            boot_freqs = bootstrap_zone_as_parents(X, var_names, N_BOOT, alpha=0.01)
            boot_robust = {k: v for k, v in boot_freqs.items() if v >= 0.3}
            print(", ".join(f"{k}={v:.0%}" for k, v in
                             sorted(boot_robust.items(), key=lambda x: -x[1]))
                   or "(none ≥30%)")
            for parent, freq in boot_freqs.items():
                boot_rows.append({
                    "Cohort": cohort_label, "Zone": zone, "n": X.shape[0],
                    "parent": parent, "stability_freq": freq,
                    "n_boot": N_BOOT,
                })

    zs_df = pd.DataFrame(results_rows)
    zs_df.to_csv(TABLE_DIR / "zs_T01_zone_stratified_as_parents.csv", index=False)

    zs_boot = pd.DataFrame(boot_rows)
    zs_boot.to_csv(TABLE_DIR / "zs_T02_zone_stratified_bootstrap.csv", index=False)

    print("=" * 70)
    print(f"Saved: zs_T01_zone_stratified_as_parents.csv ({len(zs_df)} rows)")
    print(f"Saved: zs_T02_zone_stratified_bootstrap.csv ({len(zs_boot)} rows)")


    # =============================================================== FIGURES
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})

    # F01: heatmap of parent presence at alpha=0.01 across (cohort, zone)
    print("\nFigure F01: zone × parent heatmap (alpha=0.01)")

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    for ax, cohort_label, color_map in [
        (axes[0], "TierB_seasonal", "Blues"),
        (axes[1], "TierC_decadal", "Reds"),
    ]:
        sub = zs_df[(zs_df["Cohort"] == cohort_label) & (zs_df["alpha"] == 0.01)]
        pivot_data = pd.DataFrame(0.0, index=ZONE_ORDER,
                                  columns=[v for v in VARS if v != TARGET])
        for _, r in sub.iterrows():
            pivot_data.loc[r["Zone"], r["parent"]] = abs(r["partial_corr"])
        # drop zones with no data
        pivot_data = pivot_data.loc[(pivot_data.sum(axis=1) > 0) | True]
        nz = (pivot_data.values != 0)
        im = ax.imshow(pivot_data.values, aspect="auto", cmap=color_map,
                       vmin=0, vmax=max(0.4, pivot_data.values.max()))
        ax.set_xticks(range(len(pivot_data.columns)))
        ax.set_xticklabels(pivot_data.columns, fontsize=8)
        ax.set_yticks(range(len(pivot_data.index)))
        ax.set_yticklabels([z.replace("_", "\n") for z in pivot_data.index],
                           fontsize=8)
        for i in range(pivot_data.shape[0]):
            for j in range(pivot_data.shape[1]):
                v = pivot_data.values[i, j]
                if v > 0:
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                            color="white" if v > 0.2 else "black", fontsize=7)
        ax.set_title(f"{cohort_label.replace('_', ' ')}: |partial r| of Δ-As parents",
                     fontweight="bold")
        plt.colorbar(im, ax=ax, fraction=0.04)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "zs_F01_zone_as_parents_heatmap.png")
    plt.close()


    # F02: bootstrap stability heatmap
    print("Figure F02: bootstrap stability heatmap by zone")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    for ax, cohort_label, color_map in [
        (axes[0], "TierB_seasonal", "Blues"),
        (axes[1], "TierC_decadal", "Reds"),
    ]:
        sub = zs_boot[zs_boot["Cohort"] == cohort_label]
        pivot_data = (sub.pivot_table(index="Zone", columns="parent",
                                      values="stability_freq", fill_value=0.0)
                      .reindex(index=[z for z in ZONE_ORDER
                                       if z in sub["Zone"].unique()])
                      .reindex(columns=[v for v in VARS if v != TARGET])
                      .fillna(0))
        im = ax.imshow(pivot_data.values, aspect="auto", cmap=color_map,
                       vmin=0, vmax=1)
        ax.set_xticks(range(len(pivot_data.columns)))
        ax.set_xticklabels(pivot_data.columns, fontsize=8)
        ax.set_yticks(range(len(pivot_data.index)))
        ax.set_yticklabels([z.replace("_", "\n") for z in pivot_data.index],
                           fontsize=8)
        for i in range(pivot_data.shape[0]):
            for j in range(pivot_data.shape[1]):
                v = pivot_data.values[i, j]
                if v >= 0.3:
                    ax.text(j, i, f"{v:.0%}", ha="center", va="center",
                            color="white" if v > 0.5 else "black", fontsize=7)
        ax.set_title(f"{cohort_label.replace('_', ' ')}: bootstrap stability of "
                     f"Δ-As parents",
                     fontweight="bold")
        plt.colorbar(im, ax=ax, fraction=0.04)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "zs_F02_zone_bootstrap_heatmap.png")
    plt.close()

    print("=" * 70)
    print(f"Tables saved to {TABLE_DIR}")
    print(f"Figures saved to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 07 [provenance] — Layer 1: PHREEQC saturation indices (P2) [needs phreeqpy; output shipped]
# source: scripts/07_phreeqc_speciation.py
# ----------------------------------------------------------------------------
def step_07():
    """
    Paper 4 / Step 4 — PHREEQC speciation extension to Tier B + Tier A 2012 baseline.

    Paper 3 already produced T10_phreeqc_speciation.csv covering Tier C
    (2,238 well-states, 13 mineral SIs).  We need:
      - Tier B (~1,732 well-states): wet 2020 + dry 2021 across 866 wells
      - Tier A 2012 baseline (~227 well-states): the 3-epoch spine

    Method
    ------
    PHREEQC v3 via phreeqpy IPhreeqc DLL, wateq4f.dat database.  Uses the
    same SOLUTION block construction as Paper 3's a9_phreeqc_speciation.py
    so SIs are directly comparable across cohorts.

    Mineral SIs computed (13 minerals; matches Paper 3):
      Fe(OH)3(a), Goethite, Calcite, Siderite, Vivianite, Rhodochrosite,
      Gypsum, Dolomite, Halite, Pyrolusite, Hydroxyapatite, Manganite,
      Aragonite

    Outputs (data/processed/)
      tier_B_phreeqc_si_long.parquet     one row per (well, epoch)
      tier_A_2012_phreeqc_si_long.parquet
      tier_C_phreeqc_si_long.parquet     reformatted reuse of Paper 3 file
      all_phreeqc_si_long.parquet        union for downstream use

    Outputs (output/tables/)
      ph_T01_phreeqc_summary.csv         per-tier per-epoch SI medians
      ph_T02_paired_si_changes.csv       Wilcoxon on ΔSI seasonal + decadal
      ph_T03_failed_speciations.csv      failure log

    Outputs (output/figures/)
      ph_F01_si_distributions_by_tier.png
      ph_F02_paired_si_changes.png
    """

    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy import stats

    from phreeqpy.iphreeqc.phreeqc_dll import IPhreeqc

    warnings.filterwarnings("ignore")

    np.random.seed(RANDOM_SEED)

    DB_PATH = str(PHREEQC_DATABASE)

    TARGET_MINERALS = [
        "Fe(OH)3(a)", "Goethite", "Calcite", "Siderite", "Vivianite",
        "Rhodochrosite", "Gypsum", "Dolomite", "Halite", "Pyrolusite",
        "Hydroxyapatite", "Manganite", "Aragonite",
    ]


    def build_solution_block(row, sol_num=1):
        """Build a PHREEQC SOLUTION block from a data row.  Mirrors Paper 3
        a9_phreeqc_speciation.py for cross-cohort comparability."""
        lines = [f"SOLUTION {sol_num}"]
        temp = row.get("Temperature", 25.0)
        if pd.isna(temp) or temp <= 0:
            temp = 25.0
        lines.append(f"    temp    {temp:.1f}")

        pH = row.get("pH")
        if pd.isna(pH):
            return None
        lines.append(f"    pH      {pH:.2f}")

        eh = row.get("Eh", np.nan)
        if pd.notna(eh):
            T_K = (temp or 25.0) + 273.15
            pe = (eh / 1000.0) / (2.303 * 8.314 * T_K / 96485.0)
            lines.append(f"    pe      {pe:.3f}")
        else:
            lines.append("    pe      4.0")
        lines.append("    redox   pe")
        lines.append("    units   mg/l")

        ion_map = {
            "Ca": ("Ca", 1.0, False),
            "Mg": ("Mg", 1.0, False),
            "Na": ("Na", 1.0, False),
            "K":  ("K", 1.0, False),
            "Cl": ("Cl", 1.0, True),
            "SO4": ("S(6)", 32.06 / 96.06, False),
            "HCO3": ("Alkalinity", 1.0, False),
            "Fe": ("Fe", 1.0, False),
            "Mn": ("Mn", 1.0, False),
            "NO3": ("N(5)", 14.01 / 62.00, False),
            "PO4": ("P", 30.97 / 94.97, False),
        }
        for col, (phreeqc_name, factor, charge_bal) in ion_map.items():
            val = row.get(col, np.nan)
            if pd.notna(val) and val > 0:
                conc = val * factor
                if phreeqc_name == "Alkalinity":
                    lines.append(f"    {phreeqc_name}    {conc:.3f} as HCO3")
                elif charge_bal:
                    lines.append(f"    {phreeqc_name}    {conc:.4f}    charge")
                else:
                    lines.append(f"    {phreeqc_name}    {conc:.4f}")

        as_val = row.get("As", np.nan)
        if pd.notna(as_val) and as_val > 0:
            lines.append(f"    As      {as_val / 1000.0:.6f}")
        return "\n".join(lines)


    def run_speciation(df, label="", id_col="ID_norm_p4", epoch_col="Epoch"):
        """Run PHREEQC speciation on every row.  Returns long-form df with
        {id_col, epoch_col, SI_<mineral>, CBE, ionic_strength}."""
        results = []
        failures = []
        n = len(df)
        print(f"\n  -- {label} ({n} states) --")

        for idx, (_, row) in enumerate(df.iterrows()):
            if idx > 0 and idx % 250 == 0:
                print(f"    {idx}/{n} processed ({len(failures)} failures so far)")
            try:
                phreeqc = IPhreeqc()
                phreeqc.load_database(DB_PATH)

                sol_block = build_solution_block(row, sol_num=1)
                if sol_block is None:
                    failures.append({"label": label, "id": row.get(id_col),
                                     "epoch": row.get(epoch_col),
                                     "reason": "missing pH"})
                    continue
                sel_lines = ["\nSELECTED_OUTPUT 1", "    -reset false",
                             "    -ionic_strength true",
                             "    -charge_balance true",
                             "    -percent_error true"]
                for mineral in TARGET_MINERALS:
                    sel_lines.append(f"    -saturation_indices {mineral}")
                sel_lines.append("END")

                full = sol_block + "\n".join(sel_lines)
                phreeqc.run_string(full)

                output = phreeqc.get_selected_output_array()
                if len(output) < 2:
                    failures.append({"label": label, "id": row.get(id_col),
                                     "epoch": row.get(epoch_col),
                                     "reason": "no SELECTED_OUTPUT"})
                    continue

                headers = output[0]
                values = output[1]
                si_dict = {id_col: row.get(id_col), epoch_col: row.get(epoch_col),
                           "Tier": label.split(" ")[0]}
                for h, v in zip(headers, values):
                    if v == -999.999 or v == -999:
                        v = np.nan
                    # Tigramite expects no spaces / parentheses in column names later
                    key = (h.replace("si_", "SI_")
                            .replace("mu", "ionic_strength")
                            .replace("pct_err", "CBE_pct_phreeqc")
                            .replace("charge_balance", "CB_meq"))
                    si_dict[key] = v
                results.append(si_dict)
            except Exception as e:
                failures.append({"label": label, "id": row.get(id_col),
                                 "epoch": row.get(epoch_col),
                                 "reason": str(e)[:120]})

        print(f"    DONE: {len(results)} success, {len(failures)} fail")
        return pd.DataFrame(results), pd.DataFrame(failures)


    # =================================================================== LOAD
    print("=" * 70)
    print("Loading cohort long files")
    print("=" * 70)

    A_long = pd.read_parquet(PROCESSED_DIR / "tier_A_three_epoch_long.parquet")
    B_long = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_long.parquet")
    C_long = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_long.parquet")

    print(f"  Tier A long: {A_long.shape}")
    print(f"  Tier B long: {B_long.shape}")
    print(f"  Tier C long: {C_long.shape}")

    # -------------------- TIER B SPECIATION
    print("=" * 70)
    print("Tier B (seasonal): PHREEQC speciation")
    print("=" * 70)
    B_si, B_fail = run_speciation(B_long, label="TierB", id_col="ID_norm_p4",
                                   epoch_col="Epoch")
    B_si.to_parquet(PROCESSED_DIR / "tier_B_phreeqc_si_long.parquet", index=False)
    print(f"  saved tier_B_phreeqc_si_long.parquet ({len(B_si)} rows)")

    # -------------------- TIER A 2012 BASELINE SPECIATION
    print("=" * 70)
    print("Tier A 2012 baseline: PHREEQC speciation")
    print("=" * 70)
    A_2012 = A_long[A_long["Epoch"] == "2012_2013"].copy()
    A_2012_si, A_2012_fail = run_speciation(A_2012, label="TierA",
                                             id_col="ID_norm_p4",
                                             epoch_col="Epoch")
    A_2012_si.to_parquet(PROCESSED_DIR / "tier_A_2012_phreeqc_si_long.parquet",
                          index=False)
    print(f"  saved tier_A_2012_phreeqc_si_long.parquet ({len(A_2012_si)} rows)")

    # -------------------- REUSE TIER C FROM PAPER 3
    print("=" * 70)
    print("Tier C: reusing Paper 3 T10_phreeqc_speciation.csv")
    print("=" * 70)
    p3 = pd.read_csv(PAPER3_TABLES / "T10_phreeqc_speciation.csv", low_memory=False)
    print(f"  Paper 3 file rows: {len(p3)}")
    # Keep only paired rows (pair_key non-null) and standardise column names
    p3 = p3.dropna(subset=["pair_key"]).copy()
    p3["ID_norm_p4"] = p3["pair_key"].str.split("_").str[0].str.upper().str.replace(r"[-/_ ]+", "", regex=True)
    p3["Epoch"] = p3["Period"].map({"2012-2013": "2012_2013",
                                      "2020-2021": "2021_dry"})
    p3["Tier"] = "C"
    # rename si_<mineral> -> SI_<mineral>
    rename = {c: c.replace("si_", "SI_") for c in p3.columns if c.startswith("si_")}
    p3 = p3.rename(columns=rename)
    keep = [c for c in p3.columns if c.startswith("SI_")] + \
           ["ID_norm_p4", "Epoch", "Tier", "pair_key", "pH", "Eh",
            "As", "Fe", "Mn", "PO4", "Depth"]
    p3 = p3[[c for c in keep if c in p3.columns]]
    p3.to_parquet(PROCESSED_DIR / "tier_C_phreeqc_si_long.parquet", index=False)
    print(f"  saved tier_C_phreeqc_si_long.parquet ({len(p3)} rows)")

    # -------------------- UNION
    print("=" * 70)
    print("Union long file (all_phreeqc_si_long)")
    print("=" * 70)
    union = pd.concat([B_si, A_2012_si, p3], ignore_index=True, sort=False)
    union.to_parquet(PROCESSED_DIR / "all_phreeqc_si_long.parquet", index=False)
    print(f"  saved all_phreeqc_si_long.parquet ({len(union)} rows)")

    # Failures log
    fails = pd.concat([B_fail, A_2012_fail], ignore_index=True)
    fails.to_csv(TABLE_DIR / "ph_T03_failed_speciations.csv", index=False)
    print(f"  saved ph_T03_failed_speciations.csv ({len(fails)} rows)")


    # ====================================================== SUMMARY TABLES
    print("=" * 70)
    print("Summary tables")
    print("=" * 70)

    si_cols = [c for c in union.columns if c.startswith("SI_")]
    rows = []
    for (tier, epoch), sub in union.groupby(["Tier", "Epoch"]):
        row = {"Tier": tier, "Epoch": epoch, "n": len(sub)}
        for c in si_cols:
            if c in sub.columns:
                v = sub[c].dropna()
                if len(v):
                    row[f"{c}_median"] = float(v.median())
                    row[f"{c}_q25"] = float(v.quantile(0.25))
                    row[f"{c}_q75"] = float(v.quantile(0.75))
        rows.append(row)
    summary = pd.DataFrame(rows)
    summary.to_csv(TABLE_DIR / "ph_T01_phreeqc_summary.csv", index=False)
    print(f"  saved ph_T01_phreeqc_summary.csv ({len(summary)} rows)")
    short = summary[["Tier", "Epoch", "n",
                      "SI_Fe(OH)3(a)_median", "SI_Calcite_median",
                      "SI_Siderite_median", "SI_Halite_median"]]
    print(short.to_string(index=False))


    # ============================================ PAIRED SI CHANGES
    print("=" * 70)
    print("Paired SI changes (Tier B seasonal, Tier C decadal)")
    print("=" * 70)

    def pair_wide(long, suffix_old, suffix_new, epoch_old, epoch_new, label):
        old = long[long["Epoch"] == epoch_old].set_index("ID_norm_p4")
        new = long[long["Epoch"] == epoch_new].set_index("ID_norm_p4")
        common = sorted(set(old.index) & set(new.index))
        rows = []
        for c in si_cols:
            if c not in old.columns or c not in new.columns:
                continue
            diff = (new.loc[common, c] - old.loc[common, c]).dropna().values
            if len(diff) < 10:
                continue
            try:
                W, p = stats.wilcoxon(diff, alternative="two-sided",
                                      zero_method="wilcox")
            except ValueError:
                W, p = 0.0, 1.0
            rows.append({"Cohort": label, "Mineral": c.replace("SI_", ""),
                         "n_pairs": len(diff),
                         "median_dSI": float(np.median(diff)),
                         "Wilcoxon_p": float(p),
                         "n_increase": int(np.sum(diff > 0)),
                         "n_decrease": int(np.sum(diff < 0))})
        return pd.DataFrame(rows)

    T_B = pair_wide(B_si, "wet", "dry", "2020_wet", "2021_dry", "TierB_seasonal")
    T_C = pair_wide(p3, "2012", "2021dry", "2012_2013", "2021_dry", "TierC_decadal")
    T02 = pd.concat([T_B, T_C], ignore_index=True)
    T02["sig"] = T02["Wilcoxon_p"].apply(lambda p: "***" if p < 0.001 else
                                         "**" if p < 0.01 else
                                         "*" if p < 0.05 else "")
    T02.to_csv(TABLE_DIR / "ph_T02_paired_si_changes.csv", index=False)
    print(T02.to_string(index=False))


    # ============================================== FIGURES
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})

    # F01: SI distributions side by side per tier
    print("\nFigure F01: SI distributions by tier")
    key = ["SI_Fe(OH)3(a)", "SI_Goethite", "SI_Calcite", "SI_Siderite",
           "SI_Vivianite", "SI_Rhodochrosite", "SI_Halite"]
    fig, axes = plt.subplots(2, 4, figsize=(13, 6))
    for ax, c in zip(axes.flat, key):
        if c not in union.columns:
            ax.axis("off"); continue
        for tier_label, color in [("B", "#3498db"), ("C", "#c0392b"),
                                    ("A", "#27ae60")]:
            sub = union[union["Tier"] == tier_label]
            v = sub[c].dropna().values
            if len(v):
                ax.hist(v, bins=40, density=True, alpha=0.4,
                        label=f"Tier {tier_label} (n={len(v)})", color=color,
                        edgecolor="white", linewidth=0.3)
        ax.axvline(0, color="black", lw=0.6, ls="--")
        ax.set_xlabel(c.replace("SI_", "SI "))
        ax.set_title(c.replace("SI_", ""), fontweight="bold", fontsize=9)
        ax.legend(fontsize=7)
    for ax in axes.flat[len(key):]:
        ax.axis("off")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "ph_F01_si_distributions_by_tier.png")
    plt.close()


    # F02: paired ΔSI box plots
    print("Figure F02: paired ΔSI by cohort")
    key2 = ["Fe(OH)3(a)", "Goethite", "Calcite", "Siderite", "Rhodochrosite",
            "Hydroxyapatite", "Halite", "Vivianite"]
    fig, axes = plt.subplots(2, 4, figsize=(13, 6))
    for ax, mineral in zip(axes.flat, key2):
        seas = T_B[T_B["Mineral"] == mineral]
        deca = T_C[T_C["Mineral"] == mineral]
        medians = []
        labels = []
        if len(seas):
            medians.append(seas.iloc[0]["median_dSI"])
            labels.append(f"Seasonal\n(n={seas.iloc[0]['n_pairs']})")
        if len(deca):
            medians.append(deca.iloc[0]["median_dSI"])
            labels.append(f"Decadal\n(n={deca.iloc[0]['n_pairs']})")
        if not medians:
            ax.axis("off"); continue
        colors = ["#3498db", "#c0392b"][:len(medians)]
        bars = ax.bar(labels, medians, color=colors, alpha=0.75, edgecolor="black")
        ax.axhline(0, color="black", lw=0.5)
        ax.set_title(mineral, fontweight="bold", fontsize=9)
        ax.set_ylabel("median ΔSI")
        for bar, m in zip(bars, medians):
            ax.text(bar.get_x() + bar.get_width() / 2, m,
                    f"{m:+.2f}", ha="center",
                    va="bottom" if m >= 0 else "top", fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "ph_F02_paired_si_changes.png")
    plt.close()

    print("=" * 70)
    print(f"Tables saved to {TABLE_DIR}")
    print(f"Figures saved to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 08 [withdrawn] — SI-augmented PCMCI (seasonal/decadal)
# source: scripts/08_pcmci_with_si.py
# ----------------------------------------------------------------------------
def step_08():
    """
    Paper 4 / Step 5d — PCMCI re-run with PHREEQC SI features added to the
    variable set.

    Question
    --------
    Do the PCMCI Δ-As parents change when we include the 13 mineral
    saturation indices alongside raw chemistry?  We expect:
      - Fe(OH)3(a) SI may emerge as a stronger Δ-As parent than raw Fe
        (it is the THERMODYNAMICALLY meaningful redox state, not just
         dissolved Fe concentration)
      - Hydroxyapatite SI may emerge as the cleanest decadal Δ-As parent
        in Z3 (carbonate-loading mechanism)
      - Halite SI should remain a non-parent of As (the salinity null,
        now also tested at the thermodynamic level)

    Method
    ------
    For each tier:
      1. Load wide chemistry deltas (script 01)
      2. Compute Δ-SI per well from the long-form PHREEQC outputs
      3. Run PCMCI on the combined feature vector (16 chemistry +
         up-to-13 SI deltas)
      4. Bootstrap stability for Δ-As parents
      5. Both pooled and zone-stratified

    Outputs (output/tables/)
      pi_T01_dsi_pooled_pcmci.csv               pooled Δ-As parents w/ SIs
      pi_T02_dsi_zone_stratified_pcmci.csv      per-zone Δ-As parents w/ SIs
      pi_T03_dsi_bootstrap_summary.csv          bootstrap stability w/ SIs

    Outputs (output/figures/)
      pi_F01_si_augmented_dag.png               headline figure: SI parents
                                                of Δ-As across cohorts
    """

    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt

    from tigramite.pcmci import PCMCI
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite import data_processing as pp

    warnings.filterwarnings("ignore")

    np.random.seed(RANDOM_SEED)

    CHEM = [
        "As", "Fe", "Mn", "PO4", "pH", "Eh",
        "Cl", "Na", "EC", "TDS",
        "HCO3", "SO4", "NO3",
        "Ca", "Mg", "K",
    ]
    SI_MINERALS = [
        "Fe(OH)3(a)", "Goethite", "Calcite", "Siderite", "Vivianite",
        "Rhodochrosite", "Gypsum", "Dolomite", "Halite", "Pyrolusite",
        "Hydroxyapatite", "Manganite", "Aragonite",
    ]
    ALPHA = 0.01
    N_BOOT = 100
    TARGET = "As"


    def safe_name(s):
        """Tigramite var names: replace ( ) and special chars."""
        return (s.replace("(", "_").replace(")", "")
                 .replace(".", "").replace("-", "_"))


    VARS_FULL = CHEM + [f"SI_{safe_name(m)}" for m in SI_MINERALS]
    TARGET_IDX = VARS_FULL.index(TARGET)


    # ---------------------------------------------------------------- LOADERS
    def load_si_wide(tier_letter):
        """Pivot long PHREEQC files into wide form with ΔSI per well."""
        path = PROCESSED_DIR / f"tier_{tier_letter}_phreeqc_si_long.parquet"
        if not path.exists():
            return None
        long = pd.read_parquet(path)
        si_cols = [c for c in long.columns if c.startswith("SI_")]
        rename = {c: f"SI_{safe_name(c.replace('SI_', ''))}" for c in si_cols}
        long = long.rename(columns=rename)
        si_cols = [rename[c] for c in si_cols]
        return long[["ID_norm_p4", "Epoch"] + si_cols]


    def build_combined_delta(chem_wide, si_long, suffix, epoch_old, epoch_new):
        """Join chemistry deltas (wide) with computed Δ-SI per well.
        Returns (X ndarray, var_names list, n)."""
        # Dedup the SI long file: median per (well, epoch) to handle re-samples
        si_cols_init = [c for c in si_long.columns if c.startswith("SI_")]
        si_long = (si_long.groupby(["ID_norm_p4", "Epoch"], as_index=False)
                   [si_cols_init].median())
        si_old = si_long[si_long["Epoch"] == epoch_old].set_index("ID_norm_p4")
        si_new = si_long[si_long["Epoch"] == epoch_new].set_index("ID_norm_p4")
        common = sorted(set(si_old.index) & set(si_new.index))
        si_cols = [c for c in si_old.columns if c.startswith("SI_")]
        dsi = pd.DataFrame(index=common)
        for c in si_cols:
            dsi[f"d{c}"] = si_new.loc[common, c] - si_old.loc[common, c]
        dsi = dsi.reset_index().rename(columns={"index": "ID_norm_p4"})

        chem = chem_wide.copy()
        if "ID_norm_p4" not in chem.columns:
            chem = chem.rename(columns={chem.columns[0]: "ID_norm_p4"})
        merged = chem.merge(dsi, on="ID_norm_p4", how="inner")

        cols = []
        for v in CHEM:
            c = f"d{v}_{suffix}"
            if c in merged.columns:
                cols.append((v, c))
        for m in SI_MINERALS:
            sn = safe_name(m)
            c = f"dSI_{sn}"
            if c in merged.columns:
                cols.append((f"SI_{sn}", c))
        var_names = [v for v, _ in cols]
        sub = merged[[c for _, c in cols]].dropna(axis=0, how="any")
        return sub.values, var_names, sub.index, merged


    def pcmci_as_parents(X, var_names, alpha, target=TARGET):
        if target not in var_names:
            return []
        idx = var_names.index(target)
        df = pp.DataFrame(X, var_names=var_names)
        pc = PCMCI(dataframe=df,
                   cond_ind_test=ParCorr(significance="analytic"),
                   verbosity=0)
        res = pc.run_pcmci(tau_min=0, tau_max=0, pc_alpha=alpha,
                           max_conds_dim=4)
        p_mat = res["p_matrix"][:, :, 0]
        val_mat = res["val_matrix"][:, :, 0]
        parents = []
        for i, name in enumerate(var_names):
            if i == idx:
                continue
            if p_mat[i, idx] < alpha:
                parents.append((name, float(val_mat[i, idx]),
                                float(p_mat[i, idx])))
        return parents


    def bootstrap_parents(X, var_names, n_boot, alpha):
        n = X.shape[0]
        counts = {v: 0 for v in var_names if v != TARGET}
        rng = np.random.default_rng(RANDOM_SEED)
        for _ in range(n_boot):
            idx = rng.integers(0, n, size=n)
            try:
                ps = pcmci_as_parents(X[idx], var_names, alpha)
            except Exception:
                continue
            for name, _, _ in ps:
                counts[name] += 1
        return {v: c / n_boot for v, c in counts.items()}


    # =================================================================== LOAD
    print("=" * 70)
    print("Loading wide cohorts + PHREEQC long files")
    print("=" * 70)
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")

    # Standardise B's seasonal delta column names so build_combined_delta works
    for c in list(B.columns):
        if c.endswith("_dry_minus_wet"):
            B.rename(columns={c: c.replace("_dry_minus_wet", "_seasonal")},
                     inplace=True)

    B_si_long = load_si_wide("B")
    C_si_long = load_si_wide("C")
    print(f"  Tier B SI long: {B_si_long.shape if B_si_long is not None else 'NONE'}")
    print(f"  Tier C SI long: {C_si_long.shape if C_si_long is not None else 'NONE'}")


    # =================================================================== POOLED PCMCI
    print("=" * 70)
    print("POOLED PCMCI on chemistry + SI deltas")
    print("=" * 70)

    Xb, varsb, idxb, mergedB = build_combined_delta(
        B, B_si_long, "seasonal", "2020_wet", "2021_dry")
    Xc, varsc, idxc, mergedC = build_combined_delta(
        C, C_si_long, "decadal", "2012_2013", "2021_dry")
    print(f"  seasonal X: {Xb.shape}  vars={len(varsb)}")
    print(f"  decadal  X: {Xc.shape}  vars={len(varsc)}")

    print("\n  -> seasonal pooled PCMCI...")
    seas_parents = pcmci_as_parents(Xb, varsb, ALPHA)
    print(f"     parents (alpha={ALPHA}): "
          f"{[(p[0], round(p[1],3)) for p in seas_parents]}")

    print("  -> decadal pooled PCMCI...")
    deca_parents = pcmci_as_parents(Xc, varsc, ALPHA)
    print(f"     parents (alpha={ALPHA}): "
          f"{[(p[0], round(p[1],3)) for p in deca_parents]}")

    print("  -> seasonal bootstrap...")
    seas_boot = bootstrap_parents(Xb, varsb, N_BOOT, ALPHA)
    print("  -> decadal bootstrap...")
    deca_boot = bootstrap_parents(Xc, varsc, N_BOOT, ALPHA)


    def parents_to_rows(parents, boots, cohort, n):
        rows = []
        boot_dict = boots
        for name, val, p in parents:
            rows.append({"Cohort": cohort, "n": n, "parent": name,
                         "partial_corr": val, "p_value": p,
                         "is_SI": name.startswith("SI_"),
                         "bootstrap_freq": boot_dict.get(name, np.nan)})
        return rows

    T01 = pd.DataFrame(
        parents_to_rows(seas_parents, seas_boot, "TierB_seasonal", Xb.shape[0]) +
        parents_to_rows(deca_parents, deca_boot, "TierC_decadal",  Xc.shape[0])
    ).sort_values(["Cohort", "p_value"]).reset_index(drop=True)
    T01.to_csv(TABLE_DIR / "pi_T01_dsi_pooled_pcmci.csv", index=False)
    print(f"\n  saved pi_T01_dsi_pooled_pcmci.csv ({len(T01)} rows)")
    print(T01.to_string(index=False))


    # =================================================================== ZONE-STRATIFIED
    print("=" * 70)
    print("ZONE-STRATIFIED PCMCI on chemistry + SI deltas")
    print("=" * 70)

    zs_rows = []
    boot_rows = []
    for cohort_label, wide, si_long, suffix, epoch_old, epoch_new in [
        ("TierB_seasonal", B, B_si_long, "seasonal", "2020_wet", "2021_dry"),
        ("TierC_decadal",  C, C_si_long, "decadal",  "2012_2013", "2021_dry"),
    ]:
        print(f"\n-- {cohort_label} --")
        if "Zone" not in wide.columns:
            wide = wide.copy()
            wide["Zone"] = "POOLED"
        for zone in ZONE_ORDER:
            zone_wide = wide[wide["Zone"] == zone]
            if len(zone_wide) < 30:
                continue
            Xz, vz, _, _ = build_combined_delta(zone_wide, si_long, suffix,
                                                 epoch_old, epoch_new)
            if Xz.shape[0] < 30:
                continue
            print(f"  {zone} (n={Xz.shape[0]}) ...")
            for alpha in [ALPHA]:
                parents = pcmci_as_parents(Xz, vz, alpha)
                for name, val, pv in parents:
                    zs_rows.append({"Cohort": cohort_label, "Zone": zone,
                                    "n": Xz.shape[0], "alpha": alpha,
                                    "parent": name, "partial_corr": val,
                                    "p_value": pv,
                                    "is_SI": name.startswith("SI_")})
                print(f"    alpha={alpha}: " +
                      ", ".join(f"{p[0]}({p[1]:+.2f})" for p in parents))

            boot = bootstrap_parents(Xz, vz, N_BOOT, ALPHA)
            for parent, freq in boot.items():
                boot_rows.append({"Cohort": cohort_label, "Zone": zone,
                                  "n": Xz.shape[0], "parent": parent,
                                  "stability_freq": freq, "n_boot": N_BOOT,
                                  "is_SI": parent.startswith("SI_")})

    T02 = pd.DataFrame(zs_rows).sort_values(["Cohort", "Zone", "p_value"]).reset_index(drop=True)
    T02.to_csv(TABLE_DIR / "pi_T02_dsi_zone_stratified_pcmci.csv", index=False)
    T03 = pd.DataFrame(boot_rows)
    T03.to_csv(TABLE_DIR / "pi_T03_dsi_bootstrap_summary.csv", index=False)
    print(f"\nsaved pi_T02_dsi_zone_stratified_pcmci.csv ({len(T02)} rows)")
    print(f"saved pi_T03_dsi_bootstrap_summary.csv ({len(T03)} rows)")
    print("\nZone-stratified Δ-As parents (alpha=0.01):")
    if len(T02):
        print(T02[["Cohort", "Zone", "n", "parent", "partial_corr", "p_value",
                    "is_SI"]].to_string(index=False))


    # =================================================================== FIGURE
    print("=" * 70)
    print("Figure: SI-augmented Δ-As parents heatmap")
    print("=" * 70)
    plt.rcParams.update({"font.family": "Arial", "font.size": 9,
                         "axes.titlesize": 10, "axes.labelsize": 9,
                         "savefig.dpi": 200, "savefig.bbox": "tight"})

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for ax, cohort_label, color_map in [
        (axes[0], "TierB_seasonal", "Blues"),
        (axes[1], "TierC_decadal", "Reds"),
    ]:
        sub = T03[T03["Cohort"] == cohort_label]
        if len(sub) == 0:
            ax.axis("off"); continue
        pivot = (sub.pivot_table(index="Zone", columns="parent",
                                 values="stability_freq", fill_value=0.0)
                 .reindex(index=[z for z in ZONE_ORDER
                                  if z in sub["Zone"].unique()]))
        # Sort columns: chemistry first, SI second, by max stability
        chem_cols = [c for c in pivot.columns if not c.startswith("SI_")]
        si_cols = [c for c in pivot.columns if c.startswith("SI_")]
        chem_cols = sorted(chem_cols, key=lambda c: -pivot[c].max())
        si_cols   = sorted(si_cols, key=lambda c: -pivot[c].max())
        pivot = pivot[chem_cols + si_cols]

        im = ax.imshow(pivot.values, aspect="auto", cmap=color_map,
                       vmin=0, vmax=1)
        ax.set_xticks(range(len(pivot.columns)))
        ax.set_xticklabels(pivot.columns, rotation=70, fontsize=8, ha="right")
        ax.set_yticks(range(len(pivot.index)))
        ax.set_yticklabels([z.replace("_", "\n") for z in pivot.index],
                           fontsize=8)
        for i in range(pivot.shape[0]):
            for j in range(pivot.shape[1]):
                v = pivot.values[i, j]
                if v >= 0.3:
                    ax.text(j, i, f"{v:.0%}", ha="center", va="center",
                            color="white" if v > 0.5 else "black", fontsize=7)
        if len(chem_cols):
            ax.axvline(len(chem_cols) - 0.5, color="black", lw=1.5,
                       linestyle="--")
        ax.set_title(f"{cohort_label.replace('_', ' ')}: Δ-As parents "
                     f"(chemistry | SI)", fontweight="bold")
        plt.colorbar(im, ax=ax, fraction=0.04, label="bootstrap stability")
    plt.tight_layout()
    plt.savefig(FIGURE_DIR / "pi_F01_si_augmented_dag.png")
    plt.close()

    print("=" * 70)
    print(f"Tables saved to {TABLE_DIR}")
    print(f"Figures saved to {FIGURE_DIR}")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 09 [provenance] — Unified well coordinates (input to GEE driver extraction)
# source: scripts/09_build_well_coords.py
# ----------------------------------------------------------------------------
def step_09():
    """
    Paper 4 / Step 6a — Build a unified per-well coordinate file across all
    three tiers, with stable well_id, lat, lon, zone, depth, and tier
    membership flags.

    This is the input to the GEE driver-extraction script (10_*).  GEE
    queries are batched once per unique well location, so we collapse
    duplicates here.

    Output (data/processed/)
      well_coordinates_unified.parquet     one row per unique (well, depth)

    Columns
      well_id          stable identifier (ID_norm_p4 + depth bin)
      ID_norm_p4       Paper 4 ID norm
      Latitude         WGS84
      Longitude        WGS84
      Depth            metres
      Depth_bin        Shallow/Medium/Deep
      Zone             Z1/Z2/Z3/Z4
      in_tier_A        bool
      in_tier_B        bool
      in_tier_C        bool
    """

    from pathlib import Path
    import sys

    import numpy as np
    import pandas as pd



    def load_long(name):
        return pd.read_parquet(PROCESSED_DIR / f"tier_{name}_long.parquet")


    print("=" * 70)
    print("Building unified well-coordinate table from Tier A/B/C long files")
    print("=" * 70)

    A = load_long("A_three_epoch")
    B = load_long("B_seasonal")
    C = load_long("C_decadal")

    def keep_meta(df, tier):
        cols = ["ID_norm_p4", "Latitude", "Longitude", "Depth"]
        if "Depth_bin" in df.columns:
            cols.append("Depth_bin")
        if "Zone" in df.columns:
            cols.append("Zone")
        sub = df[cols].drop_duplicates(subset=["ID_norm_p4"]).copy()
        sub[f"in_tier_{tier}"] = True
        return sub


    A_meta = keep_meta(A, "A")
    B_meta = keep_meta(B, "B")
    C_meta = keep_meta(C, "C")
    print(f"  Tier A unique wells: {len(A_meta)}")
    print(f"  Tier B unique wells: {len(B_meta)}")
    print(f"  Tier C unique wells: {len(C_meta)}")

    merged = (B_meta.merge(C_meta, on="ID_norm_p4", how="outer",
                           suffixes=("_B", "_C"))
                    .merge(A_meta, on="ID_norm_p4", how="outer"))

    # Coalesce duplicated columns (Tier B/C/A may differ slightly on Lat/Lon)
    def coalesce(*cols):
        out = pd.Series(np.nan, index=merged.index)
        for c in cols:
            if c in merged.columns:
                out = out.combine_first(merged[c])
        return out

    unified = pd.DataFrame({
        "ID_norm_p4": merged["ID_norm_p4"],
        "Latitude":   coalesce("Latitude_B", "Latitude_C", "Latitude"),
        "Longitude":  coalesce("Longitude_B", "Longitude_C", "Longitude"),
        "Depth":      coalesce("Depth_B", "Depth_C", "Depth"),
        "Depth_bin":  coalesce("Depth_bin_B", "Depth_bin_C", "Depth_bin"),
        "Zone":       coalesce("Zone_B", "Zone_C", "Zone"),
        "in_tier_A":  merged.get("in_tier_A", pd.Series(False, index=merged.index)).fillna(False),
        "in_tier_B":  merged.get("in_tier_B", pd.Series(False, index=merged.index)).fillna(False),
        "in_tier_C":  merged.get("in_tier_C", pd.Series(False, index=merged.index)).fillna(False),
    })
    unified["well_id"] = unified["ID_norm_p4"]
    unified = unified.dropna(subset=["Latitude", "Longitude"]).reset_index(drop=True)

    # Sanity-check coordinates are in Bangladesh roughly
    in_bbox = ((unified["Latitude"].between(20.5, 27)) &
               (unified["Longitude"].between(88, 93)))
    n_oob = (~in_bbox).sum()
    if n_oob:
        print(f"  WARNING: {n_oob} wells have coords outside Bangladesh bbox; dropping")
        unified = unified[in_bbox].reset_index(drop=True)

    print(f"\n  Unified rows: {len(unified)}")
    print(f"  Tier-A only:  {((unified['in_tier_A']) & (~unified['in_tier_B']) & (~unified['in_tier_C'])).sum()}")
    print(f"  Tier-B only:  {((~unified['in_tier_A']) & (unified['in_tier_B']) & (~unified['in_tier_C'])).sum()}")
    print(f"  Tier-C only:  {((~unified['in_tier_A']) & (~unified['in_tier_B']) & (unified['in_tier_C'])).sum()}")
    print(f"  In all three: {(unified['in_tier_A'] & unified['in_tier_B'] & unified['in_tier_C']).sum()}")
    print(f"  Zone counts:  {unified['Zone'].value_counts().to_dict()}")

    unified.to_parquet(PROCESSED_DIR / "well_coordinates_unified.parquet", index=False)
    print(f"\n  saved well_coordinates_unified.parquet ({len(unified)} rows)")
    print("Done.")


# ----------------------------------------------------------------------------
# Step 10 [provenance] — GEE driver extraction [needs Earth Engine acct; output shipped]
# source: scripts/10_extract_gee_drivers.py
# ----------------------------------------------------------------------------
def step_10():
    """
    Paper 4 / Step 6b — Extract per-well driver covariates from Google Earth
    Engine for the three sampling epochs (2012-13, 2020 wet, 2021 dry).

    Drivers extracted (server-side reduction at well points)
    --------------------------------------------------------
      1. MODIS MOD13A2 NDVI + EVI       1 km, 16-day, mean per epoch
      2. MODIS MCD12Q1 land-cover class annual, IGBP class at well lat/lon
      3. GRACE-FO TWS anomaly           ~50 km, monthly, mean per epoch
                                         (effectively zone-level)
      4. WorldPop population            100 m, annual, 2010 vs 2020
      5. ERA5-Land monthly              ~9 km, mean per epoch:
                                         temperature_2m,
                                         total_precipitation_sum,
                                         volumetric_soil_water_layer_1
      6. ESA WorldCover 2020            10 m, dominant class in 250 m buffer

    Outputs (data/processed/)
      drivers_gee_long.parquet         one row per (well, epoch, driver_var)
      drivers_gee_wide.parquet         one row per well; columns are
                                        {var}_{epoch} and  d{var}_{seasonal,decadal}

    Outputs (output/tables/)
      drv_T01_extraction_summary.csv   per-driver row counts and missingness
    """

    from pathlib import Path
    import sys
    import time
    import warnings

    import numpy as np
    import pandas as pd
    import ee

    warnings.filterwarnings("ignore")

    ee.Initialize(project="ee-arsenicbd")

    # ----------------------------------------------------- EPOCH WINDOWS
    # We average within each window to smooth seasonality / cloud noise.
    EPOCHS = {
        "2012_2013": ("2012-01-01", "2013-12-31"),
        "2020_wet":  ("2020-07-01", "2020-11-30"),  # post-monsoon
        "2021_dry":  ("2021-03-01", "2021-06-30"),  # pre-monsoon dry
    }

    CHUNK = 200  # max features per getInfo() call

    # ----------------------------------------------------- LOAD WELLS
    print("=" * 70)
    print("Loading unified well coordinates")
    print("=" * 70)
    wells = pd.read_parquet(PROCESSED_DIR / "well_coordinates_unified.parquet")
    print(f"  {len(wells)} wells")

    def to_fc(df):
        feats = []
        for _, r in df.iterrows():
            feats.append(ee.Feature(
                ee.Geometry.Point([float(r["Longitude"]), float(r["Latitude"])]),
                {"well_id": str(r["well_id"])},
            ))
        return ee.FeatureCollection(feats)


    def chunked_extract(df, image, scale, var_name, reducer=None):
        """Sample image at well points in chunks. Returns df with [well_id, var]."""
        if reducer is None:
            reducer = ee.Reducer.mean()
        rows = []
        for start in range(0, len(df), CHUNK):
            chunk = df.iloc[start:start + CHUNK]
            fc = to_fc(chunk)
            try:
                res = image.reduceRegions(
                    collection=fc,
                    reducer=reducer,
                    scale=scale,
                    tileScale=4,
                ).getInfo()
                for feat in res["features"]:
                    props = feat["properties"]
                    rows.append({"well_id": props["well_id"],
                                 var_name: props.get("mean", props.get("first"))})
            except Exception as e:
                print(f"      chunk {start}-{start+CHUNK}: ERROR {str(e)[:120]}")
                time.sleep(2)
        return pd.DataFrame(rows)


    # =================================================================== MODIS NDVI/EVI
    print("=" * 70)
    print("Driver 1/6: MODIS NDVI + EVI (MOD13A2, 1 km, 16-day)")
    print("=" * 70)
    modis_ndvi = ee.ImageCollection("MODIS/061/MOD13A2")
    ndvi_rows = []
    evi_rows = []
    for epoch, (start, end) in EPOCHS.items():
        print(f"  {epoch}: {start} → {end}")
        ic = modis_ndvi.filterDate(start, end)
        n = ic.size().getInfo()
        if n == 0:
            print(f"     no images in window")
            continue
        print(f"     {n} images, computing temporal mean...")
        ndvi_img = ic.select("NDVI").mean().multiply(0.0001)  # MODIS scale
        evi_img  = ic.select("EVI").mean().multiply(0.0001)

        ndvi_df = chunked_extract(wells, ndvi_img, 1000, f"NDVI_{epoch}")
        evi_df  = chunked_extract(wells, evi_img,  1000, f"EVI_{epoch}")
        ndvi_rows.append(ndvi_df)
        evi_rows.append(evi_df)
        print(f"     extracted NDVI rows: {len(ndvi_df)},  EVI rows: {len(evi_df)}")

    ndvi_wide = ndvi_rows[0]
    for d in ndvi_rows[1:]:
        ndvi_wide = ndvi_wide.merge(d, on="well_id", how="outer")
    evi_wide = evi_rows[0]
    for d in evi_rows[1:]:
        evi_wide = evi_wide.merge(d, on="well_id", how="outer")
    print(f"  NDVI wide: {ndvi_wide.shape}; EVI wide: {evi_wide.shape}")


    # =================================================================== MODIS LAND COVER
    print("=" * 70)
    print("Driver 2/6: MODIS land cover annual (MCD12Q1, IGBP class)")
    print("=" * 70)
    mcd12 = ee.ImageCollection("MODIS/061/MCD12Q1").select("LC_Type1")
    lc_rows = []
    for year, label in [(2012, "lc_2012"), (2020, "lc_2020"), (2021, "lc_2021")]:
        print(f"  year {year}")
        lc_img = mcd12.filterDate(f"{year}-01-01", f"{year}-12-31").first()
        if lc_img is None:
            print(f"    no image")
            continue
        df = chunked_extract(wells, lc_img.rename("lc"), 500, label,
                             reducer=ee.Reducer.first())
        df = df.rename(columns={"lc": label})
        lc_rows.append(df)
    lc_wide = lc_rows[0]
    for d in lc_rows[1:]:
        lc_wide = lc_wide.merge(d, on="well_id", how="outer")
    print(f"  Land-cover wide: {lc_wide.shape}")


    # =================================================================== GRACE-FO TWS
    print("=" * 70)
    print("Driver 3/6: GRACE-FO TWS anomaly (mascon land, monthly)")
    print("=" * 70)
    grace = ee.ImageCollection("NASA/GRACE/MASS_GRIDS_V04/MASCON")
    grace_rows = []
    for epoch, (start, end) in EPOCHS.items():
        print(f"  {epoch}: {start} → {end}")
        ic = grace.filterDate(start, end)
        n = ic.size().getInfo()
        if n == 0:
            # GRACE has a gap mid-2017 to mid-2018; warn and continue
            print(f"     no GRACE images in window — skipping")
            continue
        img = ic.select("lwe_thickness").mean()  # cm equivalent water height
        df = chunked_extract(wells, img, 50000, f"GRACE_TWS_{epoch}")
        grace_rows.append(df)
        print(f"     extracted {len(df)} rows")

    if grace_rows:
        grace_wide = grace_rows[0]
        for d in grace_rows[1:]:
            grace_wide = grace_wide.merge(d, on="well_id", how="outer")
    else:
        grace_wide = pd.DataFrame({"well_id": wells["well_id"]})
    print(f"  GRACE wide: {grace_wide.shape}")


    # =================================================================== WORLDPOP
    print("=" * 70)
    print("Driver 4/6: WorldPop population (100 m, annual)")
    print("=" * 70)
    wp = ee.ImageCollection("WorldPop/GP/100m/pop").filter(
        ee.Filter.eq("country", "BGD"))
    wp_rows = []
    for year, label in [(2010, "pop_2010"), (2020, "pop_2020")]:
        print(f"  year {year}")
        img = wp.filter(ee.Filter.eq("year", year)).first()
        if img is None:
            print(f"    no image")
            continue
        df = chunked_extract(wells, img.rename("pop"), 100, label,
                             reducer=ee.Reducer.mean())
        df = df.rename(columns={"pop": label})
        wp_rows.append(df)
    wp_wide = wp_rows[0]
    for d in wp_rows[1:]:
        wp_wide = wp_wide.merge(d, on="well_id", how="outer")
    print(f"  WorldPop wide: {wp_wide.shape}")


    # =================================================================== ERA5-LAND
    print("=" * 70)
    print("Driver 5/6: ERA5-Land monthly (temperature, precip, soil moisture)")
    print("=" * 70)
    era = ee.ImageCollection("ECMWF/ERA5_LAND/MONTHLY_AGGR")
    era_vars = {
        "temp_C":   ("temperature_2m",                  -273.15, 1.0),  # K -> C
        "tp_mm":    ("total_precipitation_sum",          0.0,    1000.0),  # m -> mm
        "swvl1":    ("volumetric_soil_water_layer_1",    0.0,    1.0),
    }
    era_rows = []
    for epoch, (start, end) in EPOCHS.items():
        print(f"  {epoch}: {start} → {end}")
        ic = era.filterDate(start, end)
        n = ic.size().getInfo()
        print(f"     {n} months in window")
        for var_label, (band, offset, factor) in era_vars.items():
            img = ic.select(band).mean().add(offset).multiply(factor)
            df = chunked_extract(wells, img, 11132, f"{var_label}_{epoch}")
            era_rows.append(df)
            print(f"     {var_label}: {len(df)} rows")

    era_wide = era_rows[0]
    for d in era_rows[1:]:
        era_wide = era_wide.merge(d, on="well_id", how="outer")
    print(f"  ERA5 wide: {era_wide.shape}")


    # =================================================================== ESA WORLDCOVER 2020
    print("=" * 70)
    print("Driver 6/6: ESA WorldCover 2020 (10 m, fine-grained land cover)")
    print("=" * 70)
    wc = ee.Image("ESA/WorldCover/v100/2020").select("Map")
    wc_df = chunked_extract(wells, wc.rename("wc_2020"), 10, "wc_2020",
                             reducer=ee.Reducer.mode())
    wc_df = wc_df.rename(columns={"wc_2020": "wc_2020"})
    print(f"  WorldCover wide: {wc_df.shape}")


    # ============================================ ASSEMBLE
    print("=" * 70)
    print("Assembling driver wide table + computing deltas")
    print("=" * 70)
    out = wells[["well_id", "Latitude", "Longitude", "Zone", "Depth_bin",
                 "in_tier_A", "in_tier_B", "in_tier_C"]].copy()
    for df in [ndvi_wide, evi_wide, lc_wide, grace_wide, wp_wide, era_wide, wc_df]:
        out = out.merge(df, on="well_id", how="left")

    # Compute seasonal and decadal deltas where epoch pairs exist
    for var in ["NDVI", "EVI", "GRACE_TWS", "temp_C", "tp_mm", "swvl1"]:
        cw = f"{var}_2020_wet"
        cd = f"{var}_2021_dry"
        co = f"{var}_2012_2013"
        if cw in out.columns and cd in out.columns:
            out[f"d{var}_seasonal"] = out[cd] - out[cw]
        if co in out.columns and cd in out.columns:
            out[f"d{var}_decadal"] = out[cd] - out[co]

    if "pop_2010" in out.columns and "pop_2020" in out.columns:
        out["dpop_decadal"] = out["pop_2020"] - out["pop_2010"]

    # Land-cover change flag: changed between 2012 and 2021 (binary)
    if "lc_2012" in out.columns and "lc_2021" in out.columns:
        out["lc_changed_2012_2021"] = (out["lc_2012"].notna() & out["lc_2021"].notna()
                                        & (out["lc_2012"] != out["lc_2021"])).astype(int)

    # ----------------------------------------------- SAVE
    out.to_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet", index=False)
    print(f"  saved drivers_gee_wide.parquet ({out.shape[0]} rows, {out.shape[1]} cols)")

    # Long form for downstream PCMCI / MAGNET
    long_rows = []
    driver_vars = ["NDVI", "EVI", "GRACE_TWS", "temp_C", "tp_mm", "swvl1"]
    for epoch in EPOCHS:
        for v in driver_vars:
            col = f"{v}_{epoch}"
            if col in out.columns:
                for _, r in out[["well_id", col]].dropna().iterrows():
                    long_rows.append({"well_id": r["well_id"], "Epoch": epoch,
                                      "variable": v, "value": float(r[col])})
    long_df = pd.DataFrame(long_rows)
    long_df.to_parquet(PROCESSED_DIR / "drivers_gee_long.parquet", index=False)
    print(f"  saved drivers_gee_long.parquet ({len(long_df)} rows)")


    # ----------------------------------------------- SUMMARY
    summary = []
    for c in out.columns:
        if c in {"well_id", "Latitude", "Longitude", "Zone", "Depth_bin",
                  "in_tier_A", "in_tier_B", "in_tier_C"}:
            continue
        n_total = len(out)
        n_have = out[c].notna().sum()
        summary.append({"variable": c, "n_with_value": int(n_have),
                        "n_missing": int(n_total - n_have),
                        "median": float(out[c].median()) if pd.api.types.is_numeric_dtype(out[c]) else None})
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(TABLE_DIR / "drv_T01_extraction_summary.csv", index=False)
    print(f"\n  saved drv_T01_extraction_summary.csv")
    print(summary_df.to_string(index=False))
    print("=" * 70)
    print("Done.")


# ----------------------------------------------------------------------------
# Step 11 [provenance] — Seasonal-baseline correction of GEE drivers [runs on the raw .bak]
# source: scripts/11_fix_matched_baseline.py
# ----------------------------------------------------------------------------
def step_11():
    """
    Paper 4 / Step 6c — Fix two issues in the GEE driver extraction:

    (1) Decadal Δ for seasonally-varying drivers (temp, precip, soil moisture,
        GRACE TWS) was computed against a 2-year (2012-13) annual mean,
        while the 2021 endpoint is dry-season-only.  This mixes climatology
        with trend and inflates the apparent decadal change (eg ΔT=+3.1°C).
        We re-extract a SEASONALLY-MATCHED baseline window:
            2012_dry_window:  2012-03-01 → 2012-06-30  (matches 2021 dry sampling)
        and recompute Δ-decadal as 2021_dry − 2012_dry for these drivers.
        The original 2-year annual baseline is kept under the
        `*_2012_2013_annual` suffix for reference.

    (2) ESA WorldCover 2020 extraction returned all NaN because the
        reducer output property is named "mode" (not "mean" or "first")
        and the original chunked_extract didn't generalise. We use a
        generalised output-key handler here.

    Outputs (data/processed/, overwriting wide table)
      drivers_gee_wide.parquet     same path as script 10, with corrected
                                     decadal Δ columns and a fresh wc_2020

    Outputs (output/tables/)
      drv_T02_baseline_correction.csv   before/after decadal Δ medians
    """

    from pathlib import Path
    import sys
    import time
    import warnings

    import numpy as np
    import pandas as pd
    import ee

    warnings.filterwarnings("ignore")

    ee.Initialize(project="ee-arsenicbd")

    CHUNK = 200
    DRY_2012 = ("2012-03-01", "2012-06-30")  # matches 2021 dry sampling

    # ----------------------------------------------------- LOAD
    print("=" * 70)
    print("Loading existing driver wide table + well coordinates")
    print("=" * 70)
    drv = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide_raw.parquet")
    wells = pd.read_parquet(PROCESSED_DIR / "well_coordinates_unified.parquet")
    print(f"  drivers_gee_wide.parquet shape: {drv.shape}")
    print(f"  wells: {len(wells)}")


    def to_fc(df):
        return ee.FeatureCollection([
            ee.Feature(ee.Geometry.Point([float(r["Longitude"]),
                                          float(r["Latitude"])]),
                       {"well_id": str(r["well_id"])})
            for _, r in df.iterrows()
        ])


    def chunked_extract(df, image, scale, var_name, reducer=None):
        """Generalised: pulls whatever non-'well_id' property the reducer wrote."""
        if reducer is None:
            reducer = ee.Reducer.mean()
        rows = []
        for start in range(0, len(df), CHUNK):
            chunk = df.iloc[start:start + CHUNK]
            fc = to_fc(chunk)
            try:
                res = image.reduceRegions(
                    collection=fc, reducer=reducer, scale=scale, tileScale=4,
                ).getInfo()
                for feat in res["features"]:
                    props = feat["properties"]
                    val = None
                    for k, v in props.items():
                        if k != "well_id":
                            val = v; break
                    rows.append({"well_id": props["well_id"], var_name: val})
            except Exception as e:
                print(f"      chunk {start}-{start+CHUNK}: ERROR {str(e)[:120]}")
                time.sleep(2)
        return pd.DataFrame(rows)


    # ============================================ MATCHED BASELINE: 2012_dry
    print("=" * 70)
    print(f"Re-extracting 2012 dry-season baseline ({DRY_2012[0]} → {DRY_2012[1]})")
    print("for ERA5 (temp_C, tp_mm, swvl1) and GRACE-FO TWS")
    print("=" * 70)

    # ERA5
    era = ee.ImageCollection("ECMWF/ERA5_LAND/MONTHLY_AGGR")
    era_vars = {
        "temp_C":   ("temperature_2m",                  -273.15, 1.0),
        "tp_mm":    ("total_precipitation_sum",          0.0,    1000.0),
        "swvl1":    ("volumetric_soil_water_layer_1",    0.0,    1.0),
    }
    ic = era.filterDate(*DRY_2012)
    print(f"  ERA5 months in 2012-dry window: {ic.size().getInfo()}")
    new_era_dfs = []
    for var_label, (band, offset, factor) in era_vars.items():
        img = ic.select(band).mean().add(offset).multiply(factor)
        df = chunked_extract(wells, img, 11132, f"{var_label}_2012_dry")
        new_era_dfs.append(df)
        print(f"    {var_label}: {len(df)} rows")

    era_2012_dry = new_era_dfs[0]
    for d in new_era_dfs[1:]:
        era_2012_dry = era_2012_dry.merge(d, on="well_id", how="outer")

    # GRACE
    grace = ee.ImageCollection("NASA/GRACE/MASS_GRIDS_V04/MASCON")
    ic_g = grace.filterDate(*DRY_2012)
    n_g = ic_g.size().getInfo()
    print(f"  GRACE images in 2012-dry window: {n_g}")
    if n_g > 0:
        img_g = ic_g.select("lwe_thickness").mean()
        grace_2012_dry = chunked_extract(wells, img_g, 50000, "GRACE_TWS_2012_dry")
    else:
        grace_2012_dry = pd.DataFrame({"well_id": wells["well_id"],
                                        "GRACE_TWS_2012_dry": np.nan})

    # ============================================ FIX WORLDCOVER 2020
    print("=" * 70)
    print("Re-extracting ESA WorldCover 2020 (fix reducer output handling)")
    print("=" * 70)
    wc = ee.Image("ESA/WorldCover/v100/2020").select("Map")
    wc_df = chunked_extract(wells, wc, 10, "wc_2020", reducer=ee.Reducer.mode())
    print(f"  WorldCover rows: {len(wc_df)}, "
          f"non-null: {wc_df['wc_2020'].notna().sum()}")
    print(f"  WorldCover class distribution: "
          f"{wc_df['wc_2020'].value_counts(dropna=False).head(8).to_dict()}")


    # ============================================ MERGE INTO WIDE TABLE
    print("=" * 70)
    print("Updating drivers_gee_wide.parquet")
    print("=" * 70)

    # Save before/after deltas for the correction summary
    before_decadal = {}
    for v in ["temp_C", "tp_mm", "swvl1", "GRACE_TWS"]:
        col = f"d{v}_decadal"
        if col in drv.columns:
            before_decadal[v] = float(drv[col].median())

    # Drop wc_2020 (it was all-NaN), drop the seasonally-mixed decadal cols
    to_drop = ["wc_2020"]
    for v in ["temp_C", "tp_mm", "swvl1", "GRACE_TWS"]:
        if f"d{v}_decadal" in drv.columns:
            # Rename the old (annual-baseline) column to *_annual_baseline for transparency
            drv = drv.rename(columns={f"d{v}_decadal":
                                       f"d{v}_decadal_annual_baseline"})

    drv = drv.drop(columns=[c for c in to_drop if c in drv.columns])

    # Merge new 2012_dry columns
    drv = drv.merge(era_2012_dry, on="well_id", how="left")
    drv = drv.merge(grace_2012_dry, on="well_id", how="left")
    drv = drv.merge(wc_df, on="well_id", how="left")

    # Compute corrected decadal Δ = 2021_dry − 2012_dry
    after_decadal = {}
    for v in ["temp_C", "tp_mm", "swvl1", "GRACE_TWS"]:
        new = drv.get(f"{v}_2021_dry")
        old = drv.get(f"{v}_2012_dry")
        if new is not None and old is not None:
            drv[f"d{v}_decadal"] = new - old
            after_decadal[v] = float(drv[f"d{v}_decadal"].median())

    drv.to_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet", index=False)
    print(f"  saved drivers_gee_wide.parquet ({drv.shape[0]} rows, "
          f"{drv.shape[1]} cols)")


    # ============================================ SUMMARY
    rows = []
    for v in ["temp_C", "tp_mm", "swvl1", "GRACE_TWS"]:
        rows.append({
            "variable": v,
            "before_dDecadal_median (vs 2012-13 annual)": before_decadal.get(v),
            "after_dDecadal_median (vs 2012 dry)": after_decadal.get(v),
            "interpretation": "lower magnitude expected — annual vs dry-only is apples-to-oranges",
        })
    summary = pd.DataFrame(rows)
    summary.to_csv(TABLE_DIR / "drv_T02_baseline_correction.csv", index=False)
    print("\nSeasonally-matched baseline correction summary:")
    print(summary.to_string(index=False))
    print("=" * 70)
    print("Done.")


# ----------------------------------------------------------------------------
# Step 12 [active] — M7 regression baselines (Kriging/RF/XGB/MLP) — context only
# source: scripts/12_baselines.py
# ----------------------------------------------------------------------------
def step_12():
    """
    Paper 4 / Step 7 — Baseline models for Δ-As / Δ-Fe / Δ-PO4.

    Cohorts and targets:
        Tier B seasonal (n=866 wells, 4 zones):
            dAs_dry_minus_wet, dFe_dry_minus_wet, dPO4_dry_minus_wet
        Tier C decadal   (n=212 well-depth pairs, 3 coastal zones):
            dAs_decadal,        dFe_decadal,        dPO4_decadal

    Baselines:
        Mean  — predict the train-fold mean (sanity floor)
        OK    — Ordinary Kriging on (lat, lon) only (spatial-only baseline)
        RF    — RandomForestRegressor on full covariate set
        XGB   — XGBRegressor on full covariate set
        MLP   — MLPRegressor on imputed + standardised covariate set

    Covariates (RF / XGB / MLP):
        Static       Latitude, Longitude, Depth, Zone (one-hot)
        Geochem      16 baseline-epoch values
                     (Tier B = *_wet ; Tier C = *_2012)
        Drivers (Δ)  Tier B seasonal: dNDVI, dEVI, dGRACE_TWS, dtemp_C, dtp_mm,
                                      dswvl1                       (6)
                     Tier C decadal:  dNDVI, dEVI, dGRACE_TWS, dtemp_C, dtp_mm,
                                      dswvl1, dpop, lc_changed_2012_2021 (8)

    CV: leave-one-zone-out
        Tier B: 4 folds (Z1, Z2, Z3, Z4)
        Tier C: 3 folds (Z1, Z2, Z3)

    Outputs:
        output/tables/bl_T01_baseline_metrics.csv
        output/tables/bl_T02_baseline_summary.csv
        output/tables/bl_T03_feature_importance.csv
        output/figures/bl_F01_metric_comparison.png
        output/figures/bl_F02_pred_vs_obs_best.png
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy.stats import spearmanr
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    from xgboost import XGBRegressor
    from pykrige.ok import OrdinaryKriging

    warnings.filterwarnings("ignore")

    rng = np.random.default_rng(RANDOM_SEED)

    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading cohorts + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    tier_c = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    DRV_DECADAL  = ["dNDVI_decadal", "dEVI_decadal", "dGRACE_TWS_decadal",
                    "dtemp_C_decadal", "dtp_mm_decadal", "dswvl1_decadal",
                    "dpop_decadal", "lc_changed_2012_2021"]

    ZONE_ORDER_B = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                    "Z3_Chittagong_Coastal", "Z4_Inland"]
    ZONE_ORDER_C = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                    "Z3_Chittagong_Coastal"]

    TARGETS_B = {"dAs": "dAs_dry_minus_wet",
                 "dFe": "dFe_dry_minus_wet",
                 "dPO4": "dPO4_dry_minus_wet"}
    TARGETS_C = {"dAs": "dAs_decadal",
                 "dFe": "dFe_decadal",
                 "dPO4": "dPO4_decadal"}

    GEOCHEM_B = [f"{p}_wet" for p in GEOCHEM_PARAMS]
    GEOCHEM_C = [f"{p}_2012" for p in GEOCHEM_PARAMS]


    def build_cohort(tier_df: pd.DataFrame,
                     geochem_cols: list,
                     driver_cols: list,
                     targets: dict,
                     zone_order: list) -> tuple[pd.DataFrame, list[str]]:
        """Merge cohort with driver Δs, keep only joinable rows + valid zones."""
        df = tier_df.merge(
            drv[["well_id"] + driver_cols],
            left_on="ID_norm_p4", right_on="well_id", how="inner",
        )
        df = df[df["Zone"].isin(zone_order)].copy()
        # Drop any row missing all targets
        df = df.dropna(subset=list(targets.values()), how="all")
        # Numeric depth (use Depth column; fall back to bin midpoint)
        df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
        # One-hot zone
        for z in zone_order:
            df[f"is_{z}"] = (df["Zone"] == z).astype(int)
        feat_cols = (
            ["Latitude", "Longitude", "Depth_m"]
            + [f"is_{z}" for z in zone_order]
            + geochem_cols
            + driver_cols
        )
        return df, feat_cols


    print("\n--- Tier B (seasonal) ---")
    b_df, b_feat = build_cohort(tier_b, GEOCHEM_B, DRV_SEASONAL,
                                 TARGETS_B, ZONE_ORDER_B)
    print(f"rows: {len(b_df)}  features: {len(b_feat)}")
    print("zones:", b_df["Zone"].value_counts().to_dict())

    print("\n--- Tier C (decadal) ---")
    c_df, c_feat = build_cohort(tier_c, GEOCHEM_C, DRV_DECADAL,
                                 TARGETS_C, ZONE_ORDER_C)
    print(f"rows: {len(c_df)}  features: {len(c_feat)}")
    print("zones:", c_df["Zone"].value_counts().to_dict())


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        sign_acc = float(np.mean(np.sign(y_pred) == np.sign(y_true)))
        rho = (spearmanr(y_true, y_pred).statistic
               if len(np.unique(y_pred)) > 1 else np.nan)
        return {"mae": mae, "rmse": rmse, "r2": r2,
                "sign_acc": sign_acc, "spearman_rho": float(rho)}


    # ----------------------------------------------------------------- MODELS
    def predict_mean(X_tr, y_tr, X_te, **_kw):
        return np.full(len(X_te), float(np.mean(y_tr)))


    def predict_ok(X_tr, y_tr, X_te, lon_idx, lat_idx, **_kw):
        """Ordinary Kriging on lat/lon only. X_tr/X_te must contain Lon, Lat."""
        lon_tr = np.asarray(X_tr[:, lon_idx], dtype=float)
        lat_tr = np.asarray(X_tr[:, lat_idx], dtype=float)
        lon_te = np.asarray(X_te[:, lon_idx], dtype=float)
        lat_te = np.asarray(X_te[:, lat_idx], dtype=float)
        # Drop any train points with NaN target (should already be clean)
        ok_mask = np.isfinite(y_tr) & np.isfinite(lon_tr) & np.isfinite(lat_tr)
        try:
            ok = OrdinaryKriging(
                lon_tr[ok_mask], lat_tr[ok_mask], y_tr[ok_mask],
                variogram_model="exponential",
                verbose=False, enable_plotting=False,
                pseudo_inv=True,
            )
            z, _ = ok.execute("points", lon_te, lat_te)
            z = np.asarray(z, dtype=float)
            # Fall back to train mean for any non-finite kriged values
            z = np.where(np.isfinite(z), z, float(np.mean(y_tr)))
        except Exception as e:
            print(f"      OK fallback (train mean) — {type(e).__name__}: {str(e)[:80]}")
            z = np.full(len(X_te), float(np.mean(y_tr)))
        return z


    def predict_rf(X_tr, y_tr, X_te, **_kw):
        # RF tolerates NaN via surrogate split? sklearn 1.4+ supports HistGradientBoosting
        # for NaN; RF doesn't. Median-impute the inputs.
        imp = SimpleImputer(strategy="median").fit(X_tr)
        Xtr = imp.transform(X_tr)
        Xte = imp.transform(X_te)
        m = RandomForestRegressor(
            n_estimators=500, max_features="sqrt",
            min_samples_leaf=5, n_jobs=-1, random_state=RANDOM_SEED,
        )
        m.fit(Xtr, y_tr)
        return m.predict(Xte), m


    def predict_xgb(X_tr, y_tr, X_te, **_kw):
        m = XGBRegressor(
            n_estimators=500, max_depth=6, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            reg_lambda=1.0, tree_method="hist",
            n_jobs=-1, random_state=RANDOM_SEED, verbosity=0,
        )
        m.fit(X_tr, y_tr)
        return m.predict(X_te), m


    def predict_mlp(X_tr, y_tr, X_te, **_kw):
        imp = SimpleImputer(strategy="median").fit(X_tr)
        sc  = StandardScaler().fit(imp.transform(X_tr))
        Xtr = sc.transform(imp.transform(X_tr))
        Xte = sc.transform(imp.transform(X_te))
        m = MLPRegressor(
            hidden_layer_sizes=(64, 32), activation="relu",
            max_iter=2000, early_stopping=True, n_iter_no_change=20,
            random_state=RANDOM_SEED,
        )
        m.fit(Xtr, y_tr)
        return m.predict(Xte)


    # ----------------------------------------------------------------- CV LOOP
    def run_cohort(df: pd.DataFrame,
                   feat_cols: list,
                   targets: dict,
                   zone_order: list,
                   cohort_name: str,
                   scale: str) -> tuple[list, list, dict]:
        """Returns (metrics_rows, importance_rows, predictions_dict)."""
        metrics_rows = []
        imp_rows = []
        preds = {}  # (target, model) -> (y_true_concat, y_pred_concat)
        lon_idx = feat_cols.index("Longitude")
        lat_idx = feat_cols.index("Latitude")

        for tname, tcol in targets.items():
            d = df.dropna(subset=[tcol]).copy()
            print(f"\n  {cohort_name} target {tname} ({tcol}): n={len(d)}")
            for fold_z in zone_order:
                test = d[d["Zone"] == fold_z]
                train = d[d["Zone"] != fold_z]
                if len(test) == 0 or len(train) == 0:
                    continue
                X_tr = train[feat_cols].to_numpy(dtype=float)
                X_te = test[feat_cols].to_numpy(dtype=float)
                y_tr = train[tcol].to_numpy(dtype=float)
                y_te = test[tcol].to_numpy(dtype=float)

                # Mean
                yp = predict_mean(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_name, "scale": scale,
                                     "target": tname, "model": "Mean",
                                     "fold_zone": fold_z, "n_train": len(train),
                                     "n_test": len(test), **fold_metrics(y_te, yp)})
                preds.setdefault((tname, "Mean"), ([], []))[0].extend(y_te)
                preds[(tname, "Mean")][1].extend(yp)

                # OK (lat/lon only)
                yp = predict_ok(X_tr, y_tr, X_te, lon_idx=lon_idx, lat_idx=lat_idx)
                metrics_rows.append({"cohort": cohort_name, "scale": scale,
                                     "target": tname, "model": "OK",
                                     "fold_zone": fold_z, "n_train": len(train),
                                     "n_test": len(test), **fold_metrics(y_te, yp)})
                preds.setdefault((tname, "OK"), ([], []))[0].extend(y_te)
                preds[(tname, "OK")][1].extend(yp)

                # RF
                yp, m = predict_rf(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_name, "scale": scale,
                                     "target": tname, "model": "RF",
                                     "fold_zone": fold_z, "n_train": len(train),
                                     "n_test": len(test), **fold_metrics(y_te, yp)})
                preds.setdefault((tname, "RF"), ([], []))[0].extend(y_te)
                preds[(tname, "RF")][1].extend(yp)
                for f, imp in zip(feat_cols, m.feature_importances_):
                    imp_rows.append({"cohort": cohort_name, "target": tname,
                                     "model": "RF", "fold_zone": fold_z,
                                     "feature": f, "importance": float(imp)})

                # XGB
                yp, m = predict_xgb(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_name, "scale": scale,
                                     "target": tname, "model": "XGB",
                                     "fold_zone": fold_z, "n_train": len(train),
                                     "n_test": len(test), **fold_metrics(y_te, yp)})
                preds.setdefault((tname, "XGB"), ([], []))[0].extend(y_te)
                preds[(tname, "XGB")][1].extend(yp)
                for f, imp in zip(feat_cols, m.feature_importances_):
                    imp_rows.append({"cohort": cohort_name, "target": tname,
                                     "model": "XGB", "fold_zone": fold_z,
                                     "feature": f, "importance": float(imp)})

                # MLP
                yp = predict_mlp(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_name, "scale": scale,
                                     "target": tname, "model": "MLP",
                                     "fold_zone": fold_z, "n_train": len(train),
                                     "n_test": len(test), **fold_metrics(y_te, yp)})
                preds.setdefault((tname, "MLP"), ([], []))[0].extend(y_te)
                preds[(tname, "MLP")][1].extend(yp)

                print(f"    fold {fold_z:25s}  train={len(train):4d}  test={len(test):4d}  done")
        return metrics_rows, imp_rows, preds


    print("\n" + "=" * 72)
    print("Tier B (seasonal) — leave-one-zone-out")
    print("=" * 72)
    b_metrics, b_imp, b_preds = run_cohort(b_df, b_feat, TARGETS_B,
                                            ZONE_ORDER_B, "Tier_B", "seasonal")

    print("\n" + "=" * 72)
    print("Tier C (decadal) — leave-one-zone-out")
    print("=" * 72)
    c_metrics, c_imp, c_preds = run_cohort(c_df, c_feat, TARGETS_C,
                                            ZONE_ORDER_C, "Tier_C", "decadal")


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(b_metrics + c_metrics)
    metrics_df.to_csv(TABLE_DIR / "bl_T01_baseline_metrics.csv", index=False)
    print(f"\nWrote {TABLE_DIR / 'bl_T01_baseline_metrics.csv'} "
          f"({len(metrics_df)} rows)")

    summary = (metrics_df
               .groupby(["cohort", "scale", "target", "model"], as_index=False)
               .agg(mae_mean=("mae", "mean"), mae_std=("mae", "std"),
                    rmse_mean=("rmse", "mean"), rmse_std=("rmse", "std"),
                    r2_mean=("r2", "mean"), r2_std=("r2", "std"),
                    sign_acc_mean=("sign_acc", "mean"),
                    spearman_mean=("spearman_rho", "mean"),
                    n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "bl_T02_baseline_summary.csv", index=False)
    print(f"Wrote {TABLE_DIR / 'bl_T02_baseline_summary.csv'} "
          f"({len(summary)} rows)")

    imp_df = pd.DataFrame(b_imp + c_imp)
    imp_summary = (imp_df.groupby(
        ["cohort", "target", "model", "feature"], as_index=False)
        .agg(importance_mean=("importance", "mean"),
             importance_std=("importance", "std")))
    imp_summary = imp_summary.sort_values(
        ["cohort", "target", "model", "importance_mean"],
        ascending=[True, True, True, False])
    imp_summary.to_csv(TABLE_DIR / "bl_T03_feature_importance.csv", index=False)
    print(f"Wrote {TABLE_DIR / 'bl_T03_feature_importance.csv'} "
          f"({len(imp_summary)} rows)")


    # ----------------------------------------------------------------- FIGURES
    MODEL_ORDER = ["Mean", "OK", "MLP", "RF", "XGB"]
    COLORS = {"Mean": "#aaaaaa", "OK": "#377eb8", "MLP": "#984ea3",
              "RF": "#4daf4a", "XGB": "#e41a1c"}
    COHORTS = [("Tier_B", "seasonal", TARGETS_B),
               ("Tier_C", "decadal",  TARGETS_C)]

    # F01 — bar chart of MAE per (cohort, target)
    fig, axes = plt.subplots(2, 3, figsize=(13, 7), sharey=False)
    for r, (cname, scale, tgts) in enumerate(COHORTS):
        for c, tname in enumerate(tgts.keys()):
            ax = axes[r, c]
            sub = summary[(summary["cohort"] == cname) &
                          (summary["target"] == tname)]
            sub = sub.set_index("model").reindex(MODEL_ORDER).reset_index()
            means = sub["mae_mean"].to_numpy()
            stds  = sub["mae_std"].fillna(0).to_numpy()
            bars = ax.barh(MODEL_ORDER, means, xerr=stds,
                           color=[COLORS[m] for m in MODEL_ORDER],
                           edgecolor="black", linewidth=0.5,
                           error_kw={"elinewidth": 0.8, "capsize": 2})
            ax.invert_yaxis()
            ax.set_title(f"{cname} {scale} — {tname}", fontsize=10)
            ax.set_xlabel("MAE (LOZO mean ± std)", fontsize=9)
            for i, b in enumerate(bars):
                ax.text(b.get_width() + (stds[i] if np.isfinite(stds[i]) else 0),
                        b.get_y() + b.get_height() / 2,
                        f" {means[i]:.3g}", va="center", fontsize=8)
    fig.suptitle("Baseline MAE per cohort × target (leave-one-zone-out)",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "bl_F01_metric_comparison.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {FIGURE_DIR / 'bl_F01_metric_comparison.png'}")


    # F02 — pred vs obs scatter for the best (lowest MAE) model per (cohort, target)
    fig, axes = plt.subplots(2, 3, figsize=(13, 8), sharex=False, sharey=False)
    all_preds = {("Tier_B", "seasonal"): b_preds, ("Tier_C", "decadal"): c_preds}
    for r, (cname, scale, tgts) in enumerate(COHORTS):
        for c, tname in enumerate(tgts.keys()):
            ax = axes[r, c]
            sub = summary[(summary["cohort"] == cname) &
                          (summary["target"] == tname)]
            # Best model = min MAE among non-trivial baselines
            sub_nonmean = sub[sub["model"] != "Mean"]
            best = sub_nonmean.sort_values("mae_mean").iloc[0]
            best_model = best["model"]
            y_true, y_pred = all_preds[(cname, scale)][(tname, best_model)]
            y_true = np.asarray(y_true); y_pred = np.asarray(y_pred)
            ax.scatter(y_true, y_pred, s=8, alpha=0.4,
                       color=COLORS[best_model], edgecolor="none")
            lim_lo = float(min(np.nanmin(y_true), np.nanmin(y_pred)))
            lim_hi = float(max(np.nanmax(y_true), np.nanmax(y_pred)))
            ax.plot([lim_lo, lim_hi], [lim_lo, lim_hi],
                    color="black", lw=0.8, ls="--")
            ax.axhline(0, color="grey", lw=0.4, ls=":")
            ax.axvline(0, color="grey", lw=0.4, ls=":")
            ax.set_xlabel("observed Δ", fontsize=9)
            ax.set_ylabel("predicted Δ", fontsize=9)
            ax.set_title(f"{cname} {scale} — {tname}\n"
                         f"best={best_model}  MAE={best['mae_mean']:.3g}  "
                         f"R²={best['r2_mean']:.2f}",
                         fontsize=9)
    fig.suptitle("Best baseline: predicted vs observed (LOZO concatenated)",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "bl_F02_pred_vs_obs_best.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {FIGURE_DIR / 'bl_F02_pred_vs_obs_best.png'}")


    # ----------------------------------------------------------------- SUMMARY PRINT
    print("\n" + "=" * 72)
    print("Headline: MAE by model (mean across LOZO folds)")
    print("=" * 72)
    piv = summary.pivot_table(index=["cohort", "scale", "target"],
                              columns="model", values="mae_mean")
    piv = piv[MODEL_ORDER]
    print(piv.round(4).to_string())

    print("\n" + "=" * 72)
    print("Headline: R² by model (mean across LOZO folds)")
    print("=" * 72)
    piv_r2 = summary.pivot_table(index=["cohort", "scale", "target"],
                                 columns="model", values="r2_mean")
    piv_r2 = piv_r2[MODEL_ORDER]
    print(piv_r2.round(3).to_string())

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 13 [active] — M7 classification baselines (RF headline AUC 0.76/0.82)
# source: scripts/13_baselines_classification.py
# ----------------------------------------------------------------------------
def step_13():
    """
    Paper 4 / Step 7b — Classification baselines for endpoint As exceedance.

    Targets (binary, per cohort):
        Tier B seasonal: As_dry > 10  (WHO),  As_dry > 50  (BD)
        Tier C decadal:  As_2021dry > 10,     As_2021dry > 50

    Cohorts and CV: identical to Step 7 (script 12) — leave-one-zone-out.

    Models:
        Prev    — predict train-fold prevalence (sanity floor)
        KNN     — k-nearest neighbours on (lat, lon) only (spatial-only baseline,
                  classification analog of Ordinary Kriging)
        LogReg  — logistic regression on full covariates (linear boundary)
        RF      — RandomForestClassifier
        XGB     — XGBClassifier
        MLP     — MLPClassifier

    Covariates (LogReg / RF / XGB / MLP): identical to script 12.

    Metrics per fold:
        roc_auc, average_precision (PR-AUC), f1, sensitivity (recall on positives),
        specificity (recall on negatives), balanced_accuracy, brier
    ROC AUC / AP are NaN if a fold's test set contains a single class.

    Outputs:
        output/tables/bl_T04_classification_metrics.csv
        output/tables/bl_T05_classification_summary.csv
        output/figures/bl_F03_roc_curves.png
        output/figures/bl_F04_pr_curves.png
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.linear_model import LogisticRegression
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  f1_score, balanced_accuracy_score,
                                  brier_score_loss, roc_curve, precision_recall_curve)
    from xgboost import XGBClassifier

    warnings.filterwarnings("ignore")

    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading cohorts + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    tier_c = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    DRV_DECADAL  = ["dNDVI_decadal", "dEVI_decadal", "dGRACE_TWS_decadal",
                    "dtemp_C_decadal", "dtp_mm_decadal", "dswvl1_decadal",
                    "dpop_decadal", "lc_changed_2012_2021"]

    ZONE_ORDER_B = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                    "Z3_Chittagong_Coastal", "Z4_Inland"]
    ZONE_ORDER_C = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                    "Z3_Chittagong_Coastal"]

    GEOCHEM_B = [f"{p}_wet"  for p in GEOCHEM_PARAMS]
    GEOCHEM_C = [f"{p}_2012" for p in GEOCHEM_PARAMS]

    # Endpoint-As column per cohort + thresholds
    ENDPOINTS = {
        "Tier_B": {"endpoint_col": "As_dry",     "scale": "seasonal",
                   "geochem": GEOCHEM_B, "drivers": DRV_SEASONAL,
                   "zones": ZONE_ORDER_B},
        "Tier_C": {"endpoint_col": "As_2021dry", "scale": "decadal",
                   "geochem": GEOCHEM_C, "drivers": DRV_DECADAL,
                   "zones": ZONE_ORDER_C},
    }
    THRESHOLDS = {"WHO_10": 10.0, "BD_50": 50.0}

    COHORT_DF = {"Tier_B": tier_b, "Tier_C": tier_c}


    def build_cohort(cohort_key: str) -> tuple[pd.DataFrame, list[str]]:
        cfg = ENDPOINTS[cohort_key]
        df = COHORT_DF[cohort_key].merge(
            drv[["well_id"] + cfg["drivers"]],
            left_on="ID_norm_p4", right_on="well_id", how="inner",
        )
        df = df[df["Zone"].isin(cfg["zones"])].copy()
        df = df.dropna(subset=[cfg["endpoint_col"], "Latitude", "Longitude"])
        df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
        for z in cfg["zones"]:
            df[f"is_{z}"] = (df["Zone"] == z).astype(int)
        feat_cols = (
            ["Latitude", "Longitude", "Depth_m"]
            + [f"is_{z}" for z in cfg["zones"]]
            + cfg["geochem"]
            + cfg["drivers"]
        )
        return df, feat_cols


    cohorts = {}
    for k in ENDPOINTS:
        df, feats = build_cohort(k)
        cohorts[k] = (df, feats)
        print(f"  {k}: rows={len(df)}  features={len(feats)}  "
              f"zones={df['Zone'].value_counts().to_dict()}")


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true: np.ndarray, p_pred: np.ndarray) -> dict:
        """Return classification metrics. NaN-safe for single-class test sets."""
        out = {}
        p = np.clip(p_pred, 1e-9, 1 - 1e-9)
        yhat = (p >= 0.5).astype(int)
        n_pos, n_neg = int(y_true.sum()), int((1 - y_true).sum())
        if n_pos > 0 and n_neg > 0:
            out["roc_auc"] = float(roc_auc_score(y_true, p))
            out["avg_precision"] = float(average_precision_score(y_true, p))
            out["f1"] = float(f1_score(y_true, yhat, zero_division=0))
            out["sensitivity"] = float(((yhat == 1) & (y_true == 1)).sum() / n_pos)
            out["specificity"] = float(((yhat == 0) & (y_true == 0)).sum() / n_neg)
            out["balanced_acc"] = float(balanced_accuracy_score(y_true, yhat))
        else:
            out.update({k: np.nan for k in
                        ["roc_auc", "avg_precision", "f1",
                         "sensitivity", "specificity", "balanced_acc"]})
        out["brier"] = float(brier_score_loss(y_true, p))
        out["prevalence_test"] = float(y_true.mean())
        return out


    # ----------------------------------------------------------------- MODELS
    def _imp_scale(X_tr, X_te):
        imp = SimpleImputer(strategy="median").fit(X_tr)
        sc  = StandardScaler().fit(imp.transform(X_tr))
        return sc.transform(imp.transform(X_tr)), sc.transform(imp.transform(X_te))


    def predict_prev(X_tr, y_tr, X_te, **_):
        return np.full(len(X_te), float(y_tr.mean()))


    def predict_knn(X_tr, y_tr, X_te, lon_idx, lat_idx, **_):
        Xtr = X_tr[:, [lon_idx, lat_idx]]
        Xte = X_te[:, [lon_idx, lat_idx]]
        if len(np.unique(y_tr)) < 2:
            return np.full(len(X_te), float(y_tr.mean()))
        k = min(5, max(1, int(len(Xtr) ** 0.5)))
        m = KNeighborsClassifier(n_neighbors=k, weights="distance")
        m.fit(Xtr, y_tr)
        return m.predict_proba(Xte)[:, 1]


    def predict_logreg(X_tr, y_tr, X_te, **_):
        if len(np.unique(y_tr)) < 2:
            return np.full(len(X_te), float(y_tr.mean()))
        Xtr, Xte = _imp_scale(X_tr, X_te)
        m = LogisticRegression(max_iter=2000, class_weight="balanced",
                               random_state=RANDOM_SEED)
        m.fit(Xtr, y_tr)
        return m.predict_proba(Xte)[:, 1]


    def predict_rf(X_tr, y_tr, X_te, **_):
        if len(np.unique(y_tr)) < 2:
            return np.full(len(X_te), float(y_tr.mean())), None
        imp = SimpleImputer(strategy="median").fit(X_tr)
        Xtr = imp.transform(X_tr); Xte = imp.transform(X_te)
        m = RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
        )
        m.fit(Xtr, y_tr)
        return m.predict_proba(Xte)[:, 1], m


    def predict_xgb(X_tr, y_tr, X_te, **_):
        if len(np.unique(y_tr)) < 2:
            return np.full(len(X_te), float(y_tr.mean())), None
        pos = float(y_tr.sum()); neg = float((1 - y_tr).sum())
        spw = (neg / pos) if pos > 0 else 1.0
        m = XGBClassifier(
            n_estimators=500, max_depth=6, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0,
            scale_pos_weight=spw, tree_method="hist", eval_metric="logloss",
            n_jobs=-1, random_state=RANDOM_SEED, verbosity=0,
        )
        m.fit(X_tr, y_tr)
        return m.predict_proba(X_te)[:, 1], m


    def predict_mlp(X_tr, y_tr, X_te, **_):
        if len(np.unique(y_tr)) < 2:
            return np.full(len(X_te), float(y_tr.mean()))
        Xtr, Xte = _imp_scale(X_tr, X_te)
        m = MLPClassifier(
            hidden_layer_sizes=(64, 32), activation="relu",
            max_iter=2000, early_stopping=True, n_iter_no_change=20,
            random_state=RANDOM_SEED,
        )
        m.fit(Xtr, y_tr)
        return m.predict_proba(Xte)[:, 1]


    MODEL_ORDER = ["Prev", "KNN", "LogReg", "MLP", "RF", "XGB"]


    # ----------------------------------------------------------------- CV
    def run_cohort(cohort_key: str):
        df, feat_cols = cohorts[cohort_key]
        cfg = ENDPOINTS[cohort_key]
        endpoint = cfg["endpoint_col"]
        zones = cfg["zones"]
        lon_idx = feat_cols.index("Longitude")
        lat_idx = feat_cols.index("Latitude")

        metrics_rows = []
        imp_rows = []
        preds = {}  # (threshold, model) -> {"y": [...], "p": [...]}
        for tname, thr in THRESHOLDS.items():
            y_full = (df[endpoint] > thr).astype(int).to_numpy()
            prev = float(y_full.mean())
            print(f"\n  {cohort_key} target {tname} (>{thr:g}): "
                  f"n={len(df)}  prev={prev:.3f}")
            for fold_z in zones:
                mask_te = (df["Zone"] == fold_z).to_numpy()
                mask_tr = ~mask_te
                X_tr = df.loc[mask_tr, feat_cols].to_numpy(dtype=float)
                X_te = df.loc[mask_te, feat_cols].to_numpy(dtype=float)
                y_tr = y_full[mask_tr]; y_te = y_full[mask_te]
                if len(y_tr) == 0 or len(y_te) == 0:
                    continue

                # Prev
                p = predict_prev(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "Prev",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "Prev"), {"y": [], "p": []})
                preds[(tname, "Prev")]["y"].extend(y_te.tolist())
                preds[(tname, "Prev")]["p"].extend(p.tolist())

                # KNN
                p = predict_knn(X_tr, y_tr, X_te,
                                lon_idx=lon_idx, lat_idx=lat_idx)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "KNN",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "KNN"), {"y": [], "p": []})
                preds[(tname, "KNN")]["y"].extend(y_te.tolist())
                preds[(tname, "KNN")]["p"].extend(p.tolist())

                # LogReg
                p = predict_logreg(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "LogReg",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "LogReg"), {"y": [], "p": []})
                preds[(tname, "LogReg")]["y"].extend(y_te.tolist())
                preds[(tname, "LogReg")]["p"].extend(p.tolist())

                # MLP
                p = predict_mlp(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "MLP",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "MLP"), {"y": [], "p": []})
                preds[(tname, "MLP")]["y"].extend(y_te.tolist())
                preds[(tname, "MLP")]["p"].extend(p.tolist())

                # RF
                p, m = predict_rf(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "RF",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "RF"), {"y": [], "p": []})
                preds[(tname, "RF")]["y"].extend(y_te.tolist())
                preds[(tname, "RF")]["p"].extend(p.tolist())
                if m is not None:
                    for f, imp in zip(feat_cols, m.feature_importances_):
                        imp_rows.append({"cohort": cohort_key,
                                         "threshold": tname, "model": "RF",
                                         "fold_zone": fold_z,
                                         "feature": f, "importance": float(imp)})

                # XGB
                p, m = predict_xgb(X_tr, y_tr, X_te)
                metrics_rows.append({"cohort": cohort_key, "scale": cfg["scale"],
                                     "threshold": tname, "model": "XGB",
                                     "fold_zone": fold_z,
                                     "n_train": int(mask_tr.sum()),
                                     "n_test": int(mask_te.sum()),
                                     "n_test_pos": int(y_te.sum()),
                                     **fold_metrics(y_te, p)})
                preds.setdefault((tname, "XGB"), {"y": [], "p": []})
                preds[(tname, "XGB")]["y"].extend(y_te.tolist())
                preds[(tname, "XGB")]["p"].extend(p.tolist())
                if m is not None:
                    for f, imp in zip(feat_cols, m.feature_importances_):
                        imp_rows.append({"cohort": cohort_key,
                                         "threshold": tname, "model": "XGB",
                                         "fold_zone": fold_z,
                                         "feature": f, "importance": float(imp)})

                print(f"    fold {fold_z:25s}  train={int(mask_tr.sum()):4d}  "
                      f"test={int(mask_te.sum()):4d}  pos={int(y_te.sum()):3d}")
        return metrics_rows, imp_rows, preds


    print("\n" + "=" * 72)
    print("Tier B (seasonal endpoint As_dry)")
    print("=" * 72)
    b_metrics, b_imp, b_preds = run_cohort("Tier_B")

    print("\n" + "=" * 72)
    print("Tier C (decadal endpoint As_2021dry)")
    print("=" * 72)
    c_metrics, c_imp, c_preds = run_cohort("Tier_C")


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(b_metrics + c_metrics)
    metrics_df.to_csv(TABLE_DIR / "bl_T04_classification_metrics.csv", index=False)
    print(f"\nWrote bl_T04_classification_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df
               .groupby(["cohort", "scale", "threshold", "model"], as_index=False)
               .agg(roc_auc_mean=("roc_auc", "mean"),
                    roc_auc_std=("roc_auc", "std"),
                    ap_mean=("avg_precision", "mean"),
                    ap_std=("avg_precision", "std"),
                    f1_mean=("f1", "mean"),
                    sensitivity_mean=("sensitivity", "mean"),
                    specificity_mean=("specificity", "mean"),
                    bal_acc_mean=("balanced_acc", "mean"),
                    brier_mean=("brier", "mean"),
                    prevalence_mean=("prevalence_test", "mean"),
                    n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "bl_T05_classification_summary.csv", index=False)
    print(f"Wrote bl_T05_classification_summary.csv ({len(summary)} rows)")


    # ----------------------------------------------------------------- FIGURES
    COLORS = {"Prev": "#aaaaaa", "KNN": "#377eb8", "LogReg": "#ff7f00",
              "MLP": "#984ea3", "RF": "#4daf4a", "XGB": "#e41a1c"}
    COHORT_VIEW = [("Tier_B", "seasonal", b_preds),
                   ("Tier_C", "decadal",  c_preds)]
    THR_KEYS = list(THRESHOLDS.keys())

    # F03 — ROC curves (concatenated across folds) per (cohort, threshold)
    fig, axes = plt.subplots(2, 2, figsize=(11, 10))
    for r, (cname, scale, preds) in enumerate(COHORT_VIEW):
        for c, tname in enumerate(THR_KEYS):
            ax = axes[r, c]
            ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
            for mname in MODEL_ORDER:
                yp = preds.get((tname, mname))
                if yp is None or len(yp["y"]) == 0:
                    continue
                y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
                if len(np.unique(y)) < 2:
                    continue
                fpr, tpr, _ = roc_curve(y, p)
                try:
                    auc = roc_auc_score(y, p)
                    ax.plot(fpr, tpr, lw=1.2, color=COLORS[mname],
                            label=f"{mname} (AUC={auc:.2f})")
                except Exception:
                    pass
            ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
            ax.set_title(f"{cname} {scale} — As > {THRESHOLDS[tname]:g}",
                         fontsize=10)
            ax.set_xlabel("FPR", fontsize=9)
            ax.set_ylabel("TPR (sensitivity)", fontsize=9)
            ax.legend(fontsize=7, loc="lower right")
    fig.suptitle("Concatenated-LOZO ROC curves — endpoint As exceedance",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "bl_F03_roc_curves.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote bl_F03_roc_curves.png")

    # F04 — PR curves
    fig, axes = plt.subplots(2, 2, figsize=(11, 10))
    for r, (cname, scale, preds) in enumerate(COHORT_VIEW):
        for c, tname in enumerate(THR_KEYS):
            ax = axes[r, c]
            all_y = np.asarray(preds[(tname, "Prev")]["y"])
            prev = float(all_y.mean()) if len(all_y) else 0.0
            ax.axhline(prev, lw=0.6, ls="--", color="grey",
                       label=f"prevalence={prev:.2f}")
            for mname in MODEL_ORDER:
                yp = preds.get((tname, mname))
                if yp is None:
                    continue
                y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
                if len(np.unique(y)) < 2:
                    continue
                prec, rec, _ = precision_recall_curve(y, p)
                try:
                    ap = average_precision_score(y, p)
                    ax.plot(rec, prec, lw=1.2, color=COLORS[mname],
                            label=f"{mname} (AP={ap:.2f})")
                except Exception:
                    pass
            ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
            ax.set_title(f"{cname} {scale} — As > {THRESHOLDS[tname]:g}",
                         fontsize=10)
            ax.set_xlabel("recall", fontsize=9)
            ax.set_ylabel("precision", fontsize=9)
            ax.legend(fontsize=7, loc="upper right")
    fig.suptitle("Concatenated-LOZO PR curves — endpoint As exceedance",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "bl_F04_pr_curves.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote bl_F04_pr_curves.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: ROC AUC by model (mean across LOZO folds)")
    print("=" * 72)
    piv = summary.pivot_table(index=["cohort", "scale", "threshold"],
                              columns="model", values="roc_auc_mean")
    piv = piv[MODEL_ORDER]
    print(piv.round(3).to_string())

    print("\n" + "=" * 72)
    print("Headline: sensitivity (recall on positives, threshold=0.5)")
    print("=" * 72)
    piv_s = summary.pivot_table(index=["cohort", "scale", "threshold"],
                                columns="model", values="sensitivity_mean")
    piv_s = piv_s[MODEL_ORDER]
    print(piv_s.round(3).to_string())

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 14 [deprecated] — MAGNET MVP regression
# source: scripts/14_magnet_mvp.py
# ----------------------------------------------------------------------------
def step_14():
    """
    Paper 4 / Step 8a — MAGNET MVP.

    Minimum viable version of MAGNET:
        - Single-tier (Tier B seasonal only; Tier A fine-tune + Tier C projection
          arrive in scripts 17/18)
        - 2-layer GAT (4 heads, hidden=64) with residual + LayerNorm
        - Edges: spatial k-NN (k=10) by haversine distance on lat/lon, INDUCTIVE
          (per-fold train-only graph for training; train+test graph for inference)
        - Multi-output regression: ΔAs, ΔFe, ΔPO4 (3 heads)
        - Plain MSE loss (physics-loss terms come in script 15)
        - LOZO eval (4 folds — Z1/Z2/Z3/Z4) — apples-to-apples with Step 7
        - Apple MPS if available, else CPU

    Outputs (output/tables/):
        mg_T01_magnet_mvp_metrics.csv       per-fold metrics
        mg_T02_magnet_mvp_summary.csv       cohort × target summary
        mg_T03_magnet_vs_baselines.csv      head-to-head vs best Step 7 baseline

    Outputs (output/figures/):
        mg_F01_pred_vs_obs.png              MAGNET predicted vs observed
        mg_F02_loss_curves.png              train/val loss per fold
        mg_F03_magnet_vs_baselines.png      bar chart MAE/R² head-to-head
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy.stats import spearmanr
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler

    import torch
    import torch.nn as nn
    from torch_geometric.data import Data
    from torch_geometric.nn import GATConv

    warnings.filterwarnings("ignore")

    # PyG GATConv uses scatter_reduce which isn't implemented on MPS yet
    # (https://github.com/pytorch/pytorch/issues/77764). With n=865 nodes and
    # ~8.6k edges per fold, CPU is fast enough; MPS fallback would copy back
    # every edge_update anyway. Prefer CUDA when available, else CPU.
    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Hyperparameters
    K_NN = 10
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]
    TARGET_COLS = ["dAs_dry_minus_wet", "dFe_dry_minus_wet", "dPO4_dry_minus_wet"]
    TARGET_NAMES = ["dAs", "dFe", "dPO4"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude"] + TARGET_COLS, how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                 + [f"is_{z}" for z in ZONE_ORDER]
                 + GEOCHEM_BASELINE
                 + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    print(f"  cohort rows: {len(df)}  features: {len(FEAT_COLS)}  "
          f"targets: {len(TARGET_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")


    # ----------------------------------------------------------------- GRAPH
    def haversine_pairwise(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        """All-pairs great-circle distance in km."""
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_edges(lat: np.ndarray, lon: np.ndarray, k: int) -> np.ndarray:
        """Return symmetric edge index (2, E) of mutual k-NN graph."""
        D = haversine_pairwise(lat, lon)
        np.fill_diagonal(D, np.inf)
        n = len(lat)
        nn_idx = np.argpartition(D, kth=k, axis=1)[:, :k]
        src = np.repeat(np.arange(n), k)
        dst = nn_idx.flatten()
        # Symmetrise: concat (src->dst) and (dst->src) along edge axis, then dedupe
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        edges = np.unique(both.T, axis=0).T
        return edges.astype(np.int64)


    # ----------------------------------------------------------------- MODEL
    class MagnetMVP(nn.Module):
        def __init__(self, in_dim: int, hidden: int, heads: int,
                     out_dim: int, dropout: float):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATConv(hidden, hidden // heads, heads=heads,
                                dropout=dropout, add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATConv(hidden, hidden // heads, heads=heads,
                                dropout=dropout, add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden),
                nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(hidden, out_dim),
            )

        def forward(self, x, edge_index):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        sign_acc = float(np.mean(np.sign(y_pred) == np.sign(y_true)))
        rho = (spearmanr(y_true, y_pred).statistic
               if len(np.unique(y_pred)) > 1 else np.nan)
        return {"mae": mae, "rmse": rmse, "r2": r2,
                "sign_acc": sign_acc, "spearman_rho": float(rho)}


    # ----------------------------------------------------------------- CV LOOP
    def run_fold(fold_z: str) -> tuple[dict, dict, dict, dict]:
        """Train MAGNET on (3 zones), evaluate on held-out zone. Return:
           per-target metrics dict, predictions dict, loss curves dict, info."""
        train_mask_full = (df["Zone"] != fold_z).to_numpy()
        test_mask_full  = (df["Zone"] == fold_z).to_numpy()
        train_idx_full = np.where(train_mask_full)[0]
        test_idx       = np.where(test_mask_full)[0]

        # Train/val split within train portion
        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        # Standardise features and targets using TR-portion statistics
        X_full = df[FEAT_COLS].to_numpy(dtype=float)
        Y_full = df[TARGET_COLS].to_numpy(dtype=float)
        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        sc_y = StandardScaler().fit(Y_full[tr_idx_full])
        X_std = sc_x.transform(imp.transform(X_full))
        Y_std = sc_y.transform(Y_full)

        # ---- Train graph: train portion only (induce neighbour structure
        #      from train wells; this is the inductive split that prevents
        #      test-zone leakage during message passing) ----
        train_idx_local = np.concatenate([tr_idx_full, val_idx_full])  # all train+val rows
        lat_train = df["Latitude"].to_numpy()[train_idx_local]
        lon_train = df["Longitude"].to_numpy()[train_idx_local]
        edge_train = knn_edges(lat_train, lon_train, K_NN)

        # Map global indices -> local positions in train graph
        g2l = {g: l for l, g in enumerate(train_idx_local)}
        tr_local  = np.array([g2l[i] for i in tr_idx_full])
        val_local = np.array([g2l[i] for i in val_idx_full])

        X_train_g = torch.tensor(X_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        Y_train_g = torch.tensor(Y_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        edge_train_t = torch.tensor(edge_train, dtype=torch.long, device=DEVICE)
        tr_mask  = torch.zeros(len(train_idx_local), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_local]  = True
        val_mask[val_local] = True

        # ---- Inference graph: all wells (train + test); k-NN on full lat/lon
        #      so test nodes get nearest train neighbours via message passing.
        lat_all = df["Latitude"].to_numpy()
        lon_all = df["Longitude"].to_numpy()
        edge_all = knn_edges(lat_all, lon_all, K_NN)
        X_all_g = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        edge_all_t = torch.tensor(edge_all, dtype=torch.long, device=DEVICE)

        # ---- Model + training ----
        model = MagnetMVP(in_dim=len(FEAT_COLS), hidden=HIDDEN,
                          heads=HEADS, out_dim=len(TARGET_COLS),
                          dropout=DROPOUT).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        loss_fn = nn.MSELoss()

        best_val = float("inf")
        best_state = None
        bad = 0
        train_losses, val_losses = [], []
        for epoch in range(MAX_EPOCHS):
            model.train()
            opt.zero_grad()
            out = model(X_train_g, edge_train_t)
            loss_tr = loss_fn(out[tr_mask], Y_train_g[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                out = model(X_train_g, edge_train_t)
                loss_val = loss_fn(out[val_mask], Y_train_g[val_mask]).item()
            train_losses.append(float(loss_tr.item()))
            val_losses.append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE:
                    break
        if best_state is not None:
            model.load_state_dict(best_state)

        # ---- Inference on full graph; collect predictions for the held-out zone ----
        model.eval()
        with torch.no_grad():
            out = model(X_all_g, edge_all_t).cpu().numpy()
        Y_pred_std = out[test_idx]
        Y_pred = sc_y.inverse_transform(Y_pred_std)
        Y_obs  = Y_full[test_idx]

        # ---- Per-target metrics ----
        metrics_per_target = {}
        preds_per_target = {}
        for ti, tname in enumerate(TARGET_NAMES):
            m = fold_metrics(Y_obs[:, ti], Y_pred[:, ti])
            m["n_test"] = len(test_idx)
            m["epochs_trained"] = len(train_losses)
            m["best_val_loss"] = float(best_val)
            metrics_per_target[tname] = m
            preds_per_target[tname] = (Y_obs[:, ti].copy(), Y_pred[:, ti].copy())

        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx))}
        return metrics_per_target, preds_per_target, {"train": train_losses,
                                                        "val": val_losses}, info


    print("\n" + "=" * 72)
    print("Tier B (seasonal) — MAGNET MVP, leave-one-zone-out")
    print("=" * 72)
    all_rows = []
    all_preds = {tn: ([], []) for tn in TARGET_NAMES}
    loss_curves = {}
    for fold_z in ZONE_ORDER:
        print(f"\n  fold = held out: {fold_z}")
        m_per, p_per, lc, info = run_fold(fold_z)
        print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
              f"n_test={info['n_test']}")
        loss_curves[fold_z] = lc
        for tname, m in m_per.items():
            all_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                             "target": tname, "model": "MAGNET",
                             "fold_zone": fold_z, **m})
            y, yp = p_per[tname]
            all_preds[tname][0].extend(y.tolist())
            all_preds[tname][1].extend(yp.tolist())
            print(f"      {tname:5s} MAE={m['mae']:.4g}  RMSE={m['rmse']:.4g}  "
                  f"R²={m['r2']:+.3f}  sign_acc={m['sign_acc']:.2f}  "
                  f"epochs={m['epochs_trained']}")


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "mg_T01_magnet_mvp_metrics.csv", index=False)
    print(f"\nWrote mg_T01_magnet_mvp_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df.groupby(
        ["cohort", "scale", "target", "model"], as_index=False)
        .agg(mae_mean=("mae", "mean"), mae_std=("mae", "std"),
             rmse_mean=("rmse", "mean"), rmse_std=("rmse", "std"),
             r2_mean=("r2", "mean"), r2_std=("r2", "std"),
             sign_acc_mean=("sign_acc", "mean"),
             spearman_mean=("spearman_rho", "mean"),
             n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "mg_T02_magnet_mvp_summary.csv", index=False)
    print(f"Wrote mg_T02_magnet_mvp_summary.csv ({len(summary)} rows)")


    # ---- Head-to-head vs best Step 7 baseline (per cohort × target) ----
    bl = pd.read_csv(TABLE_DIR / "bl_T02_baseline_summary.csv")
    bl_b = bl[(bl["cohort"] == "Tier_B") & (bl["model"] != "Mean")]
    best_per_target = (bl_b.sort_values("mae_mean")
                           .groupby("target", as_index=False).first())
    h2h_rows = []
    for tn in TARGET_NAMES:
        bl_row = best_per_target[best_per_target["target"] == tn].iloc[0]
        mg_row = summary[summary["target"] == tn].iloc[0]
        h2h_rows.append({
            "cohort": "Tier_B", "scale": "seasonal", "target": tn,
            "best_baseline_model": bl_row["model"],
            "best_baseline_mae": float(bl_row["mae_mean"]),
            "best_baseline_r2":  float(bl_row["r2_mean"]),
            "magnet_mae":        float(mg_row["mae_mean"]),
            "magnet_r2":         float(mg_row["r2_mean"]),
            "delta_mae_pct": (float(mg_row["mae_mean"])
                              - float(bl_row["mae_mean"]))
                             / float(bl_row["mae_mean"]) * 100.0,
            "delta_r2": float(mg_row["r2_mean"]) - float(bl_row["r2_mean"]),
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T03_magnet_vs_baselines.csv", index=False)
    print(f"Wrote mg_T03_magnet_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F01 — pred vs obs scatter, one per target
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for c, tn in enumerate(TARGET_NAMES):
        ax = axes[c]
        y_o, y_p = np.asarray(all_preds[tn][0]), np.asarray(all_preds[tn][1])
        ax.scatter(y_o, y_p, s=8, alpha=0.4, color="#377eb8", edgecolor="none")
        lim_lo = float(min(y_o.min(), y_p.min()))
        lim_hi = float(max(y_o.max(), y_p.max()))
        ax.plot([lim_lo, lim_hi], [lim_lo, lim_hi], color="black", lw=0.8, ls="--")
        ax.axhline(0, color="grey", lw=0.4, ls=":")
        ax.axvline(0, color="grey", lw=0.4, ls=":")
        s = summary[summary["target"] == tn].iloc[0]
        ax.set_xlabel("observed Δ", fontsize=9)
        ax.set_ylabel("MAGNET predicted Δ", fontsize=9)
        ax.set_title(f"Tier B seasonal — {tn}\n"
                     f"MAE={s['mae_mean']:.3g}  R²={s['r2_mean']:+.3f}",
                     fontsize=10)
    fig.suptitle("MAGNET MVP — predicted vs observed (LOZO concatenated)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F01_pred_vs_obs.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F01_pred_vs_obs.png")

    # F02 — loss curves per fold
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=False)
    for i, fold_z in enumerate(ZONE_ORDER):
        ax = axes[i // 2, i % 2]
        lc = loss_curves[fold_z]
        ax.plot(lc["train"], label="train", color="#377eb8", lw=1.2)
        ax.plot(lc["val"],   label="val",   color="#e41a1c", lw=1.2)
        ax.set_title(f"held out: {fold_z}", fontsize=10)
        ax.set_xlabel("epoch", fontsize=9)
        ax.set_ylabel("MSE (z-scored)", fontsize=9)
        ax.legend(fontsize=8)
    fig.suptitle("MAGNET MVP — train / val loss per LOZO fold",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F02_loss_curves.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F02_loss_curves.png")

    # F03 — head-to-head bar chart (MAE side-by-side, R² side-by-side)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    x = np.arange(len(TARGET_NAMES))
    w = 0.35
    mae_bl = [h2h.loc[h2h["target"] == t, "best_baseline_mae"].iloc[0]
              for t in TARGET_NAMES]
    mae_mg = [h2h.loc[h2h["target"] == t, "magnet_mae"].iloc[0]
              for t in TARGET_NAMES]
    r2_bl  = [h2h.loc[h2h["target"] == t, "best_baseline_r2"].iloc[0]
              for t in TARGET_NAMES]
    r2_mg  = [h2h.loc[h2h["target"] == t, "magnet_r2"].iloc[0]
              for t in TARGET_NAMES]

    ax = axes[0]
    ax.bar(x - w/2, mae_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w/2, mae_mg, w, label="MAGNET MVP", color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("MAE (LOZO mean)")
    ax.set_title("MAE: lower is better")
    ax.legend(fontsize=9)

    ax = axes[1]
    ax.axhline(0, color="grey", lw=0.4)
    ax.bar(x - w/2, r2_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w/2, r2_mg, w, label="MAGNET MVP", color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("R² (LOZO mean)")
    ax.set_title("R²: higher is better")
    ax.legend(fontsize=9)

    fig.suptitle("MAGNET MVP vs best Step-7 baseline (Tier B seasonal)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F03_magnet_vs_baselines.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F03_magnet_vs_baselines.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: MAGNET MVP vs best Step-7 baseline (Tier B seasonal LOZO)")
    print("=" * 72)
    print(h2h[["target", "best_baseline_model", "best_baseline_mae",
               "magnet_mae", "delta_mae_pct",
               "best_baseline_r2", "magnet_r2", "delta_r2"]]
          .round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 15 [deprecated] — MAGNET multi-relational regression
# source: scripts/15_magnet_multirel.py
# ----------------------------------------------------------------------------
def step_15():
    """
    Paper 4 / Step 8b — MAGNET v2: multi-relational edges + zone-stratified
                         DAG priors.

    Same node features, same architecture (2-layer GATv2, hidden=64, 4 heads),
    same LOZO eval as MVP (script 14). Only the edge construction changes —
    this is what isolates the contribution of the multi-relational graph
    inductive bias.

    Edge types (one-hot edge_attr fed to GATv2Conv via edge_dim):
        spatial         k=10 k-NN by haversine on (lat, lon)
        same_zone_geo   k=10 nearest SAME-zone wells in standardised
                        16-param baseline-geochem feature space
        same_depth      k=5 nearest SAME-depth-bin wells by haversine
        dag_prior       k=10 nearest SAME-zone wells in the zone-specific
                        PCMCI-parent feature subspace, encoding the
                        zone-stratified mechanism portfolio:
                            Z1 (Ganges Tidal):       Fe, pH, Eh
                            Z2 (Meghna Estuarine):   EC, TDS, HCO3, Cl
                            Z3 (Chittagong Coastal): HCO3, PO4
                            Z4 (Inland):             PO4, pH, Fe

    Inductive split (per LOZO fold): train graph excludes test-zone nodes
    entirely. Inference graph includes everyone (test nodes receive messages
    from train neighbours via the same edge construction applied on the
    full cohort).

    Outputs (output/tables/):
        mg_T04_multirel_metrics.csv       per-fold metrics (12 rows)
        mg_T05_multirel_summary.csv       cohort × target summary (3 rows)
        mg_T06_v2_vs_mvp_vs_baselines.csv head-to-head MAGNET v2 / MVP / best baseline

    Outputs (output/figures/):
        mg_F04_pred_vs_obs_v2.png         predicted vs observed
        mg_F05_loss_curves_v2.png         per-fold loss curves
        mg_F06_v2_vs_mvp_vs_baselines.png head-to-head bar chart
        mg_F07_edge_type_counts.png       edge-type counts per fold
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy.stats import spearmanr
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Hyperparameters — identical to MVP (script 14) except edge types
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    K_DAG_PRIOR = 10
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth", "dag_prior"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]
    TARGET_COLS = ["dAs_dry_minus_wet", "dFe_dry_minus_wet", "dPO4_dry_minus_wet"]
    TARGET_NAMES = ["dAs", "dFe", "dPO4"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude"] + TARGET_COLS, how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                 + [f"is_{z}" for z in ZONE_ORDER]
                 + GEOCHEM_BASELINE
                 + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    print(f"  cohort rows: {len(df)}  features: {len(FEAT_COLS)}  "
          f"targets: {len(TARGET_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D: np.ndarray, k: int,
                          restrict_mask: np.ndarray = None) -> np.ndarray:
        """k-NN from a precomputed distance matrix. If restrict_mask[i,j]=False,
        set D[i,j]=inf (i.e. j is not a candidate neighbour for i).
        Returns symmetric edge index (2, E)."""
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        # Each row may have fewer than k valid neighbours; pad with -1 sentinels
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0:
                continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i))
            dst_list.append(nbr)
        if not src_list:
            return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list)
        dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        edges = np.unique(both.T, axis=0).T
        return edges.astype(np.int64)


    def build_multirel_edges(sub_df: pd.DataFrame,
                             feat_cols: list,
                             scaler_x: StandardScaler,
                             imp: SimpleImputer,
                             ) -> tuple[np.ndarray, np.ndarray, dict]:
        """Build multi-relational edge index (2, E) + edge_type one-hot (E, 4).
        sub_df is a CONTIGUOUSLY indexed slice (use reset_index(drop=True)).
        The provided imputer/scaler are train-fit and used to standardise the
        geochem feature space for similarity-based edge types."""
        n = len(sub_df)
        lat = sub_df["Latitude"].to_numpy()
        lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)

        # spatial — k-NN on lat/lon, no restriction
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)

        # same_depth_bin — k-NN by lat/lon restricted to same depth bin
        same_depth_mask = (depth_bins[:, None] == depth_bins[None, :])
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=same_depth_mask)

        # same_zone_geo — k-NN in standardised 16-param baseline-geochem space,
        # restricted to same zone
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE]
        G = X_std[:, geo_idx]
        # Pairwise euclidean in geochem space
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        same_zone_mask = (zones[:, None] == zones[None, :])
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=same_zone_mask)

        # dag_prior — same-zone, but similarity computed in zone-specific
        # PCMCI-parent feature subspace. Each well i uses parents[zone[i]].
        dag_src, dag_dst = [], []
        for z in ZONE_ORDER:
            idx_z = np.where(zones == z)[0]
            if len(idx_z) < 2:
                continue
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols:
                continue
            Gz = X_std[np.ix_(idx_z, parent_cols)]
            Dz = np.sqrt(((Gz[:, None, :] - Gz[None, :, :]) ** 2).sum(-1))
            np.fill_diagonal(Dz, np.inf)
            kk = min(K_DAG_PRIOR, len(idx_z) - 1)
            for li, gi in enumerate(idx_z):
                nbr = idx_z[np.argpartition(Dz[li], kth=kk - 1)[:kk]]
                dag_src.append(np.full(kk, gi))
                dag_dst.append(nbr)
        if dag_src:
            dsrc = np.concatenate(dag_src); ddst = np.concatenate(dag_dst)
            both = np.hstack([np.stack([dsrc, ddst]), np.stack([ddst, dsrc])])
            e_dag = np.unique(both.T, axis=0).T.astype(np.int64)
        else:
            e_dag = np.zeros((2, 0), dtype=np.int64)

        # Concat all edge types with one-hot edge_attr
        type_arrays = [e_spatial, e_zone, e_depth, e_dag]
        counts = {t: int(arr.shape[1]) for t, arr in zip(EDGE_TYPES, type_arrays)}
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr, counts


    # ----------------------------------------------------------------- MODEL
    class MagnetMultiRel(nn.Module):
        def __init__(self, in_dim: int, hidden: int, heads: int,
                     out_dim: int, dropout: float, edge_dim: int):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, out_dim),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        sign_acc = float(np.mean(np.sign(y_pred) == np.sign(y_true)))
        rho = (spearmanr(y_true, y_pred).statistic
               if len(np.unique(y_pred)) > 1 else np.nan)
        return {"mae": mae, "rmse": rmse, "r2": r2,
                "sign_acc": sign_acc, "spearman_rho": float(rho)}


    # ----------------------------------------------------------------- CV LOOP
    def run_fold(fold_z: str):
        train_idx_full = np.where((df["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        # Train-fit standardisers (on TR portion only)
        X_full = df[FEAT_COLS].to_numpy(dtype=float)
        Y_full = df[TARGET_COLS].to_numpy(dtype=float)
        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        sc_y = StandardScaler().fit(Y_full[tr_idx_full])
        X_std = sc_x.transform(imp.transform(X_full))
        Y_std = sc_y.transform(Y_full)

        # ---- Train graph: train+val nodes only (excludes held-out zone) ----
        train_idx_local = np.concatenate([tr_idx_full, val_idx_full])
        sub_train = df.iloc[train_idx_local].reset_index(drop=True)
        edge_train, attr_train, counts_train = build_multirel_edges(
            sub_train, FEAT_COLS, sc_x, imp,
        )
        g2l = {g: l for l, g in enumerate(train_idx_local)}
        tr_local  = np.array([g2l[i] for i in tr_idx_full])
        val_local = np.array([g2l[i] for i in val_idx_full])

        X_train_g = torch.tensor(X_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        Y_train_g = torch.tensor(Y_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        edge_train_t = torch.tensor(edge_train, dtype=torch.long, device=DEVICE)
        attr_train_t = torch.tensor(attr_train, dtype=torch.float32, device=DEVICE)
        tr_mask  = torch.zeros(len(train_idx_local), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_local]  = True
        val_mask[val_local] = True

        # ---- Inference graph: full cohort (test gets train neighbours via NN) ----
        edge_all, attr_all, counts_all = build_multirel_edges(
            df.reset_index(drop=True), FEAT_COLS, sc_x, imp,
        )
        X_all_g = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        edge_all_t = torch.tensor(edge_all, dtype=torch.long, device=DEVICE)
        attr_all_t = torch.tensor(attr_all, dtype=torch.float32, device=DEVICE)

        # ---- Train ----
        model = MagnetMultiRel(in_dim=len(FEAT_COLS), hidden=HIDDEN,
                               heads=HEADS, out_dim=len(TARGET_COLS),
                               dropout=DROPOUT, edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        loss_fn = nn.MSELoss()

        best_val = float("inf"); best_state = None; bad = 0
        train_losses, val_losses = [], []
        for epoch in range(MAX_EPOCHS):
            model.train()
            opt.zero_grad()
            out = model(X_train_g, edge_train_t, attr_train_t)
            loss_tr = loss_fn(out[tr_mask], Y_train_g[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                out = model(X_train_g, edge_train_t, attr_train_t)
                loss_val = loss_fn(out[val_mask], Y_train_g[val_mask]).item()
            train_losses.append(float(loss_tr.item()))
            val_losses.append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE:
                    break
        if best_state is not None:
            model.load_state_dict(best_state)

        # ---- Inference ----
        model.eval()
        with torch.no_grad():
            out = model(X_all_g, edge_all_t, attr_all_t).cpu().numpy()
        Y_pred_std = out[test_idx]
        Y_pred = sc_y.inverse_transform(Y_pred_std)
        Y_obs  = Y_full[test_idx]

        metrics_per_target, preds_per_target = {}, {}
        for ti, tname in enumerate(TARGET_NAMES):
            m = fold_metrics(Y_obs[:, ti], Y_pred[:, ti])
            m["n_test"] = len(test_idx)
            m["epochs_trained"] = len(train_losses)
            m["best_val_loss"] = float(best_val)
            metrics_per_target[tname] = m
            preds_per_target[tname] = (Y_obs[:, ti].copy(), Y_pred[:, ti].copy())

        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx)),
                "edge_counts_train": counts_train,
                "edge_counts_inference": counts_all}
        return metrics_per_target, preds_per_target, {"train": train_losses,
                                                       "val": val_losses}, info


    print("\n" + "=" * 72)
    print("Tier B (seasonal) — MAGNET v2 (multi-rel edges + DAG priors), LOZO")
    print("=" * 72)
    all_rows = []
    all_preds = {tn: ([], []) for tn in TARGET_NAMES}
    loss_curves = {}
    edge_counts_per_fold = {}
    for fold_z in ZONE_ORDER:
        print(f"\n  fold = held out: {fold_z}")
        m_per, p_per, lc, info = run_fold(fold_z)
        print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
              f"n_test={info['n_test']}")
        print(f"    edges (train graph): " +
              ", ".join(f"{t}={n}" for t, n in info["edge_counts_train"].items()))
        loss_curves[fold_z] = lc
        edge_counts_per_fold[fold_z] = info["edge_counts_train"]
        for tname, m in m_per.items():
            all_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                             "target": tname, "model": "MAGNET_v2",
                             "fold_zone": fold_z, **m})
            y, yp = p_per[tname]
            all_preds[tname][0].extend(y.tolist())
            all_preds[tname][1].extend(yp.tolist())
            print(f"      {tname:5s} MAE={m['mae']:.4g}  RMSE={m['rmse']:.4g}  "
                  f"R²={m['r2']:+.3f}  sign_acc={m['sign_acc']:.2f}  "
                  f"epochs={m['epochs_trained']}")


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "mg_T04_multirel_metrics.csv", index=False)
    print(f"\nWrote mg_T04_multirel_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df.groupby(
        ["cohort", "scale", "target", "model"], as_index=False)
        .agg(mae_mean=("mae", "mean"), mae_std=("mae", "std"),
             rmse_mean=("rmse", "mean"), rmse_std=("rmse", "std"),
             r2_mean=("r2", "mean"), r2_std=("r2", "std"),
             sign_acc_mean=("sign_acc", "mean"),
             spearman_mean=("spearman_rho", "mean"),
             n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "mg_T05_multirel_summary.csv", index=False)
    print(f"Wrote mg_T05_multirel_summary.csv ({len(summary)} rows)")


    # ---- Head-to-head: MAGNET v2 vs MAGNET MVP vs best Step-7 baseline ----
    bl = pd.read_csv(TABLE_DIR / "bl_T02_baseline_summary.csv")
    mvp = pd.read_csv(TABLE_DIR / "mg_T02_magnet_mvp_summary.csv")
    bl_b = bl[(bl["cohort"] == "Tier_B") & (bl["model"] != "Mean")]
    best_per_target = (bl_b.sort_values("mae_mean")
                           .groupby("target", as_index=False).first())
    h2h_rows = []
    for tn in TARGET_NAMES:
        bl_row  = best_per_target[best_per_target["target"] == tn].iloc[0]
        mvp_row = mvp[mvp["target"] == tn].iloc[0]
        v2_row  = summary[summary["target"] == tn].iloc[0]
        h2h_rows.append({
            "cohort": "Tier_B", "scale": "seasonal", "target": tn,
            "best_baseline_model": bl_row["model"],
            "baseline_mae": float(bl_row["mae_mean"]),
            "baseline_r2":  float(bl_row["r2_mean"]),
            "mvp_mae": float(mvp_row["mae_mean"]),
            "mvp_r2":  float(mvp_row["r2_mean"]),
            "v2_mae":  float(v2_row["mae_mean"]),
            "v2_r2":   float(v2_row["r2_mean"]),
            "v2_minus_mvp_mae_pct": (float(v2_row["mae_mean"])
                                     - float(mvp_row["mae_mean"]))
                                    / float(mvp_row["mae_mean"]) * 100.0,
            "v2_minus_baseline_mae_pct": (float(v2_row["mae_mean"])
                                           - float(bl_row["mae_mean"]))
                                         / float(bl_row["mae_mean"]) * 100.0,
            "v2_minus_baseline_r2": (float(v2_row["r2_mean"])
                                      - float(bl_row["r2_mean"])),
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T06_v2_vs_mvp_vs_baselines.csv", index=False)
    print(f"Wrote mg_T06_v2_vs_mvp_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F04 — pred vs obs (MAGNET v2)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for c, tn in enumerate(TARGET_NAMES):
        ax = axes[c]
        y_o, y_p = np.asarray(all_preds[tn][0]), np.asarray(all_preds[tn][1])
        ax.scatter(y_o, y_p, s=8, alpha=0.4, color="#4daf4a", edgecolor="none")
        lim_lo = float(min(y_o.min(), y_p.min()))
        lim_hi = float(max(y_o.max(), y_p.max()))
        ax.plot([lim_lo, lim_hi], [lim_lo, lim_hi], color="black", lw=0.8, ls="--")
        ax.axhline(0, color="grey", lw=0.4, ls=":")
        ax.axvline(0, color="grey", lw=0.4, ls=":")
        s = summary[summary["target"] == tn].iloc[0]
        ax.set_xlabel("observed Δ", fontsize=9)
        ax.set_ylabel("MAGNET v2 predicted Δ", fontsize=9)
        ax.set_title(f"Tier B seasonal — {tn}\n"
                     f"MAE={s['mae_mean']:.3g}  R²={s['r2_mean']:+.3f}",
                     fontsize=10)
    fig.suptitle("MAGNET v2 (multi-rel edges + DAG priors) — pred vs obs (LOZO)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F04_pred_vs_obs_v2.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F04_pred_vs_obs_v2.png")

    # F05 — loss curves per fold
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    for i, fold_z in enumerate(ZONE_ORDER):
        ax = axes[i // 2, i % 2]
        lc = loss_curves[fold_z]
        ax.plot(lc["train"], label="train", color="#4daf4a", lw=1.2)
        ax.plot(lc["val"],   label="val",   color="#e41a1c", lw=1.2)
        ax.set_title(f"held out: {fold_z}", fontsize=10)
        ax.set_xlabel("epoch", fontsize=9)
        ax.set_ylabel("MSE (z-scored)", fontsize=9)
        ax.legend(fontsize=8)
    fig.suptitle("MAGNET v2 — train / val loss per LOZO fold",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F05_loss_curves_v2.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F05_loss_curves_v2.png")

    # F06 — head-to-head bar chart (3 panels: baseline / MVP / v2)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    x = np.arange(len(TARGET_NAMES))
    w = 0.27
    mae_bl = [h2h.loc[h2h["target"] == t, "baseline_mae"].iloc[0] for t in TARGET_NAMES]
    mae_mvp = [h2h.loc[h2h["target"] == t, "mvp_mae"].iloc[0] for t in TARGET_NAMES]
    mae_v2  = [h2h.loc[h2h["target"] == t, "v2_mae"].iloc[0]  for t in TARGET_NAMES]
    r2_bl  = [h2h.loc[h2h["target"] == t, "baseline_r2"].iloc[0] for t in TARGET_NAMES]
    r2_mvp = [h2h.loc[h2h["target"] == t, "mvp_r2"].iloc[0] for t in TARGET_NAMES]
    r2_v2  = [h2h.loc[h2h["target"] == t, "v2_r2"].iloc[0]  for t in TARGET_NAMES]

    ax = axes[0]
    ax.bar(x - w, mae_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     mae_mvp, w, label="MAGNET MVP", color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w, mae_v2,  w, label="MAGNET v2", color="#4daf4a",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("MAE (LOZO mean)")
    ax.set_title("MAE: lower is better")
    ax.legend(fontsize=9)

    ax = axes[1]
    ax.axhline(0, color="grey", lw=0.4)
    ax.bar(x - w, r2_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     r2_mvp, w, label="MAGNET MVP", color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w, r2_v2,  w, label="MAGNET v2", color="#4daf4a",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("R² (LOZO mean)")
    ax.set_title("R²: higher is better")
    ax.legend(fontsize=9)

    fig.suptitle("MAGNET v2 (multi-rel + DAG priors) vs MVP vs best baseline",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F06_v2_vs_mvp_vs_baselines.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F06_v2_vs_mvp_vs_baselines.png")

    # F07 — edge-type counts per fold (sanity that DAG priors fired)
    fig, ax = plt.subplots(1, 1, figsize=(9, 5))
    folds = list(edge_counts_per_fold.keys())
    for ti, t in enumerate(EDGE_TYPES):
        counts = [edge_counts_per_fold[f].get(t, 0) for f in folds]
        ax.bar(np.arange(len(folds)) + ti * 0.18, counts, 0.18,
               label=t, edgecolor="black", linewidth=0.5)
    ax.set_xticks(np.arange(len(folds)) + 0.18 * (NUM_EDGE_TYPES - 1) / 2)
    ax.set_xticklabels(folds, rotation=20, ha="right", fontsize=9)
    ax.set_ylabel("edges in train graph (post-symmetrise)")
    ax.legend(fontsize=8)
    ax.set_title("MAGNET v2 — edge-type counts per LOZO fold")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F07_edge_type_counts.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F07_edge_type_counts.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: MAGNET v2 vs MVP vs best Step-7 baseline (Tier B seasonal)")
    print("=" * 72)
    print(h2h[["target", "best_baseline_model", "baseline_mae",
               "mvp_mae", "v2_mae", "v2_minus_mvp_mae_pct",
               "baseline_r2", "mvp_r2", "v2_r2", "v2_minus_baseline_r2"]]
          .round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 16 [deprecated] — MAGNET zone-context regression
# source: scripts/16_magnet_zonal_attn.py
# ----------------------------------------------------------------------------
def step_16():
    """
    Paper 4 / Step 8c — MAGNET v3: zone-conditional attention done right.

    Diagnosis from v2 (script 15): the `dag_prior` edge type encodes
    zone-specific semantics (Z1=Fe/pH/Eh-similarity; Z2=EC/TDS/HCO3/Cl;
    Z3=HCO3/PO4; Z4=PO4/pH/Fe). Under LOZO the held-out zone's dag_prior
    edges look statistically different from the trained-on dag_prior edges,
    and the GAT collapses on Δ-As (Z3 fold R²=-0.90 in v2).

    v3 fix:
        1. DROP dag_prior edges (keep spatial / same_zone_geo / same_depth
           only; 3 edge types -> 3-dim edge_attr one-hot).
        2. ADD continuous zone-context node features: for each LOZO fold,
           compute the centroid of each TRAIN zone in standardised
           PCMCI-parent geochem space, then add to every node 3 new
           features = z-scored Euclidean distance from this well to each
           train-zone centroid. These features are continuous functions
           of the node's geochem -> computable and meaningful for the
           held-out zone too (no per-zone learnable parameter that
           collapses on held-out data).

    Same architecture, training, eval as v2 — only the edges and node
    features change, so the diff to v2 is attributable.

    Outputs (output/tables/):
        mg_T07_zonal_metrics.csv               per-fold metrics (12 rows)
        mg_T08_zonal_summary.csv               cohort × target summary (3 rows)
        mg_T09_v3_vs_v2_vs_mvp_vs_baselines.csv   four-way head-to-head

    Outputs (output/figures/):
        mg_F08_pred_vs_obs_v3.png              MAGNET v3 pred vs obs
        mg_F09_loss_curves_v3.png              loss curves per fold
        mg_F10_v3_vs_v2_vs_mvp_vs_baselines.png  bar chart MAE / R²
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy.stats import spearmanr
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    # Zone-specific PCMCI parents (from paper4_architecture.txt)
    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }

    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    TARGET_COLS = ["dAs_dry_minus_wet", "dFe_dry_minus_wet", "dPO4_dry_minus_wet"]
    TARGET_NAMES = ["dAs", "dFe", "dPO4"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude"] + TARGET_COLS, how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE
                      + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    print(f"  cohort rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}  "
          f"targets: {len(TARGET_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D: np.ndarray, k: int,
                          restrict_mask: np.ndarray = None) -> np.ndarray:
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0:
                continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i))
            dst_list.append(nbr)
        if not src_list:
            return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list)
        dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        edges = np.unique(both.T, axis=0).T
        return edges.astype(np.int64)


    def build_edges(sub_df: pd.DataFrame,
                    feat_cols: list,
                    scaler_x: StandardScaler,
                    imp: SimpleImputer,
                    ) -> tuple[np.ndarray, np.ndarray, dict]:
        """3-edge-type construction (spatial / same_zone_geo / same_depth).
           Drops dag_prior from v2."""
        n = len(sub_df)
        lat = sub_df["Latitude"].to_numpy()
        lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)

        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))

        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE
                   if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))

        type_arrays = [e_spatial, e_zone, e_depth]
        counts = {t: int(arr.shape[1]) for t, arr in zip(EDGE_TYPES, type_arrays)}
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr, counts


    def compute_zone_distance_features(df_full: pd.DataFrame,
                                        train_zone_list: list,
                                        train_idx: np.ndarray,
                                        imp: SimpleImputer,
                                        scaler_x: StandardScaler,
                                        feat_cols: list) -> np.ndarray:
        """For each TRAIN zone, compute the centroid in standardised
        PCMCI-parent geochem space (parents per `DAG_PARENTS`). Then for
        every node in df_full, return distance to each train-zone centroid.
        Returns shape (n_full, len(train_zone_list))."""
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols:
                continue
            # Centroid: mean over training rows IN this zone
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0:
                continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetZonal(nn.Module):
        def __init__(self, in_dim: int, hidden: int, heads: int,
                     out_dim: int, dropout: float, edge_dim: int):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, out_dim),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        sign_acc = float(np.mean(np.sign(y_pred) == np.sign(y_true)))
        rho = (spearmanr(y_true, y_pred).statistic
               if len(np.unique(y_pred)) > 1 else np.nan)
        return {"mae": mae, "rmse": rmse, "r2": r2,
                "sign_acc": sign_acc, "spearman_rho": float(rho)}


    # ----------------------------------------------------------------- CV LOOP
    def run_fold(fold_z: str):
        train_idx_full = np.where((df["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        # Standardisers fit on TR portion only, on BASE features
        X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
        Y_full = df[TARGET_COLS].to_numpy(dtype=float)
        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        sc_y = StandardScaler().fit(Y_full[tr_idx_full])
        X_std_base = sc_x.transform(imp.transform(X_full))

        # Zone-context features: distance from each TRAIN zone's centroid in
        # PCMCI-parent space
        train_zones = [z for z in ZONE_ORDER if z != fold_z]
        Z_dist = compute_zone_distance_features(
            df, train_zones, tr_idx_full, imp, sc_x, BASE_FEAT_COLS,
        )
        # Standardise the new features using train-portion stats
        sc_z = StandardScaler().fit(Z_dist[tr_idx_full])
        Z_std = sc_z.transform(Z_dist)

        # Final node-feature matrix = standardised base + standardised zone dists
        X_std = np.hstack([X_std_base, Z_std])
        in_dim = X_std.shape[1]
        Y_std = sc_y.transform(Y_full)

        # ---- Train graph ----
        train_idx_local = np.concatenate([tr_idx_full, val_idx_full])
        sub_train = df.iloc[train_idx_local].reset_index(drop=True)
        edge_train, attr_train, counts_train = build_edges(
            sub_train, BASE_FEAT_COLS, sc_x, imp,
        )
        g2l = {g: l for l, g in enumerate(train_idx_local)}
        tr_local  = np.array([g2l[i] for i in tr_idx_full])
        val_local = np.array([g2l[i] for i in val_idx_full])

        X_train_g = torch.tensor(X_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        Y_train_g = torch.tensor(Y_std[train_idx_local], dtype=torch.float32, device=DEVICE)
        edge_train_t = torch.tensor(edge_train, dtype=torch.long, device=DEVICE)
        attr_train_t = torch.tensor(attr_train, dtype=torch.float32, device=DEVICE)
        tr_mask  = torch.zeros(len(train_idx_local), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_local]  = True
        val_mask[val_local] = True

        # ---- Inference graph (full cohort) ----
        edge_all, attr_all, counts_all = build_edges(
            df.reset_index(drop=True), BASE_FEAT_COLS, sc_x, imp,
        )
        X_all_g = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        edge_all_t = torch.tensor(edge_all, dtype=torch.long, device=DEVICE)
        attr_all_t = torch.tensor(attr_all, dtype=torch.float32, device=DEVICE)

        # ---- Train ----
        model = MagnetZonal(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                            out_dim=len(TARGET_COLS), dropout=DROPOUT,
                            edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        loss_fn = nn.MSELoss()

        best_val = float("inf"); best_state = None; bad = 0
        train_losses, val_losses = [], []
        for epoch in range(MAX_EPOCHS):
            model.train()
            opt.zero_grad()
            out = model(X_train_g, edge_train_t, attr_train_t)
            loss_tr = loss_fn(out[tr_mask], Y_train_g[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                out = model(X_train_g, edge_train_t, attr_train_t)
                loss_val = loss_fn(out[val_mask], Y_train_g[val_mask]).item()
            train_losses.append(float(loss_tr.item()))
            val_losses.append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE:
                    break
        if best_state is not None:
            model.load_state_dict(best_state)

        model.eval()
        with torch.no_grad():
            out = model(X_all_g, edge_all_t, attr_all_t).cpu().numpy()
        Y_pred_std = out[test_idx]
        Y_pred = sc_y.inverse_transform(Y_pred_std)
        Y_obs  = Y_full[test_idx]

        metrics_per_target, preds_per_target = {}, {}
        for ti, tname in enumerate(TARGET_NAMES):
            m = fold_metrics(Y_obs[:, ti], Y_pred[:, ti])
            m["n_test"] = len(test_idx)
            m["epochs_trained"] = len(train_losses)
            m["best_val_loss"] = float(best_val)
            metrics_per_target[tname] = m
            preds_per_target[tname] = (Y_obs[:, ti].copy(), Y_pred[:, ti].copy())

        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx)),
                "n_features": int(in_dim),
                "edge_counts_train": counts_train}
        return metrics_per_target, preds_per_target, {"train": train_losses,
                                                       "val": val_losses}, info


    print("\n" + "=" * 72)
    print("Tier B (seasonal) — MAGNET v3 (zone-context features), LOZO")
    print("=" * 72)
    all_rows = []
    all_preds = {tn: ([], []) for tn in TARGET_NAMES}
    loss_curves = {}
    for fold_z in ZONE_ORDER:
        print(f"\n  fold = held out: {fold_z}")
        m_per, p_per, lc, info = run_fold(fold_z)
        print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
              f"n_test={info['n_test']}  in_dim={info['n_features']}")
        print(f"    edges (train graph): " +
              ", ".join(f"{t}={n}" for t, n in info["edge_counts_train"].items()))
        loss_curves[fold_z] = lc
        for tname, m in m_per.items():
            all_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                             "target": tname, "model": "MAGNET_v3",
                             "fold_zone": fold_z, **m})
            y, yp = p_per[tname]
            all_preds[tname][0].extend(y.tolist())
            all_preds[tname][1].extend(yp.tolist())
            print(f"      {tname:5s} MAE={m['mae']:.4g}  RMSE={m['rmse']:.4g}  "
                  f"R²={m['r2']:+.3f}  sign_acc={m['sign_acc']:.2f}  "
                  f"epochs={m['epochs_trained']}")


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "mg_T07_zonal_metrics.csv", index=False)
    print(f"\nWrote mg_T07_zonal_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df.groupby(
        ["cohort", "scale", "target", "model"], as_index=False)
        .agg(mae_mean=("mae", "mean"), mae_std=("mae", "std"),
             rmse_mean=("rmse", "mean"), rmse_std=("rmse", "std"),
             r2_mean=("r2", "mean"), r2_std=("r2", "std"),
             sign_acc_mean=("sign_acc", "mean"),
             spearman_mean=("spearman_rho", "mean"),
             n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "mg_T08_zonal_summary.csv", index=False)
    print(f"Wrote mg_T08_zonal_summary.csv ({len(summary)} rows)")


    # ---- Four-way head-to-head: v3 / v2 / MVP / best baseline ----
    bl  = pd.read_csv(TABLE_DIR / "bl_T02_baseline_summary.csv")
    mvp = pd.read_csv(TABLE_DIR / "mg_T02_magnet_mvp_summary.csv")
    v2  = pd.read_csv(TABLE_DIR / "mg_T05_multirel_summary.csv")
    bl_b = bl[(bl["cohort"] == "Tier_B") & (bl["model"] != "Mean")]
    best_per_target = (bl_b.sort_values("mae_mean")
                           .groupby("target", as_index=False).first())
    h2h_rows = []
    for tn in TARGET_NAMES:
        bl_row  = best_per_target[best_per_target["target"] == tn].iloc[0]
        mvp_row = mvp[mvp["target"] == tn].iloc[0]
        v2_row  = v2[v2["target"] == tn].iloc[0]
        v3_row  = summary[summary["target"] == tn].iloc[0]
        h2h_rows.append({
            "cohort": "Tier_B", "scale": "seasonal", "target": tn,
            "best_baseline_model": bl_row["model"],
            "baseline_mae": float(bl_row["mae_mean"]),
            "baseline_r2":  float(bl_row["r2_mean"]),
            "mvp_mae": float(mvp_row["mae_mean"]),
            "mvp_r2":  float(mvp_row["r2_mean"]),
            "v2_mae":  float(v2_row["mae_mean"]),
            "v2_r2":   float(v2_row["r2_mean"]),
            "v3_mae":  float(v3_row["mae_mean"]),
            "v3_r2":   float(v3_row["r2_mean"]),
            "v3_minus_v2_mae_pct":   (float(v3_row["mae_mean"])
                                       - float(v2_row["mae_mean"]))
                                      / float(v2_row["mae_mean"]) * 100.0,
            "v3_minus_mvp_mae_pct":  (float(v3_row["mae_mean"])
                                       - float(mvp_row["mae_mean"]))
                                      / float(mvp_row["mae_mean"]) * 100.0,
            "v3_minus_baseline_mae_pct": (float(v3_row["mae_mean"])
                                           - float(bl_row["mae_mean"]))
                                          / float(bl_row["mae_mean"]) * 100.0,
            "v3_minus_baseline_r2": (float(v3_row["r2_mean"])
                                      - float(bl_row["r2_mean"])),
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T09_v3_vs_v2_vs_mvp_vs_baselines.csv", index=False)
    print(f"Wrote mg_T09_v3_vs_v2_vs_mvp_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F08
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for c, tn in enumerate(TARGET_NAMES):
        ax = axes[c]
        y_o, y_p = np.asarray(all_preds[tn][0]), np.asarray(all_preds[tn][1])
        ax.scatter(y_o, y_p, s=8, alpha=0.4, color="#984ea3", edgecolor="none")
        lim_lo = float(min(y_o.min(), y_p.min()))
        lim_hi = float(max(y_o.max(), y_p.max()))
        ax.plot([lim_lo, lim_hi], [lim_lo, lim_hi], color="black", lw=0.8, ls="--")
        ax.axhline(0, color="grey", lw=0.4, ls=":")
        ax.axvline(0, color="grey", lw=0.4, ls=":")
        s = summary[summary["target"] == tn].iloc[0]
        ax.set_xlabel("observed Δ", fontsize=9)
        ax.set_ylabel("MAGNET v3 predicted Δ", fontsize=9)
        ax.set_title(f"Tier B seasonal — {tn}\n"
                     f"MAE={s['mae_mean']:.3g}  R²={s['r2_mean']:+.3f}",
                     fontsize=10)
    fig.suptitle("MAGNET v3 (zone-context features) — pred vs obs (LOZO)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F08_pred_vs_obs_v3.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F08_pred_vs_obs_v3.png")

    # F09
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    for i, fold_z in enumerate(ZONE_ORDER):
        ax = axes[i // 2, i % 2]
        lc = loss_curves[fold_z]
        ax.plot(lc["train"], label="train", color="#984ea3", lw=1.2)
        ax.plot(lc["val"],   label="val",   color="#e41a1c", lw=1.2)
        ax.set_title(f"held out: {fold_z}", fontsize=10)
        ax.set_xlabel("epoch", fontsize=9)
        ax.set_ylabel("MSE (z-scored)", fontsize=9)
        ax.legend(fontsize=8)
    fig.suptitle("MAGNET v3 — train / val loss per LOZO fold",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F09_loss_curves_v3.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F09_loss_curves_v3.png")

    # F10 — four-way head-to-head
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    x = np.arange(len(TARGET_NAMES))
    w = 0.20
    mae_bl  = [h2h.loc[h2h["target"] == t, "baseline_mae"].iloc[0] for t in TARGET_NAMES]
    mae_mvp = [h2h.loc[h2h["target"] == t, "mvp_mae"].iloc[0]      for t in TARGET_NAMES]
    mae_v2  = [h2h.loc[h2h["target"] == t, "v2_mae"].iloc[0]       for t in TARGET_NAMES]
    mae_v3  = [h2h.loc[h2h["target"] == t, "v3_mae"].iloc[0]       for t in TARGET_NAMES]
    r2_bl   = [h2h.loc[h2h["target"] == t, "baseline_r2"].iloc[0]  for t in TARGET_NAMES]
    r2_mvp  = [h2h.loc[h2h["target"] == t, "mvp_r2"].iloc[0]       for t in TARGET_NAMES]
    r2_v2   = [h2h.loc[h2h["target"] == t, "v2_r2"].iloc[0]        for t in TARGET_NAMES]
    r2_v3   = [h2h.loc[h2h["target"] == t, "v3_r2"].iloc[0]        for t in TARGET_NAMES]

    ax = axes[0]
    ax.bar(x - 1.5*w, mae_bl,  w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x - 0.5*w, mae_mvp, w, label="MAGNET MVP",   color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + 0.5*w, mae_v2,  w, label="MAGNET v2",    color="#4daf4a",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + 1.5*w, mae_v3,  w, label="MAGNET v3",    color="#984ea3",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("MAE (LOZO mean)")
    ax.set_title("MAE: lower is better")
    ax.legend(fontsize=8)

    ax = axes[1]
    ax.axhline(0, color="grey", lw=0.4)
    ax.bar(x - 1.5*w, r2_bl,  w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x - 0.5*w, r2_mvp, w, label="MAGNET MVP",   color="#377eb8",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + 0.5*w, r2_v2,  w, label="MAGNET v2",    color="#4daf4a",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + 1.5*w, r2_v3,  w, label="MAGNET v3",    color="#984ea3",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(TARGET_NAMES)
    ax.set_ylabel("R² (LOZO mean)")
    ax.set_title("R²: higher is better")
    ax.legend(fontsize=8)

    fig.suptitle("MAGNET v3 vs v2 vs MVP vs best baseline (Tier B seasonal LOZO)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F10_v3_vs_v2_vs_mvp_vs_baselines.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F10_v3_vs_v2_vs_mvp_vs_baselines.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: v3 vs v2 vs MVP vs best baseline (Tier B seasonal)")
    print("=" * 72)
    print(h2h[["target", "best_baseline_model", "baseline_mae",
               "mvp_mae", "v2_mae", "v3_mae",
               "v3_minus_v2_mae_pct", "v3_minus_baseline_mae_pct",
               "baseline_r2", "mvp_r2", "v2_r2", "v3_r2"]]
          .round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 17 [deprecated] — MAGNET multi-tier B->A pretrain (pretrain hurt)
# source: scripts/17_magnet_multitier.py
# ----------------------------------------------------------------------------
def step_17():
    """
    Paper 4 / Step 8d — MAGNET v4: multi-tier training (Tier B → Tier A).

    v3 architecture (zone-context features, 3-edge-type GATv2) is held fixed.
    Only the training schedule changes:

        PRETRAIN  on Tier B seasonal (n=865, all zones, no held-out zone).
                  Targets: ΔAs / ΔFe / ΔPO4 (dry − wet).

        FINETUNE  per Tier A LOZO fold. Tier A has 227 wells × 4 zones with
                  both ΔXxx_seasonal AND ΔXxx_decadal for As/Fe/PO4.
                  6-target head; NaN-masked MSE so wells missing 2012 baseline
                  don't contribute to decadal-loss but still contribute to
                  seasonal-loss.

    ABLATION: per fold also train the SAME architecture from scratch on
    Tier A only (no Tier-B pretrain). This isolates the contribution of
    the multi-tier pretrain.

    Eval: per Tier A LOZO fold on held-out zone, separately for
           {seasonal, decadal} × {dAs, dFe, dPO4} = 6 metrics.

    NB: Tier A LOZO test folds are small (Z1=123, Z2=64, Z3=23, Z4=17);
    per-fold metrics will be noisy and concatenated-LOZO scatter plots
    are the better visual.

    Outputs (output/tables/):
        mg_T10_multitier_metrics.csv           per-fold per-target per-model
        mg_T11_multitier_summary.csv           cohort × target × model summary
        mg_T12_multitier_vs_baselines.csv      head-to-head vs Step-7 baselines

    Outputs (output/figures/):
        mg_F11_multitier_pred_vs_obs.png      multitier pred vs obs (6 panels)
        mg_F12_multitier_loss_curves.png       pretrain + per-fold finetune curves
        mg_F13_multitier_vs_ablation.png      multitier vs from-scratch (bar chart)
    """
    from pathlib import Path
    import sys
    import warnings
    import copy

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from scipy.stats import spearmanr
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # ---- Same hyperparameters as v3 ----
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR_PRETRAIN = 1e-3
    LR_FINETUNE = 5e-4
    WEIGHT_DECAY = 1e-4
    PRETRAIN_EPOCHS = 200
    FINETUNE_MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]
    TARGET_PARAMS = ["As", "Fe", "PO4"]
    N_PARAMS = len(TARGET_PARAMS)


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + Tier A + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    tier_a = pd.read_parquet(PROCESSED_DIR / "tier_A_three_epoch_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    GEOCHEM_BASELINE_B = [f"{p}_wet"  for p in GEOCHEM_PARAMS]   # Tier B baseline
    GEOCHEM_BASELINE_A = [f"{p}_wet"  for p in GEOCHEM_PARAMS]   # Tier A seasonal baseline

    # Tier A: build a unified node-feature schema that matches Tier B's wet-baseline
    # (same column names) plus zone one-hot plus drivers.
    TARGET_SEAS_COLS = [f"d{p}_dry_minus_wet" for p in TARGET_PARAMS]   # Tier B
    TARGET_SEAS_COLS_A = [f"d{p}_seasonal"   for p in TARGET_PARAMS]   # Tier A
    TARGET_DEC_COLS_A  = [f"d{p}_decadal"    for p in TARGET_PARAMS]


    def prep_tier_b():
        df = tier_b.merge(
            drv[["well_id"] + DRV_SEASONAL],
            left_on="ID_norm_p4", right_on="well_id", how="inner",
        )
        df = df[df["Zone"].isin(ZONE_ORDER)].copy()
        df = df.dropna(subset=["Latitude", "Longitude"] + TARGET_SEAS_COLS, how="any")
        df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
        for z in ZONE_ORDER:
            df[f"is_{z}"] = (df["Zone"] == z).astype(int)
        return df.reset_index(drop=True)


    def prep_tier_a():
        df = tier_a.merge(
            drv[["well_id"] + DRV_SEASONAL],
            left_on="ID_norm_p4", right_on="well_id", how="inner",
        )
        df = df[df["Zone"].isin(ZONE_ORDER)].copy()
        # Require coords + at least seasonal targets present (decadal can be NaN)
        df = df.dropna(subset=["Latitude", "Longitude"] + TARGET_SEAS_COLS_A, how="any")
        df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
        # Tier A doesn't carry Depth_bin; derive via the project's standard bins
        df["Depth_bin"] = pd.cut(df["Depth_m"], bins=DEPTH_BINS,
                                  labels=DEPTH_LABELS, include_lowest=True)
        df["Depth_bin"] = df["Depth_bin"].astype(str).where(
            df["Depth_bin"].notna(), other="Unknown")
        for z in ZONE_ORDER:
            df[f"is_{z}"] = (df["Zone"] == z).astype(int)
        return df.reset_index(drop=True)


    df_b = prep_tier_b()
    df_a = prep_tier_a()

    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE_B
                      + DRV_SEASONAL)

    print(f"  Tier B: rows={len(df_b)}  base features={len(BASE_FEAT_COLS)}")
    print(f"  Tier A: rows={len(df_a)}  zones={df_a['Zone'].value_counts().to_dict()}")
    print(f"  Tier A decadal-NaN per target: " +
          ", ".join(f"{c}={df_a[c].isna().sum()}" for c in TARGET_DEC_COLS_A))


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D: np.ndarray, k: int,
                          restrict_mask: np.ndarray = None) -> np.ndarray:
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0:
                continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i))
            dst_list.append(nbr)
        if not src_list:
            return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list)
        dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        edges = np.unique(both.T, axis=0).T
        return edges.astype(np.int64)


    def build_edges(sub_df: pd.DataFrame, feat_cols: list,
                    scaler_x: StandardScaler, imp: SimpleImputer):
        n = len(sub_df)
        lat = sub_df["Latitude"].to_numpy()
        lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE_B
                   if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full: pd.DataFrame,
                                        train_zone_list: list,
                                        train_idx: np.ndarray,
                                        imp: SimpleImputer,
                                        scaler_x: StandardScaler,
                                        feat_cols: list) -> np.ndarray:
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols:
                continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0:
                continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetEncoder(nn.Module):
        """Shared encoder: in_dim -> hidden via 2-layer GATv2 + LayerNorm.
        Heads are attached separately so we can swap them between pretrain
        (3-out, seasonal-only) and finetune (6-out, seasonal+decadal)."""
        def __init__(self, in_dim, hidden, heads, dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return h


    def make_head(hidden, out_dim, dropout):
        return nn.Sequential(
            nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(hidden, out_dim),
        )


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true, y_pred):
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        sign_acc = float(np.mean(np.sign(y_pred) == np.sign(y_true)))
        rho = (spearmanr(y_true, y_pred).statistic
               if len(np.unique(y_pred)) > 1 else np.nan)
        return {"mae": mae, "rmse": rmse, "r2": r2,
                "sign_acc": sign_acc, "spearman_rho": float(rho)}


    # ----------------------------------------------------------------- PRETRAIN ON TIER B
    print("\n" + "=" * 72)
    print("PRETRAIN: MAGNET v3 architecture on Tier B (seasonal Δ, all zones)")
    print("=" * 72)

    # Train/val split (no LOZO during pretrain)
    n_b = len(df_b)
    perm_b = rng.permutation(n_b)
    n_val_b = max(1, int(VAL_FRAC * n_b))
    val_idx_b = perm_b[:n_val_b]
    tr_idx_b  = perm_b[n_val_b:]

    X_b_full = df_b[BASE_FEAT_COLS].to_numpy(dtype=float)
    Y_b_full = df_b[TARGET_SEAS_COLS].to_numpy(dtype=float)
    imp_b  = SimpleImputer(strategy="median").fit(X_b_full[tr_idx_b])
    sc_x_b = StandardScaler().fit(imp_b.transform(X_b_full[tr_idx_b]))
    sc_y_b = StandardScaler().fit(Y_b_full[tr_idx_b])
    X_b_std_base = sc_x_b.transform(imp_b.transform(X_b_full))
    Y_b_std = sc_y_b.transform(Y_b_full)

    # Zone-context features (uses ALL 4 zones during pretrain)
    Z_b_dist = compute_zone_distance_features(df_b, ZONE_ORDER, tr_idx_b,
                                                imp_b, sc_x_b, BASE_FEAT_COLS)
    sc_z_b = StandardScaler().fit(Z_b_dist[tr_idx_b])
    Z_b_std = sc_z_b.transform(Z_b_dist)
    X_b_std = np.hstack([X_b_std_base, Z_b_std])
    PRETRAIN_IN_DIM = X_b_std.shape[1]

    edge_b, attr_b = build_edges(df_b, BASE_FEAT_COLS, sc_x_b, imp_b)
    X_b_t = torch.tensor(X_b_std, dtype=torch.float32, device=DEVICE)
    Y_b_t = torch.tensor(Y_b_std, dtype=torch.float32, device=DEVICE)
    edge_b_t = torch.tensor(edge_b, dtype=torch.long, device=DEVICE)
    attr_b_t = torch.tensor(attr_b, dtype=torch.float32, device=DEVICE)
    tr_mask_b = torch.zeros(n_b, dtype=torch.bool, device=DEVICE)
    val_mask_b = torch.zeros_like(tr_mask_b)
    tr_mask_b[tr_idx_b] = True
    val_mask_b[val_idx_b] = True

    encoder = MagnetEncoder(in_dim=PRETRAIN_IN_DIM, hidden=HIDDEN, heads=HEADS,
                             dropout=DROPOUT, edge_dim=NUM_EDGE_TYPES).to(DEVICE)
    head_pre = make_head(HIDDEN, N_PARAMS, DROPOUT).to(DEVICE)
    opt = torch.optim.AdamW(list(encoder.parameters()) + list(head_pre.parameters()),
                             lr=LR_PRETRAIN, weight_decay=WEIGHT_DECAY)
    loss_fn = nn.MSELoss()

    best_val = float("inf"); best_state = None; bad = 0
    pretrain_curves = {"train": [], "val": []}
    for epoch in range(PRETRAIN_EPOCHS):
        encoder.train(); head_pre.train()
        opt.zero_grad()
        h = encoder(X_b_t, edge_b_t, attr_b_t)
        out = head_pre(h)
        loss_tr = loss_fn(out[tr_mask_b], Y_b_t[tr_mask_b])
        loss_tr.backward()
        torch.nn.utils.clip_grad_norm_(encoder.parameters(), 5.0)
        opt.step()
        encoder.eval(); head_pre.eval()
        with torch.no_grad():
            h = encoder(X_b_t, edge_b_t, attr_b_t)
            out = head_pre(h)
            loss_val = loss_fn(out[val_mask_b], Y_b_t[val_mask_b]).item()
        pretrain_curves["train"].append(float(loss_tr.item()))
        pretrain_curves["val"].append(float(loss_val))
        if loss_val < best_val - 1e-5:
            best_val = loss_val
            best_state = copy.deepcopy(encoder.state_dict())
            bad = 0
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    encoder.load_state_dict(best_state)
    print(f"  pretrain done: epochs={len(pretrain_curves['train'])}  "
          f"best_val={best_val:.4f}")
    PRETRAINED_ENCODER_STATE = copy.deepcopy(encoder.state_dict())


    # ----------------------------------------------------------------- FINETUNE ON TIER A LOZO
    def run_finetune_fold(fold_z: str, use_pretrain: bool):
        train_idx_full = np.where((df_a["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df_a["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        X_full = df_a[BASE_FEAT_COLS].to_numpy(dtype=float)
        Y_seas = df_a[TARGET_SEAS_COLS_A].to_numpy(dtype=float)   # always present
        Y_dec  = df_a[TARGET_DEC_COLS_A].to_numpy(dtype=float)    # may have NaN

        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        # Standardise targets using TR-portion stats (NaN-safe via pandas)
        sc_y_seas = StandardScaler().fit(Y_seas[tr_idx_full])
        Y_seas_std = sc_y_seas.transform(Y_seas)
        # Decadal: fit on non-NaN train rows for each target column
        Y_dec_std = np.full_like(Y_dec, np.nan, dtype=float)
        dec_means = np.zeros(N_PARAMS); dec_scales = np.ones(N_PARAMS)
        for j in range(N_PARAMS):
            valid = ~np.isnan(Y_dec[tr_idx_full, j])
            if valid.sum() > 1:
                v = Y_dec[tr_idx_full, j][valid]
                dec_means[j] = float(np.mean(v))
                dec_scales[j] = float(np.std(v) or 1.0)
            Y_dec_std[:, j] = (Y_dec[:, j] - dec_means[j]) / dec_scales[j]
        X_std_base = sc_x.transform(imp.transform(X_full))

        train_zones = [z for z in ZONE_ORDER if z != fold_z]
        Z_dist = compute_zone_distance_features(df_a, train_zones, tr_idx_full,
                                                  imp, sc_x, BASE_FEAT_COLS)
        sc_z = StandardScaler().fit(Z_dist[tr_idx_full])
        Z_std = sc_z.transform(Z_dist)
        X_std = np.hstack([X_std_base, Z_std])

        # Tier A in_dim may differ from pretrain (3 train zones vs 4). Pad with
        # zeros if shorter.
        n_zone_feats = X_std.shape[1] - len(BASE_FEAT_COLS)
        expected = PRETRAIN_IN_DIM
        if X_std.shape[1] < expected:
            X_std = np.hstack([X_std,
                                np.zeros((X_std.shape[0],
                                          expected - X_std.shape[1]),
                                         dtype=np.float32)])
        elif X_std.shape[1] > expected:
            X_std = X_std[:, :expected]

        edge_a, attr_a = build_edges(df_a, BASE_FEAT_COLS, sc_x, imp)
        X_a_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        edge_a_t = torch.tensor(edge_a, dtype=torch.long, device=DEVICE)
        attr_a_t = torch.tensor(attr_a, dtype=torch.float32, device=DEVICE)

        # Concatenate seasonal+decadal targets => 6 columns
        Y_all = np.hstack([Y_seas_std, Y_dec_std])
        Y_all_t = torch.tensor(Y_all, dtype=torch.float32, device=DEVICE)
        Y_mask  = ~torch.isnan(Y_all_t)
        # Replace NaN with 0 in target tensor (masked out in loss anyway)
        Y_all_t = torch.nan_to_num(Y_all_t, nan=0.0)

        tr_mask  = torch.zeros(len(df_a), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_idx_full]  = True
        val_mask[val_idx_full] = True

        enc = MagnetEncoder(in_dim=PRETRAIN_IN_DIM, hidden=HIDDEN, heads=HEADS,
                             dropout=DROPOUT, edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        if use_pretrain:
            enc.load_state_dict(PRETRAINED_ENCODER_STATE)
        head = make_head(HIDDEN, 2 * N_PARAMS, DROPOUT).to(DEVICE)
        opt = torch.optim.AdamW(list(enc.parameters()) + list(head.parameters()),
                                 lr=LR_FINETUNE, weight_decay=WEIGHT_DECAY)

        def masked_mse(pred, target, mask):
            err2 = (pred - target) ** 2
            m = mask.float()
            denom = m.sum().clamp(min=1.0)
            return (err2 * m).sum() / denom

        best_val = float("inf"); best_state = None; bad = 0
        curves = {"train": [], "val": []}
        for epoch in range(FINETUNE_MAX_EPOCHS):
            enc.train(); head.train()
            opt.zero_grad()
            h = enc(X_a_t, edge_a_t, attr_a_t)
            out = head(h)
            loss_tr = masked_mse(out[tr_mask], Y_all_t[tr_mask], Y_mask[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(enc.parameters(), 5.0)
            opt.step()
            enc.eval(); head.eval()
            with torch.no_grad():
                h = enc(X_a_t, edge_a_t, attr_a_t)
                out = head(h)
                loss_val = masked_mse(out[val_mask], Y_all_t[val_mask],
                                       Y_mask[val_mask]).item()
            curves["train"].append(float(loss_tr.item()))
            curves["val"].append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = copy.deepcopy({"enc": enc.state_dict(),
                                             "head": head.state_dict()})
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE:
                    break
        enc.load_state_dict(best_state["enc"])
        head.load_state_dict(best_state["head"])

        enc.eval(); head.eval()
        with torch.no_grad():
            out = head(enc(X_a_t, edge_a_t, attr_a_t)).cpu().numpy()
        pred_seas_std = out[:, :N_PARAMS]
        pred_dec_std  = out[:, N_PARAMS:]
        pred_seas = sc_y_seas.inverse_transform(pred_seas_std)
        pred_dec  = pred_dec_std * dec_scales[None, :] + dec_means[None, :]

        Y_seas_obs = df_a[TARGET_SEAS_COLS_A].to_numpy(dtype=float)[test_idx]
        Y_dec_obs  = df_a[TARGET_DEC_COLS_A].to_numpy(dtype=float)[test_idx]
        pred_seas = pred_seas[test_idx]
        pred_dec  = pred_dec[test_idx]

        metrics = {}
        preds = {}
        for j, p in enumerate(TARGET_PARAMS):
            # seasonal — always present
            m = fold_metrics(Y_seas_obs[:, j], pred_seas[:, j])
            m.update({"n_test": len(test_idx),
                      "epochs_trained": len(curves["train"]),
                      "best_val_loss": float(best_val)})
            metrics[("seasonal", p)] = m
            preds[("seasonal", p)] = (Y_seas_obs[:, j].copy(), pred_seas[:, j].copy())
            # decadal — drop NaN rows from eval
            valid = ~np.isnan(Y_dec_obs[:, j])
            if valid.sum() > 1:
                m_dec = fold_metrics(Y_dec_obs[valid, j], pred_dec[valid, j])
                m_dec.update({"n_test": int(valid.sum()),
                               "epochs_trained": len(curves["train"]),
                               "best_val_loss": float(best_val)})
            else:
                m_dec = {"mae": np.nan, "rmse": np.nan, "r2": np.nan,
                         "sign_acc": np.nan, "spearman_rho": np.nan,
                         "n_test": int(valid.sum()),
                         "epochs_trained": len(curves["train"]),
                         "best_val_loss": float(best_val)}
            metrics[("decadal", p)] = m_dec
            preds[("decadal", p)] = (Y_dec_obs[valid, j].copy() if valid.sum() else np.array([]),
                                      pred_dec[valid, j].copy() if valid.sum() else np.array([]))
        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx))}
        return metrics, preds, curves, info


    print("\n" + "=" * 72)
    print("FINETUNE: Tier A LOZO — multi-tier (pretrained) AND from-scratch ablation")
    print("=" * 72)
    all_rows = []
    all_preds = {(s, p): ([], []) for s in ["seasonal", "decadal"]
                                      for p in TARGET_PARAMS}
    finetune_curves = {}
    for variant_name, use_pre in [("MAGNET_multitier", True),
                                    ("MAGNET_scratch_A", False)]:
        print(f"\n  --- variant: {variant_name} (pretrain={use_pre}) ---")
        for fold_z in ZONE_ORDER:
            print(f"  fold = held out: {fold_z}")
            metrics, preds, curves, info = run_finetune_fold(fold_z, use_pre)
            print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
                  f"n_test={info['n_test']}")
            finetune_curves[(variant_name, fold_z)] = curves
            for (scale, p), m in metrics.items():
                all_rows.append({"cohort": "Tier_A", "scale": scale,
                                 "target": f"d{p}", "model": variant_name,
                                 "fold_zone": fold_z, **m})
                print(f"      {scale:9s} d{p:3s}  MAE={m['mae']:.4g}  "
                      f"R²={m['r2']:+.3f}  n={m['n_test']}")
                if variant_name == "MAGNET_multitier":
                    y, yp = preds[(scale, p)]
                    if len(y):
                        all_preds[(scale, p)][0].extend(y.tolist())
                        all_preds[(scale, p)][1].extend(yp.tolist())


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "mg_T10_multitier_metrics.csv", index=False)
    print(f"\nWrote mg_T10_multitier_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df.groupby(
        ["cohort", "scale", "target", "model"], as_index=False)
        .agg(mae_mean=("mae", "mean"), mae_std=("mae", "std"),
             rmse_mean=("rmse", "mean"), rmse_std=("rmse", "std"),
             r2_mean=("r2", "mean"), r2_std=("r2", "std"),
             sign_acc_mean=("sign_acc", "mean"),
             spearman_mean=("spearman_rho", "mean"),
             n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "mg_T11_multitier_summary.csv", index=False)
    print(f"Wrote mg_T11_multitier_summary.csv ({len(summary)} rows)")


    # Head-to-head: multi-tier vs from-scratch vs Step-7 baselines
    bl = pd.read_csv(TABLE_DIR / "bl_T02_baseline_summary.csv")
    bl_b = bl[(bl["cohort"] == "Tier_B") & (bl["model"] != "Mean")]
    bl_c = bl[(bl["cohort"] == "Tier_C") & (bl["model"] != "Mean")]
    best_b = (bl_b.sort_values("mae_mean")
                  .groupby("target", as_index=False).first())
    best_c = (bl_c.sort_values("mae_mean")
                  .groupby("target", as_index=False).first())

    h2h_rows = []
    for p in TARGET_PARAMS:
        tn = f"d{p}"
        mt_seas  = summary[(summary["model"] == "MAGNET_multitier") &
                            (summary["scale"] == "seasonal") &
                            (summary["target"] == tn)].iloc[0]
        sc_seas  = summary[(summary["model"] == "MAGNET_scratch_A") &
                            (summary["scale"] == "seasonal") &
                            (summary["target"] == tn)].iloc[0]
        mt_dec   = summary[(summary["model"] == "MAGNET_multitier") &
                            (summary["scale"] == "decadal") &
                            (summary["target"] == tn)].iloc[0]
        sc_dec   = summary[(summary["model"] == "MAGNET_scratch_A") &
                            (summary["scale"] == "decadal") &
                            (summary["target"] == tn)].iloc[0]
        bl_b_row = best_b[best_b["target"] == tn].iloc[0]
        bl_c_row = best_c[best_c["target"] == tn].iloc[0]
        h2h_rows.append({
            "target": tn,
            "best_baseline_B_seasonal_model": bl_b_row["model"],
            "best_baseline_B_seasonal_mae":   float(bl_b_row["mae_mean"]),
            "magnet_multitier_seasonal_mae":  float(mt_seas["mae_mean"]),
            "magnet_scratchA_seasonal_mae":   float(sc_seas["mae_mean"]),
            "best_baseline_C_decadal_model":  bl_c_row["model"],
            "best_baseline_C_decadal_mae":    float(bl_c_row["mae_mean"]),
            "magnet_multitier_decadal_mae":   float(mt_dec["mae_mean"]),
            "magnet_scratchA_decadal_mae":    float(sc_dec["mae_mean"]),
            "magnet_multitier_decadal_r2":    float(mt_dec["r2_mean"]),
            "best_baseline_C_decadal_r2":     float(bl_c_row["r2_mean"]),
            "multitier_minus_scratch_seas_pct":
                (float(mt_seas["mae_mean"]) - float(sc_seas["mae_mean"]))
                / float(sc_seas["mae_mean"]) * 100.0,
            "multitier_minus_scratch_dec_pct":
                (float(mt_dec["mae_mean"]) - float(sc_dec["mae_mean"]))
                / float(sc_dec["mae_mean"]) * 100.0,
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T12_multitier_vs_baselines.csv", index=False)
    print(f"Wrote mg_T12_multitier_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F11 — pred vs obs, 6 panels (2 scales × 3 params)
    fig, axes = plt.subplots(2, 3, figsize=(13, 8))
    for r, scale in enumerate(["seasonal", "decadal"]):
        for c, p in enumerate(TARGET_PARAMS):
            ax = axes[r, c]
            y_o, y_p = (np.asarray(all_preds[(scale, p)][0]),
                         np.asarray(all_preds[(scale, p)][1]))
            if len(y_o) == 0:
                ax.text(0.5, 0.5, "no data", ha="center", va="center",
                        transform=ax.transAxes); continue
            ax.scatter(y_o, y_p, s=10, alpha=0.5, color="#e41a1c", edgecolor="none")
            lim_lo = float(min(y_o.min(), y_p.min()))
            lim_hi = float(max(y_o.max(), y_p.max()))
            ax.plot([lim_lo, lim_hi], [lim_lo, lim_hi],
                    color="black", lw=0.8, ls="--")
            ax.axhline(0, color="grey", lw=0.4, ls=":")
            ax.axvline(0, color="grey", lw=0.4, ls=":")
            s = summary[(summary["model"] == "MAGNET_multitier") &
                        (summary["scale"] == scale) &
                        (summary["target"] == f"d{p}")].iloc[0]
            ax.set_xlabel("observed Δ", fontsize=9)
            ax.set_ylabel("MAGNET multi-tier predicted Δ", fontsize=9)
            ax.set_title(f"Tier A {scale} — d{p}\n"
                         f"MAE={s['mae_mean']:.3g}  R²={s['r2_mean']:+.3f}",
                         fontsize=10)
    fig.suptitle("MAGNET multi-tier (Tier B pretrain → Tier A finetune) — pred vs obs (LOZO)",
                 fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F11_multitier_pred_vs_obs.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F11_multitier_pred_vs_obs.png")

    # F12 — pretrain curve + finetune curves per fold
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    ax = axes[0, 0]
    ax.plot(pretrain_curves["train"], label="train", color="#377eb8", lw=1.2)
    ax.plot(pretrain_curves["val"],   label="val",   color="#e41a1c", lw=1.2)
    ax.set_title("PRETRAIN — Tier B seasonal", fontsize=10)
    ax.set_xlabel("epoch"); ax.set_ylabel("MSE (z-scored)")
    ax.legend(fontsize=8)
    slots = [(0, 1), (0, 2), (1, 0), (1, 1)]
    for i, fold_z in enumerate(ZONE_ORDER):
        r, c = slots[i]
        ax = axes[r, c]
        lc = finetune_curves[("MAGNET_multitier", fold_z)]
        ax.plot(lc["train"], label="multi-tier train", color="#377eb8", lw=1.2)
        ax.plot(lc["val"],   label="multi-tier val",   color="#e41a1c", lw=1.2)
        lc_s = finetune_curves[("MAGNET_scratch_A", fold_z)]
        ax.plot(lc_s["val"], label="scratch val", color="#984ea3", lw=1.0, ls="--")
        ax.set_title(f"FINETUNE — held out: {fold_z}", fontsize=10)
        ax.set_xlabel("epoch"); ax.set_ylabel("MSE (z-scored)")
        ax.legend(fontsize=7)
    axes[1, 2].axis("off")
    fig.suptitle("MAGNET multi-tier — pretrain + finetune curves", fontsize=12, y=1.00)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F12_multitier_loss_curves.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F12_multitier_loss_curves.png")

    # F13 — head-to-head bars: scratch vs multi-tier per scale × target
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    x = np.arange(len(TARGET_PARAMS))
    w = 0.35
    for c, scale in enumerate(["seasonal", "decadal"]):
        ax = axes[c]
        mae_sc = [summary[(summary["model"] == "MAGNET_scratch_A") &
                           (summary["scale"] == scale) &
                           (summary["target"] == f"d{p}")]["mae_mean"].iloc[0]
                  for p in TARGET_PARAMS]
        mae_mt = [summary[(summary["model"] == "MAGNET_multitier") &
                           (summary["scale"] == scale) &
                           (summary["target"] == f"d{p}")]["mae_mean"].iloc[0]
                  for p in TARGET_PARAMS]
        ax.bar(x - w/2, mae_sc, w, label="MAGNET scratch (Tier A only)",
               color="#984ea3", edgecolor="black", linewidth=0.5)
        ax.bar(x + w/2, mae_mt, w, label="MAGNET multi-tier (B→A)",
               color="#e41a1c", edgecolor="black", linewidth=0.5)
        ax.set_xticks(x)
        ax.set_xticklabels([f"d{p}" for p in TARGET_PARAMS])
        ax.set_ylabel("MAE (LOZO mean)")
        ax.set_title(f"Tier A — {scale}")
        ax.legend(fontsize=8)
    fig.suptitle("MAGNET multi-tier vs MAGNET trained from scratch on Tier A only",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F13_multitier_vs_ablation.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F13_multitier_vs_ablation.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: multi-tier vs scratch (Tier A LOZO MAE)")
    print("=" * 72)
    print(h2h[["target",
               "magnet_scratchA_seasonal_mae", "magnet_multitier_seasonal_mae",
               "multitier_minus_scratch_seas_pct",
               "magnet_scratchA_decadal_mae", "magnet_multitier_decadal_mae",
               "multitier_minus_scratch_dec_pct"]].round(4).to_string(index=False))

    print("\n" + "=" * 72)
    print("Headline: MAGNET decadal R² vs best Step-7 Tier-C baseline")
    print("(NB: cohorts differ — Tier A n=227 vs Tier C n=212 well-depth pairs)")
    print("=" * 72)
    print(h2h[["target", "best_baseline_C_decadal_model",
               "best_baseline_C_decadal_mae", "best_baseline_C_decadal_r2",
               "magnet_multitier_decadal_mae", "magnet_multitier_decadal_r2"]]
          .round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 18 [withdrawn] — MAGNET v3 endpoint classifier (headline architecture)
# source: scripts/18_magnet_classifier.py
# ----------------------------------------------------------------------------
def step_18():
    """
    Paper 4 / Step 8e — MAGNET as classifier on endpoint As exceedance.

    Across scripts 14–17, MAGNET (in 4 architectural variants) does not
    beat baselines on Δ-As regression. Step 7b however showed endpoint As
    exceedance IS learnable (Tier B RF AUC 0.83 for BD-50, 0.76 for WHO-10).
    This script tests whether the v3 encoder (zone-context features,
    3-edge-type GATv2) can match or beat the tree-based classifiers on the
    same task.

    Setup:
        Cohort:    Tier B (n=865, 4 zones)
        Targets:   2-head multi-label binary
                    As_dry > 10  (WHO)
                    As_dry > 50  (BD)
        Encoder:   identical to MAGNET v3 (script 16)
        Head:      2-output linear over hidden=64, sigmoid via BCEWithLogitsLoss
        Loss:      BCEWithLogitsLoss with per-target pos_weight = N_neg / N_pos
                    computed on TR-portion (matches XGB scale_pos_weight)
        CV:        leave-one-zone-out, identical splits to Step 7b
        Ablation:  same architecture, with vs without the 4 zone-context
                    features (isolates the zone-conditional contribution)

    Outputs (output/tables/):
        mg_T13_cls_metrics.csv         per-fold per-target per-variant metrics
        mg_T14_cls_summary.csv         model × threshold mean/std summary
        mg_T15_cls_vs_baselines.csv    head-to-head vs Step-7b RF/XGB/LogReg

    Outputs (output/figures/):
        mg_F14_cls_roc.png            ROC concatenated across folds
        mg_F15_cls_pr.png             PR concatenated across folds
        mg_F16_cls_vs_baselines.png   AUC bar chart head-to-head
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  f1_score, balanced_accuracy_score,
                                  brier_score_loss, roc_curve, precision_recall_curve)

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # v3 hyperparameters
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]

    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}
    THR_KEYS = list(THRESHOLDS.keys())


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude", "As_dry"], how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE
                      + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    print(f"  rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")
    y_who = (df["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_bd  = (df["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    print(f"  prevalence: WHO_10={y_who.mean():.3f}  BD_50={y_bd.mean():.3f}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D, k, restrict_mask=None):
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0: continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i)); dst_list.append(nbr)
        if not src_list: return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list); dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        return np.unique(both.T, axis=0).T.astype(np.int64)


    def build_edges(sub_df, feat_cols, scaler_x, imp):
        lat = sub_df["Latitude"].to_numpy(); lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full, train_zone_list, train_idx,
                                        imp, scaler_x, feat_cols):
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols: continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0: continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetClassifier(nn.Module):
        def __init__(self, in_dim, hidden, heads, n_targets, dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_targets),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)  # raw logits, sigmoid applied at loss / eval


    # ----------------------------------------------------------------- METRICS
    def fold_metrics(y_true, p_pred):
        p = np.clip(p_pred, 1e-9, 1 - 1e-9)
        yhat = (p >= 0.5).astype(int)
        n_pos = int(y_true.sum()); n_neg = int((1 - y_true).sum())
        out = {}
        if n_pos > 0 and n_neg > 0:
            out["roc_auc"] = float(roc_auc_score(y_true, p))
            out["avg_precision"] = float(average_precision_score(y_true, p))
            out["f1"] = float(f1_score(y_true, yhat, zero_division=0))
            out["sensitivity"] = float(((yhat == 1) & (y_true == 1)).sum() / n_pos)
            out["specificity"] = float(((yhat == 0) & (y_true == 0)).sum() / n_neg)
            out["balanced_acc"] = float(balanced_accuracy_score(y_true, yhat))
        else:
            out.update({k: np.nan for k in ["roc_auc", "avg_precision", "f1",
                                             "sensitivity", "specificity",
                                             "balanced_acc"]})
        out["brier"] = float(brier_score_loss(y_true, p))
        out["prevalence_test"] = float(y_true.mean())
        return out


    # ----------------------------------------------------------------- CV
    def run_fold(fold_z: str, use_zone_features: bool):
        train_idx_full = np.where((df["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
        Y = np.stack([y_who, y_bd], axis=1).astype(np.float32)

        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        X_std_base = sc_x.transform(imp.transform(X_full))

        if use_zone_features:
            train_zones = [z for z in ZONE_ORDER if z != fold_z]
            Z_dist = compute_zone_distance_features(df, train_zones, tr_idx_full,
                                                      imp, sc_x, BASE_FEAT_COLS)
            sc_z = StandardScaler().fit(Z_dist[tr_idx_full])
            Z_std = sc_z.transform(Z_dist)
            X_std = np.hstack([X_std_base, Z_std])
        else:
            X_std = X_std_base
        in_dim = X_std.shape[1]

        edge_idx, edge_attr = build_edges(df, BASE_FEAT_COLS, sc_x, imp)
        X_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        Y_t = torch.tensor(Y, dtype=torch.float32, device=DEVICE)
        edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
        attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
        tr_mask  = torch.zeros(len(df), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_idx_full]  = True
        val_mask[val_idx_full] = True

        # pos_weight per target from TR portion
        pos_w = []
        for j in range(2):
            n_pos = float(Y[tr_idx_full, j].sum())
            n_neg = float(len(tr_idx_full) - n_pos)
            pos_w.append((n_neg / n_pos) if n_pos > 0 else 1.0)
        pos_w_t = torch.tensor(pos_w, dtype=torch.float32, device=DEVICE)

        model = MagnetClassifier(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                                  n_targets=2, dropout=DROPOUT,
                                  edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_w_t)

        best_val = float("inf"); best_state = None; bad = 0
        curves = {"train": [], "val": []}
        for epoch in range(MAX_EPOCHS):
            model.train()
            opt.zero_grad()
            logits = model(X_t, edge_t, attr_t)
            loss_tr = loss_fn(logits[tr_mask], Y_t[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                logits = model(X_t, edge_t, attr_t)
                loss_val = loss_fn(logits[val_mask], Y_t[val_mask]).item()
            curves["train"].append(float(loss_tr.item()))
            curves["val"].append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone()
                              for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE: break
        if best_state is not None:
            model.load_state_dict(best_state)

        model.eval()
        with torch.no_grad():
            logits = model(X_t, edge_t, attr_t).cpu().numpy()
            probs  = 1.0 / (1.0 + np.exp(-logits))
        metrics_per_thr = {}
        preds_per_thr   = {}
        for j, tn in enumerate(THR_KEYS):
            y_te = Y[test_idx, j]
            p_te = probs[test_idx, j]
            m = fold_metrics(y_te, p_te)
            m.update({"n_test": len(test_idx),
                      "n_test_pos": int(y_te.sum()),
                      "epochs_trained": len(curves["train"]),
                      "best_val_loss": float(best_val)})
            metrics_per_thr[tn] = m
            preds_per_thr[tn] = (y_te.copy(), p_te.copy())
        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx))}
        return metrics_per_thr, preds_per_thr, curves, info


    # ----------------------------------------------------------------- RUN
    print("\n" + "=" * 72)
    print("MAGNET classifier — Tier B endpoint As exceedance, LOZO")
    print("=" * 72)
    all_rows = []
    preds_all = {}  # (variant, threshold) -> {"y": [...], "p": [...]}
    for variant, use_zone in [("MAGNET_cls_v3", True),
                                ("MAGNET_cls_no_zone", False)]:
        print(f"\n  --- variant: {variant} (use_zone_features={use_zone}) ---")
        for fold_z in ZONE_ORDER:
            print(f"  fold = held out: {fold_z}")
            m_per, p_per, _, info = run_fold(fold_z, use_zone)
            print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
                  f"n_test={info['n_test']}")
            for tn, m in m_per.items():
                all_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                                 "threshold": tn, "model": variant,
                                 "fold_zone": fold_z, **m})
                print(f"    {tn:7s} AUC={m['roc_auc']:.3f}  AP={m['avg_precision']:.3f}  "
                      f"F1={m['f1']:.2f}  sens={m['sensitivity']:.2f}  "
                      f"spec={m['specificity']:.2f}  pos={m['n_test_pos']}")
                preds_all.setdefault((variant, tn), {"y": [], "p": []})
                y, p = p_per[tn]
                preds_all[(variant, tn)]["y"].extend(y.tolist())
                preds_all[(variant, tn)]["p"].extend(p.tolist())


    # ----------------------------------------------------------------- WRITE
    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "mg_T13_cls_metrics.csv", index=False)
    print(f"\nWrote mg_T13_cls_metrics.csv ({len(metrics_df)} rows)")

    summary = (metrics_df.groupby(
        ["cohort", "scale", "threshold", "model"], as_index=False)
        .agg(roc_auc_mean=("roc_auc", "mean"),
             roc_auc_std=("roc_auc", "std"),
             ap_mean=("avg_precision", "mean"),
             ap_std=("avg_precision", "std"),
             f1_mean=("f1", "mean"),
             sensitivity_mean=("sensitivity", "mean"),
             specificity_mean=("specificity", "mean"),
             bal_acc_mean=("balanced_acc", "mean"),
             brier_mean=("brier", "mean"),
             prev_mean=("prevalence_test", "mean"),
             n_folds=("fold_zone", "count")))
    summary.to_csv(TABLE_DIR / "mg_T14_cls_summary.csv", index=False)
    print(f"Wrote mg_T14_cls_summary.csv ({len(summary)} rows)")


    # Head-to-head vs Step-7b classification baselines
    bl_cls = pd.read_csv(TABLE_DIR / "bl_T05_classification_summary.csv")
    bl_b = bl_cls[(bl_cls["cohort"] == "Tier_B") & (bl_cls["model"] != "Prev")]
    best_bl = (bl_b.sort_values("roc_auc_mean", ascending=False)
                    .groupby("threshold", as_index=False).first())
    h2h_rows = []
    for tn in THR_KEYS:
        bl_row = best_bl[best_bl["threshold"] == tn].iloc[0]
        mg_v3   = summary[(summary["model"] == "MAGNET_cls_v3") &
                           (summary["threshold"] == tn)].iloc[0]
        mg_no_z = summary[(summary["model"] == "MAGNET_cls_no_zone") &
                           (summary["threshold"] == tn)].iloc[0]
        h2h_rows.append({
            "cohort": "Tier_B", "threshold": tn,
            "best_baseline_model": bl_row["model"],
            "best_baseline_auc":   float(bl_row["roc_auc_mean"]),
            "best_baseline_ap":    float(bl_row["ap_mean"]),
            "magnet_no_zone_auc":  float(mg_no_z["roc_auc_mean"]),
            "magnet_no_zone_ap":   float(mg_no_z["ap_mean"]),
            "magnet_v3_auc":       float(mg_v3["roc_auc_mean"]),
            "magnet_v3_ap":        float(mg_v3["ap_mean"]),
            "v3_minus_baseline_auc": (float(mg_v3["roc_auc_mean"])
                                       - float(bl_row["roc_auc_mean"])),
            "v3_minus_no_zone_auc":  (float(mg_v3["roc_auc_mean"])
                                       - float(mg_no_z["roc_auc_mean"])),
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T15_cls_vs_baselines.csv", index=False)
    print(f"Wrote mg_T15_cls_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    COLORS = {"MAGNET_cls_v3": "#e41a1c",
              "MAGNET_cls_no_zone": "#984ea3"}

    # F14 — ROC concatenated
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for c, tn in enumerate(THR_KEYS):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        for variant in ["MAGNET_cls_v3", "MAGNET_cls_no_zone"]:
            yp = preds_all.get((variant, tn))
            if yp is None or len(yp["y"]) == 0: continue
            y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
            if len(np.unique(y)) < 2: continue
            fpr, tpr, _ = roc_curve(y, p)
            try:
                auc = roc_auc_score(y, p)
                ax.plot(fpr, tpr, lw=1.2, color=COLORS[variant],
                        label=f"{variant} (AUC={auc:.2f})")
            except Exception: pass
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(f"Tier B seasonal — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=8, loc="lower right")
    fig.suptitle("MAGNET classifier — concatenated-LOZO ROC", fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F14_cls_roc.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F14_cls_roc.png")

    # F15 — PR concatenated
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for c, tn in enumerate(THR_KEYS):
        ax = axes[c]
        all_y = np.asarray(preds_all[("MAGNET_cls_v3", tn)]["y"])
        prev = float(all_y.mean()) if len(all_y) else 0.0
        ax.axhline(prev, lw=0.6, ls="--", color="grey",
                   label=f"prevalence={prev:.2f}")
        for variant in ["MAGNET_cls_v3", "MAGNET_cls_no_zone"]:
            yp = preds_all.get((variant, tn))
            if yp is None: continue
            y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
            if len(np.unique(y)) < 2: continue
            prec, rec, _ = precision_recall_curve(y, p)
            try:
                ap = average_precision_score(y, p)
                ax.plot(rec, prec, lw=1.2, color=COLORS[variant],
                        label=f"{variant} (AP={ap:.2f})")
            except Exception: pass
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(f"Tier B seasonal — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.set_xlabel("recall"); ax.set_ylabel("precision")
        ax.legend(fontsize=8, loc="upper right")
    fig.suptitle("MAGNET classifier — concatenated-LOZO PR", fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F15_cls_pr.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F15_cls_pr.png")

    # F16 — head-to-head bar chart (AUC + AP, grouped by threshold)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    x = np.arange(len(THR_KEYS))
    w = 0.27
    auc_bl  = [h2h.loc[h2h["threshold"] == t, "best_baseline_auc"].iloc[0]
               for t in THR_KEYS]
    auc_nz  = [h2h.loc[h2h["threshold"] == t, "magnet_no_zone_auc"].iloc[0]
               for t in THR_KEYS]
    auc_v3  = [h2h.loc[h2h["threshold"] == t, "magnet_v3_auc"].iloc[0]
               for t in THR_KEYS]
    ap_bl   = [h2h.loc[h2h["threshold"] == t, "best_baseline_ap"].iloc[0]
               for t in THR_KEYS]
    ap_nz   = [h2h.loc[h2h["threshold"] == t, "magnet_no_zone_ap"].iloc[0]
               for t in THR_KEYS]
    ap_v3   = [h2h.loc[h2h["threshold"] == t, "magnet_v3_ap"].iloc[0]
               for t in THR_KEYS]

    ax = axes[0]
    ax.bar(x - w, auc_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     auc_nz, w, label="MAGNET cls (no zone feats)",
           color="#984ea3", edgecolor="black", linewidth=0.5)
    ax.bar(x + w, auc_v3, w, label="MAGNET cls (v3 zone feats)",
           color="#e41a1c", edgecolor="black", linewidth=0.5)
    ax.axhline(0.5, color="grey", lw=0.4, ls=":")
    ax.set_xticks(x); ax.set_xticklabels(THR_KEYS)
    ax.set_ylabel("ROC AUC (LOZO mean)")
    ax.set_ylim([0, 1.0])
    ax.set_title("ROC AUC: higher is better")
    ax.legend(fontsize=8)

    ax = axes[1]
    ax.bar(x - w, ap_bl, w, label="best baseline", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     ap_nz, w, label="MAGNET cls (no zone feats)",
           color="#984ea3", edgecolor="black", linewidth=0.5)
    ax.bar(x + w, ap_v3, w, label="MAGNET cls (v3 zone feats)",
           color="#e41a1c", edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(THR_KEYS)
    ax.set_ylabel("Average precision (LOZO mean)")
    ax.set_ylim([0, 1.0])
    ax.set_title("AP: higher is better")
    ax.legend(fontsize=8)

    fig.suptitle("MAGNET classifier vs best Step-7b baseline (Tier B endpoint As)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F16_cls_vs_baselines.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F16_cls_vs_baselines.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: MAGNET classifier vs Step-7b baselines (Tier B LOZO mean)")
    print("=" * 72)
    print(h2h[["threshold", "best_baseline_model",
               "best_baseline_auc", "magnet_no_zone_auc", "magnet_v3_auc",
               "v3_minus_baseline_auc", "v3_minus_no_zone_auc",
               "best_baseline_ap", "magnet_no_zone_ap", "magnet_v3_ap"]]
          .round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 19 [deprecated] — MAGNET PHREEQC-SI multitask (hurt classification; negative result)
# source: scripts/19_magnet_physics.py
# ----------------------------------------------------------------------------
def step_19():
    """
    Paper 4 / Step 8f — MAGNET v3 classifier + PHREEQC physics-loss head.

    Script 18 showed MAGNET v3 ties RF on endpoint As-exceedance classification
    (BD-50 AUC 0.81 vs RF 0.82). This script adds the methodological angle no
    tree-based baseline can match: a multi-task PHREEQC head that forces the
    encoder to learn thermodynamically self-consistent representations.

    Architecture:
        Same v3 encoder (zone-context features, 3-edge-type GATv2).
        TWO heads sharing the encoder:
          class_head — 2 binary logits (As_dry > 10, As_dry > 50)
          si_head    — 13 regression outputs: PHREEQC saturation indices
                        {Fe(OH)3(a), Goethite, Calcite, Siderite, Vivianite,
                         Rhodochrosite, Gypsum, Dolomite, Halite, Pyrolusite,
                         Hydroxyapatite, Manganite, Aragonite}
                        at the dry-season ENDPOINT (2021_dry).

    Loss:
        L = BCE(class) + λ_si * MSE(SI)         (NaN-masked on SI)

    This isn't an explicit physics constraint (we can't run PHREEQC inside the
    training loop) but it IS a physics-informed multi-task objective: every
    hidden representation must encode information that simultaneously predicts
    endpoint As exceedance AND the 13 thermodynamic SIs that PHREEQC computed
    from the observed dry-season chemistry. Tree baselines (RF/XGB) cannot do
    multi-task learning of this form.

    Comparison vs script 18 (no SI head):
        1. Does adding the SI multitask help, hurt, or tie classification AUC?
        2. How well can MAGNET predict endpoint SIs at held-out zones?
           (separate physics-coherence metric)

    Outputs (output/tables/):
        mg_T16_phys_metrics.csv         per-fold per-target per-variant metrics
                                         (classification AUC + per-mineral SI MAE)
        mg_T17_phys_summary.csv         summary across folds
        mg_T18_phys_vs_cls_vs_baselines.csv  head-to-head AUC table

    Outputs (output/figures/):
        mg_F17_phys_roc.png             ROC curves (concatenated LOZO)
        mg_F18_phys_si_predictions.png  predicted vs observed SI per mineral
        mg_F19_phys_vs_cls_vs_baselines.png  AUC bar chart head-to-head
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  f1_score, balanced_accuracy_score,
                                  brier_score_loss, roc_curve)

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Hyperparameters — same as v3
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20
    LAMBDA_SI = 0.5  # weight on the SI multitask term

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]

    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}
    THR_KEYS = list(THRESHOLDS.keys())

    SI_MINERALS = ["Fe(OH)3(a)", "Goethite", "Calcite", "Siderite", "Vivianite",
                   "Rhodochrosite", "Gypsum", "Dolomite", "Halite", "Pyrolusite",
                   "Hydroxyapatite", "Manganite", "Aragonite"]
    SI_COLS = [f"SI_{m}" for m in SI_MINERALS]


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers + PHREEQC SI (endpoint = 2021_dry)")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")
    si_long = pd.read_parquet(PROCESSED_DIR / "tier_B_phreeqc_si_long.parquet")

    # Endpoint SI = 2021_dry epoch
    si_dry = si_long[si_long["Epoch"] == "2021_dry"][["ID_norm_p4"] + SI_COLS].copy()
    print(f"  PHREEQC SI rows (2021_dry): {len(si_dry)}")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude", "As_dry"], how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    # LEFT-merge SI columns; wells without SI keep NaN (loss masks them)
    df = df.merge(si_dry, on="ID_norm_p4", how="left")
    df = df.reset_index(drop=True)

    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE
                      + DRV_SEASONAL)
    print(f"  rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")
    print(f"  SI coverage per mineral (non-NaN):")
    for c in SI_COLS:
        print(f"    {c:25s} {df[c].notna().sum():4d} / {len(df)}")

    y_who = (df["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_bd  = (df["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    print(f"  prevalence: WHO_10={y_who.mean():.3f}  BD_50={y_bd.mean():.3f}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat, lon):
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D, k, restrict_mask=None):
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0: continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i)); dst_list.append(nbr)
        if not src_list: return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list); dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        return np.unique(both.T, axis=0).T.astype(np.int64)


    def build_edges(sub_df, feat_cols, scaler_x, imp):
        lat = sub_df["Latitude"].to_numpy(); lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full, train_zone_list, train_idx,
                                        imp, scaler_x, feat_cols):
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols: continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0: continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetPhysics(nn.Module):
        def __init__(self, in_dim, hidden, heads, n_class, n_si,
                     dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.class_head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_class),
            )
            self.si_head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_si),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.class_head(h), self.si_head(h)


    # ----------------------------------------------------------------- METRICS
    def fold_metrics_cls(y_true, p_pred):
        p = np.clip(p_pred, 1e-9, 1 - 1e-9)
        yhat = (p >= 0.5).astype(int)
        n_pos = int(y_true.sum()); n_neg = int((1 - y_true).sum())
        out = {}
        if n_pos > 0 and n_neg > 0:
            out["roc_auc"] = float(roc_auc_score(y_true, p))
            out["avg_precision"] = float(average_precision_score(y_true, p))
            out["f1"] = float(f1_score(y_true, yhat, zero_division=0))
            out["sensitivity"] = float(((yhat == 1) & (y_true == 1)).sum() / n_pos)
            out["specificity"] = float(((yhat == 0) & (y_true == 0)).sum() / n_neg)
            out["balanced_acc"] = float(balanced_accuracy_score(y_true, yhat))
        else:
            out.update({k: np.nan for k in ["roc_auc", "avg_precision", "f1",
                                             "sensitivity", "specificity",
                                             "balanced_acc"]})
        out["brier"] = float(brier_score_loss(y_true, p))
        out["prevalence_test"] = float(y_true.mean())
        return out


    def si_metrics(y_true, y_pred):
        """y_true, y_pred shape (n_test, n_si). Per-mineral RMSE + R²,
        masked over NaNs in y_true."""
        out = {}
        for j, m in enumerate(SI_MINERALS):
            valid = ~np.isnan(y_true[:, j])
            if valid.sum() < 2:
                out[m] = {"mae": np.nan, "rmse": np.nan, "r2": np.nan, "n": int(valid.sum())}
                continue
            yt = y_true[valid, j]; yp = y_pred[valid, j]
            err = yp - yt
            mae = float(np.mean(np.abs(err)))
            rmse = float(np.sqrt(np.mean(err ** 2)))
            ss_res = float(np.sum(err ** 2))
            ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
            r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
            out[m] = {"mae": mae, "rmse": rmse, "r2": r2, "n": int(valid.sum())}
        return out


    # ----------------------------------------------------------------- CV
    def run_fold(fold_z: str, lambda_si: float):
        train_idx_full = np.where((df["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
        Y_cls = np.stack([y_who, y_bd], axis=1).astype(np.float32)
        Y_si_raw = df[SI_COLS].to_numpy(dtype=float)

        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        X_std_base = sc_x.transform(imp.transform(X_full))

        train_zones = [z for z in ZONE_ORDER if z != fold_z]
        Z_dist = compute_zone_distance_features(df, train_zones, tr_idx_full,
                                                  imp, sc_x, BASE_FEAT_COLS)
        sc_z = StandardScaler().fit(Z_dist[tr_idx_full])
        Z_std = sc_z.transform(Z_dist)
        X_std = np.hstack([X_std_base, Z_std])
        in_dim = X_std.shape[1]

        # Standardise SI targets per-mineral on TRAIN portion (NaN-safe)
        si_means = np.zeros(len(SI_COLS)); si_scales = np.ones(len(SI_COLS))
        Y_si_std = np.full_like(Y_si_raw, np.nan, dtype=float)
        for j in range(len(SI_COLS)):
            v = Y_si_raw[tr_idx_full, j]
            v = v[~np.isnan(v)]
            if len(v) > 1:
                si_means[j] = float(np.mean(v))
                si_scales[j] = float(np.std(v) or 1.0)
            Y_si_std[:, j] = (Y_si_raw[:, j] - si_means[j]) / si_scales[j]

        edge_idx, edge_attr = build_edges(df, BASE_FEAT_COLS, sc_x, imp)
        X_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        Yc_t = torch.tensor(Y_cls, dtype=torch.float32, device=DEVICE)
        Ys_t = torch.tensor(Y_si_std, dtype=torch.float32, device=DEVICE)
        Ys_mask = ~torch.isnan(Ys_t)
        Ys_t = torch.nan_to_num(Ys_t, nan=0.0)
        edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
        attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
        tr_mask  = torch.zeros(len(df), dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_idx_full]  = True
        val_mask[val_idx_full] = True

        pos_w = []
        for j in range(2):
            n_pos = float(Y_cls[tr_idx_full, j].sum())
            n_neg = float(len(tr_idx_full) - n_pos)
            pos_w.append((n_neg / n_pos) if n_pos > 0 else 1.0)
        pos_w_t = torch.tensor(pos_w, dtype=torch.float32, device=DEVICE)

        model = MagnetPhysics(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                               n_class=2, n_si=len(SI_COLS),
                               dropout=DROPOUT,
                               edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        bce = nn.BCEWithLogitsLoss(pos_weight=pos_w_t)

        def masked_mse(pred, target, mask):
            err2 = (pred - target) ** 2
            m = mask.float()
            denom = m.sum().clamp(min=1.0)
            return (err2 * m).sum() / denom

        best_val = float("inf"); best_state = None; bad = 0
        curves = {"train": [], "val": []}
        for epoch in range(MAX_EPOCHS):
            model.train()
            opt.zero_grad()
            cls_logits, si_pred = model(X_t, edge_t, attr_t)
            l_cls = bce(cls_logits[tr_mask], Yc_t[tr_mask])
            l_si  = masked_mse(si_pred[tr_mask], Ys_t[tr_mask], Ys_mask[tr_mask])
            loss_tr = l_cls + lambda_si * l_si
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                cls_logits, si_pred = model(X_t, edge_t, attr_t)
                l_cls_v = bce(cls_logits[val_mask], Yc_t[val_mask]).item()
                l_si_v  = masked_mse(si_pred[val_mask], Ys_t[val_mask],
                                      Ys_mask[val_mask]).item()
                loss_val = l_cls_v + lambda_si * l_si_v
            curves["train"].append(float(loss_tr.item()))
            curves["val"].append(float(loss_val))
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone()
                              for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE: break
        if best_state is not None:
            model.load_state_dict(best_state)

        model.eval()
        with torch.no_grad():
            cls_logits, si_pred = model(X_t, edge_t, attr_t)
            cls_logits = cls_logits.cpu().numpy()
            si_pred_std = si_pred.cpu().numpy()
            probs  = 1.0 / (1.0 + np.exp(-cls_logits))
        si_pred_orig = si_pred_std * si_scales[None, :] + si_means[None, :]

        cls_metrics_per_thr = {}
        cls_preds_per_thr = {}
        for j, tn in enumerate(THR_KEYS):
            y_te = Y_cls[test_idx, j]
            p_te = probs[test_idx, j]
            m = fold_metrics_cls(y_te, p_te)
            m.update({"n_test": len(test_idx),
                      "n_test_pos": int(y_te.sum()),
                      "epochs_trained": len(curves["train"]),
                      "best_val_loss": float(best_val)})
            cls_metrics_per_thr[tn] = m
            cls_preds_per_thr[tn] = (y_te.copy(), p_te.copy())

        si_obs_test  = Y_si_raw[test_idx]
        si_pred_test = si_pred_orig[test_idx]
        si_per_min = si_metrics(si_obs_test, si_pred_test)

        info = {"n_train": int(len(tr_idx_full)),
                "n_val": int(len(val_idx_full)),
                "n_test": int(len(test_idx))}
        return cls_metrics_per_thr, cls_preds_per_thr, si_per_min, info


    # ----------------------------------------------------------------- RUN
    print("\n" + "=" * 72)
    print(f"MAGNET v3 + PHREEQC SI multitask — Tier B endpoint As (λ_si={LAMBDA_SI})")
    print("=" * 72)
    all_cls_rows = []
    all_si_rows  = []
    preds_all = {}
    si_pred_all = {m: ([], []) for m in SI_MINERALS}

    for fold_z in ZONE_ORDER:
        print(f"\n  fold = held out: {fold_z}")
        cls_per, p_per, si_per, info = run_fold(fold_z, LAMBDA_SI)
        print(f"    n_train={info['n_train']}  n_val={info['n_val']}  "
              f"n_test={info['n_test']}")
        for tn, m in cls_per.items():
            all_cls_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                                  "threshold": tn, "model": "MAGNET_v3_phys",
                                  "fold_zone": fold_z, **m})
            print(f"    cls {tn:7s}  AUC={m['roc_auc']:.3f}  AP={m['avg_precision']:.3f}  "
                  f"sens={m['sensitivity']:.2f}  pos={m['n_test_pos']}")
            preds_all.setdefault((tn,), {"y": [], "p": []})
            y, p = p_per[tn]
            preds_all[(tn,)]["y"].extend(y.tolist())
            preds_all[(tn,)]["p"].extend(p.tolist())
        for m_name, m in si_per.items():
            all_si_rows.append({"cohort": "Tier_B", "scale": "seasonal",
                                 "model": "MAGNET_v3_phys", "fold_zone": fold_z,
                                 "mineral": m_name, **m})


    # ----------------------------------------------------------------- WRITE
    cls_df = pd.DataFrame(all_cls_rows)
    cls_df.to_csv(TABLE_DIR / "mg_T16_phys_metrics.csv", index=False)
    print(f"\nWrote mg_T16_phys_metrics.csv ({len(cls_df)} rows)")

    si_df  = pd.DataFrame(all_si_rows)
    si_df.to_csv(TABLE_DIR / "mg_T16b_phys_si_metrics.csv", index=False)
    print(f"Wrote mg_T16b_phys_si_metrics.csv ({len(si_df)} rows)")

    cls_summary = (cls_df.groupby(
        ["cohort", "scale", "threshold", "model"], as_index=False)
        .agg(roc_auc_mean=("roc_auc", "mean"),
             roc_auc_std=("roc_auc", "std"),
             ap_mean=("avg_precision", "mean"),
             ap_std=("avg_precision", "std"),
             f1_mean=("f1", "mean"),
             sensitivity_mean=("sensitivity", "mean"),
             specificity_mean=("specificity", "mean"),
             brier_mean=("brier", "mean"),
             n_folds=("fold_zone", "count")))
    cls_summary.to_csv(TABLE_DIR / "mg_T17_phys_summary.csv", index=False)
    print(f"Wrote mg_T17_phys_summary.csv ({len(cls_summary)} rows)")

    si_summary = (si_df.groupby(["mineral", "model"], as_index=False)
                        .agg(mae_mean=("mae", "mean"),
                             rmse_mean=("rmse", "mean"),
                             r2_mean=("r2", "mean"),
                             n_total=("n", "sum")))
    si_summary = si_summary.sort_values("r2_mean", ascending=False)
    si_summary.to_csv(TABLE_DIR / "mg_T17b_phys_si_summary.csv", index=False)
    print(f"Wrote mg_T17b_phys_si_summary.csv ({len(si_summary)} rows)")


    # Head-to-head: physics vs script-18-cls vs Step-7b baselines
    bl_cls_summary = pd.read_csv(TABLE_DIR / "bl_T05_classification_summary.csv")
    bl_b = bl_cls_summary[(bl_cls_summary["cohort"] == "Tier_B") &
                           (bl_cls_summary["model"] != "Prev")]
    best_bl = (bl_b.sort_values("roc_auc_mean", ascending=False)
                    .groupby("threshold", as_index=False).first())
    script18_summary = pd.read_csv(TABLE_DIR / "mg_T14_cls_summary.csv")

    h2h_rows = []
    for tn in THR_KEYS:
        bl_row = best_bl[best_bl["threshold"] == tn].iloc[0]
        s18 = script18_summary[(script18_summary["model"] == "MAGNET_cls_v3") &
                                (script18_summary["threshold"] == tn)].iloc[0]
        phys = cls_summary[(cls_summary["model"] == "MAGNET_v3_phys") &
                            (cls_summary["threshold"] == tn)].iloc[0]
        h2h_rows.append({
            "cohort": "Tier_B", "threshold": tn,
            "best_baseline_model": bl_row["model"],
            "baseline_auc": float(bl_row["roc_auc_mean"]),
            "baseline_ap":  float(bl_row["ap_mean"]),
            "magnet_v3_cls_auc":  float(s18["roc_auc_mean"]),
            "magnet_v3_cls_ap":   float(s18["ap_mean"]),
            "magnet_phys_auc":    float(phys["roc_auc_mean"]),
            "magnet_phys_ap":     float(phys["ap_mean"]),
            "phys_minus_cls_auc":      (float(phys["roc_auc_mean"])
                                         - float(s18["roc_auc_mean"])),
            "phys_minus_baseline_auc": (float(phys["roc_auc_mean"])
                                         - float(bl_row["roc_auc_mean"])),
        })
    h2h = pd.DataFrame(h2h_rows)
    h2h.to_csv(TABLE_DIR / "mg_T18_phys_vs_cls_vs_baselines.csv", index=False)
    print(f"Wrote mg_T18_phys_vs_cls_vs_baselines.csv ({len(h2h)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F17 — ROC curves (concatenated)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for c, tn in enumerate(THR_KEYS):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        yp = preds_all.get((tn,))
        if yp and len(yp["y"]):
            y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
            if len(np.unique(y)) >= 2:
                fpr, tpr, _ = roc_curve(y, p)
                auc = roc_auc_score(y, p)
                ax.plot(fpr, tpr, lw=1.2, color="#e41a1c",
                        label=f"MAGNET v3 + PHREEQC SI (AUC={auc:.2f})")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(f"Tier B seasonal — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=8, loc="lower right")
    fig.suptitle("MAGNET physics-multitask classifier — concatenated-LOZO ROC",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F17_phys_roc.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F17_phys_roc.png")

    # F18 — SI predictions per mineral (LOZO mean R² bar chart)
    fig, ax = plt.subplots(1, 1, figsize=(11, 4.6))
    si_sum = si_summary.copy()
    mins  = si_sum["mineral"].tolist()
    r2s   = si_sum["r2_mean"].tolist()
    maes  = si_sum["mae_mean"].tolist()
    colors = ["#4daf4a" if r > 0 else "#e41a1c" for r in r2s]
    ax.bar(np.arange(len(mins)), r2s, color=colors,
           edgecolor="black", linewidth=0.5)
    ax.axhline(0, color="grey", lw=0.4)
    ax.set_xticks(np.arange(len(mins)))
    ax.set_xticklabels(mins, rotation=35, ha="right", fontsize=8)
    ax.set_ylabel("R² (LOZO mean) — predicted vs observed endpoint SI")
    ax.set_title("MAGNET physics-head: per-mineral SI prediction R² (LOZO mean)")
    for i, v in enumerate(r2s):
        ax.text(i, v + (0.02 if v >= 0 else -0.05),
                f"MAE={maes[i]:.2f}", ha="center", va="center",
                fontsize=7, rotation=0)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F18_phys_si_predictions.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F18_phys_si_predictions.png")

    # F19 — head-to-head AUC bar chart (3-way)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    x = np.arange(len(THR_KEYS))
    w = 0.27
    auc_bl   = [h2h.loc[h2h["threshold"] == t, "baseline_auc"].iloc[0]      for t in THR_KEYS]
    auc_cls  = [h2h.loc[h2h["threshold"] == t, "magnet_v3_cls_auc"].iloc[0] for t in THR_KEYS]
    auc_phys = [h2h.loc[h2h["threshold"] == t, "magnet_phys_auc"].iloc[0]   for t in THR_KEYS]
    ap_bl    = [h2h.loc[h2h["threshold"] == t, "baseline_ap"].iloc[0]      for t in THR_KEYS]
    ap_cls   = [h2h.loc[h2h["threshold"] == t, "magnet_v3_cls_ap"].iloc[0] for t in THR_KEYS]
    ap_phys  = [h2h.loc[h2h["threshold"] == t, "magnet_phys_ap"].iloc[0]   for t in THR_KEYS]

    ax = axes[0]
    ax.bar(x - w, auc_bl,   w, label="best baseline (RF)", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     auc_cls,  w, label="MAGNET v3 (script 18)", color="#984ea3",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w, auc_phys, w, label="MAGNET v3 + PHREEQC SI",  color="#e41a1c",
           edgecolor="black", linewidth=0.5)
    ax.axhline(0.5, color="grey", lw=0.4, ls=":")
    ax.set_xticks(x); ax.set_xticklabels(THR_KEYS)
    ax.set_ylim([0, 1]); ax.set_ylabel("ROC AUC")
    ax.set_title("ROC AUC: higher is better")
    ax.legend(fontsize=8)

    ax = axes[1]
    ax.bar(x - w, ap_bl,   w, label="best baseline (RF)", color="#999999",
           edgecolor="black", linewidth=0.5)
    ax.bar(x,     ap_cls,  w, label="MAGNET v3 (script 18)", color="#984ea3",
           edgecolor="black", linewidth=0.5)
    ax.bar(x + w, ap_phys, w, label="MAGNET v3 + PHREEQC SI",  color="#e41a1c",
           edgecolor="black", linewidth=0.5)
    ax.set_xticks(x); ax.set_xticklabels(THR_KEYS)
    ax.set_ylim([0, 1]); ax.set_ylabel("Average precision")
    ax.set_title("AP: higher is better")
    ax.legend(fontsize=8)

    fig.suptitle("MAGNET v3 + PHREEQC SI multitask vs script 18 vs baseline",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "mg_F19_phys_vs_cls_vs_baselines.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote mg_F19_phys_vs_cls_vs_baselines.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: MAGNET v3 + PHREEQC SI vs script-18 cls vs best baseline")
    print("=" * 72)
    print(h2h[["threshold", "best_baseline_model",
               "baseline_auc", "magnet_v3_cls_auc", "magnet_phys_auc",
               "phys_minus_cls_auc", "phys_minus_baseline_auc",
               "baseline_ap", "magnet_v3_cls_ap", "magnet_phys_ap"]]
          .round(4).to_string(index=False))

    print("\n" + "=" * 72)
    print("Headline: per-mineral SI prediction (LOZO mean)")
    print("=" * 72)
    print(si_summary.round(3).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 20 [deprecated] — Three-way attribution (As-INCLUDED leakage variant)
# source: scripts/20_interpretation.py
# ----------------------------------------------------------------------------
def step_20():
    """
    Paper 4 / Step 9 — Interpretation: 3-way mechanism convergence.

    Compare three independent attribution methods for the BD-50 endpoint
    As-exceedance prediction, aggregated per zone:

        1. PCMCI:  zone-stratified bootstrap stability of each baseline-
                   geochem feature as a Δ-As parent (already computed in
                   output/tables/zs_T02_zone_stratified_bootstrap.csv).
        2. MAGNET: per-zone mean |Integrated Gradients| of the BD-50 logit
                   w.r.t. each baseline-geochem input feature, computed on
                   a MAGNET v3 classifier trained on the FULL Tier B cohort
                   (no LOZO — interpretation needs the model that has seen
                   every zone).
        3. RF:     per-zone mean |SHAP| value of each baseline-geochem
                   input feature on a RandomForestClassifier trained on
                   the same FULL cohort.

    The headline science claim: if all three methods independently rank
    the SAME zone-specific features highest, the zone-stratified
    mechanism portfolio is methodologically over-determined — the
    strongest defence against single-method critique.

    Calibration: per-zone reliability diagrams of MAGNET probabilities
    vs RF probabilities at the BD 50 threshold.

    Outputs (output/tables/):
        in_T01_mechanism_portfolio.csv     long table per (zone, method,
                                             feature, rank, score)
        in_T02_top3_per_zone.csv           top-3 features per (zone, method)
                                             — the headline view
        in_T03_method_overlap.csv          for each (zone, method-pair),
                                             Jaccard overlap of top-3 sets

    Outputs (output/figures/):
        in_F01_attribution_heatmap.png     3 panels (PCMCI / MAGNET / RF)
                                             × zones × geochem features
        in_F02_top3_overlap_table.png      tabular figure of top-3
                                             per-zone-per-method
        in_F03_calibration_per_zone.png    reliability diagram per zone
                                             for MAGNET vs RF
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    import shap

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Architecture (matches v3 / script 18)
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]

    BD_THR = float(BD_LIMITS["As"])
    N_IG_STEPS = 32  # integrated-gradients integration steps


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude", "As_dry"], how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE
                      + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    y_bd = (df["As_dry"] > BD_THR).astype(int).to_numpy()
    print(f"  rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}  "
          f"BD-50 prevalence: {y_bd.mean():.3f}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat, lon):
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D, k, restrict_mask=None):
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0: continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i)); dst_list.append(nbr)
        if not src_list: return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list); dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        return np.unique(both.T, axis=0).T.astype(np.int64)


    def build_edges(sub_df, feat_cols, scaler_x, imp):
        lat = sub_df["Latitude"].to_numpy(); lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full, train_zone_list, train_idx,
                                        imp, scaler_x, feat_cols):
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols: continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0: continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetClassifier(nn.Module):
        def __init__(self, in_dim, hidden, heads, n_targets, dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_targets),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- TRAIN MAGNET ON FULL TIER B
    print("\n" + "=" * 72)
    print("Train MAGNET v3 cls on FULL Tier B cohort (no LOZO — for interpretation)")
    print("=" * 72)
    n = len(df)
    perm = rng.permutation(n)
    n_val = max(1, int(VAL_FRAC * n))
    val_idx = perm[:n_val]; tr_idx = perm[n_val:]

    X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
    imp  = SimpleImputer(strategy="median").fit(X_full[tr_idx])
    sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx]))
    X_std_base = sc_x.transform(imp.transform(X_full))
    Z_dist = compute_zone_distance_features(df, ZONE_ORDER, tr_idx,
                                              imp, sc_x, BASE_FEAT_COLS)
    sc_z = StandardScaler().fit(Z_dist[tr_idx])
    Z_std = sc_z.transform(Z_dist)
    X_std = np.hstack([X_std_base, Z_std]).astype(np.float32)
    in_dim = X_std.shape[1]
    edge_idx, edge_attr = build_edges(df, BASE_FEAT_COLS, sc_x, imp)

    X_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
    edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
    attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
    Y_t = torch.tensor(y_bd.astype(np.float32).reshape(-1, 1), device=DEVICE)
    tr_mask  = torch.zeros(n, dtype=torch.bool, device=DEVICE); tr_mask[tr_idx] = True
    val_mask = torch.zeros(n, dtype=torch.bool, device=DEVICE); val_mask[val_idx] = True

    n_pos = float(y_bd[tr_idx].sum()); n_neg = float(len(tr_idx) - n_pos)
    pos_w = torch.tensor([(n_neg / n_pos) if n_pos > 0 else 1.0],
                          dtype=torch.float32, device=DEVICE)

    model = MagnetClassifier(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                              n_targets=1, dropout=DROPOUT,
                              edge_dim=NUM_EDGE_TYPES).to(DEVICE)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    bce = nn.BCEWithLogitsLoss(pos_weight=pos_w)

    best_val = float("inf"); best_state = None; bad = 0
    for epoch in range(MAX_EPOCHS):
        model.train(); opt.zero_grad()
        logits = model(X_t, edge_t, attr_t)
        loss_tr = bce(logits[tr_mask], Y_t[tr_mask])
        loss_tr.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        model.eval()
        with torch.no_grad():
            logits = model(X_t, edge_t, attr_t)
            loss_val = bce(logits[val_mask], Y_t[val_mask]).item()
        if loss_val < best_val - 1e-5:
            best_val = loss_val
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            bad = 0
        else:
            bad += 1
            if bad >= PATIENCE: break
    model.load_state_dict(best_state)
    print(f"  done. epochs={epoch+1}  best_val_loss={best_val:.4f}")

    # Get full-cohort BD probabilities for calibration figure
    model.eval()
    with torch.no_grad():
        magnet_logits = model(X_t, edge_t, attr_t).cpu().numpy().ravel()
    magnet_probs = 1.0 / (1.0 + np.exp(-magnet_logits))


    # ----------------------------------------------------------------- INTEGRATED GRADIENTS
    print("\n" + "=" * 72)
    print("Computing Integrated Gradients per node (BD-50 logit)")
    print("=" * 72)
    # IG: attribution(x) = (x - x') * ∫_0^1 ∂f/∂x|_{x' + α(x-x')} dα
    # Approximate the integral with N_IG_STEPS Riemann sums.
    # Baseline x' = ZERO in standardised feature space (mean of train data).
    model.eval()
    X_zero = torch.zeros_like(X_t)
    ig = torch.zeros_like(X_t)
    edge_t_const = edge_t  # graph stays fixed
    attr_t_const = attr_t

    for step in range(1, N_IG_STEPS + 1):
        alpha = step / N_IG_STEPS
        X_alpha = (X_zero + alpha * (X_t - X_zero)).clone().detach().requires_grad_(True)
        logits = model(X_alpha, edge_t_const, attr_t_const)
        target = logits[:, 0].sum()  # sum over nodes; ∂target/∂X_alpha gives per-node grads
        grads = torch.autograd.grad(target, X_alpha, retain_graph=False)[0]
        ig = ig + grads.detach()
    ig = ig * (X_t - X_zero) / N_IG_STEPS
    ig_np = ig.cpu().numpy()  # shape (n_nodes, in_dim)

    # Aggregate per zone × per BASE-GEOCHEM feature (drop lat/lon/depth/zone-onehot/drivers/zone-context)
    geochem_idx = [BASE_FEAT_COLS.index(f"{p}_wet") for p in GEOCHEM_PARAMS]
    ig_geochem = np.abs(ig_np[:, geochem_idx])  # n × 16
    zones_arr = df["Zone"].to_numpy()


    # ----------------------------------------------------------------- TRAIN RF + SHAP
    print("\n" + "=" * 72)
    print("Training RF on full Tier B + computing SHAP")
    print("=" * 72)
    imp_rf = SimpleImputer(strategy="median").fit(X_full)
    X_rf = imp_rf.transform(X_full)
    rf = RandomForestClassifier(
        n_estimators=500, max_features="sqrt", min_samples_leaf=5,
        class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
    )
    rf.fit(X_rf, y_bd)
    rf_probs = rf.predict_proba(X_rf)[:, 1]

    print("  computing TreeSHAP (this may take a moment)...")
    explainer = shap.TreeExplainer(rf)
    shap_vals = explainer.shap_values(X_rf, check_additivity=False)
    # shap >= 0.40 returns shape (n, n_features, n_classes) for sklearn forests.
    if isinstance(shap_vals, list):
        shap_arr = shap_vals[1]
    elif shap_vals.ndim == 3:
        # (n, n_features, n_classes)
        shap_arr = shap_vals[..., 1]
    else:
        shap_arr = shap_vals
    shap_geochem = np.abs(shap_arr[:, geochem_idx])  # n × 16


    # ----------------------------------------------------------------- AGGREGATE PER ZONE
    print("\n" + "=" * 72)
    print("Building zone × method × feature attribution table")
    print("=" * 72)
    # Load PCMCI bootstrap stability table for Tier B seasonal
    pc_boot = pd.read_csv(TABLE_DIR / "zs_T02_zone_stratified_bootstrap.csv")
    pc_boot_b = pc_boot[pc_boot["Cohort"] == "TierB_seasonal"]

    records = []
    for z in ZONE_ORDER:
        mask_z = (zones_arr == z)
        if mask_z.sum() == 0: continue
        # MAGNET attribution
        mag_per_feat = ig_geochem[mask_z].mean(axis=0)  # 16
        # RF SHAP
        rf_per_feat  = shap_geochem[mask_z].mean(axis=0)
        # Normalise within zone for rank-comparable scores (max=1)
        mag_norm = mag_per_feat / (mag_per_feat.max() + 1e-9)
        rf_norm  = rf_per_feat  / (rf_per_feat.max()  + 1e-9)
        for fi, p in enumerate(GEOCHEM_PARAMS):
            records.append({"zone": z, "feature": p, "method": "MAGNET_IG",
                            "score_raw": float(mag_per_feat[fi]),
                            "score_norm": float(mag_norm[fi])})
            records.append({"zone": z, "feature": p, "method": "RF_SHAP",
                            "score_raw": float(rf_per_feat[fi]),
                            "score_norm": float(rf_norm[fi])})
        # PCMCI bootstrap stability for this zone (TierB seasonal)
        pc_z = pc_boot_b[pc_boot_b["Zone"] == z]
        pc_norm = {}
        if len(pc_z):
            max_freq = pc_z["stability_freq"].max() or 1.0
        for _, r in pc_z.iterrows():
            records.append({"zone": z, "feature": r["parent"],
                            "method": "PCMCI_boot",
                            "score_raw": float(r["stability_freq"]),
                            "score_norm": float(r["stability_freq"] / max_freq)})

    attr_long = pd.DataFrame(records)
    attr_long.to_csv(TABLE_DIR / "in_T01_mechanism_portfolio.csv", index=False)
    print(f"  wrote in_T01_mechanism_portfolio.csv ({len(attr_long)} rows)")

    # Top-3 per zone per method
    top3_rows = []
    for (z, method), g in attr_long.groupby(["zone", "method"]):
        g_sorted = g.sort_values("score_norm", ascending=False).head(3)
        for rank, (_, r) in enumerate(g_sorted.iterrows(), start=1):
            top3_rows.append({"zone": z, "method": method, "rank": rank,
                              "feature": r["feature"],
                              "score_norm": r["score_norm"],
                              "score_raw": r["score_raw"]})
    top3 = pd.DataFrame(top3_rows)
    top3.to_csv(TABLE_DIR / "in_T02_top3_per_zone.csv", index=False)
    print(f"  wrote in_T02_top3_per_zone.csv ({len(top3)} rows)")

    # Pairwise top-3 Jaccard overlap per zone
    overlap_rows = []
    for z in ZONE_ORDER:
        sets_by_m = {}
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            sets_by_m[m] = set(sub["feature"].tolist())
        methods = list(sets_by_m.keys())
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                a, b = sets_by_m[methods[i]], sets_by_m[methods[j]]
                if not (a or b): continue
                jac = len(a & b) / max(1, len(a | b))
                overlap_rows.append({"zone": z, "method_a": methods[i],
                                     "method_b": methods[j],
                                     "n_a": len(a), "n_b": len(b),
                                     "n_intersect": len(a & b),
                                     "n_union": len(a | b),
                                     "jaccard": jac,
                                     "shared_features": ",".join(sorted(a & b))})
    overlap_df = pd.DataFrame(overlap_rows)
    overlap_df.to_csv(TABLE_DIR / "in_T03_method_overlap.csv", index=False)
    print(f"  wrote in_T03_method_overlap.csv ({len(overlap_df)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F01 — attribution heatmap, 3 panels (one per method) × zones × geochem
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    methods_view = [("PCMCI_boot", "PCMCI bootstrap stability"),
                     ("MAGNET_IG",  "MAGNET |IG| (normalised)"),
                     ("RF_SHAP",    "RF |SHAP| (normalised)")]
    for ai, (mkey, title) in enumerate(methods_view):
        ax = axes[ai]
        mat = np.zeros((len(ZONE_ORDER), len(GEOCHEM_PARAMS)))
        for zi, z in enumerate(ZONE_ORDER):
            for fi, p in enumerate(GEOCHEM_PARAMS):
                sub = attr_long[(attr_long["zone"] == z) &
                                (attr_long["method"] == mkey) &
                                (attr_long["feature"] == p)]
                mat[zi, fi] = float(sub["score_norm"].iloc[0]) if len(sub) else np.nan
        im = ax.imshow(mat, aspect="auto", cmap="viridis",
                       vmin=0, vmax=1, interpolation="nearest")
        ax.set_xticks(np.arange(len(GEOCHEM_PARAMS)))
        ax.set_xticklabels(GEOCHEM_PARAMS, rotation=60, ha="right", fontsize=8)
        ax.set_yticks(np.arange(len(ZONE_ORDER)))
        ax.set_yticklabels([z.replace("_", " ") for z in ZONE_ORDER], fontsize=9)
        ax.set_title(title, fontsize=10)
        fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    fig.suptitle("Three-method mechanism portfolio (Tier B seasonal, BD-50)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F01_attribution_heatmap.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F01_attribution_heatmap.png")


    # F02 — top-3 per zone per method as a tabular figure
    fig, ax = plt.subplots(1, 1, figsize=(11, 4.8))
    ax.axis("off")
    table_data = [["Zone", "PCMCI top-3", "MAGNET top-3", "RF SHAP top-3", "Jac (PCMCI∩MAGNET)", "Jac (PCMCI∩RF)"]]
    for z in ZONE_ORDER:
        cells = [z.replace("_", " ")]
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            cells.append(", ".join(sub["feature"].tolist()) or "—")
        j_pm = overlap_df[(overlap_df["zone"] == z) &
                           (overlap_df["method_a"] == "PCMCI_boot") &
                           (overlap_df["method_b"] == "MAGNET_IG")]
        j_pr = overlap_df[(overlap_df["zone"] == z) &
                           (overlap_df["method_a"] == "PCMCI_boot") &
                           (overlap_df["method_b"] == "RF_SHAP")]
        cells.append(f"{j_pm['jaccard'].iloc[0]:.2f}" if len(j_pm) else "—")
        cells.append(f"{j_pr['jaccard'].iloc[0]:.2f}" if len(j_pr) else "—")
        table_data.append(cells)
    tbl = ax.table(cellText=table_data, loc="center", cellLoc="left",
                   colWidths=[0.18, 0.17, 0.17, 0.17, 0.155, 0.155])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    tbl.scale(1.0, 1.5)
    for j in range(len(table_data[0])):
        tbl[(0, j)].set_facecolor("#dddddd")
        tbl[(0, j)].set_text_props(weight="bold")
    ax.set_title("Top-3 features by zone — three-way method comparison "
                 "(BD-50 attribution)",
                 fontsize=11, pad=10)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F02_top3_overlap_table.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F02_top3_overlap_table.png")


    # F03 — per-zone calibration: predicted prob (binned) vs observed exceedance
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.2), sharey=True)
    n_bins = 10
    bins = np.linspace(0, 1, n_bins + 1)
    for zi, z in enumerate(ZONE_ORDER):
        ax = axes[zi]
        mask = (zones_arr == z)
        if mask.sum() == 0:
            ax.text(0.5, 0.5, "no data", ha="center", va="center"); continue
        p_mag = magnet_probs[mask]; p_rf = rf_probs[mask]
        y     = y_bd[mask]
        for label, p, color in [("MAGNET", p_mag, "#e41a1c"),
                                  ("RF",     p_rf,  "#4daf4a")]:
            bin_idx = np.digitize(p, bins) - 1
            bin_idx = np.clip(bin_idx, 0, n_bins - 1)
            means_p, means_y, ns = [], [], []
            for b in range(n_bins):
                sel = (bin_idx == b)
                if sel.sum() == 0: continue
                means_p.append(p[sel].mean())
                means_y.append(y[sel].mean())
                ns.append(sel.sum())
            ax.scatter(means_p, means_y, s=[10 + 2 * n for n in ns],
                       alpha=0.7, color=color, label=label, edgecolor="black",
                       linewidth=0.4)
        ax.plot([0, 1], [0, 1], lw=0.7, ls="--", color="grey")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_xlabel("predicted P(As > 50)", fontsize=9)
        if zi == 0:
            ax.set_ylabel("observed exceedance rate", fontsize=9)
        ax.set_title(f"{z.replace('_', ' ')}\nn={int(mask.sum())} "
                     f"prev={float(y.mean()):.2f}",
                     fontsize=10)
        ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("Per-zone reliability diagram — MAGNET vs RF (BD-50)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F03_calibration_per_zone.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F03_calibration_per_zone.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: top-3 features per zone × method (BD-50)")
    print("=" * 72)
    for z in ZONE_ORDER:
        print(f"\n  {z}:")
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            feats = ", ".join(f"{r['feature']}({r['score_norm']:.2f})"
                              for _, r in sub.iterrows())
            print(f"    {m:11s}  {feats or '—'}")

    print("\n" + "=" * 72)
    print("Method-pair Jaccard overlap of top-3 per zone")
    print("=" * 72)
    for z in ZONE_ORDER:
        print(f"\n  {z}:")
        sub = overlap_df[overlap_df["zone"] == z]
        for _, r in sub.iterrows():
            print(f"    {r['method_a']:11s} ∩ {r['method_b']:11s} "
                  f"-> Jaccard={r['jaccard']:.2f}  shared=[{r['shared_features']}]")

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 20b [withdrawn] — H2 three-way attribution convergence (As-leakage controlled)
# source: scripts/20b_interpretation_no_As.py
# ----------------------------------------------------------------------------
def step_20b():
    """
    Paper 4 / Step 9b — Interpretation re-run with As_wet REMOVED from inputs.

    Script 20 result diagnosed: both MAGNET-IG and RF-SHAP put As_wet at
    the top of every zone's attribution ranking — pure baseline-target
    autocorrelation, not mechanism. PCMCI sidestepped this because it
    operated on Δ-As (target = change, not endpoint), so the As-baseline
    contribution had already been differenced out.

    This script re-runs the same 3-way comparison with As_wet excluded from
    the input feature set, forcing MAGNET and RF to find a non-trivial
    mechanism story comparable to PCMCI's. Outputs land under different file
    stems (in_T04*..in_T06*, in_F04..in_F06) so script-20 results remain on
    record for transparency.

    Compare three independent attribution methods for the BD-50 endpoint
    As-exceedance prediction, aggregated per zone:

        1. PCMCI:  zone-stratified bootstrap stability of each baseline-
                   geochem feature as a Δ-As parent (already computed in
                   output/tables/zs_T02_zone_stratified_bootstrap.csv).
        2. MAGNET: per-zone mean |Integrated Gradients| of the BD-50 logit
                   w.r.t. each baseline-geochem input feature, computed on
                   a MAGNET v3 classifier trained on the FULL Tier B cohort
                   (no LOZO — interpretation needs the model that has seen
                   every zone).
        3. RF:     per-zone mean |SHAP| value of each baseline-geochem
                   input feature on a RandomForestClassifier trained on
                   the same FULL cohort.

    The headline science claim: if all three methods independently rank
    the SAME zone-specific features highest, the zone-stratified
    mechanism portfolio is methodologically over-determined — the
    strongest defence against single-method critique.

    Calibration: per-zone reliability diagrams of MAGNET probabilities
    vs RF probabilities at the BD 50 threshold.

    Outputs (output/tables/):
        in_T01_mechanism_portfolio.csv     long table per (zone, method,
                                             feature, rank, score)
        in_T02_top3_per_zone.csv           top-3 features per (zone, method)
                                             — the headline view
        in_T03_method_overlap.csv          for each (zone, method-pair),
                                             Jaccard overlap of top-3 sets

    Outputs (output/figures/):
        in_F01_attribution_heatmap.png     3 panels (PCMCI / MAGNET / RF)
                                             × zones × geochem features
        in_F02_top3_overlap_table.png      tabular figure of top-3
                                             per-zone-per-method
        in_F03_calibration_per_zone.png    reliability diagram per zone
                                             for MAGNET vs RF
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    import shap

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Architecture (matches v3 / script 18)
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
        "Z4_Inland":             ["PO4", "pH", "Fe"],
    }
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]

    BD_THR = float(BD_LIMITS["As"])
    N_IG_STEPS = 32  # integrated-gradients integration steps


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier B + drivers")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    DRV_SEASONAL = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
                    "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    # Exclude As_wet from inputs to break baseline-target autocorrelation
    GEOCHEM_PARAMS_NO_AS = [p for p in GEOCHEM_PARAMS if p != "As"]
    GEOCHEM_BASELINE = [f"{p}_wet" for p in GEOCHEM_PARAMS_NO_AS]

    df = tier_b.merge(
        drv[["well_id"] + DRV_SEASONAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude", "As_dry"], how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_BASELINE
                      + DRV_SEASONAL)
    df = df.reset_index(drop=True)
    y_bd = (df["As_dry"] > BD_THR).astype(int).to_numpy()
    print(f"  rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}  "
          f"BD-50 prevalence: {y_bd.mean():.3f}")


    # ----------------------------------------------------------------- DISTANCES
    def haversine_pairwise(lat, lon):
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D, k, restrict_mask=None):
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0: continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i)); dst_list.append(nbr)
        if not src_list: return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list); dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        return np.unique(both.T, axis=0).T.astype(np.int64)


    def build_edges(sub_df, feat_cols, scaler_x, imp):
        lat = sub_df["Latitude"].to_numpy(); lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_BASELINE if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full, train_zone_list, train_idx,
                                        imp, scaler_x, feat_cols):
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_wet") for p in parents
                           if f"{p}_wet" in feat_cols]
            if not parent_cols: continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0: continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetClassifier(nn.Module):
        def __init__(self, in_dim, hidden, heads, n_targets, dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_targets),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- TRAIN MAGNET ON FULL TIER B
    print("\n" + "=" * 72)
    print("Train MAGNET v3 cls on FULL Tier B cohort (no LOZO — for interpretation)")
    print("=" * 72)
    n = len(df)
    perm = rng.permutation(n)
    n_val = max(1, int(VAL_FRAC * n))
    val_idx = perm[:n_val]; tr_idx = perm[n_val:]

    X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
    imp  = SimpleImputer(strategy="median").fit(X_full[tr_idx])
    sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx]))
    X_std_base = sc_x.transform(imp.transform(X_full))
    Z_dist = compute_zone_distance_features(df, ZONE_ORDER, tr_idx,
                                              imp, sc_x, BASE_FEAT_COLS)
    sc_z = StandardScaler().fit(Z_dist[tr_idx])
    Z_std = sc_z.transform(Z_dist)
    X_std = np.hstack([X_std_base, Z_std]).astype(np.float32)
    in_dim = X_std.shape[1]
    edge_idx, edge_attr = build_edges(df, BASE_FEAT_COLS, sc_x, imp)

    X_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
    edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
    attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
    Y_t = torch.tensor(y_bd.astype(np.float32).reshape(-1, 1), device=DEVICE)
    tr_mask  = torch.zeros(n, dtype=torch.bool, device=DEVICE); tr_mask[tr_idx] = True
    val_mask = torch.zeros(n, dtype=torch.bool, device=DEVICE); val_mask[val_idx] = True

    n_pos = float(y_bd[tr_idx].sum()); n_neg = float(len(tr_idx) - n_pos)
    pos_w = torch.tensor([(n_neg / n_pos) if n_pos > 0 else 1.0],
                          dtype=torch.float32, device=DEVICE)

    model = MagnetClassifier(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                              n_targets=1, dropout=DROPOUT,
                              edge_dim=NUM_EDGE_TYPES).to(DEVICE)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    bce = nn.BCEWithLogitsLoss(pos_weight=pos_w)

    best_val = float("inf"); best_state = None; bad = 0
    for epoch in range(MAX_EPOCHS):
        model.train(); opt.zero_grad()
        logits = model(X_t, edge_t, attr_t)
        loss_tr = bce(logits[tr_mask], Y_t[tr_mask])
        loss_tr.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        model.eval()
        with torch.no_grad():
            logits = model(X_t, edge_t, attr_t)
            loss_val = bce(logits[val_mask], Y_t[val_mask]).item()
        if loss_val < best_val - 1e-5:
            best_val = loss_val
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            bad = 0
        else:
            bad += 1
            if bad >= PATIENCE: break
    model.load_state_dict(best_state)
    print(f"  done. epochs={epoch+1}  best_val_loss={best_val:.4f}")

    # Get full-cohort BD probabilities for calibration figure
    model.eval()
    with torch.no_grad():
        magnet_logits = model(X_t, edge_t, attr_t).cpu().numpy().ravel()
    magnet_probs = 1.0 / (1.0 + np.exp(-magnet_logits))


    # ----------------------------------------------------------------- INTEGRATED GRADIENTS
    print("\n" + "=" * 72)
    print("Computing Integrated Gradients per node (BD-50 logit)")
    print("=" * 72)
    # IG: attribution(x) = (x - x') * ∫_0^1 ∂f/∂x|_{x' + α(x-x')} dα
    # Approximate the integral with N_IG_STEPS Riemann sums.
    # Baseline x' = ZERO in standardised feature space (mean of train data).
    model.eval()
    X_zero = torch.zeros_like(X_t)
    ig = torch.zeros_like(X_t)
    edge_t_const = edge_t  # graph stays fixed
    attr_t_const = attr_t

    for step in range(1, N_IG_STEPS + 1):
        alpha = step / N_IG_STEPS
        X_alpha = (X_zero + alpha * (X_t - X_zero)).clone().detach().requires_grad_(True)
        logits = model(X_alpha, edge_t_const, attr_t_const)
        target = logits[:, 0].sum()  # sum over nodes; ∂target/∂X_alpha gives per-node grads
        grads = torch.autograd.grad(target, X_alpha, retain_graph=False)[0]
        ig = ig + grads.detach()
    ig = ig * (X_t - X_zero) / N_IG_STEPS
    ig_np = ig.cpu().numpy()  # shape (n_nodes, in_dim)

    # Aggregate per zone × per BASE-GEOCHEM feature
    geochem_idx = [BASE_FEAT_COLS.index(f"{p}_wet") for p in GEOCHEM_PARAMS_NO_AS]
    ig_geochem = np.abs(ig_np[:, geochem_idx])  # n × 15 (As excluded)
    zones_arr = df["Zone"].to_numpy()


    # ----------------------------------------------------------------- TRAIN RF + SHAP
    print("\n" + "=" * 72)
    print("Training RF on full Tier B + computing SHAP")
    print("=" * 72)
    imp_rf = SimpleImputer(strategy="median").fit(X_full)
    X_rf = imp_rf.transform(X_full)
    rf = RandomForestClassifier(
        n_estimators=500, max_features="sqrt", min_samples_leaf=5,
        class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
    )
    rf.fit(X_rf, y_bd)
    rf_probs = rf.predict_proba(X_rf)[:, 1]

    print("  computing TreeSHAP (this may take a moment)...")
    explainer = shap.TreeExplainer(rf)
    shap_vals = explainer.shap_values(X_rf, check_additivity=False)
    # shap >= 0.40 returns shape (n, n_features, n_classes) for sklearn forests.
    if isinstance(shap_vals, list):
        shap_arr = shap_vals[1]
    elif shap_vals.ndim == 3:
        # (n, n_features, n_classes)
        shap_arr = shap_vals[..., 1]
    else:
        shap_arr = shap_vals
    shap_geochem = np.abs(shap_arr[:, geochem_idx])  # n × 15 (As excluded)


    # ----------------------------------------------------------------- AGGREGATE PER ZONE
    print("\n" + "=" * 72)
    print("Building zone × method × feature attribution table")
    print("=" * 72)
    # Load PCMCI bootstrap stability table for Tier B seasonal
    pc_boot = pd.read_csv(TABLE_DIR / "zs_T02_zone_stratified_bootstrap.csv")
    pc_boot_b = pc_boot[pc_boot["Cohort"] == "TierB_seasonal"]

    records = []
    for z in ZONE_ORDER:
        mask_z = (zones_arr == z)
        if mask_z.sum() == 0: continue
        # MAGNET attribution
        mag_per_feat = ig_geochem[mask_z].mean(axis=0)  # 16
        # RF SHAP
        rf_per_feat  = shap_geochem[mask_z].mean(axis=0)
        # Normalise within zone for rank-comparable scores (max=1)
        mag_norm = mag_per_feat / (mag_per_feat.max() + 1e-9)
        rf_norm  = rf_per_feat  / (rf_per_feat.max()  + 1e-9)
        for fi, p in enumerate(GEOCHEM_PARAMS_NO_AS):
            records.append({"zone": z, "feature": p, "method": "MAGNET_IG",
                            "score_raw": float(mag_per_feat[fi]),
                            "score_norm": float(mag_norm[fi])})
            records.append({"zone": z, "feature": p, "method": "RF_SHAP",
                            "score_raw": float(rf_per_feat[fi]),
                            "score_norm": float(rf_norm[fi])})
        # PCMCI bootstrap stability for this zone (TierB seasonal)
        pc_z = pc_boot_b[pc_boot_b["Zone"] == z]
        pc_norm = {}
        if len(pc_z):
            max_freq = pc_z["stability_freq"].max() or 1.0
        for _, r in pc_z.iterrows():
            records.append({"zone": z, "feature": r["parent"],
                            "method": "PCMCI_boot",
                            "score_raw": float(r["stability_freq"]),
                            "score_norm": float(r["stability_freq"] / max_freq)})

    attr_long = pd.DataFrame(records)
    attr_long.to_csv(TABLE_DIR / "in_T04_mechanism_portfolio_noAs.csv", index=False)
    print(f"  wrote in_T04_mechanism_portfolio_noAs.csv ({len(attr_long)} rows)")

    # Top-3 per zone per method
    top3_rows = []
    for (z, method), g in attr_long.groupby(["zone", "method"]):
        g_sorted = g.sort_values("score_norm", ascending=False).head(3)
        for rank, (_, r) in enumerate(g_sorted.iterrows(), start=1):
            top3_rows.append({"zone": z, "method": method, "rank": rank,
                              "feature": r["feature"],
                              "score_norm": r["score_norm"],
                              "score_raw": r["score_raw"]})
    top3 = pd.DataFrame(top3_rows)
    top3.to_csv(TABLE_DIR / "in_T05_top3_per_zone_noAs.csv", index=False)
    print(f"  wrote in_T05_top3_per_zone_noAs.csv ({len(top3)} rows)")

    # Pairwise top-3 Jaccard overlap per zone
    overlap_rows = []
    for z in ZONE_ORDER:
        sets_by_m = {}
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            sets_by_m[m] = set(sub["feature"].tolist())
        methods = list(sets_by_m.keys())
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                a, b = sets_by_m[methods[i]], sets_by_m[methods[j]]
                if not (a or b): continue
                jac = len(a & b) / max(1, len(a | b))
                overlap_rows.append({"zone": z, "method_a": methods[i],
                                     "method_b": methods[j],
                                     "n_a": len(a), "n_b": len(b),
                                     "n_intersect": len(a & b),
                                     "n_union": len(a | b),
                                     "jaccard": jac,
                                     "shared_features": ",".join(sorted(a & b))})
    overlap_df = pd.DataFrame(overlap_rows)
    overlap_df.to_csv(TABLE_DIR / "in_T06_method_overlap_noAs.csv", index=False)
    print(f"  wrote in_T06_method_overlap_noAs.csv ({len(overlap_df)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F01 — attribution heatmap, 3 panels (one per method) × zones × geochem
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    methods_view = [("PCMCI_boot", "PCMCI bootstrap stability"),
                     ("MAGNET_IG",  "MAGNET |IG| (normalised)"),
                     ("RF_SHAP",    "RF |SHAP| (normalised)")]
    for ai, (mkey, title) in enumerate(methods_view):
        ax = axes[ai]
        mat = np.zeros((len(ZONE_ORDER), len(GEOCHEM_PARAMS_NO_AS)))
        for zi, z in enumerate(ZONE_ORDER):
            for fi, p in enumerate(GEOCHEM_PARAMS_NO_AS):
                sub = attr_long[(attr_long["zone"] == z) &
                                (attr_long["method"] == mkey) &
                                (attr_long["feature"] == p)]
                mat[zi, fi] = float(sub["score_norm"].iloc[0]) if len(sub) else np.nan
        im = ax.imshow(mat, aspect="auto", cmap="viridis",
                       vmin=0, vmax=1, interpolation="nearest")
        ax.set_xticks(np.arange(len(GEOCHEM_PARAMS_NO_AS)))
        ax.set_xticklabels(GEOCHEM_PARAMS_NO_AS, rotation=60, ha="right", fontsize=8)
        ax.set_yticks(np.arange(len(ZONE_ORDER)))
        ax.set_yticklabels([z.replace("_", " ") for z in ZONE_ORDER], fontsize=9)
        ax.set_title(title, fontsize=10)
        fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    fig.suptitle("Three-method mechanism portfolio (Tier B seasonal, BD-50)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F04_attribution_heatmap_noAs.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F04_attribution_heatmap_noAs.png")


    # F02 — top-3 per zone per method as a tabular figure
    fig, ax = plt.subplots(1, 1, figsize=(11, 4.8))
    ax.axis("off")
    table_data = [["Zone", "PCMCI top-3", "MAGNET top-3", "RF SHAP top-3", "Jac (PCMCI∩MAGNET)", "Jac (PCMCI∩RF)"]]
    for z in ZONE_ORDER:
        cells = [z.replace("_", " ")]
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            cells.append(", ".join(sub["feature"].tolist()) or "—")
        j_pm = overlap_df[(overlap_df["zone"] == z) &
                           (overlap_df["method_a"] == "PCMCI_boot") &
                           (overlap_df["method_b"] == "MAGNET_IG")]
        j_pr = overlap_df[(overlap_df["zone"] == z) &
                           (overlap_df["method_a"] == "PCMCI_boot") &
                           (overlap_df["method_b"] == "RF_SHAP")]
        cells.append(f"{j_pm['jaccard'].iloc[0]:.2f}" if len(j_pm) else "—")
        cells.append(f"{j_pr['jaccard'].iloc[0]:.2f}" if len(j_pr) else "—")
        table_data.append(cells)
    tbl = ax.table(cellText=table_data, loc="center", cellLoc="left",
                   colWidths=[0.18, 0.17, 0.17, 0.17, 0.155, 0.155])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    tbl.scale(1.0, 1.5)
    for j in range(len(table_data[0])):
        tbl[(0, j)].set_facecolor("#dddddd")
        tbl[(0, j)].set_text_props(weight="bold")
    ax.set_title("Top-3 features by zone — three-way method comparison "
                 "(BD-50 attribution)",
                 fontsize=11, pad=10)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F05_top3_overlap_table_noAs.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F05_top3_overlap_table_noAs.png")


    # F03 — per-zone calibration: predicted prob (binned) vs observed exceedance
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.2), sharey=True)
    n_bins = 10
    bins = np.linspace(0, 1, n_bins + 1)
    for zi, z in enumerate(ZONE_ORDER):
        ax = axes[zi]
        mask = (zones_arr == z)
        if mask.sum() == 0:
            ax.text(0.5, 0.5, "no data", ha="center", va="center"); continue
        p_mag = magnet_probs[mask]; p_rf = rf_probs[mask]
        y     = y_bd[mask]
        for label, p, color in [("MAGNET", p_mag, "#e41a1c"),
                                  ("RF",     p_rf,  "#4daf4a")]:
            bin_idx = np.digitize(p, bins) - 1
            bin_idx = np.clip(bin_idx, 0, n_bins - 1)
            means_p, means_y, ns = [], [], []
            for b in range(n_bins):
                sel = (bin_idx == b)
                if sel.sum() == 0: continue
                means_p.append(p[sel].mean())
                means_y.append(y[sel].mean())
                ns.append(sel.sum())
            ax.scatter(means_p, means_y, s=[10 + 2 * n for n in ns],
                       alpha=0.7, color=color, label=label, edgecolor="black",
                       linewidth=0.4)
        ax.plot([0, 1], [0, 1], lw=0.7, ls="--", color="grey")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_xlabel("predicted P(As > 50)", fontsize=9)
        if zi == 0:
            ax.set_ylabel("observed exceedance rate", fontsize=9)
        ax.set_title(f"{z.replace('_', ' ')}\nn={int(mask.sum())} "
                     f"prev={float(y.mean()):.2f}",
                     fontsize=10)
        ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("Per-zone reliability diagram — MAGNET vs RF (BD-50)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "in_F06_calibration_per_zone_noAs.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote in_F06_calibration_per_zone_noAs.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: top-3 features per zone × method (BD-50)")
    print("=" * 72)
    for z in ZONE_ORDER:
        print(f"\n  {z}:")
        for m in ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]:
            sub = top3[(top3["zone"] == z) & (top3["method"] == m)]
            feats = ", ".join(f"{r['feature']}({r['score_norm']:.2f})"
                              for _, r in sub.iterrows())
            print(f"    {m:11s}  {feats or '—'}")

    print("\n" + "=" * 72)
    print("Method-pair Jaccard overlap of top-3 per zone")
    print("=" * 72)
    for z in ZONE_ORDER:
        print(f"\n  {z}:")
        sub = overlap_df[overlap_df["zone"] == z]
        for _, r in sub.iterrows():
            print(f"    {r['method_a']:11s} ∩ {r['method_b']:11s} "
                  f"-> Jaccard={r['jaccard']:.2f}  shared=[{r['shared_features']}]")

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 21 [withdrawn] — 2030 projection compute (raw probs; reframed to ranks by 21b — required upstream of P1)
# source: scripts/21_projection_2030.py
# ----------------------------------------------------------------------------
def step_21():
    """
    Paper 4 / Step 10 — 2030 endpoint As-exceedance projection.

    Setup:
        Cohort:    Tier C decadal (n=~217 well-depth pairs in Z1, Z2, Z3).
        Input:     2012 baseline geochem + observed 2012→2021 decadal driver Δ
                    (NDVI, EVI, GRACE_TWS, temp_C, tp_mm, swvl1, pop,
                     lc_changed_2012_2021), plus zone one-hot, depth, lat/lon,
                     plus 3 zone-context features (centroid distances in
                     PCMCI-parent geochem space).
        Target:    binary {As_2021dry > 10 (WHO), As_2021dry > 50 (BD)}.
        Encoder:   MAGNET v3 (2-layer GATv2, 3-edge-type spatial /
                    same_zone_geo / same_depth, hidden=64, 4 heads).
        Heads:     2 binary logits (multi-label BCE with pos_weight).

    Validation: leave-one-zone-out (3 folds: Z1/Z2/Z3) — same scheme as
    Step 7b Tier C classification baselines. Baseline best AUC was 0.65 (BD-50,
    LogReg) — sets the bar. We freeze the model and project only after this
    LOZO check is on record.

    Projection (status-quo / "current trajectory continues" scenario):
        Retrain MAGNET on FULL Tier C decadal cohort.
        Build 2030 input vector per well:
            baseline geochem = observed 2021_dry endpoint values
            driver Δ         = observed 2012→2021 decadal Δ (i.e. assume the
                                next 9 years of climate / land-use change
                                continue at the same rate)
        Output: per-well P(As_2030 > 10), P(As_2030 > 50), and per-zone
                aggregate shifts vs. observed 2021 exceedance rate.

    Outputs (output/tables/):
        pj_T01_lozo_metrics.csv          per-fold LOZO metrics on Tier C
        pj_T02_lozo_summary.csv          LOZO summary (model quality bar)
        pj_T03_per_well_projection.csv   per-well 2030 projection probs
        pj_T04_per_zone_shift.csv        observed 2021 vs projected 2030
                                          exceedance rates per zone

    Outputs (output/figures/):
        pj_F01_lozo_roc.png              ROC over concatenated LOZO folds
        pj_F02_2030_per_zone_shift.png   bar chart: 2021 observed vs
                                          2030 projected exceedance rates
        pj_F03_2030_risk_map.png         scatter map of well lat/lon
                                          coloured by P(2030 > 50)
        pj_F04_per_well_shift.png        per-well change in P(>50) from
                                          2021-trained inference vs 2030 projection
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  f1_score, balanced_accuracy_score,
                                  brier_score_loss, roc_curve)

    import torch
    import torch.nn as nn
    from torch_geometric.nn import GATv2Conv

    warnings.filterwarnings("ignore")

    DEVICE = ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device: {DEVICE}")
    torch.manual_seed(RANDOM_SEED)
    rng = np.random.default_rng(RANDOM_SEED)

    # Hyperparameters (matching v3)
    K_SPATIAL = 10
    K_SAME_ZONE = 10
    K_SAME_DEPTH = 5
    HIDDEN = 64
    HEADS = 4
    DROPOUT = 0.2
    LR = 1e-3
    WEIGHT_DECAY = 1e-4
    MAX_EPOCHS = 300
    PATIENCE = 30
    VAL_FRAC = 0.20

    EDGE_TYPES = ["spatial", "same_zone_geo", "same_depth"]
    NUM_EDGE_TYPES = len(EDGE_TYPES)

    DAG_PARENTS = {
        "Z1_Ganges_Tidal":       ["Fe", "pH", "Eh"],
        "Z2_Meghna_Estuarine":   ["EC", "TDS", "HCO3", "Cl"],
        "Z3_Chittagong_Coastal": ["HCO3", "PO4"],
    }
    ZONE_ORDER = list(DAG_PARENTS.keys())

    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}
    THR_KEYS = list(THRESHOLDS.keys())

    DRV_DECADAL = ["dNDVI_decadal", "dEVI_decadal", "dGRACE_TWS_decadal",
                    "dtemp_C_decadal", "dtp_mm_decadal", "dswvl1_decadal",
                    "dpop_decadal", "lc_changed_2012_2021"]
    GEOCHEM_2012 = [f"{p}_2012"    for p in GEOCHEM_PARAMS]
    GEOCHEM_2021 = [f"{p}_2021dry" for p in GEOCHEM_PARAMS]


    # ----------------------------------------------------------------- LOAD
    print("=" * 72)
    print("Loading Tier C + drivers")
    print("=" * 72)
    tier_c = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide.parquet")
    drv    = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")

    df = tier_c.merge(
        drv[["well_id"] + DRV_DECADAL],
        left_on="ID_norm_p4", right_on="well_id", how="inner",
    )
    df = df[df["Zone"].isin(ZONE_ORDER)].copy()
    df = df.dropna(subset=["Latitude", "Longitude", "As_2021dry"], how="any")
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONE_ORDER:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    df = df.reset_index(drop=True)

    BASE_FEAT_COLS = (["Latitude", "Longitude", "Depth_m"]
                      + [f"is_{z}" for z in ZONE_ORDER]
                      + GEOCHEM_2012     # baseline geochem at TRAIN time = 2012
                      + DRV_DECADAL)
    print(f"  rows: {len(df)}  base features: {len(BASE_FEAT_COLS)}")
    print(f"  zones: {df['Zone'].value_counts().to_dict()}")

    y_who = (df["As_2021dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_bd  = (df["As_2021dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    print(f"  observed 2021_dry exceedance: WHO_10={y_who.mean():.3f}  "
          f"BD_50={y_bd.mean():.3f}")

    # How many wells have BOTH 2012 and 2021 geochem (needed for projection)?
    n_proj_ready = df[GEOCHEM_2021].notna().all(axis=1).sum()
    print(f"  rows with full 2021_dry geochem (projection ready): {n_proj_ready}")


    # ----------------------------------------------------------------- DISTANCES + EDGES
    def haversine_pairwise(lat, lon):
        R = 6371.0088
        lat_r = np.radians(lat); lon_r = np.radians(lon)
        dlat = lat_r[:, None] - lat_r[None, :]
        dlon = lon_r[:, None] - lon_r[None, :]
        a = (np.sin(dlat / 2) ** 2
             + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :]
               * np.sin(dlon / 2) ** 2)
        return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


    def knn_from_distance(D, k, restrict_mask=None):
        n = D.shape[0]
        Dm = D.copy().astype(float)
        np.fill_diagonal(Dm, np.inf)
        if restrict_mask is not None:
            Dm = np.where(restrict_mask, Dm, np.inf)
        src_list, dst_list = [], []
        for i in range(n):
            valid = np.where(np.isfinite(Dm[i]))[0]
            if len(valid) == 0: continue
            kk = min(k, len(valid))
            nbr = valid[np.argpartition(Dm[i, valid], kth=kk - 1)[:kk]]
            src_list.append(np.full(kk, i)); dst_list.append(nbr)
        if not src_list: return np.zeros((2, 0), dtype=np.int64)
        src = np.concatenate(src_list); dst = np.concatenate(dst_list)
        both = np.hstack([np.stack([src, dst]), np.stack([dst, src])])
        return np.unique(both.T, axis=0).T.astype(np.int64)


    def build_edges(sub_df, feat_cols, scaler_x, imp):
        lat = sub_df["Latitude"].to_numpy(); lon = sub_df["Longitude"].to_numpy()
        zones = sub_df["Zone"].to_numpy()
        depth_bins = sub_df["Depth_bin"].to_numpy()
        D_geo = haversine_pairwise(lat, lon)
        e_spatial = knn_from_distance(D_geo, K_SPATIAL)
        e_depth = knn_from_distance(D_geo, K_SAME_DEPTH,
                                     restrict_mask=(depth_bins[:, None]
                                                    == depth_bins[None, :]))
        X_full = sub_df[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        geo_idx = [feat_cols.index(c) for c in GEOCHEM_2012 if c in feat_cols]
        G = X_std[:, geo_idx]
        D_geochem = np.sqrt(((G[:, None, :] - G[None, :, :]) ** 2).sum(-1))
        e_zone = knn_from_distance(D_geochem, K_SAME_ZONE,
                                    restrict_mask=(zones[:, None]
                                                   == zones[None, :]))
        type_arrays = [e_spatial, e_zone, e_depth]
        edge_index = np.hstack(type_arrays)
        edge_attr  = np.zeros((edge_index.shape[1], NUM_EDGE_TYPES),
                              dtype=np.float32)
        cursor = 0
        for ti, arr in enumerate(type_arrays):
            edge_attr[cursor:cursor + arr.shape[1], ti] = 1.0
            cursor += arr.shape[1]
        return edge_index, edge_attr


    def compute_zone_distance_features(df_full, train_zone_list, train_idx,
                                        imp, scaler_x, feat_cols):
        """Centroid distance in PCMCI-parent geochem space (using `*_2012`
        columns). Returned shape (n, len(train_zone_list))."""
        X_full = df_full[feat_cols].to_numpy(dtype=float)
        X_std  = scaler_x.transform(imp.transform(X_full))
        n = len(df_full)
        out = np.zeros((n, len(train_zone_list)), dtype=np.float32)
        zones_full = df_full["Zone"].to_numpy()
        for zi, z in enumerate(train_zone_list):
            parents = DAG_PARENTS[z]
            parent_cols = [feat_cols.index(f"{p}_2012") for p in parents
                           if f"{p}_2012" in feat_cols]
            if not parent_cols: continue
            in_zone_train = train_idx[zones_full[train_idx] == z]
            if len(in_zone_train) == 0: continue
            centroid = X_std[in_zone_train][:, parent_cols].mean(axis=0)
            diffs = X_std[:, parent_cols] - centroid
            out[:, zi] = np.sqrt((diffs ** 2).sum(axis=1))
        return out


    # ----------------------------------------------------------------- MODEL
    class MagnetClassifier(nn.Module):
        def __init__(self, in_dim, hidden, heads, n_targets, dropout, edge_dim):
            super().__init__()
            self.proj = nn.Linear(in_dim, hidden)
            self.norm0 = nn.LayerNorm(hidden)
            self.gat1 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm1 = nn.LayerNorm(hidden)
            self.gat2 = GATv2Conv(hidden, hidden // heads, heads=heads,
                                   dropout=dropout, edge_dim=edge_dim,
                                   add_self_loops=True)
            self.norm2 = nn.LayerNorm(hidden)
            self.head = nn.Sequential(
                nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(dropout),
                nn.Linear(hidden, n_targets),
            )

        def forward(self, x, edge_index, edge_attr):
            h = self.norm0(self.proj(x))
            h1 = self.gat1(h, edge_index, edge_attr=edge_attr)
            h = self.norm1(h + h1)
            h2 = self.gat2(h, edge_index, edge_attr=edge_attr)
            h = self.norm2(h + h2)
            return self.head(h)


    # ----------------------------------------------------------------- METRICS
    def fold_metrics_cls(y_true, p_pred):
        p = np.clip(p_pred, 1e-9, 1 - 1e-9)
        yhat = (p >= 0.5).astype(int)
        n_pos = int(y_true.sum()); n_neg = int((1 - y_true).sum())
        out = {}
        if n_pos > 0 and n_neg > 0:
            out["roc_auc"] = float(roc_auc_score(y_true, p))
            out["avg_precision"] = float(average_precision_score(y_true, p))
            out["f1"] = float(f1_score(y_true, yhat, zero_division=0))
            out["sensitivity"] = float(((yhat == 1) & (y_true == 1)).sum() / n_pos)
            out["specificity"] = float(((yhat == 0) & (y_true == 0)).sum() / n_neg)
            out["balanced_acc"] = float(balanced_accuracy_score(y_true, yhat))
        else:
            out.update({k: np.nan for k in ["roc_auc", "avg_precision", "f1",
                                             "sensitivity", "specificity",
                                             "balanced_acc"]})
        out["brier"] = float(brier_score_loss(y_true, p))
        out["prevalence_test"] = float(y_true.mean())
        return out


    # ----------------------------------------------------------------- TRAIN ON SUBSET
    def train_one(X_std, edge_idx, edge_attr, Y, tr_idx, val_idx,
                  in_dim, n_targets):
        """Fit a MagnetClassifier on (tr_idx ∪ val_idx) inductively.
        Returns the trained model."""
        X_t  = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        Y_t  = torch.tensor(Y, dtype=torch.float32, device=DEVICE)
        edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
        attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
        tr_mask  = torch.zeros(X_std.shape[0], dtype=torch.bool, device=DEVICE)
        val_mask = torch.zeros_like(tr_mask)
        tr_mask[tr_idx]  = True
        val_mask[val_idx] = True

        pos_w = []
        for j in range(n_targets):
            n_pos = float(Y[tr_idx, j].sum())
            n_neg = float(len(tr_idx) - n_pos)
            pos_w.append((n_neg / n_pos) if n_pos > 0 else 1.0)
        pos_w_t = torch.tensor(pos_w, dtype=torch.float32, device=DEVICE)

        model = MagnetClassifier(in_dim=in_dim, hidden=HIDDEN, heads=HEADS,
                                  n_targets=n_targets, dropout=DROPOUT,
                                  edge_dim=NUM_EDGE_TYPES).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
        bce = nn.BCEWithLogitsLoss(pos_weight=pos_w_t)

        best_val = float("inf"); best_state = None; bad = 0
        for epoch in range(MAX_EPOCHS):
            model.train(); opt.zero_grad()
            logits = model(X_t, edge_t, attr_t)
            loss_tr = bce(logits[tr_mask], Y_t[tr_mask])
            loss_tr.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            model.eval()
            with torch.no_grad():
                logits = model(X_t, edge_t, attr_t)
                loss_val = bce(logits[val_mask], Y_t[val_mask]).item()
            if loss_val < best_val - 1e-5:
                best_val = loss_val
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                bad = 0
            else:
                bad += 1
                if bad >= PATIENCE: break
        if best_state is not None:
            model.load_state_dict(best_state)
        return model, best_val, epoch + 1


    # ----------------------------------------------------------------- LOZO
    print("\n" + "=" * 72)
    print("LOZO eval on Tier C decadal — model-quality bar before projecting")
    print("=" * 72)
    all_rows = []
    preds_all = {tn: {"y": [], "p": []} for tn in THR_KEYS}
    for fold_z in ZONE_ORDER:
        train_idx_full = np.where((df["Zone"] != fold_z).to_numpy())[0]
        test_idx       = np.where((df["Zone"] == fold_z).to_numpy())[0]

        perm = rng.permutation(train_idx_full)
        n_val = max(1, int(VAL_FRAC * len(perm)))
        val_idx_full = perm[:n_val]
        tr_idx_full  = perm[n_val:]

        X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
        Y = np.stack([y_who, y_bd], axis=1).astype(np.float32)

        imp = SimpleImputer(strategy="median").fit(X_full[tr_idx_full])
        sc_x = StandardScaler().fit(imp.transform(X_full[tr_idx_full]))
        X_std_base = sc_x.transform(imp.transform(X_full))

        train_zones = [z for z in ZONE_ORDER if z != fold_z]
        Z_dist = compute_zone_distance_features(df, train_zones, tr_idx_full,
                                                  imp, sc_x, BASE_FEAT_COLS)
        sc_z = StandardScaler().fit(Z_dist[tr_idx_full])
        Z_std = sc_z.transform(Z_dist)
        X_std = np.hstack([X_std_base, Z_std]).astype(np.float32)

        edge_idx, edge_attr = build_edges(df, BASE_FEAT_COLS, sc_x, imp)

        model, best_val, epochs = train_one(
            X_std, edge_idx, edge_attr, Y,
            np.concatenate([tr_idx_full, val_idx_full]),
            val_idx_full, X_std.shape[1], n_targets=2,
        )

        model.eval()
        X_t = torch.tensor(X_std, dtype=torch.float32, device=DEVICE)
        edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
        attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
        with torch.no_grad():
            logits = model(X_t, edge_t, attr_t).cpu().numpy()
            probs = 1.0 / (1.0 + np.exp(-logits))

        print(f"  held out: {fold_z}  n_test={len(test_idx)}  epochs={epochs}")
        for j, tn in enumerate(THR_KEYS):
            y_te = Y[test_idx, j]
            p_te = probs[test_idx, j]
            m = fold_metrics_cls(y_te, p_te)
            m.update({"n_test": len(test_idx),
                      "n_test_pos": int(y_te.sum()),
                      "epochs_trained": epochs,
                      "best_val_loss": float(best_val)})
            all_rows.append({"cohort": "Tier_C", "scale": "decadal",
                             "threshold": tn, "model": "MAGNET_v3_C",
                             "fold_zone": fold_z, **m})
            preds_all[tn]["y"].extend(y_te.tolist())
            preds_all[tn]["p"].extend(p_te.tolist())
            print(f"    {tn:7s}  AUC={m['roc_auc']:.3f}  AP={m['avg_precision']:.3f}  "
                  f"sens={m['sensitivity']:.2f}  pos={m['n_test_pos']}")


    metrics_df = pd.DataFrame(all_rows)
    metrics_df.to_csv(TABLE_DIR / "pj_T01_lozo_metrics.csv", index=False)
    print(f"\nWrote pj_T01_lozo_metrics.csv ({len(metrics_df)} rows)")

    lozo_summary = (metrics_df.groupby(["threshold", "model"], as_index=False)
                    .agg(roc_auc_mean=("roc_auc", "mean"),
                         roc_auc_std=("roc_auc", "std"),
                         ap_mean=("avg_precision", "mean"),
                         f1_mean=("f1", "mean"),
                         sensitivity_mean=("sensitivity", "mean"),
                         specificity_mean=("specificity", "mean"),
                         brier_mean=("brier", "mean"),
                         n_folds=("fold_zone", "count")))
    lozo_summary.to_csv(TABLE_DIR / "pj_T02_lozo_summary.csv", index=False)
    print(f"Wrote pj_T02_lozo_summary.csv ({len(lozo_summary)} rows)")
    print("\nLOZO summary:")
    print(lozo_summary.round(3).to_string(index=False))


    # ----------------------------------------------------------------- TRAIN ON FULL TIER C
    print("\n" + "=" * 72)
    print("Train MAGNET v3 on FULL Tier C (projection engine)")
    print("=" * 72)
    n = len(df)
    perm = rng.permutation(n)
    n_val = max(1, int(VAL_FRAC * n))
    val_idx = perm[:n_val]; tr_idx = perm[n_val:]

    X_full = df[BASE_FEAT_COLS].to_numpy(dtype=float)
    Y = np.stack([y_who, y_bd], axis=1).astype(np.float32)
    imp_full = SimpleImputer(strategy="median").fit(X_full[tr_idx])
    sc_x_full = StandardScaler().fit(imp_full.transform(X_full[tr_idx]))
    X_std_base = sc_x_full.transform(imp_full.transform(X_full))

    Z_dist = compute_zone_distance_features(df, ZONE_ORDER, tr_idx,
                                              imp_full, sc_x_full, BASE_FEAT_COLS)
    sc_z_full = StandardScaler().fit(Z_dist[tr_idx])
    Z_std = sc_z_full.transform(Z_dist)
    X_std_train = np.hstack([X_std_base, Z_std]).astype(np.float32)

    edge_idx_full, edge_attr_full = build_edges(df, BASE_FEAT_COLS,
                                                  sc_x_full, imp_full)

    model_full, best_val_full, epochs_full = train_one(
        X_std_train, edge_idx_full, edge_attr_full, Y,
        np.concatenate([tr_idx, val_idx]), val_idx,
        X_std_train.shape[1], n_targets=2,
    )
    print(f"  trained: epochs={epochs_full}  best_val_loss={best_val_full:.4f}")


    # ----------------------------------------------------------------- 2030 PROJECTION
    print("\n" + "=" * 72)
    print("Building 2030 projection inputs (status-quo: 2021→2030 Δ = "
          "observed 2012→2021 Δ)")
    print("=" * 72)

    # Projection input vector — same column order as BASE_FEAT_COLS but with the
    # baseline-geochem block swapped from 2012 -> 2021_dry. Driver Δ is held at
    # the observed 2012→2021 value (status-quo). The model-known imputer / scaler
    # / zone-distance featuriser are reused (they were fit on the training
    # distribution; this is intentional — we are projecting through the same
    # learned function).
    df_proj = df.copy()
    # Swap baseline geochem
    for p in GEOCHEM_PARAMS:
        src, dst = f"{p}_2021dry", f"{p}_2012"
        if src in df_proj.columns:
            df_proj[dst] = df_proj[src]
    # Driver Δ already represents 2012→2021. Status-quo => same Δ for 2021→2030.

    X_proj = df_proj[BASE_FEAT_COLS].to_numpy(dtype=float)
    X_proj_base = sc_x_full.transform(imp_full.transform(X_proj))

    # Zone-context features computed AGAIN on the projection inputs because
    # baseline geochem changed. centroid for each zone is the train-portion
    # centroid in the ORIGINAL feature space (so projection wells now appear
    # as displaced from where they were in 2012).
    Z_proj = compute_zone_distance_features(df_proj, ZONE_ORDER, tr_idx,
                                              imp_full, sc_x_full, BASE_FEAT_COLS)
    Z_proj_std = sc_z_full.transform(Z_proj)
    X_std_proj = np.hstack([X_proj_base, Z_proj_std]).astype(np.float32)

    # Edges: same well locations, same depth bins, same zones — only the
    # geochem-similarity edges may shift slightly. Rebuild.
    edge_idx_proj, edge_attr_proj = build_edges(df_proj, BASE_FEAT_COLS,
                                                  sc_x_full, imp_full)

    # Inference for both 2021 (training-distribution input) and 2030 (projection)
    model_full.eval()
    def predict(X, edge_idx, edge_attr):
        X_t = torch.tensor(X, dtype=torch.float32, device=DEVICE)
        edge_t = torch.tensor(edge_idx, dtype=torch.long, device=DEVICE)
        attr_t = torch.tensor(edge_attr, dtype=torch.float32, device=DEVICE)
        with torch.no_grad():
            logits = model_full(X_t, edge_t, attr_t).cpu().numpy()
        return 1.0 / (1.0 + np.exp(-logits))

    probs_2021 = predict(X_std_train, edge_idx_full, edge_attr_full)
    probs_2030 = predict(X_std_proj,  edge_idx_proj, edge_attr_proj)

    # ----------------------------------------------------------------- WRITE PER-WELL
    proj_rows = []
    for i, row in df.iterrows():
        p2021_who, p2021_bd = float(probs_2021[i, 0]), float(probs_2021[i, 1])
        p2030_who, p2030_bd = float(probs_2030[i, 0]), float(probs_2030[i, 1])
        proj_rows.append({
            "well_id":  row["ID_norm_p4"],
            "pair_key": row["pair_key"],
            "Zone":     row["Zone"],
            "Depth_bin": row["Depth_bin"],
            "Latitude":  float(row["Latitude"]),
            "Longitude": float(row["Longitude"]),
            "As_2012":     float(row.get("As_2012",     np.nan)),
            "As_2021dry":  float(row.get("As_2021dry",  np.nan)),
            "obs_exceeds_WHO_10_2021": int(row["As_2021dry"] > THRESHOLDS["WHO_10"]),
            "obs_exceeds_BD_50_2021":  int(row["As_2021dry"] > THRESHOLDS["BD_50"]),
            "p_WHO_10_inferred_2021":  p2021_who,
            "p_BD_50_inferred_2021":   p2021_bd,
            "p_WHO_10_projected_2030": p2030_who,
            "p_BD_50_projected_2030":  p2030_bd,
            "delta_p_WHO_10":          p2030_who - p2021_who,
            "delta_p_BD_50":           p2030_bd  - p2021_bd,
        })
    proj_df = pd.DataFrame(proj_rows)
    proj_df.to_csv(TABLE_DIR / "pj_T03_per_well_projection.csv", index=False)
    print(f"Wrote pj_T03_per_well_projection.csv ({len(proj_df)} rows)")


    # Per-zone aggregate shift
    shift_rows = []
    for z in ZONE_ORDER:
        sub = proj_df[proj_df["Zone"] == z]
        if not len(sub): continue
        shift_rows.append({
            "zone": z, "n_wells": int(len(sub)),
            "obs_2021_WHO_10_rate": float(sub["obs_exceeds_WHO_10_2021"].mean()),
            "obs_2021_BD_50_rate":  float(sub["obs_exceeds_BD_50_2021"].mean()),
            "magnet_2021_WHO_10_p_mean":  float(sub["p_WHO_10_inferred_2021"].mean()),
            "magnet_2021_BD_50_p_mean":   float(sub["p_BD_50_inferred_2021"].mean()),
            "magnet_2030_WHO_10_p_mean":  float(sub["p_WHO_10_projected_2030"].mean()),
            "magnet_2030_BD_50_p_mean":   float(sub["p_BD_50_projected_2030"].mean()),
            "n_2030_p_WHO_10_above_0.5":  int((sub["p_WHO_10_projected_2030"] >= 0.5).sum()),
            "n_2030_p_BD_50_above_0.5":   int((sub["p_BD_50_projected_2030"] >= 0.5).sum()),
            "delta_WHO_10_p_mean":        float(sub["delta_p_WHO_10"].mean()),
            "delta_BD_50_p_mean":         float(sub["delta_p_BD_50"].mean()),
        })
    shift_df = pd.DataFrame(shift_rows)
    shift_df.to_csv(TABLE_DIR / "pj_T04_per_zone_shift.csv", index=False)
    print(f"Wrote pj_T04_per_zone_shift.csv ({len(shift_df)} rows)")
    print("\nPer-zone shift table:")
    print(shift_df.round(3).to_string(index=False))


    # ----------------------------------------------------------------- FIGURES
    # F01 — LOZO ROC
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for c, tn in enumerate(THR_KEYS):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        yp = preds_all[tn]
        if len(yp["y"]):
            y = np.asarray(yp["y"]); p = np.asarray(yp["p"])
            if len(np.unique(y)) >= 2:
                fpr, tpr, _ = roc_curve(y, p)
                auc = roc_auc_score(y, p)
                ax.plot(fpr, tpr, lw=1.2, color="#e41a1c",
                        label=f"MAGNET v3 Tier C (AUC={auc:.2f})")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(f"Tier C decadal — As_2021dry > {THRESHOLDS[tn]:g}",
                     fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=8, loc="lower right")
    fig.suptitle("LOZO ROC — Tier C decadal endpoint (model-quality bar "
                 "for the 2030 projection)", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F01_lozo_roc.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F01_lozo_roc.png")


    # F02 — per-zone shift
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    zones = shift_df["zone"].tolist()
    x = np.arange(len(zones))
    w = 0.27
    for c, (thr, label) in enumerate([("WHO_10", "WHO 10 µg/L"),
                                        ("BD_50",  "BD 50 µg/L")]):
        ax = axes[c]
        obs   = shift_df[f"obs_2021_{thr}_rate"].to_numpy()
        p21   = shift_df[f"magnet_2021_{thr}_p_mean"].to_numpy()
        p30   = shift_df[f"magnet_2030_{thr}_p_mean"].to_numpy()
        ax.bar(x - w, obs, w, label="observed 2021 rate", color="#999999",
               edgecolor="black", linewidth=0.5)
        ax.bar(x,     p21, w, label="MAGNET 2021 mean P", color="#377eb8",
               edgecolor="black", linewidth=0.5)
        ax.bar(x + w, p30, w, label="MAGNET 2030 mean P (status-quo)",
               color="#e41a1c", edgecolor="black", linewidth=0.5)
        ax.set_xticks(x)
        ax.set_xticklabels([z.replace("_", "\n") for z in zones], fontsize=9)
        ax.set_ylabel("exceedance fraction / mean prob")
        ax.set_ylim([0, 1.0])
        ax.set_title(label, fontsize=10)
        ax.legend(fontsize=8)
    fig.suptitle("Per-zone exceedance: observed 2021 vs MAGNET 2021 vs "
                 "MAGNET 2030 status-quo projection", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F02_2030_per_zone_shift.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F02_2030_per_zone_shift.png")


    # F03 — risk map (lat/lon scatter coloured by P(2030 > 50))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    for c, (thr, title) in enumerate([("WHO_10", "P(As_2030 > 10 µg/L)"),
                                        ("BD_50",  "P(As_2030 > 50 µg/L)")]):
        ax = axes[c]
        sc = ax.scatter(proj_df["Longitude"], proj_df["Latitude"],
                         c=proj_df[f"p_{thr}_projected_2030"],
                         cmap="magma_r", s=22, alpha=0.85,
                         edgecolor="black", linewidth=0.3,
                         vmin=0, vmax=1)
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"2030 status-quo projection — {title}", fontsize=10)
        fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02, label="probability")
    fig.suptitle("Per-well 2030 As-exceedance projection (status-quo scenario)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F03_2030_risk_map.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F03_2030_risk_map.png")


    # F04 — per-well shift in P(>50) from 2021 to 2030
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for c, thr in enumerate(["WHO_10", "BD_50"]):
        ax = axes[c]
        delta = proj_df[f"delta_p_{thr}"].to_numpy()
        zones_arr = proj_df["Zone"].to_numpy()
        bins = np.linspace(min(-0.6, delta.min()), max(0.6, delta.max()), 30)
        for z, color in zip(ZONE_ORDER, ["#1f77b4", "#ff7f0e", "#2ca02c"]):
            sel = (zones_arr == z)
            ax.hist(delta[sel], bins=bins, alpha=0.55, label=z,
                    color=color, edgecolor="black", linewidth=0.3)
        ax.axvline(0, color="black", lw=0.6, ls=":")
        ax.set_xlabel(f"Δ P(As > {THRESHOLDS[thr]:g}) — projected 2030 minus inferred 2021")
        ax.set_ylabel("number of wells")
        ax.set_title(f"Per-well shift, {thr}", fontsize=10)
        ax.legend(fontsize=8)
    fig.suptitle("Per-well 2030−2021 probability shift, by zone",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F04_per_well_shift.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F04_per_well_shift.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline 1: model-quality bar (LOZO mean)")
    print("=" * 72)
    print(lozo_summary[["threshold", "roc_auc_mean", "roc_auc_std",
                        "ap_mean", "sensitivity_mean", "specificity_mean"]]
          .round(3).to_string(index=False))

    print("\n" + "=" * 72)
    print("Headline 2: per-zone exceedance shift (2021 observed → 2030 projected)")
    print("=" * 72)
    print(shift_df[["zone", "n_wells",
                    "obs_2021_BD_50_rate", "magnet_2030_BD_50_p_mean",
                    "delta_BD_50_p_mean",
                    "obs_2021_WHO_10_rate", "magnet_2030_WHO_10_p_mean",
                    "delta_WHO_10_p_mean"]]
          .round(3).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 21b [withdrawn] — P1 2030 rank-based projection (headline)
# source: scripts/21b_projection_reframed.py
# ----------------------------------------------------------------------------
def step_21b():
    """
    Paper 4 / Step 10b — Projection reframed as relative risk RANKING.

    Script 21 produced absolute probabilities that are not defensible because:
      1. LOZO AUC on Tier C decadal is 0.58 (WHO) / 0.62 (BD) — the per-well
         classifier is weakly discriminative, not calibrated.
      2. The full-cohort training fit overfits (best_val_loss=0.001) so MAGNET
         2021 inference matches observed 2021 trivially — it is not
         independent validation.
      3. Substituting 2021_dry baseline-geochem for the 2012 baseline shifts
         the input distribution out of the training support, so the absolute
         2030 probabilities (e.g. Z2 BD-50 P=0.87) are extrapolations of a
         weak classifier.

    This script reads `pj_T03_per_well_projection.csv` (no retraining) and
    adds rank-based columns + caveat metadata that make the projection
    publishable as a RELATIVE risk ranking under a status-quo scenario,
    not as an absolute calibrated probability.

    Outputs (output/tables/):
        pj_T05_per_well_ranked.csv       per-well ranks + percentiles
        pj_T06_per_zone_ranking.csv      per-zone rank-shift summary
        pj_T07_caveats.csv               explicit caveats / model-quality
                                           caveat sheet to cite alongside
                                           any projection figure

    Outputs (output/figures/):
        pj_F05_2030_rank_map.png         risk RANK map (replaces F03)
        pj_F06_top_decile_per_zone.png   how many wells are in the top-10%
                                           projected-risk decile per zone
    """
    from pathlib import Path
    import sys

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt


    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal"]
    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}

    # Load per-well projection from script 21
    proj = pd.read_csv(TABLE_DIR / "pj_T03_per_well_projection.csv")
    print(f"Loaded {len(proj)} per-well projections.")

    # Per-well ranks within the FULL cohort (cross-zone) for each threshold.
    # Rank 1 = highest projected risk. Percentile = 1 - (rank-1)/N.
    for thr in ["WHO_10", "BD_50"]:
        col_p = f"p_{thr}_projected_2030"
        proj[f"rank_2030_{thr}"] = proj[col_p].rank(method="dense",
                                                      ascending=False).astype(int)
        proj[f"percentile_2030_{thr}"] = (
            1.0 - (proj[col_p].rank(method="average") - 1) / max(1, len(proj) - 1)
        )
        proj[f"top_decile_2030_{thr}"] = (
            proj[f"percentile_2030_{thr}"] >= 0.90).astype(int)

    # Also rank within each zone — useful for "where in this zone are the
    # highest-risk wells" maps.
    for thr in ["WHO_10", "BD_50"]:
        col_p = f"p_{thr}_projected_2030"
        proj[f"rank_within_zone_{thr}"] = (
            proj.groupby("Zone")[col_p]
                .rank(method="dense", ascending=False).astype(int))

    proj.to_csv(TABLE_DIR / "pj_T05_per_well_ranked.csv", index=False)
    print(f"Wrote pj_T05_per_well_ranked.csv ({len(proj)} rows, "
          f"{len(proj.columns)} cols)")


    # Per-zone rank-shift summary
    zone_rows = []
    for z in ZONE_ORDER:
        sub = proj[proj["Zone"] == z]
        if not len(sub): continue
        zone_rows.append({
            "zone": z, "n_wells": int(len(sub)),
            "obs_2021_BD_50_rate":   float(sub["obs_exceeds_BD_50_2021"].mean()),
            "obs_2021_WHO_10_rate":  float(sub["obs_exceeds_WHO_10_2021"].mean()),
            # Rank-based summaries
            "median_rank_2030_BD_50":  float(sub["rank_2030_BD_50"].median()),
            "median_rank_2030_WHO_10": float(sub["rank_2030_WHO_10"].median()),
            "share_in_top_decile_BD_50":  float(sub["top_decile_2030_BD_50"].mean()),
            "share_in_top_decile_WHO_10": float(sub["top_decile_2030_WHO_10"].mean()),
            "n_in_top_decile_BD_50":   int(sub["top_decile_2030_BD_50"].sum()),
            "n_in_top_decile_WHO_10":  int(sub["top_decile_2030_WHO_10"].sum()),
            # Median projected probability (NOT a calibrated forecast — for
            # internal comparison only)
            "median_p_2030_BD_50_uncalibrated":  float(sub["p_BD_50_projected_2030"].median()),
            "median_p_2030_WHO_10_uncalibrated": float(sub["p_WHO_10_projected_2030"].median()),
        })
    zone_df = pd.DataFrame(zone_rows)
    zone_df.to_csv(TABLE_DIR / "pj_T06_per_zone_ranking.csv", index=False)
    print(f"Wrote pj_T06_per_zone_ranking.csv ({len(zone_df)} rows)")


    # Caveat sheet — cite alongside any projection figure in the paper
    caveats = pd.DataFrame([
        {"caveat_id": "MQ_LOZO_AUC",
         "label": "Model-quality bar",
         "value": "Tier C decadal LOZO AUC: WHO_10=0.58, BD_50=0.62 (script 21).",
         "implication": ("The per-well classifier is weakly discriminative; "
                          "absolute probabilities are not calibrated. "
                          "Use ranks/percentiles, not raw probabilities, "
                          "in any policy-facing figure.")},
        {"caveat_id": "OVERFIT_TRAIN",
         "label": "Full-cohort training overfits",
         "value": "Full Tier C training: best_val_loss=0.001 at 291/300 epochs.",
         "implication": ("MAGNET's 2021 inference column matches observed 2021 "
                          "by training-fit, not by independent prediction. Do not "
                          "report MAGNET-2021 figures as validation; use the LOZO "
                          "AUC instead.")},
        {"caveat_id": "OOD_SHIFT",
         "label": "Projection input distribution shift",
         "value": ("2030 projection inputs use 2021_dry baseline geochem in "
                    "place of 2012 baseline (the trained input slot). The 2012 "
                    "→ 2021 baseline shift is real and uncontrolled."),
         "implication": ("The model is being applied outside the support of "
                          "its training distribution. Per-well absolute "
                          "probabilities are extrapolations; per-well RANK and "
                          "per-zone TOP-DECILE COUNT are the defensible outputs.")},
        {"caveat_id": "SCENARIO_ASSUMPTION",
         "label": "Status-quo scenario assumption",
         "value": ("2021→2030 driver Δ = observed 2012→2021 driver Δ; assumes "
                    "climate, land-use, GRACE-storage trajectories continue at "
                    "the same 9-year rate."),
         "implication": ("Departures from this trajectory (e.g. accelerated "
                          "salinity intrusion in Z2 under sea-level rise; "
                          "land-use intensification in Z3) are not represented. "
                          "Reviewers should treat as one scenario, not a forecast.")},
        {"caveat_id": "Z3_INSTABILITY",
         "label": "Z3 LOZO statistical power",
         "value": "Z3 fold has only 4 WHO-10 positives, 1 BD-50 positive.",
         "implication": ("Z3 LOZO AUCs (WHO 0.75, BD 0.78) are statistically "
                          "unstable. Treat per-zone rankings cautiously for "
                          "Z3 specifically.")},
    ])
    caveats.to_csv(TABLE_DIR / "pj_T07_caveats.csv", index=False)
    print(f"Wrote pj_T07_caveats.csv ({len(caveats)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F05 — risk RANK map (replaces F03 absolute-probability map)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    for c, (thr, label) in enumerate([("WHO_10", "WHO 10 µg/L"),
                                        ("BD_50",  "BD 50 µg/L")]):
        ax = axes[c]
        sc = ax.scatter(proj["Longitude"], proj["Latitude"],
                         c=proj[f"percentile_2030_{thr}"],
                         cmap="magma_r", s=22, alpha=0.85,
                         edgecolor="black", linewidth=0.3,
                         vmin=0, vmax=1)
        # Highlight top decile with larger marker
        top = proj[proj[f"top_decile_2030_{thr}"] == 1]
        ax.scatter(top["Longitude"], top["Latitude"],
                    facecolors="none", edgecolor="cyan", linewidth=1.0,
                    s=60, label=f"top decile (n={len(top)})")
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"2030 status-quo projection — RANK percentile, "
                     f"As > {label}", fontsize=10)
        fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02,
                      label="risk percentile (1.0 = highest)")
        ax.legend(fontsize=8, loc="upper right")
    fig.suptitle("Per-well 2030 As-exceedance RISK RANK\n"
                 "(absolute probabilities not defensible — see "
                 "pj_T07_caveats.csv)",
                 fontsize=11, y=1.04)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F05_2030_rank_map.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F05_2030_rank_map.png")


    # F06 — top-decile share per zone (the headline-defensible policy view)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    zones = zone_df["zone"].tolist()
    x = np.arange(len(zones))
    w = 0.35
    for c, (thr, label) in enumerate([("WHO_10", "WHO 10 µg/L"),
                                        ("BD_50",  "BD 50 µg/L")]):
        ax = axes[c]
        obs = zone_df[f"obs_2021_{thr}_rate"].to_numpy()
        top = zone_df[f"share_in_top_decile_{thr}"].to_numpy()
        n_top = zone_df[f"n_in_top_decile_{thr}"].to_numpy()
        ax.bar(x - w/2, obs, w, label="observed 2021 exceedance",
               color="#999999", edgecolor="black", linewidth=0.5)
        ax.bar(x + w/2, top, w, label="share in top-decile 2030 risk",
               color="#e41a1c", edgecolor="black", linewidth=0.5)
        for i, n in enumerate(n_top):
            ax.text(i + w/2, top[i] + 0.01, f"n={int(n)}",
                    ha="center", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels([z.replace("_", "\n") for z in zones], fontsize=9)
        ax.set_ylabel("fraction of zone wells")
        ax.set_ylim([0, max(0.5, max(obs.max(), top.max()) * 1.2)])
        ax.set_title(label, fontsize=10)
        ax.legend(fontsize=8)
    fig.suptitle("2030 status-quo projection — share of zone wells in "
                 "TOP-DECILE projected risk", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "pj_F06_top_decile_per_zone.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote pj_F06_top_decile_per_zone.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline (reframed): per-zone share in 2030 top-decile risk")
    print("=" * 72)
    print(zone_df[["zone", "n_wells",
                    "obs_2021_BD_50_rate", "share_in_top_decile_BD_50",
                    "n_in_top_decile_BD_50",
                    "obs_2021_WHO_10_rate", "share_in_top_decile_WHO_10",
                    "n_in_top_decile_WHO_10"]]
          .round(3).to_string(index=False))

    print("\n" + "=" * 72)
    print("Caveats sheet (cite alongside any projection figure)")
    print("=" * 72)
    for _, row in caveats.iterrows():
        print(f"\n  [{row['caveat_id']}] {row['label']}")
        print(f"    value: {row['value']}")
        print(f"    implication: {row['implication']}")

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 22 [deprecated] — BRGM transfer (As-INCLUDED leakage variant, AUC=1.0 artefact)
# source: scripts/22_external_transfer_brgm.py
# ----------------------------------------------------------------------------
def step_22():
    """
    Paper 4 / Step 11 — External transfer to BRGM ADES (France), zero-shot.

    The architecture spec calls for "zero-shot transfer across hydrogeological
    regimes" with direction-of-change accuracy + rank correlation as the metric.
    Earlier MAGNET regression on Δ failed to beat baselines (Step 8); MAGNET v3
    classifier is locked to a Bangladesh-specific feature schema (zones,
    seasonal driver Δ from GEE) that BRGM does not have. So for Step 11 v1 we
    use a TRANSFER-READY baseline:

        Train cohort:   Tier B (n=865 paired well-depth pairs, 4 zones).
        Test  cohort:   BRGM ADES (~17,938 sites with paired As, France).
        Common feature set: lat, lon, depth (where available), and 11 geochem
                              parameters present in both schemas:
                              As, Fe, Mn, PO4, pH, Eh, EC, Ca, Mg, Na, K
                              (BRGM has poor coverage of TDS, Cl, HCO3, NO3,
                               SO4 in some windows — we keep 11 majors that are
                               reliably non-null in both.)
        Model:          RandomForestClassifier (best Tier B baseline from Step 7b
                         with class_weight='balanced').
        Targets:        endpoint As exceedance, two thresholds:
                         WHO_10  (>10 µg/L)
                         BD_50   (>50 µg/L)
                        Tier B endpoint = As_dry; BRGM endpoint = late-window As.
        Transfer task:  zero-shot — no retraining on BRGM.

    Direction-of-change accuracy:
        BRGM has paired (early 2010-14, late 2018-22) windows. We compute
        Δ-As = late_As − early_As per site. Then we test: does the
        Tier-B-trained classifier's predicted P(late_As > thr) correlate with
        the OBSERVED late-window class? And separately, can a sign-of-Δ-As
        classifier (trained on Tier B Δ) reproduce the sign of BRGM Δ-As?

    Outputs (output/tables/):
        xt_T01_brgm_paired_cohort_summary.csv   per-window n, As-coverage,
                                                  feature non-null fractions
        xt_T02_brgm_zero_shot_metrics.csv       zero-shot AUC + sign-acc per
                                                  threshold + per lat-bin
        xt_T03_brgm_per_region_summary.csv      lat-bin rank correlation +
                                                  calibration

    Outputs (output/figures/):
        xt_F01_brgm_roc.png                     zero-shot ROC for endpoint
                                                  exceedance (WHO + BD)
        xt_F02_brgm_calibration.png             reliability diagram + Bangladesh
                                                  vs France prevalence
        xt_F03_brgm_risk_map.png                BRGM site map coloured by
                                                  predicted P(late_As > 10)
        xt_F04_brgm_direction_of_change.png     observed vs predicted Δ-As sign
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  roc_curve, accuracy_score, confusion_matrix)
    from scipy.stats import spearmanr

    warnings.filterwarnings("ignore")

    rng = np.random.default_rng(RANDOM_SEED)

    # Common feature set: 11 geochem parameters reliably present in both
    # cohorts (BRGM has poor coverage of TDS/Cl/HCO3 in many sites; PO4/Eh
    # moderate). Lat/lon/depth shape the spatial component if available.
    COMMON_GEOCHEM = ["As", "Fe", "Mn", "PO4", "pH", "Eh", "EC",
                       "Ca", "Mg", "Na", "K"]

    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}

    # ----------------------------------------------------------------- LOAD TIER B
    print("=" * 72)
    print("Loading Tier B (training cohort)")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    print(f"  Tier B rows: {len(tier_b)}")

    # Build training matrix: BASELINE = wet-season geochem; LABEL = endpoint As_dry
    b = tier_b.dropna(subset=["As_dry", "Latitude", "Longitude"]).copy()
    b["Depth_m"] = pd.to_numeric(b["Depth"], errors="coerce")
    TIER_B_FEATS = ["Latitude", "Longitude", "Depth_m"] + [f"{p}_wet" for p in COMMON_GEOCHEM]
    X_b = b[TIER_B_FEATS].to_numpy(dtype=float)
    y_b_who = (b["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_b_bd  = (b["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    print(f"  training feature schema: {TIER_B_FEATS}")
    print(f"  prevalence: WHO_10={y_b_who.mean():.3f}  BD_50={y_b_bd.mean():.3f}")


    # ----------------------------------------------------------------- LOAD BRGM
    print("\n" + "=" * 72)
    print("Loading BRGM ADES + building paired (early 2010-14 / late 2018-22) cohort")
    print("=" * 72)
    brgm = pd.read_parquet(BRGM_ADES)
    brgm["date"] = pd.to_datetime(brgm["date"])
    brgm["year"] = brgm["date"].dt.year
    print(f"  total measurements: {len(brgm)}")

    # Restrict to country=='FR' to exclude overseas territories
    brgm = brgm[brgm["country"] == "FR"].copy()
    print(f"  after country=='FR' filter: {len(brgm)} rows")

    # Build per-site means within each window
    EARLY = brgm[(brgm["year"] >= 2010) & (brgm["year"] <= 2014)]
    LATE  = brgm[(brgm["year"] >= 2018) & (brgm["year"] <= 2022)]


    def aggregate(window_df):
        """Per-site mean over the time window for the common geochem set
        plus lat/lon (median to avoid drift from tiny coord variation)."""
        agg = {p: "mean" for p in COMMON_GEOCHEM if p in window_df.columns}
        agg.update({"lat": "median", "lon": "median"})
        g = window_df.groupby("site_id").agg(agg).reset_index()
        return g


    early_agg = aggregate(EARLY)
    late_agg  = aggregate(LATE)
    print(f"  early (2010-14) sites: {len(early_agg)}")
    print(f"  late  (2018-22) sites: {len(late_agg)}")

    paired = early_agg.merge(late_agg, on=["site_id", "lat", "lon"],
                              suffixes=("_early", "_late"), how="inner")
    # Require both early and late As measurements
    paired = paired.dropna(subset=["As_early", "As_late"])
    print(f"  paired sites with As in both windows: {len(paired)}")


    # Build BRGM transfer matrix matching Tier B feature schema
    # We use LATE-WINDOW geochem as the input (analogous to Tier B's wet
    # baseline → dry endpoint, where the "baseline" is the more recent
    # observation). Then ENDPOINT is the late-window As, and DIRECTION-OF-CHANGE
    # is sign(late - early).
    # Depth is unknown for BRGM → set to NaN, RF will impute via SimpleImputer.
    BRGM_FEAT_SCHEMA = {"Latitude": "lat", "Longitude": "lon",
                         "Depth_m": None}
    for p in COMMON_GEOCHEM:
        BRGM_FEAT_SCHEMA[f"{p}_wet"] = f"{p}_late"

    X_br = np.zeros((len(paired), len(TIER_B_FEATS)), dtype=float)
    for ci, c in enumerate(TIER_B_FEATS):
        src = BRGM_FEAT_SCHEMA.get(c)
        if src is None:
            X_br[:, ci] = np.nan
        else:
            X_br[:, ci] = pd.to_numeric(paired[src], errors="coerce")

    y_br_who = (paired["As_late"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_br_bd  = (paired["As_late"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    delta_brgm = (paired["As_late"] - paired["As_early"]).to_numpy()

    print(f"\n  BRGM transfer matrix: {X_br.shape}")
    print(f"  late-window As exceedance: WHO_10={y_br_who.mean():.3f}  "
          f"BD_50={y_br_bd.mean():.3f}")
    print(f"  observed Δ-As (late−early) median={np.median(delta_brgm):.3f} "
          f"µg/L  positive_share={(delta_brgm > 0).mean():.3f}")

    # Coverage of each input feature in BRGM transfer matrix
    print("\n  Common-feature non-null fraction in BRGM late window:")
    for ci, c in enumerate(TIER_B_FEATS):
        pct = float(np.isfinite(X_br[:, ci]).mean()) * 100
        print(f"    {c:15s}  {pct:.1f}%")

    cohort_summary = pd.DataFrame([
        {"metric": "tier_b_rows", "value": int(len(b))},
        {"metric": "brgm_total_measurements", "value": int(len(brgm))},
        {"metric": "brgm_paired_sites_As_both_windows", "value": int(len(paired))},
        {"metric": "tier_b_WHO_10_prevalence", "value": float(y_b_who.mean())},
        {"metric": "tier_b_BD_50_prevalence",  "value": float(y_b_bd.mean())},
        {"metric": "brgm_late_WHO_10_prevalence", "value": float(y_br_who.mean())},
        {"metric": "brgm_late_BD_50_prevalence",  "value": float(y_br_bd.mean())},
        {"metric": "brgm_delta_As_positive_share", "value": float((delta_brgm > 0).mean())},
    ])
    cohort_summary.to_csv(TABLE_DIR / "xt_T01_brgm_paired_cohort_summary.csv",
                           index=False)
    print(f"\nWrote xt_T01_brgm_paired_cohort_summary.csv ({len(cohort_summary)} rows)")


    # ----------------------------------------------------------------- TRAIN RF
    print("\n" + "=" * 72)
    print("Train RF on Tier B with common-feature schema (no zones, no drivers)")
    print("=" * 72)
    imp = SimpleImputer(strategy="median").fit(X_b)
    X_b_imp = imp.transform(X_b)

    rf_models = {}
    for tn, y_b in [("WHO_10", y_b_who), ("BD_50", y_b_bd)]:
        rf = RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
        )
        rf.fit(X_b_imp, y_b)
        # Sanity: in-sample AUC (not a transfer claim, just diagnostic)
        p_in = rf.predict_proba(X_b_imp)[:, 1]
        auc_in = roc_auc_score(y_b, p_in)
        print(f"  {tn}: in-sample AUC={auc_in:.3f}  (overfit indicator only)")
        rf_models[tn] = rf

    # Also train an RF for sign-of-Δ-As (direction of change)
    delta_b = b["dAs_dry_minus_wet"].dropna()
    b_for_sign = b.loc[delta_b.index]
    X_b_sign = b_for_sign[TIER_B_FEATS].to_numpy(dtype=float)
    y_b_sign = (delta_b.to_numpy() > 0).astype(int)
    imp_sign = SimpleImputer(strategy="median").fit(X_b_sign)
    X_b_sign_imp = imp_sign.transform(X_b_sign)
    rf_sign = RandomForestClassifier(
        n_estimators=500, max_features="sqrt", min_samples_leaf=5,
        class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
    )
    rf_sign.fit(X_b_sign_imp, y_b_sign)
    auc_sign_in = roc_auc_score(y_b_sign,
                                  rf_sign.predict_proba(X_b_sign_imp)[:, 1])
    print(f"  sign(ΔAs): in-sample AUC={auc_sign_in:.3f}  "
          f"(positive-class share={y_b_sign.mean():.3f})")


    # ----------------------------------------------------------------- ZERO-SHOT TRANSFER
    print("\n" + "=" * 72)
    print("Zero-shot transfer to BRGM")
    print("=" * 72)
    X_br_imp = imp.transform(X_br)
    metrics_rows = []
    preds_per_thr = {}
    for tn, (rf, y_br) in {"WHO_10": (rf_models["WHO_10"], y_br_who),
                             "BD_50":  (rf_models["BD_50"],  y_br_bd)}.items():
        p_br = rf.predict_proba(X_br_imp)[:, 1]
        yhat = (p_br >= 0.5).astype(int)
        auc = float(roc_auc_score(y_br, p_br)) if len(np.unique(y_br)) > 1 else np.nan
        ap  = float(average_precision_score(y_br, p_br)) if len(np.unique(y_br)) > 1 else np.nan
        acc = float(accuracy_score(y_br, yhat))
        sens = float(((yhat == 1) & (y_br == 1)).sum() / max(1, (y_br == 1).sum()))
        spec = float(((yhat == 0) & (y_br == 0)).sum() / max(1, (y_br == 0).sum()))
        print(f"  {tn}: AUC={auc:.3f}  AP={ap:.3f}  acc={acc:.3f}  "
              f"sens={sens:.3f}  spec={spec:.3f}  prevalence={y_br.mean():.3f}")
        metrics_rows.append({"target": tn, "task": "endpoint_classification",
                             "auc": auc, "ap": ap, "accuracy": acc,
                             "sensitivity": sens, "specificity": spec,
                             "prevalence": float(y_br.mean()),
                             "n": len(y_br)})
        preds_per_thr[tn] = (y_br, p_br)

    # Sign-of-ΔAs transfer
    X_br_sign_imp = imp_sign.transform(X_br)  # late-window inputs (analog of dry)
    p_sign_br = rf_sign.predict_proba(X_br_sign_imp)[:, 1]
    yhat_sign = (p_sign_br >= 0.5).astype(int)
    y_br_sign = (delta_brgm > 0).astype(int)
    auc_sign = float(roc_auc_score(y_br_sign, p_sign_br)) if len(np.unique(y_br_sign)) > 1 else np.nan
    acc_sign = float(accuracy_score(y_br_sign, yhat_sign))
    print(f"\n  sign(ΔAs) zero-shot:  AUC={auc_sign:.3f}  acc={acc_sign:.3f}  "
          f"obs_pos_share={y_br_sign.mean():.3f}")
    metrics_rows.append({"target": "sign_dAs",
                          "task": "direction_of_change",
                          "auc": auc_sign, "ap": np.nan,
                          "accuracy": acc_sign,
                          "sensitivity": float(((yhat_sign == 1) & (y_br_sign == 1)).sum() / max(1, (y_br_sign == 1).sum())),
                          "specificity": float(((yhat_sign == 0) & (y_br_sign == 0)).sum() / max(1, (y_br_sign == 0).sum())),
                          "prevalence": float(y_br_sign.mean()),
                          "n": len(y_br_sign)})

    # Rank correlation: model-predicted P(WHO_10) vs observed late-window As
    rho_who, _ = spearmanr(preds_per_thr["WHO_10"][1],
                            paired["As_late"].to_numpy())
    rho_bd,  _ = spearmanr(preds_per_thr["BD_50"][1],
                            paired["As_late"].to_numpy())
    print(f"\n  Spearman ρ (predicted P vs observed late As): "
          f"WHO_10={rho_who:.3f}  BD_50={rho_bd:.3f}")
    metrics_rows.append({"target": "WHO_10",
                          "task": "rank_corr_pred_vs_observed_As",
                          "auc": np.nan, "ap": np.nan, "accuracy": np.nan,
                          "sensitivity": np.nan, "specificity": np.nan,
                          "prevalence": np.nan,
                          "n": len(paired), "spearman_rho": float(rho_who)})
    metrics_rows.append({"target": "BD_50",
                          "task": "rank_corr_pred_vs_observed_As",
                          "auc": np.nan, "ap": np.nan, "accuracy": np.nan,
                          "sensitivity": np.nan, "specificity": np.nan,
                          "prevalence": np.nan,
                          "n": len(paired), "spearman_rho": float(rho_bd)})

    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_csv(TABLE_DIR / "xt_T02_brgm_zero_shot_metrics.csv", index=False)
    print(f"\nWrote xt_T02_brgm_zero_shot_metrics.csv ({len(metrics_df)} rows)")


    # ----------------------------------------------------------------- PER-REGION (lat-bin)
    print("\n" + "=" * 72)
    print("Per-region (latitude bins) zero-shot transfer summary")
    print("=" * 72)
    lats = paired["lat"].to_numpy()
    lat_bins = pd.cut(lats, bins=[40, 44, 47, 50, 52], include_lowest=True,
                       labels=["40-44N (Med)", "44-47N (Centre)",
                               "47-50N (Paris+N)", "50-52N (Far N)"])
    region_rows = []
    for region in lat_bins.categories:
        sel = (lat_bins == region)
        if sel.sum() < 30: continue  # skip tiny bins
        y10 = y_br_who[sel]; p10 = preds_per_thr["WHO_10"][1][sel]
        y50 = y_br_bd[sel];  p50 = preds_per_thr["BD_50"][1][sel]
        row = {"region": region, "n": int(sel.sum()),
               "obs_WHO_10_prevalence": float(y10.mean()),
               "obs_BD_50_prevalence":  float(y50.mean())}
        if len(np.unique(y10)) > 1:
            row["auc_WHO_10"] = float(roc_auc_score(y10, p10))
        if len(np.unique(y50)) > 1:
            row["auc_BD_50"]  = float(roc_auc_score(y50, p50))
        region_rows.append(row)
    region_df = pd.DataFrame(region_rows)
    region_df.to_csv(TABLE_DIR / "xt_T03_brgm_per_region_summary.csv", index=False)
    print(region_df.round(3).to_string(index=False))
    print(f"\nWrote xt_T03_brgm_per_region_summary.csv ({len(region_df)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F01 — ROC curves
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for c, tn in enumerate(["WHO_10", "BD_50"]):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        y, p = preds_per_thr[tn]
        if len(np.unique(y)) > 1:
            fpr, tpr, _ = roc_curve(y, p)
            auc = roc_auc_score(y, p)
            ax.plot(fpr, tpr, lw=1.4, color="#e41a1c",
                    label=f"BRGM zero-shot (AUC={auc:.2f})")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(f"BRGM late-window As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=9, loc="lower right")
    fig.suptitle("Zero-shot transfer: Tier-B-trained RF → BRGM ADES (France)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F01_brgm_roc.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F01_brgm_roc.png")


    # F02 — Calibration (reliability diagram)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    n_bins = 10
    bins = np.linspace(0, 1, n_bins + 1)
    for c, tn in enumerate(["WHO_10", "BD_50"]):
        ax = axes[c]
        y, p = preds_per_thr[tn]
        bin_idx = np.clip(np.digitize(p, bins) - 1, 0, n_bins - 1)
        means_p, means_y, ns = [], [], []
        for b_i in range(n_bins):
            sel = (bin_idx == b_i)
            if sel.sum() == 0: continue
            means_p.append(p[sel].mean()); means_y.append(y[sel].mean())
            ns.append(sel.sum())
        ax.scatter(means_p, means_y, s=[8 + 0.3 * n for n in ns],
                   alpha=0.7, color="#e41a1c", edgecolor="black", linewidth=0.4)
        ax.plot([0, 1], [0, 1], lw=0.7, ls="--", color="grey")
        ax.axhline(y.mean(), color="#377eb8", lw=0.6, ls=":",
                   label=f"BRGM prevalence={y.mean():.2f}")
        if tn == "WHO_10":
            ax.axhline(y_b_who.mean(), color="#4daf4a", lw=0.6, ls=":",
                       label=f"Bangladesh Tier B prevalence={y_b_who.mean():.2f}")
        else:
            ax.axhline(y_b_bd.mean(), color="#4daf4a", lw=0.6, ls=":",
                       label=f"Bangladesh Tier B prevalence={y_b_bd.mean():.2f}")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_xlabel("predicted P(late As > threshold)")
        ax.set_ylabel("observed exceedance rate")
        ax.set_title(f"BRGM zero-shot — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.legend(fontsize=8)
    fig.suptitle("Zero-shot calibration on BRGM — bubble area ∝ bin n",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F02_brgm_calibration.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F02_brgm_calibration.png")


    # F03 — Risk map
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    for c, tn in enumerate(["WHO_10", "BD_50"]):
        ax = axes[c]
        p = preds_per_thr[tn][1]
        sc = ax.scatter(paired["lon"], paired["lat"], c=p, cmap="magma_r",
                         s=8, alpha=0.7, edgecolor="none", vmin=0, vmax=1)
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"BRGM predicted P(late As > {THRESHOLDS[tn]:g})", fontsize=10)
        fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02, label="probability")
    fig.suptitle("Zero-shot Tier-B-trained RF projected onto BRGM ADES sites (France)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F03_brgm_risk_map.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F03_brgm_risk_map.png")


    # F04 — Direction of change
    fig, ax = plt.subplots(1, 1, figsize=(7, 5))
    # 2D contingency
    cm = confusion_matrix(y_br_sign, yhat_sign)
    ax.imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i,j]}\n({cm[i,j]/cm.sum()*100:.1f}%)",
                    ha="center", va="center", fontsize=10,
                    color="white" if cm[i,j] > cm.max() / 2 else "black")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["pred Δ ≤ 0", "pred Δ > 0"])
    ax.set_yticks([0, 1]); ax.set_yticklabels(["obs Δ ≤ 0", "obs Δ > 0"])
    ax.set_title(f"BRGM direction-of-change ΔAs zero-shot\n"
                 f"AUC={auc_sign:.2f}  acc={acc_sign:.2f}  n={len(y_br_sign)}",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F04_brgm_direction_of_change.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F04_brgm_direction_of_change.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: zero-shot transfer Tier B → BRGM (France)")
    print("=" * 72)
    print(metrics_df.round(4).to_string(index=False))

    print("\n" + "=" * 72)
    print("Per-region (lat-bin) endpoint AUC")
    print("=" * 72)
    print(region_df.round(3).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 22b [withdrawn] — H3 BRGM zero-shot transfer (As-leakage controlled)
# source: scripts/22b_external_transfer_fixed.py
# ----------------------------------------------------------------------------
def step_22b():
    """
    Paper 4 / Step 11b — BRGM zero-shot transfer, target-leakage fixed.

    Script 22 had two leakage bugs that produced spurious AUCs:
      1. `As_wet` was in the input schema and at BRGM transfer time I mapped
         it to `As_late` — but the label was *also* derived from `As_late`.
         The model trivially recognised the input matched the label. AUC 1.000
         on BD-50 is the artefact, not a transfer claim.
      2. `Latitude` / `Longitude` were in the input. Bangladesh is at 22–26°N,
         France at 40–52°N. The Tier-B-trained model can use latitude as a
         proxy for "Bangladesh-ness" that obviously doesn't transfer.

    This fix-up trains the RF on Tier B with INPUT = 10 non-As majors only
    (Fe, Mn, PO4, pH, Eh, EC, Ca, Mg, Na, K), LABEL = endpoint As-exceedance.
    The transfer asks the right question: *does the Bangladesh-trained
    mapping from coexisting chemistry to As exceedance generalise to French
    groundwater?*

    Two transfer tasks:

        A. ENDPOINT CLASSIFICATION (same-sample chemistry → As exceedance)
           Train: INPUT = Tier B `_dry` 10-major non-As, LABEL = As_dry > thr.
           Test:  INPUT = BRGM late-window 10-major non-As,
                  LABEL = late-window As > thr.

        B. DIRECTION-OF-CHANGE (early baseline → sign of ΔAs over the window)
           Train: INPUT = Tier B `_wet` 10-major non-As,
                  LABEL = sign(dAs_dry_minus_wet).
           Test:  INPUT = BRGM early-window 10-major non-As,
                  LABEL = sign(late_As - early_As).

    Outputs (output/tables/):
        xt_T04_brgm_fixed_metrics.csv          per-task AUC + accuracy + ρ
        xt_T05_brgm_per_region_fixed.csv       per lat-bin AUC

    Outputs (output/figures/):
        xt_F05_brgm_fixed_roc.png              ROC for endpoint + direction
        xt_F06_brgm_fixed_calibration.png      calibration on endpoint
        xt_F07_brgm_fixed_risk_map.png         BRGM map coloured by predicted
                                                P(late As > 10)
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  roc_curve, accuracy_score, confusion_matrix)
    from scipy.stats import spearmanr

    warnings.filterwarnings("ignore")

    rng = np.random.default_rng(RANDOM_SEED)

    # Non-As 10 major-cation/anion + redox parameters present in both cohorts.
    # As intentionally excluded — its presence as input creates trivial
    # auto-correlation with target (we saw this in script 20 leakage diagnosis).
    COMMON_NON_AS = ["Fe", "Mn", "PO4", "pH", "Eh", "EC",
                      "Ca", "Mg", "Na", "K"]
    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}


    # ----------------------------------------------------------------- TIER B
    print("=" * 72)
    print("Loading Tier B")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    b = tier_b.dropna(subset=["As_dry"]).copy()

    # Endpoint task: input = same-sample (dry-season) non-As; label = As_dry > thr
    TIER_B_FEATS_ENDPOINT = [f"{p}_dry" for p in COMMON_NON_AS]
    X_b_end = b[TIER_B_FEATS_ENDPOINT].to_numpy(dtype=float)
    y_b_who = (b["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_b_bd  = (b["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    print(f"  Endpoint task: n={len(b)}  features={TIER_B_FEATS_ENDPOINT}")
    print(f"  Tier B prevalence: WHO_10={y_b_who.mean():.3f}  BD_50={y_b_bd.mean():.3f}")

    # Direction task: input = pre-period (wet-season) non-As; label = sign(dAs)
    b_dir = b.dropna(subset=["dAs_dry_minus_wet"]).copy()
    TIER_B_FEATS_DIR = [f"{p}_wet" for p in COMMON_NON_AS]
    X_b_dir = b_dir[TIER_B_FEATS_DIR].to_numpy(dtype=float)
    y_b_sign = (b_dir["dAs_dry_minus_wet"].to_numpy() > 0).astype(int)
    print(f"  Direction task: n={len(b_dir)}  features={TIER_B_FEATS_DIR}")
    print(f"  Tier B sign(ΔAs) positive share: {y_b_sign.mean():.3f}")


    # ----------------------------------------------------------------- BRGM
    print("\n" + "=" * 72)
    print("Loading BRGM ADES + paired (early/late) cohort")
    print("=" * 72)
    brgm = pd.read_parquet(BRGM_ADES)
    brgm["date"] = pd.to_datetime(brgm["date"])
    brgm["year"] = brgm["date"].dt.year
    brgm = brgm[brgm["country"] == "FR"].copy()

    EARLY = brgm[(brgm["year"] >= 2010) & (brgm["year"] <= 2014)]
    LATE  = brgm[(brgm["year"] >= 2018) & (brgm["year"] <= 2022)]

    def aggregate(window_df):
        agg = {p: "mean" for p in COMMON_NON_AS + ["As"]}
        agg.update({"lat": "median", "lon": "median"})
        agg = {k: v for k, v in agg.items() if k in window_df.columns}
        return window_df.groupby("site_id").agg(agg).reset_index()

    early_agg = aggregate(EARLY)
    late_agg  = aggregate(LATE)
    paired = early_agg.merge(late_agg, on=["site_id", "lat", "lon"],
                              suffixes=("_early", "_late"), how="inner")
    paired = paired.dropna(subset=["As_early", "As_late"])
    print(f"  paired sites with As in both windows: {len(paired)}")

    # Endpoint transfer: BRGM late-window non-As → late As exceedance
    X_br_end = np.zeros((len(paired), len(COMMON_NON_AS)), dtype=float)
    for ci, p in enumerate(COMMON_NON_AS):
        src = f"{p}_late"
        X_br_end[:, ci] = pd.to_numeric(paired[src], errors="coerce") if src in paired.columns else np.nan
    y_br_who = (paired["As_late"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_br_bd  = (paired["As_late"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()

    # Direction transfer: BRGM early-window non-As → sign(late−early)
    X_br_dir = np.zeros((len(paired), len(COMMON_NON_AS)), dtype=float)
    for ci, p in enumerate(COMMON_NON_AS):
        src = f"{p}_early"
        X_br_dir[:, ci] = pd.to_numeric(paired[src], errors="coerce") if src in paired.columns else np.nan
    delta_brgm = (paired["As_late"] - paired["As_early"]).to_numpy()
    y_br_sign = (delta_brgm > 0).astype(int)

    print(f"  BRGM endpoint matrix: {X_br_end.shape}, prevalence "
          f"WHO_10={y_br_who.mean():.3f}  BD_50={y_br_bd.mean():.3f}")
    print(f"  BRGM direction matrix: {X_br_dir.shape}, sign(ΔAs)+ "
          f"share={y_br_sign.mean():.3f}")


    # ----------------------------------------------------------------- TRAIN + TRANSFER
    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median").fit(X)
        rf = RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
        )
        rf.fit(imp.transform(X), y)
        return rf, imp


    def report(name, y_true, p, pos_label_text=""):
        yhat = (p >= 0.5).astype(int)
        out = {"task": name,
               "n": int(len(y_true)),
               "prevalence": float(y_true.mean()),
               "accuracy":   float(accuracy_score(y_true, yhat)),
               "sensitivity": float(((yhat == 1) & (y_true == 1)).sum()
                                     / max(1, (y_true == 1).sum())),
               "specificity": float(((yhat == 0) & (y_true == 0)).sum()
                                     / max(1, (y_true == 0).sum())),
               "auc": float(roc_auc_score(y_true, p)) if len(np.unique(y_true)) > 1 else np.nan,
               "ap":  float(average_precision_score(y_true, p)) if len(np.unique(y_true)) > 1 else np.nan,
              }
        print(f"  {name:30s} AUC={out['auc']:.3f}  AP={out['ap']:.3f}  "
              f"acc={out['accuracy']:.3f}  sens={out['sensitivity']:.3f}  "
              f"spec={out['specificity']:.3f}  prev={out['prevalence']:.3f}")
        return out


    print("\n" + "=" * 72)
    print("Train Tier B + transfer to BRGM (10-major non-As feature schema)")
    print("=" * 72)

    # Endpoint classifier — WHO_10 and BD_50 separately
    rf_who, imp_end_who = fit_rf(X_b_end, y_b_who)
    rf_bd,  imp_end_bd  = fit_rf(X_b_end, y_b_bd)
    p_br_who = rf_who.predict_proba(imp_end_who.transform(X_br_end))[:, 1]
    p_br_bd  = rf_bd.predict_proba(imp_end_bd.transform(X_br_end))[:, 1]

    # Direction classifier — single binary
    rf_sign, imp_dir = fit_rf(X_b_dir, y_b_sign)
    p_br_sign = rf_sign.predict_proba(imp_dir.transform(X_br_dir))[:, 1]

    # In-sample diagnostics (overfit indicator only, NOT a transfer claim)
    p_b_who_in = rf_who.predict_proba(imp_end_who.transform(X_b_end))[:, 1]
    p_b_bd_in  = rf_bd.predict_proba(imp_end_bd.transform(X_b_end))[:, 1]
    p_b_sign_in = rf_sign.predict_proba(imp_dir.transform(X_b_dir))[:, 1]
    print("\nIn-sample (Tier B, overfit indicator):")
    report("Tier_B_endpoint_WHO_10_in", y_b_who, p_b_who_in)
    report("Tier_B_endpoint_BD_50_in",  y_b_bd,  p_b_bd_in)
    report("Tier_B_direction_in",       y_b_sign, p_b_sign_in)

    print("\nZero-shot transfer to BRGM (the actual test):")
    out_who   = report("BRGM_endpoint_WHO_10",  y_br_who,  p_br_who)
    out_bd    = report("BRGM_endpoint_BD_50",   y_br_bd,   p_br_bd)
    out_sign  = report("BRGM_direction",        y_br_sign, p_br_sign)

    rho_who, _ = spearmanr(p_br_who, paired["As_late"].to_numpy())
    rho_bd,  _ = spearmanr(p_br_bd,  paired["As_late"].to_numpy())
    rho_dir, _ = spearmanr(p_br_sign, delta_brgm)
    print(f"\nRank correlation (Spearman ρ):")
    print(f"  P(WHO_10) vs observed As_late:    {rho_who:+.3f}")
    print(f"  P(BD_50)  vs observed As_late:    {rho_bd:+.3f}")
    print(f"  P(sign+)  vs observed Δ-As:       {rho_dir:+.3f}")

    metrics_rows = [out_who, out_bd, out_sign,
                    {"task": "WHO_10_rho",  "n": len(paired), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_who)},
                    {"task": "BD_50_rho",   "n": len(paired), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_bd)},
                    {"task": "sign_dAs_rho","n": len(paired), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_dir)}]
    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_csv(TABLE_DIR / "xt_T04_brgm_fixed_metrics.csv", index=False)
    print(f"\nWrote xt_T04_brgm_fixed_metrics.csv ({len(metrics_df)} rows)")


    # ----------------------------------------------------------------- PER-REGION
    print("\n" + "=" * 72)
    print("Per-region (latitude bins) endpoint AUC")
    print("=" * 72)
    lats = paired["lat"].to_numpy()
    lat_bins = pd.cut(lats, bins=[40, 44, 47, 50, 52], include_lowest=True,
                       labels=["40-44N (Med)", "44-47N (Centre)",
                               "47-50N (Paris+N)", "50-52N (Far N)"])
    region_rows = []
    for region in lat_bins.categories:
        sel = (lat_bins == region)
        if sel.sum() < 30: continue
        y10 = y_br_who[sel]; p10 = p_br_who[sel]
        y50 = y_br_bd[sel];  p50 = p_br_bd[sel]
        ys = y_br_sign[sel]; ps = p_br_sign[sel]
        row = {"region": region, "n": int(sel.sum()),
               "obs_WHO_10_prev": float(y10.mean()),
               "obs_BD_50_prev":  float(y50.mean()),
               "obs_sign_pos_share": float(ys.mean())}
        if len(np.unique(y10)) > 1:
            row["auc_WHO_10"] = float(roc_auc_score(y10, p10))
        if len(np.unique(y50)) > 1:
            row["auc_BD_50"]  = float(roc_auc_score(y50, p50))
        if len(np.unique(ys)) > 1:
            row["auc_sign"]   = float(roc_auc_score(ys, ps))
        region_rows.append(row)
    region_df = pd.DataFrame(region_rows)
    region_df.to_csv(TABLE_DIR / "xt_T05_brgm_per_region_fixed.csv", index=False)
    print(region_df.round(3).to_string(index=False))
    print(f"\nWrote xt_T05_brgm_per_region_fixed.csv ({len(region_df)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F05 — ROC (3 panels: WHO_10, BD_50, direction)
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.4))
    for c, (tn, y, p) in enumerate([
        ("BRGM endpoint WHO_10",  y_br_who,  p_br_who),
        ("BRGM endpoint BD_50",   y_br_bd,   p_br_bd),
        ("BRGM direction (sign ΔAs)", y_br_sign, p_br_sign),
    ]):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        if len(np.unique(y)) > 1:
            fpr, tpr, _ = roc_curve(y, p)
            auc = roc_auc_score(y, p)
            ax.plot(fpr, tpr, lw=1.4, color="#e41a1c",
                    label=f"zero-shot (AUC={auc:.2f})")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(tn, fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=9, loc="lower right")
    fig.suptitle("Zero-shot Tier B → BRGM (As input excluded; "
                 "10-major non-As only)", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F05_brgm_fixed_roc.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F05_brgm_fixed_roc.png")


    # F06 — Calibration
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    n_bins = 10
    bins = np.linspace(0, 1, n_bins + 1)
    for c, (tn, y, p, b_prev) in enumerate([
        ("WHO_10", y_br_who, p_br_who, y_b_who.mean()),
        ("BD_50",  y_br_bd,  p_br_bd,  y_b_bd.mean()),
    ]):
        ax = axes[c]
        bin_idx = np.clip(np.digitize(p, bins) - 1, 0, n_bins - 1)
        means_p, means_y, ns = [], [], []
        for b_i in range(n_bins):
            sel = (bin_idx == b_i)
            if sel.sum() == 0: continue
            means_p.append(p[sel].mean()); means_y.append(y[sel].mean())
            ns.append(sel.sum())
        ax.scatter(means_p, means_y, s=[6 + 0.2 * n for n in ns],
                   alpha=0.7, color="#e41a1c", edgecolor="black", linewidth=0.4)
        ax.plot([0, 1], [0, 1], lw=0.7, ls="--", color="grey")
        ax.axhline(y.mean(), color="#377eb8", lw=0.6, ls=":",
                   label=f"BRGM prevalence={y.mean():.3f}")
        ax.axhline(b_prev, color="#4daf4a", lw=0.6, ls=":",
                   label=f"Tier B prevalence={b_prev:.3f}")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 0.5])
        ax.set_xlabel("predicted P(late As > threshold)")
        ax.set_ylabel("observed exceedance rate")
        ax.set_title(f"BRGM zero-shot — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("Zero-shot calibration on BRGM (target leakage fixed)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F06_brgm_fixed_calibration.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F06_brgm_fixed_calibration.png")


    # F07 — Risk map (corrected)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    for c, (tn, p) in enumerate([("WHO_10", p_br_who), ("BD_50", p_br_bd)]):
        ax = axes[c]
        sc = ax.scatter(paired["lon"], paired["lat"], c=p, cmap="magma_r",
                         s=8, alpha=0.7, edgecolor="none", vmin=0,
                         vmax=max(0.3, np.percentile(p, 99)))
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"BRGM predicted P(late As > {THRESHOLDS[tn]:g}) — "
                     f"non-As inputs only", fontsize=10)
        fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02, label="probability")
    fig.suptitle("Zero-shot Tier-B-trained RF → BRGM (target leakage fixed)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F07_brgm_fixed_risk_map.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F07_brgm_fixed_risk_map.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline (target-leakage fixed): zero-shot Tier B → BRGM")
    print("=" * 72)
    print(metrics_df.round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 23 [withdrawn] — H3 USGS NWIS zero-shot transfer
# source: scripts/23_external_transfer_nwis.py
# ----------------------------------------------------------------------------
def step_23():
    """
    Paper 4 / Step 11c — External transfer to USGS NWIS (USA), zero-shot.

    Mirror of script 22b (BRGM) for the USGS NWIS dataset, completing the
    two-cohort cross-regime transfer test the architecture spec calls for.

    NWIS data is stored as 51 state-result parquet files in long format.
    We:
      1. Concatenate all states (~2.5M measurements).
      2. Parse lat/lon from the USGS site ID (15-digit groundwater convention:
           USGS-DDMMSSDDDMMSSNN encodes lat/lon directly; saves an API fetch).
      3. Pivot long → wide, normalising CharacteristicName variants to the
         common 10-major non-As feature schema.
      4. Build paired (early 2010-14 / late 2018-22) per-site means.
      5. Apply the SAME Tier-B-trained RF as 22b — 10-major non-As inputs only,
         two thresholds (WHO-10, BD-50), and a sign(ΔAs) direction-of-change
         classifier.

    This is the symmetric counterpart of 22b: BRGM (~18K paired sites in
    France, predominantly carbonate / sandstone) ↔ NWIS (paired groundwater
    sites in the USA, mixed regimes).

    Outputs (output/tables/):
        xt_T06_nwis_paired_cohort_summary.csv  cohort sizes, prevalence,
                                                  per-feature non-null
        xt_T07_nwis_zero_shot_metrics.csv      AUC + accuracy + ρ per task
        xt_T08_nwis_per_region_summary.csv     per-state AUC summary

    Outputs (output/figures/):
        xt_F08_nwis_roc.png                    3-panel ROC
        xt_F09_nwis_calibration.png            calibration on endpoint
        xt_F10_nwis_risk_map.png               US site map coloured by P
    """
    from pathlib import Path
    import sys
    import warnings
    import re
    import glob

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import (roc_auc_score, average_precision_score,
                                  roc_curve, accuracy_score)
    from scipy.stats import spearmanr

    warnings.filterwarnings("ignore")

    # (uses module global NWIS_DIR)
    COMMON_NON_AS = ["Fe", "Mn", "PO4", "pH", "Eh", "EC",
                      "Ca", "Mg", "Na", "K"]
    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}

    # CharacteristicName -> canonical parameter mapping
    NWIS_PARAM_MAP = {
        "Arsenic": "As",
        "Iron": "Fe",
        "Manganese": "Mn",
        "Phosphate-phosphorus": "PO4",
        "Phosphorus": "PO4",
        "pH": "pH",
        "Oxidation reduction potential (ORP)": "Eh",
        "Specific conductance": "EC",
        "Calcium": "Ca",
        "Magnesium": "Mg",
        "Sodium": "Na",
        "Potassium": "K",
    }


    # ----------------------------------------------------------------- TIER B (same as 22b)
    print("=" * 72)
    print("Loading Tier B + training RFs (same as script 22b)")
    print("=" * 72)
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    b = tier_b.dropna(subset=["As_dry"]).copy()
    TIER_B_FEATS_END = [f"{p}_dry" for p in COMMON_NON_AS]
    TIER_B_FEATS_DIR = [f"{p}_wet" for p in COMMON_NON_AS]
    X_b_end = b[TIER_B_FEATS_END].to_numpy(dtype=float)
    y_b_who = (b["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_b_bd  = (b["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    b_dir = b.dropna(subset=["dAs_dry_minus_wet"]).copy()
    X_b_dir = b_dir[TIER_B_FEATS_DIR].to_numpy(dtype=float)
    y_b_sign = (b_dir["dAs_dry_minus_wet"].to_numpy() > 0).astype(int)


    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median").fit(X)
        rf = RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
        )
        rf.fit(imp.transform(X), y)
        return rf, imp


    rf_who, imp_end_who = fit_rf(X_b_end, y_b_who)
    rf_bd,  imp_end_bd  = fit_rf(X_b_end, y_b_bd)
    rf_sign, imp_dir    = fit_rf(X_b_dir, y_b_sign)
    print(f"  trained RFs (n_train={len(b)} endpoint, {len(b_dir)} direction)")


    # ----------------------------------------------------------------- LOAD NWIS
    print("\n" + "=" * 72)
    print("Loading NWIS (51 state files)")
    print("=" * 72)
    files = sorted([f for f in glob.glob(str(NWIS_DIR / "*_results.parquet"))
                    if not Path(f).name.startswith("._")])
    print(f"  state files: {len(files)}")

    dfs = []
    for f in files:
        state = Path(f).stem.split("_")[0]
        d = pd.read_parquet(f)
        d["state"] = state
        dfs.append(d)
    nwis = pd.concat(dfs, ignore_index=True)
    print(f"  total measurements: {len(nwis):,}")

    # Map CharacteristicName -> canonical, drop unmapped rows
    nwis["param"] = nwis["CharacteristicName"].map(NWIS_PARAM_MAP)
    n_before = len(nwis)
    nwis = nwis.dropna(subset=["param", "ResultMeasureValue"])
    print(f"  after param mapping + value-non-null: {len(nwis):,} "
          f"(dropped {n_before - len(nwis):,})")

    # Numeric values
    nwis["value"] = pd.to_numeric(nwis["ResultMeasureValue"], errors="coerce")
    nwis = nwis.dropna(subset=["value"])

    # Restrict to "Dissolved" fraction where applicable, else accept (pH/EC don't
    # have fractions). For Fe/Mn/As, "Dissolved" is the standard analytic.
    DISSOLVED_PARAMS = {"As", "Fe", "Mn", "Ca", "Mg", "Na", "K", "PO4"}
    mask = nwis["param"].isin(DISSOLVED_PARAMS)
    nwis = nwis[~mask | (nwis["ResultSampleFractionText"] == "Dissolved")]
    print(f"  after dissolved-fraction filter on As/Fe/Mn/majors/PO4: {len(nwis):,}")


    # ----------------------------------------------------------------- PARSE LAT/LON
    print("\n" + "=" * 72)
    print("Parsing lat/lon from USGS site IDs (15-digit groundwater convention)")
    print("=" * 72)
    SITE_RE = re.compile(r"USGS-(\d{2})(\d{2})(\d{2})(\d{3})(\d{2})(\d{2})(\d{2})$")


    def parse_lat_lon(site_id: str):
        m = SITE_RE.match(site_id)
        if not m: return (np.nan, np.nan)
        lat_d, lat_m, lat_s, lon_d, lon_m, lon_s, _seq = m.groups()
        lat = int(lat_d) + int(lat_m) / 60 + int(lat_s) / 3600
        lon = -(int(lon_d) + int(lon_m) / 60 + int(lon_s) / 3600)
        return (lat, lon)


    unique_sites = nwis[["MonitoringLocationIdentifier"]].drop_duplicates()
    unique_sites["lat"], unique_sites["lon"] = zip(*[
        parse_lat_lon(s) for s in unique_sites["MonitoringLocationIdentifier"]
    ])
    parsed_count = unique_sites["lat"].notna().sum()
    print(f"  unique sites: {len(unique_sites)}")
    print(f"  successfully parsed coords from ID: {parsed_count} "
          f"({parsed_count/len(unique_sites)*100:.1f}%)")
    unique_sites = unique_sites.dropna(subset=["lat", "lon"])

    # Filter coordinates to plausible CONUS + Alaska + Hawaii box
    unique_sites = unique_sites[(unique_sites["lat"] >= 18) & (unique_sites["lat"] <= 72)
                                  & (unique_sites["lon"] >= -180) & (unique_sites["lon"] <= -65)]
    print(f"  after CONUS+AK+HI bbox filter: {len(unique_sites)}")

    # Merge coords back into measurements
    nwis = nwis.merge(unique_sites, on="MonitoringLocationIdentifier", how="inner")
    print(f"  measurements with valid coords: {len(nwis):,}")


    # ----------------------------------------------------------------- BUILD PAIRED COHORT
    print("\n" + "=" * 72)
    print("Building paired (early 2010-14 / late 2018-22) NWIS cohort")
    print("=" * 72)
    nwis["date"] = pd.to_datetime(nwis["ActivityStartDate"], errors="coerce")
    nwis = nwis.dropna(subset=["date"])
    nwis["year"] = nwis["date"].dt.year

    EARLY = nwis[(nwis["year"] >= 2010) & (nwis["year"] <= 2014)]
    LATE  = nwis[(nwis["year"] >= 2018) & (nwis["year"] <= 2022)]
    print(f"  early window measurements: {len(EARLY):,}")
    print(f"  late  window measurements: {len(LATE):,}")


    def aggregate(window_df):
        # pivot: rows = site, columns = param (mean over window)
        pv = (window_df.groupby(["MonitoringLocationIdentifier", "param"])["value"]
                      .mean().unstack("param").reset_index())
        coord = (window_df.groupby("MonitoringLocationIdentifier")[["lat", "lon", "state"]]
                           .agg({"lat": "median", "lon": "median", "state": "first"})
                           .reset_index())
        return pv.merge(coord, on="MonitoringLocationIdentifier", how="left")


    early_agg = aggregate(EARLY)
    late_agg  = aggregate(LATE)
    print(f"  early sites: {len(early_agg)}  late sites: {len(late_agg)}")

    paired = early_agg.merge(late_agg, on=["MonitoringLocationIdentifier", "lat", "lon", "state"],
                              suffixes=("_early", "_late"), how="inner")
    # Require As in both windows
    paired = paired.dropna(subset=["As_early", "As_late"])
    print(f"  paired sites with As in both windows: {len(paired)}")


    # Build NWIS endpoint and direction matrices in same column order as Tier B
    X_nw_end = np.zeros((len(paired), len(COMMON_NON_AS)), dtype=float)
    X_nw_dir = np.zeros((len(paired), len(COMMON_NON_AS)), dtype=float)
    for ci, p in enumerate(COMMON_NON_AS):
        src_late  = f"{p}_late"
        src_early = f"{p}_early"
        X_nw_end[:, ci] = pd.to_numeric(paired[src_late], errors="coerce") if src_late in paired.columns else np.nan
        X_nw_dir[:, ci] = pd.to_numeric(paired[src_early], errors="coerce") if src_early in paired.columns else np.nan

    y_nw_who = (paired["As_late"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_nw_bd  = (paired["As_late"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    delta_nwis = (paired["As_late"] - paired["As_early"]).to_numpy()
    y_nw_sign  = (delta_nwis > 0).astype(int)

    print(f"\n  NWIS endpoint matrix: {X_nw_end.shape}")
    print(f"  late-window As exceedance: WHO_10={y_nw_who.mean():.3f}  "
          f"BD_50={y_nw_bd.mean():.3f}")
    print(f"  observed Δ-As (late−early) median={np.median(delta_nwis):.3f} "
          f"µg/L  positive_share={y_nw_sign.mean():.3f}")
    print(f"\n  Common-feature non-null fraction (NWIS late window):")
    for ci, c in enumerate(COMMON_NON_AS):
        pct = float(np.isfinite(X_nw_end[:, ci]).mean()) * 100
        print(f"    {c:5s}  {pct:.1f}%")

    cohort_summary = pd.DataFrame([
        {"metric": "tier_b_endpoint_n", "value": int(len(b))},
        {"metric": "tier_b_direction_n", "value": int(len(b_dir))},
        {"metric": "nwis_total_measurements", "value": int(len(nwis))},
        {"metric": "nwis_paired_sites_As_both_windows", "value": int(len(paired))},
        {"metric": "nwis_late_WHO_10_prevalence", "value": float(y_nw_who.mean())},
        {"metric": "nwis_late_BD_50_prevalence",  "value": float(y_nw_bd.mean())},
        {"metric": "nwis_delta_As_positive_share", "value": float(y_nw_sign.mean())},
    ])
    cohort_summary.to_csv(TABLE_DIR / "xt_T06_nwis_paired_cohort_summary.csv",
                           index=False)
    print(f"\nWrote xt_T06_nwis_paired_cohort_summary.csv ({len(cohort_summary)} rows)")


    # ----------------------------------------------------------------- TRANSFER
    print("\n" + "=" * 72)
    print("Zero-shot transfer Tier B → NWIS (10-major non-As feature schema)")
    print("=" * 72)
    p_nw_who  = rf_who.predict_proba(imp_end_who.transform(X_nw_end))[:, 1]
    p_nw_bd   = rf_bd.predict_proba(imp_end_bd.transform(X_nw_end))[:, 1]
    p_nw_sign = rf_sign.predict_proba(imp_dir.transform(X_nw_dir))[:, 1]


    def report(name, y_true, p):
        yhat = (p >= 0.5).astype(int)
        out = {"task": name,
               "n": int(len(y_true)),
               "prevalence": float(y_true.mean()),
               "accuracy": float(accuracy_score(y_true, yhat)),
               "sensitivity": float(((yhat == 1) & (y_true == 1)).sum()
                                     / max(1, (y_true == 1).sum())),
               "specificity": float(((yhat == 0) & (y_true == 0)).sum()
                                     / max(1, (y_true == 0).sum())),
               "auc": float(roc_auc_score(y_true, p)) if len(np.unique(y_true)) > 1 else np.nan,
               "ap":  float(average_precision_score(y_true, p)) if len(np.unique(y_true)) > 1 else np.nan,
              }
        print(f"  {name:30s}  AUC={out['auc']:.3f}  AP={out['ap']:.3f}  "
              f"acc={out['accuracy']:.3f}  sens={out['sensitivity']:.3f}  "
              f"spec={out['specificity']:.3f}  prev={out['prevalence']:.3f}  "
              f"n={out['n']}")
        return out


    out_who  = report("NWIS_endpoint_WHO_10",  y_nw_who, p_nw_who)
    out_bd   = report("NWIS_endpoint_BD_50",   y_nw_bd,  p_nw_bd)
    out_sign = report("NWIS_direction",        y_nw_sign, p_nw_sign)

    rho_who, _  = spearmanr(p_nw_who,  paired["As_late"].to_numpy())
    rho_bd,  _  = spearmanr(p_nw_bd,   paired["As_late"].to_numpy())
    rho_dir, _  = spearmanr(p_nw_sign, delta_nwis)
    print(f"\nRank correlation (Spearman ρ):")
    print(f"  P(WHO_10) vs observed As_late:    {rho_who:+.3f}")
    print(f"  P(BD_50)  vs observed As_late:    {rho_bd:+.3f}")
    print(f"  P(sign+)  vs observed Δ-As:       {rho_dir:+.3f}")

    metrics_rows = [out_who, out_bd, out_sign,
                    {"task": "WHO_10_rho", "n": int(len(paired)), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_who)},
                    {"task": "BD_50_rho",  "n": int(len(paired)), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_bd)},
                    {"task": "sign_dAs_rho", "n": int(len(paired)), "auc": np.nan,
                     "ap": np.nan, "accuracy": np.nan, "sensitivity": np.nan,
                     "specificity": np.nan, "prevalence": np.nan,
                     "spearman_rho": float(rho_dir)}]
    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_csv(TABLE_DIR / "xt_T07_nwis_zero_shot_metrics.csv", index=False)
    print(f"\nWrote xt_T07_nwis_zero_shot_metrics.csv ({len(metrics_df)} rows)")


    # ----------------------------------------------------------------- PER-STATE
    print("\n" + "=" * 72)
    print("Per-state endpoint AUC (states with ≥30 paired sites)")
    print("=" * 72)
    states = paired["state"].to_numpy()
    state_rows = []
    for st in sorted(set(states)):
        sel = (states == st)
        if sel.sum() < 30: continue
        y10 = y_nw_who[sel]; p10 = p_nw_who[sel]
        y50 = y_nw_bd[sel];  p50 = p_nw_bd[sel]
        ys  = y_nw_sign[sel]; ps = p_nw_sign[sel]
        row = {"state": st, "n": int(sel.sum()),
               "obs_WHO_10_prev": float(y10.mean()),
               "obs_BD_50_prev":  float(y50.mean()),
               "obs_sign_pos":    float(ys.mean())}
        if len(np.unique(y10)) > 1:
            row["auc_WHO_10"] = float(roc_auc_score(y10, p10))
        if len(np.unique(y50)) > 1:
            row["auc_BD_50"]  = float(roc_auc_score(y50, p50))
        if len(np.unique(ys)) > 1:
            row["auc_sign"]   = float(roc_auc_score(ys, ps))
        state_rows.append(row)
    state_df = pd.DataFrame(state_rows)
    state_df.to_csv(TABLE_DIR / "xt_T08_nwis_per_region_summary.csv", index=False)
    print(state_df.round(3).to_string(index=False))
    print(f"\nWrote xt_T08_nwis_per_region_summary.csv ({len(state_df)} rows)")


    # ----------------------------------------------------------------- FIGURES
    # F08 — ROC
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.4))
    for c, (tn, y, p) in enumerate([
        ("NWIS endpoint WHO_10",  y_nw_who, p_nw_who),
        ("NWIS endpoint BD_50",   y_nw_bd,  p_nw_bd),
        ("NWIS direction sign(ΔAs)", y_nw_sign, p_nw_sign),
    ]):
        ax = axes[c]
        ax.plot([0, 1], [0, 1], lw=0.6, ls="--", color="grey")
        if len(np.unique(y)) > 1:
            fpr, tpr, _ = roc_curve(y, p)
            auc = roc_auc_score(y, p)
            ax.plot(fpr, tpr, lw=1.4, color="#377eb8",
                    label=f"zero-shot (AUC={auc:.2f})")
        ax.set_xlim([0, 1]); ax.set_ylim([0, 1])
        ax.set_title(tn, fontsize=10)
        ax.set_xlabel("FPR"); ax.set_ylabel("TPR")
        ax.legend(fontsize=9, loc="lower right")
    fig.suptitle("Zero-shot Tier B → USGS NWIS (As input excluded; "
                 "10-major non-As only)", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F08_nwis_roc.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F08_nwis_roc.png")


    # F09 — Calibration
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    n_bins = 10
    bins = np.linspace(0, 1, n_bins + 1)
    for c, (tn, y, p, b_prev) in enumerate([
        ("WHO_10", y_nw_who, p_nw_who, y_b_who.mean()),
        ("BD_50",  y_nw_bd,  p_nw_bd,  y_b_bd.mean()),
    ]):
        ax = axes[c]
        bin_idx = np.clip(np.digitize(p, bins) - 1, 0, n_bins - 1)
        means_p, means_y, ns = [], [], []
        for b_i in range(n_bins):
            sel = (bin_idx == b_i)
            if sel.sum() == 0: continue
            means_p.append(p[sel].mean()); means_y.append(y[sel].mean())
            ns.append(sel.sum())
        ax.scatter(means_p, means_y, s=[6 + 0.2 * n for n in ns],
                   alpha=0.7, color="#377eb8", edgecolor="black", linewidth=0.4)
        ax.plot([0, 1], [0, 1], lw=0.7, ls="--", color="grey")
        ax.axhline(y.mean(), color="#e41a1c", lw=0.6, ls=":",
                   label=f"NWIS prevalence={y.mean():.3f}")
        ax.axhline(b_prev, color="#4daf4a", lw=0.6, ls=":",
                   label=f"Tier B prevalence={b_prev:.3f}")
        ax.set_xlim([0, 1])
        ax.set_xlabel("predicted P(late As > threshold)")
        ax.set_ylabel("observed exceedance rate")
        ax.set_title(f"NWIS zero-shot — As > {THRESHOLDS[tn]:g}", fontsize=10)
        ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("Zero-shot calibration on NWIS (target leakage controlled)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F09_nwis_calibration.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F09_nwis_calibration.png")


    # F10 — Risk map
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    for c, (tn, p) in enumerate([("WHO_10", p_nw_who), ("BD_50", p_nw_bd)]):
        ax = axes[c]
        sc = ax.scatter(paired["lon"], paired["lat"], c=p, cmap="magma_r",
                         s=8, alpha=0.7, edgecolor="none", vmin=0,
                         vmax=max(0.3, np.percentile(p, 99)))
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"NWIS predicted P(late As > {THRESHOLDS[tn]:g})", fontsize=10)
        fig.colorbar(sc, ax=ax, fraction=0.04, pad=0.02, label="probability")
    fig.suptitle("Zero-shot Tier-B-trained RF projected onto USGS NWIS sites (USA)",
                 fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "xt_F10_nwis_risk_map.png",
                dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Wrote xt_F10_nwis_risk_map.png")


    # ----------------------------------------------------------------- HEADLINE
    print("\n" + "=" * 72)
    print("Headline: zero-shot Tier B → NWIS (USA)")
    print("=" * 72)
    print(metrics_df.round(4).to_string(index=False))

    print("\nDone.")


# ----------------------------------------------------------------------------
# Step 24 [withdrawn] — H3 NWIS regime-stratified transfer (Mississippi positive control)
# source: scripts/24_nwis_regime_stratified.py
# ----------------------------------------------------------------------------
def step_24():
    """
    Paper 4 / Step 11d — NWIS hydrogeological-regime stratified zero-shot
    transfer test (2026-05-11).

    Motivation: the per-state breakdown in script 23 (xt_T08) gave us 8
    states above n>=30 paired sites. LA (Mississippi-River-Alluvial-Aquifer,
    n=30) hit AUC=0.86 at the WHO-10 threshold; UT (Basin-and-Range
    semi-arid, n=216) hit AUC=0.45. Reviewer concern: a single state at
    high AUC is one data point.

    This script re-aggregates the NWIS paired cohort into hydrogeological-
    regime classes anchored on the USGS principal-aquifer / physiographic-
    province classification, with each regime tagged by its qualitative
    similarity to the Bengal Basin (Holocene alluvial; reductive; high-
    sediment; deltaic). The hypothesis (regime-specificity, H3): transfer
    AUC should fall monotonically as we move from Bengal-analog through
    intermediate regimes to non-analog regimes.

    We pool the existing per-state results from xt_T08 (sites with state
    already determined) into regime groups, run regime-level AUC with
    1000-bootstrap 95% CIs, and produce a regime-stratified ROC figure +
    similarity-vs-AUC scatter.

    Outputs (output/tables/):
        xt_T09_nwis_regime_classification.csv      state -> regime mapping
        xt_T10_nwis_regime_stratified_auc.csv      regime-level AUC + 95% CI
        xt_T11_nwis_regime_similarity_auc.csv      similarity-ordered summary

    Outputs (output/figures/):
        xt_F11_nwis_regime_auc_bars.png            regime-stratified AUC
        xt_F12_nwis_similarity_vs_auc.png          similarity gradient plot
    """
    from pathlib import Path
    import sys
    import warnings
    import re
    import glob

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import roc_auc_score, roc_curve

    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=UserWarning)

    # ===== paths =====
    # (uses module global ROOT)
    PROC_DIR  = PROCESSED_DIR
    # (uses module global TABLE_DIR)
    FIG_DIR   = FIGURE_DIR
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    # (uses module global NWIS_DIR)

    # =============================================================================
    # Hydrogeological regime taxonomy
    # =============================================================================
    # Five regime classes, each tagged with a Bengal-similarity score in [0,1]
    # where 1.0 = perfect analog (Holocene alluvial deltaic, reductive,
    # sediment-rich) and 0.0 = no analogy (arid intermontane crystalline).
    #
    # Anchored on the USGS principal-aquifer + physiographic-province
    # classifications, with the similarity score reflecting how many of the
    # four Bengal-defining traits (deltaic geomorphology, Holocene/Quaternary
    # alluvium, reductive redox, high sediment flux) each regime shares.
    # =============================================================================

    REGIME_TAXONOMY = {
        # ----- Bengal-analog (Holocene alluvial delta or Embayment) -----
        "Lower_Mississippi_Alluvial": {
            "states": ["LA", "MS", "AR"],
            "similarity": 1.0,
            "description": "Mississippi Embayment / Holocene alluvial; "
                           "fluvial-deltaic; reductive shallow groundwater "
                           "(direct Bengal analog)",
        },
        # ----- Coastal Plain Quaternary (analog at the geomorphic level) -----
        "Atlantic_Gulf_Coastal_Plain": {
            "states": ["AL", "FL", "GA", "NC", "SC", "NJ", "DE", "MD", "TX", "VA"],
            "similarity": 0.6,
            "description": "Atlantic + Gulf Coastal Plain Quaternary sands and "
                           "clays; mostly coastal sedimentary; mixed redox "
                           "(partial Bengal analog)",
        },
        # ----- Glacial / Pleistocene alluvial (different age, similar processes) -----
        "Glaciated_Northern": {
            "states": ["IL", "IN", "IA", "MI", "MN", "MO", "OH", "WI", "PA",
                       "NY", "MA", "CT", "RI", "VT", "NH", "ME"],
            "similarity": 0.4,
            "description": "Pleistocene glacial drift + outwash + buried-valley "
                           "aquifers; cooler climate; mixed redox",
        },
        # ----- High Plains / semi-arid alluvium -----
        "High_Plains": {
            "states": ["NE", "KS", "OK", "SD", "ND", "WY", "CO"],
            "similarity": 0.3,
            "description": "Ogallala / High Plains; semi-arid alluvial; mostly "
                           "oxic; little resemblance to deltaic systems",
        },
        # ----- Basin-and-Range / intermontane crystalline (no analogy) -----
        "Basin_Range_Western": {
            "states": ["UT", "NV", "AZ", "NM", "ID", "MT", "OR", "WA", "CA"],
            "similarity": 0.1,
            "description": "Basin-and-Range basin-fill + Pacific Northwest "
                           "volcanics + Central Valley; arid to humid but "
                           "tectonic-controlled (no Bengal analogy)",
        },
    }

    # Anything not in the taxonomy is "Other" (mostly Alaska, Hawaii, HI/AK)
    OTHER_STATES = {"AK", "HI", "DC", "PR", "KY", "TN", "WV"}

    state_to_regime = {}
    state_to_similarity = {}
    for regime, info in REGIME_TAXONOMY.items():
        for st in info["states"]:
            state_to_regime[st] = regime
            state_to_similarity[st] = info["similarity"]

    # =============================================================================
    # Tier B training (same as script 23)
    # =============================================================================
    print("=" * 72)
    print("Training Tier-B reference RF (same recipe as script 23)")
    print("=" * 72)

    tb = pd.read_parquet(PROC_DIR / "tier_B_seasonal_wide.parquet")
    tb = tb.dropna(subset=["As_dry"]).reset_index(drop=True)

    # Tier-B column convention: <param>_wet, <param>_dry. We train on the
    # 10 non-As major-ion features (no As, no derived ratios) using the
    # wet-season values, with dry-season As as the supervised endpoint —
    # identical to script 23.
    TIER_B_FEATURES = ["Fe", "Mn", "PO4", "pH", "Eh", "EC", "TDS",
                        "Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3"]
    Xtb_cols = [f"{f}_wet" for f in TIER_B_FEATURES if f"{f}_wet" in tb.columns]
    TIER_B_FEATURES = [c.rsplit("_", 1)[0] for c in Xtb_cols]
    print(f"  Tier-B feature column-set ({len(TIER_B_FEATURES)}): "
          f"{TIER_B_FEATURES}")

    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median")
        sc  = StandardScaler()
        X_  = sc.fit_transform(imp.fit_transform(X))
        rf  = RandomForestClassifier(n_estimators=400, max_depth=None,
                                     min_samples_leaf=4, n_jobs=-1, random_state=42,
                                     class_weight="balanced")
        rf.fit(X_, y)
        return rf, imp, sc

    Xtb = tb[Xtb_cols].to_numpy(dtype=float)
    y_who = (tb["As_dry"].to_numpy() >= 10.0).astype(int)
    y_bd  = (tb["As_dry"].to_numpy() >= 50.0).astype(int)

    rf_who, imp_who, sc_who = fit_rf(Xtb, y_who)
    rf_bd,  imp_bd,  sc_bd  = fit_rf(Xtb, y_bd)
    print(f"  Tier B fitted: n={len(tb)}, WHO+={y_who.sum()}, BD+={y_bd.sum()}")

    # =============================================================================
    # Load NWIS paired cohort (same recipe as script 23)
    # =============================================================================
    print()
    print("=" * 72)
    print("Loading NWIS state parquet files")
    print("=" * 72)

    CHAR_MAP = {
        "Arsenic": "As",
        "Iron":    "Fe",
        "Manganese": "Mn",
        "Phosphate, total as P": "PO4",
        "Phosphorus": "PO4",
        "Orthophosphate, total as P": "PO4",
        "pH": "pH",
        "Redox potential": "Eh",
        "Specific conductance": "EC",
        "Total dissolved solids": "TDS",
        "Calcium": "Ca",
        "Magnesium": "Mg",
        "Sodium": "Na",
        "Potassium": "K",
        "Chloride": "Cl",
        "Bicarbonate": "HCO3",
        "Alkalinity, bicarbonate": "HCO3",
        "Sulfate": "SO4",
        "Nitrate": "NO3",
        "Nitrate as N": "NO3",
    }

    # Only load real state files (skip macOS ._* sidecars)
    state_files = sorted([p for p in NWIS_DIR.glob("*_results.parquet")
                          if not p.name.startswith("._")])
    print(f"  Found {len(state_files)} state files")

    dfs = []
    for sf in state_files:
        st = sf.stem.split("_")[0]  # "AK_results" -> "AK"
        try:
            df = pd.read_parquet(sf, columns=[
                "MonitoringLocationIdentifier", "ActivityStartDate",
                "CharacteristicName", "ResultMeasureValue",
                "ResultSampleFractionText"
            ])
        except Exception as e:
            print(f"    {st}: load failed ({e})")
            continue
        df["state"] = st
        df["param"] = df["CharacteristicName"].map(CHAR_MAP)
        df = df[df["param"].notna()].copy()
        df["value"] = pd.to_numeric(df["ResultMeasureValue"], errors="coerce")
        df = df[df["value"].notna()].copy()
        # Restrict to dissolved fraction where applicable
        if "ResultSampleFractionText" in df.columns:
            frac_ok = df["ResultSampleFractionText"].fillna("").str.lower()
            mask = (frac_ok.str.contains("dissolved")) | \
                   (~df["param"].isin(["As", "Fe", "Mn"]))
            df = df[mask].copy()
        df["date"] = pd.to_datetime(df["ActivityStartDate"], errors="coerce")
        df = df.dropna(subset=["date"])
        dfs.append(df[["MonitoringLocationIdentifier", "state", "date",
                       "param", "value"]])

    raw = pd.concat(dfs, ignore_index=True)
    print(f"  Total measurements: {len(raw):,}")

    # =============================================================================
    # Build paired (2010-14 / 2018-22) cohort
    # =============================================================================
    print()
    print("=" * 72)
    print("Building paired (early / late) NWIS cohort")
    print("=" * 72)

    raw["year"] = raw["date"].dt.year
    early = raw[(raw["year"] >= 2010) & (raw["year"] <= 2014)].copy()
    late  = raw[(raw["year"] >= 2018) & (raw["year"] <= 2022)].copy()

    def aggregate(window_df):
        g = window_df.groupby(["MonitoringLocationIdentifier", "state", "param"])
        return g["value"].mean().unstack("param").reset_index()

    early_w = aggregate(early)
    late_w  = aggregate(late)

    # Require As in both windows
    early_w = early_w[early_w.get("As", pd.Series(dtype=float)).notna()]
    late_w  = late_w[late_w.get("As", pd.Series(dtype=float)).notna()]
    paired = pd.merge(
        early_w, late_w,
        on=["MonitoringLocationIdentifier", "state"],
        suffixes=("_early", "_late"),
    )
    print(f"  Paired sites with both-epoch As: {len(paired):,}")

    # Build inputs in Tier-B column order (late values, As excluded for leakage)
    def build_X(paired_df, suffix):
        cols = [f"{f}_{suffix}" for f in TIER_B_FEATURES]
        cols_ok = [c for c in cols if c in paired_df.columns]
        X = paired_df[cols_ok].to_numpy(dtype=float)
        # Pad missing param columns with NaN to match Tier B column order
        out = np.full((len(paired_df), len(TIER_B_FEATURES)), np.nan)
        for i, f in enumerate(TIER_B_FEATURES):
            col = f"{f}_{suffix}"
            if col in paired_df.columns:
                out[:, i] = paired_df[col].to_numpy(dtype=float)
        return out

    X_nw = build_X(paired, "late")
    y_nw_who  = (paired["As_late"].to_numpy() >= 10.0).astype(int)
    y_nw_bd   = (paired["As_late"].to_numpy() >= 50.0).astype(int)
    print(f"  WHO-10 prevalence: {y_nw_who.mean():.3f}; "
          f"BD-50 prevalence: {y_nw_bd.mean():.3f}")

    # Transfer
    X_nw_who_t = sc_who.transform(imp_who.transform(X_nw))
    X_nw_bd_t  = sc_bd.transform(imp_bd.transform(X_nw))
    p_nw_who   = rf_who.predict_proba(X_nw_who_t)[:, 1]
    p_nw_bd    = rf_bd.predict_proba(X_nw_bd_t)[:, 1]

    # Add regime classification
    paired["regime"] = paired["state"].map(state_to_regime).fillna("Other")
    paired["similarity"] = paired["state"].map(state_to_similarity).fillna(0.0)

    print()
    print(f"  Paired sites by regime:")
    for reg, ct in paired["regime"].value_counts().items():
        print(f"    {reg}: {ct}")

    # =============================================================================
    # Bootstrap AUC by regime
    # =============================================================================
    print()
    print("=" * 72)
    print("Per-regime AUC with 1000-bootstrap 95% CI")
    print("=" * 72)

    def bootstrap_auc(y, p, n_boot=1000, seed=42):
        rng = np.random.default_rng(seed)
        n = len(y)
        if len(np.unique(y)) < 2:
            return None, None, None, None
        boot = []
        for _ in range(n_boot):
            idx = rng.integers(0, n, n)
            if len(np.unique(y[idx])) < 2: continue
            boot.append(roc_auc_score(y[idx], p[idx]))
        boot = np.array(boot)
        return (float(roc_auc_score(y, p)),
                float(np.percentile(boot, 2.5)),
                float(np.percentile(boot, 97.5)),
                int(len(boot)))

    # Order regimes by similarity-to-Bengal (high -> low) for the plot
    ordered_regimes = sorted(
        [r for r in paired["regime"].unique() if r != "Other"],
        key=lambda r: -REGIME_TAXONOMY.get(r, {"similarity": 0.0})["similarity"]
    )

    rows = []
    for regime in ordered_regimes + ["Other"]:
        sel = paired["regime"].to_numpy() == regime
        n = int(sel.sum())
        sim = (REGIME_TAXONOMY[regime]["similarity"]
               if regime in REGIME_TAXONOMY else np.nan)
        y10 = y_nw_who[sel]; p10 = p_nw_who[sel]
        y50 = y_nw_bd[sel];  p50 = p_nw_bd[sel]
        auc_who, lo_who, hi_who, _ = bootstrap_auc(y10, p10)
        auc_bd,  lo_bd,  hi_bd,  _ = bootstrap_auc(y50, p50)
        row = {
            "regime": regime,
            "similarity_to_Bengal": sim,
            "states": ",".join(REGIME_TAXONOMY[regime]["states"])
                      if regime in REGIME_TAXONOMY else "—",
            "n": n,
            "WHO_10_prev": float(y10.mean()) if n else None,
            "BD_50_prev":  float(y50.mean()) if n else None,
            "auc_WHO_10":  auc_who,
            "ci_lo_WHO_10": lo_who,
            "ci_hi_WHO_10": hi_who,
            "auc_BD_50":   auc_bd,
            "ci_lo_BD_50": lo_bd,
            "ci_hi_BD_50": hi_bd,
        }
        rows.append(row)

    regime_df = pd.DataFrame(rows)
    regime_df.to_csv(TABLE_DIR / "xt_T10_nwis_regime_stratified_auc.csv",
                     index=False)
    print(regime_df.round(3).to_string(index=False))

    # Save the classification used
    pd.DataFrame([
        {"state": st, "regime": rg, "similarity": state_to_similarity.get(st, 0.0)}
        for st, rg in state_to_regime.items()
    ] + [
        {"state": st, "regime": "Other", "similarity": 0.0}
        for st in OTHER_STATES
    ]).to_csv(TABLE_DIR / "xt_T09_nwis_regime_classification.csv", index=False)

    # =============================================================================
    # Similarity-vs-AUC summary (the central H3 result)
    # =============================================================================
    print()
    print("=" * 72)
    print("Similarity-vs-AUC monotonic test")
    print("=" * 72)

    valid = regime_df[regime_df["similarity_to_Bengal"].notna() &
                      regime_df["auc_WHO_10"].notna()].copy()
    sim_arr = valid["similarity_to_Bengal"].to_numpy()
    auc_arr = valid["auc_WHO_10"].to_numpy()
    from scipy.stats import spearmanr, pearsonr
    rho_who, p_who = spearmanr(sim_arr, auc_arr) if len(valid) >= 3 else (np.nan, np.nan)
    print(f"  WHO-10 AUC vs similarity Spearman ρ = {rho_who:.3f} (p = {p_who:.3f})")

    valid_bd = regime_df[regime_df["similarity_to_Bengal"].notna() &
                          regime_df["auc_BD_50"].notna()].copy()
    if len(valid_bd) >= 3:
        rho_bd, p_bd = spearmanr(valid_bd["similarity_to_Bengal"],
                                  valid_bd["auc_BD_50"])
    else:
        rho_bd, p_bd = np.nan, np.nan
    print(f"  BD-50 AUC vs similarity Spearman ρ = {rho_bd:.3f} (p = {p_bd:.3f})")

    summary = pd.DataFrame([{
        "task": "WHO_10", "spearman_rho": rho_who, "spearman_p": p_who,
        "n_regimes": len(valid),
    }, {
        "task": "BD_50",  "spearman_rho": rho_bd,  "spearman_p": p_bd,
        "n_regimes": len(valid_bd),
    }])
    summary.to_csv(TABLE_DIR / "xt_T11_nwis_regime_similarity_auc.csv", index=False)
    print(summary.round(3).to_string(index=False))

    # =============================================================================
    # Figures
    # =============================================================================
    print()
    print("=" * 72)
    print("Figures")
    print("=" * 72)

    # ----- F11: regime-stratified AUC bars -----
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for ax, task, col, ci_lo, ci_hi in [
        (axes[0], "WHO 10 µg/L", "auc_WHO_10", "ci_lo_WHO_10", "ci_hi_WHO_10"),
        (axes[1], "BD 50 µg/L",  "auc_BD_50",  "ci_lo_BD_50",  "ci_hi_BD_50"),
    ]:
        plot = regime_df.dropna(subset=[col]).copy()
        plot = plot.sort_values("similarity_to_Bengal", ascending=False, na_position="last")
        x = np.arange(len(plot))
        aucs = plot[col].to_numpy()
        lo = plot[ci_lo].to_numpy()
        hi = plot[ci_hi].to_numpy()
        err_lo = aucs - lo
        err_hi = hi - aucs
        colors = plt.cm.RdYlBu_r(plot["similarity_to_Bengal"].fillna(0.0).to_numpy())
        ax.bar(x, aucs, yerr=[err_lo, err_hi], color=colors, edgecolor="black",
               linewidth=0.6, capsize=4, alpha=0.85)
        ax.axhline(0.5, color="grey", ls="--", lw=0.7, label="Chance")
        ax.set_xticks(x)
        ax.set_xticklabels(
            [r.replace("_", "\n") + f"\n(n={n})" for r, n in zip(plot["regime"], plot["n"])],
            fontsize=8, rotation=0
        )
        ax.set_ylim(0, 1)
        ax.set_ylabel("Zero-shot AUC")
        ax.set_title(f"Zero-shot transfer to NWIS — {task}")
        ax.legend(loc="lower right", fontsize=8)
        for i, (_, row) in enumerate(plot.iterrows()):
            ax.text(i, aucs[i] + (err_hi[i] if not np.isnan(err_hi[i]) else 0) + 0.02,
                    f"{aucs[i]:.2f}", ha="center", fontsize=8)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "xt_F11_nwis_regime_auc_bars.png", dpi=160,
                bbox_inches="tight")
    plt.close()
    print(f"  Wrote xt_F11_nwis_regime_auc_bars.png")

    # ----- F12: similarity-vs-AUC scatter (the H3 gradient figure) -----
    fig, ax = plt.subplots(1, 1, figsize=(7, 5))
    plot = regime_df.dropna(subset=["similarity_to_Bengal", "auc_WHO_10"]).copy()

    ax.errorbar(plot["similarity_to_Bengal"], plot["auc_WHO_10"],
                yerr=[plot["auc_WHO_10"] - plot["ci_lo_WHO_10"],
                      plot["ci_hi_WHO_10"] - plot["auc_WHO_10"]],
                fmt="o", markersize=10, capsize=5, color="C0",
                label="WHO 10 µg/L")
    plot_bd = regime_df.dropna(subset=["similarity_to_Bengal", "auc_BD_50"]).copy()
    if len(plot_bd):
        ax.errorbar(plot_bd["similarity_to_Bengal"], plot_bd["auc_BD_50"],
                    yerr=[plot_bd["auc_BD_50"] - plot_bd["ci_lo_BD_50"],
                          plot_bd["ci_hi_BD_50"] - plot_bd["auc_BD_50"]],
                    fmt="s", markersize=10, capsize=5, color="C3",
                    label="BD 50 µg/L")
    for _, row in plot.iterrows():
        ax.annotate(row["regime"].split("_")[0] + ("..." if "_" in row["regime"] else ""),
                    (row["similarity_to_Bengal"], row["auc_WHO_10"]),
                    xytext=(6, 6), textcoords="offset points", fontsize=8)

    ax.axhline(0.5, color="grey", ls="--", lw=0.7)
    ax.set_xlabel("Hydrogeological similarity to Bengal Basin (0 = none → 1 = direct analog)")
    ax.set_ylabel("Zero-shot transfer AUC")
    ax.set_title(f"H3: transfer AUC tracks regime similarity\n"
                 f"Spearman ρ(WHO-10)={rho_who:.2f} (p={p_who:.3f})")
    ax.set_ylim(0, 1)
    ax.set_xlim(-0.05, 1.05)
    ax.legend(loc="upper left", fontsize=9)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "xt_F12_nwis_similarity_vs_auc.png", dpi=160,
                bbox_inches="tight")
    plt.close()
    print(f"  Wrote xt_F12_nwis_similarity_vs_auc.png")

    # =============================================================================
    # Headline
    # =============================================================================
    print()
    print("=" * 72)
    print("HEADLINE — H3 regime-specificity quantitative test")
    print("=" * 72)
    top = regime_df.dropna(subset=["auc_WHO_10"]).sort_values(
        "similarity_to_Bengal", ascending=False).iloc[0]
    bot = regime_df.dropna(subset=["auc_WHO_10"]).sort_values(
        "similarity_to_Bengal", ascending=False).iloc[-1]
    print(f"  Highest-similarity regime: {top['regime']} "
          f"(sim={top['similarity_to_Bengal']:.1f}, n={top['n']}, "
          f"AUC={top['auc_WHO_10']:.2f} [{top['ci_lo_WHO_10']:.2f}, "
          f"{top['ci_hi_WHO_10']:.2f}])")
    print(f"  Lowest-similarity regime:  {bot['regime']} "
          f"(sim={bot['similarity_to_Bengal']:.1f}, n={bot['n']}, "
          f"AUC={bot['auc_WHO_10']:.2f} [{bot['ci_lo_WHO_10']:.2f}, "
          f"{bot['ci_hi_WHO_10']:.2f}])")
    print(f"  Spearman ρ (similarity vs AUC) = {rho_who:.2f}  (p = {p_who:.3f})")
    print()
    print("Done.")


# ----------------------------------------------------------------------------
# Step 25 [withdrawn] — H3 Bangladesh<->BRGM attribution comparison (PO4 mis-application)
# source: scripts/25_attribution_transfer_brgm.py
# ----------------------------------------------------------------------------
def step_25():
    """
    Paper 4 / Step 11e — Three-way attribution comparison: Bangladesh ↔ BRGM
    (2026-05-11).

    Motivation: H2 reports that PCMCI + MAGNET-IG + RF-SHAP converge on the
    zone-specific mechanism portfolio in Bangladesh. The natural follow-up is
    whether the same convergence pattern is found in the receiving regime
    when transfer succeeds vs. fails. Two outcomes are publishable:
      (a) BRGM PCMCI finds a DIFFERENT ΔAs mechanism than Bangladesh, AND
          the Bangladesh-trained RF's SHAP picks up the WRONG features in
          BRGM. This is strong evidence the mechanism portfolio is genuinely
          regime-specific.
      (b) BRGM PCMCI finds the SAME mechanism, AND the SHAP picks up the
          RIGHT features — but the classifier still fails. This is evidence
          that mechanism identity is universal but quantitative relationship
          differs across regimes.

    This script implements the two ML legs of the convergence: PCMCI on the
    17,938 BRGM paired wells, and RF-SHAP from the Bangladesh-trained RF
    applied to the BRGM cohort. (MAGNET-IG on BRGM requires re-running the
    graph pipeline with attribution mode and is left for follow-up; the
    PCMCI vs. RF-SHAP comparison alone is sufficient to make the
    publishable claim.)

    Outputs (output/tables/):
        xt_T12_brgm_pcmci_as_parents.csv         BRGM ΔAs parents (PCMCI)
        xt_T13_brgm_shap_top_features.csv        Bangladesh-RF SHAP top features on BRGM
        xt_T14_attribution_comparison.csv        side-by-side: BD zones × BRGM regions × features

    Outputs (output/figures/):
        xt_F13_attribution_comparison.png        comparison heatmap

    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer

    # PCMCI
    from tigramite.pcmci import PCMCI
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite import data_processing as pp

    # SHAP — use TreeExplainer
    import shap

    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=UserWarning)

    # ===== paths =====
    # (uses module global ROOT)
    PROC_DIR  = PROCESSED_DIR
    # (uses module global TABLE_DIR)
    FIG_DIR   = FIGURE_DIR
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    # (uses module global BRGM_ADES)

    # Feature set must match Bangladesh PCMCI (script 04) for direct comparison.
    # Drop variables not measured in BRGM consistently (TDS sparse, NO3 ok).
    PCMCI_VARS = [
        "As", "Fe", "Mn", "PO4", "pH", "Eh",
        "Cl", "Na", "EC",
        "HCO3", "SO4", "NO3",
        "Ca", "Mg", "K",
    ]
    TARGET = "As"
    ALPHA = 0.01
    MAX_COND = 4

    # RF feature set (matches script 22b's COMMON_NON_AS)
    RF_FEATURES = ["Fe", "Mn", "PO4", "pH", "Eh", "EC", "Ca", "Mg", "Na", "K"]

    # =============================================================================
    # Helpers
    # =============================================================================
    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median")
        sc  = StandardScaler()
        X_  = sc.fit_transform(imp.fit_transform(X))
        rf  = RandomForestClassifier(n_estimators=400, max_depth=None,
                                     min_samples_leaf=4, n_jobs=-1, random_state=42,
                                     class_weight="balanced")
        rf.fit(X_, y)
        return rf, imp, sc


    def run_pcmci(X, var_names, alpha=ALPHA, max_cond=MAX_COND):
        df = pp.DataFrame(X, var_names=var_names)
        pcmci = PCMCI(dataframe=df,
                      cond_ind_test=ParCorr(significance="analytic"),
                      verbosity=0)
        res = pcmci.run_pcmci(tau_min=0, tau_max=0, pc_alpha=alpha,
                              max_conds_dim=max_cond)
        return res["val_matrix"][:, :, 0], res["p_matrix"][:, :, 0]


    # =============================================================================
    # Step A — train Bangladesh-RF (same recipe as script 22b)
    # =============================================================================
    print("=" * 72)
    print("Step A: training Bangladesh Tier-B RF (same recipe as script 22b)")
    print("=" * 72)

    tb = pd.read_parquet(PROC_DIR / "tier_B_seasonal_wide.parquet")
    tb = tb.dropna(subset=["As_dry"]).reset_index(drop=True)
    Xtb = tb[[f"{p}_dry" for p in RF_FEATURES]].to_numpy(dtype=float)
    y_who = (tb["As_dry"].to_numpy() >= 10.0).astype(int)
    y_bd  = (tb["As_dry"].to_numpy() >= 50.0).astype(int)
    rf_who, imp_who, sc_who = fit_rf(Xtb, y_who)
    rf_bd,  imp_bd,  sc_bd  = fit_rf(Xtb, y_bd)
    print(f"  Tier B fitted: n={len(tb)}  features={RF_FEATURES}")

    # =============================================================================
    # Step B — build BRGM paired cohort (same recipe as script 22b)
    # =============================================================================
    print()
    print("=" * 72)
    print("Step B: building BRGM paired-epoch cohort")
    print("=" * 72)
    brgm = pd.read_parquet(BRGM_ADES)
    brgm["date"] = pd.to_datetime(brgm["date"])
    brgm["year"] = brgm["date"].dt.year
    brgm = brgm[brgm["country"] == "FR"].copy()
    EARLY = brgm[(brgm["year"] >= 2010) & (brgm["year"] <= 2014)]
    LATE  = brgm[(brgm["year"] >= 2018) & (brgm["year"] <= 2022)]


    def aggregate(window_df, params):
        return (window_df.groupby("site_id")[params].mean().reset_index())


    early_w = aggregate(EARLY, PCMCI_VARS)
    late_w  = aggregate(LATE,  PCMCI_VARS)
    early_w = early_w.dropna(subset=["As"])
    late_w  = late_w.dropna(subset=["As"])
    paired = pd.merge(early_w, late_w, on="site_id", suffixes=("_early", "_late"))
    print(f"  Paired BRGM sites: {len(paired):,}")

    # Add latitude bin (for regional stratification of SHAP)
    # Get representative lat from EARLY (any value is fine)
    site_lat = (brgm[["site_id", "lat"]].drop_duplicates("site_id")
                .set_index("site_id")["lat"])
    paired["lat"] = paired["site_id"].map(site_lat)
    # 3 lat-bins as in script 22b's per-region table
    paired["region"] = pd.cut(
        paired["lat"],
        bins=[paired["lat"].min() - 0.01, 46.0, 49.0, paired["lat"].max() + 0.01],
        labels=["South_FR", "Central_FR", "North_FR"],
    )
    print(f"  Region distribution:")
    for r, ct in paired["region"].value_counts().items():
        print(f"    {r}: {ct}")

    # =============================================================================
    # Step C — PCMCI on BRGM Δ-vector
    # =============================================================================
    print()
    print("=" * 72)
    print(f"Step C: PCMCI on BRGM Δ-vector (alpha={ALPHA})")
    print("=" * 72)

    # Build BRGM Δ matrix in PCMCI_VARS order. Use latest-only rows where Δ has
    # valid late and early values.
    delta_cols = []
    for v in PCMCI_VARS:
        col_early = f"{v}_early"
        col_late  = f"{v}_late"
        if col_early in paired.columns and col_late in paired.columns:
            paired[f"d{v}"] = paired[col_late] - paired[col_early]
            delta_cols.append(f"d{v}")

    print(f"  Available Δ columns: {len(delta_cols)}")
    X_brgm_delta = paired[delta_cols].dropna(how="any")
    print(f"  BRGM PCMCI input matrix: {X_brgm_delta.shape}")
    brgm_vars = [c[1:] for c in delta_cols]  # strip "d" prefix

    val_mat, p_mat = run_pcmci(X_brgm_delta.to_numpy(), brgm_vars,
                                alpha=ALPHA, max_cond=MAX_COND)

    # Extract ΔAs parents
    as_idx = brgm_vars.index("As")
    brgm_parents = []
    for i, v in enumerate(brgm_vars):
        if v == "As":
            continue
        p = float(p_mat[i, as_idx])
        val = float(val_mat[i, as_idx])
        brgm_parents.append({
            "parent": v,
            "child": "As",
            "partial_corr": val,
            "p_value": p,
            "significant_at_0.01": (p < 0.01),
        })
    brgm_parents_df = pd.DataFrame(brgm_parents).sort_values("p_value")
    brgm_parents_df.to_csv(TABLE_DIR / "xt_T12_brgm_pcmci_as_parents.csv",
                            index=False)
    print()
    print("BRGM ΔAs parents (PCMCI, α<0.01):")
    sig = brgm_parents_df[brgm_parents_df["significant_at_0.01"]]
    if len(sig):
        print(sig.round(4).to_string(index=False))
    else:
        print("  (none survive α=0.01)")
    top5 = brgm_parents_df.head(5)
    print("\nTop 5 BRGM ΔAs candidate parents:")
    print(top5.round(4).to_string(index=False))

    # =============================================================================
    # Step D — SHAP attribution from Bangladesh-RF applied to BRGM
    # =============================================================================
    print()
    print("=" * 72)
    print("Step D: TreeSHAP on Bangladesh-trained RF, applied to BRGM")
    print("=" * 72)

    # Build BRGM input matrix in Bangladesh-RF feature order, using late values
    X_brgm_rf_raw = np.full((len(paired), len(RF_FEATURES)), np.nan)
    for i, p in enumerate(RF_FEATURES):
        col = f"{p}_late"
        if col in paired.columns:
            X_brgm_rf_raw[:, i] = paired[col].to_numpy(dtype=float)

    # Apply Bangladesh-RF imputer + scaler
    X_who_t = sc_who.transform(imp_who.transform(X_brgm_rf_raw))
    X_bd_t  = sc_bd.transform(imp_bd.transform(X_brgm_rf_raw))

    # TreeSHAP for each model
    print("  Computing TreeSHAP for WHO-10 model...")
    expl_who = shap.TreeExplainer(rf_who)
    shap_who = expl_who.shap_values(X_who_t)
    # Multi-output: shap_values returns a list when binary; take class 1
    if isinstance(shap_who, list):
        shap_who = shap_who[1]
    print(f"    shap_who shape: {shap_who.shape}")

    print("  Computing TreeSHAP for BD-50 model...")
    expl_bd = shap.TreeExplainer(rf_bd)
    shap_bd = expl_bd.shap_values(X_bd_t)
    if isinstance(shap_bd, list):
        shap_bd = shap_bd[1]
    print(f"    shap_bd shape: {shap_bd.shape}")

    # If SHAP returned (n_samples, n_features, n_classes) — pick class-1 slice
    def normalize_shap(s, n_features):
        if s.ndim == 3:
            # shape (n, p, 2) or (n, 2, p) — pick the class-1 channel
            if s.shape[-1] == 2 and s.shape[1] == n_features:
                return s[:, :, 1]
            if s.shape[1] == 2 and s.shape[-1] == n_features:
                return s[:, 1, :]
        return s

    shap_who = normalize_shap(shap_who, len(RF_FEATURES))
    shap_bd  = normalize_shap(shap_bd,  len(RF_FEATURES))
    print(f"    after normalize: who={shap_who.shape}, bd={shap_bd.shape}")

    # Mean |SHAP| per region per feature
    def shap_top_per_region(shap_vals, region_arr, features):
        rows = []
        for region in pd.unique(region_arr.dropna()):
            sel = (region_arr == region).to_numpy()
            if sel.sum() < 10:  # require minimum sample for stable SHAP mean
                continue
            mean_abs = np.abs(shap_vals[sel]).mean(axis=0)
            ranked = np.argsort(-mean_abs)
            for rk, idx in enumerate(ranked[:5]):
                rows.append({
                    "region": region,
                    "rank": rk + 1,
                    "feature": features[idx],
                    "mean_abs_shap": float(mean_abs[idx]),
                })
        return pd.DataFrame(rows)

    shap_who_df = shap_top_per_region(shap_who, paired["region"], RF_FEATURES)
    shap_who_df["task"] = "WHO_10"
    shap_bd_df  = shap_top_per_region(shap_bd,  paired["region"], RF_FEATURES)
    shap_bd_df["task"] = "BD_50"
    shap_combined = pd.concat([shap_who_df, shap_bd_df], ignore_index=True)
    shap_combined.to_csv(TABLE_DIR / "xt_T13_brgm_shap_top_features.csv",
                          index=False)
    print()
    print("BRGM RF-SHAP top features per region (Bangladesh-trained RF):")
    print(shap_combined.to_string(index=False))

    # =============================================================================
    # Step E — Comparison: Bangladesh zone-mechanism portfolio vs BRGM
    # =============================================================================
    print()
    print("=" * 72)
    print("Step E: side-by-side comparison")
    print("=" * 72)

    # Bangladesh top-3 per zone, from zs_T01 (already computed)
    zs = pd.read_csv(TABLE_DIR / "zs_T01_zone_stratified_as_parents.csv")
    # Filter to Tier-B-seasonal (the same scale as the BRGM Δ comparison) and to
    # significant parents at α<0.01
    bd_top = (zs[(zs["Cohort"] == "TierB_seasonal") & (zs["p_value"] < 0.01)]
              .sort_values(["Zone", "p_value"])
              .groupby("Zone").head(3))
    print("Bangladesh top-3 ΔAs parents per zone (Tier-B seasonal, α<0.01):")
    print(bd_top[["Zone", "parent", "partial_corr", "p_value"]]
          .round(4).to_string(index=False))

    # Build a comparison table: row = (cohort, region/zone), columns = top-3
    def to_top3_strings(df, group_col):
        rows = []
        for grp in df[group_col].unique():
            feats = df[df[group_col] == grp]["parent" if "parent" in df.columns
                                              else "feature"].head(3).tolist()
            rows.append({
                "cohort_region": grp,
                "top_3": ", ".join(feats),
            })
        return pd.DataFrame(rows)

    bd_top3 = to_top3_strings(bd_top, "Zone")
    bd_top3["cohort"] = "Bangladesh (PCMCI, Tier-B seasonal)"

    brgm_top3 = []
    if len(sig):
        feats = sig["parent"].head(3).tolist()
        brgm_top3.append({
            "cohort": "BRGM pooled (PCMCI, France paired-epoch)",
            "cohort_region": "FR_pooled",
            "top_3": ", ".join(feats),
        })
    else:
        # Use top-3 by p-value even if not significant
        feats = brgm_parents_df["parent"].head(3).tolist()
        brgm_top3.append({
            "cohort": "BRGM pooled (PCMCI, France paired-epoch; "
                      "NB no sig parents at α<0.01)",
            "cohort_region": "FR_pooled",
            "top_3": ", ".join(feats),
        })
    brgm_top3 = pd.DataFrame(brgm_top3)

    # Region-level SHAP top-3
    brgm_shap_top3_who = (shap_who_df[shap_who_df["rank"] <= 3]
                           .groupby("region")["feature"]
                           .agg(lambda x: ", ".join(x))
                           .reset_index()
                           .rename(columns={"region": "cohort_region",
                                            "feature": "top_3"}))
    brgm_shap_top3_who["cohort"] = "BRGM RF-SHAP (Bangladesh-RF, WHO-10)"

    brgm_shap_top3_bd  = (shap_bd_df[shap_bd_df["rank"] <= 3]
                           .groupby("region")["feature"]
                           .agg(lambda x: ", ".join(x))
                           .reset_index()
                           .rename(columns={"region": "cohort_region",
                                            "feature": "top_3"}))
    brgm_shap_top3_bd["cohort"] = "BRGM RF-SHAP (Bangladesh-RF, BD-50)"

    comparison = pd.concat([
        bd_top3.rename(columns={"cohort_region": "cohort_region"})
               .assign(cohort="Bangladesh (PCMCI, Tier-B seasonal)"),
        brgm_top3,
        brgm_shap_top3_who,
        brgm_shap_top3_bd,
    ], ignore_index=True)
    comparison = comparison[["cohort", "cohort_region", "top_3"]]
    comparison.to_csv(TABLE_DIR / "xt_T14_attribution_comparison.csv", index=False)
    print()
    print("Side-by-side top-3 feature comparison:")
    print(comparison.to_string(index=False))

    # =============================================================================
    # Step F — Figure: comparison heatmap
    # =============================================================================
    print()
    print("=" * 72)
    print("Step F: figure")
    print("=" * 72)

    # Build a matrix: rows = (cohort × region), columns = all features ever seen.
    ALL_FEATS = sorted(set(
        [f for fs in comparison["top_3"].str.split(", ") for f in fs]
        + RF_FEATURES + PCMCI_VARS
    ))
    ALL_FEATS = [f for f in ALL_FEATS if f and f != "As"]
    # Restrict to features mentioned in at least one row for readability
    mentioned = set()
    for fs in comparison["top_3"].str.split(", "):
        mentioned.update(fs)
    ALL_FEATS = [f for f in ALL_FEATS if f in mentioned]

    # Heatmap value: rank (1=red, 2=orange, 3=yellow, NA=grey)
    fig, ax = plt.subplots(figsize=(11, 5))
    rows = []
    labels = []
    for _, row in comparison.iterrows():
        labels.append(f"{row['cohort']}\n[{row['cohort_region']}]")
        feats = [f.strip() for f in row["top_3"].split(",")]
        row_vec = np.full(len(ALL_FEATS), np.nan)
        for rk, f in enumerate(feats[:3]):
            if f in ALL_FEATS:
                row_vec[ALL_FEATS.index(f)] = 3 - rk  # 3=highest, 1=lowest
        rows.append(row_vec)
    M = np.array(rows)

    im = ax.imshow(M, aspect="auto", cmap="YlOrRd", vmin=0, vmax=3.5)
    ax.set_xticks(np.arange(len(ALL_FEATS)))
    ax.set_xticklabels(ALL_FEATS, rotation=45, ha="right")
    ax.set_yticks(np.arange(len(labels)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_title("Three-way attribution comparison: Bangladesh vs. BRGM\n"
                 "(top-3 ΔAs parent / SHAP-importance features)",
                 fontsize=11)
    # Annotate cells with rank
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if not np.isnan(M[i, j]):
                r = int(4 - M[i, j])  # 1=top1, 2=top2, 3=top3
                ax.text(j, i, str(r), ha="center", va="center",
                        color="black", fontsize=8, fontweight="bold")
    cbar = plt.colorbar(im, ax=ax, shrink=0.7, label="Rank (1 = top)")
    cbar.set_ticks([1, 2, 3])
    cbar.set_ticklabels(["3rd", "2nd", "1st"])
    plt.tight_layout()
    plt.savefig(FIG_DIR / "xt_F13_attribution_comparison.png", dpi=160,
                bbox_inches="tight")
    plt.close()
    print(f"  Wrote xt_F13_attribution_comparison.png")

    # =============================================================================
    # Headline
    # =============================================================================
    print()
    print("=" * 72)
    print("HEADLINE — BRGM attribution comparison")
    print("=" * 72)
    if len(sig):
        print(f"  BRGM PCMCI ΔAs parents (α<0.01): "
              f"{', '.join(sig['parent'].tolist())}")
    else:
        print(f"  BRGM PCMCI: NO ΔAs parents survive α=0.01.")
        print(f"  Top-3 by p-value: "
              f"{', '.join(brgm_parents_df['parent'].head(3).tolist())}")

    print(f"  Bangladesh pooled Tier-B seasonal PCMCI ΔAs parents (α<0.01): "
          f"PO4, Fe (from ce_T05)")

    # Compute Jaccard overlap of top-3 sets per region
    bd_pool = set(["PO4", "Fe", "HCO3"])  # union of Bangladesh top-3 across zones
    brgm_pool = set(brgm_parents_df["parent"].head(3).tolist())
    jacc = len(bd_pool & brgm_pool) / len(bd_pool | brgm_pool) if (bd_pool | brgm_pool) else 0
    print(f"  Top-3 Jaccard (Bangladesh universe vs BRGM PCMCI top-3): {jacc:.2f}")

    print()
    print("Done.")


# ----------------------------------------------------------------------------
# Step 26 [withdrawn] — H3 BRGM regime-stratified transfer (two-continent)
# source: scripts/26_brgm_regime_stratified.py
# ----------------------------------------------------------------------------
def step_26():
    """
    Paper 4 / Step 11f — BRGM hydrogeological-regime stratified zero-shot
    transfer test (2026-05-11).

    Motivation: script 24 established that NWIS regime-stratification reveals
    the Lower Mississippi Alluvial Aquifer (LA+MS+AR, n=37) clears chance at
    AUC = 0.84 [0.69, 0.97]. The reviewer concern about "single-continent
    positive control" is addressed here by an INDEPENDENT positive-control
    test: do the Holocene-alluvial regions of France transfer at above-chance
    even though pooled BRGM does not?

    Hydrogeological classification of metropolitan France (anchored on BRGM
    hydrogeological-unit classifications + standard French geological
    provinces). Lat/lon-based assignment because BRGM does not encode the
    hydrogeological unit directly.

    Regimes:
        Bengal-analog (Holocene alluvial deltaic/estuarine, reductive):
            Rhone_Delta       (Camargue + lower Rhône, 43.3-43.8 lat, 4-5 lon)
            Loire_Estuary     (Loire estuary, 47.0-47.5 lat, -2.5 to -1.0 lon)
            Gironde           (Gironde estuary + Aquitaine alluvial,
                               44.5-45.7 lat, -1.5 to 0.0 lon)
            French_Guiana     (Amazon margin, tropical alluvial; 2-6 lat,
                               -55 to -51 lon)
        Non-analog (carbonate/karstic Paris Basin and Languedoc):
            Paris_Basin       (48.5-51 lat, 1-5 lon)
            Languedoc         (43-44 lat, 2-4 lon)
        Other_Metro           (everything else metropolitan France)

    We expect the Holocene-alluvial pool (Rhône Delta + Loire + Gironde +
    Guiana) to transfer at above-chance AUC if the H3 mechanism-axis claim
    holds across continents.

    Outputs (output/tables/):
        xt_T15_brgm_regime_classification.csv   subregion -> classification
        xt_T16_brgm_regime_stratified_auc.csv   regime-level AUC + 95% CI
        xt_T17_two_continent_summary.csv        Mississippi + France joint test

    Outputs (output/figures/):
        xt_F14_brgm_regime_auc_bars.png         BRGM regime AUC bars
        xt_F15_two_continent_summary.png        two-continent positive-control
                                                 summary figure
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import roc_auc_score

    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=UserWarning)

    # ===== paths =====
    # (uses module global ROOT)
    PROC_DIR  = PROCESSED_DIR
    # (uses module global TABLE_DIR)
    FIG_DIR   = FIGURE_DIR
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    # (uses module global BRGM_ADES)

    # Same RF feature set as script 22b for direct comparability
    RF_FEATURES = ["Fe", "Mn", "PO4", "pH", "Eh", "EC", "Ca", "Mg", "Na", "K"]
    THRESHOLDS = {"WHO_10": 10.0, "BD_50": 50.0}

    # =============================================================================
    # Tier B training (same as scripts 23/24/25)
    # =============================================================================
    print("=" * 72)
    print("Training Tier-B reference RF")
    print("=" * 72)
    tb = pd.read_parquet(PROC_DIR / "tier_B_seasonal_wide.parquet")
    tb = tb.dropna(subset=["As_dry"]).reset_index(drop=True)
    Xtb_cols = [f"{p}_dry" for p in RF_FEATURES]
    Xtb = tb[Xtb_cols].to_numpy(dtype=float)
    y_who = (tb["As_dry"].to_numpy() >= 10.0).astype(int)
    y_bd  = (tb["As_dry"].to_numpy() >= 50.0).astype(int)

    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median")
        sc  = StandardScaler()
        X_  = sc.fit_transform(imp.fit_transform(X))
        rf  = RandomForestClassifier(n_estimators=400, max_depth=None,
                                     min_samples_leaf=4, n_jobs=-1, random_state=42,
                                     class_weight="balanced")
        rf.fit(X_, y)
        return rf, imp, sc

    rf_who, imp_who, sc_who = fit_rf(Xtb, y_who)
    rf_bd,  imp_bd,  sc_bd  = fit_rf(Xtb, y_bd)
    print(f"  Tier B fitted: n={len(tb)}, WHO+={y_who.sum()}, BD+={y_bd.sum()}")

    # =============================================================================
    # BRGM regime classification by lat/lon
    # =============================================================================
    print()
    print("=" * 72)
    print("Loading BRGM and assigning hydrogeological subregions")
    print("=" * 72)
    brgm = pd.read_parquet(BRGM_ADES)
    brgm["date"] = pd.to_datetime(brgm["date"])
    brgm["year"] = brgm["date"].dt.year
    brgm = brgm[brgm["country"] == "FR"].copy()


    REGIME_BOUNDS = {
        # name: (lat_lo, lat_hi, lon_lo, lon_hi, similarity_to_Bengal, category)
        "Rhone_Delta":     (43.3, 43.8,   4.0,   5.0, 0.85, "Holocene_alluvial"),
        "Loire_Estuary":   (47.0, 47.5,  -2.5,  -1.0, 0.75, "Holocene_alluvial"),
        "Gironde":         (44.5, 45.7,  -1.5,   0.0, 0.65, "Holocene_alluvial"),
        "French_Guiana":   ( 2.0,  6.0, -55.0, -51.0, 0.90, "Tropical_alluvial"),
        "Paris_Basin":     (48.5, 51.0,   1.0,   5.0, 0.10, "Carbonate"),
        "Languedoc":       (43.0, 44.0,   2.0,   4.0, 0.10, "Carbonate"),
    }

    def tag(row):
        la, lo = row.get("lat"), row.get("lon")
        if pd.isna(la) or pd.isna(lo): return "Unknown"
        for name, (lo_la, hi_la, lo_lo, hi_lo, _, _) in REGIME_BOUNDS.items():
            if lo_la <= la <= hi_la and lo_lo <= lo <= hi_lo:
                return name
        return "Other_Metro"

    brgm["region"] = brgm.apply(tag, axis=1)
    print("  BRGM measurements per region:")
    for r in REGIME_BOUNDS:
        n = (brgm["region"] == r).sum()
        print(f"    {r:18s}: {n:>8,}")
    print(f"    Other_Metro       : {(brgm['region']=='Other_Metro').sum():>8,}")

    # Save classification
    classif_rows = []
    for name, (lo_la, hi_la, lo_lo, hi_lo, sim, cat) in REGIME_BOUNDS.items():
        classif_rows.append({
            "region": name,
            "category": cat,
            "lat_range": f"{lo_la}--{hi_la}",
            "lon_range": f"{lo_lo}--{hi_lo}",
            "similarity_to_Bengal": sim,
        })
    pd.DataFrame(classif_rows).to_csv(
        TABLE_DIR / "xt_T15_brgm_regime_classification.csv", index=False)

    # =============================================================================
    # Build paired-epoch cohorts per region
    # =============================================================================
    print()
    print("=" * 72)
    print("Building paired-epoch cohort per BRGM subregion")
    print("=" * 72)
    EARLY = brgm[(brgm["year"] >= 2010) & (brgm["year"] <= 2014)]
    LATE  = brgm[(brgm["year"] >= 2018) & (brgm["year"] <= 2022)]

    # Include all features we may need (As + the 10 RF inputs)
    ALL_PARAMS = ["As"] + RF_FEATURES

    def aggregate(window_df):
        g = window_df.groupby(["site_id", "region"])
        return g[ALL_PARAMS].mean().reset_index()

    early_w = aggregate(EARLY)
    late_w  = aggregate(LATE)
    early_w = early_w.dropna(subset=["As"])
    late_w  = late_w.dropna(subset=["As"])

    paired = pd.merge(
        early_w, late_w,
        on=["site_id", "region"],
        suffixes=("_early", "_late"),
    )
    print(f"  Total paired sites with both-epoch As: {len(paired):,}")
    print(f"  Paired sites per region:")
    for r, ct in paired["region"].value_counts().items():
        print(f"    {r}: {ct}")

    # =============================================================================
    # Zero-shot transfer per region
    # =============================================================================
    print()
    print("=" * 72)
    print("Zero-shot transfer per region (1000-bootstrap 95% CI)")
    print("=" * 72)

    # Build inputs from late-period values
    def build_X(df, params, suffix):
        X = np.full((len(df), len(params)), np.nan)
        for i, p in enumerate(params):
            col = f"{p}_{suffix}"
            if col in df.columns:
                X[:, i] = df[col].to_numpy(dtype=float)
        return X

    X = build_X(paired, RF_FEATURES, "late")
    y_who_obs = (paired["As_late"].to_numpy() >= 10.0).astype(int)
    y_bd_obs  = (paired["As_late"].to_numpy() >= 50.0).astype(int)

    X_who_t = sc_who.transform(imp_who.transform(X))
    X_bd_t  = sc_bd.transform(imp_bd.transform(X))
    p_who   = rf_who.predict_proba(X_who_t)[:, 1]
    p_bd    = rf_bd.predict_proba(X_bd_t)[:, 1]


    def bootstrap_auc(y, p, n_boot=1000, seed=42):
        rng = np.random.default_rng(seed)
        n = len(y)
        if len(np.unique(y)) < 2:
            return None, None, None
        boot = []
        for _ in range(n_boot):
            idx = rng.integers(0, n, n)
            if len(np.unique(y[idx])) < 2: continue
            boot.append(roc_auc_score(y[idx], p[idx]))
        return (float(roc_auc_score(y, p)),
                float(np.percentile(boot, 2.5)),
                float(np.percentile(boot, 97.5)))

    # Regime-level AUC table (ordered by similarity desc)
    order = sorted(REGIME_BOUNDS.keys(),
                   key=lambda r: -REGIME_BOUNDS[r][4])
    rows = []
    for regime in order + ["Other_Metro"]:
        sel = (paired["region"].to_numpy() == regime)
        n = int(sel.sum())
        if n < 10:
            continue
        sim = REGIME_BOUNDS[regime][4] if regime in REGIME_BOUNDS else np.nan
        cat = REGIME_BOUNDS[regime][5] if regime in REGIME_BOUNDS else "Other"
        y10 = y_who_obs[sel]; pp10 = p_who[sel]
        y50 = y_bd_obs[sel];  pp50 = p_bd[sel]
        auc_who = bootstrap_auc(y10, pp10)
        auc_bd  = bootstrap_auc(y50, pp50)
        rows.append({
            "region": regime,
            "category": cat,
            "similarity_to_Bengal": sim,
            "n": n,
            "WHO_10_prev": float(y10.mean()),
            "BD_50_prev": float(y50.mean()),
            "auc_WHO_10":    auc_who[0] if auc_who[0] is not None else None,
            "ci_lo_WHO_10":  auc_who[1] if auc_who[1] is not None else None,
            "ci_hi_WHO_10":  auc_who[2] if auc_who[2] is not None else None,
            "auc_BD_50":     auc_bd[0]  if auc_bd[0]  is not None else None,
            "ci_lo_BD_50":   auc_bd[1]  if auc_bd[1]  is not None else None,
            "ci_hi_BD_50":   auc_bd[2]  if auc_bd[2]  is not None else None,
        })

    # Also: pooled Holocene-alluvial across France
    holo_sel = paired["region"].isin([
        "Rhone_Delta", "Loire_Estuary", "Gironde", "French_Guiana"]).to_numpy()
    n_holo = int(holo_sel.sum())
    auc_holo_who = bootstrap_auc(y_who_obs[holo_sel], p_who[holo_sel])
    auc_holo_bd  = bootstrap_auc(y_bd_obs[holo_sel],  p_bd[holo_sel])
    holo_row = {
        "region": "France_Holocene_Alluvial_pooled",
        "category": "POOL: Rhône+Loire+Gironde+French_Guiana",
        "similarity_to_Bengal": 0.80,
        "n": n_holo,
        "WHO_10_prev": float(y_who_obs[holo_sel].mean()),
        "BD_50_prev":  float(y_bd_obs[holo_sel].mean()),
        "auc_WHO_10":   auc_holo_who[0] if auc_holo_who[0] is not None else None,
        "ci_lo_WHO_10": auc_holo_who[1] if auc_holo_who[1] is not None else None,
        "ci_hi_WHO_10": auc_holo_who[2] if auc_holo_who[2] is not None else None,
        "auc_BD_50":    auc_holo_bd[0]  if auc_holo_bd[0]  is not None else None,
        "ci_lo_BD_50":  auc_holo_bd[1]  if auc_holo_bd[1]  is not None else None,
        "ci_hi_BD_50":  auc_holo_bd[2]  if auc_holo_bd[2]  is not None else None,
    }
    rows.append(holo_row)

    regime_df = pd.DataFrame(rows)
    regime_df.to_csv(TABLE_DIR / "xt_T16_brgm_regime_stratified_auc.csv",
                      index=False)
    print()
    print(regime_df.round(3).to_string(index=False))

    # =============================================================================
    # Two-continent summary
    # =============================================================================
    print()
    print("=" * 72)
    print("Two-continent positive-control summary")
    print("=" * 72)
    # Pull the Mississippi result from xt_T10 (script 24)
    nwis = pd.read_csv(TABLE_DIR / "xt_T10_nwis_regime_stratified_auc.csv")
    miss = nwis[nwis["regime"] == "Lower_Mississippi_Alluvial"].iloc[0]

    summary_rows = [
        {
            "continent": "North America",
            "regime": "Lower Mississippi Alluvial Aquifer (LA+MS+AR)",
            "n": int(miss["n"]),
            "auc_WHO_10": float(miss["auc_WHO_10"]),
            "ci_lo": float(miss["ci_lo_WHO_10"]),
            "ci_hi": float(miss["ci_hi_WHO_10"]),
        },
        {
            "continent": "Europe (France)",
            "regime": "Rhône Delta",
            "n": int(regime_df.set_index("region").loc["Rhone_Delta", "n"]),
            "auc_WHO_10": float(regime_df.set_index("region").loc["Rhone_Delta", "auc_WHO_10"]),
            "ci_lo": float(regime_df.set_index("region").loc["Rhone_Delta", "ci_lo_WHO_10"]),
            "ci_hi": float(regime_df.set_index("region").loc["Rhone_Delta", "ci_hi_WHO_10"]),
        },
        {
            "continent": "Europe (France)",
            "regime": "Loire Estuary",
            "n": int(regime_df.set_index("region").loc["Loire_Estuary", "n"])
                if "Loire_Estuary" in regime_df["region"].values else 0,
            "auc_WHO_10": float(regime_df.set_index("region").loc["Loire_Estuary", "auc_WHO_10"])
                if "Loire_Estuary" in regime_df["region"].values else np.nan,
            "ci_lo": float(regime_df.set_index("region").loc["Loire_Estuary", "ci_lo_WHO_10"])
                if "Loire_Estuary" in regime_df["region"].values else np.nan,
            "ci_hi": float(regime_df.set_index("region").loc["Loire_Estuary", "ci_hi_WHO_10"])
                if "Loire_Estuary" in regime_df["region"].values else np.nan,
        },
        {
            "continent": "Europe (France)",
            "regime": "Gironde Estuary",
            "n": int(regime_df.set_index("region").loc["Gironde", "n"]),
            "auc_WHO_10": float(regime_df.set_index("region").loc["Gironde", "auc_WHO_10"]),
            "ci_lo": float(regime_df.set_index("region").loc["Gironde", "ci_lo_WHO_10"]),
            "ci_hi": float(regime_df.set_index("region").loc["Gironde", "ci_hi_WHO_10"]),
        },
        {
            "continent": "Europe (France)",
            "regime": "France Holocene Alluvial (pooled)",
            "n": int(regime_df.set_index("region").loc["France_Holocene_Alluvial_pooled", "n"]),
            "auc_WHO_10": float(regime_df.set_index("region").loc["France_Holocene_Alluvial_pooled", "auc_WHO_10"]),
            "ci_lo": float(regime_df.set_index("region").loc["France_Holocene_Alluvial_pooled", "ci_lo_WHO_10"]),
            "ci_hi": float(regime_df.set_index("region").loc["France_Holocene_Alluvial_pooled", "ci_hi_WHO_10"]),
        },
        {
            "continent": "Europe (France)",
            "regime": "Paris Basin (carbonate, non-analog)",
            "n": int(regime_df.set_index("region").loc["Paris_Basin", "n"]),
            "auc_WHO_10": float(regime_df.set_index("region").loc["Paris_Basin", "auc_WHO_10"]),
            "ci_lo": float(regime_df.set_index("region").loc["Paris_Basin", "ci_lo_WHO_10"]),
            "ci_hi": float(regime_df.set_index("region").loc["Paris_Basin", "ci_hi_WHO_10"]),
        },
    ]
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(TABLE_DIR / "xt_T17_two_continent_summary.csv", index=False)
    print(summary_df.round(3).to_string(index=False))

    # =============================================================================
    # Figures
    # =============================================================================
    print()
    print("=" * 72)
    print("Figures")
    print("=" * 72)

    # ----- F14: BRGM regime AUC bars -----
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, task, col, lo, hi in [
        (axes[0], "WHO 10 µg/L", "auc_WHO_10", "ci_lo_WHO_10", "ci_hi_WHO_10"),
        (axes[1], "BD 50 µg/L",  "auc_BD_50",  "ci_lo_BD_50",  "ci_hi_BD_50"),
    ]:
        plot = regime_df.dropna(subset=[col]).copy()
        plot = plot.sort_values("similarity_to_Bengal", ascending=False)
        x = np.arange(len(plot))
        aucs = plot[col].to_numpy()
        err_lo = aucs - plot[lo].to_numpy()
        err_hi = plot[hi].to_numpy() - aucs
        colors = plt.cm.RdYlBu_r(plot["similarity_to_Bengal"].fillna(0.0).to_numpy())
        ax.bar(x, aucs, yerr=[err_lo, err_hi], color=colors, edgecolor="black",
               linewidth=0.6, capsize=4, alpha=0.85)
        ax.axhline(0.5, color="grey", ls="--", lw=0.7, label="Chance")
        ax.set_xticks(x)
        labels = [r.replace("_", "\n") + f"\n(n={n})"
                  for r, n in zip(plot["region"], plot["n"])]
        ax.set_xticklabels(labels, fontsize=8, rotation=0)
        ax.set_ylim(0, 1)
        ax.set_ylabel("Zero-shot AUC")
        ax.set_title(f"Zero-shot transfer to BRGM subregions — {task}")
        ax.legend(loc="upper right", fontsize=8)
        for i, _ in enumerate(plot.iterrows()):
            ax.text(i, aucs[i] + (err_hi[i] if not np.isnan(err_hi[i]) else 0) + 0.02,
                    f"{aucs[i]:.2f}", ha="center", fontsize=8)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "xt_F14_brgm_regime_auc_bars.png", dpi=160,
                bbox_inches="tight")
    plt.close()
    print(f"  Wrote xt_F14_brgm_regime_auc_bars.png")

    # ----- F15: two-continent summary figure -----
    fig, ax = plt.subplots(figsize=(9, 5))
    plot = summary_df.dropna(subset=["auc_WHO_10"]).copy()
    y_pos = np.arange(len(plot))
    err_lo = plot["auc_WHO_10"] - plot["ci_lo"]
    err_hi = plot["ci_hi"] - plot["auc_WHO_10"]

    # Colour by continent
    cont_colors = {"North America": "#1f77b4", "Europe (France)": "#d62728"}
    colors = [cont_colors[c] for c in plot["continent"]]

    ax.barh(y_pos, plot["auc_WHO_10"], xerr=[err_lo, err_hi],
            color=colors, edgecolor="black", linewidth=0.7, capsize=4, alpha=0.85)
    ax.axvline(0.5, color="grey", ls="--", lw=0.7, label="Chance")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(
        [f"{row.regime}\n({row.continent}, n={row.n})"
         for row in plot.itertuples()],
        fontsize=9
    )
    ax.set_xlabel("Zero-shot transfer AUC at WHO 10 µg/L")
    ax.set_xlim(0, 1)
    ax.set_title("Two-continent positive-control test of H3 mechanism specificity\n"
                 "Bangladesh-trained classifier zero-shot to Holocene alluvial regimes",
                 fontsize=10)
    ax.invert_yaxis()
    # Custom legend
    from matplotlib.patches import Patch
    legend_handles = [
        Patch(facecolor=cont_colors["North America"], edgecolor="black",
              label="North America (NWIS)"),
        Patch(facecolor=cont_colors["Europe (France)"], edgecolor="black",
              label="Europe (BRGM)"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=9)
    # Annotate AUC values
    for i, row in enumerate(plot.itertuples()):
        ax.text(row.auc_WHO_10 + 0.02, i,
                f"{row.auc_WHO_10:.2f} [{row.ci_lo:.2f}, {row.ci_hi:.2f}]",
                va="center", fontsize=8)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "xt_F15_two_continent_summary.png", dpi=160,
                bbox_inches="tight")
    plt.close()
    print(f"  Wrote xt_F15_two_continent_summary.png")

    # =============================================================================
    # Headline
    # =============================================================================
    print()
    print("=" * 72)
    print("HEADLINE — two-continent positive-control test")
    print("=" * 72)

    rd = regime_df.set_index("region")
    print(f"  Mississippi Embayment (LA+MS+AR, n={int(miss['n'])}):")
    print(f"     AUC = {miss['auc_WHO_10']:.2f} [{miss['ci_lo_WHO_10']:.2f}, "
          f"{miss['ci_hi_WHO_10']:.2f}]")
    print(f"  Rhône Delta (n={int(rd.loc['Rhone_Delta','n'])}):")
    print(f"     AUC = {rd.loc['Rhone_Delta','auc_WHO_10']:.2f} "
          f"[{rd.loc['Rhone_Delta','ci_lo_WHO_10']:.2f}, "
          f"{rd.loc['Rhone_Delta','ci_hi_WHO_10']:.2f}]")
    if "Loire_Estuary" in regime_df["region"].values:
        print(f"  Loire Estuary (n={int(rd.loc['Loire_Estuary','n'])}):")
        print(f"     AUC = {rd.loc['Loire_Estuary','auc_WHO_10']:.2f} "
              f"[{rd.loc['Loire_Estuary','ci_lo_WHO_10']:.2f}, "
              f"{rd.loc['Loire_Estuary','ci_hi_WHO_10']:.2f}]")
    print(f"  Gironde Estuary (n={int(rd.loc['Gironde','n'])}):")
    print(f"     AUC = {rd.loc['Gironde','auc_WHO_10']:.2f} "
          f"[{rd.loc['Gironde','ci_lo_WHO_10']:.2f}, "
          f"{rd.loc['Gironde','ci_hi_WHO_10']:.2f}]")
    print(f"  France Holocene-Alluvial pooled (n={int(rd.loc['France_Holocene_Alluvial_pooled','n'])}):")
    print(f"     AUC = {rd.loc['France_Holocene_Alluvial_pooled','auc_WHO_10']:.2f} "
          f"[{rd.loc['France_Holocene_Alluvial_pooled','ci_lo_WHO_10']:.2f}, "
          f"{rd.loc['France_Holocene_Alluvial_pooled','ci_hi_WHO_10']:.2f}]")
    print(f"  Paris Basin (carbonate non-analog, n={int(rd.loc['Paris_Basin','n'])}):")
    print(f"     AUC = {rd.loc['Paris_Basin','auc_WHO_10']:.2f} "
          f"[{rd.loc['Paris_Basin','ci_lo_WHO_10']:.2f}, "
          f"{rd.loc['Paris_Basin','ci_hi_WHO_10']:.2f}]")
    print()
    print("Done.")


# ----------------------------------------------------------------------------
# Step 27 [withdrawn] — Manuscript figure rebuild (two-continent summary etc.)
# source: scripts/27_paper4_figures_v2.py
# ----------------------------------------------------------------------------
def step_27():
    """
    Paper 4 — Improved Fig 3 (cross-regime transfer) for Nature Water submission.

    Regenerates the two main figures in Fig 3 of the manuscript with publication-grade
    styling and stronger visual encoding of the H3 mechanistic-axis claim:

      - Fig 3a (xt_F15_two_continent_summary.png):
          9-regime two-continent bar chart (5 NWIS + 4 BRGM).
          Color-coded by H3 verdict using CI logic.
          Sorted by AUC descending.
          Below-chance region shaded.

      - Fig 3b panels (xt_F05_brgm_fixed_roc.png + xt_F08_nwis_roc.png):
          Restyled ROC curves with AUC + CI annotations,
          shaded "below-diagonal" region on BRGM WHO_10 to highlight anti-transfer,
          cleaner titles, matched color scheme with Fig 3a.

    Inputs:
      output/tables/xt_T10_nwis_regime_stratified_auc.csv   (5 NWIS regimes)
      output/tables/xt_T16_brgm_regime_stratified_auc.csv   (4 BRGM regimes)
      data/processed/tier_B_seasonal_wide.parquet           (Bangladesh training cohort)
      /Volumes/SSD Ex/GENESIS_data/raw/brgm_ades/ades_vectors.parquet   (BRGM)
      /Volumes/SSD Ex/GENESIS_data/raw/usgs_nwis/*_results.parquet      (NWIS)

    Outputs (replaces existing files):
      output/figures/xt_F15_two_continent_summary.png
      output/figures/xt_F05_brgm_fixed_roc.png
      output/figures/xt_F08_nwis_roc.png

    The script also writes intermediate prediction arrays so the ROC plots can
    be re-styled later without re-training:
      output/tables/xt_T_brgm_predictions.parquet
      output/tables/xt_T_nwis_predictions.parquet
    """

    import glob
    import re
    import sys
    from pathlib import Path

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import roc_auc_score, roc_curve


    rng = np.random.default_rng(RANDOM_SEED)

    COMMON_NON_AS = ["Fe", "Mn", "PO4", "pH", "Eh", "EC",
                     "Ca", "Mg", "Na", "K"]
    THRESHOLDS = {"WHO_10": float(WHO_LIMITS["As"]),
                  "BD_50":  float(BD_LIMITS["As"])}
    # (uses module global NWIS_DIR)

    # Color palette — coordinated across Fig 3a and Fig 3b
    COLORS = {
        "positive_strong": "#1f3a7a",   # CI excludes chance from above (dark blue)
        "positive_weak":   "#6f8fc4",   # point > chance, CI straddles (lighter blue)
        "chance":          "#9e9e9e",   # point near chance, tight CI OR very wide CI
        "anti_weak":       "#e08a78",   # point < chance, CI straddles
        "anti_strong":     "#b03a2e",   # CI excludes chance from below
        "brgm":            "#b03a2e",   # for ROCs — Europe
        "nwis":            "#1f5582",   # for ROCs — North America
        "chance_line":     "#808080",   # grey
        "anti_region":     "#fcdada",   # light pink for anti-transfer zone shading
    }


    def verdict_color(auc, ci_lo, ci_hi):
        """Map AUC + CI to one of five color categories."""
        if ci_lo > 0.5:
            return COLORS["positive_strong"], "Positive (CI > chance)"
        if ci_hi < 0.5:
            return COLORS["anti_strong"], "Anti-transfer (CI < chance)"
        if auc > 0.55:
            return COLORS["positive_weak"], "Positive point, wide CI"
        if auc < 0.45:
            return COLORS["anti_weak"], "Anti point, wide CI"
        return COLORS["chance"], "At chance / underpowered"


    # =============================================================================
    # Fig 3a — Two-continent regime bar chart (V2)
    # =============================================================================
    print("=" * 72)
    print("Fig 3a: improved two-continent bar chart")
    print("=" * 72)

    nwis_df = pd.read_csv(TABLE_DIR / "xt_T10_nwis_regime_stratified_auc.csv")
    nwis_df = nwis_df[nwis_df["regime"].astype(str) != "Other"].copy()
    nwis_df = nwis_df.dropna(subset=["auc_WHO_10"])

    NWIS_LABEL_MAP = {
        "Lower_Mississippi_Alluvial": "Lower Mississippi Alluvial",
        "Atlantic_Gulf_Coastal_Plain": "Atlantic & Gulf Coastal Plain",
        "Glaciated_Northern": "Glaciated Northern",
        "High_Plains": "High Plains semi-arid alluvial",
        "Basin_Range_Western": "Basin & Range Western",
    }

    rows = []
    for _, r in nwis_df.iterrows():
        rows.append({
            "continent": "NA",
            "continent_full": "North America (NWIS)",
            "regime": NWIS_LABEL_MAP.get(r["regime"], str(r["regime"])),
            "n": int(r["n"]),
            "auc": float(r["auc_WHO_10"]),
            "ci_lo": float(r["ci_lo_WHO_10"]),
            "ci_hi": float(r["ci_hi_WHO_10"]),
        })

    brgm_df = pd.read_csv(TABLE_DIR / "xt_T16_brgm_regime_stratified_auc.csv")
    brgm_df = brgm_df.dropna(subset=["auc_WHO_10"])
    # Filter out generic catch-all buckets — only keep named hydrogeological regimes
    brgm_df = brgm_df[~brgm_df["region"].isin(["Other_Metro", "Other"])].copy()
    BRGM_LABEL_MAP = {
        "Loire_Estuary": "Loire Estuary",
        "Gironde": "Gironde Estuary",
        "France_Holocene_Alluvial_pooled": "France Holocene Alluvial (pooled)",
        "Paris_Basin": "Paris Basin (carbonate)",
        "Rhone_Delta": "Rhône Delta",
        "Languedoc_Carbonate": "Languedoc carbonate",
    }
    for _, r in brgm_df.iterrows():
        rows.append({
            "continent": "EU",
            "continent_full": "Europe (BRGM)",
            "regime": BRGM_LABEL_MAP.get(r["region"], str(r["region"])),
            "n": int(r["n"]),
            "auc": float(r["auc_WHO_10"]),
            "ci_lo": float(r["ci_lo_WHO_10"]),
            "ci_hi": float(r["ci_hi_WHO_10"]),
        })

    df3a = pd.DataFrame(rows).sort_values("auc", ascending=False).reset_index(drop=True)
    print(df3a.round(3).to_string(index=False))

    # Compute colors and verdicts
    df3a["color"], df3a["verdict"] = zip(*[
        verdict_color(r.auc, r.ci_lo, r.ci_hi) for r in df3a.itertuples()
    ])

    # ----- plot -----
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
        "xtick.color": "#333333",
        "ytick.color": "#333333",
    })

    fig, ax = plt.subplots(figsize=(10, 5.5))

    # Anti-transfer region shading (below chance)
    ax.axvspan(0.0, 0.5, color=COLORS["anti_region"], alpha=0.35, zorder=0)

    y_pos = np.arange(len(df3a))
    err_lo = df3a["auc"] - df3a["ci_lo"]
    err_hi = df3a["ci_hi"] - df3a["auc"]

    bars = ax.barh(y_pos, df3a["auc"],
                   xerr=[err_lo, err_hi],
                   color=df3a["color"],
                   edgecolor="#222222",
                   linewidth=0.9,
                   capsize=4,
                   error_kw=dict(elinewidth=1.3, ecolor="#222222"),
                   alpha=0.92,
                   zorder=2)

    # Chance line
    ax.axvline(0.5, color=COLORS["chance_line"], ls=":", lw=1.1, zorder=3,
               label="Chance (AUC = 0.5)")

    # Y-tick labels: continent badge + regime + n
    labels = [f"[{row.continent}]  {row.regime}\n    n = {row.n:,}"
              for row in df3a.itertuples()]
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.5)
    ax.invert_yaxis()

    ax.set_xlim(0, 1)
    ax.set_xlabel("Zero-shot transfer AUC at WHO 10 µg/L",
                  fontsize=11, color="#222222")
    ax.set_xticks([0.0, 0.25, 0.5, 0.75, 1.0])

    # AUC + CI annotation on right of each bar
    for i, row in enumerate(df3a.itertuples()):
        auc_str = f"{row.auc:.2f} [{row.ci_lo:.2f}, {row.ci_hi:.2f}]"
        x_text = row.ci_hi + 0.012 if row.ci_hi <= 0.85 else row.auc - 0.012
        ha = "left" if row.ci_hi <= 0.85 else "right"
        color = "white" if ha == "right" else "#222222"
        ax.text(x_text, i, auc_str, va="center", ha=ha,
                fontsize=8.5, color=color, fontweight="medium")

    # Title/subtitle deliberately omitted — caption carries the story per NW convention.

    # Mechanistic verdict legend
    legend_handles = [
        Patch(facecolor=COLORS["positive_strong"], edgecolor="#222",
              label="Positive transfer (CI > chance)"),
        Patch(facecolor=COLORS["positive_weak"],   edgecolor="#222",
              label="Positive point, wide CI"),
        Patch(facecolor=COLORS["chance"],          edgecolor="#222",
              label="At chance / underpowered"),
        Patch(facecolor=COLORS["anti_weak"],       edgecolor="#222",
              label="Anti point, wide CI"),
        Patch(facecolor=COLORS["anti_strong"],     edgecolor="#222",
              label="Anti-transfer (CI < chance)"),
    ]
    ax.legend(handles=legend_handles, loc="upper right",
              bbox_to_anchor=(1.0, -0.10), ncol=3,
              fontsize=8.5, framealpha=0.95, edgecolor="#888",
              title="H3 verdict (by 95% bootstrap CI)",
              title_fontsize=9)

    # "Anti-transfer" region label (axes coords, inside shaded left half, near bottom)
    ax.text(0.25, 0.0185, "Anti-transfer zone  (AUC < 0.5)",
            transform=ax.transAxes,
            fontsize=9, color="#a02020", ha="center", style="italic",
            fontweight="medium")

    plt.tight_layout()
    out_path = FIGURE_DIR / "xt_F15_two_continent_summary.png"
    plt.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  Wrote {out_path.name}")


    # =============================================================================
    # Fig 3b — Re-train RF on Tier B and predict on BRGM + NWIS for ROCs
    # =============================================================================
    print()
    print("=" * 72)
    print("Fig 3b: retraining RF + improving ROC plots")
    print("=" * 72)

    # ---- Tier B training cohort ----
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    TIER_B_FEATS_ENDPOINT = [f"{p}_dry" for p in COMMON_NON_AS]
    TIER_B_FEATS_DIR      = [f"{p}_wet" for p in COMMON_NON_AS]

    b = tier_b.copy()
    for col in TIER_B_FEATS_ENDPOINT + TIER_B_FEATS_DIR + ["As_dry", "As_wet"]:
        if col in b.columns:
            b[col] = pd.to_numeric(b[col], errors="coerce")

    # Match script 23: drop rows without As_dry (endpoint target) before training
    b_end = b.dropna(subset=["As_dry"]).copy()
    y_b_who = (b_end["As_dry"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_b_bd  = (b_end["As_dry"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    X_b_end = b_end[TIER_B_FEATS_ENDPOINT].to_numpy(dtype=float)

    # Match script 23: drop rows without dAs_dry_minus_wet for direction target
    if "dAs_dry_minus_wet" in b.columns:
        b_dir = b.dropna(subset=["dAs_dry_minus_wet"]).copy()
        delta_b = b_dir["dAs_dry_minus_wet"].to_numpy()
    else:
        b_dir = b.dropna(subset=["As_dry", "As_wet"]).copy()
        delta_b = (b_dir["As_dry"] - b_dir["As_wet"]).to_numpy()
    y_b_sign = (delta_b > 0).astype(int)
    X_b_dir = b_dir[TIER_B_FEATS_DIR].to_numpy(dtype=float)

    print(f"  Tier B endpoint:  X {X_b_end.shape}, prev WHO={y_b_who.mean():.3f}, BD={y_b_bd.mean():.3f}")
    print(f"  Tier B direction: X {X_b_dir.shape}, sign(ΔAs)+ share={y_b_sign.mean():.3f}")


    def fit_rf(X, y):
        imp = SimpleImputer(strategy="median").fit(X)
        rf = RandomForestClassifier(
            n_estimators=500, max_features="sqrt", min_samples_leaf=5,
            class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
        )
        rf.fit(imp.transform(X), y)
        return rf, imp


    print("\n  Training three RFs on Tier B ...")
    rf_who, imp_end_who = fit_rf(X_b_end, y_b_who)
    rf_bd,  imp_end_bd  = fit_rf(X_b_end, y_b_bd)
    rf_sign, imp_dir    = fit_rf(X_b_dir, y_b_sign)


    # ---- BRGM zero-shot ----
    print("  Predicting on BRGM ...")
    brgm = pd.read_parquet(BRGM_ADES)
    brgm["date"] = pd.to_datetime(brgm["date"])
    brgm["year"] = brgm["date"].dt.year
    brgm = brgm[brgm["country"] == "FR"].copy()

    EARLY_BR = brgm[(brgm["year"] >= 2010) & (brgm["year"] <= 2014)]
    LATE_BR  = brgm[(brgm["year"] >= 2018) & (brgm["year"] <= 2022)]


    def aggregate(window_df, params):
        agg = {p: "mean" for p in params + ["As"]}
        agg.update({"lat": "median", "lon": "median"})
        agg = {k: v for k, v in agg.items() if k in window_df.columns}
        return window_df.groupby("site_id").agg(agg).reset_index()


    early_br_agg = aggregate(EARLY_BR, COMMON_NON_AS)
    late_br_agg  = aggregate(LATE_BR,  COMMON_NON_AS)
    paired_br = early_br_agg.merge(late_br_agg, on=["site_id", "lat", "lon"],
                                    suffixes=("_early", "_late"), how="inner")
    paired_br = paired_br.dropna(subset=["As_early", "As_late"])

    X_br_end = np.zeros((len(paired_br), len(COMMON_NON_AS)), dtype=float)
    X_br_dir = np.zeros((len(paired_br), len(COMMON_NON_AS)), dtype=float)
    for ci, p in enumerate(COMMON_NON_AS):
        s_late = f"{p}_late"
        s_early = f"{p}_early"
        X_br_end[:, ci] = pd.to_numeric(paired_br[s_late], errors="coerce") \
                           if s_late in paired_br.columns else np.nan
        X_br_dir[:, ci] = pd.to_numeric(paired_br[s_early], errors="coerce") \
                           if s_early in paired_br.columns else np.nan
    y_br_who = (paired_br["As_late"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_br_bd  = (paired_br["As_late"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    delta_br = (paired_br["As_late"] - paired_br["As_early"]).to_numpy()
    y_br_sign = (delta_br > 0).astype(int)

    p_br_who  = rf_who.predict_proba(imp_end_who.transform(X_br_end))[:, 1]
    p_br_bd   = rf_bd.predict_proba(imp_end_bd.transform(X_br_end))[:, 1]
    p_br_sign = rf_sign.predict_proba(imp_dir.transform(X_br_dir))[:, 1]

    print(f"    BRGM n={len(paired_br):,}, "
          f"AUC(WHO)={roc_auc_score(y_br_who, p_br_who):.3f}, "
          f"AUC(BD)={roc_auc_score(y_br_bd, p_br_bd):.3f}, "
          f"AUC(dir)={roc_auc_score(y_br_sign, p_br_sign):.3f}")

    pd.DataFrame({
        "y_WHO": y_br_who, "p_WHO": p_br_who,
        "y_BD":  y_br_bd,  "p_BD":  p_br_bd,
        "y_dir": y_br_sign, "p_dir": p_br_sign,
    }).to_parquet(TABLE_DIR / "xt_T_brgm_predictions.parquet", index=False)


    # ---- NWIS zero-shot ----
    print("  Predicting on NWIS ...")
    NWIS_PARAM_MAP = {
        "Arsenic": "As", "Iron": "Fe", "Manganese": "Mn",
        "Phosphate": "PO4", "Phosphorus": "PO4",
        "Orthophosphate": "PO4",
        "pH": "pH", "Oxidation reduction potential (ORP)": "Eh",
        "Specific conductance": "EC",
        "Calcium": "Ca", "Magnesium": "Mg",
        "Sodium": "Na", "Potassium": "K",
    }

    nwis_files = sorted(glob.glob(str(NWIS_DIR / "*_results.parquet")))
    print(f"    found {len(nwis_files)} NWIS state files")

    dfs = []
    for f in nwis_files:
        try:
            d = pd.read_parquet(f)
            if len(d):
                dfs.append(d)
        except Exception as e:
            print(f"    skip {Path(f).name}: {e}")
    nwis = pd.concat(dfs, ignore_index=True)
    print(f"    total measurements: {len(nwis):,}")

    nwis["param"] = nwis["CharacteristicName"].map(NWIS_PARAM_MAP)
    nwis = nwis.dropna(subset=["param", "ResultMeasureValue"])
    nwis["value"] = pd.to_numeric(nwis["ResultMeasureValue"], errors="coerce")
    nwis = nwis.dropna(subset=["value"])

    # Match script 23: dissolved-fraction filter on As/Fe/Mn/majors/PO4
    DISSOLVED_PARAMS = {"As", "Fe", "Mn", "Ca", "Mg", "Na", "K", "PO4"}
    _mask = nwis["param"].isin(DISSOLVED_PARAMS)
    nwis = nwis[~_mask | (nwis["ResultSampleFractionText"] == "Dissolved")]

    nwis["date"] = pd.to_datetime(nwis["ActivityStartDate"], errors="coerce")
    nwis = nwis.dropna(subset=["date"])
    nwis["year"] = nwis["date"].dt.year

    # Match script 23: parse lat/lon from 15-digit USGS site ID, drop missing coords,
    # restrict to CONUS+AK+HI bbox.
    SITE_RE = re.compile(r"USGS-(\d{2})(\d{2})(\d{2})(\d{3})(\d{2})(\d{2})(\d{2})$")


    def _parse_lat_lon(site_id):
        m = SITE_RE.match(str(site_id))
        if not m:
            return (np.nan, np.nan)
        lat_d, lat_m, lat_s, lon_d, lon_m, lon_s, _seq = m.groups()
        lat = int(lat_d) + int(lat_m) / 60 + int(lat_s) / 3600
        lon = -(int(lon_d) + int(lon_m) / 60 + int(lon_s) / 3600)
        return (lat, lon)


    _uniq = nwis[["MonitoringLocationIdentifier"]].drop_duplicates()
    _uniq["lat"], _uniq["lon"] = zip(*[
        _parse_lat_lon(s) for s in _uniq["MonitoringLocationIdentifier"]
    ])
    _uniq = _uniq.dropna(subset=["lat", "lon"])
    _uniq = _uniq[(_uniq["lat"] >= 18) & (_uniq["lat"] <= 72)
                  & (_uniq["lon"] >= -180) & (_uniq["lon"] <= -65)]
    # State from first two chars after "USGS-" prefix is too crude; script 23 has
    # its own state mapping. For row count parity we only need lat/lon constraint.
    nwis = nwis.merge(_uniq, on="MonitoringLocationIdentifier", how="inner")

    EARLY_NW = nwis[(nwis["year"] >= 2010) & (nwis["year"] <= 2014)]
    LATE_NW  = nwis[(nwis["year"] >= 2018) & (nwis["year"] <= 2022)]


    def aggregate_nwis(window_df, params):
        # Match script 23: groupby-mean-unstack on params, then merge coord median back
        sub = window_df[window_df["param"].isin(params + ["As"])]
        pv = (sub.groupby(["MonitoringLocationIdentifier", "param"])["value"]
                  .mean().unstack("param").reset_index())
        coord = (window_df.groupby("MonitoringLocationIdentifier")[["lat", "lon"]]
                           .agg({"lat": "median", "lon": "median"}).reset_index())
        return pv.merge(coord, on="MonitoringLocationIdentifier", how="left")


    early_nw = aggregate_nwis(EARLY_NW, COMMON_NON_AS)
    late_nw  = aggregate_nwis(LATE_NW,  COMMON_NON_AS)
    paired_nw = early_nw.merge(late_nw, on=["MonitoringLocationIdentifier", "lat", "lon"],
                                suffixes=("_early", "_late"), how="inner")
    paired_nw = paired_nw.dropna(subset=["As_early", "As_late"])
    print(f"    paired NWIS sites: {len(paired_nw):,}")

    X_nw_end = np.zeros((len(paired_nw), len(COMMON_NON_AS)), dtype=float)
    X_nw_dir = np.zeros((len(paired_nw), len(COMMON_NON_AS)), dtype=float)
    for ci, p in enumerate(COMMON_NON_AS):
        s_late = f"{p}_late"
        s_early = f"{p}_early"
        X_nw_end[:, ci] = pd.to_numeric(paired_nw[s_late], errors="coerce") \
                           if s_late in paired_nw.columns else np.nan
        X_nw_dir[:, ci] = pd.to_numeric(paired_nw[s_early], errors="coerce") \
                           if s_early in paired_nw.columns else np.nan
    y_nw_who = (paired_nw["As_late"] > THRESHOLDS["WHO_10"]).astype(int).to_numpy()
    y_nw_bd  = (paired_nw["As_late"] > THRESHOLDS["BD_50"]).astype(int).to_numpy()
    delta_nw = (paired_nw["As_late"] - paired_nw["As_early"]).to_numpy()
    y_nw_sign = (delta_nw > 0).astype(int)

    p_nw_who  = rf_who.predict_proba(imp_end_who.transform(X_nw_end))[:, 1]
    p_nw_bd   = rf_bd.predict_proba(imp_end_bd.transform(X_nw_end))[:, 1]
    p_nw_sign = rf_sign.predict_proba(imp_dir.transform(X_nw_dir))[:, 1]

    print(f"    NWIS n={len(paired_nw):,}, "
          f"AUC(WHO)={roc_auc_score(y_nw_who, p_nw_who):.3f}, "
          f"AUC(BD)={roc_auc_score(y_nw_bd, p_nw_bd):.3f}, "
          f"AUC(dir)={roc_auc_score(y_nw_sign, p_nw_sign):.3f}")

    pd.DataFrame({
        "y_WHO": y_nw_who, "p_WHO": p_nw_who,
        "y_BD":  y_nw_bd,  "p_BD":  p_nw_bd,
        "y_dir": y_nw_sign, "p_dir": p_nw_sign,
    }).to_parquet(TABLE_DIR / "xt_T_nwis_predictions.parquet", index=False)


    # ---- Bootstrap AUC CIs ----
    def bootstrap_auc_ci(y, p, n_boot=1000, alpha=0.05, seed=42):
        if len(np.unique(y)) < 2:
            return np.nan, np.nan, np.nan
        rs = np.random.default_rng(seed)
        n = len(y)
        aucs = []
        for _ in range(n_boot):
            idx = rs.integers(0, n, n)
            ys, ps = y[idx], p[idx]
            if len(np.unique(ys)) < 2:
                continue
            aucs.append(roc_auc_score(ys, ps))
        aucs = np.array(aucs)
        auc_pt = roc_auc_score(y, p)
        lo = np.percentile(aucs, 100 * alpha / 2)
        hi = np.percentile(aucs, 100 * (1 - alpha / 2))
        return auc_pt, lo, hi


    # ---- ROC plotting helper ----
    def plot_roc_panel(ax, y, p, color, title, show_anti_shading=False):
        """One ROC subpanel with diagonal, optional below-diagonal shading,
        bootstrap-CI annotation, and clean styling."""
        # Below-diagonal shading
        if show_anti_shading:
            xs = np.linspace(0, 1, 100)
            ax.fill_between(xs, 0, xs, color=COLORS["anti_region"], alpha=0.5,
                            zorder=0, label="Anti-transfer region")

        # Diagonal (chance)
        ax.plot([0, 1], [0, 1], color=COLORS["chance_line"], lw=1.0,
                ls="--", zorder=1, label="Chance")

        if len(np.unique(y)) > 1:
            fpr, tpr, _ = roc_curve(y, p)
            auc, lo, hi = bootstrap_auc_ci(y, p, n_boot=1000, seed=RANDOM_SEED)
            ax.plot(fpr, tpr, lw=2.2, color=color, zorder=2)

            # AUC + CI annotation box in lower-right
            ann = f"AUC = {auc:.2f}\n95% CI [{lo:.2f}, {hi:.2f}]"
            ax.text(0.98, 0.04, ann, transform=ax.transAxes,
                    ha="right", va="bottom",
                    fontsize=10.5, color="#1a1a1a",
                    bbox=dict(facecolor="white", edgecolor="#888",
                              boxstyle="round,pad=0.4", linewidth=0.8))

        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_aspect("equal")
        ax.set_xlabel("False positive rate", fontsize=10)
        ax.set_ylabel("True positive rate", fontsize=10)
        ax.set_title(title, fontsize=11, color="#1a1a1a", fontweight="medium")
        ax.grid(True, alpha=0.25, linestyle=":", color="#bbbbbb")


    # ---- BRGM 3-panel ROC ----
    print("\n  Plotting BRGM ROCs ...")
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.6))
    plot_roc_panel(axes[0], y_br_who, p_br_who, COLORS["brgm"],
                   "BRGM — As exceedance at WHO 10 µg/L",
                   show_anti_shading=True)
    plot_roc_panel(axes[1], y_br_bd,  p_br_bd,  COLORS["brgm"],
                   "BRGM — As exceedance at BD 50 µg/L")
    plot_roc_panel(axes[2], y_br_sign, p_br_sign, COLORS["brgm"],
                   "BRGM — direction of ΔAs (sign)")

    # Suptitle omitted — caption carries it.
    plt.tight_layout()
    out_path = FIGURE_DIR / "xt_F05_brgm_fixed_roc.png"
    plt.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"    Wrote {out_path.name}")


    # ---- NWIS 3-panel ROC ----
    print("  Plotting NWIS ROCs ...")
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.6))
    plot_roc_panel(axes[0], y_nw_who, p_nw_who, COLORS["nwis"],
                   "NWIS — As exceedance at WHO 10 µg/L")
    plot_roc_panel(axes[1], y_nw_bd,  p_nw_bd,  COLORS["nwis"],
                   "NWIS — As exceedance at BD 50 µg/L")
    plot_roc_panel(axes[2], y_nw_sign, p_nw_sign, COLORS["nwis"],
                   "NWIS — direction of ΔAs (sign)")

    # Suptitle omitted — caption carries it.
    plt.tight_layout()
    out_path = FIGURE_DIR / "xt_F08_nwis_roc.png"
    plt.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"    Wrote {out_path.name}")


    print()
    print("=" * 72)
    print("DONE — improved Fig 3 panels written to output/figures/")
    print("=" * 72)


# ----------------------------------------------------------------------------
# Step 28 [withdrawn] — Figure restyle: DAGs
# source: scripts/28_paper4_dag_restyle.py
# ----------------------------------------------------------------------------
def step_28():
    """
    28_paper4_dag_restyle.py

    Restyle the two PCMCI DAGs (Fig 4 panel b in the rendered manuscript order)
    without modifying script 04. Reads the existing edge CSVs and re-renders
    ce_F01_seasonal_dag.png and ce_F02_decadal_dag.png with cleaner arrow geometry.

    Issues fixed vs script 04's draw_dag():
      * Edges separated into BACKBONE (cross-scale stable + into As/Fe/PO4) and
        CONTEXT (everything else). Backbone is bold/opaque, context is faded.
      * Alternating curved radii so paired edges don't stack.
      * Arrowheads cleared of node boundaries via min_source/target_margin.
      * In-figure title removed (caption-driven, NW convention).
      * Larger figure + larger nodes for readability at column width.
    """


    import warnings
    from pathlib import Path

    import matplotlib.pyplot as plt
    import networkx as nx
    import numpy as np
    import pandas as pd

    warnings.filterwarnings("ignore", category=UserWarning)

    # -- paths ---------------------------------------------------------------------
    # (uses module global ROOT)
    # (uses module global TABLE_DIR)
    FIG_DIR_OUT = FIGURE_DIR
    FIG_DIR_DRAFT = FIGURE_DIR

    # -- styling -------------------------------------------------------------------
    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 9,
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
    })

    VAR_BLOCK = {v: "redox" for v in ["As", "Fe", "Mn", "PO4", "pH", "Eh"]}
    VAR_BLOCK.update({v: "salinity" for v in ["Cl", "Na", "EC", "TDS"]})
    VAR_BLOCK.update({v: "anthropogenic" for v in ["HCO3", "SO4", "NO3"]})
    VAR_BLOCK.update({v: "buffer" for v in ["Ca", "Mg", "K"]})

    BLOCK_COLOR = {
        "redox":          "#c0392b",
        "salinity":       "#2980b9",
        "anthropogenic":  "#27ae60",
        "buffer":         "#e67e22",
    }

    AS_EDGE = "#b22222"       # Tier 1: edges INTO As (H1 backbone)
    STABLE_EDGE = "#d35400"   # Tier 2: strong cross-scale-stable edges
    CONTEXT_EDGE = "#000000"  # Tier 3: everything else (black, semi-transparent)

    STABLE_R_MIN = 0.40       # Tier-2 inclusion: |r|>=this AND cross-scale stable


    def block_layout(vars_):
        """4-block layout: redox top, salinity left, anthro right, buffer bottom."""
        pos = {}
        blocks = {k: [] for k in BLOCK_COLOR}
        for v in vars_:
            blocks[VAR_BLOCK[v]].append(v)

        # redox row (top)
        for i, v in enumerate(blocks["redox"]):
            pos[v] = (i - (len(blocks["redox"]) - 1) / 2, 1.8)
        # salinity column (left)
        for i, v in enumerate(blocks["salinity"]):
            pos[v] = (-3.0, -i + (len(blocks["salinity"]) - 1) / 2)
        # anthropogenic column (right)
        for i, v in enumerate(blocks["anthropogenic"]):
            pos[v] = (3.0, -i + (len(blocks["anthropogenic"]) - 1) / 2)
        # buffer row (bottom)
        for i, v in enumerate(blocks["buffer"]):
            pos[v] = (i - (len(blocks["buffer"]) - 1) / 2, -1.8)
        return pos


    def classify_edges(edges_df, stable_set):
        """Return (as_df, stable_df, context_df).

        Tier 1 (as_df): edges INTO As (H1 backbone).
        Tier 2 (stable_df): cross-scale-stable edges with |r|>=STABLE_R_MIN, excl. As.
        Tier 3 (context_df): everything else.
        """
        rows_as, rows_stable, rows_ctx = [], [], []
        for _, r in edges_df.iterrows():
            if r["child"] == "As":
                rows_as.append(r)
            elif (r["parent"], r["child"]) in stable_set \
                    and abs(r["partial_corr"]) >= STABLE_R_MIN:
                rows_stable.append(r)
            else:
                rows_ctx.append(r)
        return (pd.DataFrame(rows_as),
                pd.DataFrame(rows_stable),
                pd.DataFrame(rows_ctx))


    def draw_edges(G, pos, ax, color_map, width_map, alpha, *, curved_sign):
        """Draw edges with alternating curve radii by parent/child hash.

        curved_sign: +1 or -1 toggles which bundle uses positive rad. Calling
        twice with opposite signs on two edge groups guarantees backbone and
        context edges curve in opposite directions, reducing overlap.
        """
        for (u, v) in G.edges():
            # alternate radius by edge identity so parallel arrows separate
            rad = 0.22 * curved_sign * (1 if (hash((u, v)) % 2 == 0) else -1)
            nx.draw_networkx_edges(
                G, pos,
                edgelist=[(u, v)],
                width=width_map[(u, v)],
                edge_color=[color_map[(u, v)]],
                alpha=alpha,
                arrows=True,
                arrowstyle="-|>",
                arrowsize=14,
                connectionstyle=f"arc3,rad={rad:.3f}",
                min_source_margin=14,
                min_target_margin=14,
                ax=ax,
            )


    def render_dag(edges_df, vars_, stable_set, out_paths):
        as_df, stable_df, context_df = classify_edges(edges_df, stable_set)
        pos = block_layout(vars_)

        fig, ax = plt.subplots(figsize=(8.0, 5.4))

        G_nodes = nx.DiGraph()
        G_nodes.add_nodes_from(vars_)

        node_colors = [BLOCK_COLOR[VAR_BLOCK[v]] for v in vars_]
        nx.draw_networkx_nodes(
            G_nodes, pos,
            nodelist=vars_,
            node_color=node_colors,
            node_size=1100,
            edgecolors="white",
            linewidths=1.6,
            alpha=0.95,
            ax=ax,
        )
        nx.draw_networkx_labels(
            G_nodes, pos,
            labels={v: v for v in vars_},
            font_size=8.5,
            font_weight="bold",
            font_color="white",
            ax=ax,
        )

        # --- Tier 3: context edges (faded grey) ---
        if len(context_df):
            G_ctx = nx.DiGraph()
            for v in vars_:
                G_ctx.add_node(v)
            for _, r in context_df.iterrows():
                G_ctx.add_edge(r["parent"], r["child"],
                               weight=abs(r["partial_corr"]))
            ws = [G_ctx[u][v]["weight"] for u, v in G_ctx.edges()]
            wmax = max(ws) if ws else 1.0
            color_map = {(u, v): CONTEXT_EDGE for u, v in G_ctx.edges()}
            width_map = {(u, v): 0.4 + 0.5 * (G_ctx[u][v]["weight"] / wmax)
                         for u, v in G_ctx.edges()}
            draw_edges(G_ctx, pos, ax, color_map, width_map,
                       alpha=0.32, curved_sign=-1)

        # --- Tier 2: strong cross-scale-stable edges (orange) ---
        if len(stable_df):
            G_st = nx.DiGraph()
            for v in vars_:
                G_st.add_node(v)
            for _, r in stable_df.iterrows():
                G_st.add_edge(r["parent"], r["child"],
                              weight=abs(r["partial_corr"]))
            ws = [G_st[u][v]["weight"] for u, v in G_st.edges()]
            wmax = max(ws) if ws else 1.0
            color_map = {(u, v): STABLE_EDGE for u, v in G_st.edges()}
            width_map = {(u, v): 1.4 + 1.8 * (G_st[u][v]["weight"] / wmax)
                         for u, v in G_st.edges()}
            draw_edges(G_st, pos, ax, color_map, width_map,
                       alpha=0.80, curved_sign=+1)

        # --- Tier 1: edges INTO As (bold red, drawn last so on top) ---
        if len(as_df):
            G_as = nx.DiGraph()
            for v in vars_:
                G_as.add_node(v)
            for _, r in as_df.iterrows():
                G_as.add_edge(r["parent"], r["child"],
                              weight=abs(r["partial_corr"]))
            color_map = {(u, v): AS_EDGE for u, v in G_as.edges()}
            width_map = {(u, v): 3.0 + 3.0 * G_as[u][v]["weight"]
                         for u, v in G_as.edges()}
            draw_edges(G_as, pos, ax, color_map, width_map,
                       alpha=0.95, curved_sign=+1)

        # --- legend ---
        node_handles = [
            plt.Line2D([0], [0], marker="o", color="w",
                       markerfacecolor=col, markersize=10, label=blk.capitalize())
            for blk, col in BLOCK_COLOR.items()
        ]
        edge_handles = [
            plt.Line2D([0], [0], color=AS_EDGE,      lw=3.2, label="Edge into As (H1)"),
            plt.Line2D([0], [0], color=STABLE_EDGE,  lw=2.4,
                       label=f"Cross-scale stable (|r|≥{STABLE_R_MIN:.2f})"),
            plt.Line2D([0], [0], color=CONTEXT_EDGE, lw=1.0, alpha=0.55,
                       label="Other surviving edge ($\\alpha=0.01$)"),
        ]
        leg = ax.legend(
            handles=node_handles + edge_handles,
            loc="lower left",
            fontsize=7.5,
            frameon=True,
            framealpha=0.92,
            ncol=2,
            handlelength=1.6,
            columnspacing=0.9,
            borderpad=0.4,
        )
        leg.get_frame().set_edgecolor("#cccccc")

        ax.set_axis_off()
        ax.margins(x=0.10, y=0.18)
        plt.tight_layout()

        for p in out_paths:
            plt.savefig(p)
        plt.close()


    # -- main ----------------------------------------------------------------------
    def main():
        edges_seas = pd.read_csv(TABLE_DIR / "ce_T01_seasonal_dag_edges.csv")
        edges_deca = pd.read_csv(TABLE_DIR / "ce_T02_decadal_dag_edges.csv")

        # variables surviving in each scale (union, preserving block order)
        vars_all = ["Fe", "Mn", "PO4", "pH", "Eh", "As",
                    "Cl", "Na", "EC", "TDS",
                    "HCO3", "SO4", "NO3",
                    "Ca", "Mg", "K"]
        present_seas = set(edges_seas["parent"]).union(edges_seas["child"])
        present_deca = set(edges_deca["parent"]).union(edges_deca["child"])
        vars_seas = [v for v in vars_all if v in present_seas]
        vars_deca = [v for v in vars_all if v in present_deca]

        # cross-scale-stable edges
        set_seas = set(zip(edges_seas["parent"], edges_seas["child"]))
        set_deca = set(zip(edges_deca["parent"], edges_deca["child"]))
        stable = set_seas & set_deca
        print(f"backbone: {len(stable)} cross-scale stable edges")
        print(f"  seasonal: {len(edges_seas)} edges total")
        print(f"  decadal:  {len(edges_deca)} edges total")

        print("rendering seasonal DAG...")
        render_dag(
            edges_seas, vars_seas, stable,
            out_paths=[
                FIG_DIR_OUT / "ce_F01_seasonal_dag.png",
                FIG_DIR_DRAFT / "ce_F01_seasonal_dag.png",
            ],
        )
        print("rendering decadal DAG...")
        render_dag(
            edges_deca, vars_deca, stable,
            out_paths=[
                FIG_DIR_OUT / "ce_F02_decadal_dag.png",
                FIG_DIR_DRAFT / "ce_F02_decadal_dag.png",
            ],
        )
        print("done.")


    if True:
        main()


# ----------------------------------------------------------------------------
# Step 29 [withdrawn] — Figure restyle: PHREEQC paired-SI lollipop
# source: scripts/29_paper4_phreeqc_lollipop.py
# ----------------------------------------------------------------------------
def step_29():
    """
    29_paper4_phreeqc_lollipop.py

    Regenerate Fig 5 panel (a) — ph_F02_paired_si_changes.png — as a
    horizontal lollipop chart of decadal median ΔSI with bootstrap 95% CI
    for 4 hero minerals (Hydroxyapatite, Calcite, Fe(OH)3(a), Halite).

    Replaces the previous 4x2 small-multiple bar grid of 8 minerals.
    Drops seasonal column (decadal-only headline).
    The remaining 4 minerals + the seasonal column move to Extended Data.

    Pattern mirrors scripts 27 / 28: fresh script, leaves the original
    generator (07_phreeqc_speciation.py) untouched.
    """


    from pathlib import Path

    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from scipy import stats

    # -- paths ---------------------------------------------------------------------
    # (uses module global ROOT)
    PARQ = PROCESSED_DIR / "all_phreeqc_si_long.parquet"
    FIG_DIR_OUT = FIGURE_DIR
    FIG_DIR_DRAFT = FIGURE_DIR

    # -- config --------------------------------------------------------------------
    HERO_MINERALS = [
        ("Hydroxyapatite", "Hydroxyapatite"),
        ("Calcite",        "Calcite"),
        ("Fe(OH)3(a)",     "Fe(OH)$_3$(a)"),
        ("Halite",         "Halite"),
    ]
    EPOCH_OLD = "2012_2013"
    EPOCH_NEW = "2021_dry"
    TIER = "C"

    N_BOOT = 5000
    RNG_SEED = 20260514

    POS_COLOR = "#b22222"   # increase (mineral becoming more saturated)
    NEG_COLOR = "#2c5f8d"   # decrease (mineral becoming less saturated)
    GREY = "#7f8c8d"
    ZERO_LINE = "#7f7f7f"

    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 10,
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
    })


    def bootstrap_median_ci(x: np.ndarray, n_boot: int = N_BOOT,
                            alpha: float = 0.05, rng=None):
        rng = rng or np.random.default_rng(RNG_SEED)
        n = len(x)
        boots = np.empty(n_boot)
        for i in range(n_boot):
            idx = rng.integers(0, n, size=n)
            boots[i] = np.median(x[idx])
        lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
        return float(lo), float(hi)


    def sig_marker(p: float) -> str:
        if p < 0.001: return "***"
        if p < 0.01:  return "**"
        if p < 0.05:  return "*"
        return "n.s."


    # -- load & pair ---------------------------------------------------------------
    df = pd.read_parquet(PARQ)
    df = df[df["Tier"] == TIER].copy()
    old = df[df["Epoch"] == EPOCH_OLD].set_index("ID_norm_p4")
    new = df[df["Epoch"] == EPOCH_NEW].set_index("ID_norm_p4")
    common = sorted(set(old.index) & set(new.index))

    rng = np.random.default_rng(RNG_SEED)
    results = []
    for key, label in HERO_MINERALS:
        col = f"SI_{key}"
        if col not in old.columns or col not in new.columns:
            raise KeyError(f"missing {col}")
        paired_old = old.loc[common, col]
        paired_new = new.loc[common, col]
        diff = (paired_new - paired_old).dropna().to_numpy()
        n = len(diff)
        med = float(np.median(diff))
        lo, hi = bootstrap_median_ci(diff, rng=rng)
        try:
            _, p = stats.wilcoxon(diff, alternative="two-sided",
                                  zero_method="wilcox")
        except ValueError:
            p = 1.0
        results.append({
            "key": key, "label": label, "n": n,
            "median": med, "ci_lo": lo, "ci_hi": hi,
            "p": float(p), "sig": sig_marker(float(p)),
        })

    R = pd.DataFrame(results)
    print(R[["label", "n", "median", "ci_lo", "ci_hi", "p", "sig"]].to_string(index=False))


    # -- render --------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7.4, 3.4))

    y = np.arange(len(R))[::-1]   # top mineral plotted on top
    for yi, (_, r) in zip(y, R.iterrows()):
        color = POS_COLOR if r["median"] >= 0 else NEG_COLOR
        # zero-stem
        ax.hlines(yi, 0, r["median"], color=color, lw=2.2, alpha=0.9, zorder=2)
        # CI whisker
        ax.hlines(yi, r["ci_lo"], r["ci_hi"], color=color, lw=1.0, alpha=0.65, zorder=2)
        # CI caps
        cap = 0.16
        ax.vlines([r["ci_lo"], r["ci_hi"]], yi - cap, yi + cap,
                  color=color, lw=1.0, alpha=0.65, zorder=2)
        # median dot
        ax.scatter([r["median"]], [yi], s=120, color=color,
                   edgecolor="white", linewidth=1.2, zorder=3)
        # value + sig label
        align = "left" if r["median"] >= 0 else "right"
        pad = 0.07 if r["median"] >= 0 else -0.07
        txt = f"  {r['median']:+.2f}  {r['sig']}" if r["median"] >= 0 \
              else f"{r['sig']}  {r['median']:+.2f}  "
        ax.text(max(r["ci_hi"], r["median"]) + 0.08 if r["median"] >= 0
                else min(r["ci_lo"], r["median"]) - 0.08,
                yi, txt, va="center", ha=align, fontsize=9.5, color="#333333")

    ax.axvline(0, color=ZERO_LINE, lw=0.9, linestyle="--", alpha=0.7, zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['label']}\n(n={r['n']})" for _, r in R.iterrows()],
                       fontsize=9.5)
    ax.set_xlabel(r"Decadal $\Delta$SI  (SI$_{2021}$ $-$ SI$_{2012}$)")

    # x-axis padding
    xs = np.concatenate([R["ci_lo"].values, R["ci_hi"].values, R["median"].values, [0]])
    xpad = 0.25 * (xs.max() - xs.min())
    ax.set_xlim(xs.min() - xpad, xs.max() + xpad)
    ax.set_ylim(-0.6, len(R) - 0.4)

    # annotation: direction interpretation
    ax.text(0.99, 0.04, "← decrease    increase →",
            transform=ax.transAxes, ha="right", va="bottom",
            fontsize=8.5, color=GREY, style="italic")

    plt.tight_layout()
    for p in (FIG_DIR_OUT / "ph_F02_paired_si_changes.png",
              FIG_DIR_DRAFT / "ph_F02_paired_si_changes.png"):
        plt.savefig(p)
    plt.close()
    print("saved:")
    print(f"  {FIG_DIR_OUT/'ph_F02_paired_si_changes.png'}")
    print(f"  {FIG_DIR_DRAFT/'ph_F02_paired_si_changes.png'}")


# ----------------------------------------------------------------------------
# Step 30 [withdrawn] — Figure restyle: merged Fig 2
# source: scripts/30_paper4_merged_fig2.py
# ----------------------------------------------------------------------------
def step_30():
    """
    30_paper4_merged_fig2.py

    Merge the previous Fig 2 (BRGM portfolio mismatch, xt_F13_attribution_comparison)
    and the previous Fig 3 (2030 status-quo projection, pj_F06_top_decile_per_zone)
    into a single two-panel figure.

    Panel (a) — Cross-basin: portfolio mismatch.
        Diverging horizontal bar chart. Features on y-axis sorted by max |partial-r|.
        Bangladesh pooled PCMCI |partial-r| extends LEFT (red).
        BRGM pooled PCMCI |partial-r| extends RIGHT (blue).
        Triangle markers flag features that Bangladesh-RF puts in its
        cross-region top-3 SHAP when zero-shot to BRGM — making the
        mis-application visible (PO4 has a triangle but no blue bar = key failure).

    Panel (b) — Within-basin: 2030 status-quo top-decile projection per zone.
        Grouped bars: observed 2021 exceedance rate vs share of zone wells in
        the 2030 projected top decile, for WHO 10 ug/L and Bangladesh 50 ug/L.

    Output: out/figures/xt_F13_attribution_comparison.png is REPLACED with
    the merged file. The old pj_F06 file is left in place for reference but
    unused in the manuscript after the merge.
    """


    from pathlib import Path

    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec
    import numpy as np
    import pandas as pd

    # -- paths ---------------------------------------------------------------------
    # (uses module global ROOT)
    # (uses module global TABLE_DIR)
    FIG_DIR_OUT = FIGURE_DIR
    FIG_DIR_DRAFT = FIGURE_DIR

    # -- styling -------------------------------------------------------------------
    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 9.5,
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
    })

    BD_COLOR = "#b22222"      # Bangladesh — red (left)
    BRGM_COLOR = "#2c5f8d"    # BRGM — blue (right)
    ZERO_LINE = "#777777"

    OBS_COLOR = "#9aa0a6"     # observed 2021
    TOP_DECILE = "#b22222"    # 2030 top-decile share

    # -- load data -----------------------------------------------------------------
    brgm = pd.read_csv(TABLE_DIR / "xt_T12_brgm_pcmci_as_parents.csv")
    brgm = brgm.rename(columns={"partial_corr": "r_brgm", "p_value": "p_brgm"})

    # Bangladesh: ce_T01 (seasonal, n=866) has the pooled As-parents
    bd = pd.read_csv(TABLE_DIR / "ce_T01_seasonal_dag_edges.csv")
    bd = bd[bd["child"] == "As"].rename(columns={"partial_corr": "r_bd",
                                                  "p_value": "p_bd"})

    # Bangladesh-RF SHAP top-3 features when zero-shot to BRGM regions
    shap = pd.read_csv(TABLE_DIR / "xt_T13_brgm_shap_top_features.csv")
    rf_top3 = set(shap.loc[shap["rank"] <= 3, "feature"].unique())
    print(f"BD-RF top-3 features on BRGM zero-shot (union): {sorted(rf_top3)}")

    # Build the panel-a frame
    features = ["Ca", "HCO3", "Na", "Fe", "SO4", "Mn", "EC", "Mg",
                "PO4", "K", "pH", "Eh", "NO3", "Cl"]
    rows = []
    for f in features:
        b_row = bd[bd["parent"] == f]
        g_row = brgm[brgm["parent"] == f]
        r_bd = float(b_row["r_bd"].iloc[0]) if len(b_row) else 0.0
        r_brgm = float(g_row["r_brgm"].iloc[0]) if len(g_row) else 0.0
        sig_brgm = bool(g_row["significant_at_0.01"].iloc[0]) if len(g_row) else False
        rows.append({"feature": f, "r_bd": r_bd, "r_brgm": r_brgm,
                     "sig_brgm": sig_brgm, "rf_top3": f in rf_top3})
    A = pd.DataFrame(rows)
    A["sort_key"] = np.maximum(np.abs(A["r_bd"]), np.abs(A["r_brgm"]))
    A = A.sort_values("sort_key", ascending=True).reset_index(drop=True)
    print(A.to_string())

    # Panel-b: pj_T06
    P = pd.read_csv(TABLE_DIR / "pj_T06_per_zone_ranking.csv")
    P["zone_label"] = P["zone"].map({
        "Z1_Ganges_Tidal": "Z1\nGanges Tidal",
        "Z2_Meghna_Estuarine": "Z2\nMeghna Estuarine",
        "Z3_Chittagong_Coastal": "Z3\nChittagong",
    })


    # -- render --------------------------------------------------------------------
    fig = plt.figure(figsize=(11.2, 6.6))
    gs = GridSpec(nrows=2, ncols=2, figure=fig,
                  height_ratios=[1.0, 0.95], width_ratios=[1, 1],
                  hspace=0.55, wspace=0.30)

    # -- Panel (a): diverging portfolio bars ---------------------------------------
    ax_a = fig.add_subplot(gs[0, :])

    y = np.arange(len(A))
    bar_h = 0.62
    # Hatches added on top of fill colour so panels remain readable in
    # print/greyscale and meet pattern-encoding requirement.
    HATCH_BD = "|||"         # Bangladesh PCMCI -> vertical lines
    HATCH_BRGM_SIG = "......"  # BRGM PCMCI significant -> very dense small dots
    HATCH_BRGM_NS = "...."     # BRGM PCMCI n.s. -> medium dots
    # Bangladesh bars to the LEFT (negative direction)
    ax_a.barh(y, -np.abs(A["r_bd"]), height=bar_h,
              color=BD_COLOR, alpha=0.92, edgecolor="white", linewidth=0.6,
              hatch=HATCH_BD,
              label="Bangladesh PCMCI (Tier B, n=866)")
    # BRGM bars to the RIGHT
    ax_a.barh(y, np.abs(A["r_brgm"]), height=bar_h,
              color=BRGM_COLOR, alpha=0.92, edgecolor="white", linewidth=0.6,
              hatch=HATCH_BRGM_SIG,
              label="BRGM PCMCI (France paired, n=17,938)")
    # Non-significant BRGM: dot-hatched, lighter, draws OVER the
    # horizontal-hatch significant bar to differentiate the two states.
    nonsig = A[~A["sig_brgm"] & (np.abs(A["r_brgm"]) > 0)]
    if len(nonsig):
        for _, r in nonsig.iterrows():
            yi = A.index[A["feature"] == r["feature"]][0]
            ax_a.barh(yi, abs(r["r_brgm"]), height=bar_h,
                      color="white", edgecolor=BRGM_COLOR, linewidth=0.8,
                      hatch=HATCH_BRGM_NS, alpha=0.55)

    # value labels at end of each bar
    for i, r in A.iterrows():
        if abs(r["r_bd"]) > 0:
            ax_a.text(-abs(r["r_bd"]) - 0.015, i, f"{r['r_bd']:+.2f}",
                      ha="right", va="center", fontsize=8.5, color="#333333")
        if abs(r["r_brgm"]) > 0:
            ax_a.text(abs(r["r_brgm"]) + 0.015, i, f"{r['r_brgm']:+.2f}",
                      ha="left", va="center", fontsize=8.5, color="#333333")

    # RF mis-application markers (triangle on the BRGM side at x = ~0)
    for i, r in A.iterrows():
        if r["rf_top3"]:
            # Triangle slightly to right of zero on BRGM side, vertically centred
            ax_a.scatter(0.02, i, marker=">", s=85,
                         color="#f1c40f", edgecolor="#7e5d00",
                         linewidth=0.8, zorder=5)

    ax_a.axvline(0, color=ZERO_LINE, lw=0.9, alpha=0.7)
    ax_a.set_yticks(y)
    ax_a.set_yticklabels(A["feature"])
    ax_a.set_xlabel(r"|partial $r$|  (Bangladesh $\leftarrow$    $\rightarrow$ BRGM)")

    # symmetric x-limits
    xmax = max(abs(A["r_bd"]).max(), abs(A["r_brgm"]).max())
    ax_a.set_xlim(-xmax * 1.30, xmax * 1.30)
    # show absolute values on x-axis
    ax_a.set_xticks([-0.5, -0.3, -0.1, 0, 0.1, 0.3, 0.5])
    ax_a.set_xticklabels(["0.5", "0.3", "0.1", "0", "0.1", "0.3", "0.5"])

    # top labels for direction (Bangladesh / BRGM)
    ax_a.text(-xmax * 1.25, len(A) - 0.4, "Bangladesh",
              ha="left", va="bottom", fontsize=10, fontweight="bold", color=BD_COLOR)
    ax_a.text(xmax * 1.25, len(A) - 0.4, "BRGM (France)",
              ha="right", va="bottom", fontsize=10, fontweight="bold", color=BRGM_COLOR)

    # legend (custom)
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    legend_handles = [
        Patch(facecolor=BD_COLOR, hatch=HATCH_BD, edgecolor="white",
              label="Bangladesh PCMCI"),
        Patch(facecolor=BRGM_COLOR, hatch=HATCH_BRGM_SIG, edgecolor="white",
              label="BRGM PCMCI ($p<0.01$)"),
        Patch(facecolor="white", edgecolor=BRGM_COLOR, hatch=HATCH_BRGM_NS,
              label="BRGM PCMCI (n.s.)"),
        Line2D([0], [0], marker=">", color="w",
               markerfacecolor="#f1c40f", markeredgecolor="#7e5d00",
               markersize=10,
               label="Bangladesh-RF top-3 SHAP on BRGM"),
    ]
    ax_a.legend(handles=legend_handles, loc="lower left",
                fontsize=8.5, frameon=True, framealpha=0.95, ncol=2,
                handlelength=1.6, columnspacing=1.2, borderpad=0.5)

    # -- Panel (b): 2030 top-decile projection -------------------------------------
    ax_b1 = fig.add_subplot(gs[1, 0])
    ax_b2 = fig.add_subplot(gs[1, 1])

    HATCH_OBS = "..."        # observed 2021 -> dots
    HATCH_PROJ = "xxxxx"     # share in 2030 top decile -> dense crosshatch

    def plot_projection(ax, obs_col, share_col, ncol, title):
        x = np.arange(len(P))
        w = 0.36
        ax.bar(x - w / 2, P[obs_col], width=w, color=OBS_COLOR,
               edgecolor="white", linewidth=0.6, hatch=HATCH_OBS,
               label="Observed 2021")
        ax.bar(x + w / 2, P[share_col], width=w, color=TOP_DECILE,
               edgecolor="white", linewidth=0.6, hatch=HATCH_PROJ,
               label="Share in 2030 top decile")
        # n labels on red bars
        for xi, (_, r) in zip(x, P.iterrows()):
            ax.text(xi + w / 2, r[share_col] + 0.012,
                    f"n={int(r[ncol])}", ha="center", va="bottom",
                    fontsize=8.5, color="#333333")
        ax.set_xticks(x)
        ax.set_xticklabels(P["zone_label"], fontsize=9)
        ax.set_ylabel("fraction of zone wells")
        ax.set_ylim(0, max(P[obs_col].max(), P[share_col].max()) * 1.30)
        ax.set_title(title, fontsize=10)

    plot_projection(ax_b1,
                    obs_col="obs_2021_WHO_10_rate",
                    share_col="share_in_top_decile_WHO_10",
                    ncol="n_in_top_decile_WHO_10",
                    title=r"WHO 10 $\mu$g/L")
    plot_projection(ax_b2,
                    obs_col="obs_2021_BD_50_rate",
                    share_col="share_in_top_decile_BD_50",
                    ncol="n_in_top_decile_BD_50",
                    title=r"Bangladesh 50 $\mu$g/L")
    ax_b1.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.95)


    plt.tight_layout()

    out_paths = [
        FIG_DIR_OUT / "xt_F13_attribution_comparison.png",
        FIG_DIR_DRAFT / "xt_F13_attribution_comparison.png",
    ]
    for p in out_paths:
        plt.savefig(p)
    plt.close()
    print("saved:")
    for p in out_paths:
        print(f"  {p}")


# ----------------------------------------------------------------------------
# Step 31 [withdrawn] — Figure restyle: two-continent summary
# source: scripts/31_paper4_two_continent_restyle.py
# ----------------------------------------------------------------------------
def step_31():
    """
    31_paper4_two_continent_restyle.py

    Re-render xt_F15_two_continent_summary.png (Fig 3a in the manuscript:
    the bar chart with green/red regime AUCs) with two visual tweaks:

      * Green palette (positive_strong, positive_weak) -> dark-blue palette.
      * Chance line at AUC=0.5: black solid -> grey dotted.

    The script reads the already-computed AUC tables (xt_T10, xt_T16) and
    the COLORS dict from script 27, so the RF retraining in script 27 does
    not have to be re-run. Output is written to both:
      output/figures/xt_F15_two_continent_summary.png
      Draft/SubmissionV1/figures/xt_F15_two_continent_summary.png
    """


    from pathlib import Path

    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from matplotlib.patches import Patch

    # -- paths ---------------------------------------------------------------------
    # (uses module global ROOT)
    # (uses module global TABLE_DIR)
    FIG_DIR_OUT = FIGURE_DIR
    FIG_DIR_DRAFT = FIGURE_DIR

    # -- palette -------------------------------------------------------------------
    COLORS = {
        "positive_strong": "#1f3a7a",   # dark blue (was green #2c7a4b)
        "positive_weak":   "#6f8fc4",   # lighter blue (was light green #7fb88a)
        "chance":          "#9e9e9e",
        "anti_weak":       "#e08a78",
        "anti_strong":     "#b03a2e",
        "chance_line":     "#808080",   # grey (was near-black #404040)
        "anti_region":     "#fcdada",
    }


    # One-to-one hatch ↔ verdict mapping (added on top of colour fill so the
    # panel reads correctly in both colour and greyscale prints).
    HATCH = {
        "positive_strong": "|||",   # vertical lines
        "positive_weak":   "---",   # horizontal lines
        "chance":          "...",   # dots
        "anti_weak":       "OO",    # circles
        "anti_strong":     "///",   # diagonal lines (dashed)
    }


    def verdict_color(auc, ci_lo, ci_hi):
        if ci_lo > 0.5:
            return COLORS["positive_strong"], HATCH["positive_strong"], "Positive (CI > chance)"
        if ci_hi < 0.5:
            return COLORS["anti_strong"], HATCH["anti_strong"], "Anti-transfer (CI < chance)"
        if auc > 0.55:
            return COLORS["positive_weak"], HATCH["positive_weak"], "Positive point, wide CI"
        if auc < 0.45:
            return COLORS["anti_weak"], HATCH["anti_weak"], "Anti point, wide CI"
        return COLORS["chance"], HATCH["chance"], "At chance / underpowered"


    # -- load AUC tables -----------------------------------------------------------
    nwis_df = pd.read_csv(TABLE_DIR / "xt_T10_nwis_regime_stratified_auc.csv")
    nwis_df = nwis_df[nwis_df["regime"].astype(str) != "Other"].copy()
    nwis_df = nwis_df.dropna(subset=["auc_WHO_10"])

    NWIS_LABEL_MAP = {
        "Lower_Mississippi_Alluvial": "Lower Mississippi Alluvial",
        "Atlantic_Gulf_Coastal_Plain": "Atlantic & Gulf Coastal Plain",
        "Glaciated_Northern": "Glaciated Northern",
        "High_Plains": "High Plains semi-arid alluvial",
        "Basin_Range_Western": "Basin & Range Western",
    }

    rows = []
    for _, r in nwis_df.iterrows():
        rows.append({
            "continent": "NA",
            "regime": NWIS_LABEL_MAP.get(r["regime"], str(r["regime"])),
            "n": int(r["n"]),
            "auc": float(r["auc_WHO_10"]),
            "ci_lo": float(r["ci_lo_WHO_10"]),
            "ci_hi": float(r["ci_hi_WHO_10"]),
        })

    brgm_df = pd.read_csv(TABLE_DIR / "xt_T16_brgm_regime_stratified_auc.csv")
    brgm_df = brgm_df.dropna(subset=["auc_WHO_10"])
    brgm_df = brgm_df[~brgm_df["region"].isin(["Other_Metro", "Other"])].copy()
    BRGM_LABEL_MAP = {
        "Loire_Estuary": "Loire Estuary",
        "Gironde": "Gironde Estuary",
        "France_Holocene_Alluvial_pooled": "France Holocene Alluvial (pooled)",
        "Paris_Basin": "Paris Basin (carbonate)",
        "Rhone_Delta": "Rhône Delta",
        "Languedoc_Carbonate": "Languedoc carbonate",
    }
    for _, r in brgm_df.iterrows():
        rows.append({
            "continent": "EU",
            "regime": BRGM_LABEL_MAP.get(r["region"], str(r["region"])),
            "n": int(r["n"]),
            "auc": float(r["auc_WHO_10"]),
            "ci_lo": float(r["ci_lo_WHO_10"]),
            "ci_hi": float(r["ci_hi_WHO_10"]),
        })

    df3a = pd.DataFrame(rows).sort_values("auc", ascending=False).reset_index(drop=True)
    df3a["color"], df3a["hatch"], df3a["verdict"] = zip(*[
        verdict_color(r.auc, r.ci_lo, r.ci_hi) for r in df3a.itertuples()
    ])
    print(df3a.round(3).to_string(index=False))


    # -- render --------------------------------------------------------------------
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
        "xtick.color": "#333333",
        "ytick.color": "#333333",
    })

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.axvspan(0.0, 0.5, color=COLORS["anti_region"], alpha=0.35, zorder=0)

    y_pos = np.arange(len(df3a))
    err_lo = df3a["auc"] - df3a["ci_lo"]
    err_hi = df3a["ci_hi"] - df3a["auc"]

    # Bars drawn one at a time so each can carry its own hatch pattern;
    # error bars handled in a single errorbar() call for speed.
    for yi, row in zip(y_pos, df3a.itertuples()):
        ax.barh(yi, row.auc,
                color=row.color,
                edgecolor="#222222",
                linewidth=0.9,
                hatch=row.hatch,
                alpha=0.92,
                zorder=2)
    ax.errorbar(df3a["auc"], y_pos,
                xerr=[err_lo, err_hi],
                fmt="none",
                ecolor="#222222",
                elinewidth=1.3,
                capsize=4,
                zorder=3)

    # Chance line: grey, dotted
    ax.axvline(0.5, color=COLORS["chance_line"], ls=":", lw=1.1, zorder=3,
               label="Chance (AUC = 0.5)")

    labels = [f"[{row.continent}]  {row.regime}\n    n = {row.n:,}"
              for row in df3a.itertuples()]
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.5)
    ax.invert_yaxis()

    ax.set_xlim(0, 1)
    ax.set_xlabel("Zero-shot transfer AUC at WHO 10 µg/L",
                  fontsize=11, color="#222222")
    ax.set_xticks([0.0, 0.25, 0.5, 0.75, 1.0])

    for i, row in enumerate(df3a.itertuples()):
        auc_str = f"{row.auc:.2f} [{row.ci_lo:.2f}, {row.ci_hi:.2f}]"
        x_text = row.ci_hi + 0.012 if row.ci_hi <= 0.85 else row.auc - 0.012
        ha = "left" if row.ci_hi <= 0.85 else "right"
        color = "white" if ha == "right" else "#222222"
        ax.text(x_text, i, auc_str, va="center", ha=ha,
                fontsize=8.5, color=color, fontweight="medium")

    legend_handles = [
        Patch(facecolor=COLORS["positive_strong"], hatch=HATCH["positive_strong"],
              edgecolor="#222", label="Positive transfer (CI > chance)"),
        Patch(facecolor=COLORS["positive_weak"],   hatch=HATCH["positive_weak"],
              edgecolor="#222", label="Positive point, wide CI"),
        Patch(facecolor=COLORS["chance"],          hatch=HATCH["chance"],
              edgecolor="#222", label="At chance / underpowered"),
        Patch(facecolor=COLORS["anti_weak"],       hatch=HATCH["anti_weak"],
              edgecolor="#222", label="Anti point, wide CI"),
        Patch(facecolor=COLORS["anti_strong"],     hatch=HATCH["anti_strong"],
              edgecolor="#222", label="Anti-transfer (CI < chance)"),
    ]
    ax.legend(handles=legend_handles, loc="upper right",
              bbox_to_anchor=(1.0, -0.10), ncol=3,
              fontsize=8.5, framealpha=0.95, edgecolor="#888",
              title="H3 verdict (by 95% bootstrap CI)",
              title_fontsize=9)

    ax.text(0.25, 0.0185, "Anti-transfer zone  (AUC < 0.5)",
            transform=ax.transAxes,
            fontsize=9, color="#a02020", ha="center", style="italic",
            fontweight="medium")

    plt.tight_layout()
    out_paths = [
        FIG_DIR_OUT / "xt_F15_two_continent_summary.png",
        FIG_DIR_DRAFT / "xt_F15_two_continent_summary.png",
    ]
    for p in out_paths:
        plt.savefig(p, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close()
    print("saved:")
    for p in out_paths:
        print(f"  {p}")


# ----------------------------------------------------------------------------
# Step 32 [packaging] — Packaging: merge main figures into Figure_1-4.png for the journal portal (needs the manuscript figure folder)
# source: scripts/32_paper4_merge_for_nw_submission.py
# ----------------------------------------------------------------------------
def step_32():
    """
    32_paper4_merge_for_nw_submission.py

    Compose the 4 main-text figures into single PNGs for Nature Water's
    per-figure upload portal. The LaTeX manuscript builds each figure from
    multiple PNGs at compile time via subcaption; the submission system
    wants ONE image per figure.

    Layout per figure:
      Figure 1 (fig:attribution)     — (a) ph_F02 stacked over (b) in_F04
      Figure 2 (fig:portfolio)       — (a) zs_F01 full-width over
                                       (b) ce_F01 | ce_F02 side-by-side
      Figure 3 (fig:transfer)        — (a) xt_F15 over
                                       (b) xt_F05 over xt_F08 (ROCs stacked)
      Figure 4 (fig:attribution_compare) — single PNG, just renamed

    Panel labels ("a", "b") are drawn in the top-left of each panel because
    the merged PNG no longer has subcaption to print them.

    Output:
      Draft/NatureWaterSubmission/Figure_1.png
      Draft/NatureWaterSubmission/Figure_2.png
      Draft/NatureWaterSubmission/Figure_3.png
      Draft/NatureWaterSubmission/Figure_4.png
    """


    from pathlib import Path

    from PIL import Image, ImageDraw, ImageFont

    # -- paths ---------------------------------------------------------------------
    SUBMISSION = SUBMISSION_DIR

    # -- styling -------------------------------------------------------------------
    GUTTER = 30           # vertical gap between panels (px)
    H_GUTTER = 20         # horizontal gap inside a panel for side-by-side (px)
    LABEL_PAD = 24        # inner padding for the panel-label text
    LABEL_SIZE = 60       # font size for "a" / "b"
    WHITE = (255, 255, 255)
    BLACK = (0, 0, 0)


    def load_font(size: int) -> ImageFont.FreeTypeFont:
        """Try a few common sans-serif fonts; fall back to default bitmap font."""
        for path in (
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
        ):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        return ImageFont.load_default()


    def fit_width(img: Image.Image, width: int) -> Image.Image:
        """Resize image to a target width preserving aspect ratio."""
        if img.width == width:
            return img
        new_h = int(round(img.height * width / img.width))
        return img.resize((width, new_h), Image.LANCZOS)


    def add_panel_label(panel: Image.Image, label: str, font: ImageFont.FreeTypeFont) -> Image.Image:
        """Draw a bold panel label in the top-left corner of the panel."""
        out = panel.copy()
        draw = ImageDraw.Draw(out)
        # white background patch behind the label so it stays legible if the
        # underlying figure has dark content at top-left
        bbox = draw.textbbox((LABEL_PAD, LABEL_PAD), label, font=font)
        pad = 8
        draw.rectangle(
            (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad),
            fill=WHITE,
        )
        draw.text((LABEL_PAD, LABEL_PAD), label, fill=BLACK, font=font)
        return out


    def stack_vertical(panels: list[Image.Image], width: int) -> Image.Image:
        """Stack panels vertically on a white canvas, aligned to common width."""
        panels = [fit_width(p, width) for p in panels]
        total_h = sum(p.height for p in panels) + GUTTER * (len(panels) - 1)
        canvas = Image.new("RGB", (width, total_h), WHITE)
        y = 0
        for p in panels:
            canvas.paste(p, (0, y))
            y += p.height + GUTTER
        return canvas


    def side_by_side(left: Image.Image, right: Image.Image, total_width: int) -> Image.Image:
        """Place two images side by side, splitting total_width evenly."""
        half = (total_width - H_GUTTER) // 2
        left_r = fit_width(left, half)
        right_r = fit_width(right, half)
        h = max(left_r.height, right_r.height)
        canvas = Image.new("RGB", (total_width, h), WHITE)
        canvas.paste(left_r, (0, (h - left_r.height) // 2))
        canvas.paste(right_r, (half + H_GUTTER, (h - right_r.height) // 2))
        return canvas


    def open_png(name: str) -> Image.Image:
        return Image.open(SUBMISSION / name).convert("RGB")


    # -- build figures -------------------------------------------------------------
    font = load_font(LABEL_SIZE)


    def build_fig1():
        a = add_panel_label(open_png("ph_F02_paired_si_changes.png"), "a", font)
        b = add_panel_label(open_png("in_F04_attribution_heatmap_noAs.png"), "b", font)
        target_w = max(a.width, b.width)
        return stack_vertical([a, b], target_w)


    def build_fig2():
        a_raw = open_png("zs_F01_zone_as_parents_heatmap.png")
        seas = open_png("ce_F01_seasonal_dag.png")
        deca = open_png("ce_F02_decadal_dag.png")
        target_w = a_raw.width
        a = add_panel_label(a_raw, "a", font)
        b_raw = side_by_side(seas, deca, target_w)
        b = add_panel_label(b_raw, "b", font)
        return stack_vertical([a, b], target_w)


    def build_fig3():
        a = add_panel_label(open_png("xt_F15_two_continent_summary.png"), "a", font)
        brgm = open_png("xt_F05_brgm_fixed_roc.png")
        nwis = open_png("xt_F08_nwis_roc.png")
        target_w = max(a.width, brgm.width, nwis.width)
        # Panel b is itself two ROCs stacked; label sits on top of the BRGM
        # subpanel. Build the b stack first, then label.
        brgm_r = fit_width(brgm, target_w)
        nwis_r = fit_width(nwis, target_w)
        b_stack = stack_vertical([brgm_r, nwis_r], target_w)
        b = add_panel_label(b_stack, "b", font)
        return stack_vertical([a, b], target_w)


    def build_fig4():
        # Single-image figure with two panels already baked in by script 30.
        # Just overlay (a) at the top-left of panel (a) and (b) at the top-left
        # of panel (b). Panel (b) starts at roughly y = 0.62 * height in the
        # current xt_F13 layout (the height_ratios=[1.0, 0.95] GridSpec puts
        # panel a at the top ~52% with the legend below, then panel b).
        img = open_png("xt_F13_attribution_comparison.png")
        img = add_panel_label(img, "a", font)
        # Add "b" label at the start of panel (b).
        out = img.copy()
        draw = ImageDraw.Draw(out)
        b_y = int(img.height * 0.55)
        bbox = draw.textbbox((LABEL_PAD, b_y), "b", font=font)
        pad = 8
        draw.rectangle(
            (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad),
            fill=WHITE,
        )
        draw.text((LABEL_PAD, b_y), "b", fill=BLACK, font=font)
        return out


    jobs = [
        ("Figure_1.png", build_fig1),
        ("Figure_2.png", build_fig2),
        ("Figure_3.png", build_fig3),
        ("Figure_4.png", build_fig4),
    ]

    for outname, builder in jobs:
        img = builder()
        out = SUBMISSION / outname
        img.save(out, "PNG", dpi=(300, 300), optimize=True)
        print(f"  {out.name}  {img.size[0]}×{img.size[1]} px  {out.stat().st_size/1024:.0f} KB")

    print("done.")


# ----------------------------------------------------------------------------
# Step 33 [withdrawn] — Figure restyle: attribution heatmap (noAs)
# source: scripts/33_paper4_attribution_heatmap_restyle.py
# ----------------------------------------------------------------------------
def step_33():
    """
    33_paper4_attribution_heatmap_restyle.py
    ==========================================
    Restyle of the Fig. 1b three-method attribution heatmap
    (in_F04_attribution_heatmap_noAs.png) for Nature Water:
    larger, readable axis labels at print size.

    Reads:
        output/tables/in_T04_mechanism_portfolio_noAs.csv

    Writes:
        Draft/NatureWaterSubmission/in_F04_attribution_heatmap_noAs.png

    Restyle-script convention: this is a new script (>=28) and does not edit
    the original 20b_interpretation_no_As.py.
    """

    from pathlib import Path

    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    ROOT = PROJECT_ROOT
    SRC = TABLE_DIR / "in_T04_mechanism_portfolio_noAs.csv"
    OUT = SUBMISSION_DIR / "in_F04_attribution_heatmap_noAs.png"

    # Canonical orderings: zones top-to-bottom; geochemistry features grouped
    # as redox / phosphate / pH-Eh / salinity-bulk / cations / anions for read.
    ZONES = [
        "Z1_Ganges_Tidal",
        "Z2_Meghna_Estuarine",
        "Z3_Chittagong_Coastal",
        "Z4_Inland",
    ]
    ZONE_LABELS = [
        "Z1 Ganges Tidal",
        "Z2 Meghna Estuarine",
        "Z3 Chittagong Coastal",
        "Z4 Inland",
    ]
    FEATURE_ORDER = [
        "Fe", "Mn", "PO4", "pH", "Eh",
        "EC", "TDS", "Cl", "Na", "K",
        "HCO3", "SO4", "NO3", "Ca", "Mg",
    ]
    FEATURE_LABELS = {
        "PO4": r"PO$_4$",
        "HCO3": r"HCO$_3$",
        "SO4": r"SO$_4$",
        "NO3": r"NO$_3$",
    }

    METHODS = ["PCMCI_boot", "MAGNET_IG", "RF_SHAP"]
    METHOD_TITLES = [
        "PCMCI bootstrap stability",
        "MAGNET |IG| (normalised)",
        "RF |SHAP| (normalised)",
    ]


    def feature_label(f: str) -> str:
        return FEATURE_LABELS.get(f, f)


    def matrix_for(df: pd.DataFrame, method: str) -> pd.DataFrame:
        sub = df[df.method == method]
        pivot = sub.pivot(index="zone", columns="feature", values="score_norm")
        return pivot.reindex(ZONES).reindex(columns=FEATURE_ORDER)


    def main() -> None:
        df = pd.read_csv(SRC)
        missing = [f for f in FEATURE_ORDER if f not in df.feature.unique()]
        if missing:
            raise SystemExit(f"in_T04 is missing expected features: {missing}")

        plt.rcParams.update({
            "font.family": "sans-serif",
            "font.size": 13,
            "axes.titlesize": 14,
            "axes.labelsize": 13,
        })

        fig, axes = plt.subplots(
            1, 3,
            figsize=(20, 5.6),
            constrained_layout=True,
            sharey=True,
        )
        fig.suptitle(
            "Three-method mechanism portfolio (Tier B seasonal, BD-50)",
            fontsize=15.5,
            y=1.06,
        )

        for ax, method, title in zip(axes, METHODS, METHOD_TITLES):
            mat = matrix_for(df, method)
            im = ax.imshow(
                mat.values,
                cmap="viridis",
                aspect="auto",
                vmin=0.0,
                vmax=1.0,
            )
            ax.set_title(title, pad=10)

            ax.set_xticks(range(len(FEATURE_ORDER)))
            ax.set_xticklabels(
                [feature_label(f) for f in FEATURE_ORDER],
                rotation=45,
                ha="right",
                fontsize=12,
            )
            ax.tick_params(axis="x", length=0)
            ax.tick_params(axis="y", length=0)
            if ax is axes[0]:
                ax.set_yticks(range(len(ZONES)))
                ax.set_yticklabels(ZONE_LABELS, fontsize=12.5)

            # Outline top-3 features per zone (row) for this method.
            for i, zone in enumerate(ZONES):
                row = mat.loc[zone].values
                order = np.argsort(row)
                top3 = order[-3:]
                for j in top3:
                    ax.add_patch(
                        Rectangle(
                            (j - 0.5, i - 0.5),
                            1, 1,
                            fill=False,
                            edgecolor="white",
                            linewidth=2.2,
                        )
                    )

            cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
            cb.ax.tick_params(labelsize=11)
            cb.outline.set_visible(False)

        OUT.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(OUT, dpi=300, bbox_inches="tight")
        print(f"wrote {OUT}  ({OUT.stat().st_size / 1024:.1f} KB)")


    if True:
        main()


# ----------------------------------------------------------------------------
# Step 34 [withdrawn] — Build SI edge-list table
# source: scripts/34_paper4_si_edgelist_table.py
# ----------------------------------------------------------------------------
def step_34():
    """
    34_paper4_si_edgelist_table.py
    ================================
    Emit the LaTeX tabular body for Supplementary Table 2 — the full
    zone-stratified PCMCI Delta-As edge list (every parent surviving
    alpha=0.05), with partial correlation, p-value, whether the edge also
    survives alpha=0.01, and per-zone bootstrap stability.

    Sources:
        output/tables/zs_T01_zone_stratified_as_parents.csv   (partial r, p)
        output/tables/zs_T02_zone_stratified_bootstrap.csv    (bootstrap stab.)

    Prints the rows to stdout; paste them into the table in Supplementary.tex.
    Restyle-script convention: new script (>=28); does not edit 06/20/etc.
    """

    from pathlib import Path
    import pandas as pd

    ROOT = PROJECT_ROOT
    T01 = TABLE_DIR / "zs_T01_zone_stratified_as_parents.csv"
    T02 = TABLE_DIR / "zs_T02_zone_stratified_bootstrap.csv"

    ZONE_LABEL = {
        "Z1_Ganges_Tidal": "Z1 Ganges Tidal",
        "Z2_Meghna_Estuarine": "Z2 Meghna Estuarine",
        "Z3_Chittagong_Coastal": "Z3 Chittagong",
        "Z4_Inland": "Z4 Inland",
    }
    COHORT_LABEL = {
        "TierB_seasonal": "Seasonal cohort (Tier~B)",
        "TierC_decadal": "Decadal cohort (Tier~C)",
    }
    COHORT_ORDER = ["TierB_seasonal", "TierC_decadal"]
    ZONE_ORDER = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine",
                  "Z3_Chittagong_Coastal", "Z4_Inland"]

    SUBSCRIPT = {"PO4": "PO$_4$", "HCO3": "HCO$_3$",
                 "SO4": "SO$_4$", "NO3": "NO$_3$"}


    def feat(p):
        return SUBSCRIPT.get(p, p)


    def fmt_p(p):
        return r"$<0.001$" if p < 0.001 else f"${p:.3f}$"


    def main():
        t01 = pd.read_csv(T01)
        t02 = pd.read_csv(T02)

        a05 = t01[t01.alpha == 0.05].copy()
        a01_set = {
            (r.Cohort, r.Zone, r.parent)
            for r in t01[t01.alpha == 0.01].itertuples()
        }
        stab = {
            (r.Cohort, r.Zone, r.parent): r.stability_freq
            for r in t02.itertuples()
        }

        lines = []
        for ci, cohort in enumerate(COHORT_ORDER):
            if ci > 0:
                lines.append(r"\midrule")
            lines.append(
                rf"\multicolumn{{7}}{{l}}{{\textit{{{COHORT_LABEL[cohort]}}}}} \\"
            )
            sub = a05[a05.Cohort == cohort]
            for zone in ZONE_ORDER:
                zrows = sub[sub.Zone == zone].sort_values(
                    "partial_corr", key=lambda s: s.abs(), ascending=False
                )
                if zrows.empty:
                    continue
                n = int(zrows.iloc[0].n)
                for j, r in enumerate(zrows.itertuples()):
                    zlabel = ZONE_LABEL[zone] if j == 0 else ""
                    nlabel = f"{n}" if j == 0 else ""
                    a01 = r"\checkmark" if (cohort, zone, r.parent) in a01_set else ""
                    s = stab.get((cohort, zone, r.parent))
                    slabel = f"{s:.2f}" if s is not None else "--"
                    lines.append(
                        f"{zlabel} & {nlabel} & {feat(r.parent)} & "
                        f"${r.partial_corr:+.2f}$ & {fmt_p(r.p_value)} & "
                        f"{a01} & {slabel} \\\\"
                    )

        print("\n".join(lines))
        # Footnote facts for the caption.
        print("\n% --- caption facts ---")
        z3s = a05[(a05.Cohort == "TierB_seasonal") &
                  (a05.Zone == "Z3_Chittagong_Coastal")]
        print(f"% Z3 seasonal surviving edges at alpha=0.05: {len(z3s)} "
              f"(none -> note 'underpowered, n=42' in caption)")


    if True:
        main()


# ----------------------------------------------------------------------------
# Step 35 [active] — Comparability audit: cohort flow, sampling calendar, CBE, season-matched paired change, arsenic intervals
# source: scripts/35_comparability_audit.py
# ----------------------------------------------------------------------------
def step_35():
    """
    Paper 4 / Step 35: decadal comparability audit (Sci Rep resubmission, Dec 2026).

    Answers Reviewer 1 comments 1-3 and Reviewer 3 sections 3.1 and 4.1. The
    analysis is rebuilt from the sample-level harmonised tables, so every
    2012-13 and 2020-21 sample keeps its season and date. (Paper 3 averaged
    wet and dry replicates within each epoch, so the published "2021-dry" values
    are really wet+dry means. That was verified 2026-12-15: 95% of wells match
    the mean and 0% match the dry value alone.)

    Scenarios for the decadal change (new minus old, paired by well and depth bin):
      S0  as published   mean(2012-13 all) vs mean(2020 wet + 2021 dry)
      S1  dry endpoint   mean(2012-13 all) vs 2021 dry only
      S2  wet-matched    2012-13 wet       vs 2020 wet
      S3  dry-matched    2012-13 dry       vs 2021 dry
      S4  strict         S1 restricted to depth-matched (|dDepth| <= 5 m) pairs
                         whose samples all pass |CBE| <= 10 % in both epochs

    Arsenic in 2012-13 is a field-kit range (As_raw: "0-5", "5-10", ...), not a
    continuous value. Arsenic change is therefore classified by interval
    (up / down / indeterminate) and by WHO-10 / BD-50 class transition, and is
    never treated as a numeric difference.

    Depth strata (aquifer units after the UNDP/BWDB three-aquifer scheme):
      upper < 50 m, main 50-150 m, deep > 150 m; shallow/deep split at 150 m.

    Outputs (output/tables/):
      ca_T01_cohort_flow.csv           record counts from raw to each scenario
      ca_T02_sampling_calendar.csv     baseline / endpoint sampling months by season
      ca_T03_cbe_by_epoch.csv          charge-balance distribution by epoch x season
      ca_T04_value_resolution.csv      reporting resolution per analyte per epoch
      ca_T05_paired_change.csv         median change, cluster-bootstrap CI, Wilcoxon,
                                       rank-biserial r, BH-FDR; by scenario x stratum
      ca_T06_zone_heterogeneity.csv    Kruskal-Wallis across zones and depth strata
      ca_T07_arsenic_interval.csv      interval-based arsenic change and class moves
      ca_summary.md                    plain-text digest
    """
    import re
    import sys
    from pathlib import Path

    import numpy as np
    import pandas as pd
    from scipy import stats


    RNG = np.random.default_rng(RANDOM_SEED)
    N_BOOT = 2000
    DEPTH_TOL_M = 5.0
    CBE_MAX = 10.0
    ANALYTES = ["Cl", "HCO3", "PO4", "SO4", "Na", "Ca", "Mg", "K", "NO3",
                "EC", "TDS", "Fe", "Mn", "pH", "Eh"]
    KIT_NONDETECT_HI = 5.0  # "0" on the kit read as the 0-5 bin (lowest kit step)

    # ---------------------------------------------------------------- load
    old = pd.read_csv(PAPER3_TABLES / "old_harmonized.csv", low_memory=False)
    new = pd.read_csv(PAPER3_TABLES / "new_harmonized.csv", low_memory=False)
    raw_old = pd.read_csv(PAPER3_DATA / "water_quality_2012_2013.csv", low_memory=False)
    raw_old = raw_old[raw_old["Well_Type"] != "Surface Water"].reset_index(drop=True)
    mw = pd.read_csv(PAPER3_TABLES / "matched_wells_zoned.csv", low_memory=False)

    n_raw_old_all = len(pd.read_csv(PAPER3_DATA / "water_quality_2012_2013.csv",
                                    usecols=[0]))
    assert len(raw_old) == len(old)
    assert (raw_old["Sample ID"].astype(str).values == old["Sample_ID"].astype(str).values).all(), \
        "raw and harmonised 2012-13 rows are not aligned"


    def parse_kit(s):
        """Field-kit arsenic string -> (lo, hi) in ug/L, or (nan, nan)."""
        if pd.isna(s):
            return (np.nan, np.nan)
        s = str(s).strip()
        if s in {"-", "", "nan"}:
            return (np.nan, np.nan)
        if s == "4550":
            s = "45-50"
        if s == "05":
            s = "0-5"
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", s)
        if m:
            return (float(m.group(1)), float(m.group(2)))
        try:
            v = float(s)
        except ValueError:
            return (np.nan, np.nan)
        if v == 0:
            return (0.0, KIT_NONDETECT_HI)
        return (v, v)


    kit = raw_old["As_raw (µg/l)"].map(parse_kit)
    old["As_lo"] = [k[0] for k in kit]
    old["As_hi"] = [k[1] for k in kit]
    old["As_is_range"] = raw_old["As_raw (µg/l)"].astype(str).str.contains(r"\d-\d").values

    old["Epoch"] = "2012-13"
    new["Epoch"] = np.where(new["Season"] == "Wet", "2020 wet", "2021 dry")
    for d in (old, new):
        _ds = d["Date"].astype(str).str.strip()
        d["Date_parsed"] = pd.to_datetime(_ds, format="%d.%m.%Y", errors="coerce").fillna(
            pd.to_datetime(_ds, format="%d.%m.%y", errors="coerce")).fillna(
            pd.to_datetime(_ds, dayfirst=True, errors="coerce"))
        d["pair_key"] = d["ID_norm"].astype(str) + "_" + d["Depth_bin"].astype(str)
        d["CBE_ok"] = d["CBE"].abs() <= CBE_MAX

    # Tier C universe = Paper 3 matched pair keys that actually hold data
    mw_data = mw.dropna(subset=["Cl", "As"], how="all")
    tierC_keys = set(mw_data["pair_key"])
    zone_of = mw.dropna(subset=["Zone"]).drop_duplicates("ID_norm").set_index("ID_norm")["Zone"]

    o = old[old["pair_key"].isin(tierC_keys)].copy()
    n_ = new[new["pair_key"].isin(tierC_keys)].copy()


    # ---------------------------------------------------------------- cell builder
    def cell(df, mask, label):
        """Aggregate samples to one value per pair_key for a given epoch-season."""
        sub = df[mask]
        agg = sub.groupby("pair_key").agg(
            **{a: (a, "mean") for a in ANALYTES},
            Depth=("Depth", "mean"),
            CBE_all_ok=("CBE_ok", "all"),
            CBE_any_known=("CBE", lambda x: x.notna().any()),
            n_samples=("CBE", "size"),
        )
        if "As_lo" in sub:
            # an interval for a mean of replicates: hull of the replicate intervals
            agg["As_lo"] = sub.groupby("pair_key")["As_lo"].min()
            agg["As_hi"] = sub.groupby("pair_key")["As_hi"].max()
        else:
            agg["As"] = sub.groupby("pair_key")["As"].mean()
        agg.columns = [f"{c}|{label}" for c in agg.columns]
        return agg


    cells = {
        "old_all": cell(o, o["Epoch"] == "2012-13", "old_all"),
        "old_wet": cell(o, o["Season"] == "Wet", "old_wet"),
        "old_dry": cell(o, o["Season"] == "Dry", "old_dry"),
        "new_all": cell(n_, n_["Epoch"].notna(), "new_all"),
        "new_wet": cell(n_, n_["Epoch"] == "2020 wet", "new_wet"),
        "new_dry": cell(n_, n_["Epoch"] == "2021 dry", "new_dry"),
    }

    SCEN = {
        "S0_as_published": ("old_all", "new_all"),
        "S1_dry_endpoint": ("old_all", "new_dry"),
        "S2_wet_matched": ("old_wet", "new_wet"),
        "S3_dry_matched": ("old_dry", "new_dry"),
        "S4_strict": ("old_all", "new_dry"),
    }


    def scenario_frame(name):
        a, b = SCEN[name]
        f = cells[a].join(cells[b], how="inner")
        f["ID_norm"] = f.index.str.rsplit("_", n=1).str[0]
        f["Zone"] = f["ID_norm"].map(zone_of)
        f["Depth"] = f[[f"Depth|{a}", f"Depth|{b}"]].mean(axis=1)
        f["dDepth"] = (f[f"Depth|{b}"] - f[f"Depth|{a}"]).abs()
        f["depth_matched"] = f["dDepth"] <= DEPTH_TOL_M
        f["cbe_pass"] = (f[f"CBE_all_ok|{a}"] & f[f"CBE_all_ok|{b}"]
                         & f[f"CBE_any_known|{a}"] & f[f"CBE_any_known|{b}"])
        if name == "S4_strict":
            f = f[f["depth_matched"] & f["cbe_pass"]]
        f["aquifer"] = pd.cut(f["Depth"], [0, 50, 150, 1000],
                              labels=["upper <50 m", "main 50-150 m", "deep >150 m"])
        f["shallow_deep"] = np.where(f["Depth"] > 150, "deep >150 m", "shallow <=150 m")
        f.attrs["a"], f.attrs["b"] = a, b
        return f


    frames = {s: scenario_frame(s) for s in SCEN}

    # ---------------------------------------------------------------- T01 flow
    s1 = frames["S1_dry_endpoint"]
    flow = [
        ("2012-13 records in raw file (incl. surface water)", n_raw_old_all, np.nan),
        ("2012-13 groundwater records", len(old), old["ID_norm"].nunique()),
        ("2020-21 groundwater records", len(new), new["ID_norm"].nunique()),
        ("Paper 3 matched IDs (ID_norm in both epochs)", np.nan, mw["ID_norm"].nunique()),
        ("Paper 3 grid rows (IDs x 3 depth bins, mostly empty)", len(mw) // 2, np.nan),
        ("Pair keys (well x depth bin) holding data", len(tierC_keys),
         len({k.rsplit('_', 1)[0] for k in tierC_keys})),
    ]
    for s, f in frames.items():
        flow.append((f"{s}: paired units", len(f), f["ID_norm"].nunique()))
    flow += [
        ("S1: depth known in both epochs", int(s1["dDepth"].notna().sum()), np.nan),
        (f"S1: depth-matched (|dDepth| <= {DEPTH_TOL_M:g} m)", int(s1["depth_matched"].sum()), np.nan),
        ("S1: CBE pass in both epochs", int(s1["cbe_pass"].sum()), np.nan),
        ("S1: depth-matched AND CBE pass (= S4)", int((s1["depth_matched"] & s1["cbe_pass"]).sum()), np.nan),
    ]
    T01 = pd.DataFrame(flow, columns=["step", "units_or_records", "wells"])
    T01.to_csv(TABLE_DIR / "ca_T01_cohort_flow.csv", index=False)

    # ---------------------------------------------------------------- T02 calendar
    cal = pd.concat([o.assign(src="2012-13 baseline"), n_.assign(src="2020-21 endpoint")])
    cal["month"] = cal["Date_parsed"].dt.to_period("M").astype(str)
    T02 = (cal.groupby(["src", "Season", "month"]).size().rename("n_samples").reset_index())
    T02.to_csv(TABLE_DIR / "ca_T02_sampling_calendar.csv", index=False)

    # ---------------------------------------------------------------- T03 CBE
    rows = []
    for lab, d in [("2012-13 all GW", old), ("2012-13 Tier C", o),
                   ("2020-21 all GW", new), ("2020-21 Tier C", n_)]:
        for season, g in d.groupby("Season"):
            c = g["CBE"].abs()
            rows.append(dict(set=lab, season=season, n=len(g), n_cbe=int(c.notna().sum()),
                             median_abs_cbe=c.median(), q75_abs_cbe=c.quantile(.75),
                             share_gt10=(c > 10).sum() / max(c.notna().sum(), 1),
                             share_gt20=(c > 20).sum() / max(c.notna().sum(), 1),
                             median_signed_cbe=g["CBE"].median()))
    T03 = pd.DataFrame(rows)
    T03.to_csv(TABLE_DIR / "ca_T03_cbe_by_epoch.csv", index=False)

    # ---------------------------------------------------------------- T04 resolution
    def decimals(v):
        s = v.dropna().map(lambda x: f"{x:.6f}".rstrip("0").split(".")[1] if "." in f"{x:.6f}".rstrip("0") else "")
        return s.str.len().median() if len(s) else np.nan


    rows = []
    for lab, d in [("2012-13", o), ("2020 wet", n_[n_["Epoch"] == "2020 wet"]),
                   ("2021 dry", n_[n_["Epoch"] == "2021 dry"])]:
        for a in ["As"] + ANALYTES:
            v = d[a].dropna()
            rows.append(dict(epoch=lab, analyte=a, n=len(v), n_unique=v.nunique(),
                             median_decimals=decimals(v), min_positive=v[v > 0].min() if (v > 0).any() else np.nan))
    T04 = pd.DataFrame(rows)
    T04.loc[(T04.epoch == "2012-13") & (T04.analyte == "As"), "note"] = (
        f"field-kit ranges: {int(o['As_is_range'].sum())} of {int(o['As_lo'].notna().sum())} "
        "samples recorded as an interval; '0' read as 0-5")
    T04.to_csv(TABLE_DIR / "ca_T04_value_resolution.csv", index=False)


    # ---------------------------------------------------------------- T05 paired change
    def cluster_boot_median(d, clusters):
        """Median of d with a well-clustered bootstrap 95% CI."""
        df = pd.DataFrame({"d": d.values, "c": clusters.values})
        groups = [g["d"].values for _, g in df.groupby("c")]
        k = len(groups)
        meds = np.empty(N_BOOT)
        for i in range(N_BOOT):
            pick = RNG.integers(0, k, k)
            meds[i] = np.median(np.concatenate([groups[j] for j in pick]))
        return np.percentile(meds, [2.5, 97.5])


    def paired_stats(f, a_lab, b_lab, analyte):
        x, y = f[f"{analyte}|{a_lab}"], f[f"{analyte}|{b_lab}"]
        ok = x.notna() & y.notna()
        x, y = x[ok], y[ok]
        n = len(x)
        if n < 8:
            return dict(n=n)
        d = y - x
        lo, hi = cluster_boot_median(d, f.loc[ok, "ID_norm"])
        nz = d[d != 0]
        if len(nz) >= 5:
            w = stats.wilcoxon(nz)
            r_pos = stats.rankdata(nz.abs())
            rbc = (r_pos[nz > 0].sum() - r_pos[nz < 0].sum()) / r_pos.sum()
            p = w.pvalue
        else:
            rbc, p = np.nan, np.nan
        base = x.median()
        return dict(n=n, n_wells=f.loc[ok, "ID_norm"].nunique(), median_baseline=base,
                    median_endpoint=y.median(), median_delta=d.median(), ci_lo=lo, ci_hi=hi,
                    rel_change_pct=100 * d.median() / base if base else np.nan,
                    share_up=(d > 0).mean(), rank_biserial_r=rbc, p_wilcoxon=p)


    def bh(p):
        p = np.asarray(p, float)
        out = np.full_like(p, np.nan)
        m = ~np.isnan(p)
        if m.sum():
            ps = p[m]
            order = np.argsort(ps)
            ranked = ps[order] * m.sum() / (np.arange(m.sum()) + 1)
            ranked = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
            tmp = np.empty_like(ps)
            tmp[order] = ranked
            out[m] = tmp
        return out


    rows = []
    for s, f in frames.items():
        a, b = f.attrs["a"], f.attrs["b"]
        strata = [("all", "all", f)]
        strata += [("zone", z, g) for z, g in f.groupby("Zone")]
        strata += [("shallow_deep", z, g) for z, g in f.groupby("shallow_deep")]
        strata += [("aquifer", str(z), g) for z, g in f.groupby("aquifer", observed=True)]
        for st, lev, g in strata:
            block = []
            for an in ANALYTES:
                r = paired_stats(g, a, b, an)
                r.update(scenario=s, stratum=st, level=lev, analyte=an)
                block.append(r)
            q = bh([r.get("p_wilcoxon", np.nan) for r in block])
            for r, qq in zip(block, q):
                r["q_bh"] = qq   # FDR family = 15 analytes within scenario x stratum level
            rows += block
    T05 = pd.DataFrame(rows)
    lead = ["scenario", "stratum", "level", "analyte"]
    T05 = T05[lead + [c for c in T05.columns if c not in lead]]
    T05.to_csv(TABLE_DIR / "ca_T05_paired_change.csv", index=False)

    # ---------------------------------------------------------------- T06 heterogeneity
    rows = []
    for s, f in frames.items():
        a, b = f.attrs["a"], f.attrs["b"]
        for an in ANALYTES:
            d = (f[f"{an}|{b}"] - f[f"{an}|{a}"])
            for by in ["Zone", "shallow_deep", "aquifer"]:
                groups = [g.dropna().values for _, g in d.groupby(f[by], observed=True) if g.notna().sum() >= 5]
                if len(groups) >= 2:
                    h, p = stats.kruskal(*groups)
                    rows.append(dict(scenario=s, analyte=an, grouping=by, k=len(groups),
                                     n=sum(len(g) for g in groups), H=h, p=p))
    T06 = pd.DataFrame(rows)
    T06["q_bh"] = np.nan
    for (s, by), idx in T06.groupby(["scenario", "grouping"]).groups.items():
        T06.loc[idx, "q_bh"] = bh(T06.loc[idx, "p"].values)
    T06.to_csv(TABLE_DIR / "ca_T06_zone_heterogeneity.csv", index=False)

    # ---------------------------------------------------------------- T07 arsenic
    rows = []
    for s, f in frames.items():
        a, b = f.attrs["a"], f.attrs["b"]
        lo, hi = f.get(f"As_lo|{a}"), f.get(f"As_hi|{a}")
        y = f.get(f"As|{b}")
        if lo is None or y is None:
            continue
        ok = lo.notna() & y.notna()
        for lev, g in [("all", ok)] + [(z, ok & (f["Zone"] == z)) for z in f["Zone"].dropna().unique()] \
                + [(z, ok & (f["shallow_deep"] == z)) for z in f["shallow_deep"].unique()]:
            L, H, Y = lo[g], hi[g], y[g]
            up, down = (Y > H).sum(), (Y < L).sum()
            ind = len(Y) - up - down
            p_sign = stats.binomtest(int(up), int(up + down)).pvalue if up + down else np.nan
            row = dict(scenario=s, level=lev, n=len(Y), up=int(up), down=int(down),
                       indeterminate=int(ind), p_sign_test=p_sign)
            for thr, lab in [(10, "WHO10"), (50, "BD50")]:
                # old class is determinate only when the interval lies on one side of thr
                old_above = L >= thr
                old_below = H < thr       # strictly below the threshold for the whole interval
                new_above = Y >= thr
                row[f"{lab}_old_above"] = int(old_above.sum())
                row[f"{lab}_old_below"] = int(old_below.sum())
                row[f"{lab}_old_straddle"] = int((~old_above & ~old_below).sum())
                row[f"{lab}_below_to_above"] = int((old_below & new_above).sum())
                row[f"{lab}_above_to_below"] = int((old_above & ~new_above).sum())
            rows.append(row)
    T07 = pd.DataFrame(rows)
    T07.to_csv(TABLE_DIR / "ca_T07_arsenic_interval.csv", index=False)

    # ---------------------------------------------------------------- summary
    head = T05[(T05.stratum == "all") & T05.analyte.isin(["Cl", "HCO3", "PO4", "SO4", "Na", "TDS", "EC"])]
    lines = ["# Decadal comparability audit (script 35)\n",
             "## Cohort flow\n", T01.to_markdown(index=False), "",
             "## Charge balance by epoch\n", T03.round(3).to_markdown(index=False), "",
             "## Headline analytes across scenarios (all wells)\n",
             head[["scenario", "analyte", "n", "median_baseline", "median_delta", "ci_lo", "ci_hi",
                   "rank_biserial_r", "p_wilcoxon", "q_bh"]].round(4).to_markdown(index=False), "",
             "## Arsenic (interval-based)\n", T07[T07.level == "all"].to_markdown(index=False), ""]
    (TABLE_DIR / "ca_summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


# ----------------------------------------------------------------------------
# Step 36 [active] — PCMCI+ (tau=0) primary spec + 8-spec grid, block bootstrap, permutation null, zone/depth heterogeneity
# source: scripts/36_pcmciplus_zone_robust.py
# ----------------------------------------------------------------------------
def step_36():
    """
    Paper 4 / Step 36: PCMCI+ re-analysis of the zone portfolio (Sci Rep
    resubmission, Dec 2026). Replaces scripts 05, 06 and 08 for the paper.

    Why this script exists
      * run_pcmci(tau_max=0), used by 05/06/08/25, has no lagged parents to
        condition on, so every contemporaneous link was tested unconditionally
        (finding of 2026-09-25, see 04_causal_discovery.py). PCMCI+ runs the
        contemporaneous PC-stable phase with conditioning.
      * Tier C "2021 dry" in tier_C_decadal_wide was really the wet+dry mean
        (script 35). Tier C is rebuilt here with the 2021-dry samples only.
      * Reviewer requests: rank-based (robust) CI test next to ParCorr, runs
        without the derived EC/TDS, a spatial block bootstrap, a permutation
        null for stability, FDR control, depth (shallow/deep) strata, and a
        direct test of between-zone differences.

    What is reported
      Links are adjacencies between dAs and another delta variable after
      conditioning: "conditional associations". No sink constraint is put on As.
      Orientation is reported as PCMCI+ returns it ('-->', '<--', 'o-o',
      'x-x'), with orientation not identifiable from two-epoch differences
      treated as the default reading.

      The saturation-index (SI-augmented) run of script 08 is not repeated: SIs
      are deterministic functions of variables already in the graph (R1 #4,
      R3 3.2).

    Outputs (output/tables/)
      pp_T01_point_estimates.csv     every spec: As adjacency, link, partial r, p, BH q
      pp_T02_bootstrap.csv           adjacency frequency: iid and spatial-block, plus
                                     permutation-null threshold, per stratum
      pp_T03_zone_heterogeneity.csv  As-X partial Spearman r per zone, Cochran Q
      pp_T04_strata_sizes.csv        n, wells, spatial blocks per stratum
      data/processed/tier_C_decadal_wide_v2.parquet   true 2021-dry Tier C
    """
    import sys
    import time
    import warnings
    from pathlib import Path

    import numpy as np
    import pandas as pd
    from scipy import stats
    from tigramite import data_processing as pp
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite.pcmci import PCMCI

    warnings.filterwarnings("ignore")

    RAW = RAW_BANGLADESH
    QUICK = "--quick" in sys.argv
    N_BOOT = 20 if QUICK else 200
    N_NULL = 10 if QUICK else 100
    MAX_COND = 4
    BLOCK_DEG = 0.25
    MIN_N = 30
    PRIMARY = dict(varset="reduced", test="rank", alpha=0.01)

    FULL = ["As", "Fe", "Mn", "PO4", "pH", "Eh", "Cl", "Na", "EC", "TDS",
            "HCO3", "SO4", "NO3", "Ca", "Mg", "K"]
    REDUCED = [v for v in FULL if v not in ("EC", "TDS")]
    VARSETS = {"full": FULL, "reduced": REDUCED}
    HET_VARS = ["Fe", "PO4", "Eh", "pH", "HCO3", "Cl", "Na", "Mn", "SO4"]


    # ---------------------------------------------------------------- data
    def tier_c_true_dry():
        mw = pd.read_csv(RAW / "matched_wells_zoned.csv", low_memory=False)
        new = pd.read_csv(RAW / "new_harmonized.csv", low_memory=False)
        old = mw[(mw["Period"] == "2012-2013")].dropna(subset=["Cl", "As"], how="all")
        old = old.set_index("pair_key")
        new["pair_key"] = new["ID_norm"].astype(str) + "_" + new["Depth_bin"].astype(str)
        dry = (new[new["Season"] == "Dry"].groupby("pair_key")[FULL + ["Depth"]].mean())
        keys = old.index.intersection(dry.index)
        w = old.loc[keys, ["ID_norm", "District", "Latitude", "Longitude", "Zone", "Depth"]].copy()
        w = w.rename(columns={"Depth": "Depth_2012"})
        w["Depth"] = dry.loc[keys, "Depth"]
        for v in FULL:
            w[f"{v}_2012"] = old.loc[keys, v]
            w[f"{v}_2021dry"] = dry.loc[keys, v]
            w[f"d{v}"] = w[f"{v}_2021dry"] - w[f"{v}_2012"]
        w = w.reset_index()
        w.to_parquet(PROCESSED_DIR / "tier_C_decadal_wide_v2.parquet", index=False)
        return w


    def tier_b():
        b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
        for v in FULL:
            b[f"d{v}"] = b[f"d{v}_dry_minus_wet"]
        return b


    C = tier_c_true_dry()
    B = tier_b()
    for w in (B, C):
        w["block"] = (np.floor(w["Latitude"] / BLOCK_DEG).astype("Int64").astype(str) + "_"
                      + np.floor(w["Longitude"] / BLOCK_DEG).astype("Int64").astype(str))
        w["shallow_deep"] = np.where(w["Depth"] > 150, "deep >150 m", "shallow <=150 m")

    STRATA = []
    for cohort, w in [("TierB_seasonal", B), ("TierC_decadal", C)]:
        STRATA.append((cohort, "pooled", "all", w))
        for z, g in w.groupby("Zone"):
            STRATA.append((cohort, "zone", z, g))
        for z, g in w.groupby("shallow_deep"):
            STRATA.append((cohort, "depth", z, g))


    def matrix(w, varset):
        cols = [f"d{v}" for v in VARSETS[varset]]
        sub = w[cols + ["block"]].dropna()
        return sub[cols].to_numpy(float), sub["block"].to_numpy()


    def rank_normal(X):
        """Column-wise normal scores: ParCorr on these is a rank (Gaussian-copula) test."""
        r = np.apply_along_axis(stats.rankdata, 0, X)
        return stats.norm.ppf((r - 0.5) / X.shape[0])


    # ---------------------------------------------------------------- PCMCI+
    def pcmciplus(X, names, alpha, test):
        Xu = rank_normal(X) if test == "rank" else X
        df = pp.DataFrame(Xu, var_names=names)
        pc = PCMCI(dataframe=df, cond_ind_test=ParCorr(significance="analytic"), verbosity=0)
        res = pc.run_pcmciplus(tau_min=0, tau_max=0, pc_alpha=alpha, max_conds_dim=MAX_COND)
        return res["graph"][:, :, 0], res["val_matrix"][:, :, 0], res["p_matrix"][:, :, 0]


    def as_adjacent(X, names, alpha, test):
        g, _, _ = pcmciplus(X, names, alpha, test)
        t = names.index("As")
        return {names[i] for i in range(len(names)) if i != t and g[i, t] != ""}


    def bh(p):
        p = np.asarray(p, float)
        order = np.argsort(p)
        ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
        ranked = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
        out = np.empty_like(p)
        out[order] = ranked
        return out


    # ---------------------------------------------------------------- T04 sizes
    sizes = []
    for cohort, kind, level, w in STRATA:
        X, blocks = matrix(w, "reduced")
        sizes.append(dict(cohort=cohort, stratum=kind, level=level, n=len(X),
                          wells=w["ID_norm"].nunique() if "ID_norm" in w else np.nan,
                          blocks=len(set(blocks)), districts=w["District"].nunique()))
    pd.DataFrame(sizes).to_csv(TABLE_DIR / "pp_T04_strata_sizes.csv", index=False)

    # ---------------------------------------------------------------- T01 points
    t0 = time.time()
    rows = []
    for cohort, kind, level, w in STRATA:
        for vs, names in VARSETS.items():
            X, _ = matrix(w, vs)
            if len(X) < MIN_N:
                continue
            for test in ("linear", "rank"):
                for alpha in (0.05, 0.01):
                    g, val, p = pcmciplus(X, names, alpha, test)
                    t = names.index("As")
                    cand = [i for i in range(len(names)) if i != t]
                    q = bh([p[i, t] for i in cand])
                    for i, qq in zip(cand, q):
                        rows.append(dict(cohort=cohort, stratum=kind, level=level, n=len(X),
                                         varset=vs, test=test, alpha=alpha, variable=names[i],
                                         adjacent=g[i, t] != "", link=g[i, t] or "",
                                         partial_r=val[i, t], p=p[i, t], q_bh=qq,
                                         adjacent_and_q05=(g[i, t] != "") and qq < 0.05))
    T01 = pd.DataFrame(rows)
    T01.to_csv(TABLE_DIR / "pp_T01_point_estimates.csv", index=False)
    print(f"T01 done in {time.time() - t0:.0f}s, {len(T01)} rows", flush=True)

    # ---------------------------------------------------------------- T02 bootstrap
    rng = np.random.default_rng(RANDOM_SEED)
    names = VARSETS[PRIMARY["varset"]]
    others = [v for v in names if v != "As"]
    rows = []
    for cohort, kind, level, w in STRATA:
        X, blocks = matrix(w, PRIMARY["varset"])
        n = len(X)
        if n < MIN_N:
            continue
        ub = np.unique(blocks)
        idx_by_block = {b: np.flatnonzero(blocks == b) for b in ub}
        freq = {"iid": dict.fromkeys(others, 0), "block": dict.fromkeys(others, 0)}
        ok = {"iid": 0, "block": 0}
        for _ in range(N_BOOT):
            for mode in ("iid", "block"):
                if mode == "iid":
                    idx = rng.integers(0, n, n)
                else:
                    pick = rng.choice(ub, size=len(ub), replace=True)
                    idx = np.concatenate([idx_by_block[b] for b in pick])
                if len(idx) < MIN_N:
                    continue
                try:
                    adj = as_adjacent(X[idx], names, PRIMARY["alpha"], PRIMARY["test"])
                except Exception:
                    continue
                ok[mode] += 1
                for v in adj:
                    freq[mode][v] += 1
        # permutation null: shuffle dAs, bootstrap, record max frequency over variables
        null_max = []
        t = names.index("As")
        for _ in range(N_NULL):
            Xp = X.copy()
            Xp[:, t] = rng.permutation(Xp[:, t])
            idx = rng.integers(0, n, n)
            try:
                null_max.append(len(as_adjacent(Xp[idx], names, PRIMARY["alpha"], PRIMARY["test"])))
            except Exception:
                pass
        null_rate = np.mean(null_max) / len(others) if null_max else np.nan
        for v in others:
            rows.append(dict(cohort=cohort, stratum=kind, level=level, n=n, blocks=len(ub),
                             variable=v,
                             freq_iid=freq["iid"][v] / max(ok["iid"], 1),
                             freq_block=freq["block"][v] / max(ok["block"], 1),
                             null_adjacency_rate=null_rate,
                             n_boot_iid=ok["iid"], n_boot_block=ok["block"]))
        print(f"  boot {cohort} {kind} {level}: n={n}, blocks={len(ub)}, "
              f"{time.time() - t0:.0f}s", flush=True)
    T02 = pd.DataFrame(rows)
    T02.to_csv(TABLE_DIR / "pp_T02_bootstrap.csv", index=False)


    # ---------------------------------------------------------------- T03 heterogeneity
    def partial_spearman(df, x, y, z):
        R = df[[x, y] + z].rank().to_numpy(float)
        if z:
            Z = np.column_stack([np.ones(len(R)), R[:, 2:]])
            rx = R[:, 0] - Z @ np.linalg.lstsq(Z, R[:, 0], rcond=None)[0]
            ry = R[:, 1] - Z @ np.linalg.lstsq(Z, R[:, 1], rcond=None)[0]
        else:
            rx, ry = R[:, 0], R[:, 1]
        return np.corrcoef(rx, ry)[0, 1]


    rows = []
    prim = T01[(T01.varset == PRIMARY["varset"]) & (T01.test == PRIMARY["test"])
               & (T01.alpha == PRIMARY["alpha"]) & (T01.stratum == "pooled")]
    for cohort, w in [("TierB_seasonal", B), ("TierC_decadal", C)]:
        pooled_set = prim[(prim.cohort == cohort) & prim.adjacent].variable.tolist()
        for x in HET_VARS:
            z = [f"d{v}" for v in pooled_set if v != x]
            zs, rs, ns = [], [], []
            for zone, g in w.groupby("Zone"):
                d = g[[f"dAs", f"d{x}"] + z].dropna()
                if len(d) < MIN_N:
                    continue
                r = partial_spearman(d, "dAs", f"d{x}", z)
                k = len(z)
                se = 1 / np.sqrt(len(d) - k - 3)
                rows.append(dict(cohort=cohort, variable=x, zone=zone, n=len(d),
                                 conditioning=";".join(v for v in pooled_set if v != x),
                                 partial_spearman=r,
                                 ci_lo=np.tanh(np.arctanh(r) - 1.96 * se),
                                 ci_hi=np.tanh(np.arctanh(r) + 1.96 * se)))
                zs.append(np.arctanh(r)); rs.append(r); ns.append(1 / se ** 2)
            if len(zs) >= 2:
                zs, wts = np.array(zs), np.array(ns)
                zbar = (wts * zs).sum() / wts.sum()
                Q = (wts * (zs - zbar) ** 2).sum()
                rows.append(dict(cohort=cohort, variable=x, zone="HETEROGENEITY",
                                 n=int(sum(ns)), cochran_Q=Q, df=len(zs) - 1,
                                 p_heterogeneity=stats.chi2.sf(Q, len(zs) - 1)))
    T03 = pd.DataFrame(rows)
    het = T03.zone == "HETEROGENEITY"
    for c in T03.cohort.unique():
        m = het & (T03.cohort == c)
        T03.loc[m, "q_bh"] = bh(T03.loc[m, "p_heterogeneity"].values)
    T03.to_csv(TABLE_DIR / "pp_T03_zone_heterogeneity.csv", index=False)
    print(f"done in {time.time() - t0:.0f}s")


# ----------------------------------------------------------------------------
# Step 37 [active] — Classifier audit: persistence baseline, LOZO vs spatial-block AUC, SHAP vs within-zone null (100 draws)
# source: scripts/37_classifier_attribution_recheck.py
# ----------------------------------------------------------------------------
def step_37():
    """
    Paper 4 / Step 37: classifier and attribution re-check (Sci Rep
    resubmission, Dec 2026).

    Reviewer points answered here
      * R3: per-zone AUCs need confidence intervals and positive counts; check
        leave-one-zone-out (LOZO) for leakage.
      * R3: "convergence" of attribution methods needs a null model.
      * R1: re-run without samples whose charge-balance error is >10 %; do not
        feed PCMCI-derived features into the learner whose attribution is then
        compared with PCMCI.

    Part A - endpoint classification (Tier B, target As_dry > 50 or > 10 ug/L)
      Feature sets
        published : lat, lon, depth, zone one-hots, all 16 wet-season analytes
                    (As_wet included) and 6 seasonal remote-sensing drivers.
                    Same as script 13, so RF/LOZO must reproduce bl_T05.
        noAs      : published minus As_wet.
        persist   : no model; the score is As_wet itself. Tells how much of
                    the AUC is plain persistence of the wet-season value.
      Models      : RF (script 13 settings), logistic regression.
      CV          : LOZO (4 folds) and spatial-block 5-fold (0.25 deg cells).
      Subsets     : all wells; wells passing |CBE| <= 10 % in both seasons.
      Metrics     : per fold n, positives, AUC with 1000-rep stratified bootstrap
                    CI (not computed with < 3 positives); pooled out-of-fold AUC
                    with CI; mean of fold AUCs (the statistic published before).

    Part B - attribution convergence with a null
      RF on the noAs feature set (reduced geochemistry: no EC/TDS) trained on
      all wells; mean |SHAP| share per feature, pooled and per zone.
      Null: labels permuted within zone (N_NULL times), RF + SHAP refit.
      Per-feature p = share of null draws with SHAP share >= observed; BH.
      Convergence: Jaccard between the RF top-k geochemistry set and the PCMCI+
      As-adjacent set (pp_T02, primary spec, freq_block >= 0.5), compared with
      the same Jaccard under the permuted-label null.
      NB the two targets differ (exceedance level vs seasonal dAs), so agreement
      is corroboration, not replication.

    Part C - MAGNET leakage audit is static (code reading), written into the
      summary. MAGNET is not re-trained here.
    """
    from pathlib import Path
    import sys
    import time
    import warnings

    import numpy as np
    import pandas as pd
    import shap
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.model_selection import GroupKFold
    from sklearn.preprocessing import StandardScaler

    warnings.filterwarnings("ignore")

    QUICK = "--quick" in sys.argv
    N_BOOT_CI = 200 if QUICK else 1000
    N_NULL = 10 if QUICK else 100
    for _a in sys.argv:
        if _a.startswith("--null="):
            N_NULL = int(_a.split("=")[1])
    BLOCK_DEG = 0.25
    MIN_POS_CI = 3
    TOPK = 3
    rng = np.random.default_rng(RANDOM_SEED)
    T0 = time.time()
    SFX = "" if N_NULL in (10, 100) else f"_null{N_NULL}"
    LOG = open(TABLE_DIR / f"cr37_run{SFX}.log", "w")


    def log(*a):
        s = " ".join(str(x) for x in a)
        print(s, flush=True)
        LOG.write(s + "\n"); LOG.flush()


    # ---------------------------------------------------------------- data
    ZONES = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine", "Z3_Chittagong_Coastal", "Z4_Inland"]
    DRV = ["dNDVI_seasonal", "dEVI_seasonal", "dGRACE_TWS_seasonal",
           "dtemp_C_seasonal", "dtp_mm_seasonal", "dswvl1_seasonal"]
    tier_b = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    drv = pd.read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")
    df = tier_b.merge(drv[["well_id"] + DRV], left_on="ID_norm_p4", right_on="well_id", how="inner")
    df = df[df["Zone"].isin(ZONES)].copy()
    df = df.dropna(subset=["As_dry", "Latitude", "Longitude"]).reset_index(drop=True)
    df["Depth_m"] = pd.to_numeric(df["Depth"], errors="coerce")
    for z in ZONES:
        df[f"is_{z}"] = (df["Zone"] == z).astype(int)
    df["block"] = (np.floor(df["Latitude"] / BLOCK_DEG).astype(int).astype(str) + "_"
                   + np.floor(df["Longitude"] / BLOCK_DEG).astype(int).astype(str))
    df["cbe_pass"] = (df["CBE_pct_wet"].abs() <= 10) & (df["CBE_pct_dry"].abs() <= 10)
    log(f"Tier B rows after driver merge: {len(df)}; CBE-pass both seasons: {int(df.cbe_pass.sum())}")

    LOC = ["Latitude", "Longitude", "Depth_m"] + [f"is_{z}" for z in ZONES]
    GEO_ALL = [f"{p}_wet" for p in GEOCHEM_PARAMS]
    FEATSETS = {
        "published": LOC + GEO_ALL + DRV,
        "noAs": LOC + [c for c in GEO_ALL if c != "As_wet"] + DRV,
    }
    THRESHOLDS = {"BD_50": 50.0, "WHO_10": 10.0}


    # ---------------------------------------------------------------- models
    def fit_rf(X, y, n_est=500):
        m = RandomForestClassifier(n_estimators=n_est, max_features="sqrt", min_samples_leaf=5,
                                   class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED)
        return m.fit(X, y)


    def pred(model, Xtr, ytr, Xte):
        if len(np.unique(ytr)) < 2:
            return np.full(len(Xte), ytr.mean())
        imp = SimpleImputer(strategy="median").fit(Xtr)
        a, b = imp.transform(Xtr), imp.transform(Xte)
        if model == "RF":
            return fit_rf(a, ytr).predict_proba(b)[:, 1]
        sc = StandardScaler().fit(a)
        m = LogisticRegression(max_iter=2000, class_weight="balanced", random_state=RANDOM_SEED)
        return m.fit(sc.transform(a), ytr).predict_proba(sc.transform(b))[:, 1]


    def auc_ci(y, p):
        y = np.asarray(y); p = np.asarray(p)
        npos = int(y.sum())
        if npos == 0 or npos == len(y):
            return np.nan, np.nan, np.nan, np.nan
        auc = roc_auc_score(y, p)
        ap = average_precision_score(y, p)
        if npos < MIN_POS_CI:
            return auc, np.nan, np.nan, ap
        pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
        bs = []
        for _ in range(N_BOOT_CI):
            i = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
            bs.append(roc_auc_score(y[i], p[i]))
        lo, hi = np.percentile(bs, [2.5, 97.5])
        return auc, lo, hi, ap


    def folds(d, scheme):
        if scheme == "LOZO":
            for z in ZONES:
                te = np.where(d["Zone"].to_numpy() == z)[0]
                yield z, np.setdiff1d(np.arange(len(d)), te), te
        else:
            gkf = GroupKFold(n_splits=5)
            for k, (tr, te) in enumerate(gkf.split(d, groups=d["block"])):
                yield f"block{k + 1}", tr, te


    # ---------------------------------------------------------------- part A
    log("\n== Part A: endpoint classification ==")
    fold_rows, pooled_rows = [], []
    for subset in ["all", "cbe_pass"]:
        d = df if subset == "all" else df[df["cbe_pass"]].reset_index(drop=True)
        for tname, thr in THRESHOLDS.items():
            y = (d["As_dry"] > thr).astype(int).to_numpy()
            for scheme in ["LOZO", "block5"]:
                configs = [("persist", "As_wet")] + [(fs, m) for fs in FEATSETS for m in ["RF", "LogReg"]]
                for fs, model in configs:
                    oof = np.full(len(d), np.nan)
                    for fold, tr, te in folds(d, scheme):
                        if fs == "persist":
                            p = d["As_wet"].to_numpy(float)[te]
                            p = np.where(np.isnan(p), np.nanmedian(d["As_wet"]), p)
                        else:
                            X = d[FEATSETS[fs]].to_numpy(float)
                            p = pred(model, X[tr], y[tr], X[te])
                        oof[te] = p
                        auc, lo, hi, ap = auc_ci(y[te], p)
                        fold_rows.append(dict(subset=subset, threshold=tname, scheme=scheme, featset=fs,
                                              model=model, fold=fold, n_test=len(te),
                                              n_pos=int(y[te].sum()), auc=auc, auc_lo=lo, auc_hi=hi, ap=ap))
                    auc, lo, hi, ap = auc_ci(y, oof)
                    fr = pd.DataFrame([r for r in fold_rows if r["subset"] == subset and r["threshold"] == tname
                                       and r["scheme"] == scheme and r["featset"] == fs and r["model"] == model])
                    pooled_rows.append(dict(subset=subset, threshold=tname, scheme=scheme, featset=fs, model=model,
                                            n=len(d), n_pos=int(y.sum()), pooled_auc=auc, pooled_lo=lo,
                                            pooled_hi=hi, pooled_ap=ap, mean_fold_auc=fr["auc"].mean(),
                                            sd_fold_auc=fr["auc"].std()))
                    log(f"  {subset:8s} {tname:6s} {scheme:6s} {fs:9s} {model:6s} pooled AUC "
                        f"{auc:.3f} [{lo:.3f},{hi:.3f}]  mean-fold {fr['auc'].mean():.3f}")
    pd.DataFrame(fold_rows).to_csv(TABLE_DIR / "cr_T01_fold_auc.csv", index=False)
    PA = pd.DataFrame(pooled_rows)
    PA.to_csv(TABLE_DIR / "cr_T02_pooled_auc.csv", index=False)

    # reproduction check against published bl_T05 (RF, LOZO, BD_50, mean of folds)
    pub = pd.read_csv(TABLE_DIR / "bl_T05_classification_summary.csv")
    pub_rf = pub.query("cohort=='Tier_B' and threshold=='BD_50' and model=='RF'")["roc_auc_mean"].iloc[0]
    ours = PA.query("subset=='all' and threshold=='BD_50' and scheme=='LOZO' and featset=='published' "
                    "and model=='RF'")["mean_fold_auc"].iloc[0]
    log(f"\n  reproduction: published RF LOZO BD-50 mean-fold AUC {pub_rf:.4f}  vs here {ours:.4f}  "
        f"-> {'PASS' if abs(pub_rf - ours) < 0.005 else 'CHECK'}")


    # ---------------------------------------------------------------- part B
    log("\n== Part B: RF-SHAP attribution with permutation null ==")
    GEO_RED = [v for v in GEOCHEM_PARAMS if v not in ("As", "EC", "TDS")]
    FB = LOC + [f"{v}_wet" for v in GEO_RED] + DRV
    X = SimpleImputer(strategy="median").fit_transform(df[FB].to_numpy(float))
    y = (df["As_dry"] > 50).astype(int).to_numpy()
    zone = df["Zone"].to_numpy()
    geo_idx = [FB.index(f"{v}_wet") for v in GEO_RED]


    def shap_shares(yv):
        m = fit_rf(X, yv, n_est=300)
        sv = shap.TreeExplainer(m).shap_values(X, check_additivity=False)
        sv = sv[1] if isinstance(sv, list) else (sv[..., 1] if sv.ndim == 3 else sv)
        a = np.abs(sv)
        out = {"pooled": a.mean(0) / a.mean(0).sum()}
        for z in ZONES:
            az = a[zone == z].mean(0)
            out[z] = az / az.sum()
        return out


    obs = shap_shares(y)
    null = {k: [] for k in obs}
    for i in range(N_NULL):
        yp = y.copy()
        for z in ZONES:
            idx = np.where(zone == z)[0]
            yp[idx] = rng.permutation(yp[idx])
        s = shap_shares(yp)
        for k in s:
            null[k].append(s[k])
        if (i + 1) % 10 == 0:
            log(f"  null draw {i + 1}/{N_NULL}  ({time.time() - T0:.0f}s)")


    def bh(p):
        p = np.asarray(p, float); n = len(p); o = np.argsort(p)
        q = np.empty(n); q[o] = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]
        return np.minimum(q, 1)


    pcm = pd.read_csv(TABLE_DIR / "pp_T02_bootstrap.csv").query("cohort=='TierB_seasonal'")
    shap_rows, conv_rows = [], []
    for k in obs:
        nk = np.array(null[k])
        p = np.array([(np.sum(nk[:, j] >= obs[k][j]) + 1) / (len(nk) + 1) for j in range(len(FB))])
        q = np.full(len(FB), np.nan); q[geo_idx] = bh(p[geo_idx])
        for j, f in enumerate(FB):
            shap_rows.append(dict(level=k, feature=f, is_geochem=j in geo_idx, shap_share=obs[k][j],
                                  null_mean=nk[:, j].mean(), null_p95=np.percentile(nk[:, j], 95),
                                  p_perm=p[j], q_bh_geochem=q[j]))
        # convergence with PCMCI+
        stratum = "pooled" if k == "pooled" else "zone"
        lev = "all" if k == "pooled" else k
        pc = pcm[(pcm["stratum"] == stratum) & (pcm["level"] == lev)]
        pc_set = set(pc.loc[pc["freq_block"] >= 0.5, "variable"])
        def topk(sh):
            g = sh[geo_idx]; order = np.argsort(-g)[:TOPK]
            return {GEO_RED[i] for i in order}
        def jac(a, b):
            return len(a & b) / len(a | b) if (a | b) else np.nan
        t_obs = topk(obs[k]); j_obs = jac(t_obs, pc_set)
        j_null = np.array([jac(topk(s), pc_set) for s in nk])
        conv_rows.append(dict(level=k, pcmci_set=",".join(sorted(pc_set)) or "(none)",
                              rf_top3=",".join(sorted(t_obs)), jaccard=j_obs,
                              null_mean_jaccard=np.nanmean(j_null) if len(pc_set) else np.nan,
                              p_perm=((np.sum(j_null >= j_obs) + 1) / (len(j_null) + 1)) if len(pc_set) else np.nan))
        log(f"  {k:22s} RF top3={sorted(t_obs)}  PCMCI+={sorted(pc_set)}  J={j_obs:.2f}  "
            f"null J={np.nanmean(j_null):.2f}  p={conv_rows[-1]['p_perm']}")

    pd.DataFrame(shap_rows).to_csv(TABLE_DIR / f"cr_T03_shap_permutation{SFX}.csv", index=False)
    pd.DataFrame(conv_rows).to_csv(TABLE_DIR / f"cr_T04_convergence_null{SFX}.csv", index=False)

    sh = pd.DataFrame(shap_rows)
    log("\n  geochem features significant (q<0.05) by level:")
    for k, g in sh[sh.is_geochem].groupby("level"):
        sig = g[g.q_bh_geochem < 0.05].sort_values("shap_share", ascending=False)
        log(f"    {k:22s} " + (", ".join(f"{r.feature}({r.shap_share:.3f})" for r in sig.itertuples()) or "none"))

    log(f"\nDone in {time.time() - T0:.0f}s")
    LOG.close()


# ----------------------------------------------------------------------------
# Step 37n [active] — Classifier audit with 1000-draw SHAP null (reported in SI)
# source: scripts/37_classifier_attribution_recheck.py --null=1000
# ----------------------------------------------------------------------------
def step_37n():
    _saved = sys.argv
    sys.argv = [sys.argv[0]] + ['--null=1000']
    try:
        step_37()
    finally:
        sys.argv = _saved

# ----------------------------------------------------------------------------
# Step 38 [active] — Ion ratios: Na/Cl, BEX, CAI-1; season-matched decadal comparisons
# source: scripts/38_ion_ratios_bex.py
# ----------------------------------------------------------------------------
def step_38():
    """
    Paper 4 / Step 38: ion ratios and base-exchange index (Sci Rep
    resubmission, Dec 2026).

    Reviewer 1 asked for Ca, Mg, Na, K and NO3 changes, the Na/Cl ratio and a
    base-exchange index, so that "freshening" is shown with hydrochemistry and
    not inferred from Cl alone, and for zone differences to be tested directly.

    Data
      Decadal : data/processed/tier_C_decadal_wide_v2.parquet (script 36): 2012-13
                baseline vs 2021 dry-season samples, one row per paired well.
      Seasonal: data/processed/tier_B_seasonal_wide.parquet, 2020 wet vs 2021 dry.
                Reported so the decadal change can be read against the size of a
                plain wet-to-dry swing (the 2012-13 baseline is mostly wet season).

    Indices (meq/L unless stated)
      Na/Cl  molar ratio; seawater 0.86. Above it: Na gained by cation exchange
             (freshening of a once-saline aquifer). Below it: Na lost by exchange
             (active salinisation) or halite-free saline input.
      BEX    Stuyfzand base-exchange index = Na + K + Mg - 1.0716 Cl. Positive:
             freshening; negative: salinisation; ~0: equilibrium.
      CAI-1  chloro-alkaline index = (Cl - (Na + K)) / Cl; negative means
             reverse ion exchange (Ca/Mg in water swapped for Na on clays).

    Tests per cohort, per stratum (pooled, zone): median of each epoch, median
    paired change with a 2000-rep well bootstrap CI, Wilcoxon signed-rank, BH
    across variables within stratum. Between-zone Kruskal-Wallis on the
    changes (BH across variables). McNemar on the share of wells with BEX > 0.
    """
    from pathlib import Path
    import sys
    import warnings

    import numpy as np
    import pandas as pd
    from scipy import stats

    warnings.filterwarnings("ignore")

    rng = np.random.default_rng(RANDOM_SEED)
    N_BOOT = 2000
    EQW = {"Na": 22.990, "K": 39.098 / 1, "Ca": 40.078 / 2, "Mg": 24.305 / 2,
           "Cl": 35.453, "HCO3": 61.017, "SO4": 96.06 / 2, "NO3": 62.004}
    IONS = ["Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3"]
    DERIVED = ["NaCl_molar", "BEX_meq", "CAI1"]
    LOG = open(TABLE_DIR / "ir_run.log", "w")


    def log(*a):
        s = " ".join(str(x) for x in a)
        print(s, flush=True)
        LOG.write(s + "\n")


    def add_indices(w, sfx):
        meq = {i: w[f"{i}_{sfx}"] / EQW[i] for i in ["Na", "K", "Mg", "Cl"]}
        w[f"NaCl_molar_{sfx}"] = meq["Na"] / meq["Cl"]
        w[f"BEX_meq_{sfx}"] = meq["Na"] + meq["K"] + meq["Mg"] - 1.0716 * meq["Cl"]
        w[f"CAI1_{sfx}"] = (meq["Cl"] - (meq["Na"] + meq["K"])) / meq["Cl"]


    def bh(p):
        p = np.asarray(p, float); ok = ~np.isnan(p); q = np.full(len(p), np.nan)
        if ok.sum():
            pp = p[ok]; n = len(pp); o = np.argsort(pp)
            qq = np.empty(n); qq[o] = np.minimum.accumulate((pp[o] * n / np.arange(1, n + 1))[::-1])[::-1]
            q[ok] = np.minimum(qq, 1)
        return q


    def boot_ci(d):
        d = d[~np.isnan(d)]
        if len(d) < 5:
            return np.nan, np.nan
        b = np.median(rng.choice(d, (N_BOOT, len(d))), axis=1)
        return tuple(np.percentile(b, [2.5, 97.5]))


    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide_v2.parquet")
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    COH = [("TierC_decadal", C, "2012", "2021dry"), ("TierB_seasonal", B, "wet", "dry")]

    rows, kw_rows, mc_rows = [], [], []
    for cname, w, a, b in COH:
        w = w.copy()
        add_indices(w, a); add_indices(w, b)
        for v in IONS + DERIVED:
            w[f"d_{v}"] = w[f"{v}_{b}"] - w[f"{v}_{a}"]
        strata = [("pooled", w)] + list(w.groupby("Zone"))
        for lev, g in strata:
            block = []
            for v in IONS + DERIVED:
                d = g[f"d_{v}"].to_numpy(float)
                ok = ~np.isnan(d)
                p = stats.wilcoxon(d[ok]).pvalue if ok.sum() >= 10 and np.any(d[ok] != 0) else np.nan
                lo, hi = boot_ci(d)
                block.append(dict(cohort=cname, level=lev, variable=v, n=int(ok.sum()),
                                  median_before=np.nanmedian(g[f"{v}_{a}"]),
                                  median_after=np.nanmedian(g[f"{v}_{b}"]),
                                  median_change=np.nanmedian(d), ci_lo=lo, ci_hi=hi,
                                  share_increase=np.mean(d[ok] > 0), p_wilcoxon=p))
            q = bh([r["p_wilcoxon"] for r in block])
            for r, qq in zip(block, q):
                r["q_bh"] = qq
            rows += block
            # BEX sign shift (McNemar exact on discordant pairs)
            s0 = g[f"BEX_meq_{a}"] > 0; s1 = g[f"BEX_meq_{b}"] > 0
            ok = g[f"BEX_meq_{a}"].notna() & g[f"BEX_meq_{b}"].notna()
            n01 = int((~s0 & s1 & ok).sum()); n10 = int((s0 & ~s1 & ok).sum())
            pm = stats.binomtest(n01, n01 + n10).pvalue if n01 + n10 else np.nan
            mc_rows.append(dict(cohort=cname, level=lev, n=int(ok.sum()),
                                share_BEXpos_before=float(s0[ok].mean()), share_BEXpos_after=float(s1[ok].mean()),
                                to_freshening=n01, to_salinising=n10, p_mcnemar_exact=pm))
        kb = []
        for v in IONS + DERIVED:
            grp = [g[f"d_{v}"].dropna().to_numpy() for _, g in w.groupby("Zone") if g[f"d_{v}"].notna().sum() >= 10]
            h, p = stats.kruskal(*grp) if len(grp) >= 2 else (np.nan, np.nan)
            kb.append(dict(cohort=cname, variable=v, n_zones=len(grp), H=h, p_kw=p))
        q = bh([r["p_kw"] for r in kb])
        for r, qq in zip(kb, q):
            r["q_bh"] = qq
        kw_rows += kb

    T1 = pd.DataFrame(rows); T2 = pd.DataFrame(kw_rows); T3 = pd.DataFrame(mc_rows)
    T1.to_csv(TABLE_DIR / "ir_T01_paired_change.csv", index=False)
    T2.to_csv(TABLE_DIR / "ir_T02_zone_kruskal.csv", index=False)
    T3.to_csv(TABLE_DIR / "ir_T03_bex_sign_shift.csv", index=False)

    pd.set_option("display.width", 200)
    for cname, *_ in COH:
        log(f"\n==== {cname}: median change [95% CI] (q) ====")
        t = T1[T1.cohort == cname]
        piv = t.assign(cell=t.apply(lambda r: f"{r.median_change:.3g} [{r.ci_lo:.3g},{r.ci_hi:.3g}]"
                                    + ("*" if r.q_bh < 0.05 else ""), axis=1)).pivot(index="variable", columns="level", values="cell")
        log(piv.loc[IONS + DERIVED].to_string())
        log("\n  medians before -> after (Na/Cl, BEX):")
        for r in t[t.variable.isin(["NaCl_molar", "BEX_meq"])].itertuples():
            log(f"    {r.level:22s} {r.variable:10s} {r.median_before:.3f} -> {r.median_after:.3f}")
        log("\n  Kruskal-Wallis across zones (q):")
        log(T2[T2.cohort == cname][["variable", "H", "p_kw", "q_bh"]].round(4).to_string(index=False))
        log("\n  BEX>0 share and McNemar:")
        log(T3[T3.cohort == cname].round(3).to_string(index=False))
    LOG.close()


    # ---------------------------------------------------------------- season-matched
    # Tier C v2 pairs a mostly-wet 2012-13 baseline with a 2021 dry endpoint, and
    # Tier B shows that a single wet->dry swing moves Na/Cl and BEX by about as
    # much. Re-pair by season (as script 35 does): S2 2012-13 wet vs 2020 wet,
    # S3 2012-13 dry vs 2021 dry. Needs the Paper 3 sample-level tables (SSD Ex).
    LOG = open(TABLE_DIR / "ir_run.log", "a")
    old = pd.read_csv(PAPER3_TABLES / "old_harmonized.csv", low_memory=False)
    new = pd.read_csv(PAPER3_TABLES / "new_harmonized.csv", low_memory=False)
    mw = pd.read_csv(PAPER3_TABLES / "matched_wells_zoned.csv", low_memory=False)
    keys = set(mw.dropna(subset=["Cl", "As"], how="all")["pair_key"])
    zone_of = mw.dropna(subset=["Zone"]).drop_duplicates("ID_norm").set_index("ID_norm")["Zone"]
    for d in (old, new):
        d["pair_key"] = d["ID_norm"].astype(str) + "_" + d["Depth_bin"].astype(str)
        d["cbe_ok"] = d["CBE"].abs() <= 10


    def cellf(d, season, cbe_only):
        s = d[(d["Season"] == season) & d["pair_key"].isin(keys)]
        if cbe_only:
            s = s[s["cbe_ok"]]
        return s.groupby("pair_key")[["Na", "K", "Mg", "Cl", "Ca"]].mean()


    sm_rows = []
    for scen, sa, sb in [("S2_wet_matched_2012wet_vs_2020wet", "Wet", "Wet"),
                         ("S3_dry_matched_2012dry_vs_2021dry", "Dry", "Dry")]:
        for cbe_only in (False, True):
            f = cellf(old, sa, cbe_only).join(cellf(new, sb, cbe_only), lsuffix="_a", rsuffix="_b", how="inner")
            add_indices(f, "a"); add_indices(f, "b")
            f["Zone"] = f.index.str.rsplit("_", n=1).str[0].map(zone_of)
            for lev, g in [("pooled", f)] + list(f.groupby("Zone")):
                for v in ["Cl", "Na", "NaCl_molar", "BEX_meq"]:
                    d = (g[f"{v}_b"] - g[f"{v}_a"]).to_numpy(float); d = d[~np.isnan(d)]
                    p = stats.wilcoxon(d).pvalue if len(d) >= 10 else np.nan
                    lo, hi = boot_ci(d)
                    sm_rows.append(dict(scenario=scen, cbe_pass_only=cbe_only, level=lev, variable=v, n=len(d),
                                        median_before=np.nanmedian(g[f"{v}_a"]), median_after=np.nanmedian(g[f"{v}_b"]),
                                        median_change=np.median(d) if len(d) else np.nan, ci_lo=lo, ci_hi=hi,
                                        p_wilcoxon=p))
    SM = pd.DataFrame(sm_rows)
    SM["q_bh"] = np.nan
    for _, idx in SM.groupby(["scenario", "cbe_pass_only", "level"]).groups.items():
        SM.loc[idx, "q_bh"] = bh(SM.loc[idx, "p_wilcoxon"].to_numpy())
    SM.to_csv(TABLE_DIR / "ir_T04_season_matched_ratios.csv", index=False)
    log("\n==== season-matched decadal change (2012-13 vs 2020-21, same season) ====")
    for (scen, cb), g in SM.groupby(["scenario", "cbe_pass_only"]):
        log(f"\n  {scen}  CBE-pass only={cb}")
        for r in g.itertuples():
            log(f"    {r.level:22s} {r.variable:10s} n={r.n:3d}  {r.median_before:9.3f} -> {r.median_after:9.3f}  "
                f"d={r.median_change:9.3f} [{r.ci_lo:.3f},{r.ci_hi:.3f}] q={r.q_bh:.3g}")
    LOG.close()


# ----------------------------------------------------------------------------
# Step 39 [active] — Log-ratio change vs difference form (method-bias check), block bootstrap
# source: scripts/39_logratio_method_bias.py
# ----------------------------------------------------------------------------
def step_39():
    """
    Paper 4 / Step 39: method-bias robustness of the seasonal As links (Sci Rep
    resubmission, Dec 2026).

    Why
      Paper 2 (JHMA 2027) reports Fe, Mn and Cu by UV-VIS in the 2020 wet
      campaign and by AAS in the 2021 dry campaign. Script 38 also shows a
      campaign-wide offset in 2021-dry Na/Cl, HCO3 and K. A constant
      multiplicative bias between campaigns (dry = k * true) enters the plain
      difference dry - wet in proportion to concentration, but cancels in the
      log ratio log(dry) - log(wet), where it becomes a constant that a
      correlation ignores.

    What
      Tier B, PCMCI+ primary spec of script 36 (reduced set without EC/TDS,
      rank test, alpha 0.01, max 4 conditions), run on
        diff     : dry - wet (as in script 36)
        logratio : log(dry + c) - log(wet + c), c = 5th percentile of positive
                   values (pH and Eh stay as differences)
      for strata pooled, zones and shallow/deep; 200 spatial-block (0.25 deg)
      bootstraps per stratum and Delta form.

    Outputs  lr_T01_point_estimates.csv, lr_T02_block_bootstrap.csv, lr_run.log
      --cbe   same, restricted to |CBE| <= 10 % in both seasons (suffix _cbe)
    """
    from pathlib import Path
    import sys
    import time
    import warnings

    import numpy as np
    import pandas as pd
    from scipy import stats
    from tigramite import data_processing as pp
    from tigramite.independence_tests.parcorr import ParCorr
    from tigramite.pcmci import PCMCI

    warnings.filterwarnings("ignore")

    QUICK = "--quick" in sys.argv
    N_BOOT = 20 if QUICK else 200
    ALPHA, MAX_COND, BLOCK_DEG, MIN_N = 0.01, 4, 0.25, 30
    V = ["As", "Fe", "Mn", "PO4", "pH", "Eh", "Cl", "Na", "HCO3", "SO4", "NO3", "Ca", "Mg", "K"]
    rng = np.random.default_rng(RANDOM_SEED)
    T0 = time.time()
    CBE = "--cbe" in sys.argv   # R1: re-run on wells passing |CBE| <= 10 % in both seasons
    SFX = "_cbe" if CBE else ""
    LOG = open(TABLE_DIR / f"lr_run{SFX}.log", "w")


    def log(*a):
        s = " ".join(str(x) for x in a)
        print(s, flush=True)
        LOG.write(s + "\n"); LOG.flush()


    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    B["block"] = (np.floor(B["Latitude"] / BLOCK_DEG).astype(int).astype(str) + "_"
                  + np.floor(B["Longitude"] / BLOCK_DEG).astype(int).astype(str))
    if CBE:
        B = B[(B["CBE_pct_wet"].abs() <= 10) & (B["CBE_pct_dry"].abs() <= 10)].copy()
        log(f"CBE-pass subset: {len(B)} wells")
    B["shallow_deep"] = np.where(pd.to_numeric(B["Depth"], errors="coerce") > 150,
                                 "deep >150 m", "shallow <=150 m")


    def deltas(df, form):
        out = {}
        for v in V:
            w, d = df[f"{v}_wet"], df[f"{v}_dry"]
            if form == "logratio" and v not in ("pH", "Eh"):
                both = pd.concat([B[f"{v}_wet"], B[f"{v}_dry"]])
                c = max(np.nanpercentile(both[both > 0], 5), 1e-3)
                out[v] = np.log(d.clip(lower=0) + c) - np.log(w.clip(lower=0) + c)
            else:
                out[v] = d - w
        out = pd.DataFrame(out)
        out["block"] = df["block"].values
        return out.dropna()


    def rank_normal(X):
        r = np.apply_along_axis(stats.rankdata, 0, X)
        return stats.norm.ppf((r - 0.5) / X.shape[0])


    def as_links(X):
        pc = PCMCI(dataframe=pp.DataFrame(rank_normal(X), var_names=V),
                   cond_ind_test=ParCorr(significance="analytic"), verbosity=0)
        r = pc.run_pcmciplus(tau_min=0, tau_max=0, pc_alpha=ALPHA, max_conds_dim=MAX_COND)
        g, val, p = r["graph"][:, :, 0], r["val_matrix"][:, :, 0], r["p_matrix"][:, :, 0]
        return {V[i]: (g[i, 0], val[i, 0], p[i, 0]) for i in range(1, len(V)) if g[i, 0] != ""}


    strata = [("pooled", "all", B)] + [("zone", z, g) for z, g in B.groupby("Zone")] \
        + [("depth", z, g) for z, g in B.groupby("shallow_deep")]
    pt_rows, bs_rows = [], []
    for stratum, level, g in strata:
        for form in ["diff", "logratio"]:
            D = deltas(g, form)
            if len(D) < MIN_N:
                continue
            X, blocks = D[V].to_numpy(float), D["block"].to_numpy()
            links = as_links(X)
            for v, (o, r, p) in links.items():
                pt_rows.append(dict(stratum=stratum, level=level, form=form, n=len(D), variable=v,
                                    orientation=o, partial_r=r, p=p))
            ub = np.unique(blocks); idx_of = {b: np.where(blocks == b)[0] for b in ub}
            cnt = dict.fromkeys(V[1:], 0)
            for _ in range(N_BOOT):
                idx = np.concatenate([idx_of[b] for b in rng.choice(ub, len(ub))])
                try:
                    for v in as_links(X[idx]):
                        cnt[v] += 1
                except Exception:
                    pass
            for v in V[1:]:
                bs_rows.append(dict(stratum=stratum, level=level, form=form, n=len(D), blocks=len(ub),
                                    variable=v, freq_block=cnt[v] / N_BOOT))
            top = sorted(((v, c / N_BOOT) for v, c in cnt.items() if c / N_BOOT >= 0.3), key=lambda t: -t[1])
            log(f"{level:22s} {form:8s} n={len(D):3d} point={ {v: round(x[1], 2) for v, x in links.items()} } "
                f"block>=0.3: {[(v, round(f, 2)) for v, f in top]}  ({time.time() - T0:.0f}s)")

    pd.DataFrame(pt_rows).to_csv(TABLE_DIR / f"lr_T01_point_estimates{SFX}.csv", index=False)
    pd.DataFrame(bs_rows).to_csv(TABLE_DIR / f"lr_T02_block_bootstrap{SFX}.csv", index=False)
    log(f"Done in {time.time() - T0:.0f}s")
    LOG.close()


# ----------------------------------------------------------------------------
# Step 39c [active] — Log-ratio check restricted to wells passing |CBE|<=10% in both seasons
# source: scripts/39_logratio_method_bias.py --cbe
# ----------------------------------------------------------------------------
def step_39c():
    _saved = sys.argv
    sys.argv = [sys.argv[0]] + ['--cbe']
    try:
        step_39()
    finally:
        sys.argv = _saved

# ----------------------------------------------------------------------------
# Step 40 [active] — Resubmission figures (Figs 1-4, Fig S1)
# source: scripts/40_resubmission_figures.py
# ----------------------------------------------------------------------------
def step_40():
    """
    Paper 4 / Step 40: main and supplementary figures for the Sci Rep
    resubmission (Dec 2026). Reads only the tables written by scripts 35-39
    (plus the cohort parquets for the map), so every figure traces to a table.

      rv_F1_study_area.png         wells by zone, seasonal and decadal cohorts
      rv_F2_comparability.png      what the three campaigns can and cannot support
      rv_F3_seasonal_links.png     seasonal As links: stability, zone test, log-ratio
      rv_F4_decadal_change.png     decadal change, season-matched
      rv_S1_classifier.png         classifier vs persistence baseline

    Colour: categorical slots 1-3 of the reference palette (blue, orange, aqua;
    all-pairs validated) for the three coastal zones; Z4 Inland in neutral grey;
    marker shape is the second encoding. Single-series panels use slot 1.
    """
    from pathlib import Path
    import sys

    import geopandas as gpd
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd


    T = TABLE_DIR
    INK, INK2, GRID = "#191919", "#666666", "#e3e3e3"
    BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#9a9a9a"
    ZONES = ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine", "Z3_Chittagong_Coastal", "Z4_Inland"]
    ZLAB = {"Z1_Ganges_Tidal": "Z1 Ganges Tidal", "Z2_Meghna_Estuarine": "Z2 Meghna Estuarine",
            "Z3_Chittagong_Coastal": "Z3 Chittagong Coastal", "Z4_Inland": "Z4 Inland"}
    ZCOL = dict(zip(ZONES, [BLUE, ORANGE, AQUA, GREY]))
    ZMRK = dict(zip(ZONES, ["o", "s", "^", "D"]))

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 9,
        "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
        "text.color": INK, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
        "savefig.dpi": 300, "savefig.bbox": "tight", "figure.facecolor": "white",
    })


    def panel(ax, letter):
        ax.text(-0.12, 1.04, letter, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")


    def hgrid(ax, axis="y"):
        ax.grid(axis=axis, color=GRID, lw=0.5); ax.set_axisbelow(True)


    # ================================================================ F1 map
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    C = pd.read_parquet(PROCESSED_DIR / "tier_C_decadal_wide_v2.parquet")
    geo = GIS_DISTRICTS
    dist = gpd.read_file(geo)
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 4.3))
    for ax, w, title in [(axs[0], B, f"Seasonal: 2020 wet vs 2021 dry\n(n = {len(B)} wells)"),
                         (axs[1], C, f"Decadal: 2012–13 vs 2021\n(n = {len(C)} wells)")]:
        dist.plot(ax=ax, facecolor="#f4f4f4", edgecolor="#c8c8c8", lw=0.3)
        for z in ZONES:
            g = w[w["Zone"] == z]
            if len(g):
                ax.scatter(g["Longitude"], g["Latitude"], s=9, marker=ZMRK[z], facecolor=ZCOL[z],
                           edgecolor="white", lw=0.3, label=f"{ZLAB[z]} ({len(g)})", zorder=3)
        ax.set_title(title, loc="left"); ax.set_aspect("equal")
        ax.set_xlabel("Longitude (°E)"); ax.set_ylabel("Latitude (°N)")
        ax.set_xlim(88.0, 92.8); ax.set_ylim(20.5, 26.7)
        ax.legend(loc="upper right", fontsize=6.5, handletextpad=0.3, markerscale=1.4)
    panel(axs[0], "a"); panel(axs[1], "b")
    fig.savefig(FIGURE_DIR / "rv_F1_study_area.png"); plt.close(fig)

    # ================================================================ F2 comparability
    cal = pd.read_csv(T / "ca_T02_sampling_calendar.csv")
    cbe = pd.read_csv(T / "ca_T03_cbe_by_epoch.csv")
    asi = pd.read_csv(T / "ca_T07_arsenic_interval.csv")
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 5.6))
    # a calendar: campaign x calendar month grid (sample counts)
    ax = axs[0, 0]
    cal = cal[cal["month"] != "NaT"].copy()
    cal["mo"] = pd.PeriodIndex(cal["month"], freq="M")
    cal["camp"] = np.where(cal["src"].str.startswith("2012"), "2012–13 ", "2020–21 ") + cal["Season"].str.lower()
    cal["moy"] = [p.month for p in cal["mo"]]
    camps = ["2012–13 wet", "2012–13 dry", "2020–21 wet", "2020–21 dry"]
    G = cal.groupby(["camp", "moy"])["n_samples"].sum().unstack().reindex(index=camps, columns=range(1, 13)).fillna(0)
    ax.imshow(np.where(G.values > 0, np.log10(G.values + 1), np.nan), cmap="Blues", vmin=0, vmax=2.6, aspect="auto")
    for i in range(G.shape[0]):
        for j in range(12):
            v = int(G.values[i, j])
            if v:
                ax.text(j, i, str(v), ha="center", va="center", fontsize=6.5, color="white" if v > 40 else INK)
    ax.set_xticks(range(12), list("JFMAMJJASOND")); ax.set_yticks(range(4), camps)
    ax.tick_params(length=0); [sp.set_visible(False) for sp in ax.spines.values()]
    ax.set_title("Samples by calendar month (Tier C wells)", loc="left"); panel(ax, "a")
    # b CBE share > 10 %
    ax = axs[0, 1]
    cb = cbe[cbe["set"].str.contains("all GW")].copy()
    cb["lab"] = cb["set"].str.replace(" all GW", "") + " " + cb["season"].str.lower()
    ax.barh(cb["lab"], cb["share_gt10"] * 100, color=BLUE, height=0.6)
    for y, v in enumerate(cb["share_gt10"] * 100):
        ax.text(v + 1, y, f"{v:.0f}%", va="center", fontsize=7, color=INK)
    ax.set_xlabel("Samples with |charge-balance error| > 10 % (%)"); ax.set_xlim(0, 100)
    ax.set_title("Ion-balance quality", loc="left"); hgrid(ax, "x"); panel(ax, "b")
    # c Na/Cl by campaign: medians from script 38 (season-matched pairs for Z1-Z3,
    #   Tier B wet/dry for Z4)
    ax = axs[1, 0]
    ir4 = pd.read_csv(T / "ir_T04_season_matched_ratios.csv").query("variable=='NaCl_molar' and not cbe_pass_only")
    ir1 = pd.read_csv(T / "ir_T01_paired_change.csv").query("variable=='NaCl_molar' and cohort=='TierB_seasonal'")
    camps = ["2012–13 wet", "2012–13 dry", "2020 wet", "2021 dry"]
    xs = np.arange(4)
    for z in ZONES:
        if z == "Z4_Inland":
            r = ir1[ir1.level == z].iloc[0]
            y = [np.nan, np.nan, r.median_before, r.median_after]
        else:
            w_ = ir4[(ir4.level == z) & ir4.scenario.str.startswith("S2")].iloc[0]
            d_ = ir4[(ir4.level == z) & ir4.scenario.str.startswith("S3")].iloc[0]
            y = [w_.median_before, d_.median_before, w_.median_after, d_.median_after]
        ax.plot(xs, y, marker=ZMRK[z], color=ZCOL[z], lw=1.6, ms=5, label=ZLAB[z])
    ax.axhline(0.86, color=INK2, lw=0.8, ls="--"); ax.text(-0.1, 0.875, "seawater 0.86", fontsize=6.5, color=INK2)
    ax.set_xticks(xs, camps); ax.set_ylabel("Median Na/Cl (molar)")
    ax.legend(fontsize=6.5, loc="upper right")
    ax.set_title("Na/Cl by campaign", loc="left"); hgrid(ax); panel(ax, "c")
    # d arsenic interval change
    ax = axs[1, 1]
    a = asi[asi["level"] == "all"].set_index("scenario")
    order = ["S0_as_published", "S1_dry_endpoint", "S2_wet_matched", "S3_dry_matched", "S4_strict"]
    lab = ["as published", "dry endpoint", "wet matched", "dry matched", "strict"]
    a = a.reindex(order)
    left = np.zeros(len(a))
    for col, c, nm in [("down", BLUE, "decrease"), ("indeterminate", "#d0d0d0", "within kit interval"), ("up", ORANGE, "increase")]:
        v = a[col].to_numpy() / a["n"].to_numpy() * 100
        ax.barh(lab, v, left=left, color=c, height=0.6, edgecolor="white", lw=1, label=nm)
        left += v
    ax.set_xlabel("Paired wells (%)"); ax.set_xlim(0, 100); ax.invert_yaxis()
    ax.set_title("Decadal arsenic change, field-kit intervals", loc="left")
    ax.legend(fontsize=6.5, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.38)); panel(ax, "d")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "rv_F2_comparability.png"); plt.close(fig)

    # ================================================================ F3 seasonal links
    pp2 = pd.read_csv(T / "pp_T02_bootstrap.csv").query("cohort=='TierB_seasonal'")
    het = pd.read_csv(T / "pp_T03_zone_heterogeneity.csv").query("cohort=='TierB_seasonal'")
    lr2 = pd.read_csv(T / "lr_T02_block_bootstrap.csv")
    VARS = ["Fe", "PO4", "HCO3", "pH", "Eh", "Mn", "NO3"]
    VLAB = {"PO4": "PO$_4$", "HCO3": "HCO$_3$", "NO3": "NO$_3$"}
    fig = plt.figure(figsize=(7.2, 6.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.1, 1])
    # a stability matrix
    ax = fig.add_subplot(gs[0, :])
    rows = [("pooled", "all", "All wells")] + [("zone", z, ZLAB[z]) for z in ZONES] + \
           [("depth", "shallow <=150 m", "Shallow ≤150 m"), ("depth", "deep >150 m", "Deep >150 m")]
    M = np.full((len(rows), len(VARS)), np.nan); ns = []
    for i, (st, lev, _) in enumerate(rows):
        g = pp2[(pp2.stratum == st) & (pp2.level == lev)]
        ns.append(int(g["n"].iloc[0]) if len(g) else 0)
        for j, v in enumerate(VARS):
            r = g[g.variable == v]
            if len(r):
                M[i, j] = r["freq_block"].iloc[0]
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if np.isfinite(M[i, j]) and M[i, j] >= 0.3:
                ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=7,
                        color="white" if M[i, j] > 0.6 else INK)
    ax.set_xticks(range(len(VARS)), [f"Δ{VLAB.get(v, v)}" for v in VARS])
    ax.set_yticks(range(len(rows)), [f"{r[2]} (n={n})" for r, n in zip(rows, ns)])
    ax.tick_params(length=0); [s.set_visible(False) for s in ax.spines.values()]
    null = pp2[(pp2.stratum == "pooled")]["null_adjacency_rate"].iloc[0]
    ax.set_title(f"Share of 200 spatial-block bootstraps with ΔAs adjacent to each variable"
                 f"\n(values ≥0.30 shown; permutation-null rate ≈ {null:.2f})", loc="left", fontsize=8)
    cb_ = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01); cb_.outline.set_visible(False)
    panel(ax, "a")
    # b zone forest plot for Fe and PO4
    ax = fig.add_subplot(gs[1, 0])
    yt, yl = [], []
    y = 0
    for v in ["Fe", "PO4"]:
        hz = het[(het.variable == v) & (het.zone.isin(ZONES))]
        hq = het[(het.variable == v) & (het.zone == "HETEROGENEITY")].iloc[0]
        for z in ZONES:
            r = hz[hz.zone == z].iloc[0]
            ax.errorbar(r.partial_spearman, y, xerr=[[r.partial_spearman - r.ci_lo], [r.ci_hi - r.partial_spearman]],
                        fmt=ZMRK[z], color=ZCOL[z], ms=5, lw=1.2, capsize=0)
            yt.append(y); yl.append(f"{ZLAB[z].split()[0]} (n={int(r.n)})"); y += 1
        ax.text(0.98, y - 4.75, f"Δ{VLAB.get(v, v)}: Cochran Q p = {hq.p_heterogeneity:.2f}", ha="right",
                va="center", fontsize=7, transform=ax.get_yaxis_transform())
        y += 0.8
    ax.axvline(0, color=INK2, lw=0.6)
    ax.set_ylim(y - 0.4, -1.0)
    ax.set_yticks(yt, yl); hgrid(ax, "x")
    ax.set_xlabel("Partial Spearman ρ with ΔAs (95% CI)")
    ax.set_title("Do zones differ?", loc="left"); panel(ax, "b")
    # c diff vs log-ratio
    ax = fig.add_subplot(gs[1, 1])
    levs = [("all", "All"), ("Z1_Ganges_Tidal", "Z1"), ("Z4_Inland", "Z4"), ("shallow <=150 m", "Shallow")]
    w = 0.2; xs = np.arange(len(levs))
    for k, (v, form, col, hatch) in enumerate([("Fe", "diff", BLUE, None), ("Fe", "logratio", BLUE, "////"),
                                               ("PO4", "diff", ORANGE, None), ("PO4", "logratio", ORANGE, "////")]):
        vals = []
        for lev, _ in levs:
            r = lr2[(lr2.level == lev) & (lr2.form == form) & (lr2.variable == v)]
            vals.append(r["freq_block"].iloc[0] if len(r) else np.nan)
        ax.bar(xs + (k - 1.5) * w, vals, w * 0.9, color=col if hatch is None else "white", edgecolor=col,
               hatch=hatch, lw=0.8, label=f"Δ{VLAB.get(v, v)}, {'difference' if form == 'diff' else 'log ratio'}")
    ax.set_xticks(xs, [l for _, l in levs]); ax.set_ylim(0, 1); hgrid(ax)
    ax.set_ylabel("Block-bootstrap adjacency frequency")
    ax.set_title("Robust to a campaign method change?", loc="left")
    ax.legend(fontsize=6.3, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.12)); panel(ax, "c")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "rv_F3_seasonal_links.png"); plt.close(fig)

    # ================================================================ F4 decadal
    ir4 = pd.read_csv(T / "ir_T04_season_matched_ratios.csv")
    ca5 = pd.read_csv(T / "ca_T05_paired_change.csv")
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 3.0))
    CZ = ZONES[:3]
    # a dCl across scenarios per zone
    ax = axs[0]
    sc = ["S0_as_published", "S1_dry_endpoint", "S2_wet_matched", "S3_dry_matched"]
    sl = ["as published", "dry endpoint", "wet matched", "dry matched"]
    for k, z in enumerate(CZ):
        g = ca5[(ca5.stratum == "zone") & (ca5.level == z) & (ca5.analyte == "Cl")].set_index("scenario").reindex(sc)
        yy = np.arange(len(sc)) + (k - 1) * 0.22
        ax.errorbar(g["median_delta"], yy, xerr=[g["median_delta"] - g["ci_lo"], g["ci_hi"] - g["median_delta"]],
                    fmt=ZMRK[z], color=ZCOL[z], ms=4, lw=1, capsize=0, label=ZLAB[z].split()[0])
    ax.axvline(0, color=INK2, lw=0.6); ax.set_yticks(range(len(sc)), sl); ax.invert_yaxis()
    ax.set_xlabel("Median ΔCl (mg L$^{-1}$, 95% CI)"); ax.set_xscale("symlog", linthresh=50)
    ax.set_xticks([-1000, -300, -100, 0, 100], ["−1000", "−300", "−100", "0", "100"]); ax.minorticks_off()
    ax.set_title("Chloride, by season pairing", loc="left")
    ax.legend(fontsize=6.5, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.22))
    hgrid(ax, "x"); panel(ax, "a")
    # b,c wet-matched Na/Cl and BEX change
    for ax, v, ttl, xl, letter in [(axs[1], "NaCl_molar", "Na/Cl, wet matched", "Median ΔNa/Cl (molar)", "b"),
                                   (axs[2], "BEX_meq", "Base-exchange index, wet matched", "Median ΔBEX (meq L$^{-1}$)", "c")]:
        g = ir4[(ir4.scenario.str.startswith("S2")) & (~ir4.cbe_pass_only) & (ir4.variable == v)]
        labs = ["pooled"] + CZ
        nl = []
        for i, lev in enumerate(labs):
            r = g[g.level == lev]
            if not len(r):
                continue
            r = r.iloc[0]
            col = INK if lev == "pooled" else ZCOL[lev]
            mk = "o" if lev == "pooled" else ZMRK[lev]
            ax.errorbar(r.median_change, i, xerr=[[r.median_change - r.ci_lo], [r.ci_hi - r.median_change]],
                        fmt=mk, color=col, ms=5, lw=1.2, capsize=0)
            nl.append(f"{'All' if lev == 'pooled' else lev[:2]} (n={r.n}){'*' if r.q_bh < 0.05 else ''}")
        ax.axvline(0, color=INK2, lw=0.6)
        ax.set_yticks(range(len(nl)), nl); ax.invert_yaxis()
        ax.set_xlabel(xl); ax.set_title(ttl, loc="left"); hgrid(ax, "x"); panel(ax, letter)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "rv_F4_decadal_change.png"); plt.close(fig)

    # ================================================================ S1 classifier
    cr = pd.read_csv(T / "cr_T02_pooled_auc.csv").query("subset=='all'")
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.8), sharey=True)
    cfg = [("persist", "As_wet", "Wet-season As only (no model)", GREY),
           ("published", "RF", "Random forest, as published", BLUE),
           ("noAs", "RF", "Random forest without wet-season As", ORANGE)]
    for ax, thr, ttl in [(axs[0], "BD_50", "As > 50 µg L$^{-1}$"), (axs[1], "WHO_10", "As > 10 µg L$^{-1}$")]:
        for k, (fs, m, lab_, col) in enumerate(cfg):
            for j, sch in enumerate(["LOZO", "block5"]):
                r = cr[(cr.threshold == thr) & (cr.scheme == sch) & (cr.featset == fs) & (cr.model == m)].iloc[0]
                x = j + (k - 1) * 0.22
                ax.errorbar(x, r.pooled_auc, yerr=[[r.pooled_auc - r.pooled_lo], [r.pooled_hi - r.pooled_auc]],
                            fmt="o", color=col, ms=5, lw=1.2, capsize=0, label=lab_ if j == 0 else None)
        ax.set_xticks([0, 1], ["Leave one zone out", "Spatial blocks (5-fold)"])
        ax.axhline(0.5, color=INK2, lw=0.6, ls="--"); ax.set_ylim(0.45, 0.95); hgrid(ax)
        ax.set_title(ttl, loc="left")
    axs[0].set_ylabel("Pooled out-of-fold AUC (95% CI)")
    axs[1].legend(fontsize=6.5, loc="lower right")
    panel(axs[0], "a"); panel(axs[1], "b")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "rv_S1_classifier.png"); plt.close(fig)
    print("figures written to", FIGURE_DIR)


# ----------------------------------------------------------------------------
# Step 41 [active] — Supplementary Tables S1-S12 (LaTeX fragments)
# source: scripts/41_supplementary_tables.py
# ----------------------------------------------------------------------------
def step_41():
    """
    Paper 4 / Step 41: Supplementary Information tables for the Sci Rep
    resubmission (Dec 2026). Every table is generated from a CSV written by
    steps 35-39 and saved as a LaTeX fragment (output/tables/si_*.tex) that
    Supplementary.tex inputs.

      si_T1_cohort_flow       decadal cohort flow (ca_T01)
      si_T2_cbe               charge-balance error by campaign (ca_T03)
      si_T3_spec_grid         As-adjacent sets across 8 PCMCI+ specifications (pp_T01)
      si_T4_stability         bootstrap stability, primary spec (pp_T02)
      si_T5_heterogeneity     Cochran's Q per variable (pp_T03)
      si_T6_logratio          difference vs log-ratio vs CBE-pass (lr_T02[_cbe])
      si_T7_decadal_change    median decadal change by pairing and zone (ca_T05)
      si_T8_ion_ratios        Na/Cl and BEX, season-matched (ir_T04)
      si_T9_classifier        pooled AUC (cr_T02)
      si_T10_transfer_audit   harmonisation errors behind the withdrawn transfer (static)
      si_T11_seasonal_as      seasonal change in arsenic by zone and depth (Tier B)
      si_T12_ion_changes      all major-ion and index changes by zone, with Kruskal-Wallis (ir_T01, ir_T02)
    """
    from pathlib import Path
    import sys

    import numpy as np
    import pandas as pd

    from scipy import stats  # noqa: E402

    T = TABLE_DIR
    ZS = {"all": "All", "Z1_Ganges_Tidal": "Z1", "Z2_Meghna_Estuarine": "Z2",
          "Z3_Chittagong_Coastal": "Z3", "Z4_Inland": "Z4",
          "shallow <=150 m": "Shallow $\\leq$150\\,m", "deep >150 m": "Deep $>$150\\,m", "pooled": "All"}
    VT = {"PO4": "PO$_4$", "HCO3": "HCO$_3$", "SO4": "SO$_4$", "NO3": "NO$_3$",
          "NaCl_molar": "Na/Cl", "BEX_meq": "BEX"}


    def esc(x):
        return str(x).replace("%", "\\%").replace("_", "\\_").replace("&", "\\&")


    def write(name, df, colfmt, caption, label):
        body = df.to_latex(index=False, escape=False, column_format=colfmt, na_rep="--")
        size = "\\scriptsize\n\\setlength{\\tabcolsep}{3pt}\n" if df.shape[1] >= 8 else "\\footnotesize\n"
        tex = ("\\begin{table}[!htbp]\n\\centering\n" + size +
               f"\\caption{{{caption}}}\\label{{{label}}}\n{body}\\end{{table}}\n")
        (T / f"{name}.tex").write_text(tex)
        print("wrote", name)


    def f(x, d=2):
        return "--" if pd.isna(x) else f"{x:.{d}f}"


    def q(x):
        return "--" if pd.isna(x) else ("$<$0.001" if x < 0.001 else f"{x:.3f}")


    # T1 cohort flow
    t = pd.read_csv(T / "ca_T01_cohort_flow.csv")
    t["step"] = t["step"].map(esc)
    t = t.rename(columns={"step": "Step", "units_or_records": "Records or units", "wells": "Wells"})
    for c in ["Records or units", "Wells"]:
        t[c] = t[c].map(lambda v: "--" if pd.isna(v) else f"{int(v):,}")
    write("si_T1_cohort_flow", t, "lrr",
          "Flow of the decadal cohort from raw records to paired wells. S0--S4 are the season pairings of the "
          "comparability audit: S0 as published (2012--13 all against the 2020 wet and 2021 dry mean), S1 2021 dry "
          "endpoint, S2 wet against 2020 wet, S3 dry against 2021 dry, S4 S1 restricted to matched depth and "
          "passing charge balance in both epochs. The audit builds pairings from sample-level records and counts 224 S1 "
          "pairs, while the conditional-independence and ion-ratio analyses use the 223 wells that have a baseline row "
          "in the matched-wells table.", "tab:flow")

    # T2 CBE
    t = pd.read_csv(T / "ca_T03_cbe_by_epoch.csv")
    t = pd.DataFrame({"Set": t["set"].map(esc), "Season": t["season"], "$n$": t["n"],
                      "Median $|$CBE$|$ (\\%)": t["median_abs_cbe"].map(lambda v: f(v, 1)),
                      "$>$10\\,\\% (share)": t["share_gt10"].map(f), "$>$20\\,\\% (share)": t["share_gt20"].map(f)})
    write("si_T2_cbe", t, "llrrrr", "Charge-balance error by campaign and season.", "tab:cbe")

    # T3 specification grid
    p = pd.read_csv(T / "pp_T01_point_estimates.csv")
    rows = []
    for (coh, lev), g in p.groupby(["cohort", "level"], sort=False):
        r = {"Cohort": "Seasonal" if coh.startswith("TierB") else "Decadal", "Stratum": ZS.get(lev, lev),
             "$n$": int(g["n"].iloc[0])}
        for (vs, te, al), h in g.groupby(["varset", "test", "alpha"]):
            adj = h[h["adjacent"]]["variable"].tolist()
            key = f"{'R' if vs == 'reduced' else 'F'}/{'rk' if te == 'rank' else 'lin'}/{al:g}"
            r[key] = ", ".join(VT.get(v, v) for v in adj) or "none"
        rows.append(r)
    t = pd.DataFrame(rows)
    order = ["Cohort", "Stratum", "$n$", "R/rk/0.01", "R/rk/0.05", "R/lin/0.01", "R/lin/0.05",
             "F/rk/0.01", "F/rk/0.05", "F/lin/0.01", "F/lin/0.05"]
    write("si_T3_spec_grid", t[order], "llr" + "p{1.25cm}" * 8,
          "Variables adjacent to the change in arsenic under eight PCMCI+ specifications. R, 14 variables "
          "(EC and TDS excluded); F, 16 variables; rk, rank-based partial correlation; lin, linear partial "
          "correlation; 0.01 and 0.05, the PC significance level. R/rk/0.01 is the primary specification.",
          "tab:specgrid")

    # T4 stability (primary spec)
    b = pd.read_csv(T / "pp_T02_bootstrap.csv")
    rows = []
    for (coh, st, lev), g in b.groupby(["cohort", "stratum", "level"], sort=False):
        top = g.sort_values("freq_block", ascending=False).head(3)
        rows.append({"Cohort": "Seasonal" if coh.startswith("TierB") else "Decadal", "Stratum": ZS.get(lev, lev),
                     "$n$": int(g["n"].iloc[0]), "Blocks": int(g["blocks"].iloc[0]),
                     "Top variables, iid / block stability": "; ".join(
                         f"{VT.get(r.variable, r.variable)} {r.freq_iid:.2f}/{r.freq_block:.2f}" for r in top.itertuples()),
                     "Null rate": f(g["null_adjacency_rate"].iloc[0], 3)})
    write("si_T4_stability", pd.DataFrame(rows), "llrrp{6.5cm}r",
          "Bootstrap stability of arsenic links under the primary specification: share of 200 resamples of wells "
          "(iid) and of 200 resamples of 0.25\\textdegree{} cells (block) in which each variable stayed adjacent to "
          "the change in arsenic. Null rate: share of 100 permutations (arsenic changes shuffled) giving any link.",
          "tab:stability")

    # T5 heterogeneity
    h = pd.read_csv(T / "pp_T03_zone_heterogeneity.csv")
    rows = []
    for (coh, v), g in h.groupby(["cohort", "variable"], sort=False):
        zz = g[g.zone != "HETEROGENEITY"]; hq = g[g.zone == "HETEROGENEITY"].iloc[0]
        r = {"Cohort": "Seasonal" if coh.startswith("TierB") else "Decadal", "Variable": VT.get(v, v)}
        for z in ["Z1_Ganges_Tidal", "Z2_Meghna_Estuarine", "Z3_Chittagong_Coastal", "Z4_Inland"]:
            e = zz[zz.zone == z]
            r[ZS[z]] = "--" if e.empty else f"{e.partial_spearman.iloc[0]:.2f}"
        r.update({"$Q$": f(hq.cochran_Q), "df": int(hq["df"]), "$p$": q(hq.p_heterogeneity), "$q$": q(hq.q_bh)})
        rows.append(r)
    write("si_T5_heterogeneity", pd.DataFrame(rows), "llrrrrrrrr",
          "Between-zone heterogeneity of arsenic links. Per-zone partial Spearman correlation of the change in "
          "arsenic with each variable, conditioned on the pooled adjacency set, and Cochran's $Q$ on "
          "Fisher-transformed estimates with Benjamini--Hochberg $q$ within cohort.", "tab:het")

    # T6 log ratio and CBE-pass
    parts = []
    for sfx, lab in [("", "all wells"), ("_cbe", "CBE pass")]:
        fp = T / f"lr_T02_block_bootstrap{sfx}.csv"
        if fp.exists():
            d = pd.read_csv(fp); d["subset"] = lab; parts.append(d)
    if parts:
        d = pd.concat(parts)
        d = d[d.variable.isin(["Fe", "PO4", "HCO3", "Mn", "Eh", "pH", "NO3"])]
        piv = d.pivot_table(index=["subset", "level", "n"], columns=["form", "variable"], values="freq_block")
        rows = []
        for (sub, lev, n), r in piv.iterrows():
            row = {"Subset": sub, "Stratum": ZS.get(lev, lev), "$n$": int(n)}
            for form in ["diff", "logratio"]:
                for v in ["Fe", "PO4", "HCO3"]:
                    row[f"{VT.get(v, v)} {'diff' if form == 'diff' else 'log'}"] = f(r.get((form, v), np.nan))
            rows.append(row)
        write("si_T6_logratio", pd.DataFrame(rows), "llr" + "r" * 6,
              "Spatial-block bootstrap stability (200 resamples) of the iron, phosphate and bicarbonate links for "
              "seasonal changes computed as differences (diff) and as log ratios (log), for all wells and for wells "
              "passing $|$CBE$|\\leq$10\\,\\% in both seasons.", "tab:logratio")

    # T7 decadal change
    c = pd.read_csv(T / "ca_T05_paired_change.csv")
    c = c[c.stratum.isin(["all", "zone"]) & c.analyte.isin(["Cl", "Na", "PO4", "HCO3", "SO4", "EC"])]
    SCN = {"S0_as_published": "S0", "S1_dry_endpoint": "S1", "S2_wet_matched": "S2", "S3_dry_matched": "S3",
           "S4_strict": "S4"}
    c = c[c.scenario.isin(SCN)]
    c["cell"] = c.apply(lambda r: f"{r.median_delta:.3g} ({q(r.q_bh)})", axis=1)
    piv = c.pivot_table(index=["analyte", "level"], columns="scenario", values="cell", aggfunc="first")
    piv = piv.reindex(columns=list(SCN)).reset_index()
    piv["level"] = piv["level"].map(lambda v: ZS.get(v, v))
    piv["analyte"] = piv["analyte"].map(lambda v: VT.get(v, v))
    piv.columns = ["Solute", "Stratum"] + list(SCN.values())
    write("si_T7_decadal_change", piv, "ll" + "r" * 5,
          "Median decadal change (mg\\,L$^{-1}$; EC in \\textmu S\\,cm$^{-1}$) with Benjamini--Hochberg $q$ of the Wilcoxon signed-rank test, by "
          "season pairing (Supplementary Table~\\ref{tab:flow}) and zone.", "tab:decadal")

    # T8 ion ratios
    r8 = pd.read_csv(T / "ir_T04_season_matched_ratios.csv")
    r8["Pairing"] = r8["scenario"].str.slice(0, 2) + np.where(r8["cbe_pass_only"], ", CBE pass", "")
    r8 = pd.DataFrame({"Pairing": r8["Pairing"], "Stratum": r8["level"].map(lambda v: ZS.get(v, v)),
                       "Variable": r8["variable"].map(lambda v: VT.get(v, v)), "$n$": r8["n"],
                       "Before": r8["median_before"].map(lambda v: f"{v:.3g}"),
                       "After": r8["median_after"].map(lambda v: f"{v:.3g}"),
                       "Change [95\\% CI]": [f"{a:.3g} [{lo:.3g}, {hi:.3g}]" for a, lo, hi in
                                             zip(r8.median_change, r8.ci_lo, r8.ci_hi)],
                       "$q$": r8["q_bh"].map(q)})
    r8 = r8[r8.Variable.isin(["Cl", "Na/Cl", "BEX"])]
    write("si_T8_ion_ratios", r8, "lllrrrlr",
          "Chloride (mg\\,L$^{-1}$), molar Na/Cl and base-exchange index (BEX, meq\\,L$^{-1}$) in season-matched "
          "decadal pairs. S2, 2012--13 wet against 2020 wet; S3, 2012--13 dry against 2021 dry.", "tab:ionratios")

    # T9 classifier
    k = pd.read_csv(T / "cr_T02_pooled_auc.csv")
    FS = {"persist": "Wet-season As only", "published": "As published", "noAs": "Without wet-season As"}
    k = pd.DataFrame({"Subset": k["subset"].map({"all": "All", "cbe_pass": "CBE pass"}),
                      "Threshold": k["threshold"].map({"BD_50": "50\\,\\textmu g\\,L$^{-1}$", "WHO_10": "10\\,\\textmu g\\,L$^{-1}$"}),
                      "Validation": k["scheme"].map({"LOZO": "Zone hold-out", "block5": "Spatial blocks"}),
                      "Inputs": k["featset"].map(FS),
                      "Model": k["model"].map({"As_wet": "none", "RF": "Random forest", "LogReg": "Logistic"}),
                      "$n$ (pos.)": [f"{a} ({b})" for a, b in zip(k.n, k.n_pos)],
                      "AUC [95\\% CI]": [f"{a:.3f} [{lo:.3f}, {hi:.3f}]" for a, lo, hi in
                                         zip(k.pooled_auc, k.pooled_lo, k.pooled_hi)]})
    write("si_T9_classifier", k, "lllllrl",
          "Pooled out-of-fold AUC of dry-season arsenic exceedance from wet-season inputs, with 1,000-sample "
          "stratified bootstrap intervals.", "tab:classifier")

    # T10 transfer audit (static facts from the code and data audit)
    t10 = pd.DataFrame([
        ["NWIS (USA)", "Fe, Mn", "\\textmu g\\,L$^{-1}$ read as mg\\,L$^{-1}$ (factor 1,000)"],
        ["NWIS (USA)", "TDS", "mg\\,L$^{-1}$ mixed with tons per acre-foot"],
        ["NWIS (USA)", "NO$_3$", "as N mixed with as NO$_3$"],
        ["NWIS (USA)", "As, Ca, Fe and others", "sediment results (mg\\,kg$^{-1}$) included"],
        ["NWIS (USA)", "PO$_4$, Eh", "absent, filled with Bangladesh medians"],
        ["BRGM ADES (France)", "Eh", "SANDRE 1301 (water temperature) used; Eh is 1330"],
        ["BRGM ADES (France)", "K", "SANDRE 1337 (chloride) used"],
        ["BRGM ADES (France)", "U", "SANDRE 1367 (potassium) used"],
        ["BRGM ADES (France)", "TDS", "SANDRE 1305 (median 2.0; not dissolved solids)"],
        ["Both", "Inputs", "France used dry-season training features, USA wet-season"],
    ], columns=["Dataset", "Variable", "Problem"])
    write("si_T10_transfer_audit", t10, "llp{8cm}",
          "Harmonisation errors found in the zero-shot transfer of the earlier version, which was withdrawn.",
          "tab:transfer")

    # T11 seasonal change in arsenic (R3: dAs never summarised)
    B = pd.read_parquet(PROCESSED_DIR / "tier_B_seasonal_wide.parquet")
    B["dAs"] = B["As_dry"] - B["As_wet"]
    B["depth"] = np.where(pd.to_numeric(B["Depth"], errors="coerce") > 150, "deep >150 m", "shallow <=150 m")
    rng = np.random.default_rng(RANDOM_SEED)
    rows, ps = [], []
    for lev, g in [("all", B)] + list(B.groupby("Zone")) + list(B.groupby("depth")):
        d = g["dAs"].dropna().to_numpy()
        bs = np.median(rng.choice(d, (2000, len(d))), axis=1)
        p_ = stats.wilcoxon(d[d != 0]).pvalue
        ps.append(p_)
        rows.append({"Stratum": ZS.get(lev, lev), "$n$": len(d),
                     "Median wet (\\textmu g\\,L$^{-1}$)": f"{g['As_wet'].median():.2f}",
                     "Median dry": f"{g['As_dry'].median():.2f}",
                     "Median change [95\\% CI]": f"{np.median(d):.2f} [{np.percentile(bs, 2.5):.2f}, {np.percentile(bs, 97.5):.2f}]",
                     "Share rising": f"{np.mean(d > 0):.2f}"})
    o = np.argsort(ps); n = len(ps); qv = np.empty(n)
    qv[o] = np.minimum.accumulate((np.array(ps)[o] * n / np.arange(1, n + 1))[::-1])[::-1]
    for r, qq in zip(rows, np.minimum(qv, 1)):
        r["$q$"] = q(qq)
    write("si_T11_seasonal_as", pd.DataFrame(rows), "lrrrlrr",
          "Seasonal change in arsenic, 2020 wet to 2021 dry, by zone and depth class, with a 2,000-sample bootstrap "
          "interval and Benjamini--Hochberg $q$ of the Wilcoxon signed-rank test.", "tab:seasonalas")

    # T12 all ion changes by zone (R1 comment 3)
    i1 = pd.read_csv(T / "ir_T01_paired_change.csv")
    i2 = pd.read_csv(T / "ir_T02_zone_kruskal.csv")
    i1["cell"] = [f"{m:.3g} [{lo:.3g}, {hi:.3g}]" + ("*" if qq < 0.05 else "") for m, lo, hi, qq in
                  zip(i1.median_change, i1.ci_lo, i1.ci_hi, i1.q_bh)]
    piv = i1.pivot_table(index=["cohort", "variable"], columns="level", values="cell", aggfunc="first")
    cols = ["pooled", "Z1_Ganges_Tidal", "Z2_Meghna_Estuarine", "Z3_Chittagong_Coastal", "Z4_Inland"]
    piv = piv.reindex(columns=[c for c in cols if c in piv.columns])
    kw = i2.set_index(["cohort", "variable"])["q_bh"]
    order = ["Ca", "Mg", "Na", "K", "Cl", "HCO3", "SO4", "NO3", "NaCl_molar", "BEX_meq", "CAI1"]
    rows = []
    for coh in ["TierC_decadal", "TierB_seasonal"]:
        for v in order:
            if (coh, v) not in piv.index:
                continue
            r = {"Cohort": "Decadal (2012--13 to 2021 dry)" if coh.startswith("TierC") else "Seasonal (2020 wet to 2021 dry)",
                 "Variable": {"CAI1": "CAI-1"}.get(v, VT.get(v, v))}
            for c in piv.columns:
                r[ZS.get(c, c)] = piv.loc[(coh, v), c]
            r["KW $q$"] = q(kw.get((coh, v), np.nan))
            rows.append(r)
    write("si_T12_ion_changes", pd.DataFrame(rows).fillna("--"), "ll" + "l" * (len(piv.columns)) + "r",
          "Median change [95\\% bootstrap interval] in major ions (mg\\,L$^{-1}$), molar Na/Cl, base-exchange index "
          "(BEX, meq\\,L$^{-1}$) and chloro-alkaline index (CAI-1), by zone. Asterisks mark Wilcoxon signed-rank $q<0.05$ "
          "(Benjamini--Hochberg within stratum). KW $q$: Kruskal--Wallis test of between-zone difference, "
          "Benjamini--Hochberg within cohort. Decadal values use the 2021 dry endpoint and are affected by the 2021 dry "
          "campaign offset described in the main text, so Supplementary Table~8 gives the season-matched comparison.",
          "tab:ionchanges")



# ============================================================================
# Step registry + CLI dispatcher
# ============================================================================
STEPS = [
    ('01', step_01, 'Build three-tier cohort (Tier A/B/C) from Paper-3 sources', 'active'),
    ('02', step_02, 'Zone assignment + QC (CBE, coverage, dedup)', 'active'),
    ('03', step_03, 'EDA: seasonal/decadal Wilcoxon, zone deltas, salinity-redox', 'active'),
    ('04', step_04, 'Layer 2: pooled PCMCI DAGs + pre-registered hypothesis tests', 'withdrawn'),
    ('05', step_05, 'PCMCI robustness: 200-bootstrap, alpha sweep, NOTEARS triangulation', 'withdrawn'),
    ('06', step_06, 'Zone-stratified PCMCI (H1 mechanism portfolio)', 'withdrawn'),
    ('07', step_07, 'Layer 1: PHREEQC saturation indices (P2) [needs phreeqpy; output shipped]', 'provenance'),
    ('08', step_08, 'SI-augmented PCMCI (seasonal/decadal)', 'withdrawn'),
    ('09', step_09, 'Unified well coordinates (input to GEE driver extraction)', 'provenance'),
    ('10', step_10, 'GEE driver extraction [needs Earth Engine acct; output shipped]', 'provenance'),
    ('11', step_11, 'Seasonal-baseline correction of GEE drivers [runs on the raw .bak]', 'provenance'),
    ('12', step_12, 'M7 regression baselines (Kriging/RF/XGB/MLP) — context only', 'active'),
    ('13', step_13, 'M7 classification baselines (RF headline AUC 0.76/0.82)', 'active'),
    ('14', step_14, 'MAGNET MVP regression', 'deprecated'),
    ('15', step_15, 'MAGNET multi-relational regression', 'deprecated'),
    ('16', step_16, 'MAGNET zone-context regression', 'deprecated'),
    ('17', step_17, 'MAGNET multi-tier B->A pretrain (pretrain hurt)', 'deprecated'),
    ('18', step_18, 'MAGNET v3 endpoint classifier (headline architecture)', 'withdrawn'),
    ('19', step_19, 'MAGNET PHREEQC-SI multitask (hurt classification; negative result)', 'deprecated'),
    ('20', step_20, 'Three-way attribution (As-INCLUDED leakage variant)', 'deprecated'),
    ('20b', step_20b, 'H2 three-way attribution convergence (As-leakage controlled)', 'withdrawn'),
    ('21', step_21, '2030 projection compute (raw probs; reframed to ranks by 21b — required upstream of P1)', 'withdrawn'),
    ('21b', step_21b, 'P1 2030 rank-based projection (headline)', 'withdrawn'),
    ('22', step_22, 'BRGM transfer (As-INCLUDED leakage variant, AUC=1.0 artefact)', 'deprecated'),
    ('22b', step_22b, 'H3 BRGM zero-shot transfer (As-leakage controlled)', 'withdrawn'),
    ('23', step_23, 'H3 USGS NWIS zero-shot transfer', 'withdrawn'),
    ('24', step_24, 'H3 NWIS regime-stratified transfer (Mississippi positive control)', 'withdrawn'),
    ('25', step_25, 'H3 Bangladesh<->BRGM attribution comparison (PO4 mis-application)', 'withdrawn'),
    ('26', step_26, 'H3 BRGM regime-stratified transfer (two-continent)', 'withdrawn'),
    ('27', step_27, 'Manuscript figure rebuild (two-continent summary etc.)', 'withdrawn'),
    ('28', step_28, 'Figure restyle: DAGs', 'withdrawn'),
    ('29', step_29, 'Figure restyle: PHREEQC paired-SI lollipop', 'withdrawn'),
    ('30', step_30, 'Figure restyle: merged Fig 2', 'withdrawn'),
    ('31', step_31, 'Figure restyle: two-continent summary', 'withdrawn'),
    ('32', step_32, 'Packaging: merge main figures into Figure_1-4.png for the journal portal (needs the manuscript figure folder)', 'packaging'),
    ('33', step_33, 'Figure restyle: attribution heatmap (noAs)', 'withdrawn'),
    ('34', step_34, 'Build SI edge-list table', 'withdrawn'),
    ('35', step_35, 'Comparability audit: cohort flow, sampling calendar, CBE, season-matched paired change, arsenic intervals', 'active'),
    ('36', step_36, 'PCMCI+ (tau=0) primary spec + 8-spec grid, block bootstrap, permutation null, zone/depth heterogeneity', 'active'),
    ('37', step_37, 'Classifier audit: persistence baseline, LOZO vs spatial-block AUC, SHAP vs within-zone null (100 draws)', 'active'),
    ('37n', step_37n, 'Classifier audit with 1000-draw SHAP null (reported in SI)', 'active'),
    ('38', step_38, 'Ion ratios: Na/Cl, BEX, CAI-1; season-matched decadal comparisons', 'active'),
    ('39', step_39, 'Log-ratio change vs difference form (method-bias check), block bootstrap', 'active'),
    ('39c', step_39c, 'Log-ratio check restricted to wells passing |CBE|<=10% in both seasons', 'active'),
    ('40', step_40, 'Resubmission figures (Figs 1-4, Fig S1)', 'active'),
    ('41', step_41, 'Supplementary Tables S1-S12 (LaTeX fragments)', 'active'),
]


def _run(sid, func, desc):
    # Isolate steps from each other's global-state mutations. gcastle/NOTEARS
    # (steps 05, 08) flips torch's default dtype to float64 on import, which
    # would otherwise make the MAGNET model (step 18) init as float64 and clash
    # with its float32 feature tensors. Reset to float32 before every step;
    # gcastle re-sets float64 for itself when it runs.
    try:
        import torch
        torch.set_default_dtype(torch.float32)
    except Exception:
        pass
    print(f"\n{'='*78}\n>>> STEP {sid}: {desc}\n{'='*78}", flush=True)
    func()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Paper 4 reproduction pipeline.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--step", help="run a single step id, e.g. 06 or 20b")
    g.add_argument("--from", dest="from_", help="run from this step id to the end")
    g.add_argument("--all", action="store_true", help="run every step in order")
    g.add_argument("--list", action="store_true", help="list steps and exit")
    ap.add_argument("--active", action="store_true",
                    help="with --all/--from: skip steps flagged 'deprecated' or 'withdrawn'")
    ap.add_argument("--include-provenance", action="store_true",
                    help="with --all/--from: also run 'provenance' steps (07 PHREEQC, "
                         "09-11 GEE driver build) that regenerate shipped processed files")
    args = ap.parse_args(argv)

    ids = [s[0] for s in STEPS]
    by_id = {s[0]: s for s in STEPS}

    flags = {"active": "  ", "deprecated": "D ", "withdrawn": "W ",
             "provenance": "P ", "packaging": "K "}
    if args.list or (not args.step and not args.from_ and not args.all):
        print("Paper 4 pipeline steps:")
        for sid, func, desc, status in STEPS:
            print(f"  {flags.get(status, '  ')}{sid:>3}  {desc}")
        print("\n  P = provenance: regenerates a shipped data/processed/ file and "
              "needs an external\n      service or the raw .bak input "
              "(07 PHREEQC engine, 09-11 Google Earth Engine).")
        print("  D = deprecated/ablation branch: documented in the paper, "
              "not a headline result.")
        print("  W = withdrawn: analyses of the earlier submission that the revised paper "
              "withdraws\n      (zone portfolio, MAGNET, PHREEQC, 2030 projection, external "
              "transfer). Kept\n      for transparency; skipped with --active.")
        print("  K = packaging: composes manuscript figures for the journal upload "
              "portal;\n      needs the manuscript figure folder. Run explicitly with --step.")
        print("  --all and --from skip P, K (always) and D (with --active) by default;"
              "\n  add --include-provenance to add P. Single steps always run with --step.")
        return

    if args.step:
        if args.step not in by_id:
            ap.error(f"unknown step {args.step!r}; see --list")
        sid, func, desc, status = by_id[args.step]
        _run(sid, func, desc)
        return

    if args.from_:
        if args.from_ not in by_id:
            ap.error(f"unknown step {args.from_!r}; see --list")
        start = ids.index(args.from_)
        run_ids = ids[start:]
    else:  # --all
        run_ids = ids

    for sid in run_ids:
        s = by_id[sid]
        status = s[3]
        # provenance steps need an external service / raw .bak input and
        # regenerate already-shipped processed files; skip unless asked.
        if status == "provenance" and not args.include_provenance:
            print(f"--- skipping provenance step {sid} ({s[2]}); "
                  f"shipped data/processed output is used. Add --include-provenance to run.")
            continue
        # packaging steps need the manuscript figure folder and produce no
        # scientific result; always skipped in --all/--from (run with --step).
        if status == "packaging":
            print(f"--- skipping packaging step {sid} ({s[2]}); "
                  f"run explicitly with --step when the manuscript figure folder is present.")
            continue
        # deprecated ablation branches run by default; --active skips them.
        if status in ("deprecated", "withdrawn") and args.active:
            print(f"--- skipping {status} step {sid} ({s[2]})")
            continue
        _run(s[0], s[1], s[2])


if __name__ == "__main__":
    main()

