# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R5.md.

R5 responds to the round-5 FINAL PRE-SUBMISSION review (M1-M10 must-fix, R1-R10 recommended). Like
its predecessors, a response letter DESCRIBES work rather than being it, so it is not believed until
this script is green. Two inherited rules:

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Expected values are re-derived from the shipped
    package, from manifest/CANONICAL_FACTS.json, or by RE-RUNNING the gate the letter cites. Where the
    letter states a count (placeholders, R10 copy-edit occurrences, the R1-R5 / R6-R10 tallies) the
    count is PARSED from the letter and compared to the package, so "does the letter state what the
    package contains" cannot rot.
  * THE PACKAGE VERSION IS DERIVED from build_submission_v1.py — a verifier pointed at a package you
    did not just cut proves nothing.

Absence claims (M1/M2/R2-R5) are checked against the PACKAGE; the letter legitimately QUOTES the
phrases it removed, so those quotes must not be mistaken for the defect (we test SURF, never LET).
"Not applied" claims (R6-R10) are verified as still-present/absent so the letter's honesty is checked
both ways. Every check below is designed to be able to FAIL; add a mutation test before trusting it.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r5.py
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

import io, os, re, sys, json, glob, subprocess

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
FIG = os.path.join(BASE, "figures")
SCR = os.path.join(BASE, "scripts")

_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
_m = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M)
assert _m, "could not read PKG_VERSION from build_submission_v1.py"
PKG_VERSION = _m.group(1)
# LETTER and PKG are overridable so the mutation ladder (verify_rebuttal_r5_mutations.py) can point
# this verifier at a MUTATED COPY without touching the real letter or package. PKG_VERSION stays
# derived from the real builder, so the §1 version check still compares the letter to the true cut.
PKG = os.environ.get("CKM_R5_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
LETTER = os.environ.get("CKM_R5_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R5.md")
# 28 September 2026: where a later round deliberately retired a state this letter describes (Round 11
# removed the Taiwan Biobank comparator), the letter's statement is checked against HIST and the successor
# state against PKG. HIST is v4.5, the LAST PACKAGE CUT BEFORE ROUND 11 -- not the package the letter's
# audit ran on. That 2026-08-15 audit ran on v4.3 (the round-5 and round-6 reviews both name v4.3, and the
# letter's §6 counts its 101 files; v4.5 has 102), and its August bytes are not on disk: the v4.3 folder
# was rebuilt on 2026-09-17. The "v4.5" in the letter's header comment matches reconcile_letters.py's
# pre-Round-9 rule, which rewrote bare package names; the letter carries a dated correction (§1 below).
# Labels therefore say "[v4.5, pre-Round-11]", never "as audited". Overridable for the mutation ladder.
HIST = os.environ.get("CKM_R5_HIST") or os.path.join(ROOT, "submission package v4.5")

sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                # noqa: E402


def docx_text(p):
    import docx
    d = docx.Document(p)
    return "\n".join([q.text for q in d.paragraphs] +
                     [c.text for t in d.tables for r in t.rows for c in r.cells])


def xlsx_text(p):
    import openpyxl
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = "\n".join(str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                    for v in row if isinstance(v, str))
    wb.close()
    return out


LET = io.open(LETTER, encoding="utf-8").read()
SURF = {}
for p in glob.glob(os.path.join(PKG, "**", "*"), recursive=True):
    if not os.path.isfile(p):
        continue
    r = os.path.relpath(p, PKG).replace("\\", "/")
    e = os.path.splitext(p)[1].lower()
    try:
        if e in (".md", ".txt", ".csv"):
            SURF[r] = io.open(p, encoding="utf-8", errors="replace").read()
        elif e == ".docx":
            SURF[r] = docx_text(p)
        elif e == ".xlsx":
            SURF[r] = xlsx_text(p)
        elif e == ".pdf":
            SURF[r] = pdf_text(p)
    except Exception as exc:                       # a reader that dies must be loud, never skipped
        print(f"  READER FAILED on {r}: {exc}")
        raise
ALLTXT = "\n".join(SURF.values())
F = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))

# Declarations-only text (author-supplied placeholders live here + in the manuscript twin).
DECL_SCOPE = "\n".join(v for k, v in SURF.items() if k.startswith("02_cover_declarations/"))

OK, BAD = [], []


def check(label, cond, detail=""):
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  ✗ FAILED: ") + label + ("" if cond else f"  [{detail}]"))


def run(script):
    r = subprocess.run([sys.executable, os.path.join(SCR, script)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return (r.stdout or "") + (r.stderr or "")


print(f"verify_rebuttal_r5 — letter vs {os.path.basename(PKG)}")
print(f"  {len(SURF)} shipped surfaces read "
      f"({sum(1 for k in SURF if k.endswith('.pdf'))} figure PDFs, "
      f"{sum(1 for k in SURF if k.endswith('.docx'))} docx, "
      f"{sum(1 for k in SURF if k.endswith('.xlsx'))} xlsx)\n")

# ---- 0. liveness: prove the readers work before trusting a single absence claim -----------------
check("§0 the package was fully read", len(SURF) >= 60, f"{len(SURF)} text-bearing")
check("§0 the docx reader recovered real content", "Additional file" in SURF.get(
    "01_manuscript/CKM_Paper4_manuscript.docx", ""))
# 28 September 2026: the probe was "Waist circumference", whose only occurrence was the Taiwan Biobank S1
# row that Round 11 removed. A liveness probe must be a string KNOWN to be in the file, so it is now the
# KoGES population cohort cell of S1, which Round 11 left in place (§4 asserts that row separately).
check("§0 the xlsx reader recovered real content", "KoGES (population)" in SURF.get(
    "04_supplementary/Supplementary_Tables.xlsx", ""))
_pdfs = [len(v) for k, v in SURF.items() if k.endswith(".pdf")]
check("§0 every figure PDF is in the plausible 200–6,000 char band",
      _pdfs and min(_pdfs) > 200 and max(_pdfs) < 6000, f"{min(_pdfs)}–{max(_pdfs)}")

# ---- 1. package identity, parsed from the letter -----------------------------------------------
# Round 10: anchored on the **Package:** header - the statement of what SHIPS. The bare first match
# landed on a retrospective note inside the letter's own HTML comment (an audit dated 2026-08-15).
_v = re.search(r"\*\*Package:\*\* `submission package (v[\d.]+)`", LET)
check("§1 the letter names the package the build cuts", _v and _v.group(1) == PKG_VERSION,
      f"letter={_v and _v.group(1)} build={PKG_VERSION}")
_nf = re.search(r"submission package v[\d.]+` \((\d+) files\)", LET)
_actual = sum(1 for p in glob.glob(os.path.join(PKG, "**", "*"), recursive=True) if os.path.isfile(p))
check("§1 the file count in the letter matches the package",
      _nf and int(_nf.group(1)) == _actual, f"letter={_nf and _nf.group(1)} package={_actual}")
# 28 September 2026: the header comment says the 2026-08-15 audit verified "the SHIPPED submission package
# v4.5", which did not exist until September (see HIST above). That sentence is history and stays as
# written; the comment must carry the dated correction naming the package the audit actually ran on.
_hdrc = re.match(r"<!--(.*?)-->", LET, flags=re.S)
_hdrc = " ".join(_hdrc.group(1).split()) if _hdrc else ""
check("§1 the header's audit-provenance sentence carries the dated correction (the 2026-08-15 audit ran "
      "on v4.3, not v4.5)",
      "[28 September 2026: correction — the 2026-08-15 audit ran on v4.3" in _hdrc, _hdrc[-200:])

# ---- 2. MUST-FIX items M1-M10 -------------------------------------------------------------------
# M1: calibrated language — the superseded phrases are gone from the SHIPPED package.
for phr in ["largely holds", "does not manufacture", "directed causal graph"]:
    check(f"§2 M1: '{phr}' absent from every shipped file", phr not in ALLTXT)

# M2: Supplementary Figure S2 — no stale main-figure ref, no categorical annotation.
_s2 = SURF["04_supplementary/SupplFig2.pdf"]
check("§2 M2: no 'Fig 6' cross-reference on Supplementary Figure S2",
      not re.search(r"\bFig\.?\s*6\b", _s2))
check("§2 M2: no 'Non-causal' categorical annotation on S2", "Non-causal" not in _s2)

# M3: S6d legend no longer clipped — the full 'Bonferroni survives' string is present.
check("§2 M3: 'Bonferroni survives' is present in full on Supplementary Figure S6",
      "Bonferroni survives" in SURF["04_supplementary/SupplFig6.pdf"])

# M4: workbook title rows expanded (>30pt, wrapped) on the flagged sheets, no revision-history wording.
import openpyxl                                                            # noqa: E402
_wb = openpyxl.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"))
_M4_SHEETS = ["S14_overlap", "S17_HF_subtypes", "S18_WHRadjBMI", "S21_SBP_strict_primary"]
for sh in _M4_SHEETS:
    _h = _wb[sh].row_dimensions[1].height
    check(f"§2 M4: {sh} title row is expanded above the clipping 30pt", _h and _h > 30, f"height={_h}")
# 28 September 2026: the letter's "44–107 pt" was never checked, and it had gone stale: later workbook
# rebuilds re-sized these rows (v4.6 S14 157 pt; v4.7 53–116 pt). It is what the four rows measure in
# v4.5, the last package cut before Round 11 (v4.3 and v4.4 as now on disk measure the same; the August
# v4.3 bytes the audit read are gone), so it is checked THERE; the live workbook is held to the
# requirement itself (above 30 pt, the loop above). The letter's M4 paragraph must carry the dated note
# saying so, or a reader takes the range for the shipped state.
_wb45 = openpyxl.load_workbook(os.path.join(HIST, "04_supplementary", "Supplementary_Tables.xlsx"))
_h45 = [_wb45[sh].row_dimensions[1].height or 0 for sh in _M4_SHEETS]
_rng = re.search(r"carry title rows of (\d+)[–-](\d+) pt", LET)
_m4p = re.search(r"\*\*M4 — .*?(?=\n\s*\n)", LET, flags=re.S)
check("§2 M4: the letter's title-row range is what v4.5 measured, and is marked superseded",
      _rng is not None and (int(_rng.group(1)), int(_rng.group(2))) == (round(min(_h45)), round(max(_h45)))
      and _m4p is not None and "[28 September 2026: superseded" in _m4p.group(0),
      f"letter={_rng and _rng.groups()} v4.5={_h45}")
for phr in ["earlier implementation", "now the PRIMARY", "primary analysis replaces",
            "replace an earlier"]:
    check(f"§2 M4: revision-history phrase '{phr}' absent from the workbook",
          phr not in SURF["04_supplementary/Supplementary_Tables.xlsx"])

# M5: one physical file per declared Additional file — Source_Data.zip present; 4 declared.
check("§2 M5: Source_Data.zip is present in the package",
      os.path.exists(os.path.join(PKG, "04_supplementary", "Source_Data.zip")))
_ninv = len(re.findall(r"Additional file \d+\s*\|", SURF["02_cover_declarations/DECLARATIONS.md"]))
check("§2 M5: exactly four Additional files are declared", _ninv == 4, f"{_ninv} declared")

# M6: Additional-files table cannot split — every row cantSplit, header repeats.
import docx                                                                # noqa: E402
_dd = docx.Document(os.path.join(PKG, "01_manuscript", "CKM_Paper4_manuscript.docx"))
_af = next(t for t in _dd.tables
           if "Additional file" in " ".join(c.text for r in t.rows for c in r.cells))
_cant = all("cantSplit" in r._tr.xml for r in _af.rows)
_hdr = "tblHeader" in _af.rows[0]._tr.xml
check("§2 M6: every Additional-files row is set not to break across pages", _cant)
check("§2 M6: the Additional-files header row repeats", _hdr)

# M7: title page carries no internal production metrics.
_tp = SURF["02_cover_declarations/TITLE_PAGE.docx"]
for phr in ["Manuscript metrics", "short variant", "see ABSTRACT.md", "Main text total"]:
    check(f"§2 M7: '{phr}' absent from the journal-facing title page", phr not in _tp)

# M8: authors / ORCIDs / funding / competing interests filled; repo+DOI still pending.
_decl = SURF["02_cover_declarations/DECLARATIONS.md"]
for nm, orc in [("Son Tung Nguyen", "0009-0009-7546-7143"),
                ("Trang Huyen Nguyen", "0000-0002-4079-7486"),
                ("Ko-Ting Chen", "0000-0002-6795-5974"),
                ("Bertrand Chin-Ming Tan", "0000-0002-2218-7115")]:
    check(f"§2 M8: {nm} + ORCID {orc} on the title page", nm in _tp and orc in _tp)
_credit = _decl
_first_roles = "Formal analysis, Investigation, Data curation, Software, Visualization"
check("§2 M8: authors 1 and 2 (S.T.N., T.H.N.) share the first-author CRediT roles",
      "S.T.N." in _credit and "T.H.N." in _credit and _credit.count(_first_roles) >= 2)
check("§2 M8: the funders are named (NSTC + Chang Gung)",
      "National Science and Technology Council" in _decl and "Chang Gung Memorial Hospital" in _decl)
check("§2 M8: the competing-interests statement is present",
      "no competing interests" in _decl)
# R6 (2026-08-20): the repo/DOI placeholders were replaced by a truthful interim statement (finalised
# before publication); no bracketed placeholder survives in the declarations.
# 2026-09-17: superseded again. The deposit is archived (v1.2.0), so the interim wording is retired and
# the declarations must carry the REAL identifiers from manifest/DEPOSIT.json -- the concept DOI, never
# the version DOI. Asserting the old interim text would now enforce a stale placeholder.
import json as _json5
_dep5 = _json5.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                      "manifest", "DEPOSIT.json"), encoding="utf-8"))
check("§2 M8: repository/DOI carried as the archived identifiers, no placeholder (superseded R5/R6)",
      "[GitHub URL" not in DECL_SCOPE
      and "provided prior to publication" not in DECL_SCOPE
      and _dep5["concept_doi"] in DECL_SCOPE and _dep5["repository_url"] in DECL_SCOPE
      and not re.search(r"\[AUTHOR-SUPPLIED", DECL_SCOPE))

# M9: README/AUTHOR_TODO agree; README does not list journal/citation/abstract as outstanding.
_rdme = io.open(os.path.join(PKG, "README_SUBMISSION.md"), encoding="utf-8").read()
check("§2 M9: README names Cardiovascular Diabetology as selected", "Cardiovascular Diabetology" in _rdme)
check("§2 M9: README does not present journal choice as outstanding",
      not re.search(r"journal choice[^.]*outstanding|outstanding[^.]*journal choice", _rdme, re.I))

# ---- 3. RECOMMENDED items R1-R10 ----------------------------------------------------------------
_abs = SURF["01_manuscript/ABSTRACT.md"]
# R1 applied — the two rewordings are in the abstract.
# 28 September 2026: the letter's R1 bullet quoted the pre-round-7 wordings ("pointed from", "a 1-SD higher
# BMI"); it now carries a dated note quoting the shipped ones, so each pin must ALSO occur in the letter
# (whitespace-collapsed: the letter hard-wraps) -- the note cannot drift from what these checks pin.
_LETn = " ".join(LET.split())
check("§3 R1: the reworded staging phrase is in the abstract",
      # round 7 re-led the Results paragraph with adiposity and tightened this clause
      "25 of 27 cross-stage edges ran from lower to higher stages" in _abs
      and "25 of 27 cross-stage edges ran from lower to higher stages" in _LETn)
check("§3 R1: the reworded MVMR phrase is in the abstract",
      "a 1-SD higher body mass index (BMI) retained associations" in _abs
      and "a 1-SD higher body mass index (BMI) retained associations" in _LETn)
# R2-R5 applied — each targeted phrase is gone from the package.
check("§3 R2: 'directed causal graph' is gone (checked under M1 too)", "directed causal graph" not in ALLTXT)
check("§3 R3: the categorical 'does not manufacture' claim is gone", "does not manufacture" not in ALLTXT)
check("§3 R4: 'Adiposity therefore acts' is gone", "Adiposity therefore acts" not in ALLTXT)
check("§3 R5: the failed-package troubleshooting sentence is gone",
      "could not be installed" not in ALLTXT and "mr.raps" not in ALLTXT)
# R6/R7 NOT applied — the letter says so, and honesty is checked both ways.
# Round 7b: R6 applied -- Figure 1 was re-rendered for the round-7 biological/clinical review, so the
# note R5 declined "rather than re-render" now sits on the panel's axis title.
check("§3 R6: the on-panel 'native units' note is on Figure 1 (round 7b superseded R5's deferral)",
      "not comparable" in SURF["03_main_figures/Figure1.pdf"])
# R6 (2026-08-20): R7 applied — 'qhet' relabelled 'Q-minimisation' on Figure 2 panel d to match the prose.
check("§3 R7: 'qhet' relabelled 'Q-minimisation' on Figure 2 panel d (R6 superseded R5's deferral)",
      "qhet" not in SURF["03_main_figures/Figure2.pdf"].lower()
      and "q-minimisation" in SURF["03_main_figures/Figure2.pdf"].lower())
# R8 NOT applied — 'correlated-marker negative control' still used. Asserted on the Results section
# specifically (where it is used substantively): a presence check over ALLTXT is weaker — it passes on
# a stray copy in any surface, and cannot be mutation-tested by removing it from the manuscript.
check("§3 R8: 'correlated-marker negative control' is still present (not applied)",
      "correlated-marker negative control" in SURF["01_manuscript/RESULTS.md"])
# R10 NOT applied — the letter states the surviving occurrence counts; re-derive them.
_man_md = "\n".join(v for k, v in SURF.items()
                    if k.startswith("01_manuscript/") and k.endswith(".md"))
# R6 (2026-08-20): R10 applied — 'body-mass index' -> 'body mass index' and 'under-powered' ->
# 'underpowered' harmonised throughout; neither American form should remain in the manuscript.
for phr in ["body-mass index", "under-powered"]:
    _got = _man_md.count(phr)
    check(f"§3 R10: '{phr}' harmonised out of the manuscript sections (R6 superseded R5's deferral)",
          _got == 0, f"package={_got}")

# ---- 4. Taiwan Biobank consistency + data-access wording (§4) -----------------------------------
# 28 September 2026: Round 11 (review item 3, option B, author-approved) REMOVED the Taiwan Biobank
# population comparator -- its value was a typed literal from an unsaved run -- and with it every place
# that named the cohort: the S1 waist row, the Methods and Declarations clauses, the Supplementary Methods
# liftover list, and reference Wei 2021. The letter's §4 ("Taiwan Biobank is now named consistently
# across ...") therefore describes the packages from that pass until Round 11 and is checked against HIST
# (v4.5, the last of them). The live package is held to the SUCCESSOR, as a pair: the cohort is named in none of those
# places, AND each clause that used to name it still exists and still names the remaining East Asian
# controlled-access sources -- so neither a revert nor the deletion of the whole clause can pass.
def _clause(t, rx, grp=0):      # whitespace collapsed: the .md sources hard-wrap mid-name
    m = re.search(rx, t, flags=re.S)
    return " ".join(m.group(grp).split()) if m else ""


# The cohort is matched by the BUILD'S OWN pattern, lib_package.TWB_ANY_RX (case-insensitive; the name, or
# TWB as a label, including "TWB_WAIST", where the underscore defeats \b), never a local copy of it. The
# text is normalised first: a run of whitespace/hyphens becomes one "-" (if it has a hyphen, incl. U+2010/
# U+2011) or one space, so a hard-wrapped "Taiwan\nBiobank" and v4.5's "Taiwan-Biobank" both still match.
sys.path.insert(0, SCR)
import lib_package as _LP                                                  # noqa: E402


def _twb(t):
    return _LP.TWB_ANY_RX.search(
        re.sub(r"[\s‐‑-]+", lambda m: "-" if re.search(r"[‐‑-]", m.group()) else " ", t))
_CL = {  # label: (package file, clause regex, group, names the clause must still carry)
    "Methods": ("01_manuscript/METHODS.md", r"Data availability:[^.]*\.", 0, ["TPMI", "KoGES"]),
    "Declarations Availability": ("02_cover_declarations/DECLARATIONS.md",
                                  r"\*\*Availability of data and materials\.\*\*(.*?)(?:\n\s*\n|\Z)", 1,
                                  ["hum0014", "Taiwan Precision Medicine Initiative (TPMI)", "KoGES"]),
    "Supplementary Methods": ("04_supplementary/SUPPLEMENTARY_INFORMATION.md",
                              r"Datasets keyed by chromosome:position rather than rsID \(([^)]*)\)", 1, ["TPMI"]),
}
for lbl, (k, rx, g, keep) in _CL.items():
    _old = _clause(io.open(os.path.join(HIST, k), encoding="utf-8").read(), rx, g)
    _new = _clause(SURF[k], rx, g)
    check(f"§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the {lbl}", "Taiwan Biobank" in _old,
          _old[:120] or "clause not found")
    check(f"§4 [Round 11] Taiwan Biobank is gone from the {lbl}, which still names {', '.join(keep)}",
          not _twb(SURF[k]) and _new != "" and all(x in _new for x in keep),
          (_new[:160] or "clause not found") + f" | whole file names the cohort: {bool(_twb(SURF[k]))}")


# The workbook reader joins each CELL on its own line, so a same-line regex over it cannot see a row;
# scan the S1 sheet's rows directly.
def _s1_rows(wb):
    return [[c for c in row if isinstance(c, str)] for row in wb["S1_data_sources"].iter_rows(values_only=True)]


def _row_with(rows, *needles):
    return any(all(any(n in c for c in row) for n in needles) for row in rows)


_s1_45, _s1 = _s1_rows(_wb45), _s1_rows(_wb)
check("§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the Supplementary Table S1",
      _row_with(_s1_45, "Taiwan Biobank"))
check("§4 [v4.5, pre-Round-11] Supplementary Table S1 carried a Taiwan Biobank waist source row",
      _row_with(_s1_45, "Waist circumference", "Taiwan Biobank"))
check("§4 [Round 11] Taiwan Biobank is gone from the Supplementary Table S1 workbook, whose S1 note still "
      "names TPMI and KoGES as controlled access",
      not _twb(SURF["04_supplementary/Supplementary_Tables.xlsx"])
      and _row_with(_s1, "available under controlled access", "TPMI", "KoGES"))
check("§4 [Round 11] Supplementary Table S1 carries no Taiwan Biobank or waist-circumference row, and keeps "
      "its TPMI and KoGES controlled-access rows",
      not _row_with(_s1, "Taiwan Biobank") and not _row_with(_s1, "Waist circumference")
      and _row_with(_s1, "Taiwan Precision Medicine Initiative (TPMI)", "controlled access")
      and _row_with(_s1, "KoGES (population)", "controlled access"))
# The whole upload, not four files: folders 01-05 (text layers of every .md/.csv/.docx/.xlsx/.pdf) plus the
# members of Source_Data.zip. README_SUBMISSION.md is the private author README and legitimately records
# that this version does not report the comparator, so it is outside the scope, which the label states.
import zipfile                                                             # noqa: E402
_up = {k: v for k, v in SURF.items() if re.match(r"0[1-5]_", k)}
with zipfile.ZipFile(os.path.join(PKG, "04_supplementary", "Source_Data.zip")) as _z:
    _zm = [n for n in _z.namelist() if n.lower().endswith((".csv", ".md", ".txt"))]
    for _n in _zm:
        _up["Source_Data.zip:" + _n] = _z.read(_n).decode("utf-8", "replace")
_twb_hits = sorted(k for k, v in _up.items() if _twb(v))
check(f"§4 [Round 11] Taiwan Biobank / TWB is named in none of the {len(_up)} upload surfaces "
      f"(folders 01–05 + {len(_zm)} Source_Data.zip members; the private README is out of scope)",
      len(_up) >= 60 and len(_zm) >= 1 and not _twb_hits, f"{_twb_hits}")
# 28 September 2026: the letter's §7 deferred a Wei 2021 cohort-descriptor citation (true at the audit); a
# later round added it (reference 47 in v4.5) and Round 11 removed it with the comparator. The dated note
# says so; check both halves of what the note states.
_ref45 = io.open(os.path.join(HIST, "01_manuscript", "REFERENCES_NUMBERED.md"), encoding="utf-8").read()
check("§7 [v4.5, pre-Round-11] Wei 2021 was reference 47; [Round 11] no upload surface cites it",
      re.search(r"^47\. Wei CY\b", _ref45, flags=re.M) is not None
      and not any("Wei CY" in v for v in _up.values()),
      f"{[k for k, v in _up.items() if 'Wei CY' in v]}")


# 28 September 2026: each paragraph whose status a later round superseded must CARRY its dated note --
# checking a note's content against the packages says nothing if the note can be deleted and every check
# stays green, leaving the paragraph to read as present tense. Blocks are cut between fixed anchors of the
# letter, whitespace-collapsed (the letter hard-wraps).
def _let_block(start, end):     # from `start` to the next `end`, or to the end of the letter
    i = LET.find(start)
    if i < 0:
        return ""
    j = LET.find(end, i + len(start))
    return " ".join(LET[i:j if j > i else len(LET)].split())


_b4 = _let_block("**One item the review did not raise", "\n---")
check("§4 the letter's Taiwan Biobank paragraph carries the dated Round-11 note",
      "[28 September 2026: superseded — Round 11 removed the Taiwan Biobank" in _b4, _b4[-160:] or "block not found")
_b7w = _let_block("**Optional polish, deferred as non-blocking:**", "\n\n")
check("§7 the letter's Wei 2021 deferral carries the dated note that it was added, then removed",
      "Wei CY" in _b7w and "[28 September 2026: superseded — the citation was later added as reference 47" in _b7w,
      _b7w[-160:] or "block not found")
check("§4 the East-Asian data-access wording is calibrated (no 'no-DUA' claim)",
      "no institutional data-use agreement" not in ALLTXT
      and "European summary statistics are publicly available" in _decl)

# ---- 5. LLM disclosure — statement present, confirmation gate open (§5) --------------------------
_meth = SURF["01_manuscript/METHODS.md"]
check("§5 the Methods LLM statement names Anthropic Claude", "Anthropic Claude" in _meth)
# R6 (2026-08-20): the author-facing "[AUTHOR-SUPPLIED — confirm ...]" instruction was removed and the
# disclosure made publication-facing (Claude-only, author-confirmed).
check("§5 the LLM disclosure is publication-facing (R6: confirmation instruction removed)",
      "confirm that this statement covers every tool" not in _meth
      and "No AI system accessed raw data" in _meth)
# 28 September 2026: the letter's §5 still says the confirmation gate "is left in place". That was the state
# at the audit; the check above proves it is gone, so the section must carry the dated note saying so.
_b5 = _let_block("## 5. The one substantive open item", "\n---")
check("§5 the letter's confirmation-gate section carries the dated note that round 6 removed the gate",
      "left in place" in _b5 and "[28 September 2026: superseded — round 6 removed the confirmation gate" in _b5,
      _b5[-160:] or "block not found")

# ---- 6. the summary tallies and placeholder count, parsed from the letter -----------------------
_m8 = re.search(r"Must-fix \(M1[–-]M10\) closed \| (\d+) of 10", LET)
check("§1 the letter's must-fix tally (8 of 10) is stated", _m8 and int(_m8.group(1)) == 8,
      f"letter={_m8 and _m8.group(1)}")
_r15 = re.search(r"\(R1[–-]R5\) applied \| (\d+) of 5", LET)
check("§1 the letter's R1-R5 tally (5 of 5) is stated", _r15 and int(_r15.group(1)) == 5,
      f"letter={_r15 and _r15.group(1)}")
_r610 = re.search(r"\(R6[–-]R10\) applied \| (\d+) of 5", LET)
check("§1 the letter's R6-R10 tally (0 of 5) is stated", _r610 and int(_r610.group(1)) == 0,
      f"letter={_r610 and _r610.group(1)}")
# The three remaining author-supplied field TYPES, derived from the package, must equal the letter's 3.
_types = set()
if "[GitHub URL" in DECL_SCOPE:
    _types.add("repo")
if re.search(r"Zenodo \(DOI \[AUTHOR-SUPPLIED\]\)", DECL_SCOPE):
    _types.add("doi")
if "confirm that this statement covers every tool" in ALLTXT:
    _types.add("llm")
# R6 (2026-08-20): all three tracked placeholders (repo URL, Zenodo DOI, LLM confirmation) were resolved
# — repo/DOI to a truthful interim statement, the LLM disclosure finalised — so none remain in the package.
check("§6 no tracked author-supplied placeholder remains in the package (R6 resolved all three)",
      len(_types) == 0, f"package={sorted(_types)}")
# No author/funding/COI/data-access placeholder must survive (those are claimed filled).
for phr in ["co-author", "affiliation", "CRediT taxonomy", "competing interests, unless",
            "grant numbers and funders", "institutional data-use agreements"]:
    check(f"§6 no surviving '{phr}' placeholder (the letter says these are filled)",
          not re.search(r"\[AUTHOR-SUPPLIED[^\]]*" + re.escape(phr), ALLTXT, re.I))

# ---- 7. §6 — the two gates the letter makes a countable claim about are RE-RUN, not quoted -------
# The mutation ladder sets CKM_R5_SKIP_RERUN: these two re-run the REAL package (their paths are
# absolute), so they neither see the temp mutation nor need to, and skipping them keeps each of the
# ladder's ~34 verifier invocations fast.
if not os.environ.get("CKM_R5_SKIP_RERUN"):
    _qa = run("qa_manuscript.py")
    _mqa = re.search(r"QA RESULTS: (\d+) PASS, (\d+) FAIL", _qa)
    check("§6 qa_manuscript.py returns 0 FAIL, as the letter's table states",
          _mqa and _mqa.group(2) == "0", f"actual={_mqa and _mqa.groups()}")
    _sc = run("scan_claims.py")
    check("§6 scan_claims.py is clean, as the letter's table states", "CLAIM SCAN CLEAN" in _sc)

# ---- 8. the letter must not over-claim: no minted DOI, no build-tree path in reader text ---------
check("§8 the letter does not claim a DOI is already minted",
      not re.search(r"10\.\d{4,}/zenodo", LET))
# 28 September 2026: this pinned "inserted on issuance" as if the DOI were still pending, while §2 M8 above
# asserts the Declarations carry the archived concept DOI -- two checks certifying contradictory states.
# The letter's pending wording is the state at the 2026-08-15 audit and stays as written (the check above
# still forbids a DOI in the letter); M8 and the §7 residual list must each carry the dated note that the
# items were later resolved. The note's content is what §2 M8 and §5 above assert on the package.
_b8 = _let_block("**M8 — Author-supplied fields.**", "**M9 —")
check("§8 the letter's 'pending' repository/DOI wording stands as history, and M8 carries the dated note "
      "that it was resolved",
      "inserted on issuance" in _b8 and "being minted" in _b8
      and "[28 September 2026: superseded — both items were later resolved" in _b8 and "concept DOI" in _b8,
      _b8[-200:] or "block not found")
_b7r = _let_block("**Author-supplied or upload-only", "**Optional polish")
check("§8 the letter's §7 residual items 1–2 carry the dated note that they were resolved",
      "DOI being minted" in _b7r
      and "[28 September 2026: superseded — items 1 and 2 were later resolved" in _b7r,
      _b7r[-200:] or "block not found")

print("\n" + "=" * 96)
print(f"RESULT: {len(OK)} verified, {len(BAD)} FAILED")
if BAD:
    print("\nFAILED CLAIMS (the letter says something the package does not support):")
    for b in BAD:
        print("  x", b)
print("=" * 96)
sys.exit(1 if BAD else 0)
