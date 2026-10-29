"""82w extra: complete cases and clump input for S2 (Enzan outcome, primary pool). Fitting is in 82w_verify_eas_fit.py."""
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

import pickle
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["data/mvmr_eas/verify_82w/cc_S2.snps"], log=None)
BASE = P4_BASE
OUT = BASE + "/data/mvmr_eas/verify_82w"
recs = pickle.load(open(OUT + "/assembled.pkl", "rb"))
ok = [r for r in recs if r["pal"] == "0" and r["rsid"] != "rs58770498"]
assert len(ok) == 225, len(ok)
cc2 = [r for r in ok if all(r["st_" + s] == "present" for s in ("BMI", "CAD", "T2D", "ENZAN"))]
print("S2 complete cases", len(cc2), "Enzan status among 225:",
      {k: sum(1 for r in ok if r["st_ENZAN"] == k) for k in ("present", "absent", "multi")})
with open(OUT + "/cc_S2.assoc", "w") as f:
    f.write("SNP\tP\n")
    for r in cc2:
        f.write(f"{r['rsid']}\t{min(r['p_BMI'], r['p_CAD'], r['p_T2D']):.6g}\n")
open(OUT + "/cc_S2.snps", "w").write("".join(r["rsid"] + "\n" for r in cc2))
