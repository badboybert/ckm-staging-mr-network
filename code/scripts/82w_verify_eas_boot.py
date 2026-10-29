"""82w bootstrap/LOO (descriptive checks of step-3 statements). Own code; imports nothing from 82b/82v.
Leave-one-out IVW on the primary matrix; percentile bootstrap (over variants) of Q-minimisation with tau2 = 0 and the
D3-1 correlation, B = 2000, seed 5; checkpoint every 250 draws to verify_82w/boot_qmin.npy."""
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

import os, sys, json, pickle, math, time
import numpy as np
from scipy.optimize import minimize
from scipy.stats import chi2
sys.argv = [sys.argv[0]]
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/boot_loo.json"], log=None)
BASE = P4_BASE
OUT = BASE + "/data/mvmr_eas/verify_82w"
RES = BASE + "/results/v48/verify_82w"
cc = pickle.load(open(OUT + "/cc.pkl", "rb"))
REC = {r["rsid"]: r for r in cc["recs"]}
snps = open(OUT + "/V_primary.kept").read().split()
assert len(snps) == 167
E = ["BMI", "CAD", "T2D"]
X = np.array([[REC[s]["b_" + e] for e in E] for s in snps]); S = np.array([[REC[s]["s_" + e] for e in E] for s in snps])
y = np.array([REC[s]["b_TPMI"] for s in snps]); sy = np.array([REC[s]["s_TPMI"] for s in snps])
R = np.array([[1, 0.05664, 0.07612], [0.05664, 1, 0.06640], [0.07612, 0.06640, 1]])
Sig = (S[:, :, None] * S[:, None, :]) * R[None]


def ivw(X, y, sy):
    w = 1 / sy ** 2; A = X.T @ (X * w[:, None]); b = np.linalg.solve(A, X.T @ (w * y))
    rv = np.sum(w * (y - X @ b) ** 2) / (len(y) - X.shape[1])
    return b, np.sqrt(np.diag(np.linalg.inv(A)) * max(1, rv))


out = {}
loo = []
for i in range(len(snps)):
    m = np.ones(len(snps), bool); m[i] = False
    b, se = ivw(X[m], y[m], sy[m]); loo.append((b[0], b[0] - 1.959964 * se[0], b[1], snps[i]))
loo = np.array([l[:3] for l in loo]); out["loo_bmi_min_max"] = [float(loo[:, 0].min()), float(loo[:, 0].max())]
out["loo_bmi_lowest_lower_bound"] = float(loo[:, 1].min()); out["loo_cad_min_max"] = [float(loo[:, 2].min()), float(loo[:, 2].max())]
# heterogeneity Q at the IVW estimate under the D3-1 covariance
b0, _ = ivw(X, y, sy)
q = float(np.sum((y - X @ b0) ** 2 / (sy ** 2 + np.einsum("a,nab,b->n", b0, Sig, b0))))
out["Q_ivw_est"] = q; out["Q_df"] = len(y) - 3; out["Q_p"] = float(chi2.sf(q, len(y) - 3))
# genome-wide significant counts in the primary matrix
out["gw_sig_counts"] = {e: int(sum(REC[s]["p_" + e] < 5e-8 for s in snps)) for e in E}
print(json.dumps(out), flush=True)


def qmin(idx):
    Xi, yi, syi, Si = X[idx], y[idx], sy[idx], Sig[idx]
    f = lambda b: float(np.sum((yi - Xi @ b) ** 2 / (syi ** 2 + np.einsum("a,nab,b->n", b, Si, b))))
    bi, _ = ivw(Xi, yi, syi)
    r = minimize(f, bi, method="BFGS")
    return r.x, r.success


ck = OUT + "/boot_qmin.npy"
B = 2000
draws = list(np.load(ck)) if os.path.exists(ck) else []
rng = np.random.default_rng(5)
idxs = [rng.integers(0, len(y), len(y)) for _ in range(B)]
t0 = time.time(); nfail = 0
for k in range(len(draws), B):
    bk, ok = qmin(idxs[k]); nfail += (not ok); draws.append(bk)
    if (k + 1) % 250 == 0:
        np.save(ck, np.array(draws)); print(f"boot {k+1}/{B} {time.time()-t0:.0f}s fails {nfail}", flush=True)
D = np.array(draws)
pt, _ = qmin(np.arange(len(y)))
out["qmin_tau0_point"] = pt.tolist()
out["qmin_tau0_pct95"] = {E[j]: [float(np.percentile(D[:, j], 2.5)), float(np.percentile(D[:, j], 97.5))] for j in range(3)}
out["qmin_boot_frac_bmi_le0"] = float(np.mean(D[:, 0] <= 0)); out["qmin_boot_nonsuccess"] = int(nfail)
json.dump(out, open(RES + "/boot_loo.json", "w"), indent=1)
print(json.dumps(out))
