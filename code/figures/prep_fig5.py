# -*- coding: utf-8 -*-
"""Build the source data for Supplementary Figure S6 (main Figure 5 until 2026-07-25) from
results/, so the panels stop carrying literals.

It was the one figure with no read calls at all: all five panels were inline numbers.
The values were correct, but nothing in the submission package backed them and nothing stopped them
drifting from the analysis. This script derives each panel from the committed analysis outputs,
ASSERTS the derived value matches what the figure has been drawing, and writes one tidy CSV.

Output: figures/suppfig_data/fig5_source.csv  (panel, row, label, group, b, se, p, source_file)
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
from statistics import NormalDist


def se_from_p(b, p):
    """The SE implied by an estimate and its two-sided P: se = |b| / z(1 - p/2).

    Round 8 (N1), corrected in 8b: koges_triangulation.csv carries no wm_se column, and the SE
    used here is the one the reported P implies. results/h4_leandiabetes.txt DOES report a
    bootstrap weighted-median SE for the population DM->BMI arm (0.0153 against the 0.0160 implied
    here); the implied SE is used so that each interval is consistent with the P shipped beside it
    in the same row, and the two agree to within 5%, and this script
    used to draw them with a hand-typed se = 0.015 (and a hand-typed b for the TWB row). A literal in
    a SHIPPED source-data file is a value no script derives, so the CI could not be checked against
    anything. The reported weighted-median P is in results/, so the interval it implies is derivable.
    """
    z = NormalDist().inv_cdf(1 - float(p) / 2)
    if z <= 0:
        raise SystemExit("FIG5 PREP: non-positive z from p=%r" % (p,))
    return abs(float(b)) / z

BASE = P4_BASE
RES = os.path.join(BASE, "results")
OUT = os.path.join(BASE, "figures", "suppfig_data")

# Taiwan Biobank population comparator (2026-09-28): read from scripts/lib_package.py, the one switch
# the step-31 summary and the deposit and package builders also read. When False, the
# KoGES-DM->TWB-Waist row is neither parsed from results/triangulation_summary.txt nor written to panel b
# of fig5_source.csv, so Supplementary Figure S6b draws seven rows instead of eight. When True, the row
# is restored exactly as before (step 31 then writes it to triangulation_summary.txt).
sys.path.insert(0, os.path.join(BASE, "scripts"))
from lib_package import INCLUDE_TWB

rows = []
def add(panel, row, label, group, b, se, p, src):
    rows.append(dict(panel=panel, row=row, label=label, group=group,
                     b=b, se=se, p=("" if p is None else p), source_file=src))

def check(name, got, want, tol):
    if want is not None and abs(float(got) - want) > tol:
        raise SystemExit(f"FIG5 PREP: {name} derived {got} but the figure draws {want}")

# ---------- 5a: SBP/BMI -> CKD across every kidney outcome the study has (results/renal_contrast.csv)
# Round-7 C003/C039/C121: this panel used to read results/zheng_ckd.txt - a fixed-effect Python IVW,
# while the rest of the paper is TwoSampleMR random-effects - and plotted a per-mmHg European estimate
# next to a per-SD East Asian one under identical row labels, so the "null" East Asian point sat seven
# times further from zero than the "significant" European one. 76_renal_contrast.py now supplies both
# ancestries on the primary estimator and on the common per-SD scale, with all three East Asian
# outcomes rather than only the 2,117-case one.
COHORT_LAB = {"EUR": "Europeans (CKDGen)", "EAS_BBJ": "East Asians (Biobank Japan)",
              "EAS_TPMI": "East Asians (TPMI)", "EAS_ZERO": "East Asians (zero-overlap)"}
with io.open(os.path.join(RES, "renal_contrast.csv"), encoding="utf-8") as fh:
    _rc = list(csv.DictReader(fh))
if len(_rc) != 8:
    raise SystemExit(f"FIG5 PREP: renal_contrast.csv has {len(_rc)} rows, expected 8 (2 exposures x 4 sources)")
for r in _rc:
    add("a", f"{r['exposure']} → CKD {r['source']}", f"{r['exposure']} → CKD", COHORT_LAB[r["source"]],
        r["b_perSD"], r["se_perSD"], r["p"], r["source_file"])
# the one conversion this panel depends on must be visible in the source data, not implicit
_eur_sbp = [r for r in _rc if r["exposure"] == "SBP" and r["source"] == "EUR"][0]
if abs(float(_eur_sbp["b_perSD"]) / float(_eur_sbp["b_native"]) - 19.3) > 0.05:
    raise SystemExit("FIG5 PREP: the European SBP row is not on the declared per-SD scale")

# ---------- 5b + 5d: the ->BMI triangulation and the meta knife-edge ----------
def rd(fn):
    with io.open(os.path.join(RES, fn), encoding="utf-8") as f:
        return list(csv.DictReader(f))

def edge(rowset, exp, out):
    for r in rowset:
        if r.get("exposure") == exp and r.get("outcome") == out:
            return r
    return None

bbj = edge(rd("network_eas_edges.csv"), "T2D", "BMI")
tpmi = edge(rd("network_tpmi_full.csv"), "T2D", "BMI")
mfix = edge(rd("network_eas_meta_fixed.csv"), "T2D", "BMI")
mran = edge(rd("network_eas_meta_random.csv"), "T2D", "BMI")
kog = rd("koges_triangulation.csv")

def kv(exp, out):
    for r in kog:
        if r["exposure"] == exp and r["outcome"] == out:
            return r
    return None

k_bmi = kv("KoGES_DM", "KoGES_BMI")
k_wst = kv("KoGES_DM", "KoGES_WAIST")

check("5b BBJ T2D->BMI", bbj["ivw_b"], -0.098, 5e-3)
check("5b TPMI T2D->BMI", tpmi["ivw_b"], -0.046, 5e-3)
check("5b meta fixed", mfix["ivw_b"], -0.069, 5e-3)
check("5b meta random", mran["ivw_b"], -0.071, 5e-3)
check("5b KoGES DM->BMI IVW", k_bmi["ivw_b"], -0.043, 5e-3)
check("5b KoGES DM->BMI WM", k_bmi["wm_b"], -0.090, 5e-3)

H, P = "Hospital biobank", "Population cohort"
# 2026-09-28: one space after "BBJ" (the label had two, which printed as a wider gap than in the TPMI row).
add("b", "BBJ T2D→BMI (IVW)", "BBJ T2D→BMI (IVW)", H, bbj["ivw_b"], bbj["ivw_se"], bbj["ivw_p"],
    "results/network_eas_edges.csv")
add("b", "TPMI T2D→BMI (IVW)", "TPMI T2D→BMI (IVW)", H, tpmi["ivw_b"], tpmi["ivw_se"], tpmi["ivw_p"],
    "results/network_tpmi_full.csv")
add("b", "BBJ+TPMI meta (fixed)", "BBJ+TPMI meta (fixed)", H, mfix["ivw_b"], mfix["ivw_se"], mfix["ivw_p"],
    "results/network_eas_meta_fixed.csv")
add("b", "BBJ+TPMI meta (random)", "BBJ+TPMI meta (random)", H, mran["ivw_b"], mran["ivw_se"], mran["ivw_p"],
    "results/network_eas_meta_random.csv")
add("b", "KoGES DM→BMI (IVW)", "KoGES DM→BMI (IVW)", P, k_bmi["ivw_b"], k_bmi["ivw_se"], k_bmi["ivw_p"],
    "results/koges_triangulation.csv")
# The weighted-median arms have no SE column in the triangulation table. Their intervals are DERIVED
# from the estimate and its reported P (see se_from_p) instead of being typed. These intervals are
# the ones the reported weighted-median P implies; they do NOT absorb the Q = 264 overdispersion that
# results/triangulation_summary.txt records, which is why the IVW-random arm is the honest primary
# and why the S6 legend says so.
add("b", "KoGES DM→BMI (WM)", "KoGES DM→BMI (WM)", P, k_bmi["wm_b"], se_from_p(k_bmi["wm_b"], k_bmi["wm_p"]),
    k_bmi["wm_p"], "results/koges_triangulation.csv (wm_b, wm_p; SE implied by wm_p)")
add("b", "KoGES DM→Waist (WM)", "KoGES DM→Waist (WM)", P, k_wst["wm_b"], se_from_p(k_wst["wm_b"], k_wst["wm_p"]),
    k_wst["wm_p"], "results/koges_triangulation.csv (wm_b, wm_p; SE implied by wm_p)")
# The TWB two-sample arm lives only in the triangulation summary; b and P are PARSED from its row.
# Written only when INCLUDE_TWB is True (read from lib_package at the top).
if INCLUDE_TWB:
    _twb = re.search(r"^KoGES-DM->TWB-Waist\s+2smpl\s+DM->Waist\s+(\d+)\s+\S+\s+\S+\s+([-+]?[\d.]+)\s+(\S+)",
                     io.open(os.path.join(RES, "triangulation_summary.txt"), encoding="utf-8").read(), flags=re.M)
    if not _twb:
        raise SystemExit("FIG5 PREP: could not parse the KoGES-DM->TWB-Waist row of triangulation_summary.txt")
    _twb_b, _twb_p = float(_twb.group(2)), float(_twb.group(3))
    add("b", "KoGES-DM→TWB-Waist (WM)", "KoGES-DM→TWB-Waist (WM)", P, _twb_b, se_from_p(_twb_b, _twb_p), _twb_p,
        "results/triangulation_summary.txt (KoGES-DM->TWB-Waist row; wm_b, wm_p; SE implied by wm_p)")

add("d", "Fixed-effect IVW", "Fixed-effect IVW", "survives", mfix["ivw_b"], mfix["ivw_se"], mfix["ivw_p"],
    "results/network_eas_meta_fixed.csv")
add("d", "Random-effect IVW", "Random-effect IVW", "fails", mran["ivw_b"], mran["ivw_se"], mran["ivw_p"],
    "results/network_eas_meta_random.csv")
# Hartung-Knapp is the conservative RE inference for k=2 (reviewer M6 / round-2 #13): its wide t-based
# CI, not the fixed/random z-CI, is the honest headline. Parse b and the 95% CI from the analysis
# output and carry an EFFECTIVE se that reproduces that CI under the panel's b +/- 1.96*se drawing,
# so the figure shows the real HK interval without hand-typing it.
_h4 = io.open(os.path.join(RES, "h4_leandiabetes.txt"), encoding="utf-8").read()
_hk = re.search(r"HK\s*:\s*b=([+-]?[\d.]+)\s+95% CI \[([+-]?[\d.]+),\s*([+-]?[\d.]+)\]\s+p=([\d.]+)", _h4)
if not _hk:
    raise SystemExit("FIG5 PREP: could not parse the Hartung-Knapp line from h4_leandiabetes.txt")
_hk_b, _hk_lo, _hk_hi, _hk_p = (float(_hk.group(1)), float(_hk.group(2)),
                                float(_hk.group(3)), float(_hk.group(4)))
_hk_se = (_hk_hi - _hk_lo) / (2 * 1.96)          # effective se: b +/- 1.96*se reproduces the HK CI
check("5d HK b", _hk_b, -0.071, 5e-3)
# 2026-09-28: this se is NOT the Hartung-Knapp standard error. The HK interval uses a t quantile on k - 1 = 1 df
# (12.71), so the HK SE is the half-width / 12.71 (~0.026), and b / se in this row does not reproduce its P. The
# source_file text states what the column holds, so the row cannot be read as a z-test. Both facts are asserted.
if abs((_hk_lo + _hk_hi) / 2 - _hk_b) > 5e-4:
    raise SystemExit("FIG5 PREP: the Hartung-Knapp CI is not centred on its b, so b +/- 1.96*se would not draw it")
_t975_1df = math.tan(math.pi * (0.975 - 0.5))      # t(0.975, df = 1): the Cauchy quantile, 12.706
_hk_p_t1 = 1 - (2 / math.pi) * math.atan(abs(_hk_b) / ((_hk_hi - _hk_lo) / 2 / _t975_1df))
if abs(_hk_p_t1 - _hk_p) > 5e-4:
    raise SystemExit(f"FIG5 PREP: the HK P {_hk_p} is not the two-sided t(1 df) P {_hk_p_t1:.4f} its CI implies")
add("d", "Hartung–Knapp (conservative)", "Hartung–Knapp (conservative)", "fails",
    _hk_b, _hk_se, _hk_p,
    "results/h4_leandiabetes.txt (Hartung-Knapp b, 95% CI and p; se column = 95% CI half-width / 1.96, so the "
    "plotted interval equals the Hartung-Knapp CI; HK P from a t distribution on 1 df)")

# ---------- 5c: per-SNP structure of KoGES DM->BMI ----------
# Per-SNP Wald ratios and their first-order SEs are READ from results/koges_dm_bmi_persnp_wald.csv
# (2026-09-28); they used to be typed here from a printed run. Only the nearest-gene labels are
# annotation. The file carries them at 3 dp, and each must EQUAL the 3-dp value in DRAWN_3DP below;
# every value the triangulation summary states is asserted too.
GENE = {"rs11658063": "HNF1B", "rs35612982": "CDKAL1", "rs11187138": "HHEX", "rs60808706": "KCNQ1",
        "rs10811662": "CDKN2A/B", "rs11558471": "SLC30A8", "rs2233580": "PAX4",
        "rs2074356": "12q24/ALDH2", "rs6567160": "MC4R"}
DRAWN_3DP = {"rs11658063": (-0.147, 0.038), "rs35612982": (-0.124, 0.018), "rs11187138": (-0.124, 0.032),
             "rs60808706": (-0.100, 0.025), "rs10811662": (-0.073, 0.023), "rs11558471": (-0.069, 0.033),
             "rs2233580": (0.007, 0.022), "rs2074356": (0.272, 0.041), "rs6567160": (0.493, 0.043)}
persnp = rd("koges_dm_bmi_persnp_wald.csv")
if sorted(r["SNP"] for r in persnp) != sorted(GENE):
    raise SystemExit(f"FIG5 PREP: koges_dm_bmi_persnp_wald.csv SNPs {sorted(r['SNP'] for r in persnp)} "
                     f"are not the nine labelled instruments")
for r in persnp:
    _wb, _ws = DRAWN_3DP[r["SNP"]]
    if float(r["wald"]) != _wb or float(r["wald_se"]) != _ws:
        raise SystemExit(f"FIG5 PREP: 5c {r['SNP']} wald {r['wald']} / se {r['wald_se']} is not the "
                         f"drawn {_wb} / {_ws}")
tri = io.open(os.path.join(RES, "triangulation_summary.txt"), encoding="utf-8").read()
for rs, gene in GENE.items():
    if rs not in tri:
        raise SystemExit(f"FIG5 PREP: {rs} ({gene}) is not named in triangulation_summary.txt")
_pax4 = next(float(r["wald"]) for r in persnp if r["SNP"] == "rs2233580")
if "PAX4 rs2233580 (%+.3f)" % _pax4 not in tri:
    raise SystemExit("FIG5 PREP: the PAX4 near-null value is not as stated in the summary")
BETA, ADI = "β-cell / insulin-secretion", "adiposity"
for r in persnp:
    rs, gene = r["SNP"], GENE[r["SNP"]]
    add("c", rs, f"{gene} ({rs})", ADI if gene in ("12q24/ALDH2", "MC4R") else BETA, r["wald"], r["wald_se"], None,
        "results/koges_dm_bmi_persnp_wald.csv (wald, wald_se)")

# ---------- 5e: both-significant sign divergences ----------
want_e = {"BMI->HbA1c": (0.23, -0.23), "HbA1c->HF": (0.05, -0.18), "TG->LDL": (0.28, -0.11),
          "HbA1c->TG": (0.07, -0.09), "T2D->HDL": (-0.07, 0.03)}
comp = rd("eur_vs_eas_comparison.csv")
for e, (we, wa) in want_e.items():
    r = next((x for x in comp if x["edge"] == e), None)
    if r is None:
        raise SystemExit(f"FIG5 PREP: {e} missing from eur_vs_eas_comparison.csv")
    # The figure drew these at 2 dp, so allow one rounding step (TG→LDL EAS is -0.115 in source and
    # was drawn as -0.11). The assertion is here to catch a TRANSCRIPTION error, not to police a
    # rounding convention — from now on the panel plots the exact derived value.
    for side, got, want in (("EUR", r["EUR_b"], we), ("EAS", r["EAS_b"], wa)):
        if abs(float(got) - want) > 6e-3:
            raise SystemExit(f"FIG5 PREP: 5e {e} {side} derived {got} but the figure draws {want}")
    lab = e.replace("->", "→")
    add("e", lab, lab, "EUR", r["EUR_b"], "", r["EUR_p"], "results/eur_vs_eas_comparison.csv")
    add("e", lab, lab, "EAS", r["EAS_b"], "", r["EAS_p"], "results/eur_vs_eas_comparison.csv")

os.makedirs(OUT, exist_ok=True)
path = os.path.join(OUT, "fig5_source.csv")
with io.open(path, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["panel", "row", "label", "group", "b", "se", "p", "source_file"])
    w.writeheader()
    w.writerows(rows)
print(f"wrote {os.path.relpath(path, BASE)} with {len(rows)} rows "
      f"({sorted(set(r['panel'] for r in rows))})")
print("all derived values reproduce the values Supplementary Figure S6 draws")
