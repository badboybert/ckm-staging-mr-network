# -*- coding: utf-8 -*-
"""prep_fig2.py -- panel data for Figure 2 (BMI and heart failure beyond coronary disease). v4.8 A3.2, 2026-10-22.

Every plotted value of Figure 2 is READ here from the file that holds its fullest copy, asserted against the pinned CANONICAL_FACTS v48 block
(Q1, Q2, Q6) at full precision, and written to small CSVs that fig2.R reads (the Source_Data builder ships only the quoted '*.csv' names that a
renderer or a preparation script reads, so the sources named below reach Source_Data through this script and the five outputs through fig2.R).
Nothing is typed except row labels and the two words of the UK-Biobank-overlap column; no number is read from a rounded copy
(figures/data/fig2_mediation.csv holds whole-per-cent and 3-decimal copies and is not read here).

Panels and sources:
  b  total / conditional / CAD-attributed components of the BMI and T2D -> HF association (log-odds)
       total        forward_local_edges.csv (univariable IVW), asserted equal to the total of mvmr_cascade.csv
       conditional  results/v48/mvmr_robust_v48.csv, model HF_via_CAD, MVMR-IVW (the file's own normal interval; Q1 for BMI)
       attributed   a x b, a = exposure -> CAD (forward_local_edges.csv), b = CAD -> HF conditional on BMI and T2D (mvmr_robust_v48.csv); 95% interval by
                    the delta method with independent legs (the independence setting of the Monte-Carlo share in panel c)
       asserted: attributed / total x 100 equals the covariance sweep's independence row (mediation_covariance_sensitivity.csv) to 0.005
  c  CAD share of BMI's HF association: Q2 point and Monte-Carlo interval, and the envelope over the 80 BMI rows of the covariance sweep
  d  outcome sources: conditional OR (mvmr_hf_noukb.csv; Q1 for HERMES 2025) and CAD share (mediation_noukb.csv) with their UK-Biobank overlap
  e  subtype CAD shares (results/v48/subtype_cad_share.csv, the rho = 0 'primary' rows = Q6 rho_0.*; author decision 2026-10-22, one convention for every
       subtype P value), recomputed from the legs (network_hfsubtypes_allcause.csv); the Lin-Sullivan rho = 0.0523 rows (Q6 rho_0.0523.*) are asserted
       as the labelled sensitivity and are not plotted
  f  estimator agreement: MVMR-IVW, MVMR-Egger, Q-minimisation (bootstrap interval, null-SNP correlation 'est'), and conditional F
       (condF_v48.csv: gencov0 = the F as fitted; covariance 'est' = the F under the estimated null-SNP correlation, 'F under estimated sample overlap')

Emits (figures/data/): fig2_b_components.csv fig2_c_share.csv fig2_d_sources.csv fig2_e_subtype.csv fig2_f_estimators.csv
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
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = os.environ.get("CKM_FIG2_BASE", P4_BASE)
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
OUT = os.environ.get("CKM_FIG2_OUT", os.path.join(BASE, "figures", "data"))
os.makedirs(OUT, exist_ok=True)
Z = 1.959963984540054
FAIL = []


def check(ok, msg):
    if not ok:
        FAIL.append(msg)
        print("  FAIL", msg)


def interval_guard(pdf, min_extra=1.0, min_found=33):
    """A3.2f guard against the defect class 'the interval is hidden under its marker' (Figure 1c, Figure 2b). Reads the RENDERED PDF's vector layer:
    every horizontal stroked line (an interval) that carries a small filled path (a marker) centred on it must extend at least `min_extra` pt beyond the
    marker's width in total (line length >= marker width + min_extra). Returns (n_checked, failures). `min_found` is a blind-reader floor: a reader that
    finds fewer interval-and-marker pairs than the figure draws (33 in Figure 2: 28 data intervals, 2 arrowheads and 3 legend keys) is blind, and that is a failure, not a pass."""
    import fitz
    page = fitz.open(pdf)[0]
    dr = page.get_drawings()
    lines = [d for d in dr if d["type"] == "s" and len(d["items"]) == 1 and d["items"][0][0] == "l" and abs(d["rect"].y1 - d["rect"].y0) < 0.01
             and d["rect"].width > 0.5 and d["rect"].width < 400]
    marks = [d for d in dr if d["type"] in ("f", "fs") and 2.0 < d["rect"].width <= 12 and 2.0 < d["rect"].height <= 12]       # filled ('f') or filled-and-stroked ('fs') glyph paths
    n, fails = 0, []
    for m in marks:
        cx, cy = (m["rect"].x0 + m["rect"].x1) / 2, (m["rect"].y0 + m["rect"].y1) / 2
        # a triangle's bounding-box centre sits about 0.9 pt off its data point, and dodged rows are 3.2 pt apart: take the NEAREST line within 1.2 pt
        on = sorted([ln for ln in lines if abs(ln["rect"].y0 - cy) < 1.2 and ln["rect"].x0 - 0.01 <= cx <= ln["rect"].x1 + 0.01], key=lambda ln: abs(ln["rect"].y0 - cy))[:1]
        for ln in on:
            n += 1
            ext = max(m["rect"].width, m["rect"].height)         # a circle is drawn as two curves whose bounding box can under-report one side: take the larger
            slack = ln["rect"].width - ext
            if slack < min_extra:
                fails.append(f"interval of {ln['rect'].width:.1f} pt at y={cy:.0f} is under a {ext:.1f} pt marker (needs >= {min_extra:g} pt wider; slack {slack:.1f} pt)")
    if n < min_found:
        fails.append(f"blind reader: only {n} interval-and-marker pairs found in the vector layer (the figure draws {min_found})")
    return n, fails


COHORT_HEX = {"EUR": "#0072B2", "BBJ": "#009E73", "TPMI": "#D55E00"}      # fig_setup.R COHORT_COL


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _near(c, rgb, tol=0.02):
    return c is not None and all(abs(a - b) <= tol for a, b in zip(c, rgb))


def s10_guard(pdf, min_facets=3):
    """A3.6 guard for Supplementary Figure S10 (the TPMI observed line hid the null's bar at 1.0; one green carried two meanings). Reads the rendered PDF's vector layer.
    Panel b: each of the three facets (clip rectangles 44-48 pt high and > 90 pt wide) holds an observed marker (a filled path of 2-12 pt in a cohort colour) lying wholly above the
    top of every grey null bar of its facet, and no drawing in a cohort colour overlaps a grey null bar. Panel c (right of the facets' right edge): no drawing is filled or stroked in a
    cohort colour except the observed markers' hue is absent there, i.e. one hue names one cohort. Returns (n_markers, failures); too few facets or markers is a blind reader."""
    import fitz
    page = fitz.open(pdf)[0]
    dr = page.get_drawings(extended=True)
    facets = [it["scissor"] for it in dr if it["type"] == "clip" and 44 < it["scissor"].height < 48 and it["scissor"].width > 90]
    plain = [d for d in dr if d["type"] in ("f", "fs", "s")]
    coh = [_rgb(h) for h in COHORT_HEX.values()]
    is_coh = lambda c: any(_near(c, k) for k in coh)
    fails = []
    if len(facets) < min_facets:
        return 0, [f"blind reader: {len(facets)} panel-b facets found (the figure draws {min_facets})"]
    n = 0
    for f in facets:
        fr = fitz.Rect(f)
        bars = [d["rect"] for d in plain if d["type"] in ("f", "fs") and _near(d.get("fill"), (0.82, 0.82, 0.82), 0.03) and fr.contains(d["rect"]) and d["rect"].height > 0.2]
        marks = [d for d in plain if d["type"] in ("f", "fs") and is_coh(d.get("fill")) and 2.0 < d["rect"].width <= 12 and 2.0 < d["rect"].height <= 12 and fr.contains(d["rect"])]
        if len(bars) < 10:
            fails.append(f"blind reader: {len(bars)} null bars found in the facet at y = {fr.y0:.0f} pt (the histogram draws 34 bins)")
            continue
        if len(marks) != 1:
            fails.append(f"{len(marks)} observed markers found in the facet at y = {fr.y0:.0f} pt (needs exactly 1: a marker above the bars, not a line through them)")
        else:
            n += 1
            top = min(b.y0 for b in bars)
            if marks[0]["rect"].y1 > top - 1.0:
                fails.append(f"the observed marker of the facet at y = {fr.y0:.0f} pt (bottom {marks[0]['rect'].y1:.1f} pt) is not 1 pt above the tallest null bar (top {top:.1f} pt)")
        for d in plain:
            if is_coh(d.get("fill")) or is_coh(d.get("color")):
                if d in marks:
                    continue
                _w = (d.get("width") or 0) / 2 if d["type"] in ("s", "fs") else 0
                _r = fitz.Rect(d["rect"].x0 - _w, d["rect"].y0 - _w, d["rect"].x1 + _w, d["rect"].y1 + _w)      # a line's rect has no width; its stroke does
                for b in bars:
                    ov = _r & b
                    if not ov.is_empty and ov.width > 0.05 and ov.height > 0.05 and fr.intersects(_r):
                        fails.append(f"a cohort-coloured drawing ({d['rect'].width:.1f} x {d['rect'].height:.1f} pt) overlaps a null bar at x = {b.x0:.1f} pt in the facet at y = {fr.y0:.0f} pt and hides it")
                        break
    right = max(fitz.Rect(f).x1 for f in facets)
    for d in plain:
        if d["rect"].x0 > right + 20 and d["rect"].height < 200 and (is_coh(d.get("fill")) or is_coh(d.get("color"))):
            fails.append(f"a cohort hue is drawn in panel c at x = {d['rect'].x0:.0f} pt (panel c compares two cohorts and uses neutral ink)")
            break
    if n < min_facets:
        fails.append(f"blind reader: only {n} observed markers found (the figure draws {min_facets})")
    return n, sorted(set(fails))


if "--guard-s10" in sys.argv:                      # renderer hook: python prep_fig2.py --guard-s10 <SupplFig10.pdf>; exit 1 on any failure
    _n, _f = s10_guard(sys.argv[sys.argv.index("--guard-s10") + 1])
    for _m in _f:
        print("  FAIL", _m)
    print(f"S10 guard: {_n} observed markers checked, {len(_f)} failed")
    sys.exit(1 if _f else 0)


if "--guard-pdf" in sys.argv:                       # renderer hook: python prep_fig2.py --guard-pdf <Figure2.pdf>; exit 1 on any failure
    # 2026-10-23 (v4.8 A3.4): an optional "--min-found N" sets the blind-reader floor of another figure (Figure 4 draws fewer pairs than Figure 2); the default stays 33.
    _mf = int(sys.argv[sys.argv.index("--min-found") + 1]) if "--min-found" in sys.argv else 33
    _n, _f = interval_guard(sys.argv[sys.argv.index("--guard-pdf") + 1], min_found=_mf)
    for _m in _f:
        print("  FAIL", _m)
    print(f"interval guard: {_n} interval-and-marker pairs checked, {len(_f)} failed")
    sys.exit(1 if _f else 0)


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


facts = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
casc = read(os.path.join(RES, "mvmr_cascade.csv"))
fwd = read(os.path.join(RES, "forward_local_edges.csv"))
rob = read(os.path.join(V48, "mvmr_robust_v48.csv"))
robv4 = read(os.path.join(RES, "mvmr_robust.csv"))
cond = read(os.path.join(V48, "condF_v48.csv"))
sweep = read(os.path.join(RES, "mediation_covariance_sensitivity.csv"))
nouk = read(os.path.join(RES, "mediation_noukb.csv"))
hfnu = read(os.path.join(RES, "mvmr_hf_noukb.csv"))
scs = read(os.path.join(V48, "subtype_cad_share.csv"))
hsub = read(os.path.join(RES, "network_hfsubtypes_allcause.csv"))

# ---- 0. the pinned files are the files read
for q in ("Q1", "Q2"):
    for rel, pin in facts[q]["files"].items():
        if rel.startswith("figures/"):
            continue                                   # the rounded copy: recorded by the pin, deliberately not read here
        check(md5(os.path.join(BASE, *rel.split("/"))) == pin, f"{q}: {rel} md5 differs from the CANONICAL_FACTS pin")
for rel, pin in facts["Q6"]["files"].items():
    check(md5(os.path.join(BASE, *rel.split("/"))) == pin, f"Q6: {rel} md5 differs from the CANONICAL_FACTS pin")


def rob_row(model, exposure, est_prefix, pcor=None):
    rows = [r for r in rob if r["model"] == model and r["exposure"] == exposure and r["estimator"].startswith(est_prefix)
            and (pcor is None or r["pcor"] == pcor)]
    if len(rows) != 1:
        raise SystemExit(f"FAIL robust selector {model}/{exposure}/{est_prefix}/{pcor} matched {len(rows)} rows")
    return rows[0]


# ---- 1. panel b: components of the BMI and T2D -> HF association
q1 = facts["Q1"]["values"]
bmi_ivw = rob_row("HF_via_CAD", "BMI", "MVMR-IVW")
for k in ("b", "se", "lo", "hi", "p"):
    check(f(bmi_ivw[k]) == q1[k]["v"], f"Q1 {k}: file {bmi_ivw[k]} != pinned {q1[k]['v']}")
cad_ivw = rob_row("HF_via_CAD", "CAD", "MVMR-IVW")
check(f(cad_ivw["b"]) == f(one(casc, model="HF_via_CAD", exposure="CAD")["direct_b"]), "CAD conditional b: mvmr_robust_v48 != mvmr_cascade")
b_rows = []
shares = {}
for exp in ("BMI", "T2D"):
    tot = one(fwd, exposure=exp, outcome="HF")
    a = one(fwd, exposure=exp, outcome="CAD")
    cs = one(casc, model="HF_via_CAD", exposure=exp)
    check(abs(f(tot["ivw_b"]) - f(cs["total_b"])) < 1e-9, f"{exp}: total in forward_local_edges.csv != total_b of mvmr_cascade.csv")
    check(abs(f(a["ivw_b"]) - f(one(casc, model="CAD_BMI_T2D", exposure=exp)["total_b"])) < 1e-9, f"{exp}->CAD: forward_local_edges.csv != total_b of mvmr_cascade.csv")
    cd = rob_row("HF_via_CAD", exp, "MVMR-IVW")
    check(abs(f(cd["b"]) - f(cs["direct_b"])) < 1e-12, f"{exp}: conditional b of mvmr_robust_v48.csv != mvmr_cascade.csv")
    tb, tse = f(tot["ivw_b"]), f(tot["ivw_se"])
    ab, ase = f(a["ivw_b"]), f(a["ivw_se"])
    cb, cse = f(cad_ivw["b"]), f(cad_ivw["se"])
    pb = ab * cb
    pse = math.sqrt((ab * cse) ** 2 + (cb * ase) ** 2)
    shares[exp] = 100 * pb / tb
    for comp, b, lo, hi, how in (
            ("Total", tb, tb - Z * tse, tb + Z * tse, "univariable IVW, forward_local_edges.csv"),
            ("Conditional", f(cd["b"]), f(cd["lo"]), f(cd["hi"]), "MVMR-IVW (BMI, T2D and CAD jointly), mvmr_robust_v48.csv"),
            ("Attributed to CAD", pb, pb - Z * pse, pb + Z * pse, "a x b (exposure->CAD x CAD->HF conditional), delta-method interval, independent legs")):
        b_rows.append(dict(exposure=exp, component=comp, b=repr(b), lo=repr(lo), hi=repr(hi), odds_ratio=repr(math.exp(b)), or_lo=repr(math.exp(lo)),
                           or_hi=repr(math.exp(hi)), how=how))
ind = {e: one(sweep, exposure=e, rho_ab="0.0", rho_total_direct="0.0", rho_a_total="0.0") for e in ("BMI", "T2D")}
for e in ("BMI", "T2D"):
    check(abs(shares[e] - f(ind[e]["pm_product_point"])) < 0.005, f"{e}: attributed/total {shares[e]:.4f}% != sweep independence row {ind[e]['pm_product_point']}")

# ---- 2. panel c: Q2, the Monte-Carlo interval, and the covariance envelope
q2 = facts["Q2"]["values"]
for k, col in (("point", "pm_product_point"), ("lo95", "pm_product_lo"), ("hi95", "pm_product_hi")):
    check(f(ind["BMI"][col]) == q2[k]["v"], f"Q2 {k}: sweep {ind['BMI'][col]} != pinned {q2[k]['v']}")
bmi_sw = [r for r in sweep if r["exposure"] == "BMI"]
t2d_sw = [r for r in sweep if r["exposure"] == "T2D"]
check(len(bmi_sw) == 80 and len(t2d_sw) == 80, f"sweep rows: BMI {len(bmi_sw)}, T2D {len(t2d_sw)} (expected 80 and 80)")
strong = [r for r in t2d_sw if r["rho_a_total"] == "0.9"]
check(len(strong) > 0, "no T2D rows at rho_a_total = 0.9")
c_row = dict(point=q2["point"]["v"], lo=q2["lo95"]["v"], hi=q2["hi95"]["v"], env_lo=min(f(r["pm_product_lo"]) for r in bmi_sw),
             env_hi=max(f(r["pm_product_hi"]) for r in bmi_sw), t2d_ind_lo=f(ind["T2D"]["pm_product_lo"]), t2d_ind_hi=f(ind["T2D"]["pm_product_hi"]),
             t2d_strong_lo=min(f(r["pm_product_lo"]) for r in strong), t2d_strong_hi=max(f(r["pm_product_hi"]) for r in strong))
check(c_row["env_lo"] < c_row["lo"] and c_row["env_hi"] > c_row["hi"], "the covariance envelope does not contain the independence interval")
check(c_row["t2d_ind_lo"] < 100 < c_row["t2d_ind_hi"] and c_row["t2d_strong_lo"] < 100 < c_row["t2d_strong_hi"], "a T2D interval no longer spans 100%")

# ---- 3. panel d: outcome sources
d_rows = [dict(source="HERMES 2025", label="HERMES 2025 (primary)", ukb_overlap="yes", nsnp=int(f(bmi_ivw["nsnp"])), b=repr(q1["b"]["v"]), lo=repr(q1["lo"]["v"]),
               hi=repr(q1["hi"]["v"]), share=repr(q2["point"]["v"]), share_lo=repr(q2["lo95"]["v"]), share_hi=repr(q2["hi95"]["v"]))]
for key, fit, src, lab, ov in (("HERMESnoUKB", "HERMESnoUKB", "HERMESnoUKB", "HERMES 2020, no UK Biobank", "no"),
                               ("FinnGen", "FinnGen", "FinnGen", "FinnGen R12", "no")):
    m = one([r for r in hfnu if r["exposure"] == "BMI"], fit=fit)
    s = one([r for r in nouk if r["exposure"] == "BMI"], source=src, spec="primary")
    check(int(f(m["nsnp"])) == int(f(s["nsnp"])), f"{key}: nsnp differs between mvmr_hf_noukb.csv and mediation_noukb.csv")
    check(abs(f(m["direct_b"]) - f(s["direct_b"])) < 5e-5, f"{key}: direct_b differs between mvmr_hf_noukb.csv and mediation_noukb.csv")
    b, se = f(m["direct_b"]), f(m["direct_se"])
    d_rows.append(dict(source=key, label=lab, ukb_overlap=ov, nsnp=int(f(m["nsnp"])), b=repr(b), lo=repr(b - Z * se), hi=repr(b + Z * se),
                       share=s["pm_product"], share_lo=s["pm_product_lo"], share_hi=s["pm_product_hi"]))
sp = one([r for r in nouk if r["exposure"] == "BMI"], source="Primary", spec="primary")
check(f(sp["pm_product"]) == q2["point"]["v"] and f(sp["pm_product_lo"]) == q2["lo95"]["v"] and f(sp["pm_product_hi"]) == q2["hi95"]["v"],
      "mediation_noukb.csv Primary row != Q2")
check(int(f(sp["nsnp"])) == int(f(bmi_ivw["nsnp"])), "Primary nsnp differs")

# ---- 4. panel e: subtype shares (Q6, rho = 0 primary by the author decision of 2026-10-22), recomputed from the legs
q6 = facts["Q6"]["values"]


def scs_row(quantity, subtype, rho="0.0000"):
    rows = [r for r in scs if r["section"] == "primary" and r["quantity"] == quantity and r["subtype"] == subtype and r["rho"] == rho]
    if len(rows) != 1:
        raise SystemExit(f"FAIL subtype selector {quantity}/{subtype}/{rho} matched {len(rows)} rows")
    return rows[0]


a_bmi = f(one(fwd, exposure="BMI", outcome="CAD")["ivw_b"])
e_rows = []
for s in ("HFpEF", "HFrEF"):
    r = scs_row("share_pct", s)
    for k, col in (("point", "point"), ("lo95", "lo95"), ("hi95", "hi95")):
        check(f(r[col]) == q6[f"rho_0.{s}.{k}"]["v"], f"Q6 {s} {k}: file {r[col]} != pinned {q6[f'rho_0.{s}.{k}']['v']}")
        ls_ = scs_row("share_pct", s, rho="0.0523")                    # the labelled sensitivity row: asserted, not plotted
        check(f(ls_[col]) == q6[f"rho_0.0523.{s}.{k}"]["v"], f"Q6 sensitivity {s} {k}: file {ls_[col]} != pinned {q6[f'rho_0.0523.{s}.{k}']['v']}")
    bleg = f(one(hsub, exposure="CAD", outcome=s)["ivw_b"])
    cleg = f(one(hsub, exposure="BMI", outcome=s)["ivw_b"])
    check(abs(100 * a_bmi * bleg / cleg - f(r["point"])) < 5e-5, f"{s}: share recomputed from the legs {100 * a_bmi * bleg / cleg:.5f} != file {r['point']}")
    eas = one([x for x in scs if x["section"] == "ancestry"], subtype=s)
    check(eas["quantity"] == "eas_share_pct", f"{s}: ancestry row is {eas['quantity']}")
    e_rows.append(dict(row=s, kind="share", point=r["point"], lo=r["lo95"], hi=r["hi95"], p="", eas_share_pct=eas["point"]))
d_ = scs_row("share_diff_pp_HFrEF_minus_HFpEF", "both")
for k, col in (("point", "point"), ("lo95", "lo95"), ("hi95", "hi95"), ("p", "p")):
    check(f(d_[col]) == q6[f"rho_0.diff.{k}"]["v"], f"Q6 diff {k}: file {d_[col]} != pinned {q6[f'rho_0.diff.{k}']['v']}")
# the P printed is the exact normal tail of the file's z (the file's p has three digits), as CANONICAL_FACTS derives it
p_exact = math.erfc(abs(f(d_["z"])) / math.sqrt(2))
check(abs(p_exact - facts["Q6"]["derived"]["rho_0.diff.p_from_z"]["v"]) < 1e-15, "diff P from z != CANONICAL_FACTS derived value")
# the labelled sensitivity (Lin-Sullivan rho = 0.0523): same point, and a smaller P (a positive rho shrinks the variance of a difference)
d_ls = scs_row("share_diff_pp_HFrEF_minus_HFpEF", "both", rho="0.0523")
for k, col in (("point", "point"), ("lo95", "lo95"), ("hi95", "hi95"), ("p", "p")):
    check(f(d_ls[col]) == q6[f"rho_0.0523.diff.{k}"]["v"], f"Q6 sensitivity diff {k}: file {d_ls[col]} != pinned {q6[f'rho_0.0523.diff.{k}']['v']}")
p_ls_exact = math.erfc(abs(f(d_ls["z"])) / math.sqrt(2))
check(abs(p_ls_exact - facts["Q6"]["derived"]["rho_0.0523.diff.p_from_z"]["v"]) < 1e-15, "sensitivity diff P from z != CANONICAL_FACTS derived value")
check(p_ls_exact < p_exact and f(d_ls["point"]) == f(d_["point"]), "the rho = 0 P is not the larger one (it is the conservative convention)")
e_rows.append(dict(row="difference", kind="difference", point=d_["point"], lo=d_["lo95"], hi=d_["hi95"], p=repr(p_exact), eas_share_pct=""))

# ---- 5. panel f: estimator agreement and conditional F
EDGES = [("BMI\u2192HF", "HF_via_CAD", "BMI"), ("T2D\u2192HF", "HF_via_CAD", "T2D"), ("CAD\u2192HF", "HF_via_CAD", "CAD"),
         ("BMI\u2192CAD", "CAD_full", "BMI"), ("LDL\u2192Stroke", "Stroke_full", "LDL")]
f_rows = []
agree = []
for lab, model, exp in EDGES:
    ivw = rob_row(model, exp, "MVMR-IVW")
    egg = rob_row(model, exp, "MVMR-Egger (oriented")
    qm = rob_row(model, exp, "Q-minimisation", pcor="est")
    old = one(robv4, model=model, exposure=exp)
    check(abs(f(old["ivw_b"]) - f(ivw["b"])) < 1e-9 and abs(f(old["egger_b"]) - f(egg["b"])) < 1e-9,
          f"{lab}: IVW / Egger of the shipped mvmr_robust.csv != mvmr_robust_v48.csv (only the Q-minimisation intervals were corrected)")
    cf = [r for r in cond if r["model"] == model and r["exposure"] == exp]
    check(len(cf) == 7, f"{lab}: condF_v48.csv has {len(cf)} covariance settings, expected 7")
    fit = one(cf, covariance="gencov0")
    fest = one(cf, covariance="est")                           # F under the estimated null-SNP correlation (Q-minimisation's correlation)
    check(abs(f(fit["cond_F"]) - f(one(casc, model=model, exposure=exp)["cond_F"])) < 1e-9, f"{lab}: F as fitted != mvmr_cascade.csv cond_F")
    check(f(qm["lo"]) < f(qm["b"]) < f(qm["hi"]) and "bootstrap" in qm["ci"], f"{lab}: the Q-minimisation 'est' row has no bootstrap interval ({qm['ci']})")
    for est, r in (("MVMR-IVW", ivw), ("MVMR-Egger", egg), ("Q-minimisation", qm)):
        f_rows.append(dict(edge=lab, model=model, exposure=exp, estimator=est, b=r["b"], lo=r["lo"], hi=r["hi"], ci=r["ci"], cond_F_fitted=fit["cond_F"],
                           cond_F_est=fest["cond_F"]))
    agree.append((lab, ivw, egg, qm))
for lab, ivw, egg, qm in agree:
    sg = {math.copysign(1, f(x["b"])) for x in (ivw, egg, qm)}
    ex = {(f(x["lo"]) > 0) or (f(x["hi"]) < 0) for x in (ivw, egg, qm)}
    check(len(sg) == 1 and len(ex) == 1, f"{lab}: the three estimators disagree in sign or in whether the interval excludes zero")
allmin = min(f(r["cond_F"]) for r in cond)
check(allmin > 10, f"a conditional F is {allmin}, not above 10")
# A3.2f: the two plotted columns are F as fitted (gencov0) and F under the estimated correlation ('est'); the legend says both exceed 12 throughout
check(all(f(r["cond_F_fitted"]) > 12 and f(r["cond_F_est"]) > 12 for r in f_rows), "a plotted conditional F is not above 12 (the legend and Methods say so)")
check(min(f(r["cond_F_est"]) for r in f_rows) == min(f(r["cond_F"]) for r in cond if r["covariance"] == "est"),
      "the lowest plotted 'est' F is not the lowest 'est' F over all 12 cascade exposures (the Methods sentence says the minimum was 13.2)")
check(abs(allmin - f(one([r for r in cond if r["model"] == "HF_via_CAD" and r["exposure"] == "CAD"], covariance="cs-0.3")["cond_F"])) < 1e-12, "the global lowest F is not CAD->HF at cs-0.3")


# ---- 6. the between-subtype tests that Supplementary Methods 2 quotes (the sentence about the T2D contrast at rho = 0.052) and that Supplementary Table S17 shows:
# read here so the file stays in Source_Data (Figure 2's old direction-only panel was its only reader) and so the SM2 sentence is checked against it.
het = read(os.path.join(RES, "hf_subtype_heterogeneity.csv"))
check(len(het) == 8, f"hf_subtype_heterogeneity.csv has {len(het)} exposures, expected 8 (the within-family Bonferroni 0.05/8 = 0.00625 of SM2)")
t2d = one(het, exposure="T2D")
p_ls, p_0 = f(t2d["p_rho_0.05"]), f(t2d["p_rho_0.00"])        # the column labelled 0.05 was computed at the Lin-Sullivan 0.0523 (spec note, deviation D1)
check(p_ls < 0.05 / 8 < p_0, f"T2D between-subtype P at rho 0.052 {p_ls} and at rho 0 {p_0} no longer straddle 0.00625 (SM2 says so)")
check(round(p_ls, 4) == 0.0060, f"T2D P at rho 0.052 prints as {p_ls:.4f}, SM2 says 0.0060")
for e in ("BMI", "CAD"):                                       # the known answers the subtype script recomputed (context rows)
    ctx = [r for r in scs if r["section"] == "context" and r["analysis"].startswith(e + "->subtype")]
    check(len(ctx) == 1, f"{e}: context row not found in subtype_cad_share.csv")
    if ctx:
        lab = ctx[0]["note"]
        shown = f(lab.split("P at Lin-Sullivan rho")[1].split(";")[0]) if "P at Lin-Sullivan rho" in lab else float("nan")
        check(abs(shown - f(one(het, exposure=e)["p_rho_0.05"])) / shown < 5e-3, f"{e}: shipped heterogeneity P {one(het, exposure=e)['p_rho_0.05']} != the subtype script's recomputation {shown}")


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


write("fig2_b_components.csv", b_rows)
write("fig2_c_share.csv", [{k: repr(v) for k, v in c_row.items()}])
write("fig2_d_sources.csv", d_rows)
write("fig2_e_subtype.csv", e_rows)
write("fig2_f_estimators.csv", f_rows)
if FAIL:
    print(f"prep_fig2: {len(FAIL)} FAILED")
    sys.exit(1)
print(f"prep_fig2: OK ({len(b_rows)} + 1 + {len(d_rows)} + {len(e_rows)} + {len(f_rows)} rows written to {OUT})")
