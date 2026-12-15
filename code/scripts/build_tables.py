# -*- coding: utf-8 -*-
"""Build Table 1 — the graded synthesis of the study's claims — from the files that produced its numbers.

WHY THIS EXISTS (round-7 item C014; PI decision Q7, 2026-09-16): the paper's closing synthesis used
to live as a six-line text panel inside a supplementary lipid figure (Supplementary Figure S7e) AND
as a prose list in the Results. The two disagreed - the panel filed the East Asian staging order
under EXPLORATORY / NULL while the prose graded it supportive - because each was maintained by hand.
Promoting it to a main-text table with one generator removes the duplicate by construction: the claim
text is authored here, every statistic beside it is read from the analysis output, and the Results
paragraph now points at the table instead of restating it.

2026-10-23 (v4.8 A3.6, decision D16): Table 1 is rebuilt as SIX claim rows that follow the paper's argument (plan v2 section 1):
BMI and heart failure beyond CAD in Europeans, the same in a prespecified East Asian model, the staging calibration, the
heart-failure subtype contrast, CAD->HF, and SBP->CKD. The v4.7 table had fourteen rows. Where each dropped row now lives:
  * 'Adiposity retains a CAD-independent association with HF'  -> rewritten as row 1 (OR 1.51 replaces log-odds +0.42).
  * 'Evidence strongly favours CAD->HF'                        -> rewritten as row 5 (A3.7: the word 'confirmatory' and 'this row' are gone; the cell states the facts).
  * 'The AHA stage ordering is descriptively concordant ...'   -> rewritten as row 3 (exact bounds, three mappings).
  * 'Blood pressure and adiposity ... kidney damage'           -> SBP->CKD is row 6; BMI->CKD (positive in every design; interaction
                                                                 P 0.15 / 0.0504 / within-TPMI) stays in the Results kidney paragraph and Supplementary Table S13b.
  * 'The apolipoprotein-B/LDL axis carries the coronary lipid signal' -> Supplementary Results (A5; lipids/ApoB); Supplementary Table S9, Supplementary Figure S7.
  * 'Selected forward directions are concordant in East Asians' -> BMI->HF is superseded by row 2 and Figure 4b; the edge-by-edge content stays in
                                                                 Supplementary Tables S6, S7 and S19 and the East Asian Results paragraph.
  * 'T2D-HF association is compatible with coronary mediation'  -> Figure 2b,c legend (conditional OR 1.011; no share, 38-142%), Supplementary Tables S3/S3b, one Discussion sentence.
  * 'Graph-level portability from Europeans to East Asians'     -> Figure 4d and its legend, Supplementary Methods 8, the Results.
  * 'The East Asian diabetes-to-adiposity (T2D->BMI) signature' -> Supplementary Results (A5; KoGES/T2D->BMI), Supplementary Figure S6.
  * 'The East Asian stage ordering'                             -> Supplementary Figure S10a,b, Supplementary Table S7b (exact meta P), the Results staging sentence.
  * 'Kidney function and kidney disease as exposures'           -> Supplementary Results (A5; CKD as exposure), Supplementary Table S13.
  * 'LDL->stroke and a direct T2D->HF effect'                   -> LDL->stroke: Supplementary Results (lipids), Supplementary Table S3 (Stroke_full); T2D->HF: Figure 2b.
  * 'LDL cholesterol->T2D' and 'HDL cholesterol as protective'  -> Supplementary Results (lipids), Supplementary Tables S2/S8 and S4b, Figure 3e, Supplementary Figure S7b.
Tiers: the five names of v4.7 stay in TIERS; the table uses the tiers its claims earn, and the legend defines the ones used.

Every statistic is read here: the pinned CANONICAL_FACTS "v48" block (Q1-Q9; its source md5s are re-checked), checked against the
figure data that shows the same number, or the named result file with the selector given in the code. Nothing numeric is typed
except where a sentence needs a count that the code derives and asserts (four-fifths, two-fifths, six, two, three, 43).
A3.7 (2026-10-24): row 2 states the A0b-required bound (the East Asian CAD->HF coefficient is about two-fifths of Europe's, so adjusting for CAD is a less discriminating test)
and cites Figure 4a for the three odds ratios it shows and lib_package.EAS_MVMR_CALLOUT for the sensitivity fits; row 6 adds the J-Kidney-Biobank/ToMMo estimate that
is below ours (both z readings, with the risk-difference-scale caveat); row 5 loses its meta-language.

A4f (2026-10-24, author decisions D2/D5/D6 on the midpoint report): table 1 grows to SEVEN rows (the D16 cap). Row 2 keeps 'Higher confidence' for the claim-specific wording
'BMI retained a conditional HF association after accounting for CAD and T2D liability' and states the unresolved CAD-mediated proportion in its limits cell, with the two numbers that
show why (the Biobank Japan BMI->CAD leg and the CAD->HF conditional coefficient), and says the three Figure 4a designs share the TPMI outcome. A new row 3 states the European T2D
null ('Bounded null'). The staging row is told as a calibration finding, in the author's wording (tier unchanged: 'Supportive').

A5.1r (2026-10-25, R1; decision D2): row 2's limits cell is now ONE short fact, 'CAD-mediated proportion unresolved: the prespecified rule did not report it because the Biobank Japan BMI->CAD
estimate was imprecise (log-odds, 95% CI)'. The boundary sentence is given once, in the Results; the 0.11 vs 0.28 bound, the one hospital-coded outcome, the overlapping Biobank Japan outcome and
'magnitudes not compared' that the cell carried are printed in the Results and the Supplementary Results (the paragraph above describes the A4f cell).

Reads : manifest/CANONICAL_FACTS.json (v48), figures/data/fig4_a_conditional.csv, fig2_c_share.csv, fig2_d_sources.csv, fig1_calibration.csv;
        results/mediation_covariance_sensitivity.csv, mvmr_hf_noukb.csv, mediation_noukb.csv, forward_local_edges.csv, renal_interaction.csv,
        results/v48/mvmr_robust_v48.csv (the European CAD coefficient of row 2),
        network_crosscohort_bbj_tpmi.csv; results/v48/mvmr_eas_hf.csv, mvmr_eas_hf_mediation.txt, mvmr_eas_hf_DEVIATIONS.txt,
        staging_degree_null.csv, staging_degree_bounds.csv, subtype_cad_share.csv, renal_prior_comparison_v48.csv
Writes: figures/TABLES.md   (rendered into the manuscript by build_manuscript_docx.py and copied
        into the package by build_submission_v1.py)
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

import csv, hashlib, io, json, math, os, re, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE = P4_BASE
FIG, RES = os.path.join(BASE, "figures"), os.path.join(BASE, "results")
DAT, V48D = os.path.join(FIG, "data"), os.path.join(RES, "v48")
sys.path.insert(0, os.path.join(BASE, "scripts"))
from lib_package import EAS_MVMR_CALLOUT          # A3.7: the one constant that numbers the East Asian multivariable table (build_supp_tables.py names the sheet from it)

TIERS = ["Higher confidence", "Supportive", "Exploratory", "Bounded null", "Not interpretable"]
TIER_DEF = {
    "Higher confidence": "higher confidence (concordant across estimators and robust to the study's sensitivity analyses)",
    "Supportive": "supportive (consistent evidence that does not clear every bound)",
    "Exploratory": "exploratory (directionally suggestive, underpowered or open to an alternative explanation)",
    "Bounded null": "bounded null (no effect detected, with the precision stated)",
    "Not interpretable": "not interpretable (the evidence is internally inconsistent or confounded by pleiotropy)",
}
Z975 = 1.959963984540054
MINUS = "\u2212"


def rows(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def one(rs, **sel):
    hit = [r for r in rs if all(r[k] == v for k, v in sel.items())]
    if len(hit) != 1:
        raise SystemExit(f"TABLE1: selector {sel} matched {len(hit)} rows (expected exactly 1)")
    return hit[0]


def edge(path, exp, out):
    return one(rows(path), exposure=exp, outcome=out)


def sup(n):
    return "".join("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"[int(d)] for d in str(n))


def p2(p):
    """P in the convention of the A3 figure legends: two significant figures; 'a.b × 10⁻ⁿ' below 0.01, a plain decimal at or above it
    (A4f, D9: the European conditional MVMR-IVW BMI P is the normal-theory P of b / se, CANONICAL_FACTS Q1 derived p_normal; the rows print none)."""
    p = float(p)
    if p >= 0.01:
        return f"{p:.2g}"
    m, e = f"{p:.1e}".split("e")
    return f"{m} \u00d7 10\u207b{sup(abs(int(e)))}"


def fz(z):
    return f"{z:+.2f}".replace("-", MINUS)


def check(cond, msg):
    if not cond:
        raise SystemExit("TABLE1: " + msg)


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def read_text(p):
    return io.open(p, encoding="utf-8").read()


def bh_q(ps):
    """Benjamini-Hochberg adjusted P (q) for each P of the list."""
    n = len(ps)
    order = sorted(range(n), key=lambda i: ps[i])
    q, prev = [0.0] * n, 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        prev = min(prev, ps[i] * n / rank)
        q[i] = prev
    return q


def build_rows():
    V = json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
    for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9"):             # the pinned files are the files read
        for rel, pin in V[q]["files"].items():
            if rel.startswith("figures/"):
                continue                                                         # a rounded copy: recorded by the pin, deliberately not read here
            check(md5(os.path.join(BASE, *rel.split("/"))) == pin, f"{q} source {rel} differs from its CANONICAL_FACTS pin; re-pin deliberately first")

    def val(q, k):
        return V[q]["values"][k]["v"]

    def der(q, k):
        return V[q]["derived"][k]["v"] if isinstance(V[q]["derived"][k], dict) else V[q]["derived"][k]

    def orci(q, pre=""):
        return (f"{der(q, pre + 'or'):.2f}", f"{der(q, pre + 'or_lo'):.2f}", f"{der(q, pre + 'or_hi'):.2f}")

    # ---------------------------------------------------------------- figure data that shows the same numbers (the rows must equal what the figures print)
    f4a = {r["key"]: r["or_txt"] for r in rows(os.path.join(DAT, "fig4_a_conditional.csv"))}
    f2c = rows(os.path.join(DAT, "fig2_c_share.csv"))
    check(len(f2c) == 1, "fig2_c_share.csv must hold exactly one row")
    f2c = f2c[0]
    f2d = rows(os.path.join(DAT, "fig2_d_sources.csv"))
    f1c = {r["spec"]: r for r in rows(os.path.join(DAT, "fig1_calibration.csv"))}

    # ---------------------------------------------------------------- ROW 1: Europe (Q1, Q2)
    o, lo, hi = orci("Q1")
    check(f"{o} ({lo}\u2013{hi})" == f4a["EUR"], f"Europe OR {o} ({lo}-{hi}) differs from Figure 4a's {f4a['EUR']}")
    share = [f"{val('Q2', k):.0f}" for k in ("point", "lo95", "hi95")]
    check(share == [f"{float(f2c[k]):.0f}" for k in ("point", "lo", "hi")], f"Q2 share {share} differs from Figure 2c")
    check(abs(100 - val("Q2", "point") - 80) < 5, "'about four-fifths' no longer describes 100 - the CAD share")
    sweep = [r for r in rows(os.path.join(RES, "mediation_covariance_sensitivity.csv")) if r["exposure"] == "BMI"]
    check(len(sweep) == 80, f"covariance sweep holds {len(sweep)} BMI rows, expected 80")
    env = (f"{min(float(r['pm_product_lo']) for r in sweep):.0f}", f"{max(float(r['pm_product_hi']) for r in sweep):.0f}")
    check(env == (f"{float(f2c['env_lo']):.0f}", f"{float(f2c['env_hi']):.0f}"), "covariance envelope differs from Figure 2c's")
    nu = {r["fit"]: r for r in rows(os.path.join(RES, "mvmr_hf_noukb.csv")) if r["exposure"] == "BMI"}
    mn = {r["source"]: r for r in rows(os.path.join(RES, "mediation_noukb.csv")) if r["exposure"] == "BMI" and r["spec"] == "primary"}
    src_or = [der("Q1", "or")] + [math.exp(float(nu[f]["direct_b"])) for f in ("HERMESnoUKB", "FinnGen")]
    src_sh = [val("Q2", "point")] + [float(mn[s]["pm_product"]) for s in ("HERMESnoUKB", "FinnGen")]
    or_rng, sh_rng = (f"{min(src_or):.2f}", f"{max(src_or):.2f}"), (f"{min(src_sh):.0f}", f"{max(src_sh):.0f}")
    check(len(f2d) == 3 and sum(1 for r in f2d if r["ukb_overlap"] == "no") == 2, "Figure 2d no longer holds three outcome sources, two without UK Biobank")
    check(or_rng == (f"{min(math.exp(float(r['b'])) for r in f2d):.2f}", f"{max(math.exp(float(r['b'])) for r in f2d):.2f}")
          and sh_rng == (f"{min(float(r['share']) for r in f2d):.0f}", f"{max(float(r['share']) for r in f2d):.0f}"), "outcome-source ranges differ from Figure 2d's")
    # 2026-12-15 (review1215): the instrument-pool refit (scripts/98_hf_instrument_pool_refit.R), read from its output.
    pool = {(r["model"], r["exposure"]): r for r in rows(os.path.join(RES, "v48", "mvmr_hf_pool_refit.csv"))}
    check(abs(float(pool[("primary", "BMI")]["or"]) - der("Q1", "or")) < 5e-3, "the refit's primary BMI OR differs from Q1")
    nsl = int(pool[("primary", "BMI")]["n_snps"]) - int(pool[("core_only", "BMI")]["n_snps"])
    pc = tuple(f"{float(pool[('core_only', 'BMI')][k]):.2f}" for k in ("or", "or_lci", "or_uci"))
    row1 = ("Higher confidence",
            "Genetically predicted BMI's association with heart failure persisted after accounting for CAD and T2D liability in Europeans; "
            "about four-fifths of it lay beyond CAD in this model",
            f"Conditional OR {o} per SD of BMI (95% CI {lo}\u2013{hi}); CAD share {share[0]}% (95% interval {share[1]}\u2013{share[2]}%) (Figure 2b,c)",
            f"The share is a product-method estimate with a binary mediator: {env[0]}\u2013{env[1]}% across assumed covariances. "
            f"The OR ranged {or_rng[0]}\u2013{or_rng[1]} and the share {sh_rng[0]}\u2013{sh_rng[1]}%, with the univariable BMI→CAD estimate of the primary analysis, across three heart-failure outcome sources, two of them without UK Biobank (Figure 2d). "
            f"Post hoc: without the {nsl} instruments whose index variants were selected only for SBP or LDL cholesterol, OR {pc[0]} ({pc[1]}\u2013{pc[2]}) (Supplementary Table S3c)")

    # ---------------------------------------------------------------- ROW 2: East Asia (Q3, Q4, Q5, v48 files)
    o3, lo3, hi3 = orci("Q3")
    o4, lo4, hi4 = orci("Q4")
    o5, lo5, hi5 = orci("Q5")
    check(f"{o3} ({lo3}\u2013{hi3})" == f4a["EAS_primary"] and f"{o4} ({lo4}\u2013{hi4})" == f4a["EAS_zero"] and f"{o5} ({lo5}\u2013{hi5})" == f4a["KoGES"],
          "an East Asian OR differs from Figure 4a's")
    eas = rows(os.path.join(V48D, "mvmr_eas_hf.csv"))
    bmi = [r for r in eas if r["exposure"] == "BMI"]
    with_lo = [r for r in bmi if r["lo"] not in ("", "NA")]
    check(len(with_lo) == 19 and all(float(r["lo"]) > 0 for r in with_lo), "not every East Asian BMI interval (19) lies above an OR of 1")
    n_sens = len({r["model"] for r in with_lo} - {"primary"})
    check(n_sens == 6, f"{n_sens} sensitivity models, expected six")
    prim_out = one(bmi, model="primary", estimator="MVMR-IVW")["outcome"]
    n_other = len([r for r in bmi if r["estimator"] == "MVMR-IVW" and r["outcome"] != prim_out])
    check(n_other == 2, f"{n_other} fits use another heart-failure outcome, expected two")
    check("NOT ESTIMABLE" in read_text(os.path.join(V48D, "mvmr_eas_hf_mediation.txt")), "the East Asian CAD share is no longer recorded as not estimable")
    dev = read_text(os.path.join(V48D, "mvmr_eas_hf_DEVIATIONS.txt"))
    check("M3c" in dev and "DIRECTION NOT FIXED" in dev and "a few per cent at most" in dev, "DEVIATIONS M3c no longer carries the disease-adjustment caveat")
    cadf = f"{val('Q3', 'CAD_condF_est'):.1f}"
    num_w = {2: "two", 6: "six"}
    # A3.7: the bound A0b required. CAD liability's own conditional association with heart failure in the East Asian primary model against the European model.
    b_eas = float(one(eas, model="primary", exposure="CAD", estimator="MVMR-IVW")["b"])
    b_eur = float(one(rows(os.path.join(V48D, "mvmr_robust_v48.csv")), model="HF_via_CAD", exposure="CAD", estimator="MVMR-IVW")["b"])
    check(abs(b_eas / b_eur - 0.4) < 0.05, f"the East Asian CAD coefficient ({b_eas:.3f}) is no longer about two-fifths of the European one ({b_eur:.3f})")
    # A4f (D2, C-02): the Biobank Japan BMI->CAD leg. ea = the one BMI->CAD row of network_eas_edges.csv (a = ivw_b, se = ivw_se; the interval is a -/+ Z975 se); it must equal the
    # a-leg of the mediation file's 'zero correlation' row, and its interval must span zero (the leg is imprecise, the CAD share is not estimable).
    fmin = lambda x: f"{x:.2f}".replace("-", MINUS)
    ea = one(rows(os.path.join(RES, "network_eas_edges.csv")), exposure="BMI", outcome="CAD")
    a_ea, sea = float(ea["ivw_b"]), float(ea["ivw_se"])
    a_lo, a_hi = a_ea - Z975 * sea, a_ea + Z975 * sea
    med0 = one(rows(os.path.join(V48D, "mvmr_eas_hf_mediation.csv")), row="zero correlation")
    check(a_ea == float(med0["a"]) and sea == float(med0["se_a"]), "the BMI->CAD leg of network_eas_edges.csv differs from the mediation file's 'zero correlation' a-leg")
    check(a_lo < 0 < a_hi, "the Biobank Japan BMI->CAD interval no longer spans zero: 'imprecise' and 'not estimable' need re-reading")
    check(med0["estimable"] == "False", "the mediation file no longer records the East Asian CAD share as not estimable")
    row2 = ("Higher confidence",
            "In the East Asian conditional model, BMI retained a conditional HF association after accounting for CAD and T2D liability",
            f"Conditional OR {o3} per SD of BMI (95% CI {lo3}\u2013{hi3}; CAD conditional F {cadf}), from Biobank Japan and AGEN instruments with TPMI heart failure. "
            f"With Biobank Japan exposures alone, which share no participants with the outcome: {o4} ({lo4}\u2013{hi4}). "
            f"With KoGES BMI instruments, on their own scale: {o5} ({lo5}\u2013{hi5}), all three in Figure 4a; these complementary designs share the TPMI outcome and are not independent replications. "
            f"MVMR-Egger, Q-minimisation and {num_w[n_sens]} planned sensitivity fits all kept the interval above an OR of 1 ({EAS_MVMR_CALLOUT})",
            # 2026-10-25 (v4.8 A5.1r, R1; author decision D2: the boundary sentence is given ONCE, in the Results): the limits cell keeps only the short unresolved-proportion fact. The numbers are the
            # Biobank Japan BMI->CAD estimate read above (network_eas_edges.csv, equal to the mediation file's a-leg); the four limits the old cell carried (the 0.11 vs 0.28 bound, the one hospital-coded
            # outcome, the overlapping Biobank Japan outcome in two fits, the magnitudes not compared) are printed in the Results and the Supplementary Results.
            # 2026-12-13 (v126/nhan1213, release v1.2.7; the author's choice A' of 13 December): the cell says 'CAD share', the label Table 1 uses (decision D2's cell, renamed with the D2 sentence).
            f"CAD share unresolved: not interpreted under the analysis plan because the Biobank Japan BMI→CAD estimate was imprecise (log-odds {a_ea:.2f}, 95% CI {fmin(a_lo)} to {a_hi:.2f})")

    # ---------------------------------------------------------------- ROW 3 (A4f, D5): the European T2D null, in the model that gives BMI its conditional OR
    # Conditional: results/v48/mvmr_robust_v48.csv, model HF_via_CAD, exposure T2D, MVMR-IVW (b, lo, hi -> exp, 3 d.p.), equal to Figure 2b's data (fig2_b_components.csv T2D Conditional).
    # Total: forward_local_edges.csv T2D->HF (ivw_b, ivw_se; Z975), equal to Figure 2b's T2D Total. No P is printed (D9: the normal-theory convention would move the printed P of this row
    # from the file's t-based value, and the A5 prose owns that sentence).
    rob = rows(os.path.join(V48D, "mvmr_robust_v48.csv"))
    t2d = one(rob, model="HF_via_CAD", exposure="T2D", estimator="MVMR-IVW")
    f2b = rows(os.path.join(DAT, "fig2_b_components.csv"))
    t2d_c = one(f2b, exposure="T2D", component="Conditional")
    t2d_t = one(f2b, exposure="T2D", component="Total")
    t_or, t_lo, t_hi = (math.exp(float(t2d[k])) for k in ("b", "lo", "hi"))
    check((f"{t_or:.3f}", f"{t_lo:.3f}", f"{t_hi:.3f}") == tuple(f"{float(t2d_c[k]):.3f}" for k in ("odds_ratio", "or_lo", "or_hi")),
          "the European conditional T2D OR differs from Figure 2b's")
    check(t_lo < 1 < t_hi, "the European conditional T2D interval no longer spans 1: 'no conditional association was detected' needs re-reading")
    tt = edge(os.path.join(RES, "forward_local_edges.csv"), "T2D", "HF")
    tb, tse = float(tt["ivw_b"]), float(tt["ivw_se"])
    tot, tot_lo, tot_hi = math.exp(tb), math.exp(tb - Z975 * tse), math.exp(tb + Z975 * tse)
    check((f"{tot:.3f}", f"{tot_lo:.3f}", f"{tot_hi:.3f}") == tuple(f"{float(t2d_t[k]):.3f}" for k in ("odds_ratio", "or_lo", "or_hi")),
          "the European total T2D OR differs from Figure 2b's")
    check(tot_lo > 1, "the total T2D interval no longer excludes 1")
    # 2026-10-26 (v4.8 A5.1rf, M1): the limits cell states the total's estimator sensitivity as the Results do, read from the same forward_local_edges.csv row as the
    # total (Supplementary Table S2 prints this row): weighted median b and P, MR-Egger slope, Egger-intercept P. The order the sentence describes is asserted.
    t_wm, t_wm_p = f"{float(tt['wm_b']):+.3f}".replace("-", MINUS), p2(tt["wm_p"])
    t_eg, t_eg_ip = f"{float(tt['egger_b']):.3f}".replace("-", MINUS), p2(tt["egger_intercept_p"])
    check(float(tt["wm_p"]) > 0.05 and float(tt["egger_b"]) < 0 < tb and float(tt["egger_intercept_p"]) < 0.05,
          "the T2D->HF total is no longer estimator-sensitive as row 3 says (weighted median null, MR-Egger negative, Egger intercept non-zero)")
    row3_t2d = ("Bounded null",
                "T2D liability and heart failure, European model: no conditional association was detected after accounting for BMI and CAD",
                f"Conditional OR {t_or:.3f} per unit of T2D liability (95% CI {t_lo:.3f}\u2013{t_hi:.3f}), in the model that gives BMI's {o}; total OR {tot:.3f} ({tot_lo:.3f}\u2013{tot_hi:.3f}) by IVW (Figure 2b)",
                f"Not evidence that diabetes is unimportant in heart failure. The total association was small and estimator-sensitive: weighted median {t_wm} log-odds (*P* = {t_wm_p}), "
                f"MR-Egger {t_eg} with a non-zero intercept (*P* = {t_eg_ip}) (Supplementary Table S2). Its CAD-mediated fraction was unstable across covariance assumptions and was not "
                "summarised by a single proportion (Figure 2c). European data only")

    # ---------------------------------------------------------------- ROW 4: staging (Q7, staging_degree_null/bounds)
    nul = {r["spec"]: r for r in rows(os.path.join(V48D, "staging_degree_null.csv"))}
    bnd = {r["spec"]: r for r in rows(os.path.join(V48D, "staging_degree_bounds.csv"))}
    maps = {"S01": "primary", "S02": "hba1c_stage1", "S03": "hba1c_excluded"}
    check(all(nul[s]["label"] == lab and bnd[s]["label"] == lab and val("Q7", lab + ".label") == lab for s, lab in maps.items()), "the three stage mappings are not S01-S03 of the staging files")
    for s in maps:                                                               # the Figure 1c copy must equal the file read here
        for ck, fk in (("label_P", "label_P"), ("deg_P", "deg_P"), ("share_reproduced_by_degree", "share_reproduced_by_degree"), ("label_mean", "label_mean")):
            check(float(nul[s][ck]) == float(f1c[s][fk]), f"{s} {ck} differs between staging_degree_null.csv and fig1_calibration.csv")
    fw, cr = int(val("Q7", "primary.obs_forward")), int(val("Q7", "primary.obs_cross"))
    conc = val("Q7", "primary.obs_concordance")
    check(str(fw) + "/" + str(cr) == der("Q7", "primary.concordance_count") and abs(fw / cr - conc) < 1e-12, "Q7 forward/cross/concordance disagree")
    cmin, cmax = val("Q7", "primary.C_min_dec"), val("Q7", "primary.C_max_dec")
    check(abs(cmin - float(f1c["S01"]["C_min_dec"])) < 1e-12 and abs(cmax - float(f1c["S01"]["C_max_dec"])) < 1e-12, "Q7 bounds differ from Figure 1c's")
    k_obs = int(val("Q7", "primary.k_obs"))
    check(k_obs == 3, f"k_obs is {k_obs}; the row's 'three BMI\u2192stage-4 edges' no longer holds")
    check(float(nul["S01"]["deg_P"]) == float(bnd["S01"]["P_at_C_max_given_k"]) and bnd["S01"]["obs_at_C_max_given_k"] == "True", "the S01 degree P is no longer its attainable floor")
    check(bnd["S02"]["obs_at_C_max_given_k"] == "False", "under HbA1c->stage 1 the test no longer had room")
    shares = [float(nul[s]["share_reproduced_by_degree"]) * 100 for s in maps]
    sh10 = [float(r["share_reproduced_by_degree"]) * 100 for r in f1c.values()]                  # A4f (D6): all ten Figure 1d specifications
    check(len(sh10) == 10, f"Figure 1d holds {len(sh10)} specifications, expected ten")
    min10, max10 = min(sh10), max(sh10)
    check(min10 > 50, "degree no longer reproduces most of the excess in every one of the ten specifications: 'most' needs re-reading")
    lab_p = p2(nul["S01"]["label_P"])
    deg1, deg2 = f"{float(nul['S01']['deg_P']):.2g}", f"{float(nul['S02']['deg_P']):.2g}"
    corr2 = f"{3 * float(nul['S02']['deg_P']):.2f}"
    row3 = ("Supportive",
            "In this CKM map, most of the excess stage concordance was reproduced by networks preserving each trait's incoming and outgoing connections; stage alignment alone therefore provided limited additional evidence about pathway ordering",
            f"{fw} of {cr} cross-stage edges ran from lower to higher AHA stages ({conc:.3f}; label-permutation *P* = {lab_p}). "
            f"Randomised networks with the same number of connections per trait span {cmin:.3f}\u2013{cmax:.3f}, and degree alone reproduces {min(shares):.0f}\u2013{max(shares):.0f}% of the excess over random labels "
            f"across three stage mappings (Figure 1c) and {min10:.1f}\u2013{max10:.1f}% across all ten specifications (Figure 1d)",
            # 2026-10-25 (v4.8 A5.1, author default 5): the cell states the limits of the CALIBRATION claim (D6), no longer the limits of a staging finding: the k = 3 floor of the degree-preserving null,
            # the mapping that leaves room, the three mappings and ten specifications behind the reading, and the named coverage gaps. The tier stays Supportive.
            f"Post hoc, and specific to this map. The degree-preserving rewiring null gave *P* = {deg1}, the smallest value this test can return for the primary map given its three BMI\u2192stage-4 edges (*k* = 3); "
            f"the HbA1c\u2192stage-1 mapping leaves room above the observed value (*P* = {deg2}; {corr2} corrected for three mappings). "
            "The reading held across three stage mappings and ten specifications (Figure 1d). "
            "No atrial fibrillation, peripheral artery disease or albuminuria nodes. A finding about what stage concordance measures in this map, not a refutation of AHA staging")

    # ---------------------------------------------------------------- ROW 4: HF subtypes (Q6; subtype_cad_share.csv for the ancestry mix)
    q6 = {k: val("Q6", "rho_0." + k) for k in ("HFpEF.point", "HFpEF.lo95", "HFpEF.hi95", "HFrEF.point", "HFrEF.lo95", "HFrEF.hi95", "diff.point", "diff.lo95", "diff.hi95")}
    pdiff = der("Q6", "rho_0.diff.p_from_z")
    check(f"{pdiff:.1e}" == f"{val('Q6', 'rho_0.diff.p'):.1e}", "the subtype difference P recomputed from z differs from the file's P at two significant figures")
    anc = {r["subtype"]: float(r["point"]) for r in rows(os.path.join(V48D, "subtype_cad_share.csv")) if r["section"] == "ancestry" and r["quantity"] == "eas_share_pct"}
    f1 = lambda k: f"{q6[k]:.1f}"
    row4 = ("Exploratory",
            "More of BMI's heart-failure association was attributed to CAD for HFrEF than for HFpEF",
            f"CAD share {f1('HFpEF.point')}% (95% interval {f1('HFpEF.lo95')}\u2013{f1('HFpEF.hi95')}%) for HFpEF and {f1('HFrEF.point')}% ({f1('HFrEF.lo95')}\u2013{f1('HFrEF.hi95')}%) for HFrEF; "
            f"difference {f1('diff.point')} percentage points ({f1('diff.lo95')}\u2013{f1('diff.hi95')}; *P* = {p2(pdiff)} at \u03c1 = 0) (Figure 2e)",
            f"Post hoc two-step univariable model on mixed-ancestry outcomes ({anc['HFpEF']:.0f}% and {anc['HFrEF']:.0f}% East Asian by effective sample size). "
            "The absolute shares depend on the ancestry mixture and on the BMI\u2192CAD estimate. The contrast largely re-expresses CAD's stronger association with HFrEF")

    # ---------------------------------------------------------------- ROW 5: CAD -> HF (results/forward_local_edges.csv, the file Figure 3 reads)
    fwd = os.path.join(RES, "forward_local_edges.csv")
    ch, hc = edge(fwd, "CAD", "HF"), edge(fwd, "HF", "CAD")
    hcv = [abs(float(hc[k])) for k in ("ivw_b", "egger_b", "wm_b")]
    fold = max(hcv) / min(hcv)
    row5 = ("Higher confidence",
            "Evidence strongly favours CAD\u2192HF; the reverse direction is unresolved",
            f"+{float(ch['ivw_b']):.3f} log-odds of heart failure per unit of CAD liability (*P* = {p2(ch['ivw_p'])}; {int(ch['nsnp'])} instruments). "
            f"IVW, MR-Egger (+{float(ch['egger_b']):.2f}) and weighted median (+{float(ch['wm_b']):.2f}) were concordant; Egger intercept *P* = {p2(ch['egger_intercept_p'])} (Figure 3)",
            f"HF\u2192CAD estimators diverge {fold:.1f}-fold (Egger intercept *P* = {p2(hc['egger_intercept_p'])}). "
            "The CAD\u2192HF direction agrees with earlier MR")

    # ---------------------------------------------------------------- ROW 6: SBP -> CKD (Q8, Q9, renal files)
    o8, lo8, hi8 = orci("Q8")
    o9, lo9, hi9 = orci("Q9", "B_Zheng_SNPs_Evangelou_betas.")
    sbp = one(rows(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv")), exposure="SBP", outcome="CKD")
    check(int(sbp["nsnp"]) == int(val("Q8", "nsnp")) and p2(sbp["ivw_p"]) == p2(val("Q8", "ivw_p")), "Q8 and network_crosscohort_bbj_tpmi.csv disagree")
    rp = rows(os.path.join(V48D, "renal_prior_comparison_v48.csv"))
    ceur = [r for r in rp if r["key"] == "r1_eur_recon" and r["comparison"].startswith("C: our SNPs, Evangelou betas per 19.3 mmHg (= ours)") and "removed" not in r["comparison"]]
    check(len(ceur) == 1, "the European SBP->CKD row (C, per 19.3 mmHg) is not unique")
    eb, es = float(ceur[0]["b"]), float(ceur[0]["se"])
    eur = (f"{math.exp(eb):.2f}", f"{math.exp(eb - Z975 * es):.2f}", f"{math.exp(eb + Z975 * es):.2f}")
    inter = one(rows(os.path.join(RES, "renal_interaction.csv")), exposure="SBP", comparator="EAS_ZERO")
    net = [r for r in rows(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv")) if r["exposure"] != r["outcome"]]
    check(len(net) == 43, f"{len(net)} zero-overlap edges, expected 43")
    qs = bh_q([float(r["ivw_p"]) for r in net])
    i_sbp = [i for i, r in enumerate(net) if r["exposure"] == "SBP" and r["outcome"] == "CKD"][0]
    check(qs[i_sbp] < 0.05 and float(sbp["ivw_p"]) > 0.05 / len(net), "SBP->CKD no longer passes false-discovery-rate control but not Bonferroni across the zero-overlap edges")
    check("585.3" in re.search(r'CROSS_OUTS\s*=\s*\{[^}]*\}', read_text(os.path.join(BASE, "scripts", "38_crosscohort_bbj_tpmi.py"))).group(0), "TPMI CKD is no longer PheCode 585.3")
    zb, zc = der("Q8", "z_vs_Zheng_BBJ"), der("Q8", "z_vs_Clarke")
    # A3.7: the J-Kidney-Biobank/ToMMo estimate of Zheng 2022 is below ours. It appears to be on a risk-difference scale (a linear mixed model on a binary outcome; A2f), so it is shown
    # as a z under both readings and never as an odds ratio. z = b / se of the difference file's own rows.
    def zrow(comp):
        r = one(rp, key="eas_vs_S11", comparison=comp)
        z = float(r["b"]) / float(r["se"])
        check(abs(z - float(r["z"])) < 5e-4, f"z of '{comp}' differs from b / se")
        return z
    z_pub = zrow("ours zero-overlap minus Zheng S11 [S11 as published]")
    z_conv = zrow("ours zero-overlap minus Zheng S11 [S11 converted to log-odds (pooled divisor)]")
    check(z_pub > Z975 and z_conv > Z975, "the zero-overlap estimate no longer exceeds the J-Kidney-Biobank/ToMMo estimate under both readings")
    check(abs(zb) < Z975 and abs(zc) < Z975, "'did not differ detectably' no longer holds for the Biobank Japan or China Kadoorie Biobank comparison")
    s11 = one(rp, key="zheng_S11")
    check(s11["cohort"] == "J-Kidney-Biobank/ToMMo" and "appears to be on the risk-difference scale" in s11["units"], "the ToMMo estimate's cohort or scale caveat changed")
    check("IMPLAUSIBLE for log-odds" in one(rp, key="diag_S11")["note"], "the precision diagnostic no longer calls the ToMMo estimate implausible for log-odds")
    row6 = ("Supportive",
            "Genetically predicted SBP was associated with hospital-coded CKD in a Taiwanese cohort that shares no participants with the instrument source",
            f"OR {o8} per SD of SBP (95% CI {lo8}\u2013{hi8}; *P* = {p2(val('Q8', 'ivw_p'))}; {int(val('Q8', 'nsnp'))} Biobank Japan instruments, TPMI CKD). "
            f"It did not differ detectably from earlier estimates in Biobank Japan (z = {fz(zb)}) or China Kadoorie Biobank (z = {fz(zc)}). "
            f"Europe: {eur[0]} ({eur[1]}\u2013{eur[2]}; Supplementary Table S13b), and {o9} ({lo9}\u2013{hi9}) for a published European instrument set re-derived on the same scale (Figure 4c)",  # 2026-11-23 (panel1123 T2): S13b holds the CKDGen estimate, not the re-derived 1.20
            "Hospital-coded outcome (PheCode 585.3), so creatinine testing prompted by a hypertension diagnosis could contribute. "
            f"Passes false-discovery-rate control but not Bonferroni across {len(net)} zero-overlap edges. "
            "The edge was emphasised after the East Asian estimates were seen. "
            f"No ancestry interaction (*P* = {p2(inter['p'])}), but similarity of effect is not shown")
    return [row1, row2, row3_t2d, row3, row4, row5, row6]


def main():
    T = build_rows()
    assert all(t[0] in TIERS for t in T), "unknown tier label"
    used = [t for t in TIERS if any(r[0] == t for r in T)]
    L = []
    L.append("<!-- CKM Paper 4 — main-text tables. GENERATED by scripts/build_tables.py from the analysis")
    L.append("     outputs; do not edit by hand. The claim text is authored, every statistic beside it is read")
    L.append("     from the file that produced it. Round-7 C014/Q7: this replaces the Supplementary Figure S7e")
    L.append("     text panel and the Results list that disagreed with it. -->")
    L.append("")
    L.append("# Tables")
    L.append("")
    # 2026-09-28: the journal wants the table TITLE above the table and its LEGEND underneath. The bold
    # title line stays first (the .docx keeps it with the table); the legend paragraph follows the rows.
    TITLE1 = "**Table 1. Graded synthesis of the study's claims.**"
    HEAD = "| Tier | Finding | Key evidence | Limitations |"
    L.append(TITLE1)
    L.append("")
    L.append(HEAD)
    L.append("|---|---|---|---|")
    for tier, claim, ev, bound in T:
        L.append(f"| **{tier}** | {claim} | {ev} | {bound} |")
    L.append("")
    LEGEND_START = "Each row states one claim, the statistics and figure that show it, and its limitations."
    L.append(LEGEND_START + " Rows follow the paper's argument, and the tier states how far each claim reaches. Tiers are: "
             + "; ".join(TIER_DEF[t] for t in used)
             + ". Odds ratios (OR) are per standard deviation (SD) of each population's exposure, except the T2D odds ratios, which are per unit increase in log-odds of T2D liability. CAD\u2192HF estimates are per unit increase in log-odds of CAD liability. "
             "Disease outcomes are on the log-odds scale. z is the difference between this study's estimate and an earlier one, divided by the standard error of that difference. \u03c1 is the assumed correlation between the two subtype estimates, which share one control set; \u03c1 = 0 is the conservative choice.")
    L.append("")

    out = os.path.join(FIG, "TABLES.md")
    # A3.6 (2026-10-23): every P / rho / '<number> x 10<exponent>' token carries non-breaking spaces (lib_package.nbsp_stat_tokens), whatever string composed it
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import lib_package as _LP
    io.open(out, "w", encoding="utf-8", newline="\n").write(_LP.nbsp_stat_tokens("\n".join(L) + "\n"))

    print(f"wrote {out}")
    print(f"  rows: {len(T)}  tiers: " + ", ".join(f"{t}={sum(1 for x in T if x[0]==t)}" for t in TIERS))
    print("\n--- SELF-CHECKS ---")
    body = "\n".join(L)
    ok = True
    h = L.index(HEAD)
    R2 = next((r for r in L if r.startswith("| **") and "In the East Asian conditional model" in r), "")          # "" when the row is missing: its checks then FAIL by name
    def _t2d_spans_one(r):                                                                           # the interval printed in the row, read back from the row itself
        m_ = re.search(r"95% CI ([0-9.]+)–([0-9.]+)", r)
        return bool(m_) and float(m_.group(1)) < 1 < float(m_.group(2))
    R3 = next((r for r in L if r.startswith("| **") and "T2D liability and heart failure" in r), "")          # the A4f T2D row ("" when missing: its check FAILS by name)
    R6 = next((r for r in L if r.startswith("| **") and "hospital-coded CKD in a Taiwanese cohort" in r), "")      # (rung Q.1f drops rows and must still reach the row-count check)
    for name, cond in [
        ("no literal backtick in the table", "`" not in body),
        ("every row has four cells", all(r.count("|") == 5 for r in L if r.startswith("| **"))),
        # D16 (2026-10-23): the table holds five to seven claim rows (v4.7: eight or more)
        ("five to seven claim rows (D16)", 5 <= len(T) <= 7),
        ("staging row states the degree-null bound", "degree-preserving rewiring null" in body),
        ("exactly one staging row, never in the top tier", sum(1 for r in L if r.startswith("| **") and "excess stage concordance" in r) == 1
         and not any(r.startswith("| **Higher confidence**") and "excess stage concordance" in r for r in L)),
        ("concordance matches Figure 1c's calibration file", f"{float(rows(os.path.join(DAT, 'fig1_calibration.csv'))[0]['obs_concordance']):.3f}" in body),
        # the v4.7 check 'the exact EAS meta P-values come from the enumerator' lost its row (the East Asian staging row moved to Supplementary Table S7b);
        # re-pointed at its new home: S7b's enumerator file is still the source of the exact East Asian meta P-values quoted in the Results
        ("the exact EAS meta P-values (Supplementary Table S7b) are still produced by the enumerator file",
         len(rows(os.path.join(RES, "staging_eas_meta_exact.csv"))) >= 2
         and all(0 < float(r["exact_p"]) < 1 for r in rows(os.path.join(RES, "staging_eas_meta_exact.csv")))),
        ("no tier outside the declared vocabulary", all(t[0] in TIERS for t in T)),
        # title above the table, legend underneath it (2026-09-28)
        ("the bold title is the line directly above the table", L[h - 2] == TITLE1 and L[h - 1] == ""),
        ("the legend is the paragraph directly under the last row", L[h + 2 + len(T)] == "" and L[h + 3 + len(T)].startswith(LEGEND_START)),
        ("the legend defines exactly the tiers the rows use", all((TIER_DEF[t].split(" (")[0] in L[h + 3 + len(T)]) == (t in used) for t in TIERS)),
        # A3.7 (2026-10-24): the East Asian row cites Figure 4a for what Figure 4a shows and the East Asian multivariable table for the fits no figure shows (V8: the old '(Figure 4)' cited a figure
        # that does not show them); it carries the A0b-required bound; the SBP->CKD row names the ToMMo estimate with its scale caveat and never prints it as an odds ratio; no row talks about itself.
        ("row 2 cites Figure 4a for the three odds ratios and the East Asian multivariable table for the sensitivity fits, never '(Figure 4)'",
         "all three in Figure 4a" in R2 and EAS_MVMR_CALLOUT in R2 and "above an OR of 1 (Figure 4)" not in R2),
        # 2026-10-25 (v4.8 A5.1r, R1): RE-POINTED. The old requirement (the boundary sentence and the 0.11 vs 0.28 'two-fifths' bound in the limits cell) is retired by the author's decision D2 (the boundary is given
        # once, in the Results; Table 1 row 2 keeps the unresolved-proportion fact in its limits cell). The cell must still state the unresolved proportion with the Biobank Japan BMI->CAD estimate
        # (imprecise: the printed interval is the file's and spans zero, asserted above) and must NOT repeat the boundary sentence. The data tripwire on the 0.4 ratio (above) is kept.
        ("row 2's limits cell states the unresolved CAD share and why (the Biobank Japan BMI->CAD estimate was imprecise, with its estimate and interval) and does not repeat the boundary sentence",
         "CAD share unresolved: not interpreted under the analysis plan because the Biobank Japan BMI→CAD estimate was imprecise (log-odds " in R2
         and "did not resolve CAD's contribution" not in R2 and "rather than equivalence of the underlying pathway contributions" not in R2),
        ("the T2D row is a Bounded null, its interval spans 1, and it names the European model",
         R3.startswith("| **Bounded null**") and "European model" in R3 and _t2d_spans_one(R3)),
        # 2026-12-15 (review1215): the ToMMo comparison mixed a risk-difference and a log-odds estimate; the author removed it from Table 1 (it stays in Supplementary Results).
        ("row 6 makes no comparison with the J-Kidney-Biobank/ToMMo estimate",
         "J-Kidney-Biobank/ToMMo" not in R6 and "0.953" not in R6 and "OR 0.95" not in R6),
        ("no row refers to itself ('this row')", "this row" not in body),
    ]:
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
        ok &= bool(cond)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
