# -*- coding: utf-8 -*-
"""Step 87 (v4.8 A2, task S-A.1): CAD share of genetically predicted BMI's association with all-aetiology HFpEF and HFrEF.

POST HOC. Specification written first: results/v48/subtype_cad_share_SPEC.txt (2026-10-21 07:23, sha256 b66d8c49...).
(The task text named this step 83; 83 was taken by 83_interaction_global_scale_v48.py before this file was created.)

Two-step univariable product of coefficients on the log-odds scale:
    share_s = a * b_s / c_s,  a = BMI->CAD (Europe), b_s = CAD->subtype, c_s = BMI->subtype (Enzan 2025 cross-ancestry).
Known answers first (raise on failure): per-SNP re-derivation of the seven legs on a Python stack (lib_tsmr_py) against
the shipped R/TwoSampleMR tables; the shipped Figure 2 BMI pm_product 20 [16, 25]; the all-cause two-step ~21%; the
shipped subtype heterogeneity z-tests; the Lin-Sullivan rho 0.0523 recomputed from the S1 counts.
Then: Monte Carlo (200,000 draws, seed 20261021) at rho = 0 and rho = Lin-Sullivan; weighted-median and MR-Egger legs;
instrument-aligned BMI->CAD; ancestry-mixture bound on an effective-N grid; non-coronary components.
Writes results/v48/subtype_cad_share.csv and results/v48/subtype_cad_share.txt. Reads only; overwrites nothing shipped.
Run: PYTHONUTF8=1 python 87_subtype_cad_share.py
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

import csv, io, math, os, re, sys
import numpy as np

BASE = P4_BASE
PKG47 = os.path.join(P4_ROOT, "submission package v4.7")
RES = os.path.join(BASE, "results"); V48 = os.path.join(RES, "v48"); DATA = os.path.join(BASE, "data")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_tsmr_py as L  # noqa: E402

N = 200_000
SEED = 20261021
OUT_CSV = os.path.join(V48, "subtype_cad_share.csv")
OUT_TXT = os.path.join(V48, "subtype_cad_share.txt")
LOG, ROWS = [], []


def say(s=""):
    LOG.append(s); print(s, flush=True)

# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/subtype_cad_share_SPEC.txt"], outputs=["results/v48/subtype_cad_share.csv", "results/v48/subtype_cad_share.txt"], log=say)


def p2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def read_csv(path, key):
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with io.open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{path}: empty")
    return {key(r): r for r in rows}


def row(section, analysis, quantity, subtype, point, lo=None, hi=None, estimator="IVW", rho=None, med=None,
        se=None, z=None, p=None, note=""):
    ROWS.append(dict(section=section, analysis=analysis, estimator=estimator,
                     rho="" if rho is None else f"{rho:.4f}", quantity=quantity, subtype=subtype,
                     point=f"{point:.6g}", mc_median="" if med is None else f"{med:.6g}",
                     lo95="" if lo is None else f"{lo:.6g}", hi95="" if hi is None else f"{hi:.6g}",
                     se_delta="" if se is None else f"{se:.6g}", z="" if z is None else f"{z:.4f}",
                     p="" if p is None else f"{p:.3g}", n_draws=N if lo is not None else "", note=note))


# ---------------------------------------------------------------- 0. shipped tables
FLE = read_csv(os.path.join(RES, "forward_local_edges.csv"), lambda r: (r["exposure"], r["outcome"]))
SUB = read_csv(os.path.join(RES, "network_hfsubtypes_allcause.csv"), lambda r: (r["exposure"], r["outcome"]))
HET = read_csv(os.path.join(RES, "hf_subtype_heterogeneity.csv"), lambda r: r["exposure"])
MV = read_csv(os.path.join(RES, "mvmr_cascade.csv"), lambda r: (r["model"], r["outcome"], r["exposure"]))
FIG2 = read_csv(os.path.join(BASE, "figures", "data", "fig2_mediation.csv"), lambda r: r["exposure"])
het_txt = io.open(os.path.join(RES, "hf_subtype_heterogeneity.txt"), encoding="utf-8").read()
m = re.search(r"induced correlation from shared controls: rho = ([0-9.]+)", het_txt)
assert m, "shipped rho line not found in hf_subtype_heterogeneity.txt"
RHO_SHIPPED = float(m.group(1))

say("=== Step 87: CAD share of BMI -> all-aetiology HFpEF / HFrEF (POST HOC; spec results/v48/subtype_cad_share_SPEC.txt) ===")
say("")

# ---------------------------------------------------------------- 1a. per-SNP re-derivation (known answer)
INS = os.path.join(DATA, "instruments")
LEGS = {
    ("BMI", "CAD"): ("BMI.clumped.tsv", "harmonised/BMI__CAD.outcome.tsv", FLE),
    ("BMI", "HF"): ("BMI.clumped.tsv", "harmonised/BMI__HF.outcome.tsv", FLE),
    ("CAD", "HF"): ("CAD.clumped.tsv", "harmonised/CAD__HF.outcome.tsv", FLE),
    ("BMI", "HFpEF"): ("BMI.clumped.tsv", "harmonised_hfsub/BMI__HFpEF.outcome.tsv", SUB),
    ("BMI", "HFrEF"): ("BMI.clumped.tsv", "harmonised_hfsub/BMI__HFrEF.outcome.tsv", SUB),
    ("CAD", "HFpEF"): ("CAD.clumped.tsv", "harmonised_hfsub/CAD__HFpEF.outcome.tsv", SUB),
    ("CAD", "HFrEF"): ("CAD.clumped.tsv", "harmonised_hfsub/CAD__HFrEF.outcome.tsv", SUB),
}
rng_wm = np.random.default_rng(SEED + 1)
EST, HARM = {}, {}
say("--- 1a. Known answer: per-SNP re-derivation on the Python stack vs the shipped TwoSampleMR tables ---")
for (e, o), (fi, fo, ship) in LEGS.items():
    d = L.load_pair(os.path.join(INS, fi), os.path.join(DATA, fo))
    HARM[(e, o)] = d
    iv, eg, wm = L.ivw(d), L.egger(d), L.weighted_median(d, rng_wm)
    s = ship[(e, o)]
    checks = [("nsnp", iv["nsnp"], int(float(s["nsnp"])), 0), ("ivw_b", iv["b"], float(s["ivw_b"]), 1e-8),
              ("ivw_se", iv["se"], float(s["ivw_se"]), 1e-8), ("egger_b", eg["b"], float(s["egger_b"]), 1e-8),
              ("wm_b", wm["b"], float(s["wm_b"]), 1e-8), ("Q", iv["Q"], float(s["Q"]), 1e-5)]
    for nm, mine, theirs, tol in checks:
        if abs(mine - theirs) > tol:
            raise AssertionError(f"known answer FAILED for {e}->{o} {nm}: python {mine!r} vs shipped {theirs!r}")
    EST[(e, o)] = dict(IVW=(iv["b"], iv["se"]), WM=(wm["b"], wm["se"]), Egger=(eg["b"], eg["se"]))
    say(f"  {e:3s}->{o:5s} n={iv['nsnp']:3d}  IVW {iv['b']:+.6f} ({iv['se']:.6f})  Egger {eg['b']:+.4f} ({eg['se']:.4f})  "
        f"WM {wm['b']:+.4f} (boot SE {wm['se']:.4f})  == shipped nsnp/ivw_b/ivw_se/egger_b/wm_b/Q")
say("  PASS: all seven legs reproduce the shipped tables (nsnp exact; betas and SEs to 1e-8).")
say("")

# ---------------------------------------------------------------- 1b. shipped Figure 2 pm_product (known answer)
rng = np.random.default_rng(SEED)
a0, sa0 = EST[("BMI", "CAD")]["IVW"]
t0, st0 = EST[("BMI", "HF")]["IVW"]
cadhf = MV[("HF_via_CAD", "HF", "CAD")]
bmv, sbmv = float(cadhf["direct_b"]), float(cadhf["direct_se"])
A = rng.normal(a0, sa0, N); Bm = rng.normal(bmv, sbmv, N); T = rng.normal(t0, st0, N)
pm = A * Bm / T
pm_pt, pm_lo, pm_hi = a0 * bmv / t0, *np.percentile(pm, [2.5, 97.5])
f2 = FIG2["BMI"]
say("--- 1b. Known answer: shipped Figure 2 BMI proportion mediated (product, b = CAD|BMI,T2D from MVMR) ---")
say(f"  {100*pm_pt:.2f}% (MC {100*pm_lo:.2f}-{100*pm_hi:.2f})  vs fig2_mediation.csv pm_product {f2['pm_product']} [{f2['pm_lo']}, {f2['pm_hi']}]")
if (round(100 * pm_pt), round(100 * pm_lo), round(100 * pm_hi)) != (int(f2["pm_product"]), int(float(f2["pm_lo"])), int(float(f2["pm_hi"]))):
    raise AssertionError("known answer FAILED: Figure 2 pm_product does not reproduce")
row("known_answer", "all-cause HF, product with MVMR b (shipped Figure 2)", "share_pct", "HF (all-cause)", 100 * pm_pt,
    100 * pm_lo, 100 * pm_hi, note="reproduces figures/data/fig2_mediation.csv BMI pm_product 20 [16,25]")
cad_u, scad_u = EST[("CAD", "HF")]["IVW"]
ts = rng.normal(cad_u, scad_u, N)
two = A * ts / T
two_pt = a0 * cad_u / t0
say(f"  all-cause two-step univariable a*(CAD->HF)/(BMI->HF) = {100*two_pt:.2f}% (MC {100*np.percentile(two,2.5):.2f}-{100*np.percentile(two,97.5):.2f})")
if round(100 * two_pt) != 21:
    raise AssertionError("known answer FAILED: all-cause two-step should be ~21%")
row("known_answer", "all-cause HF, two-step univariable (the subtype analogue)", "share_pct", "HF (all-cause)", 100 * two_pt,
    100 * np.percentile(two, 2.5), 100 * np.percentile(two, 97.5), note="same estimator as the subtype shares")
say("  PASS")
say("")

# ---------------------------------------------------------------- 2. rho and ancestry counts
say("--- 2. Shared-control correlation and ancestry composition (S1 rows 15-16, read-only) ---")
import openpyxl  # noqa: E402
wb = openpyxl.load_workbook(os.path.join(PKG47, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True, data_only=True)
s1 = list(wb["S1_data_sources"].iter_rows(values_only=True))
CNT = {}
pat = re.compile(r"([\d,]+) cases / ([\d,]+) controls \(European ([\d,]+) / ([\d,]+); East Asian ([\d,]+) / ([\d,]+)\)")
for r in s1:
    if r and r[0] and str(r[0]).startswith(("HFpEF", "HFrEF")):
        mm = pat.search(str(r[5]))
        assert mm, f"S1 sample-size cell not parsed: {r[5]!r}"
        v = [int(x.replace(",", "")) for x in mm.groups()]
        assert v[0] == v[2] + v[4] and v[1] == v[3] + v[5], f"S1 ancestry split does not add up: {v}"
        CNT[str(r[0])[:5]] = dict(cases=v[0], ctrl=v[1], eur_ca=v[2], eur_co=v[3], eas_ca=v[4], eas_co=v[5])
assert set(CNT) == {"HFpEF", "HFrEF"}, f"S1 rows for both subtypes not found: {sorted(CNT)}"
src68 = io.open(os.path.join(BASE, "scripts", "68_hf_allcause_subtypes_extract.py"), encoding="utf-8").read()
for sub, gc in (("HFpEF", "GCST90654629"), ("HFrEF", "GCST90654628")):
    mm = re.search(gc + r" = " + sub + r"\s+N=[\d,]+ \(([\d,]+) cases: ([\d,]+) EUR \+ ([\d,]+) EAS\)", src68)
    assert mm, f"case counts for {sub} not found in 68 docstring"
    c68 = [int(x.replace(",", "")) for x in mm.groups()]
    assert c68 == [CNT[sub]["cases"], CNT[sub]["eur_ca"], CNT[sub]["eas_ca"]], f"{sub}: S1 vs 68 case counts differ {c68}"
n0 = CNT["HFpEF"]["ctrl"]; assert n0 == CNT["HFrEF"]["ctrl"], "controls must be shared"
n1, n2 = CNT["HFpEF"]["cases"], CNT["HFrEF"]["cases"]
RHO = math.sqrt(n1 * n2 / ((n1 + n0) * (n2 + n0)))
assert round(RHO, 4) == RHO_SHIPPED, f"Lin-Sullivan rho {RHO:.5f} != shipped {RHO_SHIPPED}"
say(f"  cases HFpEF {n1:,} / HFrEF {n2:,}; shared controls {n0:,}; Lin-Sullivan rho = {RHO:.5f} (shipped text {RHO_SHIPPED}) PASS")


def neff(ca, co):
    return 4.0 / (1.0 / ca + 1.0 / co)


FEAS = {}
for sub in ("HFpEF", "HFrEF"):
    c = CNT[sub]
    ne, na = neff(c["eur_ca"], c["eur_co"]), neff(c["eas_ca"], c["eas_co"])
    FEAS[sub] = na / (ne + na)
    say(f"  {sub}: Neff EUR {ne:,.0f}, EAS {na:,.0f} -> East Asian share by effective N {100*FEAS[sub]:.1f}% "
        f"(participant fraction {100*(c['eas_ca']+c['eas_co'])/(c['cases']+c['ctrl']):.1f}%)")
    row("ancestry", "East Asian share of the subtype outcome by effective N", "eas_share_pct", sub, 100 * FEAS[sub],
        note=f"participant fraction {100*(c['eas_ca']+c['eas_co'])/(c['cases']+c['ctrl']):.1f}%; ignores allele-frequency differences")

# known answer: shipped subtype heterogeneity z-tests (rho = 0 and 0.05 columns)
for ex in ("BMI", "CAD"):
    (bp, sp), (br, sr) = EST[(ex, "HFpEF")]["IVW"], EST[(ex, "HFrEF")]["IVW"]
    p0 = p2((bp - br) / math.hypot(sp, sr))
    pr = p2((bp - br) / math.sqrt(sp ** 2 + sr ** 2 - 2 * RHO * sp * sr))
    # the shipped column labelled p_rho_0.05 was computed at the Lin-Sullivan rho 0.0523 (label rounded); checked here
    hp0, hp05 = float(HET[ex]["p_rho_0.00"]), float(HET[ex]["p_rho_0.05"])
    if abs(p0 / hp0 - 1) > 1e-6 or abs(pr / hp05 - 1) > 1e-3:
        raise AssertionError(f"known answer FAILED: {ex} subtype heterogeneity P {p0}/{pr} vs shipped {hp0}/{hp05}")
    say(f"  {ex}: HFpEF - HFrEF = {bp-br:+.4f}; P(rho=0) {p0:.3g} == shipped {hp0:.3g}; P(rho={RHO:.4f}) {pr:.3g}")
    row("context", f"{ex}->subtype difference (shipped test, recomputed)", "beta_diff_HFpEF_minus_HFrEF", "both", bp - br,
        bp - br - 1.96 * math.hypot(sp, sr), bp - br + 1.96 * math.hypot(sp, sr), rho=0.0, se=math.hypot(sp, sr),
        z=(bp - br) / math.hypot(sp, sr), p=p0, note=f"P at Lin-Sullivan rho {pr:.3g}; interval analytic")
say("")


# ---------------------------------------------------------------- 3. Monte Carlo engine
def draws(legs, rho, gen):
    (a, sa), (cP, scP), (cR, scR), (bP, sbP), (bR, sbR) = legs
    Ad = gen.normal(a, sa, N)
    z1 = gen.standard_normal(N); z2 = rho * z1 + math.sqrt(1 - rho ** 2) * gen.standard_normal(N)
    z3 = gen.standard_normal(N); z4 = rho * z3 + math.sqrt(1 - rho ** 2) * gen.standard_normal(N)
    return Ad, cP + scP * z1, cR + scR * z2, bP + sbP * z3, bR + sbR * z4


def q(x):
    return float(np.median(x)), float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))


def delta_diff(legs, rho):
    (a, sa), (cP, scP), (cR, scR), (bP, sbP), (bR, sbR) = legs
    g = bR / cR - bP / cP
    vR = (sbR / cR) ** 2 + (bR * scR / cR ** 2) ** 2
    vP = (sbP / cP) ** 2 + (bP * scP / cP ** 2) ** 2
    cov = rho * sbR * sbP / (cR * cP) + rho * bR * bP * scR * scP / (cR ** 2 * cP ** 2)
    var = g ** 2 * sa ** 2 + a ** 2 * (vR + vP - 2 * cov)
    return a * g, math.sqrt(var)


def run(label, legs, rho, estimator, section="primary", note=""):
    gen = np.random.default_rng(SEED)
    Ad, CP, CR, BP, BR = draws(legs, rho, gen)
    (a, _), (cP, scP), (cR, scR), (bP, sbP), (bR, sbR) = legs
    sP, sR = Ad * BP / CP, Ad * BR / CR
    d, rt = sR - sP, sR / sP
    ncP, ncR = CP - Ad * BP, CR - Ad * BR
    pts = dict(sP=a * bP / cP, sR=a * bR / cR)
    dd, dse = delta_diff(legs, rho)
    z = dd / dse
    tail = 2 * min(np.mean(d <= 0), np.mean(d >= 0))
    tail_txt = f"MC two-sided tail {tail:.2g}" if tail > 0 else f"MC two-sided tail < {2/N:.0e} (no draw <= 0)"
    out = {}
    for nm, sub, pt, arr in (("share_pct", "HFpEF", 100 * pts["sP"], 100 * sP), ("share_pct", "HFrEF", 100 * pts["sR"], 100 * sR),
                             ("noncoronary_share_pct", "HFpEF", 100 * (1 - pts["sP"]), 100 * (1 - sP)),
                             ("noncoronary_share_pct", "HFrEF", 100 * (1 - pts["sR"]), 100 * (1 - sR))):
        md, lo, hi = q(arr); row(section, label, nm, sub, pt, lo, hi, estimator, rho, md, note=note); out[(nm, sub)] = (pt, lo, hi)
    md, lo, hi = q(100 * d)
    row(section, label, "share_diff_pp_HFrEF_minus_HFpEF", "both", 100 * dd, lo, hi, estimator, rho, md, 100 * dse, z, p2(z),
        note=f"delta-method SE/z/P; {tail_txt}; {note}".strip("; "))
    out["diff"] = (100 * dd, lo, hi, 100 * dse, z, p2(z), tail_txt)
    md, lo, hi = q(rt)
    row(section, label, "share_ratio_HFrEF_over_HFpEF", "both", pts["sR"] / pts["sP"], lo, hi, estimator, rho, md, note=note)
    out["ratio"] = (pts["sR"] / pts["sP"], lo, hi)
    # non-coronary component on the log-odds scale and its difference (HFpEF - HFrEF)
    ncp_pt, ncr_pt = cP - a * bP, cR - a * bR
    for sub, pt, arr in (("HFpEF", ncp_pt, ncP), ("HFrEF", ncr_pt, ncR)):
        md, lo, hi = q(arr); row(section, label, "noncoronary_logodds", sub, pt, lo, hi, estimator, rho, md, note=note)
        out[("ncl", sub)] = (pt, lo, hi)
    sa = legs[0][1]
    var_tot = scP ** 2 + scR ** 2 - 2 * rho * scP * scR
    var_nc = var_tot + (bP - bR) ** 2 * sa ** 2 + a ** 2 * (sbP ** 2 + sbR ** 2 - 2 * rho * sbP * sbR)
    znc = (ncp_pt - ncr_pt) / math.sqrt(var_nc)
    md, lo, hi = q(ncP - ncR)
    row(section, label, "noncoronary_logodds_diff_HFpEF_minus_HFrEF", "both", ncp_pt - ncr_pt, lo, hi, estimator, rho, md,
        math.sqrt(var_nc), znc, p2(znc),
        note=(f"identity: = total diff {cP-cR:+.4f} + CAD-route diff {a*(bR-bP):+.4f}; total-difference term carries "
              f"{100*var_tot/var_nc:.0f}% of the variance; {note}").strip("; "))
    out["ncdiff"] = (ncp_pt - ncr_pt, lo, hi, math.sqrt(var_nc), znc, p2(znc), var_tot / var_nc)
    return out


def legs_for(est):
    return [EST[("BMI", "CAD")][est], EST[("BMI", "HFpEF")][est], EST[("BMI", "HFrEF")][est],
            EST[("CAD", "HFpEF")][est], EST[("CAD", "HFrEF")][est]]


def show(label, r):
    say(f"  {label}")
    say(f"    CAD share  HFpEF {r[('share_pct','HFpEF')][0]:5.1f}% ({r[('share_pct','HFpEF')][1]:.1f}-{r[('share_pct','HFpEF')][2]:.1f})"
        f"   HFrEF {r[('share_pct','HFrEF')][0]:5.1f}% ({r[('share_pct','HFrEF')][1]:.1f}-{r[('share_pct','HFrEF')][2]:.1f})")
    d = r["diff"]
    say(f"    difference {d[0]:+.1f} pp (MC {d[1]:+.1f} to {d[2]:+.1f}); delta SE {d[3]:.2f} pp, z {d[4]:.2f}, P {d[5]:.2g}; {d[6]}")
    say(f"    ratio HFrEF/HFpEF {r['ratio'][0]:.2f} (MC {r['ratio'][1]:.2f}-{r['ratio'][2]:.2f})")
    say(f"    non-coronary share HFpEF {r[('noncoronary_share_pct','HFpEF')][0]:.1f}%  HFrEF {r[('noncoronary_share_pct','HFrEF')][0]:.1f}%;"
        f" log-odds {r[('ncl','HFpEF')][0]:.3f} ({r[('ncl','HFpEF')][1]:.3f}-{r[('ncl','HFpEF')][2]:.3f}) vs "
        f"{r[('ncl','HFrEF')][0]:.3f} ({r[('ncl','HFrEF')][1]:.3f}-{r[('ncl','HFrEF')][2]:.3f})")
    n = r["ncdiff"]
    say(f"    non-coronary difference (HFpEF - HFrEF) {n[0]:+.3f} (MC {n[1]:+.3f} to {n[2]:+.3f}); z {n[4]:.2f}, P {n[5]:.2g};"
        f" {100*n[6]:.0f}% of its variance from the total-difference term")


say("--- 3. Primary (IVW legs) ---")
lv = legs_for("IVW")
(a, _), (cP, _), (cR, _), (bP, _), (bR, _) = lv
say(f"  legs: a = BMI->CAD {a:+.4f}; c = BMI->HFpEF {cP:+.4f}, BMI->HFrEF {cR:+.4f}; b = CAD->HFpEF {bP:+.4f}, CAD->HFrEF {bR:+.4f}")
lr = math.log((bR / bP) * (cP / cR))
say(f"  ratio decomposition: (CAD->HFrEF / CAD->HFpEF) {bR/bP:.3f} x (BMI->HFpEF / BMI->HFrEF) {cP/cR:.3f};"
    f" CAD-leg contrast carries {100*math.log(bR/bP)/lr:.0f}% of log(ratio)")
row("primary", "ratio decomposition", "cad_leg_ratio_HFrEF_over_HFpEF", "both", bR / bP,
    note=f"x BMI-leg ratio HFpEF/HFrEF {cP/cR:.4f}; CAD-leg contrast = {100*math.log(bR/bP)/lr:.0f}% of log share ratio")
PRIM = {}
for rho in (0.0, RHO):
    PRIM[rho] = run("two-step univariable, IVW legs", lv, rho, "IVW")
    show(f"rho = {rho:.4f}", PRIM[rho])
say("")

# ---------------------------------------------------------------- 4. estimator sensitivity
say("--- 4. Estimator sensitivity (same draw scheme; rho applied to the subtype pairs as for IVW) ---")
SENS = {}
for est in ("WM", "Egger"):
    lg = legs_for(est)
    say("  " + est + " legs: " + ", ".join(f"{n} {b:+.4f} ({s:.4f})" for n, (b, s) in
                                     zip(("BMI->CAD", "BMI->HFpEF", "BMI->HFrEF", "CAD->HFpEF", "CAD->HFrEF"), lg)))
    for rho in (0.0, RHO):
        SENS[(est, rho)] = run(f"two-step univariable, {est} legs", lg, rho, est, section="sensitivity_estimator",
                               note="WM SE by bootstrap (1,000)" if est == "WM" else "MR-Egger SE as TwoSampleMR")
        show(f"{est}, rho = {rho:.4f}", SENS[(est, rho)])
say("")

# ---------------------------------------------------------------- 5. instrument-aligned BMI->CAD
say("--- 5. Instrument alignment: BMI->CAD on the BMI instruments retained in both subtype files ---")
keep = {r["SNP"] for r in HARM[("BMI", "HFpEF")]} & {r["SNP"] for r in HARM[("BMI", "HFrEF")]}
dal = [r for r in HARM[("BMI", "CAD")] if r["SNP"] in keep]
if len(dal) < 100:
    raise AssertionError(f"aligned BMI->CAD set implausibly small: {len(dal)}")
ival = L.ivw(dal)
say(f"  {len(dal)} SNPs (of {len(HARM[('BMI','CAD')])}): BMI->CAD {ival['b']:+.4f} ({ival['se']:.4f}) vs all-instrument {a:+.4f}")
row("sensitivity_aligned", "BMI->CAD on subtype-retained BMI instruments", "bmi_cad_beta", "both", ival["b"],
    ival["b"] - 1.96 * ival["se"], ival["b"] + 1.96 * ival["se"], se=ival["se"], note=f"{len(dal)} SNPs; analytic CI")
la = [(ival["b"], ival["se"])] + lv[1:]
ALN = run("two-step univariable, IVW legs, aligned BMI->CAD", la, RHO, "IVW", section="sensitivity_aligned")
show(f"aligned, rho = {RHO:.4f}", ALN)
say("")

# ---------------------------------------------------------------- 6. ancestry-mixture bound
say("--- 6. Ancestry-mixture bound (observed slope = [(1-f) + f r] x European slope; r common to both subtypes) ---")
fP, fR = FEAS["HFpEF"], FEAS["HFrEF"]


def eur_equiv(rc, rb, base=lv):
    (aa, _), (cp, _), (cr, _), (bp, _), (br, _) = base
    kcP, kcR = (1 - fP) + fP * rc, (1 - fR) + fR * rc
    kbP, kbR = (1 - fP) + fP * rb, (1 - fR) + fR * rb
    return aa * (bp / kcP) / (cp / kbP), aa * (br / kcR) / (cr / kbR), (kcP, kcR, kbP, kbR)


grid = []
for rc in (0.0, 0.25, 0.5, 0.75, 1.0):
    for rb in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
        sp_, sr_, _ = eur_equiv(rc, rb)
        grid.append((rc, rb, sp_, sr_, sr_ / sp_, sr_ - sp_))
gmin = min(grid, key=lambda g: g[4]); dmin = min(grid, key=lambda g: g[5])
for rc, rb, sp_, sr_, rt_, df_ in grid:
    row("ancestry_bound", f"European-equivalent shares, r_CAD={rc}, r_BMI={rb}", "share_ratio_HFrEF_over_HFpEF", "both", rt_,
        note=f"HFpEF {100*sp_:.1f}%, HFrEF {100*sr_:.1f}%, diff {100*df_:+.1f} pp")
say(f"  grid r_CAD 0-1 x r_BMI 0.5-2 (30 points): minimum ratio {gmin[4]:.2f} at r_CAD={gmin[0]}, r_BMI={gmin[1]}"
    f" (shares {100*gmin[2]:.1f}% / {100*gmin[3]:.1f}%); minimum difference {100*dmin[5]:+.1f} pp at r_CAD={dmin[0]}, r_BMI={dmin[1]}")
# Monte-Carlo interval at the worst grid point and at the named worst case (r_CAD = 0, r_BMI = 1)
for rc, rb, lab in ((0.0, 1.0, "worst case: East Asian stratum carries no CAD signal, full BMI signal"),
                    (gmin[0], gmin[1], "grid minimum of the ratio")):
    _, _, (kcP, kcR, kbP, kbR) = eur_equiv(rc, rb)
    lw = [lv[0], (lv[1][0] / kbP, lv[1][1] / kbP), (lv[2][0] / kbR, lv[2][1] / kbR),
          (lv[3][0] / kcP, lv[3][1] / kcP), (lv[4][0] / kcR, lv[4][1] / kcR)]
    rr = run(f"ancestry bound ({lab}; r_CAD={rc}, r_BMI={rb})", lw, RHO, "IVW", section="ancestry_bound_mc")
    show(f"{lab} (r_CAD={rc}, r_BMI={rb}), rho = {RHO:.4f}", rr)
cad_ratio_obs = bR / bP
conv = 1.0 / (1 - fP)
need_rR = (cad_ratio_obs * (1 - fP) - (1 - fR)) / fR
say(f"  converse: with equal European CAD legs, mixing alone gives a CAD-leg ratio <= {conv:.2f} (r_HFrEF = 1, r_HFpEF = 0);"
    f" the observed {cad_ratio_obs:.2f} would need an East Asian CAD->HFrEF {need_rR:.1f}x the European value (r_HFpEF = 0)")
row("ancestry_bound", "converse: largest CAD-leg ratio from mixing alone if European CAD legs were equal", "cad_leg_ratio", "both",
    conv, note=f"observed CAD-leg ratio {cad_ratio_obs:.3f}; reaching it needs East Asian CAD->HFrEF {need_rR:.2f}x European")
say("")

# ---------------------------------------------------------------- 7. write
fields = ["section", "analysis", "estimator", "rho", "quantity", "subtype", "point", "mc_median", "lo95", "hi95",
          "se_delta", "z", "p", "n_draws", "note"]
with io.open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(ROWS)
say(f"wrote {OUT_CSV} ({len(ROWS)} rows)")
say("Labels: POST HOC; two-step univariable; outcomes cross-ancestry (East Asian share by effective N above); the share ratio"
    " largely re-expresses the shipped CAD->HFrEF > CAD->HFpEF contrast.")
io.open(OUT_TXT, "w", encoding="utf-8").write("\n".join(LOG) + "\n")
