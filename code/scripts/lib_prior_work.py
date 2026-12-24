# -*- coding: utf-8 -*-
"""Prior-work numbers: the claims printed for five earlier studies are built from their recorded source values, and every other decimal or percentage in a sentence naming one of them must match a value in a shared pool (v4.8 A5.3, B16, 2026-10-29).

WHY. Section 6 of the Discussion and the Results credit Shah 2020, Lumbers 2020 (preprint), Mordi 2021, Liao 2026 and Sharma and Levin 2026 with specific numbers, and Figure 4a draws three of them. Until A5.3
nothing compared any of those numbers with the source they were read from, so a transcription slip in the prose, in the Figure 4a data or in the comparator file would have shipped as the earlier study's finding.

SOURCES (two kinds, kept apart so the report can say which is which).
  1. DATA FILES the figure is built from: figures/data/fig4_comparators.csv holds the read value and 95% CI of Lumbers (CAD-only 1.52 [1.45, 1.59]), Shah (CAD-conditioned BMI 1.5 [1.39, 1.62]) and Mordi (full model 1.50
     [1.37, 1.65]); its Lumbers `location` cell also carries two further Lumbers numbers, parsed out of the cell here: 1.38 [1.31, 1.45] for AF + CAD + T2D + SBP (the Discussion prints 1.52 to 1.38) and 1.64 unadjusted, which the Discussion prints since review1215 with the CAD-only attenuation derived from it (lib_refit_numbers.py; the source data's two copies of the comparator file also hold it; its interval, 1.58-1.70, is not pooled). figures/data/fig4_a_conditional.csv is
     what Figure 4a plots: its three comparator rows must equal the comparator file (or_, or_lo, or_hi; b, lo, hi as their logs; the printed or_txt).
  2. RECORDED CONSTANTS (RECORDED below) for the numbers that no data file of the build tree holds: the T2D values attributed to Shah and Mordi, Liao's CAD share and Sharma and Levin's share and interval. Each carries the
     document it was read from. They are typed, so ladder group AA (rung AA.3d) re-reads them from the downloaded source files (Shah Supplementary Data 10, the Sharma abstract, the Liao abstract) and fails if one differs.

THE CHECK. check_prior_work(texts, fig_dir) returns [(ok, message)]: (a) the sources parse (liveness: no source, no pass); (b) Figure 4a's three comparator rows equal the comparator file; (c) each printed claim (CLAIMS) is
present exactly once in its file, the string being BUILT from the source values; (d) CLOSED WORLD: in every sentence of every prose surface that names one of the five studies, every decimal or percentage equals a value in ONE POOL SHARED BY ALL FIVE STUDIES (every source value above except the interval of the unadjusted 1.64, rounded to the
digits printed, and the OR and 95% CI limits of every Figure 4a row, our own EUR, EAS and KoGES rows included; units are ignored and values are compared at the printed number of decimals, so a value printed with fewer digits matches more of the pool: '2%' matches 1.52 rounded), so a number that matches nothing in the pool, added or changed anywhere (Introduction, Results, Discussion, Figure 4
legend, cover letter, Research Insights, ...), is named. (d) does NOT check which study a number is credited to: a value moved from one study to another (Shah credited with our East Asian 1.72, or with Lumbers's 1.64) still passes.
Attribution is pinned only for the printed claims in (c).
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
import math
import os
import re

NAMES = ("Shah", "Lumbers", "Mordi", "Liao", "Sharma")

# (value, where it was read). Re-verified against the downloaded sources by ladder rung AA.3d.
RECORDED = {
    "shah_t2d_unconditioned": (1.05, "Shah 2020, Nat Commun 11:163 (PMID 31919418), Supplementary Data 10 (41467_2019_13690_MOESM13_ESM.xlsx), row 'Type 2 Diabetes', GSMR (outcome HF): 1.05 (1.03-1.08); "
                                     "working_notes/reports/verify_lit_named.md S1"),
    "shah_t2d_conditioned": (1.02, "same row, GSMR (outcome HF conditioned on CAD): 1.02 (0.991-1.04), P 0.192; verify_lit_named.md S1"),
    "mordi_t2d_full": (1.03, "Mordi 2021, Diabetes Care 44:1699 (PMID 34088700), Results: full model including T2D, CHD, SBP, BMI and LDL cholesterol, T2D OR 1.03 (1.00-1.06), P = 0.038; verify_lit_named.md M2"),
    "liao_vat_cad_share_pct": (12, "Liao 2026 (PMID 41630236; PMC12863865) abstract: CAD partially mediated the VAT-HF association, 'a 12% mediated effect and 88% direct effect'; verify_lit_sweep.md A3"),
    "sharma_share_pct": (8.5, "Sharma and Levin 2026 (medRxiv preprint) abstract: BMI 'only 8.5% mediation (95% CI -7.4 to 24.4%)' through T2D, SBP, HDL and TG; verify_lit_sweep.md A5"),
    "katsoulis_cad_mediated_pct": (19, "Katsoulis 2020 (medRxiv 10.1101/2020.09.23.20200360) Figure 3, MR panel (F4.large.jpg): CAD-adjusted OR 1.52 [1.45, 1.59], "
                                       "'19%' mediated on the authors' scale; read 2026-12-23. The ONE copy of this number: "
                                       "apply_p3.py and check_draft_numbers.py read it from here"),
    "sharma_lo": (-7.4, "same sentence, lower limit"),
    "sharma_hi": (24.4, "same sentence, upper limit"),
}

_LUMBERS_LOC_RX = re.compile(r"prints\s+(\d\.\d\d)\s+\((\d\.\d\d)-(\d\.\d\d)\)\s+unadjusted\s+and\s+(\d\.\d\d)\s+\((\d\.\d\d)-(\d\.\d\d)\)\s+for\s+AF\+CAD\+T2D\+SBP")
_NUM_RX = re.compile(r"(?<![\w.])[−-]?\d+\.\d+%?|(?<![\w.])\d+(?:\.\d+)?\s?%")
_NAME_RX = re.compile(r"\b(" + "|".join(NAMES) + r")\b")


def norm(t):
    """Text as compared: no-break space read as a space, U+2212 as a hyphen, white space collapsed."""
    return re.sub(r"\s+", " ", t.replace(" ", " ").replace("−", "-"))


def _rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_sources(fig_dir):
    """{'Lumbers': {value, lower, upper, all_adjusted, unadjusted}, 'Shah': {...}, 'Mordi': {...}, 'recorded': {...}} read from figures/data/fig4_comparators.csv. Raises AssertionError on a missing or ambiguous row."""
    rows = _rows(os.path.join(fig_dir, "data", "fig4_comparators.csv"))
    out = {}
    for name, prefix in (("Lumbers", "Lumbers 2020"), ("Shah", "Shah 2020"), ("Mordi", "Mordi 2021")):
        m = [r for r in rows if r["study"].startswith(prefix)]
        assert len(m) == 1, f"fig4_comparators.csv: {len(m)} rows start with {prefix!r} (need exactly 1)"
        r = m[0]
        out[name] = {"value": float(r["value"]), "lower": float(r["lower"]), "upper": float(r["upper"]), "location": r["location"]}
    lm = _LUMBERS_LOC_RX.search(" ".join(out["Lumbers"]["location"].split()))
    assert lm, "fig4_comparators.csv: the Lumbers location cell no longer carries the unadjusted and AF+CAD+T2D+SBP estimates"
    out["Lumbers"]["unadjusted"] = float(lm.group(1))
    out["Lumbers"]["all_adjusted"] = float(lm.group(4))
    out["Lumbers"]["all_adjusted_ci"] = (float(lm.group(5)), float(lm.group(6)))
    out["recorded"] = {k: v[0] for k, v in RECORDED.items()}
    return out


def fig4a_rows(fig_dir):
    return {r["key"]: r for r in _rows(os.path.join(fig_dir, "data", "fig4_a_conditional.csv"))}


def _close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def claims(src, a_rows):
    """[(id, file, label, expected string or None, why-None)] built from the source values. The strings are the manuscript's own wording with the numbers filled in from `src`."""
    L, S, M, R = src["Lumbers"], src["Shah"], src["Mordi"], src["recorded"]
    about = {round(L["value"], 1), round(S["value"], 1), round(M["value"], 1)}
    eur = float(a_rows["EUR"]["or_"])
    out = []
    if len(about) == 1:   # round 3: the citation follows a word, not the number (VERIFY_P3A Major 1)
        out.append(("P1", "RESULTS.md", "Lumbers, Shah and Mordi CAD-adjusted estimates 'about X'",
                    f"Figure 4a also shows, beside our European estimate of {eur:.2f}, earlier European CAD-adjusted estimates of about {about.copy().pop():.1f} from three studies (Lumbers et al. 2020; Shah et al. 2020; Mordi et al. 2021)"))
    else:
        out.append(("P1", "RESULTS.md", "Lumbers, Shah and Mordi CAD-adjusted estimates 'about X'", None))
    out += [
        ("P2", "DISCUSSION.md", "Lumbers 2020 unadjusted and joint-adjusted odds ratios",
         f"attenuated BMI's odds ratio from {L['unadjusted']:.2f} to {L['all_adjusted']:.2f}"),
        ("P7", "DISCUSSION.md", "Lumbers 2020 unadjusted and CAD-only odds ratios",
         f"adjustment for CAD alone lowered BMI's odds ratio from {L['unadjusted']:.2f} to {L['value']:.2f}"),
        ("P3", "DISCUSSION.md", "Shah 2020 T2D odds ratio before and after conditioning on CAD",
         f"the T2D odds ratio fell from {R['shah_t2d_unconditioned']:.2f} to {R['shah_t2d_conditioned']:.2f} after conditioning on CAD"),
        ("P4", "DISCUSSION.md", "Mordi 2021 T2D odds ratio after joint adjustment",
         f"after joint adjustment (odds ratio {R['mordi_t2d_full']:.2f})"),
        ("P5", "DISCUSSION.md", "Liao 2026 CAD share of the VAT-HF association",
         f"attributed about {R['liao_vat_cad_share_pct']:.0f}% of the HF association to CAD (Liao et al. 2026)"),
        ("P6", "DISCUSSION.md", "Sharma and Levin 2026 mediated share and interval",
         # P3a: re-keyed to the eBioMedicine draft-2 wording (the CD sentence was rewritten in apply_draft1/2).
         f"Sharma and Levin (2026) reported a joint share of {R['sharma_share_pct']:.1f}% for T2D, SBP and lipid mediators (95% CI {R['sharma_lo']:.1f} to {R['sharma_hi']:.1f}%)"),
    ]
    return out


def explained(num, src, a_rows):
    """True when the printed decimal or percentage `num` (a string from _NUM_RX, minus sign as '-') equals a value in the pool shared by all five studies: any source value rounded to the digits printed, the 95% level, or the OR or a CI limit of ANY Figure 4a row (not only the named study's). It does not check which study the number is credited to; check_prior_work (c) pins attribution for the printed claims only. Units are ignored and the comparison is at the printed number of decimals, so a coarse value ('2%') matches the rounding of an odds ratio."""
    s = num.replace(" ", "")
    pct = s.endswith("%")
    s = s.rstrip("%")
    x = float(s)
    d = len(s.split(".")[1]) if "." in s else 0
    pool = [src["Lumbers"]["value"], src["Lumbers"]["lower"], src["Lumbers"]["upper"], src["Lumbers"]["unadjusted"], src["Lumbers"]["all_adjusted"], *src["Lumbers"]["all_adjusted_ci"],
            src["Shah"]["value"], src["Shah"]["lower"], src["Shah"]["upper"], src["Mordi"]["value"], src["Mordi"]["lower"], src["Mordi"]["upper"], *src["recorded"].values()]
    pool += [float(r[c]) for r in a_rows.values() for c in ("or_", "or_lo", "or_hi")]
    # 2026-12-15 (review1215): Lumbers' CAD-only attenuation restated on this paper's log-odds scale, DERIVED from the two recorded
    # source values (1 - ln(CAD-adjusted OR) / ln(unadjusted OR), in per cent; the Discussion prints 'about 15%'), never typed.
    pool += [100 * (1 - math.log(src["Lumbers"]["value"]) / math.log(src["Lumbers"]["unadjusted"]))]
    if pct and _close(x, 95):
        return True                                                   # the confidence level of '95% CI'
    return any(_close(round(v, d), x) for v in pool)


def sentences(t):
    t = norm(t).replace("et al.", "et al\x01")
    return [s.replace("\x01", ".") for s in re.split(r"(?<=[.?!])\s+(?=[A-Z(*\[])", t)]


def check_prior_work(texts, fig_dir):
    """[(ok, message)]. `texts` is {file name: shipped text} (lib_retired.read_scan_set: the markdown surfaces); fig_dir is figures/ (or a copy)."""
    res = []
    try:
        src = load_sources(fig_dir)
        a_rows = fig4a_rows(fig_dir)
        # P3a (2026-12-23): Figure 4a's key is Katsoulis (the preprint's first author); the internal source key stays "Lumbers".
        if "Katsoulis" in a_rows and "Lumbers" not in a_rows:
            a_rows["Lumbers"] = a_rows["Katsoulis"]
        for k in ("Lumbers", "Shah", "Mordi", "EUR"):
            assert k in a_rows, f"fig4_a_conditional.csv has no row {k!r}"
    except (AssertionError, OSError, KeyError, ValueError) as e:
        return [(False, f"prior-work numbers: the source values could not be read, so nothing can be checked -- {e}")]
    res.append((True, "prior-work numbers: the recorded sources parse (fig4_comparators.csv rows for Lumbers 2020, Shah 2020 and Mordi 2021, with the Lumbers 1.64 / 1.38 cell values; %d recorded constants)" % len(src["recorded"])))

    # (b) Figure 4a data == comparator file
    bad = []
    for k in ("Lumbers", "Shah", "Mordi"):
        r, s = a_rows[k], src[k]
        for col, v in (("or_", s["value"]), ("or_lo", s["lower"]), ("or_hi", s["upper"])):
            if not _close(float(r[col]), v):
                bad.append(f"{k} {col} {r[col]} != source {v}")
        for col, v in (("b", s["value"]), ("lo", s["lower"]), ("hi", s["upper"])):
            if not _close(float(r[col]), math.log(v), 1e-9):
                bad.append(f"{k} {col} {float(r[col]):.6f} != ln(source {v})")
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", r["or_txt"])]
        if len(nums) != 3 or not all(_close(a, b) for a, b in zip(nums, (s["value"], s["lower"], s["upper"]))):
            bad.append(f"{k} printed label {r['or_txt']!r} != source {s['value']} ({s['lower']}-{s['upper']})")
    res.append((not bad, "prior-work numbers: Figure 4a data (fig4_a_conditional.csv) prints Lumbers, Shah and Mordi exactly as the comparator file records them (OR, 95% CI, their logs and the printed label)"
                + (" -- WRONG " + "; ".join(bad[:4]) if bad else "")))

    # (c) the printed claims
    for cid, fname, label, want in claims(src, a_rows):
        if want is None:
            res.append((False, f"prior-work number {cid} ({fname}, {label}): the three source values do not round to one common figure, so 'about X' cannot be true"))
            continue
        t = norm(texts.get(fname, ""))
        n = t.count(want)
        res.append((n == 1 and bool(t), f"prior-work number {cid} ({fname}, {label}) equals its source: the text prints {want!r} exactly once"
                    + ("" if n == 1 and t else f" -- found {n}x" if t else " -- the file was not read")))

    # (d) closed world
    unexplained = []
    seen_sentences = 0
    for fname, tx in sorted(texts.items()):
        if not fname.endswith(".md") or not tx:
            continue
        for s in sentences(tx):
            if not _NAME_RX.search(s):
                continue
            seen_sentences += 1
            for num in _NUM_RX.findall(s):
                if not explained(num, src, a_rows):
                    unexplained.append(f"{fname}: {num.strip()} in '{s[:110]}'")
    res.append((not unexplained and seen_sentences >= 8,
                f"prior-work numbers: every decimal and percentage in the {seen_sentences} sentences that name Shah, Lumbers, Mordi, Liao or Sharma matches a value in the pool shared by the five studies (the source values and every Figure 4a row); attribution to a study is checked only for the pinned claims P1-P6 (at least 8 such sentences read)"
                + (" -- UNEXPLAINED " + "; ".join(unexplained[:3]) if unexplained else "")))
    return res
