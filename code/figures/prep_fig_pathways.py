# -*- coding: utf-8 -*-
"""prep_fig_pathways.py -- panel data for main Figure 5 (pathway shares of BMI's genetic association with heart failure). 2026-12-23.

Generator-to-output mapping (recorded explicitly; NOT the fig<N>.R -> Figure<N> convention):
    prep_fig_pathways.py -> figures/data/fig_pathways.tsv
    fig_pathways.R       -> figures/Figure5.pdf, figures/Figure5.png      (fig5.R / prep_fig5.py are a different figure: Supplementary Figure S6)

Every plotted or printed number is READ here at full precision from the file that holds it and written with repr(); fig_pathways.R reads only the TSV
and rounds at print. Sources:
  results/v48/mech1221/A_EAS_shares_sanderson.csv   variant == "primary" only; label_sanderson and F_min_sanderson (Sanderson formula, DEVIATIONS Block E)
  results/v48/mech1221/A_EUR_shares.csv             variant == "primary" (panel a), "primary" and "neale" JOINT rows (panel b); label and F_min_sanderson
  results/v48/mech1221/A_EAS_fit.csv                number of variants of the East Asian model (nsnp)
  results/v48/mech1221/A_EAS_gates.md               the East Asian SBP own-instrument count behind "not modelled" (pinned fallback, DEVIATIONS B1)
  results/mediation_covariance_sensitivity.csv      the shipped three-exposure CAD share (Figure 2c): independence row and the 80-row BMI envelope,
                                                    asserted equal to manifest/CANONICAL_FACTS.json v48 Q2 and to figures/data/fig2_c_share.csv
  results/forward_local_edges.csv, results/v48/mvmr_robust_v48.csv, results/v48/condF_v48.csv
                                                    the shipped row's a and b legs and conditional F, so its status is derived by the same gate
Exit 1 with a named FAIL line for any disagreement.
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
import io
import json
import math
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = P4_BASE
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
MECH = os.path.join(V48, "mech1221")
OUT = os.path.join(BASE, "figures", "data", "fig_pathways.tsv")
FAIL = []
Z = 1.959963984540054


def check(ok, msg):
    if not ok:
        FAIL.append(msg)
        print("  FAIL", msg)


def interval_guard(pdf, n_expected=11, min_extra=1.0):
    """Renderer hook: python prep_fig_pathways.py --guard-pdf Figure5.pdf. Every drawn marker must sit on an envelope line at least `min_extra` pt wider
    than the marker, OR the row must be explicitly marked: an envelope line drawn AFTER the marker (painted over it). Fewer markers than the figure
    draws (4 East Asian + 5 European in panel a, 2 in panel b = 11) is a blind reader, which fails."""
    import fitz
    dr = fitz.open(pdf)[0].get_drawings()
    lines = [(i, d) for i, d in enumerate(dr) if d["type"] == "s" and len(d["items"]) == 1 and d["items"][0][0] == "l"
             and abs(d["rect"].y1 - d["rect"].y0) < 0.01 and 0.5 < d["rect"].width < 400]
    marks = [(i, d) for i, d in enumerate(dr) if d["type"] in ("f", "fs") and 2.0 < d["rect"].width <= 12 and 2.0 < d["rect"].height <= 12]
    out, fails = [], []
    for i, m in marks:
        cx, cy = (m["rect"].x0 + m["rect"].x1) / 2, (m["rect"].y0 + m["rect"].y1) / 2
        on = [(j, ln) for j, ln in lines if abs(ln["rect"].y0 - cy) < 1.2 and ln["rect"].x0 - 0.01 <= cx <= ln["rect"].x1 + 0.01]
        if not on:
            fails.append(f"marker at y={cy:.1f} pt has no interval line"); continue
        w, ext = max(ln["rect"].width for _, ln in on), max(m["rect"].width, m["rect"].height)
        over = any(j > i for j, _ in on)
        out.append((round(cy, 1), round(w, 2), round(ext, 2), "wider" if w - ext >= min_extra else ("over marker" if over else "HIDDEN")))
        if w - ext < min_extra and not over:
            fails.append(f"interval {w:.2f} pt under a {ext:.2f} pt marker at y={cy:.1f} and not drawn over it")
    if len(marks) != n_expected:
        fails.append(f"found {len(marks)} markers, the figure draws {n_expected} (blind or flooded reader)")
    return out, fails


if "--set-author" in sys.argv:   # PDF metadata post-step (save_fig writes no Author); the PNG pixels do not change
    import fitz
    _p = sys.argv[sys.argv.index("--set-author") + 1]
    _d = fitz.open(_p); _m = _d.metadata; _m.update(author="Bertrand Chin-Ming Tan", creator="Bertrand Chin-Ming Tan")
    _d.set_metadata(_m); _d.saveIncr(); _d.close()
    assert fitz.open(_p).metadata["author"] == "Bertrand Chin-Ming Tan"
    print("author set:", _p); sys.exit(0)


if "--guard-pdf" in sys.argv:
    _o, _f = interval_guard(sys.argv[sys.argv.index("--guard-pdf") + 1])
    for _r in _o:
        print("  ", _r)
    for _m in _f:
        print("  FAIL", _m)
    print(f"interval guard: {len(_o)} markers checked, {len(_f)} failed")
    sys.exit(1 if _f else 0)


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def one(rows, **sel):
    hit = [r for r in rows if all(r[k] == v for k, v in sel.items())]
    if len(hit) != 1:
        raise SystemExit(f"FAIL selector {sel} matched {len(hit)} rows")
    return hit[0]


f = float
eas = read(os.path.join(MECH, "A_EAS_shares_sanderson.csv"))
eur = read(os.path.join(MECH, "A_EUR_shares.csv"))

# ---- 0. the variant sets are the ones the design was made for
check({r["variant"] for r in eas} == {"primary", "AF Steiger-filtered", "primary, shipped total T (+0.487)"}, f"EAS variants: {sorted({r['variant'] for r in eas})}")
check({r["variant"] for r in eur} == {"primary", "r2_0.001", "primary_noUKB", "primary_FinnGen", "neale", "neale_noUKB", "neale_FinnGen",
                                      "primary, shipped European T (+0.525)"}, f"EUR variants: {sorted({r['variant'] for r in eur})}")
MED = ["AF", "CAD", "T2D", "eGFR"]
ep = [r for r in eas if r["variant"] == "primary"]
up = [r for r in eur if r["variant"] == "primary"]
check(sorted(r["mediator"] for r in ep) == sorted(MED + ["JOINT (1 - d/T)", "SUM of shares"]), "EAS primary mediator rows")
check(sorted(r["mediator"] for r in up) == sorted(MED + ["SBP", "JOINT (1 - d/T)", "SUM of shares"]), "EUR primary mediator rows")
check(not any(r["mediator"] == "SBP" for r in eas), "an East Asian SBP row exists: the text-only 'not modelled' row would be wrong")

# expected labels (exact strings)
EXP_EAS = {"AF": "interpretable", "CAD": "interpretable", "T2D": "not estimable", "eGFR": "not estimable"}
EXP_EUR = {"AF": "not estimable (weak conditional instruments)", "CAD": "not estimable (weak conditional instruments)",
           "T2D": "not estimable (weak conditional instruments)", "eGFR": "not estimable",
           "SBP": "not interpretable: BMI-adjusted SBP GWAS (collider)"}
for m, lab in EXP_EAS.items():
    check(one(ep, mediator=m)["label_sanderson"] == lab, f"EAS {m} label_sanderson = {one(ep, mediator=m)['label_sanderson']!r}")
for m, lab in EXP_EUR.items():
    check(one(up, mediator=m)["label"] == lab, f"EUR {m} label = {one(up, mediator=m)['label']!r}")


def status(r, lab):
    """Re-derive the short status from the gate columns (F_min_sanderson >= 10; the a and b CIs exclude zero) and assert it matches the file's label."""
    F = f(r["F_min_sanderson"])
    ci0 = (f(r["a_lo"]) <= 0 <= f(r["a_hi"])) or (f(r["b_lo"]) <= 0 <= f(r["b_hi"]))
    if lab.startswith("not interpretable: BMI-adjusted"):
        return "Omitted (BMI-adjusted SBP)"   # IR1 C22
    if lab == "not estimable (weak conditional instruments)":
        check(F < 10, f"{r['mediator']}: weak label but F {F}")
        return "weak instruments"
    if lab == "not estimable":
        check(F >= 10 and ci0, f"{r['mediator']}: 'not estimable' but F {F} >= 10 is {F >= 10} and an a/b CI includes 0 is {ci0}")
        return "path CI includes 0"
    if lab == "interpretable":
        check(F >= 10 and not ci0, f"{r['mediator']}: 'interpretable' but F {F}, a/b CI includes 0 {ci0}")
        return "interpretable"
    raise SystemExit(f"FAIL unknown label {lab!r}")


def nest(key, lo_e, lo_z, hi_z, hi_e, pt):
    check(lo_e <= lo_z <= pt <= hi_z <= hi_e, f"{key}: envelope does not contain the zero-correlation interval and the point")


rows = []


def add(**kw):
    base = dict(panel="", block="", key="", label="", glyph="", point="", lo_zero="", hi_zero="", lo_env="", hi_env="", F="", filled="", status="", dagger="False", n_variants="", source="")
    base.update(kw)
    rows.append(base)


# ---- 1. counts for the block headers
efit = [r for r in read(os.path.join(MECH, "A_EAS_fit.csv")) if r["variant"] == "primary"]
n_eas = {r["nsnp"] for r in efit if r["estimator"] == "MVMR-IVW"}      # the model's variants; T and a use the BMI own instruments
n_T = {r["nsnp"] for r in efit if r["exposure"].startswith("T: ")}
check(len(n_T) == 1, f"EAS T nsnp not unique: {n_T}")
n_T = int(n_T.pop())
check(len(n_eas) == 1, f"EAS primary fit nsnp not unique: {n_eas}")
n_eas = int(n_eas.pop())
n_eur = {r["L"] for r in up if r["L"]}
check(len(n_eur) == 1, f"EUR primary L not unique: {n_eur}")
n_eur = int(float(n_eur.pop()))
gm = re.findall(r"SBP fails G1 \((\d+) own < (\d+)\)", open(os.path.join(MECH, "A_EAS_gates.md"), encoding="utf-8").read())
check(len(set(gm)) == 1, f"EAS SBP fallback line found {len(set(gm))} distinct times")
sbp_own, g1_min = (int(x) for x in gm[0])
check(sbp_own < g1_min, "EAS SBP own count is not below the G1 minimum")

LAB = {"AF": "Genetic liability to AF", "CAD": "CAD", "T2D": "T2D liability", "eGFR": "Kidney function (eGFR)", "SBP": "SBP"}

# ---- 2. panel a, East Asian block
add(panel="a", block="EAS", key="hdr_EAS", label="East Asian: outcome TPMI heart failure", glyph="header", source=f"A_EAS_fit.csv MVMR-IVW nsnp; T over {n_T} BMI instruments")
for m in MED:
    r = one(ep, mediator=m)
    st = status(r, r["label_sanderson"])
    if m == "CAD":   # IR1 C22: interpretable only under the formula chosen after the results were seen -> open square, 'Borderline F†'
        check(st == "interpretable" and f(r["F_min"]) < 10 <= f(r["F_min_sanderson"]), "EAS CAD is no longer borderline (Q/L below 10, Sanderson at least 10)")
        st = "Borderline F\u2020"
    v = [f(r[c]) for c in ("share_lo_env", "share_lo_zero", "share_hi_zero", "share_hi_env", "share_pct")]
    nest("EAS " + m, *v)
    add(panel="a", block="EAS", key="EAS_" + m, label=("Liability to AF or atrial flutter" if m == "AF" else LAB[m]), glyph="EAS", point=repr(v[4]), lo_zero=repr(v[1]), hi_zero=repr(v[2]), lo_env=repr(v[0]),
        hi_env=repr(v[3]), F=repr(f(r["F_min_sanderson"])), filled=str(st == "interpretable"), status=st, dagger=str(m == "CAD"), source="A_EAS_shares_sanderson.csv primary")
add(panel="a", block="EAS", key="EAS_SBP", label=LAB["SBP"], glyph="text", status="not modelled", source=f"A_EAS_gates.md: SBP {sbp_own} own instruments < {g1_min}")

# ---- 3. the shipped three-exposure CAD share (Figure 2c), from its canonical sweep, asserted against Q2 and Figure 2c's data file
_DEP_FACTS = json.load(open(os.path.join(BASE, "figures", "data", "fig_pathways_facts.json"), encoding="utf-8"))  # deposit: the entries below, when the build manifest is absent
facts = (json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]["Q2"]["values"]
         if os.path.isfile(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json")) else _DEP_FACTS["Q2_values"])
sweep = read(os.path.join(RES, "mediation_covariance_sensitivity.csv"))
bmi_sw = [r for r in sweep if r["exposure"] == "BMI"]
# IR1 B10 (2026-12-24): the sweep keeps only the valid correlation patterns, 48 of 80 (32 not positive definite are excluded);
# the count is read from the Methods sentence that reports it, so the two cannot drift apart
_nv = re.search(r"they were excluded rather than replaced, leaving (\d+)\.", " ".join((open(os.path.join(BASE, "figures", "METHODS.md"), encoding="utf-8").read() if os.path.isfile(os.path.join(BASE, "figures", "METHODS.md")) else _DEP_FACTS["methods_sentence"]).split()))
check(_nv is not None and len(bmi_sw) == int(_nv.group(1)), f"sweep BMI rows {len(bmi_sw)} != the valid-pattern count in Methods")
ind = one(sweep, exposure="BMI", rho_ab="0.0", rho_total_direct="0.0", rho_a_total="0.0")
sh = dict(point=f(ind["pm_product_point"]), lo=f(ind["pm_product_lo"]), hi=f(ind["pm_product_hi"]),
          env_lo=min(f(r["pm_product_lo"]) for r in bmi_sw), env_hi=max(f(r["pm_product_hi"]) for r in bmi_sw))
for k, q in (("point", "point"), ("lo", "lo95"), ("hi", "hi95")):
    check(sh[k] == facts[q]["v"], f"shipped CAD share {k} {sh[k]} != CANONICAL_FACTS Q2 {facts[q]['v']}")
c2 = read(os.path.join(BASE, "figures", "data", "fig2_c_share.csv"))[0]
for k in sh:
    check(f(c2[k]) == sh[k], f"shipped CAD share {k}: {sh[k]} != fig2_c_share.csv {c2[k]}")
nest("shipped CAD", sh["env_lo"], sh["lo"], sh["hi"], sh["env_hi"], sh["point"])
fwd = read(os.path.join(RES, "forward_local_edges.csv"))
a_leg = one(fwd, exposure="BMI", outcome="CAD")
a_lo, a_hi = f(a_leg["ivw_b"]) - Z * f(a_leg["ivw_se"]), f(a_leg["ivw_b"]) + Z * f(a_leg["ivw_se"])
rob = read(os.path.join(V48, "mvmr_robust_v48.csv"))
b_leg = [r for r in rob if r["model"] == "HF_via_CAD" and r["exposure"] == "CAD" and r["estimator"].startswith("MVMR-IVW")]
check(len(b_leg) == 1, f"HF_via_CAD CAD MVMR-IVW rows: {len(b_leg)}")
b_lo, b_hi = f(b_leg[0]["lo"]), f(b_leg[0]["hi"])
# F of CAD in the shipped HF model, on the column's own definition: Sanderson 2021 Eq. 7, Q/(L-K+1), minimum over the covariance set.
# condF_v48.csv holds the package convention Q/L (DEVIATIONS D1/E), so F_sanderson = F_pkg * L / (L - K + 1). The conversion is first
# validated on the East Asian CAD row, whose file carries both conventions (F_min 9.998 -> F_min_sanderson 10.18 with L 224, K 5).
ecad = one(ep, mediator="CAD")
check(abs(f(ecad["F_min"]) * n_eas / (n_eas - 5 + 1) - f(ecad["F_min_sanderson"])) < 1e-6, "Sanderson conversion Q/L -> Q/(L-K+1) does not reproduce EAS CAD")
cf = [r for r in read(os.path.join(V48, "condF_v48.csv")) if r["model"] == "HF_via_CAD" and r["exposure"] == "CAD"]
check(len(cf) == 7, f"condF HF_via_CAD CAD rows: {len(cf)} (expected 7 covariance settings)")
n_ship = {int(r["nsnp"]) for r in cf}
check(len(n_ship) == 1, f"HF_via_CAD nsnp not unique {n_ship}")
n_ship = n_ship.pop()
K_ship = len({r["exposure"] for r in read(os.path.join(V48, "condF_v48.csv")) if r["model"] == "HF_via_CAD"})
check(K_ship == 3, f"HF_via_CAD has {K_ship} exposures, expected 3")
F_ship = min(f(r["cond_F"]) for r in cf) * n_ship / (n_ship - K_ship + 1)
# legend facts for the 17.4 vs 20.5 difference (the legs, not the denominator)
ucad = one(up, mediator="CAD")
ushipT = one(eur, variant="primary, shipped European T (+0.525)", mediator="CAD")
LEG = dict(b_path=f(ucad["b"]), b_ship=f(b_leg[0]["b"]), a_path=f(ucad["a"]), a_ship=f(a_leg["ivw_b"]), T_path=f(ucad["T"]),
           T_ship=f(one(fwd, exposure="BMI", outcome="HF")["ivw_b"]), share_path_shipT=f(ushipT["share_pct"]))
check(abs(100 * LEG["a_ship"] * LEG["b_ship"] / LEG["T_ship"] - sh["point"]) < 0.005, "Figure 2c share != a x b / T from its legs")
print("legend facts:", {k: round(v, 4) for k, v in LEG.items()}, "| shipped CAD F (Sanderson min):", round(F_ship, 3), "L", n_ship)
check(F_ship >= 10 and a_lo > 0 and b_lo > 0, f"shipped CAD share fails the gate: F {F_ship}, a CI {a_lo}-{a_hi}, b CI {b_lo}-{b_hi}")

# ---- 4. panel a, European block
add(panel="a", block="EUR", key="hdr_EUR", label="European: outcome HERMES 2025 heart failure", glyph="header", source=f"A_EUR_shares.csv primary L = {n_eur}")
for m in ["AF", "CAD", "SHIP", "T2D", "eGFR", "SBP"]:
    if m == "SHIP":
        add(panel="a", block="EUR", key="EUR_CAD_shipped", label="CAD, three-exposure model (Fig. 2c)", glyph="shipped", point=repr(sh["point"]),
            lo_zero=repr(sh["lo"]), hi_zero=repr(sh["hi"]), lo_env=repr(sh["env_lo"]), hi_env=repr(sh["env_hi"]), F=repr(F_ship), filled="True", n_variants=str(n_ship),
            status="interpretable", source="mediation_covariance_sensitivity.csv BMI (= Q2, fig2_c_share.csv); F = CAD in HF_via_CAD, Sanderson Q/(L-K+1), min over condF_v48 covariance set")
        continue
    r = one(up, mediator=m)
    st = status(r, r["label"])
    if m == "SBP":   # collider estimate: no point is drawn (design amendment 7)
        add(panel="a", block="EUR", key="EUR_SBP", label="SBP", glyph="text", status=st,
            source="A_EUR_shares.csv primary SBP (estimate not drawn)")
        continue
    v = [f(r[c]) for c in ("share_lo_env", "share_lo_zero", "share_hi_zero", "share_hi_env", "share_pct")]
    nest("EUR " + m, *v)
    add(panel="a", block="EUR", key="EUR_" + m, label=LAB[m], glyph="EUR", point=repr(v[4]), lo_zero=repr(v[1]), hi_zero=repr(v[2]), lo_env=repr(v[0]),
        hi_env=repr(v[3]), F=repr(f(r["F_min_sanderson"])), filled=str(st == "interpretable"), status=st, source="A_EUR_shares.csv primary")

# ---- 5. panel b, European joint share (primary and Neale unadjusted-SBP models); F = the weakest mediator of the model
for var, lab, st in (("primary", "All routes, BMI-adjusted SBP", "weak; BMI-adjusted SBP"), ("neale", "All routes, unadjusted SBP", "weak instruments")):
    j = one(eur, variant=var, mediator="JOINT (1 - d/T)")
    meds = [r for r in eur if r["variant"] == var and r["mediator"] in MED + ["SBP"]]
    check(len(meds) == 5, f"{var}: {len(meds)} mediator rows")
    Fm = min(f(r["F_min_sanderson"]) for r in meds)
    check(Fm < 10, f"{var}: weakest mediator F {Fm} is not below 10 (status '{st}' assumes weak mediators)")
    if var == "neale":
        check(f(one(eur, variant=var, mediator="SBP")["F_min_sanderson"]) < 10, "Neale SBP F is not below 10")
    else:
        check("BMI-adjusted SBP" in j["label"] and st.startswith("weak"), "primary joint label no longer flags the BMI-adjusted SBP column")
    v = [f(j[c]) for c in ("share_lo_env", "share_lo_zero", "share_hi_zero", "share_hi_env", "share_pct")]
    nest("joint " + var, *v)
    add(panel="b", block="EUR", key="JOINT_" + var, label=lab, glyph="EUR", point=repr(v[4]), lo_zero=repr(v[1]), hi_zero=repr(v[2]), lo_env=repr(v[0]),
        hi_env=repr(v[3]), F=repr(Fm), filled=str(Fm >= 10), status=st, source=f"A_EUR_shares.csv {var} JOINT (1 - d/T)")

# ---- 6. no sensitivity row leaked in; write
check(not any(re.search(r"shipped total|Steiger|r2_|noUKB|FinnGen", r["source"]) for r in rows), "a sensitivity variant reached the figure")
check(len([r for r in rows if r["panel"] == "a"]) == 13 and len([r for r in rows if r["panel"] == "b"]) == 2, "row count (13 in a, 2 in b)")
if FAIL:
    print(f"prep_fig_pathways: {len(FAIL)} FAILED")
    sys.exit(1)
with open(OUT, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(f"prep_fig_pathways: wrote {OUT} ({len(rows)} rows); EAS SBP own {sbp_own} < {g1_min}; shipped F {F_ship:.2f}")
