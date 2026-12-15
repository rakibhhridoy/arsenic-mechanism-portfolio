#!/usr/bin/env python3
"""
Builder: concatenate scripts/01..34 (+ config.py, zone_config.py) into one
runnable file `paper4_pipeline.py`.

Strategy
--------
Each original script ran at module level (no __main__ guard) and reused common
helper-function names (build_edges, fold_metrics, aggregate, ...). To keep them
in one file WITHOUT name collisions, every script becomes its own function
`step_<id>()`; its helper defs become nested defs and its module-level code
becomes the function body. Shared config constants live at module scope.

Transforms applied per script:
  * drop `sys.path.insert(...)` lines
  * drop `from config import ...` / `from zone_config import ...` (incl. the
    multi-line parenthesised form) — those names are module globals in the header
  * rewire hardcoded /Volumes paths to the bundled data folder
  * `if __name__ == "__main__":` -> `if True:` so guarded bodies still run
  * indent the remaining body into `def step_<id>():`
"""
import re
from pathlib import Path

SCRIPTS_DIR = Path("/Volumes/SSD Rx/Research/GroundWater/Paper4/scripts")
OUT = Path("/Volumes/SSD Rx/Research/GroundWater/Paper4/release/paper4_pipeline.py")

# (id, filename, one-line description, status)  status: active | deprecated
PIPELINE = [
    ("01", "01_build_cohorts.py",            "Build three-tier cohort (Tier A/B/C) from Paper-3 sources", "active"),
    ("02", "02_zone_assignment_qc.py",       "Zone assignment + QC (CBE, coverage, dedup)", "active"),
    ("03", "03_eda_change_distributions.py", "EDA: seasonal/decadal Wilcoxon, zone deltas, salinity-redox", "active"),
    ("04", "04_causal_discovery.py",         "Layer 2: pooled PCMCI DAGs + pre-registered hypothesis tests", "withdrawn"),
    ("05", "05_causal_robustness.py",        "PCMCI robustness: 200-bootstrap, alpha sweep, NOTEARS triangulation", "withdrawn"),
    ("06", "06_zone_stratified_pcmci.py",    "Zone-stratified PCMCI (H1 mechanism portfolio)", "withdrawn"),
    ("07", "07_phreeqc_speciation.py",       "Layer 1: PHREEQC saturation indices (P2) [needs phreeqpy; output shipped]", "provenance"),
    ("08", "08_pcmci_with_si.py",            "SI-augmented PCMCI (seasonal/decadal)", "withdrawn"),
    ("09", "09_build_well_coords.py",        "Unified well coordinates (input to GEE driver extraction)", "provenance"),
    ("10", "10_extract_gee_drivers.py",      "GEE driver extraction [needs Earth Engine acct; output shipped]", "provenance"),
    ("11", "11_fix_matched_baseline.py",     "Seasonal-baseline correction of GEE drivers [runs on the raw .bak]", "provenance"),
    ("12", "12_baselines.py",                "M7 regression baselines (Kriging/RF/XGB/MLP) — context only", "active"),
    ("13", "13_baselines_classification.py", "M7 classification baselines (RF headline AUC 0.76/0.82)", "active"),
    ("14", "14_magnet_mvp.py",               "MAGNET MVP regression", "deprecated"),
    ("15", "15_magnet_multirel.py",          "MAGNET multi-relational regression", "deprecated"),
    ("16", "16_magnet_zonal_attn.py",        "MAGNET zone-context regression", "deprecated"),
    ("17", "17_magnet_multitier.py",         "MAGNET multi-tier B->A pretrain (pretrain hurt)", "deprecated"),
    ("18", "18_magnet_classifier.py",        "MAGNET v3 endpoint classifier (headline architecture)", "withdrawn"),
    ("19", "19_magnet_physics.py",           "MAGNET PHREEQC-SI multitask (hurt classification; negative result)", "deprecated"),
    ("20", "20_interpretation.py",           "Three-way attribution (As-INCLUDED leakage variant)", "deprecated"),
    ("20b","20b_interpretation_no_As.py",    "H2 three-way attribution convergence (As-leakage controlled)", "withdrawn"),
    ("21", "21_projection_2030.py",          "2030 projection compute (raw probs; reframed to ranks by 21b — required upstream of P1)", "withdrawn"),
    ("21b","21b_projection_reframed.py",     "P1 2030 rank-based projection (headline)", "withdrawn"),
    ("22", "22_external_transfer_brgm.py",   "BRGM transfer (As-INCLUDED leakage variant, AUC=1.0 artefact)", "deprecated"),
    ("22b","22b_external_transfer_fixed.py", "H3 BRGM zero-shot transfer (As-leakage controlled)", "withdrawn"),
    ("23", "23_external_transfer_nwis.py",   "H3 USGS NWIS zero-shot transfer", "withdrawn"),
    ("24", "24_nwis_regime_stratified.py",   "H3 NWIS regime-stratified transfer (Mississippi positive control)", "withdrawn"),
    ("25", "25_attribution_transfer_brgm.py","H3 Bangladesh<->BRGM attribution comparison (PO4 mis-application)", "withdrawn"),
    ("26", "26_brgm_regime_stratified.py",   "H3 BRGM regime-stratified transfer (two-continent)", "withdrawn"),
    ("27", "27_paper4_figures_v2.py",        "Manuscript figure rebuild (two-continent summary etc.)", "withdrawn"),
    ("28", "28_paper4_dag_restyle.py",       "Figure restyle: DAGs", "withdrawn"),
    ("29", "29_paper4_phreeqc_lollipop.py",  "Figure restyle: PHREEQC paired-SI lollipop", "withdrawn"),
    ("30", "30_paper4_merged_fig2.py",       "Figure restyle: merged Fig 2", "withdrawn"),
    ("31", "31_paper4_two_continent_restyle.py", "Figure restyle: two-continent summary", "withdrawn"),
    ("32", "32_paper4_merge_for_nw_submission.py", "Packaging: merge main figures into Figure_1-4.png for the journal portal (needs the manuscript figure folder)", "packaging"),
    ("33", "33_paper4_attribution_heatmap_restyle.py", "Figure restyle: attribution heatmap (noAs)", "withdrawn"),
    ("34", "34_paper4_si_edgelist_table.py", "Build SI edge-list table", "withdrawn"),
    # ---- Scientific Reports resubmission (2026-12): comparability-audited analyses ----
    ("35", "35_comparability_audit.py",      "Comparability audit: cohort flow, sampling calendar, CBE, season-matched paired change, arsenic intervals", "active"),
    ("36", "36_pcmciplus_zone_robust.py",    "PCMCI+ (tau=0) primary spec + 8-spec grid, block bootstrap, permutation null, zone/depth heterogeneity", "active"),
    ("37", "37_classifier_attribution_recheck.py", "Classifier audit: persistence baseline, LOZO vs spatial-block AUC, SHAP vs within-zone null (100 draws)", "active"),
    ("37n","37_classifier_attribution_recheck.py", "Classifier audit with 1000-draw SHAP null (reported in SI)", "active", ["--null=1000"]),
    ("38", "38_ion_ratios_bex.py",           "Ion ratios: Na/Cl, BEX, CAI-1; season-matched decadal comparisons", "active"),
    ("39", "39_logratio_method_bias.py",     "Log-ratio change vs difference form (method-bias check), block bootstrap", "active"),
    ("39c","39_logratio_method_bias.py",     "Log-ratio check restricted to wells passing |CBE|<=10% in both seasons", "active", ["--cbe"]),
    ("40", "40_resubmission_figures.py",     "Resubmission figures (Figs 1-4, Fig S1)", "active"),
    ("41", "41_supplementary_tables.py",     "Supplementary Tables S1-S12 (LaTeX fragments)", "active"),
]

# Whitespace-flexible matcher for a quoted path segment, e.g.  / "output"
def _seg(*names):
    return r"".join(rf'\s*/\s*"{n}"' for n in names)


PATH_REWRITES = [
    # external-drive absolutes -> bundled-data module globals
    (r'Path\("/Volumes/SSD Ex/GENESIS_data/raw/usgs_nwis"\)', "NWIS_DIR"),
    (r'Path\("/Volumes/SSD Ex/GENESIS_data/raw/brgm_ades/ades_vectors\.parquet"\)', "BRGM_ADES"),
    (r'Path\("/Volumes/SSD Rx/Research/GroundWater/Paper4/Draft/NatureWaterSubmission"\)', "SUBMISSION_DIR"),
    (r'Path\("/Volumes/SSD Rx/Research/GroundWater/Paper4"\)', "PROJECT_ROOT"),
    # ROOT-relative subpaths (scripts 24-34 re-derive these off a local ROOT) ->
    # the shared module-global dirs, so they honour PAPER4_DATA/OUTPUT_ROOT and
    # never escape to the real project tree. Longer paths first.
    (rf'PROJECT_ROOT{_seg("release", "data", "raw", "bangladesh")}', "RAW_BANGLADESH"),
    (rf'PROJECT_ROOT\.parent{_seg("Paper3", "data", "bgd_districts.geojson")}', "GIS_DISTRICTS"),
    (rf'ROOT{_seg("Draft", "NatureWaterSubmission")}', "SUBMISSION_DIR"),
    (rf'ROOT{_seg("Draft", "SubmissionV1", "figures")}', "FIGURE_DIR"),
    (rf'ROOT{_seg("data", "processed")}', "PROCESSED_DIR"),
    (rf'ROOT{_seg("output", "tables")}', "TABLE_DIR"),
    (rf'ROOT{_seg("output", "figures")}', "FIGURE_DIR"),
]


def strip_block_imports(text: str) -> str:
    """Remove sys.path lines and config/zone_config imports (incl. multi-line)."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("sys.path.insert"):
            i += 1
            continue
        if s.startswith("from __future__"):
            i += 1
            continue
        if re.match(r"(from|import)\s+(config|zone_config)\b", s):
            # consume continuation lines if parenthesised / backslash-continued
            depth = ln.count("(") - ln.count(")")
            cont = ln.rstrip().endswith("\\")
            while (depth > 0 or cont) and i + 1 < len(lines):
                i += 1
                nxt = lines[i]
                depth += nxt.count("(") - nxt.count(")")
                cont = nxt.rstrip().endswith("\\")
            i += 1
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


def drop_self_assignments(text: str) -> str:
    """A path rewrite can turn `NWIS_DIR = Path("...")` into `NWIS_DIR = NWIS_DIR`.
    Inside a function that self-assignment makes the name local and shadows the
    module global (UnboundLocalError). Drop such lines so the global is used."""
    out = []
    for ln in text.split("\n"):
        m = re.match(r"^(\s*)([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\s*$", ln)
        if m and m.group(2) == m.group(3):
            out.append(f"{m.group(1)}# (uses module global {m.group(2)})")
            continue
        out.append(ln)
    return "\n".join(out)


def drop_local_path_redefs(text: str) -> str:
    """Several scripts (24-26, 33-34) re-derive ROOT = Path(__file__)...parents[1]
    and local PROC_DIR/TABLE_DIR/FIG_DIR off it. Inside the single file that
    ROOT points one level above the pipeline file (the wrong place) and shadows
    the module-global config. Drop those local redefinitions so the step uses
    the shared globals (ROOT/PROC_DIR/FIG_DIR/TABLE_DIR) defined in the header."""
    names = r"(ROOT|PROC_DIR|TABLE_DIR|FIG_DIR|FIGURE_DIR|PROCESSED_DIR|OUTPUT_DIR)"
    out = []
    for ln in text.split("\n"):
        m = re.match(rf"^(\s*){names}\s*=\s*(.+)$", ln)
        if m:
            indent_ws, name, rhs = m.group(1), m.group(2), m.group(3)
            # only drop when the RHS rebuilds a path from __file__ or ROOT or a
            # data/output literal — leave genuine value assignments alone.
            if ("Path(__file__)" in rhs or re.match(r"ROOT\s*/", rhs)
                    or '"output"' in rhs or '"data"' in rhs
                    or '"processed"' in rhs or '"tables"' in rhs
                    or '"figures"' in rhs):
                out.append(f"{indent_ws}# (uses module global {name})")
                continue
        out.append(ln)
    return "\n".join(out)


def transform(text: str) -> str:
    text = strip_block_imports(text)
    for pat, repl in PATH_REWRITES:
        text = re.sub(pat, repl, text)
    text = drop_local_path_redefs(text)
    text = drop_self_assignments(text)
    text = re.sub(r'if\s+__name__\s*==\s*[\'"]__main__[\'"]\s*:', "if True:", text)
    return text


def indent(text: str, n: int = 4) -> str:
    pad = " " * n
    return "\n".join((pad + ln) if ln.strip() else ln for ln in text.split("\n"))


HEADER = '''#!/usr/bin/env python3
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
'''


def main():
    parts = [HEADER]
    registry = []
    for entry in PIPELINE:
        sid, fname, desc, status = entry[:4]
        argv = entry[4] if len(entry) > 4 else None
        if argv is not None:
            # flag variant of an earlier step: re-run that step's body with argv set
            base = next(e[0] for e in PIPELINE if e[1] == fname and len(e) == 4)
            parts.append(f"\n# {'-'*76}")
            parts.append(f"# Step {sid} [{status}] — {desc}")
            parts.append(f"# source: scripts/{fname} {' '.join(argv)}")
            parts.append(f"# {'-'*76}")
            parts.append(f"def step_{sid}():")
            parts.append("    _saved = sys.argv")
            parts.append(f"    sys.argv = [sys.argv[0]] + {argv!r}")
            parts.append("    try:")
            parts.append(f"        step_{base}()")
            parts.append("    finally:")
            parts.append("        sys.argv = _saved")
            registry.append((sid, fname, desc, status, f"step_{sid}"))
            continue
        src = (SCRIPTS_DIR / fname).read_text()
        # Step 11 reads the GEE driver table, baseline-corrects it, and writes
        # it back under the same name. The shipped drivers_gee_wide.parquet is
        # already corrected, so re-reading it double-applies. Point step 11's
        # INPUT read at the shipped raw (pre-correction) table instead, so the
        # step faithfully reproduces the corrected file. Only the read changes;
        # the write target (and every other script's read) is untouched.
        if fname == "11_fix_matched_baseline.py":
            src = src.replace(
                'read_parquet(PROCESSED_DIR / "drivers_gee_wide.parquet")',
                'read_parquet(PROCESSED_DIR / "drivers_gee_wide_raw.parquet")')
        body = transform(src)
        func = "step_" + sid.replace("b", "b")  # keep 'b' suffix
        func = "step_" + sid
        parts.append(f"\n# {'-'*76}")
        parts.append(f"# Step {sid} [{status}] — {desc}")
        parts.append(f"# source: scripts/{fname}")
        parts.append(f"# {'-'*76}")
        parts.append(f"def step_{sid}():")
        indented = indent(body)
        if not indented.strip():
            indented = "    pass"
        parts.append(indented)
        registry.append((sid, fname, desc, status, f"step_{sid}"))

    # registry + dispatcher
    reg_lines = ["\n\n# ============================================================================",
                 "# Step registry + CLI dispatcher",
                 "# ============================================================================",
                 "STEPS = ["]
    for sid, fname, desc, status, func in registry:
        reg_lines.append(f"    ({sid!r}, {func}, {desc!r}, {status!r}),")
    reg_lines.append("]\n")
    reg_lines.append(DISPATCHER)
    parts.append("\n".join(reg_lines))

    OUT.write_text("\n".join(parts) + "\n")
    print(f"Wrote {OUT}  ({OUT.stat().st_size/1024:.0f} KB, {len(registry)} steps)")


DISPATCHER = '''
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
    print(f"\\n{'='*78}\\n>>> STEP {sid}: {desc}\\n{'='*78}", flush=True)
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
        print("\\n  P = provenance: regenerates a shipped data/processed/ file and "
              "needs an external\\n      service or the raw .bak input "
              "(07 PHREEQC engine, 09-11 Google Earth Engine).")
        print("  D = deprecated/ablation branch: documented in the paper, "
              "not a headline result.")
        print("  W = withdrawn: analyses of the earlier submission that the revised paper "
              "withdraws\\n      (zone portfolio, MAGNET, PHREEQC, 2030 projection, external "
              "transfer). Kept\\n      for transparency; skipped with --active.")
        print("  K = packaging: composes manuscript figures for the journal upload "
              "portal;\\n      needs the manuscript figure folder. Run explicitly with --step.")
        print("  --all and --from skip P, K (always) and D (with --active) by default;"
              "\\n  add --include-provenance to add P. Single steps always run with --step.")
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
'''

if __name__ == "__main__":
    main()
