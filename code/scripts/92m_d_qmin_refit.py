# -*- coding: utf-8 -*-
"""92m_d (mech1221): converged re-fit of the Q-minimisation sign check, for A-EAS (90b) and A-EUR (92m_b).

Independent check VE (deviations I2) found that MVMR 0.4.8 qhet_mvmr returns NON-CONVERGED estimates. It calls stats::optim
Nelder-Mead from a zero start with the default maxit 500, for K = 5-6 parameters. This script re-implements the SAME
estimator as qhet_mvmr:
  w_l(b, tau) = sy_l^2 + b' S_l b + tau,  with S_l = R * outer(sx_l, sx_l)
  Q(b, tau)   = sum_l (by_l - bx_l b)^2 / w_l
  tau         = argmin over [-10, 10] of (min_b Q(b, tau) - (L - 2))^2   (as in the package, L - 2 regardless of K)
  b_hat       = argmin_b Q(b, tau)
Every inner minimum uses several starts (zero, IVW, package value), Nelder-Mead with a high iteration cap, then a BFGS
polish. The script asserts that the converged objective is <= the objective at the package value and at the IVW
estimate. Q-min remains a SIGN CHECK only: no label depends on it.

Inputs (read only): the fit matrices and covariance matrices written by 90a/92m_a, and A_EAS_fit.csv / A_EUR_fit.csv.
Output: results/v48/mech1221/QMIN_refit.csv. Run: python -s -B 92m_d_qmin_refit.py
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

import csv, json, os, sys
import numpy as np
from scipy.optimize import minimize, minimize_scalar

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "..")
RES = os.path.join(B, "results", "v48", "mech1221")


def rd(p, delim=None):
    with open(p, encoding="utf-8") as f:
        if delim is None:
            delim = "\t" if p.endswith(".tsv") else ","
        return list(csv.DictReader(f, delimiter=delim))


def cs(rho, K):
    R = np.full((K, K), rho); np.fill_diagonal(R, 1.0); return R


def make_Q(BX, SX, by, sy, R):
    def Q(b, tau):
        sb = SX * b
        w = sy ** 2 + np.einsum("lk,lk->l", sb @ R, sb) + tau
        return float(np.sum((by - BX @ b) ** 2 / w))
    return Q


def inner_min(Q, tau, starts):
    best = None
    for s in starts:
        r = minimize(lambda b: Q(b, tau), s, method="Nelder-Mead",
                     options=dict(maxiter=60000, maxfev=60000, xatol=1e-10, fatol=1e-12))
        r2 = minimize(lambda b: Q(b, tau), r.x, method="BFGS", options=dict(gtol=1e-9))
        x, f = (r2.x, r2.fun) if r2.fun <= r.fun else (r.x, r.fun)
        if best is None or f < best[1]:
            best = (x, f)
    return best


def qhet_converged(BX, SX, by, sy, R, ivw, pkg):
    L, K = BX.shape
    Q = make_Q(BX, SX, by, sy, R)
    starts = [np.zeros(K), ivw, pkg]
    prof = minimize_scalar(lambda t: (inner_min(Q, t, starts)[1] - (L - 2)) ** 2, bounds=(-10, 10), method="bounded",
                           options=dict(xatol=1e-10))
    tau = float(prof.x)
    b, f = inner_min(Q, tau, starts)
    return b, f, tau, Q


def fitrow(F, variant, exposure, est):
    r = [x for x in F if x["variant"] == variant and x["exposure"] == exposure and x["estimator"] == est]
    assert len(r) == 1, (variant, exposure, est, len(r))
    return float(r[0]["b"])


out = []

# ---------------- A-EAS (90b): model HF ~ BMI + CAD + T2D + eGFR + AF; covariances est (estimated) and cs0
EX = ["BMI", "CAD", "T2D", "eGFR", "AF"]
rows = rd(os.path.join(B, "data", "mvmr_eas_mech1221", "model_m_BMI_CAD_T2D_eGFR_AF.tsv"))
G = json.load(open(os.path.join(RES, "A_EAS_gates.json"), encoding="utf-8"))
COV = {"est": np.array(G["est_matrix"], dtype=float), "cs0": cs(0.0, len(EX))}
F = rd(os.path.join(RES, "A_EAS_fit.csv"))
BX = np.array([[float(r[f"bx_{e}"]) for e in EX] for r in rows]); SX = np.array([[float(r[f"sx_{e}"]) for e in EX] for r in rows])
by = np.array([float(r["by"]) for r in rows]); sy = np.array([float(r["sy"]) for r in rows])
assert BX.shape == (224, 5), BX.shape
ivw = np.array([fitrow(F, "primary", e, "MVMR-IVW") for e in EX])
for s, R in COV.items():
    assert R.shape == (5, 5) and np.linalg.eigvalsh(R).min() > 0, s
    pkg = np.array([fitrow(F, "primary", e, f"Q-minimisation ({s})") for e in EX])
    b, f, tau, Q = qhet_converged(BX, SX, by, sy, R, ivw, pkg)
    assert f <= Q(pkg, tau) + 1e-8 and f <= Q(ivw, tau) + 1e-8, ("EAS", s)
    for j, e in enumerate(EX):
        out.append(dict(ancestry="EAS", variant="primary", cov=s, exposure=e, b_ivw=ivw[j], b_qmin_package=pkg[j],
                        b_qmin_converged=b[j], sign_agrees_ivw=bool(np.sign(b[j]) == np.sign(ivw[j])), tau=tau,
                        Q_converged=f, Q_at_package=Q(pkg, tau), Q_at_ivw=Q(ivw, tau), L=BX.shape[0]))

# ---------------- A-EUR (92m_b): K = 6; covariances est_mle_t1 and rho_0 (neale variants use the Neale matrices)
EX = ["BMI", "CAD", "T2D", "SBP", "eGFR", "AF"]
X = json.load(open(os.path.join(RES, "A_EUR_extract.json"), encoding="utf-8"))
F = rd(os.path.join(RES, "A_EUR_fit.csv"))
D = os.path.join(B, "data", "mvmr_eur_mech1221")
for v in ["primary", "neale", "r2_0.001", "primary_noUKB", "primary_FinnGen", "neale_noUKB", "neale_FinnGen"]:
    rows = rd(os.path.join(D, f"fit_{v}.tsv"))
    BX = np.array([[float(r[f"bx_{e}"]) for e in EX] for r in rows]); SX = np.array([[float(r[f"sx_{e}"]) for e in EX] for r in rows])
    by = np.array([float(r["by"]) for r in rows]); sy = np.array([float(r["sy"]) for r in rows])
    cm = X["covariance"]["neale" if v.startswith("neale") else "primary"]["matrices"]
    COV = {"est_mle_t1": np.array(cm["mle_t1"], dtype=float), "rho_0": cs(0.0, 6)}
    ivw = np.array([fitrow(F, v, e, "MVMR-IVW") for e in EX])
    for s, R in COV.items():
        assert np.linalg.eigvalsh(R).min() > 0, (v, s)
        pkg = np.array([fitrow(F, v, e, f"Q-minimisation ({s})") for e in EX])
        b, f, tau, Q = qhet_converged(BX, SX, by, sy, R, ivw, pkg)
        assert f <= Q(pkg, tau) + 1e-8 and f <= Q(ivw, tau) + 1e-8, ("EUR", v, s)
        for j, e in enumerate(EX):
            out.append(dict(ancestry="EUR", variant=v, cov=s, exposure=e, b_ivw=ivw[j], b_qmin_package=pkg[j],
                            b_qmin_converged=b[j], sign_agrees_ivw=bool(np.sign(b[j]) == np.sign(ivw[j])), tau=tau,
                            Q_converged=f, Q_at_package=Q(pkg, tau), Q_at_ivw=Q(ivw, tau), L=BX.shape[0]))
        print(v, s, "tau %.4g" % tau, "Q %.2f (pkg %.2f, ivw %.2f)" % (f, Q(pkg, tau), Q(ivw, tau)),
              "eGFR %+.3f (pkg %+.3f)" % (b[4], pkg[4]), flush=True)

with open(os.path.join(RES, "QMIN_refit.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
bad = [(o["ancestry"], o["variant"], o["cov"], o["exposure"]) for o in out if not o["sign_agrees_ivw"]]
print("rows", len(out), "| converged Q-min sign disagrees with IVW:", bad if bad else "none")
