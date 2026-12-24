# -*- coding: utf-8 -*-
"""90d (mech1221): apply the author's 2026-12-21 decision to compute conditional F by Sanderson, Spiller & Bowden 2021
(Stat Med, Eq. 7; doi 10.1002/sim.9133): F = Q / (L - K + 1). MVMR 0.4.8 strength_mvmr divides by L. The decision
applies to EVERY gate in the mech1221 analyses (A-EAS, A-EUR, Part B) and was made AFTER the A-EAS results were seen;
it is recorded in mech1221_DEVIATIONS.txt block E. The package-convention values stay reported beside the new ones.

Reads results/v48/mech1221/A_EAS_gates.csv and A_EAS_shares.csv (written by 90b/90c, unchanged); writes
A_EAS_gates_sanderson.csv and A_EAS_shares_sanderson.csv. Q is recovered exactly as F_pkg * L, so no refit is needed.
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

import csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..", "results", "v48", "mech1221")
MODEL = os.path.join(HERE, "..", "data", "mvmr_eas_mech1221", "model_m_BMI_CAD_T2D_eGFR_AF.tsv")

L = sum(1 for _ in open(MODEL, encoding="utf-8")) - 1          # derived, never typed
gates = list(csv.DictReader(open(os.path.join(R, "A_EAS_gates.csv"), encoding="utf-8")))
K = len(gates)
assert (L, K) == (224, 5), (L, K)
fac = L / (L - K + 1)
FCOLS = ["F_gencov0", "F_est", "F_cs_minus", "F_cs_plus", "F_min"]
out = []
for g in gates:
    r = {"exposure": g["exposure"], "n_own": g["n_own"]}
    for c in FCOLS:
        r[c + "_pkg"] = float(g[c]); r[c + "_sanderson"] = float(g[c]) * fac
    r["F_min_sanderson_ge10"] = r["F_min_sanderson"] >= 10
    out.append(r)
Fm = {r["exposure"]: r["F_min_sanderson"] for r in out}
# independent check VS1 independent values (working_notes/vs1_refit.out), to 2 dp
for e, v in {"BMI": 12.65, "CAD": 10.18, "T2D": 29.31, "eGFR": 12.13, "AF": 11.02}.items():
    assert abs(Fm[e] - v) < 0.006, (e, Fm[e], v)
with open(os.path.join(R, "A_EAS_gates_sanderson.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

sh = list(csv.DictReader(open(os.path.join(R, "A_EAS_shares.csv"), encoding="utf-8")))
rows = []
for s in sh:
    s = dict(s)
    m = s["mediator"]
    if m in Fm and s["a_lo"] and s["b_lo"]:
        a_ok = float(s["a_lo"]) > 0 or float(s["a_hi"]) < 0
        b_ok = float(s["b_lo"]) > 0 or float(s["b_hi"]) < 0
        s["F_min_sanderson"] = Fm[m]
        if Fm[m] < 10:
            s["label_sanderson"] = "not estimable (weak conditional instruments)"
        elif not (a_ok and b_ok):
            s["label_sanderson"] = "not estimable"
        else:
            s["label_sanderson"] = "interpretable"
    else:
        s["F_min_sanderson"] = ""; s["label_sanderson"] = s.get("label", "")
    rows.append(s)
with open(os.path.join(R, "A_EAS_shares_sanderson.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for s in rows:
    if s["variant"] == "primary":
        print(s["mediator"], s["F_min_sanderson"] and round(float(s["F_min_sanderson"]), 2), round(float(s["share_pct"]), 1),
              s.get("label", ""), "->", s["label_sanderson"])
