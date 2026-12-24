# -*- coding: utf-8 -*-
"""Step 80c (R10 section 3): BMI/T2D -> CAD -> HF mediation with a UK-Biobank-free heart-failure outcome.

Pre-specified in results/mvmr_hf_noukb_PRESPEC.txt (written before this ran). Evaluates the three stability
criteria S1-S3 stated there; no criterion is chosen after seeing the result.

Inputs
  direct, b : results/mvmr_hf_noukb.csv (80b)            - exposure -> HF | others, refit
  total     : results/sensitivity_noukb_edges.csv (35)   - exposure -> HF univariable, SAME UKB-free source
  a         : primary spec   -> results/forward_local_edges.csv (exposure -> CAD, as shipped)
              secondary spec -> results/sensitivity_noukb_edges.csv (exposure -> CAD, UKB-free CAD source)
Monte-Carlo intervals reuse mc() from 65_mediation_covariance_sensitivity.py (same draws and seed), first
with every correlation at zero (the shipped interval), then over the script-65 covariance sweep.
A self-check re-derives the SHIPPED primary values (product 20%, difference 21%) with the same code.
Out: results/mediation_noukb.{txt,csv}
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

import csv, importlib.util, io, os
import numpy as np

BASE = P4_BASE
RES = os.path.join(BASE, "results")
_spec = importlib.util.spec_from_file_location(
    "m65", os.path.join(BASE, "scripts", "65_mediation_covariance_sensitivity.py"))
M65 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(M65)

UNI = {(r["exposure"], r["outcome"]): (float(r["ivw_b"]), float(r["ivw_se"]))
       for r in csv.DictReader(io.open(os.path.join(RES, "forward_local_edges.csv"), encoding="utf-8"))}
NOUKB = {(r["exposure"], r["outcome"], r["provider"]): (float(r["ivw_b"]), float(r["ivw_se"]))
         for r in csv.DictReader(io.open(os.path.join(RES, "sensitivity_noukb_edges.csv"), encoding="utf-8"))}
MV = {(r["fit"], r["exposure"]): r
      for r in csv.DictReader(io.open(os.path.join(RES, "mvmr_hf_noukb.csv"), encoding="utf-8"))}
SHIPPED = {(r["model"], r["exposure"]): r
           for r in csv.DictReader(io.open(os.path.join(RES, "mvmr_cascade.csv"), encoding="utf-8"))}

# source -> (MVMR fit name, HF provider in S12, UKB-free CAD provider in S12)
SOURCES = {"HERMESnoUKB": ("HERMESnoUKB", "HERMES", "CARDIoGRAM"),
           "FinnGen": ("FinnGen", "FinnGen", "FinnGen")}
L, ROWS = [], []


def out(s=""):
    L.append(s); print(s, flush=True)


def mediation(total, se_t, a, se_a, b, se_b, direct, se_d):
    rng = np.random.default_rng(M65.SEED)
    (pl, ph), (dl, dh) = M65.mc(total, se_t, a, se_a, b, se_b, direct, se_d, 0.0, 0.0, rng, 0.0)
    sweep = []
    for rho_ab in M65.RHOS:
        for rho_td in M65.RHOS:
            for rho_at in M65.RHO_AT:
                r_ = M65.mc(total, se_t, a, se_a, b, se_b, direct, se_d, rho_ab, rho_td, rng, rho_at)
                if r_ is not None:      # IR1: invalid correlation patterns are skipped, not replaced
                    sweep.append(r_)
    return dict(prod=100 * a * b / total, prod_ci=(100 * pl, 100 * ph),
                diff=100 * (total - direct) / total, diff_ci=(100 * dl, 100 * dh),
                prod_sweep=(100 * min(s[0][0] for s in sweep), 100 * max(s[0][1] for s in sweep)))


def main():
    out("=== UK-Biobank-free heart-failure outcome: headline MVMR and mediation (pre-specified) ===")
    out("")
    # self-check: the same code must reproduce the shipped primary numbers
    cad = SHIPPED[("HF_via_CAD", "CAD")]
    bmi = SHIPPED[("HF_via_CAD", "BMI")]
    chk = mediation(*UNI[("BMI", "HF")], *UNI[("BMI", "CAD")], float(cad["direct_b"]), float(cad["direct_se"]),
                    float(bmi["direct_b"]), float(bmi["direct_se"]))
    out(f"self-check (shipped primary, BMI): product {chk['prod']:.1f}% [{chk['prod_ci'][0]:.1f}, "
        f"{chk['prod_ci'][1]:.1f}], difference {chk['diff']:.1f}% [{chk['diff_ci'][0]:.1f}, {chk['diff_ci'][1]:.1f}]")
    assert round(chk["prod"]) == 20 and round(chk["diff"]) == 21, "self-check failed: shipped values not reproduced"
    out("")
    # The primary rows go into the same table so Supplementary Table S12 can set every comparison side by
    # side from ONE file. Their mediated shares are READ from the shipped result
    # (mediation_covariance_sensitivity.csv, all correlations zero), not re-simulated: a fresh random
    # stream moves the T2D upper bound 142.35 -> 142.9, which would print "143" beside a manuscript "142".
    SWEEP = list(csv.DictReader(io.open(os.path.join(RES, "mediation_covariance_sensitivity.csv"), encoding="utf-8")))
    for exp in ["BMI", "T2D"]:
        d = SHIPPED[("HF_via_CAD", exp)]
        direct, se_d, p_d = float(d["direct_b"]), float(d["direct_se"]), float(d["direct_p"])
        total, se_t = UNI[(exp, "HF")]
        a, se_a = UNI[(exp, "CAD")]
        z = [r for r in SWEEP if r["exposure"] == exp and float(r["rho_ab"]) == 0
             and float(r["rho_total_direct"]) == 0 and float(r["rho_a_total"]) == 0]
        assert len(z) == 1, f"shipped zero-correlation mediation row for {exp} not found exactly once"
        z = z[0]; allx = [r for r in SWEEP if r["exposure"] == exp]
        m = dict(prod=float(z["pm_product_point"]), prod_ci=(float(z["pm_product_lo"]), float(z["pm_product_hi"])),
                 diff=float(z["pm_diff_point"]), diff_ci=(float(z["pm_diff_lo"]), float(z["pm_diff_hi"])),
                 prod_sweep=(min(float(r["pm_product_lo"]) for r in allx),
                             max(float(r["pm_product_hi"]) for r in allx)))
        assert abs(m["prod"] - 100 * a * float(cad["direct_b"]) / total) < 0.01, "shipped point != recomputed point"
        ROWS.append(dict(source="Primary", spec="primary", exposure=exp, nsnp=d["nsnp"],
                         direct_b=round(direct, 4), direct_se=round(se_d, 4),
                         direct_lo=round(direct - 1.959964 * se_d, 4), direct_hi=round(direct + 1.959964 * se_d, 4),
                         direct_p=f"{p_d:.3g}", b_cad_hf=round(float(cad["direct_b"]), 4),
                         b_se=round(float(cad["direct_se"]), 4), total_b=round(total, 4), total_se=round(se_t, 4),
                         a_b=round(a, 4), a_se=round(se_a, 4),
                         pm_product=round(m["prod"], 2), pm_product_lo=round(m["prod_ci"][0], 2),
                         pm_product_hi=round(m["prod_ci"][1], 2), pm_diff=round(m["diff"], 2),
                         pm_diff_lo=round(m["diff_ci"][0], 2), pm_diff_hi=round(m["diff_ci"][1], 2),
                         pm_product_sweep_lo=round(m["prod_sweep"][0], 2),
                         pm_product_sweep_hi=round(m["prod_sweep"][1], 2)))
    verdict = {}
    for src, (fit, hfp, cadp) in SOURCES.items():
        cadhf = MV[(fit, "CAD")]
        b, se_b = float(cadhf["direct_b"]), float(cadhf["direct_se"])
        out(f"--- outcome: {src} (nSNP {cadhf['nsnp']}) ---")
        out(f"  CAD -> HF | BMI, T2D (b)  {b:+.3f} (se {se_b:.3f})   [shipped {float(cad['direct_b']):+.3f}]")
        crit = {}
        for exp in ["BMI", "T2D"]:
            d = MV[(fit, exp)]
            direct, se_d, p_d = float(d["direct_b"]), float(d["direct_se"]), float(d["direct_p"])
            lo, hi = direct - 1.959964 * se_d, direct + 1.959964 * se_d
            total, se_t = NOUKB[(exp, "HF", hfp)]
            out(f"  {exp} -> HF | others        {direct:+.3f} (95% CI {lo:+.3f} to {hi:+.3f}; P = {p_d:.2g})"
                f"   [shipped {float(SHIPPED[('HF_via_CAD', exp)]['direct_b']):+.3f}]")
            out(f"  {exp} -> HF total ({hfp})    {total:+.3f} (se {se_t:.3f})")
            for spec, (a, se_a) in (("primary", UNI[(exp, "CAD")]), ("secondary", NOUKB[(exp, "CAD", cadp)])):
                m = mediation(total, se_t, a, se_a, b, se_b, direct, se_d)
                out(f"    [{spec:9s} a={a:+.3f}] proportion mediated: product {m['prod']:.0f}% "
                    f"({m['prod_ci'][0]:.0f}-{m['prod_ci'][1]:.0f}%), difference {m['diff']:.0f}% "
                    f"({m['diff_ci'][0]:.0f}-{m['diff_ci'][1]:.0f}%); covariance sweep, product "
                    f"{m['prod_sweep'][0]:.0f}-{m['prod_sweep'][1]:.0f}%")
                ROWS.append(dict(source=src, spec=spec, exposure=exp, nsnp=cadhf["nsnp"],
                                 direct_b=round(direct, 4), direct_se=round(se_d, 4), direct_lo=round(lo, 4),
                                 direct_hi=round(hi, 4), direct_p=f"{p_d:.3g}", b_cad_hf=round(b, 4),
                                 b_se=round(se_b, 4), total_b=round(total, 4), total_se=round(se_t, 4),
                                 a_b=round(a, 4), a_se=round(se_a, 4),
                                 pm_product=round(m["prod"], 2), pm_product_lo=round(m["prod_ci"][0], 2),
                                 pm_product_hi=round(m["prod_ci"][1], 2), pm_diff=round(m["diff"], 2),
                                 pm_diff_lo=round(m["diff_ci"][0], 2), pm_diff_hi=round(m["diff_ci"][1], 2),
                                 pm_product_sweep_lo=round(m["prod_sweep"][0], 2),
                                 pm_product_sweep_hi=round(m["prod_sweep"][1], 2)))
                if spec == "primary" and exp == "BMI":
                    crit["S3"] = m["prod"] < 50
            if exp == "BMI":
                crit["S1"] = direct > 0 and lo > 0
            else:
                crit["S2"] = lo < 0 < hi
        verdict[src] = crit
        out(f"  criteria: S1 {'PASS' if crit['S1'] else 'FAIL'} | S2 {'PASS' if crit['S2'] else 'FAIL'} | "
            f"S3 {'PASS' if crit['S3'] else 'FAIL'}  ->  "
            f"{'DIRECTIONALLY STABLE' if all(crit.values()) else 'NOT STABLE'}")
        out("")
    out("VERDICT (pre-specified; primary = HERMESnoUKB): "
        + ("STABLE" if all(verdict["HERMESnoUKB"].values()) else "NOT STABLE")
        + " | FinnGen: " + ("STABLE" if all(verdict["FinnGen"].values()) else "NOT STABLE"))
    io.open(os.path.join(RES, "mediation_noukb.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    with io.open(os.path.join(RES, "mediation_noukb.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ROWS[0].keys())); w.writeheader(); w.writerows(ROWS)
    print("wrote results/mediation_noukb.{txt,csv}")


if __name__ == "__main__":
    main()
