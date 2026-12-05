# -*- coding: utf-8 -*-
"""Build the Cardiovascular Diabetology "Research Insights" table, and enforce its limits.

CVD, verbatim from the Research-article guidelines: authors are encouraged to add a Research
Insights summary of under 200 words below the abstract, answering four set questions --

    What is currently known about this topic?            (max. 3 highlights)
    What is the key research question?                   (formatted as a question)
    What is new?                                         (max. 3 highlights)
    How might this study influence clinical practice?    (max. 1 highlight)

-- where "each highlight should be no more than 100 characters including spaces and punctuation",
and the whole thing is uploaded as a table.

Every limit is asserted here rather than counted by eye: the character budget is tight enough that a
one-word edit can breach it, and a breach is invisible in a rendered table.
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

import csv, hashlib, io, json, os, re, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE = P4_BASE
FIG = os.path.join(BASE, "figures")

CHAR_LIMIT = 100
WORD_LIMIT = 200

# 2026-10-23 (v4.8 A3.6): the v4.8 hierarchy -- BMI and heart failure beyond CAD in two populations first, the calibrated stage order
# second (plan v2 section 1; A0b front-matter texts). Numbers come from the CANONICAL_FACTS "v48" block (Q1/Q3 derived OR, Q2 point and
# interval); its source md5s are re-checked, and the OR strings must equal Figure 4a's, the share Figure 2c's.
_V48 = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
for _q in ("Q1", "Q2", "Q3", "Q6"):
    for _rel, _pin in _V48[_q]["files"].items():
        if _rel.startswith("figures/"):
            continue                                                         # a rounded copy: recorded by the pin, deliberately not read here
        with open(os.path.join(BASE, *_rel.split("/")), "rb") as _fh:
            if hashlib.md5(_fh.read()).hexdigest() != _pin:
                sys.exit(f"RESEARCH INSIGHTS: {_q} source {_rel} differs from its CANONICAL_FACTS pin; re-pin deliberately first")
OR_EUR = f"{_V48['Q1']['derived']['or']['v']:.2f}"
OR_EAS = f"{_V48['Q3']['derived']['or']['v']:.2f}"
OR_EAS_LO = f"{_V48['Q3']['derived']['or_lo']['v']:.2f}"      # A4f (C-03): the East Asian bullet prints its interval
OR_EAS_HI = f"{_V48['Q3']['derived']['or_hi']['v']:.2f}"
# 2026-10-25 (v4.8 A5.1, author default 5): the third 'What is new' bullet is the exploratory subtype contrast, the CAD share of BMI's heart-failure association in HFrEF against HFpEF, read from Q6
# at rho = 0 (the author's decision of 2026-10-22); it must agree with Figure 2e's data file.
SH_HFREF = f"{_V48['Q6']['values']['rho_0.HFrEF.point']['v']:.0f}"
SH_HFPEF = f"{_V48['Q6']['values']['rho_0.HFpEF.point']['v']:.0f}"
SHARE = f"{_V48['Q2']['values']['point']['v']:.0f}"
SHARE_LO = f"{_V48['Q2']['values']['lo95']['v']:.0f}"
SHARE_HI = f"{_V48['Q2']['values']['hi95']['v']:.0f}"
with open(os.path.join(FIG, "data", "fig4_a_conditional.csv"), encoding="utf-8") as _fh:
    _f4a = {r["key"]: r["or_txt"] for r in csv.DictReader(_fh)}
if not (_f4a["EUR"].startswith(OR_EUR + " (") and _f4a["EAS_primary"] == f"{OR_EAS} ({OR_EAS_LO}–{OR_EAS_HI})"):
    sys.exit("RESEARCH INSIGHTS: the OR strings differ from Figure 4a's")
with open(os.path.join(FIG, "data", "fig2_c_share.csv"), encoding="utf-8") as _fh:
    _f2c = list(csv.DictReader(_fh))
if not (len(_f2c) == 1 and (SHARE, SHARE_LO, SHARE_HI) == tuple(f"{float(_f2c[0][k]):.0f}" for k in ("point", "lo", "hi"))):
    sys.exit("RESEARCH INSIGHTS: the CAD share and its interval differ from Figure 2c's")

# 2026-11-20 (co-author comments): the known-evidence bullet takes the corresponding author's approved wording; the key question
# is aligned with the abstract aim, with 'contribution' for 'share'; the exploratory bullet says 'contribution to'. The clinical-practice highlight
# is unchanged. 'HF' is not spelled out in the known-evidence bullet because the longer form wraps it to three lines and pushes
# the box's last row onto the next page.
SECTIONS = [
    ("What is currently known about this topic?", 3, [
        "European MR studies link higher BMI to HF after accounting for CAD liability.",
        "East Asians: weaker genetic CAD–HF link; univariable BMI–HF MR reported.",
        "AHA CKM staging places adiposity before CVD, largely on observational evidence.",
    ]),
    ("What is the key research question?", 1, [
        # A5.2r (author review 2026-10-28, section 6B): the clinical question replaces the staging clause.
        "Does BMI remain linked to HF beyond CAD and T2D, and does CAD's contribution vary by HF phenotype?",
    ]),
    ("What is new?", 3, [
        # A4f (C-03, D6): the European OR is a confirmation, the new quantity is the interval on the CAD share; the East Asian bullet prints its interval; the staging bullet is the calibration finding
        # A5.2r (author review, section 6B): the East Asian extension first, then the European CAD share (no "new interval" headline;
        # the interval stays as evidence), then the exploratory subtype contrast.
        f"East Asia: BMI remained associated with HF after accounting for CAD and T2D, OR {OR_EAS} ({OR_EAS_LO}–{OR_EAS_HI}).",
        f"Europe: CAD accounted for {SHARE}% ({SHARE_LO}–{SHARE_HI}%) of the total BMI–HF association in the primary model.",
        # A5.1 (author default 5): the staging calibration leaves this slot; it is told in Table 1 and the Results. Exploratory, as the first word says.
        f"Exploratory: CAD's contribution to BMI-associated HF was larger for HFrEF ({SH_HFREF}%) than HFpEF ({SH_HFPEF}%).",
    ]),
    ("How might this study influence clinical practice?", 1, [
        # 2026-12-04 (fix1204): a practice implication of the CAD share replaces the research-priority sentence of A4f (D7).
        # 'a fifth' is guarded below SECTIONS against the derived share.
        "CAD carried a fifth of BMI's HF association, so prevention may need targets beyond CAD.",
    ]),
]
if SHARE != "20":
    sys.exit(f"RESEARCH INSIGHTS: the clinical-practice highlight says 'a fifth' but the CAD share rounds to {SHARE}%")

problems = []
for question, maxn, highlights in SECTIONS:
    if len(highlights) > maxn:
        problems.append(f"{question!r}: {len(highlights)} highlights, limit {maxn}")
    for h in highlights:
        if len(h) > CHAR_LIMIT:
            problems.append(f"highlight is {len(h)} chars (limit {CHAR_LIMIT}): {h!r}")
q = SECTIONS[1][2][0]
if not q.rstrip().endswith("?"):
    problems.append("the key research question is not formatted as a question")

# The journal asks for HIGHLIGHTS, not prose. Concatenating them into one cell kept every highlight
# under 100 characters while shipping a 265-character paragraph, which is exactly what the format
# rule exists to prevent. Each highlight is now its own bulleted line inside the cell.
rows = ["| Question | Highlights |", "|---|---|"]
for question, _maxn, highlights in SECTIONS:
    bullets = "<br>".join(f"• {h}" for h in highlights)
    rows.append(f"| **{question}** | {bullets} |")
table = "\n".join(rows)

words = len(re.sub(r"(<br>|[|*#•-])", " ", table).split())
if words >= WORD_LIMIT:
    problems.append(f"table is {words} words, limit is under {WORD_LIMIT}")

out = [
    "<!-- CKM Paper 4 — Research Insights. GENERATED by scripts/build_research_insights.py, which",
    "enforces the Cardiovascular Diabetology limits: under 200 words overall, at most 3 highlights per",
    "question (1 for clinical practice), and at most 100 characters per highlight INCLUDING spaces and",
    "punctuation. Edit the SECTIONS list in that script, not this file. -->",
    "",
    "# Research Insights",
    "",
    table,
    "",
]
# A3.6 (2026-10-23): non-breaking spaces in every P / rho / '<number> x 10<exponent>' token (lib_package.nbsp_stat_tokens); one character per space, so no limit above moves
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_package as _LP
open(os.path.join(FIG, "RESEARCH_INSIGHTS.md"), "w", encoding="utf-8").write(_LP.nbsp_stat_tokens("\n".join(out) + "\n"))

print(f"total words: {words} (limit under {WORD_LIMIT})")
for question, _m, hs in SECTIONS:
    print(f"  {question}")
    for h in hs:
        print(f"    [{len(h):3d}/{CHAR_LIMIT}] {h}")
if problems:
    print(f"\n===== RESEARCH INSIGHTS FAILED — {len(problems)} problem(s) =====")
    for p in problems:
        print("  x", p)
    sys.exit(1)
print("\n===== RESEARCH INSIGHTS WITHIN ALL CVD LIMITS =====")
