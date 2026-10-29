# -*- coding: utf-8 -*-
"""Step 86 (v4.8 A2, task S-A.3): one table of BMI -> heart failure across European and East Asian designs, the G0
conditional models, and the zero-overlap HF-edge contrast (POST HOC). Spec: results/v48/eas_hf_table_SPEC.txt (written first).

Known answers first (raise on failure), on the Python stack (lib_tsmr_py), against the shipped TwoSampleMR tables:
  the eight zero-overlap HF edges and CAD->CAD; the eight European HF edges; HERMES-noUKB and FinnGen BMI->HF;
  BBJ->BBJ and TPMI->TPMI BMI->HF; the BBJ+TPMI fixed-effect pool. The G0 rows are read from results/v48/mvmr_eas_hf.csv.
Contrast (post hoc): IV-weighted slope through the origin of zero-overlap on European estimates over the seven other HF edges
(HbA1c excluded: unit mismatch), BMI's departure, a CAD->CAD-calibrated variant, a no-CAD variant, and ratio-of-ratios.
Writes results/v48/eas_hf_table.csv and .txt. Reads only. Run: PYTHONUTF8=1 python 86_eas_hf_table.py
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

import csv, gzip, io, math, os, re, sys

BASE = P4_BASE
PKG47 = os.path.join(P4_ROOT, "submission package v4.7")
RES = os.path.join(BASE, "results"); V48 = os.path.join(RES, "v48"); DATA = os.path.join(BASE, "data")
INS = os.path.join(DATA, "instruments")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_tsmr_py as L  # noqa: E402

OUT_CSV = os.path.join(V48, "eas_hf_table.csv"); OUT_TXT = os.path.join(V48, "eas_hf_table.txt")
LOG, ROWS = [], []
FAM = ["CAD", "HDL", "LDL", "SBP", "T2D", "TC", "TG"]


def say(s=""):
    LOG.append(s); print(s, flush=True)

# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/eas_hf_table_SPEC.txt"], outputs=["results/v48/eas_hf_table.csv", "results/v48/eas_hf_table.txt"], log=say)


def p2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def table(fn, key):
    p = os.path.join(RES, fn)
    with io.open(p, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{p}: empty")
    return {key(r): r for r in rows}


def check(lab, d, sh):
    iv = L.ivw(d)
    if iv["nsnp"] != int(float(sh["nsnp"])) or abs(iv["b"] - float(sh["ivw_b"])) > 1e-8 or abs(iv["se"] - float(sh["ivw_se"])) > 1e-8:
        raise AssertionError(f"known answer FAILED {lab}: python n={iv['nsnp']} b={iv['b']!r} se={iv['se']!r} vs shipped "
                             f"{sh['nsnp']} {sh['ivw_b']} {sh['ivw_se']}")
    return iv


def add(block, row_label, b, se, lo=None, hi=None, p=None, nsnp="", **cav):
    if lo is None and se not in (None, ""):
        lo, hi = b - 1.96 * se, b + 1.96 * se
    if p is None and se not in (None, "") and se > 0:
        p = p2(b / se)
    ROWS.append(dict(block=block, row=row_label, nsnp=nsnp, b=f"{b:.6g}", se="" if se in (None, "") else f"{se:.6g}",
                     lo95="" if lo is None else f"{lo:.6g}", hi95="" if hi is None else f"{hi:.6g}",
                     OR_95ci=(f"{math.exp(b):.2f} ({math.exp(lo):.2f}-{math.exp(hi):.2f})" if cav.pop("or_", True) and lo is not None else ""),
                     p="" if p is None else f"{p:.3g}",
                     instruments=cav.get("instruments", ""), outcome=cav.get("outcome", ""), outcome_definition=cav.get("definition", ""),
                     cases=cav.get("cases", ""), overlap=cav.get("overlap", ""), exposure_scale=cav.get("xscale", ""),
                     outcome_scale=cav.get("yscale", ""), design_note=cav.get("note", "")))


say("=== Step 86: BMI -> HF across European and East Asian designs; zero-overlap HF-edge contrast (spec results/v48/eas_hf_table_SPEC.txt) ===")
say("")
FLE = table("forward_local_edges.csv", lambda r: (r["exposure"], r["outcome"]))
XC = table("network_crosscohort_bbj_tpmi.csv", lambda r: (r["exposure"], r["outcome"]))
EASW = table("network_eas_edges.csv", lambda r: (r["exposure"], r["outcome"]))
TPW = table("network_tpmi_full.csv", lambda r: (r["exposure"], r["outcome"]))
NOUKB = table("sensitivity_noukb_edges.csv", lambda r: (r["exposure"], r["outcome"], r["provider"]))
META = table("network_eas_meta_fixed.csv", lambda r: (r["exposure"], r["outcome"]))
CASC = table("mvmr_cascade.csv", lambda r: (r["model"], r["outcome"], r["exposure"]))
MVNO = table("mvmr_hf_noukb.csv", lambda r: (r["fit"], r["exposure"]))
G0 = {}
with io.open(os.path.join(V48, "mvmr_eas_hf.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["estimator"] == "MVMR-IVW":
            G0[(r["model"], r["exposure"])] = r
for k in (("primary", "BMI"), ("S1_bmi_cad", "BMI"), ("S6_strict_clump", "BMI"), ("S5_pool5", "BMI"), ("primary", "CAD")):
    if k not in G0:
        raise KeyError(f"G0 row {k} missing from mvmr_eas_hf.csv")

# ---------------------------------------------------------------- 1. known answers
say("--- 1. Known answers: per-SNP re-derivation (Python stack) vs shipped tables ---")
SD_SBP = float(re.search(r"^SD_SBP\s*=\s*([\d.]+)", io.open(os.path.join(BASE, "scripts", "14_standardise.py"), encoding="utf-8").read(),
                         flags=re.M).group(1))
XCI, EURI = {}, {}
for e in ["BMI"] + FAM:
    XCI[e] = check(f"XC {e}->HF", L.load_pair(os.path.join(INS, f"{e}.eas.clumped.tsv"),
                                             os.path.join(DATA, "harmonised_crosscohort", f"BBJ_{e}__TPMI_HF.outcome.tsv")), XC[(e, "HF")])
    EURI[e] = check(f"EUR {e}->HF", L.load_pair(os.path.join(INS, f"{e}.clumped.tsv"), os.path.join(DATA, "harmonised", f"{e}__HF.outcome.tsv")),
                    FLE[(e, "HF")])
kcal = check("XC CAD->CAD", L.load_pair(os.path.join(INS, "CAD.eas.clumped.tsv"),
                                        os.path.join(DATA, "harmonised_crosscohort", "BBJ_CAD__TPMI_CAD.outcome.tsv")), XC[("CAD", "CAD")])
say("  zero-overlap HF edges + CAD->CAD (9) and European HF edges (8): reproduce (nsnp exact; b, se to 1e-8)")
NO = {}
for prov in ("HERMES", "FinnGen"):
    NO[prov] = check(f"noUKB {prov}", L.load_pair(os.path.join(INS, "BMI.clumped.tsv"),
                                                  os.path.join(DATA, "harmonised_noukb", f"BMI__HF_{prov}.outcome.tsv")),
                     NOUKB[("BMI", "HF", prov)])
bbj = check("BBJ->BBJ", L.load_pair(os.path.join(INS, "BMI.eas.clumped.tsv"), os.path.join(DATA, "harmonised_eas", "BMI__HF.outcome.tsv")),
            EASW[("BMI", "HF")])
tp = check("TPMI->TPMI", L.load_pair(os.path.join(INS, "BMI.tpmi.clumped.tsv"), os.path.join(DATA, "harmonised_tpmi", "BMI__HF.outcome.tsv")),
           TPW[("BMI", "HF")])
say(f"  HERMES-noUKB, FinnGen, BBJ->BBJ, TPMI->TPMI BMI->HF: reproduce")
w1, w2 = 1 / bbj["se"] ** 2, 1 / tp["se"] ** 2
pool_b, pool_se = (w1 * bbj["b"] + w2 * tp["b"]) / (w1 + w2), math.sqrt(1 / (w1 + w2))
sm = META[("BMI", "HF")]
if abs(pool_b - float(sm["ivw_b"])) > 1e-8 or abs(pool_se - float(sm["ivw_se"])) > 1e-8:
    raise AssertionError(f"known answer FAILED FE pool {pool_b} {pool_se} vs {sm['ivw_b']} {sm['ivw_se']}")
say(f"  BBJ + TPMI fixed-effect pool {pool_b:+.4f} ({pool_se:.4f}) == network_eas_meta_fixed.csv. PASS")
say("")

# ---------------------------------------------------------------- 2. case counts (S1, read-only; TPMI from the file header)
import openpyxl  # noqa: E402
wb = openpyxl.load_workbook(os.path.join(PKG47, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True, data_only=True)
S1 = list(wb["S1_data_sources"].iter_rows(values_only=True))
def s1cases(trait, anc, cohort_sub):
    for r in S1:
        if r and r[0] == trait and r[2] == anc and cohort_sub in str(r[3]):
            m = re.search(r"([\d,]+) cases / ([\d,]+) controls", str(r[5]))
            return f"{m.group(1)} / {m.group(2)}" if m else str(r[5])
    raise KeyError((trait, anc, cohort_sub))
C_HERMES = s1cases("Heart failure", "European", "Henry")
C_BBJHF = s1cases("HF", "East Asian", "Biobank Japan")
with gzip.open(os.path.join(DATA, "uploads", "tpmi", "428.saige.txt.gz"), "rt") as f:
    h = f.readline().rstrip("\n").split("\t"); r0 = dict(zip(h, f.readline().rstrip("\n").split("\t")))
C_TPMI = f"{int(r0['N_case']):,} / {int(r0['N_ctrl']):,}"
say(f"  cases / controls: HERMES 2025 {C_HERMES}; BBJ HF (Enzan) {C_BBJHF}; TPMI PheCode 428 {C_TPMI}")
say("")

# ---------------------------------------------------------------- 3. table A: BMI -> HF
say("--- 3. BMI -> HF, log-odds per SD of genetically predicted BMI (each population's own SD) ---")
EURX = "per SD BMI (Yengo 2018, GIANT + UK Biobank)"
BBJX = "per SD BMI (Biobank Japan, Akiyama 2017; residualised on 47 diseases incl. HF, M3c)"
for lab, iv, outc, dfn, cases, ov in (
        ("Europe: HERMES 2025 (primary)", EURI["BMI"], "HERMES (Henry 2025)", "all-cause HF, study-specific definitions", C_HERMES,
         "partial (UK Biobank in exposure and outcome)"),
        ("Europe: HERMES without UK Biobank", NO["HERMES"], "HERMES UK-Biobank-free release (Shah 2020)", "all-cause HF, study-specific",
         "not carried in release file", "outcome excludes UK Biobank; exposure contains it"),
        ("Europe: FinnGen R12", NO["FinnGen"], "FinnGen R12 I9_HEARTFAIL", "registry-coded HF", "not carried (500,348 total)",
         "none expected (FinnGen not in GIANT/UK Biobank)")):
    add("A_univariable", lab, iv["b"], iv["se"], nsnp=iv["nsnp"], instruments="Yengo 2018 BMI (European)", outcome=outc,
        definition=dfn, cases=cases, overlap=ov, xscale=EURX, yscale="log-odds (observed scale)")
    say(f"  {lab:38s} {iv['b']:+.3f} ({iv['se']:.3f})  OR {math.exp(iv['b']):.2f}")
for lab, iv, ins, outc, dfn, cases, ov, xs, nt in (
        ("East Asia: BBJ -> BBJ", bbj, "Biobank Japan BMI", "Biobank Japan HF (Enzan 2025)", "physician-diagnosed HF, hospital biobank",
         C_BBJHF, "complete (within-cohort, one-sample)", BBJX, "shares BBJ instrument betas with the zero-overlap design"),
        ("East Asia: TPMI -> TPMI", tp, "TPMI BMI", "TPMI HF", "PheCode 428 (hospital EHR-coded)", C_TPMI,
         "complete (within-cohort, one-sample)", "per SD BMI (TPMI GWAS)", "the only design with non-BBJ instruments"),
        ("East Asia: BBJ -> TPMI (zero overlap)", XCI["BMI"], "Biobank Japan BMI", "TPMI HF", "PheCode 428 (hospital EHR-coded)", C_TPMI,
         "none (Japanese instruments, Taiwanese outcome)", BBJX, "not an independent replicate of the two within-cohort designs")):
    add("A_univariable", lab, iv["b"], iv["se"], nsnp=iv["nsnp"], instruments=ins, outcome=outc, definition=dfn, cases=cases,
        overlap=ov, xscale=xs, yscale="log-odds (observed scale)", note=nt)
    say(f"  {lab:38s} {iv['b']:+.3f} ({iv['se']:.3f})  OR {math.exp(iv['b']):.2f}")
add("A_univariable", "East Asia: fixed-effect pool of BBJ->BBJ and TPMI->TPMI", pool_b, pool_se, nsnp=bbj["nsnp"] + tp["nsnp"],
    instruments="BBJ and TPMI BMI", outcome="BBJ HF; TPMI HF", definition="mixed", overlap="each component within-cohort",
    xscale="mixes BBJ-SD and TPMI-SD", yscale="log-odds", note="zero-overlap design not in the pool")
d = pool_b - EURI["BMI"]["b"]; sd_ = math.hypot(pool_se, EURI["BMI"]["se"])
add("A_univariable", "East Asian pool minus Europe primary (descriptive; no equivalence test)", d, sd_, or_=False,
    note=f"90% CI {d-1.645*sd_:+.3f} to {d+1.645*sd_:+.3f}; per SD of different SDs; similar point estimates are not equal magnitudes")
ROWS[-1]["OR_95ci"] = ""
say(f"  EAS pool {pool_b:+.3f} ({pool_se:.3f}) minus Europe: {d:+.3f}, 95% CI {d-1.96*sd_:+.3f} to {d+1.96*sd_:+.3f}; 90% CI {d-1.645*sd_:+.3f} to {d+1.645*sd_:+.3f}")
say("")
say("--- 3b. Conditional BMI -> HF | CAD, T2D (MVMR-IVW) ---")
for lab, r, outc, ov in (("Europe conditional: primary", CASC[("HF_via_CAD", "HF", "BMI")], "HERMES (Henry 2025)", "partial (UK Biobank)"),
                         ("Europe conditional: HERMES without UK Biobank", MVNO[("HERMESnoUKB", "BMI")], "HERMES noUKB", "outcome excludes UK Biobank"),
                         ("Europe conditional: FinnGen R12", MVNO[("FinnGen", "BMI")], "FinnGen R12", "none expected")):
    b, s = float(r["direct_b"]), float(r["direct_se"])
    add("A_conditional", lab, b, s, nsnp=r["nsnp"], instruments="European BMI + CAD + T2D (+ SBP, LDL in the pool)", outcome=outc,
        overlap=ov, xscale=EURX, yscale="log-odds", note=f"cond F {float(r['cond_F']):.1f}")
    say(f"  {lab:46s} {b:+.3f} ({s:.3f})  OR {math.exp(b):.2f}")
for lab, key, ins, ov, nt in (
        ("East Asia conditional G0 primary (BMI + CAD + T2D)", ("primary", "BMI"), "BBJ BMI, BBJ CAD, AGEN T2D",
         "none for BBJ exposures; AGEN T2D possible partial (G3 label)", "prespecified primary"),
        ("East Asia conditional G0 S1 (BMI + CAD, BBJ only)", ("S1_bmi_cad", "BMI"), "BBJ BMI, BBJ CAD", "none", "zero overlap guaranteed"),
        ("East Asia conditional G0 S6 (strict clump)", ("S6_strict_clump", "BMI"), "BBJ BMI, BBJ CAD, AGEN T2D", "as primary",
         "r2 < 0.001 / 10 Mb; CAD conditional F < 10"),
        ("East Asia conditional G0 S5 (European-matching pool)", ("S5_pool5", "BMI"), "BBJ BMI, CAD, SBP, LDL; AGEN T2D", "as primary",
         "prespecified comparator for the ancestry difference")):
    r = G0[key]
    b, s, lo, hi, p = (float(r[c]) for c in ("b", "se", "lo", "hi", "p"))
    add("A_conditional", lab, b, s, lo, hi, p, nsnp=r["nsnp"], instruments=ins, outcome="TPMI HF", definition="PheCode 428",
        cases=C_TPMI, overlap=ov, xscale=BBJX, yscale="log-odds",
        note=f"{nt}; BMI cond F {float(r['condF_gencov0']):.1f}; phi {float(r['phi']):.2f}")
    say(f"  {lab:52s} {b:+.3f} ({s:.3f})  OR {math.exp(b):.2f} ({math.exp(lo):.2f}-{math.exp(hi):.2f}), P {p:.2g}")
eur_c = CASC[("HF_via_CAD", "HF", "BMI")]; s5 = G0[("S5_pool5", "BMI")]
dd = float(s5["b"]) - float(eur_c["direct_b"]); sdd = math.hypot(float(s5["se"]), float(eur_c["direct_se"]))
add("A_conditional", "East Asian (S5) minus European conditional BMI coefficient (descriptive, prespecified)", dd, sdd, or_=False,
    note="no equivalence or 'similar to Europe' claim (PRESPEC)")
ROWS[-1]["OR_95ci"] = ""
say(f"  S5 minus Europe: {dd:+.3f} ({dd-1.96*sdd:+.3f} to {dd+1.96*sdd:+.3f})")
for lab, b, s in (("CAD | BMI, T2D: Europe primary", float(CASC[("HF_via_CAD", "HF", "CAD")]["direct_b"]), float(CASC[("HF_via_CAD", "HF", "CAD")]["direct_se"])),
                  ("CAD | BMI, T2D: East Asia G0 primary", float(G0[("primary", "CAD")]["b"]), float(G0[("primary", "CAD")]["se"]))):
    add("A_conditional_context", lab, b, s, yscale="log-odds per log-odds CAD liability",
        note="context for the coronary route; each per unit of its own CAD liability scale")
    say(f"  {lab:46s} {b:+.3f} ({s:.3f})")
say("")

# ---------------------------------------------------------------- 4. B: zero-overlap HF-edge contrast (POST HOC)
say("--- 4. Zero-overlap HF-edge contrast (POST HOC; HbA1c excluded; European SBP x 19.3) ---")
def eur(e):
    f = SD_SBP if e == "SBP" else 1.0
    return EURI[e]["b"] * f, EURI[e]["se"] * f
def fam_rows(ex, cal=False):
    out = []
    for e in FAM:
        if e in ex:
            continue
        X, sX = eur(e); Y, sY = XCI[e]["b"], XCI[e]["se"]
        if cal and e == "CAD":
            k, sk = kcal["b"], kcal["se"]
            Yc = Y / k; sY = abs(Yc) * math.sqrt((sY / Y) ** 2 + (sk / k) ** 2); Y = Yc
        out.append(dict(e=e, X=X, sX=sX, Y=Y, sY=sY))
    return out
def slope(rr):
    sw = sum(r["X"] ** 2 / r["sY"] ** 2 for r in rr)
    s = sum(r["X"] * r["Y"] / r["sY"] ** 2 for r in rr) / sw
    chi = sum((s * r["X"] - r["Y"]) ** 2 / ((s * r["sX"]) ** 2 + r["sY"] ** 2) for r in rr)
    return s, math.sqrt(1 / sw), chi, len(rr) - 1
XB, sXB = eur("BMI"); YB, sYB = XCI["BMI"]["b"], XCI["BMI"]["se"]
rB = YB / XB; srB = abs(rB) * math.hypot(sYB / YB, sXB / XB)
add("B_contrast", "BMI->HF zero-overlap / Europe (transfer ratio)", rB, srB, or_=False, xscale="ratio of per-SD log-odds",
    note="per BBJ-SD vs per European-SD; outcome definitions differ")
ROWS[-1]["OR_95ci"] = ""
say(f"  BMI->HF transfer ratio {rB:.3f} ({rB-1.96*srB:.3f}-{rB+1.96*srB:.3f})")
from scipy.stats import chi2 as CHI2  # noqa: E402
for lab, ex, cal in (("seven other HF edges, uncalibrated", (), False), ("CAD->HF calibrated by CAD->CAD", (), True),
                     ("six edges, CAD->HF removed", ("CAD",), False)):
    rr = fam_rows(ex, cal)
    s, ss, chi, df = slope(rr)
    z = (s * XB - YB) / math.sqrt((s * sXB) ** 2 + sYB ** 2 + (XB * ss) ** 2)
    add("B_contrast", f"joint slope: {lab}", s, ss, or_=False, nsnp=len(rr),
        note=f"family chi2 {chi:.2f} on {df} df (P {CHI2.sf(chi, df):.2f}); edges {','.join(r['e'] for r in rr)}")
    ROWS[-1]["OR_95ci"] = ""
    add("B_contrast", f"BMI departure from the slope: {lab}", z, None, or_=False, p=p2(z),
        note=f"z = (slope x EUR_BMI - XC_BMI)/SE; BMI ratio {rB:.3f} vs slope {s:.3f}")
    ROWS[-1]["OR_95ci"] = ""
    share_cad = (next((r for r in rr if r["e"] == "CAD"), None))
    info_cad = (share_cad["X"] ** 2 / share_cad["sY"] ** 2) / sum(r["X"] ** 2 / r["sY"] ** 2 for r in rr) if share_cad else 0.0
    say(f"  [{lab}] slope {s:.3f} (SE {ss:.3f}); chi2 {chi:.2f} on {df} df (P {CHI2.sf(chi, df):.2f}); CAD carries {100*info_cad:.0f}%"
        f" of the slope's information; BMI departure z {z:+.2f} (P {p2(z):.2g})")
k, sk = kcal["b"], kcal["se"]
Yc, sYc = XCI["CAD"]["b"], XCI["CAD"]["se"]; Xc, sXc = eur("CAD")
rC = Yc / (k * Xc); srC = abs(rC) * math.sqrt((sYc / Yc) ** 2 + (sk / k) ** 2 + (sXc / Xc) ** 2)
rC0 = Yc / Xc; srC0 = abs(rC0) * math.hypot(sYc / Yc, sXc / Xc)
add("B_contrast", "CAD->CAD self-calibration k (BBJ CAD instruments -> TPMI CAD)", k, sk, or_=False, nsnp=kcal["nsnp"],
    note="upper bound on outcome attenuation: also carries exposure-side winner's curse")
ROWS[-1]["OR_95ci"] = ""
for lab, r_, sr_ in (("CAD->HF zero-overlap / Europe, uncalibrated", rC0, srC0), ("CAD->HF zero-overlap / Europe, calibrated by k", rC, srC)):
    z = (rB - r_) / math.hypot(srB, sr_)
    add("B_contrast", lab, r_, sr_, or_=False, note=f"BMI vs this ratio: ratio-of-ratios z {z:+.2f} (P {p2(z):.2g})")
    ROWS[-1]["OR_95ci"] = ""
    say(f"  {lab}: {r_:.3f} ({r_-1.96*sr_:.3f}-{r_+1.96*sr_:.3f}); BMI vs it z {z:+.2f} (P {p2(z):.2g})")
say("  specificity check with TPMI's own instruments (within-TPMI / Europe, per SD):")
for e, o in (("BMI", "HF"), ("SBP", "HF"), ("BMI", "CAD"), ("BMI", "T2D")):
    f = SD_SBP if e == "SBP" else 1.0
    rt = float(TPW[(e, o)]["ivw_b"]) / (float(FLE[(e, o)]["ivw_b"]) * f)
    add("B_specificity", f"within-TPMI {e}->{o} / Europe", rt, None, or_=False,
        note="TPMI instruments; within-cohort (overlap-prone); shows the HF contrast is a BBJ-instrument phenomenon")
    ROWS[-1]["OR_95ci"] = ""
    say(f"    {e}->{o}: {rt:.2f}x")
say("  caveats: post hoc; BBJ-instrument specific; a smaller coronary share of hospital-coded Taiwanese HF, or outcome-specific")
say("  scaling, gives the same pattern with no ancestry difference in effect; these data cannot separate them.")
say("")

fields = ["block", "row", "nsnp", "b", "se", "lo95", "hi95", "OR_95ci", "p", "instruments", "outcome", "outcome_definition", "cases",
          "overlap", "exposure_scale", "outcome_scale", "design_note"]
with io.open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(ROWS)
say(f"wrote {OUT_CSV} ({len(ROWS)} rows)")
io.open(OUT_TXT, "w", encoding="utf-8").write("\n".join(LOG) + "\n")
