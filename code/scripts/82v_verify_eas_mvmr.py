# -*- coding: utf-8 -*-
"""82v: second implementation of the 82b East Asian MVMR in numpy/scipy (no R, no MVMR package, no shared code).

Checks, all raising on failure:
  1. order: prespecification sha256 == pinned and its mtime precedes every step-2 file and every step-3 output;
  2. for all seven matrices: multivariable IVW b, residual variance phi, floored SE; MVMR-Egger (oriented on BMI) b,
     intercept and floored SE; conditional F (Sanderson-Windmeijer form, unweighted delta, sigma2 = d' Sigma_l d)
     under gencov 0, the estimated correlation, the literal matrix and common rho -0.3 / +0.3; compared to
     results/v48/mvmr_eas_hf.csv;
  3. Q-minimisation with the heterogeneity term solved exactly (scipy), compared to 82b's exact-tau diagnostic;
  4. gates G1, G2, G4 and the verdict re-derived from the raw matrix and compared to mvmr_eas_hf_gates.json;
  5. mutation: a sign-flipped outcome beta in a copy of the primary matrix must make check 2 fail.
Out: results/v48/g0_verify_eas_mvmr.json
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

import csv, hashlib, io, json, os, sys
import numpy as np
from scipy import optimize

BASE = P4_BASE
V48 = os.path.join(BASE, "results", "v48"); MDIR = os.path.join(BASE, "data", "mvmr_eas")
PRESPEC = os.path.join(V48, "mvmr_eas_hf_PRESPEC.txt")
PIN = "4eba8fa804bccf9bb665f3cd9d5649e87ec64214627abd66748cd9bdb3e10dc9"
Z = 1.959963984540054
MODELS = {"primary": ["BMI", "CAD", "T2D"], "S1_bmi_cad": ["BMI", "CAD"], "S2_enzan_primary": ["BMI", "CAD", "T2D"],
          "S2_enzan_S1": ["BMI", "CAD"], "S4_noT2Dsig_bmi": ["BMI", "CAD", "T2D"], "S5_pool5": ["BMI", "CAD", "T2D"],
          "S6_strict_clump": ["BMI", "CAD", "T2D"]}


def need(c, m):
    if not c:
        raise SystemExit("VERIFY FAILED: " + m)


def read_tsv(p):
    rows = list(csv.DictReader(io.open(p, encoding="utf-8"), delimiter="\t"))
    need(len(rows) > 0, f"empty {p}")
    return rows


def corr(expos, kind):
    nc = read_tsv(os.path.join(V48, "eas_null_corr.tsv"))
    K = len(expos); R = np.eye(K)
    if kind.startswith("cs"):
        rho = float(kind[2:]); R = np.full((K, K), rho); np.fill_diagonal(R, 1.0); return R
    setname, col = {"est": ("pair_null", "r_rangecorr_infl"), "literal": ("all3_null", "r_raw")}[kind]
    for i in range(K):
        for j in range(i + 1, K):
            hit = [r for r in nc if r["set"] == setname and {r["trait_a"], r["trait_b"]} == {expos[i], expos[j]}]
            need(len(hit) == 1, f"corr {expos[i]}-{expos[j]} {setname}")
            R[i, j] = R[j, i] = float(hit[0][col])
    return R


def wls(X, y, w):
    Xw = X * np.sqrt(w)[:, None]; yw = y * np.sqrt(w)
    b, *_ = np.linalg.lstsq(Xw, yw, rcond=None)
    r = yw - Xw @ b; n, k = X.shape
    phi = float(r @ r / (n - k))
    se_fe = np.sqrt(np.diag(np.linalg.inv(Xw.T @ Xw)))
    return b, phi, se_fe * np.sqrt(max(1.0, phi))


def condF(BX, SX, R):
    n, K = BX.shape; F = []
    for i in range(K):
        others = [j for j in range(K) if j != i]
        delta, *_ = np.linalg.lstsq(BX[:, others], BX[:, i], rcond=None)    # unweighted, no intercept
        dvec = np.zeros(K); dvec[i] = -1.0; dvec[others] = delta
        Sig = SX[:, :, None] * R[None, :, :] * SX[:, None, :]                  # per-SNP diag(se) R diag(se)
        s2 = np.einsum("j,njk,k->n", dvec, Sig, dvec)
        F.append(float(np.sum((BX[:, i] - BX[:, others] @ delta) ** 2 / s2) / n))
    return np.array(F)


def qmin_exact(BX, SX, by, sy, R):
    n, K = BX.shape
    def Q(b, tau2):
        M = SX * b[None, :]
        w = sy ** 2 + np.einsum("nj,jk,nk->n", M, R, M) + tau2
        return float(np.sum((by - BX @ b) ** 2 / w))
    b0 = np.linalg.lstsq(BX / sy[:, None], by / sy, rcond=None)[0]
    def bmin(tau2):
        o = optimize.minimize(lambda b: Q(b, tau2), b0, method="BFGS", options={"gtol": 1e-12, "maxiter": 5000})
        return o.x, o.fun
    _, q0 = bmin(0.0)
    if q0 <= n - 2:
        tau = 0.0
    else:
        tau = float(np.exp(optimize.brentq(lambda lt: bmin(np.exp(lt))[1] - (n - 2), np.log(1e-12), 0.0, xtol=1e-12)))
    return bmin(tau)[0], tau


def fit(rows, expos):
    BX = np.array([[float(r["bx_" + e]) for e in expos] for r in rows])
    SX = np.array([[float(r["sx_" + e]) for e in expos] for r in rows])
    by = np.array([float(r["by"]) for r in rows]); sy = np.array([float(r["sy"]) for r in rows])
    w = 1 / sy ** 2
    b, phi, se = wls(BX, by, w)
    o = np.where(BX[:, 0] < 0, -1.0, 1.0)
    Xe = np.column_stack([np.ones(len(by)), BX * o[:, None]])
    eb, ephi, ese = wls(Xe, by * o, w)
    Fs = {k: condF(BX, SX, corr(expos, k) if k != "gencov0" else np.eye(len(expos)))
          for k in ["gencov0", "est", "literal", "cs-0.3", "cs+0.3"]}
    return dict(BX=BX, SX=SX, by=by, sy=sy, b=b, phi=phi, se=se, eb=eb, ese=ese, F=Fs)


def compare(name, expos, f, res, tol=1e-6):
    bad = []
    for k, e in enumerate(expos):
        iv = [r for r in res if r["model"] == name and r["exposure"] == e and r["estimator"] == "MVMR-IVW"]
        eg = [r for r in res if r["model"] == name and r["exposure"] == e and r["estimator"].startswith("MVMR-Egger (")
              and r["pcor"] == "not used"]
        if len(iv) != 1 or len(eg) != 1:
            bad.append(f"{name} {e} rows"); continue
        iv, eg = iv[0], eg[0]
        for lab, mine, theirs in [("ivw b", f["b"][k], iv["b"]), ("ivw se", f["se"][k], iv["se"]), ("phi", f["phi"], iv["phi"]),
                                  ("egger b", f["eb"][k + 1], eg["b"]), ("egger se", f["ese"][k + 1], eg["se"]),
                                  ("F gencov0", f["F"]["gencov0"][k], iv["condF_gencov0"]), ("F est", f["F"]["est"][k], iv["condF_est"]),
                                  ("F literal", f["F"]["literal"][k], iv["condF_literal"]),
                                  ("F cs-0.3", f["F"]["cs-0.3"][k], iv["condF_cs-0.3"]), ("F cs+0.3", f["F"]["cs+0.3"][k], iv["condF_cs+0.3"])]:
            t = float(theirs)
            if abs(mine - t) > tol * max(1.0, abs(t)):
                bad.append(f"{name} {e} {lab}: numpy {mine:.10g} vs 82b {t:.10g}")
    ic = [r for r in res if r["model"] == name and r["estimator"] == "MVMR-Egger intercept"]
    if len(ic) != 1 or abs(f["eb"][0] - float(ic[0]["b"])) > tol:
        bad.append(f"{name} Egger intercept")
    return bad


def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/g0_verify_eas_mvmr.json"], log=None)
    rep = {}
    sha = hashlib.sha256(open(PRESPEC, "rb").read()).hexdigest()
    need(sha == PIN, "prespecification sha256 changed")
    pm = os.path.getmtime(PRESPEC)
    step2 = [os.path.join(dp, f) for dp, _, fs in os.walk(MDIR) for f in fs]
    step3 = [os.path.join(V48, f) for f in ("mvmr_eas_hf.csv", "mvmr_eas_hf_gates.json", "mvmr_eas_hf_qhet_diag.csv",
                                            "mvmr_eas_hf_mediation.txt", "mvmr_eas_hf_mediation.csv") if os.path.exists(os.path.join(V48, f))]
    step3 += [os.path.join(V48, "eas_qhet_boot", f) for f in os.listdir(os.path.join(V48, "eas_qhet_boot"))]
    need(len(step2) >= 80 and len(step3) >= 8, f"file enumeration too small: {len(step2)} step-2, {len(step3)} step-3")
    need(all(os.path.getmtime(p) > pm for p in step2 + step3), "a step-2/3 file predates the prespecification")
    rep["order"] = dict(sha256=sha, n_step2=len(step2), n_step3=len(step3), ok=True)

    res = list(csv.DictReader(io.open(os.path.join(V48, "mvmr_eas_hf.csv"), encoding="utf-8")))
    dg = list(csv.DictReader(io.open(os.path.join(V48, "mvmr_eas_hf_qhet_diag.csv"), encoding="utf-8")))
    gates = json.load(open(os.path.join(V48, "mvmr_eas_hf_gates.json"), encoding="utf-8"))
    fits = {}
    rep["models"] = {}
    for name, expos in MODELS.items():
        rows = read_tsv(os.path.join(MDIR, f"model_{name}.tsv"))
        f = fit(rows, expos); fits[name] = (rows, f)
        bad = compare(name, expos, f, res)
        need(not bad, "; ".join(bad))
        bq, tau = qmin_exact(f["BX"], f["SX"], f["by"], f["sy"], corr(expos, "est"))
        d = [r for r in dg if r["model"] == name and r["pcor"] == "est"]
        need(len(d) == len(expos), f"{name} diag rows")
        qd = max(abs(bq[k] - float(d[k]["b_tau_solved"])) for k in range(len(expos)))
        need(qd < 1e-4, f"{name} exact-tau Q-minimisation differs from 82b diagnostic by {qd:.2e}")
        rep["models"][name] = dict(nsnp=len(rows), bmi_b=float(f["b"][0]), bmi_se=float(f["se"][0]), phi=f["phi"],
                                   F_est=[float(x) for x in f["F"]["est"]], qmin_exact_bmi=float(bq[0]), qmin_maxdiff=qd)
        print(f"[ok] {name}: IVW/Egger/F x5 match 82b to 1e-6 relative; exact-tau Q-min within {qd:.1e}", flush=True)

    # gates from the raw primary matrix
    rows, f = fits["primary"]
    own = {e: sum(int(r["own_" + e]) for r in rows) for e in ["BMI", "CAD", "T2D"]}
    G1 = bool(len(rows) >= 50 and min(own.values()) >= 15)
    G2 = bool(f["F"]["est"][0] >= 10)
    hw = float(Z * f["se"][0]); G4 = bool(hw <= 0.25)
    lo, hi = float(f["b"][0] - hw), float(f["b"][0] + hw)
    verdict = "not estimable" if not (G1 and G2) else ("inconclusive" if not (G4 and (lo > 0 or hi < 0)) else "persisted")
    g = gates["G1"]["pass"], gates["G2"]["pass"], gates["G4"]["pass"], gates["interpretation"]["verdict"]
    need((G1, G2, G4, verdict) == g, f"gates differ: numpy {(G1, G2, G4, verdict)} vs 82b {g}")
    rep["gates"] = dict(G1=G1, own=own, nsnp=len(rows), G2=G2, F_bmi_est=float(f["F"]["est"][0]), G4=G4, halfwidth=hw,
                        bmi_ci=[lo, hi], verdict=verdict, cad_F_est=float(f["F"]["est"][1]))
    print(f"[ok] gates re-derived: G1 {G1} G2 {G2} G4 {G4} verdict {verdict}", flush=True)

    # mutation: flip one outcome beta in a copy; check 2 must now fail
    mut = [dict(r) for r in rows]
    k = max(range(len(mut)), key=lambda i: abs(float(mut[i]["by"]) / float(mut[i]["sy"])))
    mut[k]["by"] = str(-float(mut[k]["by"]))
    bad = compare("primary", MODELS["primary"], fit(mut, MODELS["primary"]), res)
    need(any("ivw b" in x for x in bad), "mutation (sign-flipped outcome beta) did not trip the IVW comparison")
    rep["mutation"] = dict(snp=mut[k]["SNP"], tripped=len(bad), first=bad[0])
    print(f"[ok] mutation on {mut[k]['SNP']} tripped {len(bad)} comparisons (first: {bad[0]})", flush=True)
    json.dump(rep, open(os.path.join(V48, "g0_verify_eas_mvmr.json"), "w", encoding="utf-8"), indent=1)
    print("wrote results/v48/g0_verify_eas_mvmr.json")


if __name__ == "__main__":
    main()
