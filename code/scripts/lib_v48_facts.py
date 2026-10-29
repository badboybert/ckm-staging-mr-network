# -*- coding: utf-8 -*-
"""The v4.8 canonical quantities: where each headline number of the revision lives, read once, at full precision.

2026-10-21 (v4.8 A3.0). derive_facts.py puts the result in manifest/CANONICAL_FACTS.json under "v48"; gate_package.py (F44) re-reads
the sources, compares them with the pins in manifest/V48_FACT_PINS.json and fails on a changed value or a changed file md5.

Rules this module encodes (each earned once):
  * A quantity is read from the file that holds the FULLEST copy. A rounded copy is never a source: a 3-decimal intermediate
    once printed +0.41 where every other surface printed +0.42. Rounded copies that exist are recorded as such, and each is checked
    to equal the full value after rounding.
  * Every row is chosen by an explicit selector and must be UNIQUE: a selector that matches two rows or none stops the run.
  * When two files could be the source and they differ, BOTH are recorded and the record is flagged; nothing is chosen between them unless a
    recorded decision names one (Q2: Table 1's row, A3.0f), and then the other stays a candidate that must agree within a stated tolerance.
  * A derived number (an odds ratio, a z, a P) is computed here from the full-precision inputs and labelled derived.
Only the standard library is used, so the gate's reading does not share a parser with the analysis scripts that wrote the files.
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
import json
import math
import os

Z975 = 1.959963984540054
PINS_REL = "manifest/V48_FACT_PINS.json"


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _num(s):
    s = (s or "").strip()
    return None if s in ("", "NA", "NaN") else float(s)


class Rec:
    """One quantity: values with their provenance, derived numbers, files with md5, flags."""

    def __init__(self, base, qid, label):
        self.base, self.d = base, {"id": qid, "label": label, "files": {}, "values": {}, "derived": {}, "rounded_copies": {},
                                   "candidates": {}, "alerts": [], "notes": []}

    def take(self, rel, sel, **cols):
        """The ONE row of csv `rel` whose columns equal `cols` (string match, or startswith for a key ending in '__startswith')."""
        path = os.path.join(self.base, rel)
        self.d["files"][rel] = md5_of(path)
        hits = []
        for r in _rows(path):
            ok = True
            for k, v in cols.items():
                if k.endswith("__startswith"):
                    ok = ok and r[k[:-12]].startswith(v)
                else:
                    ok = ok and r[k] == v
            if ok:
                hits.append(r)
        if len(hits) != 1:
            raise ValueError(f"{self.d['id']}: selector [{sel}] matched {len(hits)} rows of {rel}; it must match exactly one")
        return hits[0]

    def put(self, name, value, rel, sel, key=None):
        self.d["values"][name] = {"v": value, "src": f"{rel} :: {sel}" + (f" :: {key}" if key else "")}
        return value

    def row_values(self, row, rel, sel, names, as_text=()):
        for n in names:
            self.put(n, row[n] if n in as_text else _num(row[n]), rel, sel, n)

    def derive(self, name, value, how):
        self.d["derived"][name] = {"v": value, "how": how}
        return value

    def alert(self, text):
        """A consistency failure between two copies of the same number: the gate fails on any."""
        self.d["alerts"].append(text)

    def note(self, text):
        """Information the prose stage needs (a choice left to the author, a precision limit)."""
        self.d["notes"].append(text)

    def role(self, key, text):
        """Label a value group (the prefix of its value names) as primary, headline, sensitivity or evidence. A label, never a value. Kept in
        the record only when set, and part of the pinned digest, so flipping a label is a deliberate, gated act."""
        self.d.setdefault("roles", {})[key] = text


def _or(rec, b, lo, hi, how):
    rec.derive("or", math.exp(b), f"exp(b); {how}")
    rec.derive("or_lo", math.exp(lo), f"exp(lo); {how}")
    rec.derive("or_hi", math.exp(hi), f"exp(hi); {how}")


def _p_from_z(z):
    return math.erfc(abs(z) / math.sqrt(2))


# ------------------------------------------------------------------------------------------------ the ten quantities
def q1(base):
    r = Rec(base, "Q1", "Europe: BMI->HF conditional on CAD and T2D liability (log-odds, OR with 95% CI)")
    rel, sel = "results/v48/mvmr_robust_v48.csv", "model=HF_via_CAD, exposure=BMI, estimator=MVMR-IVW"
    row = r.take(rel, sel, model="HF_via_CAD", exposure="BMI", estimator="MVMR-IVW")
    r.row_values(row, rel, sel, ["nsnp", "b", "se", "lo", "hi", "p"])
    v = r.d["values"]
    _or(r, v["b"]["v"], v["lo"]["v"], v["hi"]["v"], "the file's own lo/hi (normal, z = 1.96, 'lm SE, as shipped')")
    if abs(v["lo"]["v"] - (v["b"]["v"] - 1.96 * v["se"]["v"])) > 1e-9 or abs(v["hi"]["v"] - (v["b"]["v"] + 1.96 * v["se"]["v"])) > 1e-9:
        r.alert("the file's lo/hi are not b -/+ 1.96 se")
    # 2026-10-24 (v4.8 A4f, author decision D9): ONE P convention for an IVW estimate whose interval is normal: the P is the normal-theory
    # two-sided P of z = b / se, the same convention as the interval beside it. The file's own p (values["p"]) is t-based (t, 282 df =
    # nsnp - 3); it stays recorded above AS THE FILE'S t-BASED VALUE and no surface prints it. Bootstrap, permutation and other
    # method-appropriate P values are not touched (D9: "not as a universal rule").
    r.derive("z", v["b"]["v"] / v["se"]["v"], "b / se")
    r.derive("p_normal", _p_from_z(v["b"]["v"] / v["se"]["v"]),
             "two-sided normal-theory P of z = b / se (D9, 2026-10-24); values['p'] is the file's t-based P (282 df) and is recorded, not printed")
    if not v["p"]["v"] > r.d["derived"]["p_normal"]["v"]:
        r.alert("the file's t-based p is not larger than the normal-theory P of the same z (a t tail is heavier than a normal tail)")
    # the same fit in the shipped cascade table: identical b and se to the last digit, so BOTH are recorded and none is preferred
    rel2, sel2 = "results/mvmr_cascade.csv", "model=HF_via_CAD, outcome=HF, exposure=BMI"
    c = r.take(rel2, sel2, model="HF_via_CAD", outcome="HF", exposure="BMI")
    cand = {"b": _num(c["direct_b"]), "se": _num(c["direct_se"]), "p": _num(c["direct_p"]), "cond_F": _num(c["cond_F"])}
    r.d["candidates"][rel2 + " (the shipped cascade table)"] = cand
    if abs(cand["b"] - v["b"]["v"]) > 1e-12 or abs(cand["se"] - v["se"]["v"]) > 1e-12:
        r.alert("results/mvmr_cascade.csv disagrees with results/v48/mvmr_robust_v48.csv on b or se beyond 1e-12: BOTH recorded, none chosen")
    rel3 = "figures/data/fig2_mediation.csv"
    m = r.take(rel3, "exposure=BMI", exposure="BMI")
    r.d["rounded_copies"][rel3 + " :: BMI :: direct"] = _num(m["direct"])
    if round(v["b"]["v"], 3) != _num(m["direct"]):
        r.alert("figures/data/fig2_mediation.csv direct is not the 3-decimal rounding of the full value")
    return r.d


# Q2's two sources agree to Monte-Carlo noise, not exactly. The point is deterministic (100 a b / total), so the two files agree on it to the
# 2-decimal rounding of the sweep file (0.005). The interval limits are percentiles of 200,000 independent draws in each file (different seeds),
# and two such runs differ by Monte-Carlo error: re-simulating the BMI independence row with 40 seeds (scratch/a30f/f1/mc_tolerance.py) gave a
# standard deviation of 0.011 (lower limit) and 0.015 (upper limit), i.e. 0.015 and 0.021 for the difference of two runs, and a range over the
# 40 seeds of 0.05 and 0.07. The tolerance 0.10 percentage points is about five standard deviations of that difference and above the largest
# spread seen, plus the 0.005 rounding of the sweep file. The two files differ today by 0.03 and 0.03.
Q2_POINT_TOL = 0.005 + 1e-9
Q2_MC_TOL = 0.10


def q2(base):
    r = Rec(base, "Q2", "Europe: CAD share of the BMI->HF effect (percent, 95% interval; product method, independent draws)")
    # 2026-10-21 (v4.8 A3.0f, V2 major 3): the source is the row Table 1 reads (build_tables.py pm_independence): the covariance sweep
    # results/mediation_covariance_sensitivity.csv at rho_ab = rho_total_direct = rho_a_total = 0, exposure BMI, written by scripts/65 at TWO
    # decimals (round(., 2)) from one seeded stream of 200,000 draws; its .txt companion prints whole per cents, so no fuller copy of the interval
    # exists. A3.0 had read the known-answer row of results/v48/subtype_cad_share.csv, a separate Monte-Carlo re-run that gives 16.17-25.26
    # where the shipped Table 1 prints 16.20-25.23: a number that disagreed with the table at one decimal. That row is kept as a recorded
    # second candidate and must agree within the tolerance stated above.
    rel = "results/mediation_covariance_sensitivity.csv"
    sel = "exposure=BMI, rho_ab=0.0, rho_total_direct=0.0, rho_a_total=0.0"
    row = r.take(rel, sel, exposure="BMI", rho_ab="0.0", rho_total_direct="0.0", rho_a_total="0.0")
    for name, col in (("point", "pm_product_point"), ("lo95", "pm_product_lo"), ("hi95", "pm_product_hi")):
        r.put(name, _num(row[col]), rel, sel, col)
    rel2 = "results/v48/subtype_cad_share.csv"
    sel2 = "section=known_answer, analysis=all-cause HF product with MVMR b (shipped Figure 2), quantity=share_pct"
    ka = r.take(rel2, sel2, section="known_answer", quantity="share_pct", analysis__startswith="all-cause HF, product with MVMR b")
    cand = {n: _num(ka[n]) for n in ("point", "lo95", "hi95")}
    r.d["candidates"][rel2 + " :: " + sel2 + " (a separate Monte-Carlo re-run, 4 decimals)"] = cand
    v = r.d["values"]
    if abs(cand["point"] - v["point"]["v"]) > Q2_POINT_TOL:
        r.alert(f"the known-answer point {cand['point']} differs from the sweep's {v['point']['v']} by more than its 2-decimal rounding")
    for n in ("lo95", "hi95"):
        if abs(cand[n] - v[n]["v"]) > Q2_MC_TOL:
            r.alert(f"the known-answer {n} {cand[n]} differs from the sweep's {v[n]['v']} by more than the Monte-Carlo tolerance {Q2_MC_TOL}")
    rel3 = "figures/data/fig2_mediation.csv"
    m = r.take(rel3, "exposure=BMI", exposure="BMI")
    r.d["rounded_copies"][rel3 + " :: BMI :: pm_product,pm_lo,pm_hi"] = [_num(m["pm_product"]), _num(m["pm_lo"]), _num(m["pm_hi"])]
    if [round(v["point"]["v"]), round(v["lo95"]["v"]), round(v["hi95"]["v"])] != [_num(m["pm_product"]), _num(m["pm_lo"]), _num(m["pm_hi"])]:
        r.alert("figures/data/fig2_mediation.csv (whole-per-cent copy) is not the rounding of the full values")
    r.note("source: the shipped covariance sweep at independence (Table 1's row), written at 2 decimals; Monte-Carlo interval (200,000 draws, seed 12345, "
           "one stream across the 160 rows), so the interval is reproducible only as shipped; no fuller copy exists")
    r.note(f"second candidate: the known-answer Monte-Carlo re-run in results/v48/subtype_cad_share.csv ({cand['point']}, {cand['lo95']}-{cand['hi95']}); "
           f"agreement checked at {Q2_POINT_TOL:.3f} for the point and {Q2_MC_TOL} percentage points for the limits")
    return r.d


def _mvmr(base, qid, label, rel, model, bmi, bmi_note):
    r = Rec(base, qid, label)
    sel = f"model={model}, estimator=MVMR-IVW, exposure={bmi}"
    row = r.take(rel, sel, model=model, estimator="MVMR-IVW", exposure=bmi)
    r.row_values(row, rel, sel, ["nsnp", "n_own", "b", "se", "lo", "hi", "p", "condF_est"])
    v = r.d["values"]
    _or(r, v["b"]["v"], v["lo"]["v"], v["hi"]["v"], "the file's own lo/hi (normal, multiplicative random effects)")
    return r, row


def q3(base):
    rel = "results/v48/mvmr_eas_hf.csv"
    r, bmi = _mvmr(base, "Q3", "East Asian prespecified primary: BBJ BMI + BBJ CAD + AGEN T2D -> TPMI HF", rel, "primary", "BMI", "")
    sel = "model=primary, estimator=MVMR-IVW, exposure=CAD"
    cad = r.take(rel, sel, model="primary", estimator="MVMR-IVW", exposure="CAD")
    cols = ["condF_est", "condF_gencov0", "condF_unitvar", "condF_literal", "condF_cs-0.3", "condF_cs0", "condF_cs+0.3", "condF_min_bounded"]
    for n in cols:
        r.put("CAD_" + n, _num(cad[n]), rel, sel, n)
    r.note("headline CAD conditional F = CAD_condF_est (the estimated-covariance F that gate G2 of the prespecification names); the other columns are the covariance variants")
    return r.d


def q4(base):
    rel = "results/v48/mvmr_eas_hf.csv"
    r, _ = _mvmr(base, "Q4", "East Asian BBJ-only zero-overlap BMI + CAD -> TPMI HF (model S1)", rel, "S1_bmi_cad", "BMI", "")
    return r.d


def q5(base):
    rel = "results/v48/mvmr_koges_hf.csv"
    r, _ = _mvmr(base, "Q5", "KoGES addendum-1 conditional BMI -> TPMI HF adjusted for CAD + T2D (K_primary)", rel, "K_primary", "KBMI", "")
    sel = "model=K_primary, estimator=MVMR-IVW, exposure=CAD"
    cad = r.take(rel, sel, model="K_primary", estimator="MVMR-IVW", exposure="CAD")
    for n in ("condF_est", "condF_gencov0", "condF_min_bounded"):
        r.put("CAD_" + n, _num(cad[n]), rel, sel, n)
    r.note("condF_est on the BMI row is the BMI conditional F; the CAD conditional F is CAD_condF_est")
    return r.d


def q6(base):
    r = Rec(base, "Q6", "HF subtypes: CAD share (percent) for HFpEF and HFrEF, their difference (pp) and its P; two correlation rows")
    rel = "results/v48/subtype_cad_share.csv"
    for rho, tag in (("0.0000", "rho_0"), ("0.0523", "rho_0.0523")):
        for sub in ("HFpEF", "HFrEF"):
            sel = f"section=primary, analysis=two-step univariable IVW legs, quantity=share_pct, subtype={sub}, rho={rho}"
            row = r.take(rel, sel, section="primary", analysis__startswith="two-step univariable, IVW legs", quantity="share_pct", subtype=sub, rho=rho)
            for n in ("point", "lo95", "hi95"):
                r.put(f"{tag}.{sub}.{n}", _num(row[n]), rel, sel, n)
        sel = f"section=primary, analysis=two-step univariable IVW legs, quantity=share_diff_pp_HFrEF_minus_HFpEF, rho={rho}"
        row = r.take(rel, sel, section="primary", analysis__startswith="two-step univariable, IVW legs", quantity="share_diff_pp_HFrEF_minus_HFpEF", rho=rho)
        for n in ("point", "lo95", "hi95", "z", "p"):
            r.put(f"{tag}.diff.{n}", _num(row[n]), rel, sel, n)
        z = _num(row["z"])
        r.derive(f"{tag}.diff.p_from_z", _p_from_z(z), "two-sided normal tail of the file's z (the file's p has 3 digits)")
    # 2026-10-21 (v4.8 A3.0f, V2): labels only, no value changed. results/v48/subtype_cad_share_SPEC.txt:43-45 names the Lin-Sullivan
    # shared-control correlation (expected 0.0523) as the PRIMARY and rho = 0 as the conservative report.
    # 2026-10-22 (v4.8 A3.2f): AUTHOR DECISION. Every heart-failure subtype P value is reported at rho = 0, the share-difference P included
    # (one convention, the conservative one, already used for the eight per-exposure subtype tests); the Lin-Sullivan values are a labelled
    # sensitivity. Labels only, no value changed. Deviation D3 is appended to results/v48/subtype_cad_share_SPEC.txt.
    r.role("rho_0", "PRIMARY: rho = 0, the conservative convention used for every subtype P value in the paper (author decision 2026-10-22; "
                    "deviation appended to subtype_cad_share_SPEC.txt)")
    r.role("rho_0.0523", "labelled sensitivity: Lin-Sullivan shared-control correlation, recomputed from the case and control counts (expected 0.0523); "
                         "named primary by results/v48/subtype_cad_share_SPEC.txt:43-45 before the author decision")
    r.note("two rows, labelled in 'roles': rho = 0 is the PRIMARY (author decision 2026-10-22; deviation D3 appended to the specification note), "
           "rho = 0.0523 (Lin-Sullivan shared-control) the labelled sensitivity; the headline P is the rho = 0 one; the ancestry_bound_mc and "
           "sensitivity_aligned sections exist at rho = 0.0523 only and are reported with that label")
    return r.d


def q7(base):
    r = Rec(base, "Q7", "Staging calibration: observed concordance and attainable degree-class bounds for three stage mappings")
    rel = "results/v48/staging_degree_bounds.csv"
    for spec, name in (("S01", "primary"), ("S02", "hba1c_stage1"), ("S03", "hba1c_excluded")):
        sel = f"spec={spec}"
        row = r.take(rel, sel, spec=spec)
        for n in ("label", "stage_map", "C_min", "C_max", "C_max_given_k"):
            r.put(f"{name}.{n}", row[n], rel, sel, n)
        for n in ("n_edges", "obs_forward", "obs_cross", "obs_backward", "obs_concordance", "B_min", "B_max", "C_min_dec", "C_max_dec",
                  "k_obs", "C_max_given_k_dec"):
            r.put(f"{name}.{n}", _num(row[n]), rel, sel, n)
        f, b = _num(row["obs_forward"]), _num(row["obs_backward"])
        r.derive(f"{name}.concordance_count", f"{int(f)}/{int(f + b)}", "obs_forward / (obs_forward + obs_backward)")
        if abs(f / (f + b) - _num(row["obs_concordance"])) > 1e-6:
            r.alert(f"{name}: obs_concordance is not obs_forward/(obs_forward+obs_backward)")
    return r.d


def q8(base):
    # 2026-10-23 (v4.8 A3.6): the labels of Q8 and Q9 say Zheng 2022, the adjudicated issue year (no value changed; script 88 was re-run for its label cells only).
    r = Rec(base, "Q8", "East Asian zero-overlap SBP->CKD (OR, 95% CI), and its z against Zheng 2022's Biobank Japan arm and against Clarke 2023")
    rel = "results/network_crosscohort_bbj_tpmi.csv"
    sel = "exposure=SBP, outcome=CKD"
    row = r.take(rel, sel, exposure="SBP", outcome="CKD")
    r.row_values(row, rel, sel, ["nsnp", "ivw_b", "ivw_se", "ivw_p"])
    b, se = r.d["values"]["ivw_b"]["v"], r.d["values"]["ivw_se"]["v"]
    _or(r, b, b - Z975 * se, b + Z975 * se, "normal 95% interval, log-odds per SD SBP")
    rv = "results/v48/renal_prior_comparison_v48.csv"
    o = r.take(rv, "kind=estimate, key=ours_EAS_ZERO", kind="estimate", key="ours_EAS_ZERO")
    r.d["rounded_copies"][rv + " :: ours_EAS_ZERO :: b,se"] = [_num(o["b"]), _num(o["se"])]
    r.d["rounded_copies"][rv + " :: ours_EAS_ZERO :: or_95ci"] = o["or_95ci"]
    if abs(_num(o["b"]) - b) > 6e-7 or abs(_num(o["se"]) - se) > 6e-7:
        r.alert("renal_prior_comparison_v48.csv ours_EAS_ZERO differs from network_crosscohort_bbj_tpmi.csv beyond 6e-7: BOTH recorded")
    for key, comp, name in (("eas_vs_S10A", "ours zero-overlap minus Zheng S10A [S11 as published]", "z_vs_Zheng_BBJ"),
                            ("eas_vs_clarke", "ours zero-overlap minus Clarke 2023 per SD of 21.3 mmHg", "z_vs_Clarke")):
        sel = f"kind=comparison, key={key}, comparison={comp}"
        c = r.take(rv, sel, kind="comparison", key=key, comparison=comp)
        for n in ("b", "se"):
            r.put(f"{name}.{n}", _num(c[n]), rv, sel, n)
        bb, ss = _num(c["b"]), _num(c["se"])
        r.derive(f"{name}", bb / ss, "b / se of the comparison row (the file's z column has 4 decimals)")
        r.d["rounded_copies"][rv + f" :: {key} :: z"] = _num(c["z"])
        if abs(bb / ss - _num(c["z"])) > 6e-5:
            r.alert(f"{name}: the file's z is not b/se")
        # recomputed from the FULL-precision estimate of ours and the comparator's own row
        ck = "zheng_S10A" if key == "eas_vs_S10A" else "clarke_2023"
        e = r.take(rv, f"kind=estimate, key={ck}", kind="estimate", key=ck)
        zf = (b - _num(e["b"])) / math.sqrt(se ** 2 + _num(e["se"]) ** 2)
        r.derive(f"{name}.from_full_ours", zf, f"(ours_full_b - {ck}.b) / sqrt(ours_full_se^2 + {ck}.se^2)")
    r.note("z is the comparison row's b/se; scale of the Zheng row: per SD of 19.3 mmHg for the European rows, Takeuchi per SD for the East Asian rows (see the spec note)")
    return r.d


def q9(base):
    r = Rec(base, "Q9", "Zheng 2022 European SBP->CKD re-derived on the common per-SD (19.3 mmHg) scale: row B (headline) and row D (unit evidence)")
    rv = "results/v48/renal_prior_comparison_v48.csv"
    for tag, key, comp in (("D_rescaled_Zheng_betas", "r1_eur_recon", "D: A rescaled to per 19.3 mmHg with the R1a slope"),
                           ("B_Zheng_SNPs_Evangelou_betas", "r1_eur_recon", "B: Zheng SNPs, Evangelou betas per 19.3 mmHg"),
                           ("P2_S8_implied", "p2_s8", "POST HOC P2: Zheng S8 (CKDGen), implied per 19.3 mmHg; ours minus it")):
        sel = f"kind=comparison, key={key}, comparison={comp}"
        c = r.take(rv, sel, kind="comparison", key=key, comparison=comp)
        bb, ss = _num(c["b"]), _num(c["se"])
        r.put(f"{tag}.b", bb, rv, sel, "b")
        r.put(f"{tag}.se", ss, rv, sel, "se")
        if tag != "P2_S8_implied":
            r.derive(f"{tag}.or", math.exp(bb), "exp(b)")
            r.derive(f"{tag}.or_lo", math.exp(bb - Z975 * ss), "exp(b - 1.959964 se)")
            r.derive(f"{tag}.or_hi", math.exp(bb + Z975 * ss), "exp(b + 1.959964 se)")
    v = r.d["values"]
    if (v["D_rescaled_Zheng_betas.b"]["v"], v["D_rescaled_Zheng_betas.se"]["v"]) != (v["P2_S8_implied.b"]["v"], v["P2_S8_implied.se"]["v"]):
        r.alert("row D and the P2 row should be the same estimate and are not")
    # 2026-10-21 (v4.8 A3.0f, V2): labels only, no value changed. The author approved the recommended option (a) of reports/a2f_kidney.md:256-258:
    # cite B ("re-derived from Zheng's instruments with mmHg effects", OR 1.20) and put the unit evidence (D) in the Supplement.
    r.role("B_Zheng_SNPs_Evangelou_betas", "HEADLINE (cited): Zheng's instruments with Evangelou's mmHg-scale effects; approved option (a), "
                                           "reports/a2f_kidney.md:256-258")
    r.role("D_rescaled_Zheng_betas", "unit evidence (Supplement): Zheng's own S8 betas rescaled by the fitted unit factor; the same estimate as the P2 row")
    r.role("P2_S8_implied", "post hoc P2: the same estimate as D")
    r.note("B is the headline (author-approved option (a)); D is the unit evidence. An R/TwoSampleMR implementation of B gives a different estimate "
           "on a different instrument count: b 0.175 (se 0.085) on 239 SNPs against b 0.184 (se 0.086) on 233 here, because R uses Evangelou's alleles "
           "and so keeps six rsIDs whose S2 alleles mismatch (reports/a2f_kidney.md:130 and :185-186; G0_LOG.md, A2f-2 entry); B as cited is the "
           "233-SNP row of this file")
    return r.d


def q10(base):
    r = Rec(base, "Q10", "Unadjusted WHR->HF (log-odds per SD WHR)")
    rel = "results/v48/whr_unadj/network_whr_unadj_v48.csv"
    sel = "exposure=WHR_unadj, outcome=HF"
    row = r.take(rel, sel, exposure="WHR_unadj", outcome="HF")
    r.row_values(row, rel, sel, ["nsnp", "ivw_b", "ivw_se", "ivw_p"])
    rel2 = "results/network_whr_unadj.csv"
    c = r.take(rel2, sel, exposure="WHR_unadj", outcome="HF")
    cand = {k: _num(c[k]) for k in ("nsnp", "ivw_b", "ivw_se", "ivw_p")}
    r.d["candidates"][rel2 + " (the shipped v4.7 run)"] = cand
    v = r.d["values"]
    if cand["nsnp"] != v["nsnp"]["v"] or abs(cand["ivw_b"] - v["ivw_b"]["v"]) > 6e-7 or abs(cand["ivw_se"] - v["ivw_se"]["v"]) > 6e-7:
        r.alert("results/network_whr_unadj.csv (shipped run) differs from the v48 re-run beyond 6e-7: BOTH recorded, none chosen")
    return r.d


QUANTITIES = (q1, q2, q3, q4, q5, q6, q7, q8, q9, q10)


def derive(base):
    """{id: record} for the ten quantities, read from `base` (the build tree)."""
    return {rec["id"]: rec for rec in (q(base) for q in QUANTITIES)}


def values_digest(rec):
    """sha256 over the values and derived numbers of a record (not the flags or file names)."""
    body = {"values": {k: v["v"] for k, v in sorted(rec["values"].items())},
            "derived": {k: v["v"] for k, v in sorted(rec["derived"].items())},
            "candidates": rec["candidates"], "rounded_copies": rec["rounded_copies"]}
    if rec.get("roles"):          # 2026-10-21 (A3.0f): a label is pinned like a value; records without labels keep their earlier digest
        body["roles"] = rec["roles"]
    blob = json.dumps(body, sort_keys=True, ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def make_pins(facts):
    return {qid: {"files": rec["files"], "values_sha256": values_digest(rec)} for qid, rec in sorted(facts.items())}


def check(base, block, pins):
    """Failure strings. `block` is the v48 block as derive_facts wrote it (or None to skip that comparison); `pins` the pinned
    {id: {files, values_sha256}}. Re-reads every source from `base`."""
    fails = []
    try:
        fresh = derive(base)
    except (ValueError, KeyError, OSError) as e:
        return [f"GATE F [F44 v48 facts] a source cannot be read: {e}"]
    if sorted(pins) != sorted(fresh):
        fails.append(f"GATE F [F44 v48 facts] the pins cover {sorted(pins)}, the code derives {sorted(fresh)}")
    for qid, rec in fresh.items():
        pin = pins.get(qid)
        if not pin:
            continue
        for rel, md5 in sorted(rec["files"].items()):
            if pin["files"].get(rel) != md5:
                fails.append(f"GATE F [F44 v48 facts] {qid}: {rel} md5 {md5[:10]} differs from the pinned {str(pin['files'].get(rel))[:10]}; "
                             f"re-read the quantity and re-pin deliberately (derive_facts.py --pin-v48)")
        if sorted(pin["files"]) != sorted(rec["files"]):
            fails.append(f"GATE F [F44 v48 facts] {qid}: the pinned source files {sorted(pin['files'])} differ from the files now read {sorted(rec['files'])}")
        if values_digest(rec) != pin["values_sha256"]:
            fails.append(f"GATE F [F44 v48 facts] {qid}: the values read from the sources differ from the pinned ones")
        for a in rec["alerts"]:
            fails.append(f"GATE F [F44 v48 facts] {qid}: two copies of the number disagree: {a}")
    if block is not None:
        for qid, rec in fresh.items():
            if json.dumps(block.get(qid), sort_keys=True) != json.dumps(rec, sort_keys=True):
                fails.append(f"GATE F [F44 v48 facts] {qid}: CANONICAL_FACTS.json 'v48' differs from the sources (derive_facts.py was not re-run)")
    return fails
