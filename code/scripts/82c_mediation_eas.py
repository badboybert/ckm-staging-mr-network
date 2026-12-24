# -*- coding: utf-8 -*-
"""Step 82c (Paper 4 v4.8, gate G0 step 3; workstream B): East Asian product-method CAD share of BMI -> HF.

Prespecified in results/v48/mvmr_eas_hf_PRESPEC.txt (SECONDARY, descriptive):
    a = BBJ BMI -> BBJ CAD (results/network_eas_edges.csv), b = CAD coefficient of the primary East Asian MVMR
    (results/v48/mvmr_eas_hf.csv, MVMR-IVW, floored SE), share = a*b / total, total = univariable BBJ BMI -> TPMI HF
    (results/network_crosscohort_bbj_tpmi.csv, the +0.487 the prespecification fixes; DEVIATIONS D3-6).
    Monte-Carlo 95% interval, 200,000 draws, seed 12345, with a correlation sweep.
    Interpreted only if both the a and b 95% CIs exclude zero; otherwise "not estimable", interval for the Supplement.
The Monte-Carlo code is mc() from 65_mediation_covariance_sensitivity.py, imported unchanged (as 80c does), with
its draw count, seed and sweep grid. A self-check first reproduces the shipped European primary values (product 20%,
difference 21%) with the same code, exactly as 80c does.
Out: results/v48/mvmr_eas_hf_mediation.{txt,csv}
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

import csv, hashlib, importlib.util, io, json, os, sys
import numpy as np

BASE = P4_BASE
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
OUT = sys.argv[1] if len(sys.argv) > 1 else V48
PRESPEC = os.path.join(V48, "mvmr_eas_hf_PRESPEC.txt")
PIN_SHA = "4eba8fa804bccf9bb665f3cd9d5649e87ec64214627abd66748cd9bdb3e10dc9"
Z = 1.959964

_spec = importlib.util.spec_from_file_location(
    "m65", os.path.join(BASE, "scripts", "65_mediation_covariance_sensitivity.py"))
M65 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(M65)
assert M65.NDRAW == 200_000 and M65.SEED == 12345, "script 65 draw count / seed differ from the prespecification"

L, ROWS = [], []


def out(s=""):
    L.append(s); print(s, flush=True)


def need(cond, msg):
    if not cond:
        raise SystemExit("ASSERTION FAILED: " + msg)


def one(rows, what):
    need(len(rows) == 1, f"{what}: expected exactly one row, found {len(rows)}")
    return rows[0]


def mediation(total, se_t, a, se_a, b, se_b, direct, se_d):
    """As 80c: one rng per call (seed 12345), the all-zero interval first, then the script-65 sweep."""
    rng = np.random.default_rng(M65.SEED)
    (pl, ph), (dl, dh) = M65.mc(total, se_t, a, se_a, b, se_b, direct, se_d, 0.0, 0.0, rng, 0.0)
    sweep = []
    for rho_ab in M65.RHOS:
        for rho_td in M65.RHOS:
            for rho_at in M65.RHO_AT:
                r_ = M65.mc(total, se_t, a, se_a, b, se_b, direct, se_d, rho_ab, rho_td, rng, rho_at)
                if r_ is None:          # IR1: not a valid correlation matrix; skipped, not replaced
                    continue
                (sl, sh), (sdl, sdh) = r_
                sweep.append(dict(rho_ab=rho_ab, rho_total_direct=rho_td, rho_a_total=rho_at,
                                  prod_lo=100 * sl, prod_hi=100 * sh, diff_lo=100 * sdl, diff_hi=100 * sdh))
    return dict(prod=100 * a * b / total, prod_ci=(100 * pl, 100 * ph),
                diff=100 * (total - direct) / total, diff_ci=(100 * dl, 100 * dh), sweep=sweep)


def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/mvmr_eas_hf_mediation.txt", "results/v48/mvmr_eas_hf_mediation.csv"], log=out)
    # order: the prespecification is unchanged and older than the 82b result this reads
    sha = hashlib.sha256(open(PRESPEC, "rb").read()).hexdigest()
    need(sha == PIN_SHA, f"prespecification sha256 changed: {sha}")
    mv_path = os.path.join(V48, "mvmr_eas_hf.csv")
    need(os.path.getmtime(mv_path) > os.path.getmtime(PRESPEC), "mvmr_eas_hf.csv is older than the prespecification")

    out("=== East Asian product-method CAD share of BMI -> HF (prespecified, descriptive) ===")
    out(f"prespecification sha256 {sha[:12]}... unchanged; Monte-Carlo {M65.NDRAW:,} draws, seed {M65.SEED} (script 65 mc())")
    out("")
    # self-check, as 80c: the imported code must reproduce the shipped European primary values
    UNI = {(r["exposure"], r["outcome"]): (float(r["ivw_b"]), float(r["ivw_se"]))
           for r in csv.DictReader(io.open(os.path.join(RES, "forward_local_edges.csv"), encoding="utf-8"))}
    SH = {(r["model"], r["exposure"]): r for r in csv.DictReader(io.open(os.path.join(RES, "mvmr_cascade.csv"), encoding="utf-8"))}
    cad, bmi = SH[("HF_via_CAD", "CAD")], SH[("HF_via_CAD", "BMI")]
    chk = mediation(*UNI[("BMI", "HF")], *UNI[("BMI", "CAD")], float(cad["direct_b"]), float(cad["direct_se"]),
                    float(bmi["direct_b"]), float(bmi["direct_se"]))
    need(round(chk["prod"]) == 20 and round(chk["diff"]) == 21, "self-check failed: shipped European 20% / 21% not reproduced")
    out(f"self-check (shipped European primary): product {chk['prod']:.1f}% [{chk['prod_ci'][0]:.1f}, {chk['prod_ci'][1]:.1f}], "
        f"difference {chk['diff']:.1f}% - reproduces the shipped 20% / 21%")
    out("")

    # inputs
    edges = list(csv.DictReader(io.open(os.path.join(RES, "network_eas_edges.csv"), encoding="utf-8")))
    ea = one([r for r in edges if r["exposure"] == "BMI" and r["outcome"] == "CAD"], "BBJ BMI -> BBJ CAD")
    a, se_a, n_a = float(ea["ivw_b"]), float(ea["ivw_se"]), int(ea["nsnp"])
    need(round(a, 3) == 0.162 and round(se_a, 3) == 0.101, "a-path != prespecified BMI->CAD +0.162 (0.101)")
    cc = list(csv.DictReader(io.open(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv"), encoding="utf-8")))
    tt = one([r for r in cc if r["exposure"] == "BMI" and r["outcome"] == "HF"], "BBJ BMI -> TPMI HF")
    total, se_t, n_t = float(tt["ivw_b"]), float(tt["ivw_se"]), int(tt["nsnp"])
    need(round(total, 3) == 0.487 and round(se_t, 3) == 0.100, "total != prespecified +0.487 (0.100)")
    mv = list(csv.DictReader(io.open(mv_path, encoding="utf-8")))
    rb = one([r for r in mv if r["model"] == "primary" and r["exposure"] == "CAD" and r["estimator"] == "MVMR-IVW"], "primary CAD IVW")
    rd = one([r for r in mv if r["model"] == "primary" and r["exposure"] == "BMI" and r["estimator"] == "MVMR-IVW"], "primary BMI IVW")
    b, se_b = float(rb["b"]), float(rb["se"])
    direct, se_d = float(rd["b"]), float(rd["se"])
    a_lo, a_hi = a - Z * se_a, a + Z * se_a
    b_lo, b_hi = float(rb["lo"]), float(rb["hi"])
    need(abs(b_lo - (b - Z * se_b)) < 1e-9, "b CI in mvmr_eas_hf.csv is not b +/- 1.96 SE")
    a_excl, b_excl = (a_lo > 0 or a_hi < 0), (b_lo > 0 or b_hi < 0)
    estimable = a_excl and b_excl

    out("Inputs")
    out(f"  a  BBJ BMI -> BBJ CAD (univariable, {n_a} SNPs)            {a:+.3f} (SE {se_a:.3f}; 95% CI {a_lo:+.3f} to {a_hi:+.3f})"
        f"  -> {'excludes' if a_excl else 'INCLUDES'} zero")
    out(f"  b  CAD -> TPMI HF | BMI, T2D (primary MVMR, {rb['nsnp']} SNPs)  {b:+.3f} (SE {se_b:.3f}; 95% CI {b_lo:+.3f} to {b_hi:+.3f})"
        f"  -> {'excludes' if b_excl else 'INCLUDES'} zero")
    out(f"  total BBJ BMI -> TPMI HF (univariable, {n_t} SNPs)           {total:+.3f} (SE {se_t:.3f})")
    out(f"  direct BMI -> TPMI HF | CAD, T2D (primary MVMR)          {direct:+.3f} (SE {se_d:.3f})")
    out("")
    m = mediation(total, se_t, a, se_a, b, se_b, direct, se_d)
    sw_lo = min(s["prod_lo"] for s in m["sweep"]); sw_hi = max(s["prod_hi"] for s in m["sweep"])
    out("Product-method CAD share, a*b/total")
    out(f"  point {m['prod']:.1f}%; Monte-Carlo 95% interval, all correlations zero: {m['prod_ci'][0]:.1f}% to {m['prod_ci'][1]:.1f}%")
    out(f"  across the script-65 sweep ({len(m['sweep'])} combinations of corr(a,b), corr(total,direct), corr(a,total)): "
        f"{sw_lo:.1f}% to {sw_hi:.1f}%")
    out(f"  for reference only (not prespecified): difference method (total - direct)/total {m['diff']:.1f}% "
        f"({m['diff_ci'][0]:.1f}% to {m['diff_ci'][1]:.1f}%)")
    out("")
    out("RULE (prespecified): interpreted only if both the a and b 95% CIs exclude zero.")
    if estimable:
        out("  -> ESTIMABLE: both intervals exclude zero; the share above is interpreted.")
    else:
        why = " and ".join(x for x, ok in (("a", a_excl), ("b", b_excl)) if not ok)
        out(f"  -> NOT ESTIMABLE: the {why} interval includes zero. The share and its interval go to the Supplement only.")
    out("")
    if not a_excl:
        out("Biological reading: in East Asians the genetic BMI -> CAD step itself is not resolved (a spans zero), so")
        out("this design cannot say how much of adiposity's HF effect runs through coronary disease.")
    elif not b_excl:
        out("Biological reading: the CAD -> HF step conditional on BMI and T2D is not resolved (b spans zero), so this")
        out("design cannot say how much of adiposity's HF effect runs through coronary disease.")

    ROWS.append(dict(row="zero correlation", rho_ab=0.0, rho_total_direct=0.0, rho_a_total=0.0,
                     a=a, se_a=se_a, b=b, se_b=se_b, total=total, se_total=se_t, direct=direct, se_direct=se_d,
                     prod_point=round(m["prod"], 3), prod_lo=round(m["prod_ci"][0], 3), prod_hi=round(m["prod_ci"][1], 3),
                     diff_point=round(m["diff"], 3), diff_lo=round(m["diff_ci"][0], 3), diff_hi=round(m["diff_ci"][1], 3),
                     estimable=estimable))
    for s in m["sweep"]:
        ROWS.append(dict(row="sweep", rho_ab=s["rho_ab"], rho_total_direct=s["rho_total_direct"], rho_a_total=s["rho_a_total"],
                         a=a, se_a=se_a, b=b, se_b=se_b, total=total, se_total=se_t, direct=direct, se_direct=se_d,
                         prod_point=round(m["prod"], 3), prod_lo=round(s["prod_lo"], 3), prod_hi=round(s["prod_hi"], 3),
                         diff_point=round(m["diff"], 3), diff_lo=round(s["diff_lo"], 3), diff_hi=round(s["diff_hi"], 3),
                         estimable=estimable))
    need(len(ROWS) == 1 + M65.N_VALID, "sweep row count")
    io.open(os.path.join(OUT, "mvmr_eas_hf_mediation.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    with io.open(os.path.join(OUT, "mvmr_eas_hf_mediation.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ROWS[0].keys())); w.writeheader(); w.writerows(ROWS)
    need(hashlib.sha256(open(PRESPEC, "rb").read()).hexdigest() == PIN_SHA, "prespecification changed during the run")
    print(f"wrote {OUT}/mvmr_eas_hf_mediation.{{txt,csv}} ({len(ROWS)} rows)")


if __name__ == "__main__":
    main()
