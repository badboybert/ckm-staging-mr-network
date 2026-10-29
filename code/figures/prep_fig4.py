# -*- coding: utf-8 -*-
"""prep_fig4.py -- panel data for Figure 4 (BMI and heart failure in East Asian populations). v4.8 A3.4, 2026-10-23.

Every plotted value of Figure 4 is READ here from the file that holds its fullest copy and asserted against the pinned CANONICAL_FACTS v48 block
(Q1, Q3, Q4, Q5, Q8, Q9) at full precision; the small CSVs it writes are what fig4.R reads (the Source_Data builder ships only the quoted '*.csv' names
that a renderer or a preparation script reads, so the sources named below reach Source_Data through this script and the outputs through fig4.R).
Nothing is typed here except row labels and words; no number is read from a rounded copy.

Panels and sources:
  a  conditional BMI -> HF odds ratios, one row per adjustment set, with its sources
       East Asian   Q3 (prespecified primary: BBJ BMI + BBJ CAD + AGEN T2D -> TPMI HF), Q4 (BBJ only, zero overlap: BMI + CAD), Q5 (KoGES BMI + CAD + T2D, own scale)
       European     Q1 (CAD + T2D, HERMES 2025)
       comparators  figures/data/fig4_comparators.csv (Lumbers 2020 preprint, Shah 2020, Mordi 2021: strings exactly as printed in the papers; grey block)
       each Q-value is re-read from its CSV (results/v48/mvmr_eas_hf.csv, mvmr_koges_hf.csv, mvmr_robust_v48.csv) and exp(b), exp(lo), exp(hi) must equal the pinned derived value
  b  univariable BMI -> HF in three East Asian designs (results/v48/eas_hf_table.csv, asserted equal to network_eas_edges.csv, network_tpmi_full.csv and
       network_crosscohort_bbj_tpmi.csv at full precision); Li 2024 and Wu 2025 (fig4_comparators.csv, direction only: their BMI unit is not stated);
       the zero-overlap HF-edge contrast (eas_hf_table.csv block B_contrast): BMI -> HF ratio to Europe, the joint slope of the seven other HF edges, and
       CAD -> HF calibrated by CAD -> CAD; the two P values are recomputed from the file's own z and the file's ratio-of-ratios (design_note)
  c  SBP -> CKD per SD: zero-overlap BBJ -> TPMI (Q8), Zheng 2022's Biobank Japan arm and Clarke 2023 (results/v48/renal_prior_comparison_v48.csv), Europe on
       the per-19.3-mmHg scale (results/network_ckd.csv x SD_SBP read from scripts/14_standardise.py; asserted equal to the 'C' row of r1_eur_recon), and
       Zheng's instruments re-derived on that scale (Q9 row B)
  d  dependence-robust portability (figures/data/fig4_portability.csv, fig4_portability_meta.csv, results/h3_portability.txt: all three must agree)
  s10  the numbers Supplementary Figure S10's legend quotes (staging concordance, degree-preserving P, the Biobank Japan within-cohort scaling slope, K and
       dispersion) are asserted against their sources; suppfig10.R reads the same files

Emits (figures/data/): fig4_a_conditional.csv fig4_b_univariable.csv fig4_b_contrast.csv fig4_c_sbp_ckd.csv fig4_d_portability.csv
Exit 1 and a named FAIL line for any disagreement.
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

import csv
import hashlib
import io
import json
import math
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = os.environ.get("CKM_FIG4_BASE", P4_BASE)
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
D = os.path.join(BASE, "figures", "data")
OUT = os.environ.get("CKM_FIG4_OUT", D)
os.makedirs(OUT, exist_ok=True)
Z = 1.959963984540054
FAIL = []


def check(ok, msg):
    if not ok:
        FAIL.append(msg)
        print("  FAIL", msg)


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def one(rows, **sel):
    hit = [r for r in rows if all(r[k] == v for k, v in sel.items())]
    if len(hit) != 1:
        raise SystemExit(f"FAIL selector {sel} matched {len(hit)} rows")
    return hit[0]


def f(x):
    return float(x)


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


facts = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
for q in ("Q1", "Q3", "Q4", "Q5", "Q8", "Q9"):                       # the pinned files are the files read
    for rel, pin in facts[q]["files"].items():
        if rel.startswith("figures/"):
            continue                                                 # a rounded copy: recorded by the pin, deliberately not read here
        check(md5(os.path.join(BASE, *rel.split("/"))) == pin, f"{q}: {rel} md5 differs from the CANONICAL_FACTS pin")


def derived(q, key):
    return facts[q]["derived"][key]["v"]


def own_row(q, rows, **sel):
    """A conditional BMI estimate: the CSV row, asserted against the pinned derived OR, interval and file values."""
    r = one(rows, **sel)
    b, lo, hi = f(r["b"]), f(r["lo"]), f(r["hi"])
    v = facts[q]["values"]
    check(close(b, v["b"]["v"], 1e-12) and close(lo, v["lo"]["v"], 1e-12) and close(hi, v["hi"]["v"], 1e-12), f"{q}: b/lo/hi of the file differ from the pinned values")
    check(close(math.exp(b), derived(q, "or")) and close(math.exp(lo), derived(q, "or_lo")) and close(math.exp(hi), derived(q, "or_hi")),
          f"{q}: exp(b), exp(lo), exp(hi) differ from the pinned derived OR and interval")
    return r, b, lo, hi


def fmt2(x):
    return f"{x:.2f}"


def or_txt(b, lo, hi):
    return f"{fmt2(math.exp(b))} ({fmt2(math.exp(lo))}\u2013{fmt2(math.exp(hi))})"


# ============================================================ panel a: conditional estimates
eas = read(os.path.join(V48, "mvmr_eas_hf.csv"))
kog = read(os.path.join(V48, "mvmr_koges_hf.csv"))
rob = read(os.path.join(V48, "mvmr_robust_v48.csv"))
tab = read(os.path.join(V48, "eas_hf_table.csv"))
comp = read(os.path.join(D, "fig4_comparators.csv"))

r3, b3, lo3, hi3 = own_row("Q3", eas, model="primary", estimator="MVMR-IVW", exposure="BMI")
r4, b4, lo4, hi4 = own_row("Q4", eas, model="S1_bmi_cad", estimator="MVMR-IVW", exposure="BMI")
r5, b5, lo5, hi5 = own_row("Q5", kog, model="K_primary", estimator="MVMR-IVW", exposure="KBMI")
r1, b1, lo1, hi1 = own_row("Q1", rob, model="HF_via_CAD", estimator="MVMR-IVW", exposure="BMI")
# the adjustment set of a row is the model's own exposure list minus the BMI term, so the printed set cannot disagree with the model that was fitted
adj = lambda r, bmi: " + ".join(x for x in r["exposures"].split("+") if x != bmi)
check(adj(r3, "BMI") == "CAD + T2D" and adj(r4, "BMI") == "CAD" and adj(r5, "KBMI") == "CAD + T2D", "the models' exposure lists do not give the adjustment sets the panel prints (CAD + T2D / CAD / CAD + T2D)")
# European model: the exposure list of the pool lives in eas_hf_table.csv's 'instruments' text and in the model name; the adjustment is CAD + T2D (HF_via_CAD = BMI, T2D, CAD)
te = one(tab, block="A_conditional", row="Europe conditional: primary")
check("European BMI + CAD + T2D" in te["instruments"] and "HERMES" in te["outcome"], "eas_hf_table.csv no longer describes the European model as BMI + CAD + T2D against HERMES")
check(close(f(te["b"]), b1, 1e-6), "eas_hf_table.csv European conditional b != mvmr_robust_v48.csv")
tp = one(tab, block="A_conditional", row="East Asia conditional G0 primary (BMI + CAD + T2D)")
ts1 = one(tab, block="A_conditional", row="East Asia conditional G0 S1 (BMI + CAD, BBJ only)")
check(close(f(tp["b"]), b3, 1e-6) and close(f(ts1["b"]), b4, 1e-6), "eas_hf_table.csv East Asian conditional b != mvmr_eas_hf.csv")
check("BBJ BMI, BBJ CAD, AGEN T2D" in tp["instruments"] and "TPMI HF" == tp["outcome"], "the primary row's instruments/outcome text changed")
check("BBJ BMI, BBJ CAD" == ts1["instruments"] and ts1["overlap"] == "none", "the zero-overlap row's instruments/overlap text changed")

rows_a = []


def a_row(block, key, l1, l2, cohort, b, lo, hi, kind="own", txt=None):
    rows_a.append(dict(block=block, key=key, label1=l1, label2=l2, cohort=cohort, b=repr(b), lo=repr(lo), hi=repr(hi),
                       or_=repr(math.exp(b)), or_lo=repr(math.exp(lo)), or_hi=repr(math.exp(hi)), kind=kind, or_txt=txt or or_txt(b, lo, hi)))


a_row("East Asian", "EAS_primary", "Primary", f"{adj(r3, 'BMI')} \u00b7 BBJ BMI, BBJ CAD, AGEN T2D \u2192 TPMI HF", "BBJ", b3, lo3, hi3)
a_row("East Asian", "EAS_zero", "Zero overlap, CAD only", f"{adj(r4, 'BMI')} \u00b7 BBJ BMI, BBJ CAD \u2192 TPMI HF (no shared participants)", "BBJ", b4, lo4, hi4)
a_row("East Asian", "KoGES", "KoGES BMI, own scale (magnitude not compared)", f"{adj(r5, 'KBMI')} \u00b7 KoGES BMI, BBJ CAD, AGEN T2D \u2192 TPMI HF", "KoGES", b5, lo5, hi5)
a_row("European", "EUR", "Europe, this study", "CAD + T2D \u00b7 European BMI, CAD, T2D \u2192 HERMES 2025 HF", "EUR", b1, lo1, hi1)

CMP = {"Lumbers": ("Lumbers 2020 (preprint)", "CAD only \u00b7 multivariable MR; UK Biobank + GIANT BMI \u2192 HERMES HF", ["CAD"]),
       "Shah": ("Shah 2020", "CAD only \u00b7 mtCOJO-conditioned HF; Locke 2015 BMI \u2192 HERMES HF", ["CAD"]),
       "Mordi": ("Mordi 2021", "T2D + CHD + SBP + LDL-C \u00b7 MR; Locke 2015 BMI \u2192 HERMES HF", ["T2D", "CHD", "SBP", "LDL"])}
for key, (l1, l2, must) in CMP.items():
    c = [r for r in comp if r["study"].startswith(key)]
    check(len(c) == 1, f"fig4_comparators.csv: {key} matched {len(c)} rows")
    c = c[0]
    check(all(m in c["adjustment"] for m in must), f"fig4_comparators.csv: the adjustment text of {key} lacks {must}")
    check("European" in c["ancestry"] or "Predominantly European" in c["ancestry"], f"fig4_comparators.csv: {key} is not European")
    v, lo, hi = f(c["value"]), f(c["lower"]), f(c["upper"])
    a_row("Earlier European estimates", key, l1, l2, "comparator", math.log(v), math.log(lo), math.log(hi), kind="comparator",
          txt=f"{c['value']} ({c['lower']}\u2013{c['upper']})")        # printed exactly as the paper prints it (Shah's cell is '1.5')

# ============================================================ panel b: univariable estimates and the zero-overlap HF-edge contrast
eed = read(os.path.join(RES, "network_eas_edges.csv"))
tpm = read(os.path.join(RES, "network_tpmi_full.csv"))
xcr = read(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv"))
b_rows = []
for lab, tabrow, src, cohort in (("BBJ \u2192 BBJ", "East Asia: BBJ -> BBJ", eed, "BBJ"),
                                 ("TPMI \u2192 TPMI", "East Asia: TPMI -> TPMI", tpm, "TPMI"),
                                 ("BBJ \u2192 TPMI, zero overlap", "East Asia: BBJ -> TPMI (zero overlap)", xcr, "BBJ\u2192TPMI")):
    t = one(tab, block="A_univariable", row=tabrow)
    s = one(src, exposure="BMI", outcome="HF")
    b, se = f(s["ivw_b"]), f(s["ivw_se"])
    check(close(b, f(t["b"]), 1e-6) and close(se, f(t["se"]), 1e-5), f"{tabrow}: eas_hf_table.csv b/se != the network file's full-precision IVW row")
    lo, hi = b - Z * se, b + Z * se
    check(abs(lo - f(t["lo95"])) < 1e-5 and abs(hi - f(t["hi95"])) < 1e-5, f"{tabrow}: b +/- 1.96 se != the table's interval")
    b_rows.append(dict(kind="per_sd", row=lab, cohort=cohort, b=repr(b), se=repr(se), lo=repr(lo), hi=repr(hi), or_=repr(math.exp(b)), or_lo=repr(math.exp(lo)),
                       or_hi=repr(math.exp(hi)), or_txt=or_txt(b, lo, hi), note=t["design_note"], unit="per SD of the cohort's own BMI scale"))
# A3.4f: the labels say what the source states: Li names no dataset (Table 1 lists 'NA'); Wu's outcome is Biobank Japan (its BMI instruments are a Taiwanese GWAS)
for key, lab in (("Li", "Li 2024 (datasets not named)"), ("Wu", "Wu 2025 (BBJ outcome)")):
    c = [r for r in comp if r["study"].startswith(key)]
    check(len(c) == 1, f"fig4_comparators.csv: {key} matched {len(c)} rows")
    c = c[0]
    check(("not named" in c["ancestry"]) if key == "Li" else ("Biobank Japan" in c["outcome"]), f"fig4_comparators.csv: {key}'s label no longer matches what the file says about its datasets")
    check(c["exposure_unit"].startswith("NOT STATED"), f"fig4_comparators.csv: {key}'s BMI unit is stated now; it was drawn as direction only")
    check(f(c["lower"]) > 1, f"fig4_comparators.csv: {key}'s interval no longer excludes 1")
    b_rows.append(dict(kind="direction_only", row=lab, cohort="prior", b="", se="", lo="", hi="", or_="", or_lo="", or_hi="",
                       or_txt=f"{c['value']} ({c['lower']}\u2013{c['upper']})", note="BMI unit not stated: direction only", unit="not stated"))

# contrast rows (block B_contrast of eas_hf_table.csv)
cb = one(tab, block="B_contrast", row="BMI->HF zero-overlap / Europe (transfer ratio)")
cj = one(tab, block="B_contrast", row="joint slope: seven other HF edges, uncalibrated")
cz = one(tab, block="B_contrast", row="BMI departure from the slope: seven other HF edges, uncalibrated")
cc = one(tab, block="B_contrast", row="CAD->HF zero-overlap / Europe, calibrated by k")
check(cj["nsnp"] == "7" and all(e in cj["design_note"] for e in ("CAD", "HDL", "LDL", "SBP", "T2D", "TC", "TG")), "the joint slope is no longer the seven other HF edges (CAD, HDL, LDL, SBP, T2D, TC, TG)")
z_dep = f(cz["b"])
p_dep = math.erfc(abs(z_dep) / math.sqrt(2))                     # two-sided normal P of the file's own z (the file's p has three digits)
check(abs(p_dep - f(cz["p"])) < 5e-7, f"BMI departure from the seven-edge slope: P from z ({p_dep:.4g}) != the file's p {cz['p']}")
sb, sc_ = f(cb["se"]), f(cc["se"])
z_cal = (f(cb["b"]) - f(cc["b"])) / math.hypot(sb, sc_)
p_cal = math.erfc(abs(z_cal) / math.sqrt(2))
cc_note = [r for r in tab if r["block"] == "B_contrast" and "BMI vs this ratio" in r["design_note"] and "calibrated by k" in r["row"]]
check(len(cc_note) == 1, "the calibrated CAD->HF row no longer carries the ratio-of-ratios note")
mm = re.search(r"ratio-of-ratios z ([+-][0-9.]+) \(P ([0-9.]+)\)", cc_note[0]["design_note"])
check(bool(mm) and abs(z_cal - f(mm.group(1))) < 0.006 and f"{p_cal:.2f}" == mm.group(2), f"BMI vs CAD->HF calibrated ratio: recomputed z {z_cal:.3f}, P {p_cal:.3f} != the file's note {mm.group(0) if mm else None}")
# the ratio rows also exist for the transfer ratio's BMI row: z of BMI against the seven-edge slope recomputed from the file's own numbers
z_chk = (f(cj["b"]) - f(cb["b"])) / math.hypot(f(cj["se"]), f(cb["se"]))
check(abs(abs(z_chk) - abs(z_dep)) < 0.2, f"z of BMI against the slope recomputed from the ratio and the slope ({z_chk:.2f}) is far from the file's {z_dep:.2f}")
contrast = [dict(row="BMI \u2192 HF, zero-overlap BBJ \u2192 TPMI / Europe", b=cb["b"], lo=cb["lo95"], hi=cb["hi95"], se=cb["se"], p="", kind="bmi"),
            dict(row="Seven other HF edges, joint slope", b=cj["b"], lo=cj["lo95"], hi=cj["hi95"], se=cj["se"], p=repr(p_dep), kind="slope"),
            dict(row="CAD \u2192 HF, calibrated by CAD \u2192 CAD", b=cc["b"], lo=cc["lo95"], hi=cc["hi95"], se=cc["se"], p=repr(p_cal), kind="cad")]
check(f(cb["lo95"]) < f(cb["b"]) < f(cb["hi95"]) and f(cj["lo95"]) < f(cj["b"]) < f(cj["hi95"]) and f(cc["lo95"]) < f(cc["b"]) < f(cc["hi95"]), "a contrast interval does not contain its point")
check(f(cb["b"]) > f(cj["hi95"]), "the BMI ratio no longer exceeds the upper limit of the seven-edge slope (the legend says it exceeded the slope)")

# ============================================================ panel c: SBP -> CKD per SD
ren = read(os.path.join(V48, "renal_prior_comparison_v48.csv"))
ckd = read(os.path.join(RES, "network_ckd.csv"))
sd_txt = re.search(r"^SD_SBP\s*=\s*([\d.]+)", io.open(os.path.join(BASE, "scripts", "14_standardise.py"), encoding="utf-8").read(), flags=re.M)
SD = f(sd_txt.group(1))
sc = one(ckd, exposure="SBP", outcome="CKD")
eb, ese = f(sc["ivw_b"]) * SD, f(sc["ivw_se"]) * SD
crecon = [r for r in ren if r["key"] == "r1_eur_recon" and r["comparison"].startswith("C: our SNPs, Evangelou betas per 19.3 mmHg (= ours)") and "removed" not in r["comparison"]]
check(len(crecon) == 1 and abs(f(crecon[0]["b"]) - eb) < 5e-7 and abs(f(crecon[0]["se"]) - ese) < 5e-7, "our European SBP -> CKD x SD_SBP != the 'C' row of r1_eur_recon in renal_prior_comparison_v48.csv")
q8 = facts["Q8"]["values"]
z0 = one(ren, kind="estimate", key="ours_EAS_ZERO")
check(abs(f(z0["b"]) - math.log(derived("Q8", "or"))) < 1e-6 and abs(f(z0["b"]) - f(one(xcr, exposure="SBP", outcome="CKD")["ivw_b"])) < 1e-6, "Q8: the zero-overlap SBP -> CKD estimate differs between the comparison file and network_crosscohort_bbj_tpmi.csv")
xz = one(xcr, exposure="SBP", outcome="CKD")
bz, sez = f(xz["ivw_b"]), f(xz["ivw_se"])
check(close(bz, q8["ivw_b"]["v"], 1e-12) and close(sez, q8["ivw_se"]["v"], 1e-12), "Q8: ivw_b/ivw_se of the zero-overlap file differ from the pin")
check(close(math.exp(bz), derived("Q8", "or")) and close(math.exp(bz - Z * sez), derived("Q8", "or_lo")) and close(math.exp(bz + Z * sez), derived("Q8", "or_hi")), "Q8: exp(b), exp(b -/+ 1.96 se) differ from the pinned derived OR and interval")
zh = one(ren, kind="estimate", key="zheng_S10A")
ck = one(ren, kind="estimate", key="clarke_2023")
mm = re.search(r"SD ([0-9.]+) mmHg", ck["units"])
check(bool(mm), "the Clarke row no longer states its SD in mmHg")
SD_CKB = mm.group(1) if mm else "?"
# A3.4f: the Clarke row is OUR rescaling of the published per-10-mmHg hazard ratio; the file says so and the row is marked 'rescaled' because of it
ck10 = one(ren, kind="estimate", key="clarke_2023_per10")
check("conversion post hoc" in ck["units"] and "per 10 mmHg" in ck10["units"], "the Clarke rows no longer say that the per-SD value is a post hoc conversion of the per-10-mmHg hazard ratio")
check(bool(mm) and abs(f(ck["b"]) - f(ck10["b"]) * f(SD_CKB) / 10) < 1e-5 and abs(f(ck["se"]) - f(ck10["se"]) * f(SD_CKB) / 10) < 1e-5, "Clarke: the per-SD estimate is not the per-10-mmHg estimate x SD / 10")
check("Takeuchi" in zh["units"] and "per SD" in zh["units"], "the Zheng S10A row's unit text changed")
q9 = facts["Q9"]["values"]
zb, zbse = q9["B_Zheng_SNPs_Evangelou_betas.b"]["v"], q9["B_Zheng_SNPs_Evangelou_betas.se"]["v"]
check(close(math.exp(zb), derived("Q9", "B_Zheng_SNPs_Evangelou_betas.or")) and close(math.exp(zb - Z * zbse), derived("Q9", "B_Zheng_SNPs_Evangelou_betas.or_lo"))
      and close(math.exp(zb + Z * zbse), derived("Q9", "B_Zheng_SNPs_Evangelou_betas.or_hi")), "Q9 row B: exp(b), exp(b -/+ 1.96 se) differ from the pinned derived OR and interval")
rb = [r for r in ren if r["key"] == "r1_eur_recon" and r["comparison"] == "B: Zheng SNPs, Evangelou betas per 19.3 mmHg"]
check(len(rb) == 1 and abs(f(rb[0]["b"]) - zb) < 5e-7, "Q9 row B differs from the r1_eur_recon 'B' row")
c_rows = []


def c_row(block, key, label, unit, b, se, tag):
    lo, hi = b - Z * se, b + Z * se
    c_rows.append(dict(block=block, key=key, label=label, unit=unit, b=repr(b), se=repr(se), lo=repr(lo), hi=repr(hi), or_=repr(math.exp(b)), or_lo=repr(math.exp(lo)),
                       or_hi=repr(math.exp(hi)), or_txt=or_txt(b, lo, hi), measure=tag))


c_row("East Asian", "EAS_zero", "Zero overlap, BBJ \u2192 TPMI", "per SD (BBJ)", bz, sez, "OR")
c_row("East Asian", "Zheng_BBJ", "Zheng 2022, Biobank Japan", "per SD (BBJ)", f(zh["b"]), f(zh["se"]), "OR")
c_row("East Asian", "Clarke_CKB", "Clarke 2023 (China Kadoorie)", f"per {SD_CKB} mmHg, rescaled", f(ck["b"]), f(ck["se"]), "HR")
c_row("European", "EUR_ours", "Europe, this study (CKDGen)", f"per {sd_txt.group(1)} mmHg", eb, ese, "OR")
c_row("European", "EUR_Zheng_B", "Zheng's instruments, re-derived", f"per {sd_txt.group(1)} mmHg", zb, zbse, "OR")

# ============================================================ panel d: dependence-robust portability
po = read(os.path.join(D, "fig4_portability.csv"))
mt = {r["stat"]: r["value"] for r in read(os.path.join(D, "fig4_portability_meta.csv"))}
h3 = io.open(os.path.join(RES, "h3_portability.txt"), encoding="utf-8").read()
sg = [r for r in po if r["stat"] == "Sign concordance"]
nb = one(sg, block="Node-level")
eb_ = one(sg, block="Edge-level")
m1 = re.search(r"\[EUR-Bonferroni-significant subset\] n=(\d+)\s+sign concordance = ([0-9.]+) \((\d+)/(\d+)\)", h3)
m2 = re.search(r"sign concordance : edge-block \[([0-9.]+), ([0-9.]+)\]\s+node-block \[([0-9.]+), ([0-9.]+)\]", h3)
m3 = re.search(r"sign-flip permutation P \(observed [0-9.]+ vs random-sign\) = ([0-9.]+)", h3)
check(bool(m1 and m2 and m3), "results/h3_portability.txt no longer has the lines the portability panel is read against")
if m1 and m2 and m3:
    k, n = int(m1.group(3)), int(m1.group(4))
    check(int(mt["k_concordant"]) == k and int(mt["n_tested"]) == n and int(mt["n_eur_sig"]) == int(m1.group(1)), "fig4_portability_meta.csv k / n differ from h3_portability.txt")
    check(abs(f(nb["estimate"]) - k / n) < 5e-4 and abs(f(m1.group(2)) - k / n) < 5e-4, "the sign concordance is not k / n")
    check(abs(f(nb["lo"]) - f(m2.group(3))) < 1e-9 and abs(f(nb["hi"]) - f(m2.group(4))) < 1e-9 and abs(f(eb_["lo"]) - f(m2.group(1))) < 1e-9 and abs(f(eb_["hi"]) - f(m2.group(2))) < 1e-9,
          "the plotted node / edge intervals differ from h3_portability.txt")
    check(abs(f(mt["perm_p"]) - f(m3.group(1))) < 1e-12 and f"{f(mt['perm_p']):.1e}" == "4.4e-03", "the sign-flip P differs between the meta file and h3_portability.txt, or no longer prints as 4.4 x 10^-3 at two significant figures")
    check(f(nb["lo"]) < 0.5 < f(nb["hi"]) and f(eb_["lo"]) > 0.5, "the node interval no longer includes 0.5 and the edge interval no longer excludes it (the legend says so)")
d_rows = [dict(block=r["block"], estimate=r["estimate"], lo=r["lo"], hi=r["hi"], verdict=("includes chance" if r["block"] == "Node-level" else "excludes chance"))
          for r in sg]
d_meta = [dict(stat=k, value=v) for k, v in mt.items()]

# ============================================================ s10: the numbers Supplementary Figure S10's legend quotes
stat = {r["metric"]: r["value"] for r in read(os.path.join(D, "fig1_staging_stat.csv"))}
obs6 = read(os.path.join(BASE, "figures", "suppfig_data", "suppfig6_observed.csv"))
eur6 = one(obs6, cohort="EUR")
check(abs(f(stat["observed_concordance"]) - f(eur6["concordance"])) < 1e-4 and abs(f(stat["perm_p"]) - f(eur6["perm_p"])) < 1e-9, "S10a: fig1_staging_stat.csv and suppfig6_observed.csv disagree on the European staging statistic")
check(f"{f(stat['observed_concordance']):.3f}" == "0.926" and f"{f(stat['perm_p']):.1e}" == "1.0e-03", "S10a: the European concordance / label-permutation P no longer print as 0.926 and 1.0 x 10^-3 (the legend quotes them)")
dn = one(read(os.path.join(V48, "staging_degree_null.csv")), spec="S01")
check(f"{f(dn['deg_P']):.2f}" == "0.27", "S10a: the degree-preserving P of the primary mapping no longer prints as 0.27")
gs = json.load(open(os.path.join(V48, "interaction_global_scale_v48.json"), encoding="utf-8"))["current"]
gcsv = read(os.path.join(V48, "interaction_global_scale_v48.csv"))
check(len({r["global_slope"] for r in gcsv}) == 1 and abs(f(gcsv[0]["global_slope"]) - gs["slope"]) < 1e-5 and len(gcsv) == gs["K"] == int(gcsv[0]["family_size"]), "S10c: the v48 CSV and JSON disagree on the slope or K")
check(f"{gs['slope']:.3f}" == "0.435" and gs["K"] == 67 and f"{gs['phi']:.1f}" == "5.7" and gcsv[0]["family"] == "Biobank Japan within-cohort family", "S10c: slope / K / dispersion / family label differ from what the legend quotes (0.435, 67, 5.7, 'Biobank Japan within-cohort family')")


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


write("fig4_a_conditional.csv", rows_a)
write("fig4_b_univariable.csv", b_rows)
write("fig4_b_contrast.csv", contrast)
write("fig4_c_sbp_ckd.csv", c_rows)
write("fig4_d_portability.csv", d_rows)
if FAIL:
    print(f"prep_fig4: {len(FAIL)} FAILED")
    sys.exit(1)
print(f"prep_fig4: OK ({len(rows_a)} + {len(b_rows)} + {len(contrast)} + {len(c_rows)} + {len(d_rows)} rows written to {OUT})")
