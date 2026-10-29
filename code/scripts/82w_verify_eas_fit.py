"""82w fit (v4.8 G0 step 5a independent checker). Own numpy implementation; no R, no MVMR package, no code shared with 82b/82v.

Inputs: data/mvmr_eas/verify_82w/cc.pkl (my own raw extraction), V_*.kept (my own PLINK clumps), the null-correlation
table (results/v48/eas_null_corr.tsv; values only). Step-3 outputs are read ONLY at the end, for comparison.
Output: results/v48/verify_82w/fit.json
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

# 2026-10-21 (v4.8 A1d): docstring wording only (the internal noun for a checking script -> 'independent checker'): the deposit's vocabulary check scans this deposited file. No code changed.
import json, pickle, csv, math
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/fit.json"], log=None)
import numpy as np
from scipy.optimize import minimize, brentq
from scipy.stats import norm

BASE = P4_BASE
OUT = BASE + "/data/mvmr_eas/verify_82w"
RES = BASE + "/results/v48/verify_82w"
Z = 1.959963984540054

cc = pickle.load(open(OUT + "/cc.pkl", "rb"))
REC = {r["rsid"]: r for r in cc["recs"]}


def kept(name):
    s = open(OUT + f"/{name}.kept").read().split()
    if not s:
        raise SystemExit(f"{name} empty")
    return s


S6_REPAIR = ["rs123378", "rs1328412", "rs1544050", "rs879882"]  # re-derived by 82w_verify_eas_ld.py (same 4)
MODELS = {
    "primary": (kept("V_primary"), ["BMI", "CAD", "T2D"]),
    "S1_bmi_cad": (kept("V_S1"), ["BMI", "CAD"]),
    "S6_strict_repaired": ([s for s in kept("V_S6") if s not in S6_REPAIR], ["BMI", "CAD", "T2D"]),
    "S6_strict_plink_only": (kept("V_S6"), ["BMI", "CAD", "T2D"]),
}

# correlation settings (values from eas_null_corr.tsv; pairs BMI-CAD, BMI-T2D, CAD-T2D)
nc = {(r["pair"], r["set"]): r for r in csv.DictReader(open(BASE + "/results/v48/eas_null_corr.tsv", encoding="utf-8"), delimiter="\t")}


def Rmat(exps, vals):
    K = len(exps); R = np.eye(K)
    for i in range(K):
        for j in range(i + 1, K):
            R[i, j] = R[j, i] = vals[(exps[i], exps[j])]
    return R


def setting(name, exps):
    pairs = [(a, b) for i, a in enumerate(["BMI", "CAD", "T2D"]) for b in ["BMI", "CAD", "T2D"][i + 1:]]
    if name == "none":
        v = {p: 0.0 for p in pairs}
    elif name.startswith("common"):
        rho = float(name.split("_")[1]); v = {p: rho for p in pairs}
    else:
        col, st = {"estimated_D3-1": ("r_rangecorr_infl", "pair_null"), "literal_all3null": ("r_raw", "all3_null"),
                   "rangecorr_unitvar": ("r_rangecorr", "pair_null")}[name]
        v = {p: float(nc[(f"{p[0]}-{p[1]}", st)][col]) for p in pairs}
    R = Rmat(exps, v)
    if np.min(np.linalg.eigvalsh(R)) <= 0:
        raise SystemExit(f"{name} not PD")
    return R


SETTINGS = ["none", "estimated_D3-1", "literal_all3null", "rangecorr_unitvar", "common_-0.3", "common_0.3"]


S4_DROP = sorted(s for s in MODELS["primary"][0] if REC[s]["in_BMI"] == "1" and REC[s]["p_T2D"] < 5e-8)
print("S4 drops", len(S4_DROP), S4_DROP)
MODELS["S4_noT2Dsig_bmi"] = ([s for s in MODELS["primary"][0] if s not in S4_DROP], ["BMI", "CAD", "T2D"])
MODELS["S2_enzan_primary"] = (kept("V_S2"), ["BMI", "CAD", "T2D"])
OUTCOME = {m: ("ENZAN" if m.startswith("S2") else "TPMI") for m in MODELS}
CUR = {"m": None}


def mats(snps, exps):
    oc = OUTCOME[CUR["m"]] if CUR["m"] else "TPMI"
    rows = [REC[s] for s in snps]
    X = np.array([[r["b_" + e] for e in exps] for r in rows])
    S = np.array([[r["s_" + e] for e in exps] for r in rows])
    y = np.array([r["b_" + oc] for r in rows])
    sy = np.array([r["s_" + oc] for r in rows])
    assert np.all(sy > 0) and np.all(S > 0) and np.isfinite(X).all() and np.isfinite(y).all()
    return X, S, y, sy


def wls(X, y, sy, intercept=False):
    if intercept:
        X = np.column_stack([np.ones(len(y)), X])
    w = 1 / sy ** 2
    XtWX = X.T @ (X * w[:, None])
    b = np.linalg.solve(XtWX, X.T @ (w * y))
    r = y - X @ b
    L, P = X.shape
    resvar = float(np.sum(w * r ** 2) / (L - P))
    se_fixed = np.sqrt(np.diag(np.linalg.inv(XtWX)))
    se = se_fixed * math.sqrt(max(1.0, resvar))
    return b, se, se_fixed, resvar


def ivw(X, y, sy):
    b, se, sef, rv = wls(X, y, sy)
    return dict(b=b.tolist(), se=se.tolist(), se_fixed=sef.tolist(), resvar=rv, rse=math.sqrt(rv),
                lo=(b - Z * se).tolist(), hi=(b + Z * se).tolist(), p=(2 * norm.sf(np.abs(b / se))).tolist())


def egger(X, y, sy, orient=0):
    sg = np.sign(X[:, orient]); sg[sg == 0] = 1
    Xo, yo = X * sg[:, None], y * sg
    b, se, sef, rv = wls(Xo, yo, sy, intercept=True)
    return dict(intercept=b[0], intercept_se=se[0], intercept_lo=b[0] - Z * se[0], intercept_hi=b[0] + Z * se[0],
                intercept_p=float(2 * norm.sf(abs(b[0] / se[0]))),
                b=b[1:].tolist(), se=se[1:].tolist(), lo=(b[1:] - Z * se[1:]).tolist(), hi=(b[1:] + Z * se[1:]).tolist(),
                resvar=rv)


def condF(X, S, R, delta_mode="ols"):
    L, K = X.shape
    F = []
    for j in range(K):
        o = [k for k in range(K) if k != j]
        if delta_mode == "ols":
            d = np.linalg.lstsq(X[:, o], X[:, j], rcond=None)[0]
        res = None

        def Q(d):
            v = np.array([-1.0] + list(d))  # coefficient vector on (x_j, x_-j): residual = x_j - x_-j d
            idx = [j] + o
            # per-SNP variance of x_j - x_-j d = v' Sigma_i v with sign: v = (1, -d)
            vv = np.array([1.0] + list(-np.asarray(d)))
            Sig = (S[:, idx][:, :, None] * S[:, idx][:, None, :]) * R[np.ix_(idx, idx)][None, :, :]
            s2 = np.einsum("a,nab,b->n", vv, Sig, vv)
            return float(np.sum((X[:, j] - X[:, o] @ d) ** 2 / s2))

        if delta_mode == "qmin":
            d0 = np.linalg.lstsq(X[:, o], X[:, j], rcond=None)[0]
            d = minimize(Q, d0, method="Nelder-Mead", options=dict(xatol=1e-10, fatol=1e-10, maxiter=20000)).x
        F.append(Q(d) / (L - K + 1))
    return F


def qhet(X, S, y, sy, R, tau_mode="package"):
    """Q-minimisation: minimise sum (y - Xb)^2 / (sy^2 + b' Sigma_i b + tau2). tau2 solved so that min Q = L - 2
    (MVMR 0.4.8 Qtemp convention, interval -10..10) or fixed at 0."""
    L, K = X.shape
    Sig = (S[:, :, None] * S[:, None, :]) * R[None, :, :]

    def Qb(b, t2):
        w = sy ** 2 + np.einsum("a,nab,b->n", b, Sig, b) + t2
        if np.any(w <= 0):
            return 1e30
        return float(np.sum((y - X @ b) ** 2 / w))

    b0 = wls(X, y, sy)[0]

    def bmin(t2):
        r = minimize(lambda b: Qb(b, t2), b0, method="Nelder-Mead", options=dict(xatol=1e-10, fatol=1e-10, maxiter=40000))
        r = minimize(lambda b: Qb(b, t2), r.x, method="BFGS")
        return r.x, r.fun

    if tau_mode == "zero":
        b, q = bmin(0.0); return dict(b=b.tolist(), Q=q, tau2=0.0)
    # solve Qmin(t2) = L - 2
    f = lambda t2: bmin(t2)[1] - (L - 2)
    lo = -float(np.min(sy ** 2)) * 0.999
    f0 = f(0.0)
    if f0 > 0:
        hi = 1e-4
        while f(hi) > 0:
            hi *= 4
        t2 = brentq(f, 0.0, hi, xtol=1e-14)
    else:
        t2 = brentq(f, lo, 0.0, xtol=1e-14) if f(lo) > 0 else lo
    b, q = bmin(t2)
    return dict(b=b.tolist(), Q=q, tau2=t2)


def qstat(X, S, y, sy, R, b):
    Sig = (S[:, :, None] * S[:, None, :]) * R[None, :, :]
    w = sy ** 2 + np.einsum("a,nab,b->n", b, Sig, b)
    return float(np.sum((y - X @ b) ** 2 / w))


out = {}
for m, (snps, exps) in MODELS.items():
    CUR["m"] = m
    X, S, y, sy = mats(snps, exps)
    L, K = X.shape
    own = {e: sum(1 for s in snps if REC[s]["in_" + e] == "1") for e in exps}
    o = dict(nsnp=L, own=own, exps=exps, ivw=ivw(X, y, sy), egger=egger(X, y, sy))
    o["condF_ols"] = {st: condF(X, S, setting(st, exps)) for st in SETTINGS}
    o["condF_qmin_delta_estimated"] = condF(X, S, setting("estimated_D3-1", exps), "qmin")
    Rest = setting("estimated_D3-1", exps)
    o["qhet_package_tau"] = qhet(X, S, y, sy, Rest, "package")
    o["qhet_tau0"] = qhet(X, S, y, sy, Rest, "zero")
    o["qhet_literal_tau0"] = qhet(X, S, y, sy, setting("literal_all3null", exps), "zero")
    o["Q_ivw_estimated"] = qstat(X, S, y, sy, Rest, np.array(o["ivw"]["b"]))
    out[m] = o
    print(m, L, own, "IVW", np.round(o["ivw"]["b"], 4), "SE", np.round(o["ivw"]["se"], 4), "resvar", round(o["ivw"]["resvar"], 3),
          "F est", np.round(o["condF_ols"]["estimated_D3-1"], 2), "Egger", np.round(o["egger"]["b"], 3),
          "Qhet", np.round(o["qhet_package_tau"]["b"], 3), flush=True)

# univariable BMI totals on comparable rule (descriptive; for the ratio reading)
CUR["m"] = None
out["S4_drop_list"] = S4_DROP


def uni(snps):
    X, S, y, sy = mats(snps, ["BMI"])
    return ivw(X, y, sy)
own_bmi_nonpal = [r["rsid"] for r in cc["recs"] if r["in_BMI"] == "1" and r["pal"] == "0"
                  and r.get("st_BMI") == "present" and r.get("st_TPMI") == "present"]
prim_bmi_own = [s for s in MODELS["primary"][0] if REC[s]["in_BMI"] == "1"]
out["univariable_BMI"] = dict(own_nonpal_tpmi_present=dict(n=len(own_bmi_nonpal), **uni(own_bmi_nonpal)),
                              own_in_primary_matrix=dict(n=len(prim_bmi_own), **uni(prim_bmi_own)),
                              all_primary_snps=dict(n=len(MODELS["primary"][0]), **uni(MODELS["primary"][0])))
json.dump(out, open(RES + "/fit.json", "w"), indent=1, default=float)
print("univariable", {k: (v["n"], round(v["b"][0], 4), round(v["se"][0], 4)) for k, v in out["univariable_BMI"].items()})
