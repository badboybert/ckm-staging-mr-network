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
# 99_cause_verdict_threeway.py  (v1.2.7, 2026-12-15; review1215)
# The CAUSE verdict of scripts/15_cause.R was two-way: CAUSAL, or else "SHARING/PLEIOTROPY". An edge whose
# sharing-vs-causal test favours neither model (T2D->HF, z = +0.83; HbA1c->T2D, z = -0.77) was therefore labelled
# as sharing. 15_cause.R now applies a three-way rule; this script applies the same rule to the archived
# results/cause_headline.csv WITHOUT re-running CAUSE (the model fits are unchanged), and asserts that only the
# verdict column of those rows changes.
#   CAUSAL           : one-sided P < 0.05, z < 0 and the gamma interval excludes zero (unchanged)
#   SHARING/PLEIOTROPY: one-sided P > 0.95 (the sharing model favoured)
#   NEITHER FAVOURED : otherwise
import csv, io, os, sys
BASE = P4_BASE
P = os.path.join(BASE, "results", "cause_headline.csv")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_spec
lib_spec.start(__file__, ["results/v48/cause_verdict_threeway_SPEC.txt"], outputs=["results/cause_headline.csv"])
with io.open(P, encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f)); cols = list(rows[0].keys())
changed = []
for r in rows:
    z, p = float(r["z_sharing_vs_causal"]), float(r["p"])
    gsig = (float(r["gamma_lo"]) > 0) == (float(r["gamma_hi"]) > 0)
    v = "CAUSAL" if (p < 0.05 and z < 0 and gsig) else ("SHARING/PLEIOTROPY" if p > 0.95 else "NEITHER FAVOURED")
    if r["verdict"] == "CAUSAL":
        assert v == "CAUSAL", r  # the causal calls must not move
    if v != r["verdict"]:
        changed.append((r["exposure"], r["outcome"], r["verdict"], v)); r["verdict"] = v
expected = {("T2D", "HF"), ("HbA1c", "T2D")}
assert {(a, b) for a, b, _, _ in changed} <= expected, changed
if changed:  # leave the file (and its mtime) alone when the verdicts already follow the rule
  with io.open(P, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, lineterminator="\r\n"); w.writeheader(); w.writerows(rows)
for c in changed:
    print("relabelled %s->%s: %s -> %s" % c)
print("verdicts:", {v: sum(r["verdict"] == v for r in rows) for v in sorted({r["verdict"] for r in rows})})
