# -*- coding: utf-8 -*-
"""prep_fig1_calibration.py -- panel data for Figure 1c (stage mappings against their own nulls and bounds) and Figure 1d (the ten
specifications). v4.8 A3.1, 2026-10-21.

WHY A PREPARATION SCRIPT AND NOT A READER IN FIG1.R. The nulls live in results/v48/staging_degree_replicates.csv.gz (one row per
replicate, about 220,000 rows). The Source_Data builder picks up only quoted '*.csv' names that a renderer reads, so a .csv.gz read by
fig1.R would not reach Source_Data and the plotted distributions would have no shipped source. This script reduces the three mappings'
two null distributions to their EXACT value counts (the concordance a replicate takes is a ratio of small integers, so 242, 304 and 186
distinct values for the label nulls and 9, 19 and 6 for the degree nulls: lossless) and writes two small CSVs that fig1.R reads and the
builder ships. The shared reader in lib_package is unchanged.

Every value is READ from a file; nothing is typed except the row labels of the ten specifications, and the keys of that dictionary are
asserted equal to the file's. Every parse is asserted:
  * the three mapping rows (S01-S03) equal the pinned CANONICAL_FACTS v48.Q7 block at full precision, and the bounds file is the pinned one;
  * each spec's label P and degree P recomputed from the replicates equal the summary file, and the degree replicates lie inside the
    attainable bounds;
  * the primary map's node-bootstrap interval equals the anchor file and the label P equals the staging statistic Figure 1 has always printed.

Emits (figures/data/):
  fig1_calibration.csv        one row per specification S01-S10 (observed, bounds, null summaries, P values, node bootstrap, row label)
  fig1_calibration_nulls.csv  exact value counts of the label-permutation and degree-preserving nulls of S01-S03 (the plotted distributions)
"""
# --- portable roots -----------------------------------------------------------------------------
# Injected by the deposit builder (scripts/build_repo.py, not included in this deposit). The working
# tree hardcoded an absolute local path; the deposit resolves it from CKM_P4_BASE, or from this file's
# own location (repo/code/ plays the role the working tree called independent_build/). Raw GWAS summary
# statistics are NOT deposited: set CKM_ROOT to wherever you obtained them to re-run the extraction steps.
import os as _os
P4_BASE = _os.environ.get("CKM_P4_BASE") or _os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__)))
P4_ROOT = _os.environ.get("CKM_P4_ROOT") or _os.path.dirname(P4_BASE)
CKM_ROOT = _os.environ.get("CKM_ROOT") or _os.path.dirname(P4_ROOT)
SHARED_LIB = _os.environ.get("CKM_SHARED_LIB") or _os.path.join(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------

import csv
import hashlib
import io
import json
import os
import re
import sys

import numpy as np
import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = P4_BASE
V48 = os.path.join(BASE, "results", "v48")
OUT = os.path.join(BASE, "figures", "data")
os.makedirs(OUT, exist_ok=True)

MAPPINGS = {"S01": "primary", "S02": "hba1c_stage1", "S03": "hba1c_excluded"}      # Q7's three blocks, by spec id
FAIL = []


def check(ok, msg):
    if not ok:
        FAIL.append(msg)
        print("  FAIL", msg)


def rows(name):
    with open(os.path.join(V48, name), encoding="utf-8", newline="") as fh:
        return {r["spec"]: r for r in csv.DictReader(fh)}


bounds = rows("staging_degree_bounds.csv")
null = rows("staging_degree_null.csv")
anchor = {r["stat"]: float(r["value"]) for r in csv.DictReader(open(os.path.join(V48, "fig1_bootstrap_v48.csv"), encoding="utf-8"))}
specs = sorted(bounds)
check(specs == [f"S{i:02d}" for i in range(1, 11)] and sorted(null) == specs, f"specifications are {specs}, expected S01-S10 in both files")

# ---- 1. the pinned block (CANONICAL_FACTS v48.Q7) at full precision
q7 = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]["Q7"]
pin = q7["files"]["results/v48/staging_degree_bounds.csv"]
got = hashlib.md5(open(os.path.join(V48, "staging_degree_bounds.csv"), "rb").read()).hexdigest()
check(got == pin, f"staging_degree_bounds.csv md5 {got} is not the Q7 pin {pin}")
n_q7 = 0
for key, rec in q7["values"].items():
    block, field = key.split(".", 1)
    spec = next((s for s, b in MAPPINGS.items() if b == block), None)
    check(spec is not None, f"Q7 key {key}: unknown block")
    if spec is None:
        continue
    fv = bounds[spec][field]
    ok = (fv == rec["v"]) if isinstance(rec["v"], str) else (float(fv) == float(rec["v"]))
    check(ok, f"Q7 {key}: file {fv!r} != pinned {rec['v']!r}")
    n_q7 += 1
check(n_q7 >= 40, f"only {n_q7} Q7 values were compared")

# ---- 2. the replicates: exact value counts, and every P recomputed
rep = pd.read_csv(os.path.join(V48, "staging_degree_replicates.csv.gz"))
nulls_out = []
summ = {}
for s in specs:
    b, n = bounds[s], null[s]
    obs = float(b["obs_concordance"])
    check(abs(obs - int(b["obs_forward"]) / int(b["obs_cross"])) < 1e-12, f"{s}: obs_concordance != forward/cross")
    lab = rep[(rep.spec == s) & (rep.null == "label")].concordance.to_numpy()
    deg = rep[(rep.spec == s) & (rep.null == "degree")].concordance.to_numpy()
    nb = rep[(rep.spec == s) & (rep.null == "nodeboot_strat")].concordance.to_numpy()
    check(len(lab) == int(n["label_n_assign"]) and len(deg) == int(n["deg_R"]), f"{s}: replicate counts {len(lab)}/{len(deg)} != the null file")
    lp = (lab >= obs - 1e-9).sum() / len(lab)
    dp = ((deg >= obs - 1e-9).sum() + 1) / (len(deg) + 1)
    # A3.1f (2026-10-22): Figure 1c shades the degree-null replicates at or above the observed value; their count is the file's deg_ge, asserted here
    # (and again in fig1.R against the shaded bars), so the shaded mass IS the numerator of the degree-preserving P.
    check(int((deg >= obs - 1e-9).sum()) == int(n["deg_ge"]) and len(deg) == int(n["deg_R"]),
          f"{s}: replicates at or above the observed value {(deg >= obs - 1e-9).sum()} of {len(deg)} != file deg_ge {n['deg_ge']} of deg_R {n['deg_R']}")
    check(abs(lp - float(n["label_P"])) < 1e-12, f"{s}: label P recomputed {lp} != file {n['label_P']}")
    check(abs(dp - float(n["deg_P"])) < 1e-12, f"{s}: degree P recomputed {dp} != file {n['deg_P']}")
    check(deg.min() >= float(b["C_min_dec"]) - 1e-12 and deg.max() <= float(b["C_max_dec"]) + 1e-12, f"{s}: a degree replicate lies outside its attainable bounds")
    check(abs(deg.mean() - float(n["deg_mean"])) < 1e-9 and abs(lab.mean() - float(n["label_mean"])) < 1e-9, f"{s}: null means differ from the file")
    share = (deg.mean() - lab.mean()) / (obs - lab.mean())
    check(abs(share - float(n["share_reproduced_by_degree"])) < 1e-9, f"{s}: share reproduced by degree {share} != file {n['share_reproduced_by_degree']}")
    lo, hi = np.quantile(nb, [0.025, 0.975])
    check(abs(lo - float(n["nodeboot_strat_lo"])) < 1e-9 and abs(hi - float(n["nodeboot_strat_hi"])) < 1e-9 and len(nb) == int(n["nodeboot_strat_R_valid"]),
          f"{s}: stratified node bootstrap interval recomputed ({lo}, {hi}) != file ({n['nodeboot_strat_lo']}, {n['nodeboot_strat_hi']})")
    summ[s] = dict(lab=lab, deg=deg)
    if s in MAPPINGS:
        for kind, x in (("label", lab), ("degree", deg)):
            vals, cnt = np.unique(x, return_counts=True)
            check(int(cnt.sum()) == len(x), f"{s} {kind}: counts do not add up")
            nulls_out += [(s, kind, repr(float(v)), int(c), len(x)) for v, c in zip(vals, cnt)]

# the primary map's anchors: the interval Figure 1 has carried, and the exact label P of the staging statistic
check(float(null["S01"]["nodeboot_strat_lo"]) == anchor["ci_lo"] and float(null["S01"]["nodeboot_strat_hi"]) == anchor["ci_hi"],
      f"S01 node bootstrap ({null['S01']['nodeboot_strat_lo']}, {null['S01']['nodeboot_strat_hi']}) != fig1_bootstrap_v48.csv ({anchor['ci_lo']}, {anchor['ci_hi']})")
check(abs(anchor["observed"] - round(float(bounds["S01"]["obs_concordance"]), 3)) < 1e-12, "fig1_bootstrap_v48.csv observed != S01 observed (3 dp)")
stat = {r["metric"]: r["value"] for r in csv.DictReader(open(os.path.join(BASE, "figures", "data", "fig1_staging_stat.csv"), encoding="utf-8"))}
check(abs(float(stat["perm_p"]) - float(null["S01"]["label_P"])) < 1e-12, f"fig1_staging_stat.csv perm_p {stat['perm_p']} != S01 label P {null['S01']['label_P']}")
check(int(stat["n_forward"]) == int(bounds["S01"]["obs_forward"]) and int(stat["n_cross"]) == int(bounds["S01"]["obs_cross"]), "fig1_staging_stat.csv forward/cross != S01")

# ---- 3. row labels (typed words; the thresholds are parsed from the spec's own label, not typed)
WORDS = {"primary": ("Stage mapping", "Primary"), "hba1c_stage1": ("Stage mapping", "HbA1c \u2192 stage 1"),
         "hba1c_excluded": ("Stage mapping", "HbA1c excluded"),
         "liability_exact": ("Edge inclusion", "Liability Steiger, exact"), "liability_floored": ("Edge inclusion", "Liability Steiger, floored"),
         "plus_HF_T2D": ("Edge inclusion", "Add HF \u2192 T2D"), "no_steiger": ("Edge inclusion", "No Steiger filter")}


def row_label(lbl):
    if lbl in WORDS:
        return WORDS[lbl]
    m = re.fullmatch(r"thr_(\d+(?:\.\d+)?)e-(\d+)", lbl)
    if m:
        mant = "" if float(m.group(1)) == 1 else f"{m.group(1)} \u00d7 "
        # A4f (C-18): plain Unicode with superscript digits, no HTML in shipped source data; fig1.R typesets these rows through rt_p from the 'thr' column, not from this text
        return ("Edge inclusion", f"P < {mant}10⁻" + "".join("⁰¹²³⁴⁵⁶⁷⁸⁹"[int(d)] for d in m.group(2)))
    FAIL.append(f"no row label for specification label {lbl!r}")
    return ("", lbl)


def threshold(lbl):
    """A3.1f: the edge-inclusion P threshold of a 'thr_<mantissa>e-<exp>' specification as a number (blank for the other rows), so that fig1.R
    typesets the row label through rt_p (italic, spaced P) instead of printing this file's pre-typeset text."""
    m = re.fullmatch(r"thr_(\d+(?:\.\d+)?)e-(\d+)", lbl)
    return repr(float(f"{m.group(1)}e-{m.group(2)}")) if m else ""


with open(os.path.join(OUT, "fig1_calibration.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["spec", "label", "group", "row_label", "n_edges", "obs_forward", "obs_cross", "obs_concordance", "C_min_dec", "C_max_dec", "k_obs",
                "obs_at_C_max_given_k", "label_mean", "label_P", "deg_mean", "deg_q025", "deg_q975", "deg_P", "share_reproduced_by_degree",
                "nodeboot_strat_lo", "nodeboot_strat_hi", "deg_ge", "deg_R", "thr"])
    for s in specs:
        b, n = bounds[s], null[s]
        g, lab_txt = row_label(b["label"])
        w.writerow([s, b["label"], g, lab_txt, b["n_edges"], b["obs_forward"], b["obs_cross"], b["obs_concordance"], b["C_min_dec"], b["C_max_dec"], b["k_obs"],
                    b["obs_at_C_max_given_k"], n["label_mean"], n["label_P"], n["deg_mean"], n["deg_q025"], n["deg_q975"], n["deg_P"],
                    n["share_reproduced_by_degree"], n["nodeboot_strat_lo"], n["nodeboot_strat_hi"], n["deg_ge"], n["deg_R"], threshold(b["label"])])
print(f"  wrote fig1_calibration.csv  ({len(specs)} rows)")
with open(os.path.join(OUT, "fig1_calibration_nulls.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["spec", "null", "concordance", "count", "n_total"])
    w.writerows(nulls_out)
print(f"  wrote fig1_calibration_nulls.csv  ({len(nulls_out)} rows)")
if FAIL:
    print(f"\nprep_fig1_calibration.py: {len(FAIL)} assertion(s) FAILED; the CSVs above must not be used")
    sys.exit(1)
print("prep_fig1_calibration.py: every parse asserted (Q7 full precision, P values recomputed from the replicates, bounds, bootstrap anchor)")
