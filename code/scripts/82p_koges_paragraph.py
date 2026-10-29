# -*- coding: utf-8 -*-
"""82p (v4.8 stage A2, task S-K; was 82k3 until 2026-10-21 (v4.8 A2f)): independent re-derivation of the KoGES addendum fit, then the plain-language paragraph.

Second implementation, different tool stack from 82l (was 82k2) (numpy/scipy; the 82v functions wls() and condF(); no R, no MVMR package,
no TwoSampleMR). From the raw matrices in data/v48_koges and the null-correlation table it re-derives:
  1. K-primary and K-S2: multivariable IVW b, residual variance phi, floored SE; MVMR-Egger (oriented on KBMI) slope, intercept and
     floored SE; conditional F under gencov 0, the estimated, unit-variance and literal correlations, common rho -0.3 / +0.3;
  2. K-S1: IVW with the floor, MR-Egger slope and intercept (oriented, floored), weighted median point estimate (Bowden 2016,
     second-order weights, as TwoSampleMR);
  3. K-G1, K-G2, the CI, sign against the G0 primary (read from mvmr_eas_hf_gates.json), and the verdict;
and compares each with results/v48/mvmr_koges_hf.csv and mvmr_koges_hf_gates.json (relative tolerance 1e-6), raising on any
difference. A mutation (sign-flipped outcome beta in a copy of K_primary) must trip the IVW comparison.
The paragraph is then written from the gates JSON only; its templates were fixed before the fit (all four verdict branches).
Out:  results/v48/mvmr_koges_hf_verify.json, results/v48/mvmr_koges_hf_paragraph.txt
Run:  PYTHONUTF8=1 python 82p_koges_paragraph.py [--csv P --gates P --kdir D --out-dir D]   (the options exist for a dry run)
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

import argparse, csv, importlib.util, io, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = P4_BASE
V48 = os.path.join(BASE, "results", "v48")
spec = importlib.util.spec_from_file_location("v82", os.path.join(HERE, "82v_verify_eas_mvmr.py"))
V = importlib.util.module_from_spec(spec); spec.loader.exec_module(V)      # functions only (main() is guarded)
Z = V.Z
TOL = 1e-6


def need(c, m):
    if not c:
        raise SystemExit("VERIFY FAILED: " + m)


def read_tsv(p):
    rows = list(csv.DictReader(io.open(p, encoding="utf-8"), delimiter="\t"))
    need(len(rows) > 0, f"empty {p}")
    return rows


def corr_k(nc, expos, kind):
    K = len(expos)
    if kind == "gencov0":
        return np.eye(K)
    if kind.startswith("cs"):
        R = np.full((K, K), float(kind[2:])); np.fill_diagonal(R, 1.0); return R
    setname, col = {"est": ("pair_null", "r_rangecorr_infl"), "unitvar": ("pair_null", "r_rangecorr"),
                    "literal": ("all3_null", "r_raw")}[kind]
    R = np.eye(K)
    for i in range(K):
        for j in range(i + 1, K):
            hit = [r for r in nc if r["set"] == setname and {r["trait_a"], r["trait_b"]} == {expos[i], expos[j]}]
            need(len(hit) == 1, f"corr {expos[i]}-{expos[j]} {setname}")
            R[i, j] = R[j, i] = float(hit[0][col])
    return R


def mv(rows, expos, nc):
    BX = np.array([[float(r["bx_" + e]) for e in expos] for r in rows])
    SX = np.array([[float(r["sx_" + e]) for e in expos] for r in rows])
    by = np.array([float(r["by"]) for r in rows]); sy = np.array([float(r["sy"]) for r in rows])
    w = 1 / sy ** 2
    b, phi, se = V.wls(BX, by, w)
    o = np.where(BX[:, 0] < 0, -1.0, 1.0)
    eb, ephi, ese = V.wls(np.column_stack([np.ones(len(by)), BX * o[:, None]]), by * o, w)
    F = {k: V.condF(BX, SX, corr_k(nc, expos, k)) for k in ("gencov0", "est", "unitvar", "literal", "cs-0.3", "cs+0.3")}
    return dict(b=b, phi=phi, se=se, eb=eb, ephi=ephi, ese=ese, F=F, n=len(rows),
                own={e: sum(r["own_" + e] == "1" for r in rows) for e in expos})


def wmedian(bx, sx, by, sy):
    biv = by / bx
    wts = 1 / (sy ** 2 / bx ** 2 + by ** 2 * sx ** 2 / bx ** 4)
    o = np.argsort(biv, kind="stable"); bo = biv[o]; wo = wts[o]
    cs = (np.cumsum(wo) - 0.5 * wo) / wo.sum()
    i = int(np.max(np.where(cs < 0.5)[0]))
    return float(bo[i] + (bo[i + 1] - bo[i]) * (0.5 - cs[i]) / (cs[i + 1] - cs[i]))


def uv(rows, e):
    bx = np.array([float(r["bx_" + e]) for r in rows]); sx = np.array([float(r["sx_" + e]) for r in rows])
    by = np.array([float(r["by"]) for r in rows]); sy = np.array([float(r["sy"]) for r in rows])
    w = 1 / sy ** 2
    b, phi, se = V.wls(bx[:, None], by, w)
    o = np.where(bx < 0, -1.0, 1.0)
    eb, ephi, ese = V.wls(np.column_stack([np.ones(len(by)), np.abs(bx)]), by * o, w)
    return dict(ivw_b=float(b[0]), ivw_se=float(se[0]), phi=phi, egger_b=float(eb[1]), egger_se=float(ese[1]),
                egger_intercept=float(eb[0]), wm_b=wmedian(bx, sx, by, sy), meanF=float(np.mean((bx / sx) ** 2)), n=len(rows))


def close(a, b):
    return abs(a - b) <= TOL * max(1.0, abs(b))


def compare_mv(name, expos, f, res):
    bad = []
    for k, e in enumerate(expos):
        def one(est, pcor="not used"):
            hit = [r for r in res if r["model"] == name and r["exposure"] == e and r["estimator"] == est and r["pcor"] == pcor]
            need(len(hit) == 1, f"{name} {e} {est} row not found exactly once"); return hit[0]
        iv, eg = one("MVMR-IVW"), one(f"MVMR-Egger (oriented on {expos[0]})")
        checks = [("ivw b", f["b"][k], iv["b"]), ("ivw se", f["se"][k], iv["se"]), ("phi", f["phi"], iv["phi"]),
                  ("egger b", f["eb"][k + 1], eg["b"]), ("egger se", f["ese"][k + 1], eg["se"]),
                  ("n_own", f["own"][e], iv["n_own"]), ("nsnp", f["n"], iv["nsnp"])]
        checks += [(f"F {s}", f["F"][s][k], iv["condF_" + s]) for s in ("gencov0", "est", "unitvar", "literal", "cs-0.3", "cs+0.3")]
        for lab, mine, theirs in checks:
            if not close(float(mine), float(theirs)):
                bad.append(f"{name} {e} {lab}: numpy {float(mine):.10g} vs R {float(theirs):.10g}")
    ic = [r for r in res if r["model"] == name and r["estimator"] == "MVMR-Egger intercept"]
    if len(ic) != 1 or not close(f["eb"][0], float(ic[0]["b"])):
        bad.append(f"{name} Egger intercept")
    return bad


# ------------------------------------------------------------------ number formatting for the paragraph
SUP = str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")


def fp(p):
    if p >= 0.001:
        return f"P = {p:.2g}" if p < 0.1 else f"P = {p:.2f}"
    m, ex = f"{p:.1e}".split("e")
    return f"P = {m} \u00d7 10{str(int(ex)).translate(SUP)}"


def fb(x):
    return f"{x:+.3f}".replace("-", "\u2212")


def fo(x):
    return f"{math.exp(x):.2f}"


def ci_txt(b, lo, hi):
    return f"OR {fo(b)} per SD, 95% CI {fo(lo)}\u2013{fo(hi)}; log-odds {fb(b)}, {fb(lo)} to {fb(hi)}"


def paragraph(g):
    kp, s1, s2, pr = g["K_primary"], g["K_S1"], g["K_S2"], g["primary_G0"]
    v = g["interpretation"]["verdict"]
    Fk = kp["condF_KBMI"]
    Fvals = [Fk[s] for s in ("gencov0", "est", "unitvar", "literal", "cs-0.3", "cs0", "cs+0.3")]
    lead = ("Biobank Japan BMI, the BMI exposure of the primary East Asian model, was residualised on 47 diseases, heart failure "
            "among them. As a check, BMI was instrumented instead in KoGES, a population-based Korean cohort whose BMI GWAS "
            "(72,298 people) adjusted for age, sex, cohort and ancestry but for no disease, and the conditional model was refitted "
            "with the same CAD (Biobank Japan) and T2D (AGEN) exposures and the same Taiwanese heart-failure outcome (TPMI). ")
    est = (f"With {g['K_G1']['nsnp']} variants, {g['K_G1']['own_KBMI']} of them KoGES BMI instruments, genetically predicted BMI "
           f"was associated with heart failure after accounting for CAD and T2D liability ({ci_txt(kp['b'], kp['lo'], kp['hi'])}; "
           f"{fp(kp['p'])}; conditional F for BMI {Fk['est']:.1f}, {min(Fvals):.1f}\u2013{max(Fvals):.1f} across the covariance "
           f"assumptions). ")
    if v == "persisted":
        mid = (g["interpretation"]["sentence"] + " " +
               f"The KoGES-instrumented coefficient has the same sign as the Biobank Japan model's "
               f"({fb(pr['b'])}, {fb(pr['lo'])} to {fb(pr['hi'])}) and its interval "
               f"{'overlaps' if kp['ci_overlaps_primary_ci'] else 'does not overlap'} that model's. ")
    elif v == "inconclusive":
        mid = ("Because this interval includes zero, the sensitivity is inconclusive; it is not evidence against the Biobank "
               f"Japan result ({fb(pr['b'])}, {fb(pr['lo'])} to {fb(pr['hi'])}). ")
        est = est.replace("was associated with heart failure after accounting for CAD and T2D liability",
                          "had a heart-failure coefficient, after accounting for CAD and T2D liability, of")
    elif v == "not estimable":
        mid = (f"The prespecified gates were not met (K-G1 {'passed' if g['K_G1']['pass'] else 'failed'}, K-G2 "
               f"{'passed' if g['K_G2']['pass'] else 'failed'}), so the estimate is not interpreted and the disease-adjustment "
               "caveat stays in Methods. ")
        est = est.replace("was associated with heart failure after accounting for CAD and T2D liability",
                          "had a heart-failure coefficient, after accounting for CAD and T2D liability, of")
    else:
        mid = ("The interval excludes zero with the sign opposite to the Biobank Japan model; the pinned rule does not cover this "
               "case and no interpretation is attached here. ")
        est = est.replace("was associated with heart failure after accounting for CAD and T2D liability",
                          "had a heart-failure coefficient, after accounting for CAD and T2D liability, of")
    sup = (f"Without the CAD and T2D terms, KoGES BMI alone ({s1['nsnp']} instruments) gave {fb(s1['ivw_b'])} "
           f"(95% CI {fb(s1['ivw']['lo'])} to {fb(s1['ivw']['hi'])}) by inverse-variance weighting, {fb(s1['wm_b'])} by "
           f"weighted median and {fb(s1['egger_b'])} by MR-Egger (intercept {fp(s1['egger_intercept_p'])}); conditioning on "
           f"CAD alone ({s2['nsnp']} variants) gave {fb(s2['b'])} ({fb(s2['lo'])} to {fb(s2['hi'])}). ")
    tail = ("KoGES and Biobank Japan BMI are each per SD of a rank-normalised trait but were adjusted differently, so the "
            "coefficients are compared by sign and interval overlap, not size. This sensitivity is reported in the Supplement "
            "and does not change the Abstract.")
    return lead + est + mid + sup + tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=os.path.join(V48, "mvmr_koges_hf.csv"))
    ap.add_argument("--gates", default=os.path.join(V48, "mvmr_koges_hf_gates.json"))
    ap.add_argument("--kdir", default=os.path.join(BASE, "data", "v48_koges"))
    ap.add_argument("--out-dir", default=V48)
    a = ap.parse_args()
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_koges_hf_SPEC.txt", "results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt"], outputs=[os.path.join(a.out_dir, "mvmr_koges_hf_paragraph.txt"), os.path.join(a.out_dir, "mvmr_koges_hf_verify.json")], log=None)
    res = list(csv.DictReader(io.open(a.csv, encoding="utf-8")))
    need(len(res) == 46, f"{a.csv}: {len(res)} rows, expected 46")
    g = json.load(open(a.gates, encoding="utf-8"))
    nc = read_tsv(os.path.join(V48, "koges_null_corr.tsv"))
    g0 = json.load(open(os.path.join(V48, "mvmr_eas_hf_gates.json"), encoding="utf-8"))["primary"]
    rep = {}
    # 1. multivariable models
    fits = {}
    for name, expos in (("K_primary", ["KBMI", "CAD", "T2D"]), ("K_S2_kbmi_cad", ["KBMI", "CAD"])):
        rows = read_tsv(os.path.join(a.kdir, f"model_{name}.tsv"))
        f = mv(rows, expos, nc); fits[name] = (rows, f)
        bad = compare_mv(name, expos, f, res)
        need(not bad, "; ".join(bad))
        rep[name] = dict(n=f["n"], own=f["own"], b=f["b"].tolist(), se=f["se"].tolist(), phi=f["phi"],
                         F_est=f["F"]["est"].tolist(), checked="ivw b/se/phi, egger b/se/intercept, F x6, nsnp, n_own")
        print(f"[ok] {name}: numpy == R (KBMI {f['b'][0]:+.4f}, SE {f['se'][0]:.4f}, F est {f['F']['est'][0]:.2f})", flush=True)
    # 2. univariable
    rows1 = read_tsv(os.path.join(a.kdir, "model_K_S1_univariable.tsv"))
    u = uv(rows1, "KBMI")
    def row1(est):
        hit = [r for r in res if r["model"] == "K_S1_univariable" and r["estimator"] == est]
        need(len(hit) == 1, f"K_S1 {est} row"); return hit[0]
    for lab, mine, theirs in [("ivw b", u["ivw_b"], row1("Inverse variance weighted (TwoSampleMR)")["b"]),
                              ("ivw se", u["ivw_se"], row1("Inverse variance weighted (TwoSampleMR)")["se"]),
                              ("wm b", u["wm_b"], row1("Weighted median (TwoSampleMR)")["b"]),
                              ("egger b", u["egger_b"], row1("MR Egger (TwoSampleMR)")["b"]),
                              ("egger se", u["egger_se"], row1("MR Egger (TwoSampleMR)")["se"]),
                              ("egger intercept", u["egger_intercept"], row1("MR Egger intercept (TwoSampleMR)")["b"]),
                              ("mean F", u["meanF"], row1("Inverse variance weighted (TwoSampleMR)")["uv_meanF"]),
                              ("nsnp", u["n"], g["K_S1"]["nsnp"])]:
        need(close(float(mine), float(theirs)), f"K_S1 {lab}: numpy {mine:.10g} vs R {float(theirs):.10g}")
    rep["K_S1"] = u
    print(f"[ok] K_S1: numpy == R (IVW {u['ivw_b']:+.4f}, WM {u['wm_b']:+.4f}, Egger {u['egger_b']:+.4f})", flush=True)
    # 3. gates and verdict from the raw matrix
    rows, f = fits["K_primary"]
    b, se = float(f["b"][0]), float(f["se"][0]); lo, hi = b - Z * se, b + Z * se
    KG1 = f["n"] >= 50 and f["own"]["KBMI"] >= 15
    KG2 = float(f["F"]["est"][0]) >= 10
    excl = lo > 0 or hi < 0
    psign = math.copysign(1, g0["bmi_b"])
    verdict = ("not estimable" if not (KG1 and KG2) else "inconclusive" if not excl else
               "persisted" if math.copysign(1, b) == psign else "opposite sign (not covered by the pinned rule)")
    overl = not (hi < g0["bmi_lo"] or lo > g0["bmi_hi"])
    mine = (KG1, KG2, verdict, overl)
    theirs = (g["K_G1"]["pass"], g["K_G2"]["pass"], g["interpretation"]["verdict"], g["K_primary"]["ci_overlaps_primary_ci"])
    need(mine == theirs, f"gates differ: numpy {mine} vs R {theirs}")
    need(close(lo, g["K_primary"]["lo"]) and close(hi, g["K_primary"]["hi"]) and close(b, g["K_primary"]["b"]), "K-primary CI differs")
    need(close(g0["bmi_b"], g["primary_G0"]["b"]), "primary_G0 in the K gates JSON != mvmr_eas_hf_gates.json")
    rep["gates"] = dict(K_G1=KG1, K_G2=KG2, verdict=verdict, ci=[lo, hi], ci_overlaps_primary=overl, F_est=float(f["F"]["est"][0]))
    print(f"[ok] gates re-derived: K-G1 {KG1} K-G2 {KG2} verdict '{verdict}' overlap {overl}", flush=True)
    # 4. mutation: the comparison must be able to fail
    mut = [dict(r) for r in rows]
    k = max(range(len(mut)), key=lambda i: abs(float(mut[i]["by"]) / float(mut[i]["sy"])))
    mut[k]["by"] = str(-float(mut[k]["by"]))
    badm = compare_mv("K_primary", ["KBMI", "CAD", "T2D"], mv(mut, ["KBMI", "CAD", "T2D"], nc), res)
    need(any("ivw b" in x for x in badm), "mutation (sign-flipped outcome beta) did not trip the IVW comparison")
    rep["mutation"] = dict(snp=mut[k]["SNP"], tripped=len(badm), first=badm[0])
    print(f"[ok] mutation on {mut[k]['SNP']} tripped {len(badm)} comparisons (first: {badm[0]})", flush=True)
    # 5. paragraph from the gates JSON only
    txt = paragraph(g)
    for x in (g["K_primary"]["b"], g["K_primary"]["lo"], g["K_primary"]["hi"]):
        need(fo(x) in txt and fb(x) in txt, f"paragraph lacks {x}")
    open(os.path.join(a.out_dir, "mvmr_koges_hf_paragraph.txt"), "w", encoding="utf-8", newline="\n").write(txt + "\n")
    json.dump(rep, open(os.path.join(a.out_dir, "mvmr_koges_hf_verify.json"), "w", encoding="utf-8"), indent=1, default=float)
    print(f"[ok] wrote mvmr_koges_hf_verify.json and mvmr_koges_hf_paragraph.txt ({len(txt.split())} words)\n\n{txt}")


if __name__ == "__main__":
    main()
