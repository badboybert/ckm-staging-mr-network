# -*- coding: utf-8 -*-
"""prep_graphical_abstract.py -- every string and placement value of the graphical abstract, READ and asserted. v4.8 A3.6 (built), A3.7 (installed), 2026-10-23.

Writes ga_strings.csv (id, text, source, v1, v2); graphical_abstract.R only PLACES these strings and prints nothing it was not given. A number is never typed here:
each is formatted from the pinned CANONICAL_FACTS "v48" block (Q1, Q2, Q3, Q4, Q7; their source md5s are re-checked) and asserted equal to the string the main figure
that shows it prints (figures/data/fig4_a_conditional.csv, fig2_c_share.csv, fig1_calibration.csv). The words are typed; they carry no numbers beyond the '2' of 'type 2'.

  a4/b4  red bold conditional ORs        Q1 / Q3 derived or, or_lo, or_hi, 2 decimals == fig4_a_conditional.csv key EUR / EAS_primary
  a5     CAD share and interval          Q2 point, lo95, hi95, whole per cent == fig2_c_share.csv point, lo, hi
  a6     the complement                  100 - Q2 point, whole per cent; the integers of a5 and a6 must sum to 100
  b5     Biobank-Japan-only OR           Q4 derived == fig4_a_conditional.csv key EAS_zero (the zero-overlap model adjusts for CAD only, not T2D)
  b6     East Asian CAD share            results/v48/mvmr_eas_hf_mediation.txt must say 'NOT ESTIMABLE'
  c3/c4/c5 panel c placement and labels  staging_degree_null.csv S01 label_mean (grey dot, prints no number); Q7 primary.C_min_dec, C_max_dec (band); Q7 primary
                                         obs_forward / obs_cross / obs_concordance (observed tick). 27 appears only in 'observed: 25/27 = 0.926'.
  H1     title                           FRONT_MATTER.md '## Title', the part before the colon; must equal ABSTRACT.md's '**Title:**' line up to its colon.
  H1a/H1b the title on two lines         (A4f, D1) H1 cut at its single ' in ': H1a = the part before it, H1b = the rest ('in ...'); H1a + ' ' + H1b == H1. Both are drawn at 10 pt bold, no shrink.
  body   every number the picture prints must appear, at the same precision, in the manuscript body (Table 1, the figure legends or Results): lib_package.ga_body_missing, the
         one implementation gate F22b also uses. (A3.6 asked the Abstract instead; the Abstract states neither odds ratio until A5, so that half returns at A5: see gate_package.py above F22.)

Environment (all optional): CKM_GA_BASE (build tree), CKM_GA_FRONT, CKM_GA_ABSTRACT, CKM_GA_BODY_DIR (a folder holding TABLES.md, FIGURE_LEGENDS.md and RESULTS.md) to test against copies, CKM_GA_OUT (output folder).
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
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = os.environ.get("CKM_GA_BASE", P4_BASE)
FIGD = os.path.join(BASE, "figures")
V48D = os.path.join(BASE, "results", "v48")
FRONT = os.environ.get("CKM_GA_FRONT", os.path.join(FIGD, "FRONT_MATTER.md"))
ABSTRACT = os.environ.get("CKM_GA_ABSTRACT", os.path.join(FIGD, "ABSTRACT.md"))
OUT = os.environ.get("CKM_GA_OUT", os.path.join(FIGD, "data"))
BODY_DIR = os.environ.get("CKM_GA_BODY_DIR", FIGD)
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_package as LP                                                    # the one implementation of the number tokens and the body check (gate F22 uses it too)
EN, ARROW = "\u2013", "\u2192"
FAIL = []


def check(ok, msg):
    if not ok:
        FAIL.append(msg)
        print("  FAIL", msg)


def rows(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


facts = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
for q in ("Q1", "Q2", "Q3", "Q4", "Q7"):
    for rel, pin in facts[q]["files"].items():
        if rel.startswith("figures/"):
            continue                                                        # a rounded copy: recorded by the pin, deliberately not read here
        check(md5(os.path.join(BASE, *rel.split("/"))) == pin, f"{q}: {rel} md5 differs from the CANONICAL_FACTS pin")


def val(q, k):
    return facts[q]["values"][k]["v"]


def der(q, k):
    d = facts[q]["derived"][k]
    return d["v"] if isinstance(d, dict) else d


def orci(q):
    return f"{der(q, 'or'):.2f} ({der(q, 'or_lo'):.2f}{EN}{der(q, 'or_hi'):.2f})"


f4a = {r["key"]: r["or_txt"] for r in rows(os.path.join(FIGD, "data", "fig4_a_conditional.csv"))}
f2c = rows(os.path.join(FIGD, "data", "fig2_c_share.csv"))
check(len(f2c) == 1, "fig2_c_share.csv must hold exactly one row")
f2c = f2c[0]

S = []                                                                       # (id, text, source, v1, v2)


def add(i, text, source, v1="", v2=""):
    S.append((i, text, source, v1, v2))


# ---- H1 title
def title_of(path):
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^## Title\s*\n(.*?)\n\s*\n", t, flags=re.S | re.M)
    check(m is not None, f"{os.path.basename(path)}: no '## Title' block")
    return re.sub(r"\s+", " ", m.group(1).replace("**", "")).strip() if m else ""


front = title_of(FRONT)
mt = re.search(r"^\*\*Title:\*\*\s*(.+)$", open(ABSTRACT, encoding="utf-8").read(), flags=re.M)
check(mt is not None, "ABSTRACT.md has no '**Title:**' line")
abs_title = re.sub(r"\s+", " ", mt.group(1)).strip() if mt else ""
check(front == abs_title, f"FRONT_MATTER title and ABSTRACT title differ: {front!r} vs {abs_title!r}")
check(":" in front, "the title has no colon to cut at")
H1 = front.split(":")[0].strip()
add("H1", H1, "the manuscript title (title page), the part before the colon; equal to the title in the Abstract")        # journal-facing: gate D2 refuses a shipped file that names FRONT_MATTER.md
# A4f (2026-10-24, author decision D1): the locked title does not fit on one line at 10 pt, so it is drawn on two, cut at its single ' in ' (H1a | H1b); the H2a subtitle row is gone, its row carries H1b.
check(H1.count(" in ") == 1, f"the title before its colon must contain exactly one ' in ' to cut at (it has {H1.count(' in ')}): {H1!r}")
_cut = H1.find(" in ")
H1A, H1B = H1[:_cut], H1[_cut + 1:]
check(H1A + " " + H1B == H1, "H1a + ' ' + H1b must equal H1")
add("H1a", H1A, "the title up to its single ' in ' (derived from H1; first line of the header)")
add("H1b", H1B, "the rest of the title (derived from H1; second line of the header)")

# ---- panel a
or_eur = orci("Q1")
check(or_eur == f4a["EUR"], f"Europe OR {or_eur} differs from Figure 4a's {f4a['EUR']}")
add("a1", "European data", "typed words")
add("a2", "HERMES heart failure GWAS", "typed words")
add("a4", "OR " + or_eur, "results/v48/mvmr_robust_v48.csv (model HF_via_CAD, exposure BMI, estimator MVMR-IVW): exp(b), exp(lo), exp(hi), two decimals; equals figures/data/fig4_a_conditional.csv key EUR")
sh = [f"{val('Q2', k):.0f}" for k in ("point", "lo95", "hi95")]
check(sh == [f"{float(f2c[k]):.0f}" for k in ("point", "lo", "hi")], f"Q2 share {sh} differs from Figure 2c's")
add("a5", f"{sh[0]}% ({sh[1]}{EN}{sh[2]}%) attributed to CAD", "results/mediation_covariance_sensitivity.csv (exposure BMI, all three correlations 0): pm_product_point, pm_product_lo, pm_product_hi, whole per cent; equals figures/data/fig2_c_share.csv")
comp = f"{100 - val('Q2', 'point'):.0f}"
check(int(sh[0]) + int(comp) == 100, f"a5 {sh[0]} and a6 {comp} do not sum to 100")
add("a6", f"about {comp}% not attributed to CAD", "100 minus the share printed in a5, whole per cent; a5 and a6 sum to 100")
add("a6b", "in this model", "typed words (second line of a6)")

# ---- panel b
or_eas, or_zero = orci("Q3"), orci("Q4")
check(or_eas == f4a["EAS_primary"], f"East Asian OR {or_eas} differs from Figure 4a's {f4a['EAS_primary']}")
check(or_zero == f4a["EAS_zero"], f"zero-overlap OR {or_zero} differs from Figure 4a's {f4a['EAS_zero']}")
add("b1", "East Asian conditional model", "typed words")
add("b2a", f"Biobank Japan and AGEN instruments {ARROW}", "typed words")
add("b2b", "Taiwanese heart failure (TPMI)", "typed words")
add("b4", "OR " + or_eas, "results/v48/mvmr_eas_hf.csv (model primary, exposure BMI, estimator MVMR-IVW): exp(b), exp(lo), exp(hi), two decimals; equals figures/data/fig4_a_conditional.csv key EAS_primary")
add("b5a", "CAD-adjusted only, no shared participants:", "typed words (the zero-overlap model adjusts for CAD only)")
add("b5b", or_zero, "results/v48/mvmr_eas_hf.csv (model S1_bmi_cad, exposure BMI, estimator MVMR-IVW): exp(b), exp(lo), exp(hi), two decimals; equals figures/data/fig4_a_conditional.csv key EAS_zero")
check("NOT ESTIMABLE" in open(os.path.join(V48D, "mvmr_eas_hf_mediation.txt"), encoding="utf-8").read(), "mvmr_eas_hf_mediation.txt no longer says NOT ESTIMABLE")
# A5.2 (2026-10-27, B14b): wording equals Table 1 row 2's limits cell and the D2 boundary in Results; the data check above (NOT ESTIMABLE) is unchanged.
# 2026-12-13 (v126/nhan1213, release v1.2.7; the author's decision of 13 December): b6 says 'CAD share', the label Table 1 uses.
add("b6", "CAD share unresolved", "results/v48/mvmr_eas_hf_mediation.txt records that, under the analysis plan, the East Asian CAD-mediated proportion is not interpreted (NOT ESTIMABLE: the BMI->CAD path was imprecise)")
add("ab_note", "Odds ratios per SD of each population's BMI", "typed words (a scale fact)")

# ---- panel c
nul = {r["spec"]: r for r in rows(os.path.join(V48D, "staging_degree_null.csv"))}
fw, cr = int(val("Q7", "primary.obs_forward")), int(val("Q7", "primary.obs_cross"))
conc, cmin, cmax = val("Q7", "primary.obs_concordance"), val("Q7", "primary.C_min_dec"), val("Q7", "primary.C_max_dec")
check(f"{fw}/{cr}" == der("Q7", "primary.concordance_count") and abs(fw / cr - conc) < 1e-12, "Q7 forward/cross/concordance disagree")
f1c = {r["spec"]: r for r in rows(os.path.join(FIGD, "data", "fig1_calibration.csv"))}
check(abs(cmin - float(f1c["S01"]["C_min_dec"])) < 1e-12 and abs(cmax - float(f1c["S01"]["C_max_dec"])) < 1e-12 and abs(float(nul["S01"]["label_mean"]) - float(f1c["S01"]["label_mean"])) < 1e-15,
      "Q7 bounds or the label mean differ from Figure 1c's")
add("c1", "CKM stage order, European map", "typed words")
add("c2a", "share of cross-stage edges", "typed words (the denominator differs between random-label and degree-matched networks, so no count is printed)")
add("c2b", "running forward", "typed words (second line of c2a)")
add("c3", "random stage labels", "typed words; placed at results/v48/staging_degree_null.csv spec S01, label_mean (the picture prints no number for it)", f"{float(nul['S01']['label_mean']):.6f}")
add("c4", f"same connections per trait: {cmin:.3f}{EN}{cmax:.3f}", "results/v48/staging_degree_bounds.csv spec S01: C_min_dec, C_max_dec, three decimals", f"{cmin:.6f}", f"{cmax:.6f}")
add("c5", f"observed: {fw}/{cr} = {conc:.3f}", "results/v48/staging_degree_bounds.csv spec S01: obs_forward, obs_cross, obs_concordance (three decimals)", f"{conc:.6f}")
add("c6a", "Most of the excess concordance was", "typed words")
add("c6b", "reproduced by trait connectivity", "typed words")
CAPTION = ("Genetically predicted body mass index (BMI) retained a heart failure association after accounting for coronary artery disease (CAD) and type 2 diabetes liability "
           "in European and East Asian analyses.")
check(len(CAPTION.split()) <= 30, "the caption exceeds the 30 words CVD allows")
add("cap", CAPTION, "typed words; at most 30 (CVD)")

# ---- body: every number the picture prints is stated, at the same precision, in the manuscript body
body = "\n".join(open(os.path.join(BODY_DIR, f), encoding="utf-8").read() for f in LP.GA_BODY_FILES)
for i, text, *_ in S:
    for tok in LP.ga_body_missing(text, body):
        check(False, f"{i}: the number {tok!r} the picture prints is not in the manuscript body ({', '.join(LP.GA_BODY_FILES)})")

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "ga_strings.csv"), "w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["id", "text", "source", "v1", "v2"])
    w.writerows(S)
print(f"wrote {os.path.join(OUT, 'ga_strings.csv')} ({len(S)} strings; caption {len(CAPTION.split())} words)")
if FAIL:
    print(f"prep_graphical_abstract: {len(FAIL)} FAIL")
    sys.exit(1)
print("prep_graphical_abstract: all assertions hold")
