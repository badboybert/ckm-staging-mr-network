# -*- coding: utf-8 -*-
"""Mutation-test ladder for verify_rebuttal_r5.py.

A check that stays green under a defect that violates it is vacuous. For every distinct check the
verifier makes, this ladder injects one targeted defect into a COPY of the letter or package that
SHOULD trip that check, runs verify_rebuttal_r5.py against the copy, and asserts THE NAMED CHECK goes
red. It then restores and moves on. Two disciplines it enforces on itself:

  * EVERY MUTATION MUST ACTUALLY CHANGE THE INPUT. A regex/edit that is a no-op (its target string
    has moved or been renamed) is refused loudly — otherwise the ladder reports a MISS that looks like
    a broken gate when the test itself is stale.
  * THE BASELINE COPY MUST BE GREEN FIRST. If the untouched temp copy is not 0-failed, the workspace
    is wrong and no mutation result can be trusted.

The verifier is pointed at the copy through CKM_R5_LETTER / CKM_R5_PKG, and CKM_R5_SKIP_RERUN makes
each of the ~30 invocations fast (qa/scan_claims re-run the real package and are irrelevant here).

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r5_mutations.py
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

import json, io, os, re, sys, shutil, tempfile, subprocess

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                # noqa: E402

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
R_PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
R_LETTER = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R5.md")

# 28 September 2026: the verifier now checks statements Round 11 retired against v4.5, the last package cut
# before Round 11 (CKM_R5_HIST), so the ladder copies the v4.5 files it reads and can mutate them
# ("hist:<rel>"). Only those files are copied: if the verifier starts reading another, the baseline crashes
# and the ladder refuses.
R_HIST = os.path.join(ROOT, "submission package v4.5")
HIST_FILES = ["01_manuscript/METHODS.md", "01_manuscript/REFERENCES_NUMBERED.md",
              "02_cover_declarations/DECLARATIONS.md", "04_supplementary/SUPPLEMENTARY_INFORMATION.md",
              "04_supplementary/Supplementary_Tables.xlsx"]

WORK = tempfile.mkdtemp(prefix="r5mut_")
TMP_PKG = os.path.join(WORK, "pkg")
TMP_HIST = os.path.join(WORK, "hist")
TMP_LETTER = os.path.join(WORK, "letter.md")
shutil.copytree(R_PKG, TMP_PKG)
for _hf in HIST_FILES:
    os.makedirs(os.path.dirname(os.path.join(TMP_HIST, _hf)), exist_ok=True)
    shutil.copy(os.path.join(R_HIST, _hf), os.path.join(TMP_HIST, _hf))
shutil.copy(R_LETTER, TMP_LETTER)


def restore(rel):
    if rel == "letter":
        shutil.copy(R_LETTER, TMP_LETTER)
    elif rel.startswith("hist:"):
        shutil.copy(os.path.join(R_HIST, rel[5:]), os.path.join(TMP_HIST, rel[5:]))
    else:
        shutil.copy(os.path.join(R_PKG, rel), os.path.join(TMP_PKG, rel))


# ---------- mutation primitives (each REFUSES a no-op) -------------------------------------------
def _sub(path, find, repl, count=0):
    t = io.open(path, encoding="utf-8").read()
    t2 = re.sub(find, repl, t, count=count)
    assert t2 != t, f"NO-OP mutation (target gone?): {find!r} in {os.path.basename(path)}"
    io.open(path, "w", encoding="utf-8").write(t2)


def L(find, repl, count=0):          # letter
    _sub(TMP_LETTER, find, repl, count)


def M(rel, find, repl, count=0):     # a text surface (.md) in the package
    _sub(os.path.join(TMP_PKG, rel), find, repl, count)


def MH(rel, find, repl, count=0):    # a text surface (.md) in the v4.5 copy the historical checks read
    _sub(os.path.join(TMP_HIST, rel), find, repl, count)


def M_append(rel, text):             # add text to a .md — trips an ABSENCE-in-ALLTXT check
    io.open(os.path.join(TMP_PKG, rel), "a", encoding="utf-8").write(text)


def Z_append(member, text):          # add text to one member of Source_Data.zip (the rest byte-copied)
    import zipfile
    p = os.path.join(TMP_PKG, "04_supplementary", "Source_Data.zip")
    with zipfile.ZipFile(p) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    assert any(i.filename == member for i, _ in items), f"NO-OP zip mutation (member gone?): {member}"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zout:
        for i, b in items:
            zout.writestr(i, b + text.encode("utf-8") if i.filename == member else b)


def M_revert(rel):                   # put the v4.5 (pre-Round-11) copy of a file back into the package
    src, dst = os.path.join(R_HIST, rel), os.path.join(TMP_PKG, rel)
    assert open(src, "rb").read() != open(dst, "rb").read(), f"NO-OP revert (v4.5 == live): {rel}"
    shutil.copy(src, dst)


def H_from_live(rel):                # put the live (Round-11) copy of a file into the v4.5 slot
    src, dst = os.path.join(R_PKG, rel), os.path.join(TMP_HIST, rel)
    assert open(src, "rb").read() != open(dst, "rb").read(), f"NO-OP hist swap (live == v4.5): {rel}"
    shutil.copy(src, dst)


def M_del(rel):
    p = os.path.join(TMP_PKG, rel)
    assert os.path.exists(p), f"NO-OP delete (already gone): {rel}"
    os.remove(p)


def X(fn, root=None):                # mutate the supplementary workbook (root: TMP_PKG, or TMP_HIST)
    import openpyxl
    p = os.path.join(root or TMP_PKG, "04_supplementary", "Supplementary_Tables.xlsx")
    wb = openpyxl.load_workbook(p)
    fn(wb)
    wb.save(p)


def _redact(wb, sheet, find, repl):  # substring-replace in every string cell; REFUSES a no-op
    hit = 0
    for ws in ([wb[sheet]] if sheet else wb.worksheets):
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and find in c.value:
                    c.value = c.value.replace(find, repl)
                    hit += 1
    assert hit, f"NO-OP workbook mutation (target gone?): {find!r} in {sheet or 'any sheet'}"


def D(rel, fn):                      # mutate a .docx
    import docx
    p = os.path.join(TMP_PKG, rel)
    d = docx.Document(p)
    fn(d)
    d.save(p)


def PDF_add(rel, text):              # insert visible text into a figure PDF (trips an ABSENCE check)
    import fitz
    p = os.path.join(TMP_PKG, rel)
    d = fitz.open(p)
    d[0].insert_text(fitz.Point(72, 72), text, fontsize=11)
    d.save(p, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    d.close()
    assert text.split()[0] in pdf_text(p), f"PDF add did not take in {rel}"


def PDF_swap(rel, src_rel):          # overwrite a PDF with another real one (trips a PRESENCE check)
    shutil.copy(os.path.join(TMP_PKG, src_rel), os.path.join(TMP_PKG, rel))


def docx_replace(d, find, repl):
    # Replace in EVERY matching paragraph, not just the first — a name or phrase recurs (the author
    # line AND the ORCID line; a term used in Results AND Methods), and a surviving copy is a MISS.
    paras = d.paragraphs + [c.paragraphs[0] for t in d.tables for r in t.rows for c in r.cells if c.paragraphs]
    hit = False
    for para in paras:
        if find in para.text:
            new = para.text.replace(find, repl)
            for r in para.runs:
                r.text = ""
            if para.runs:
                para.runs[0].text = new
            else:
                para.add_run(new)
            hit = True
    assert hit, f"NO-OP docx replace (not found): {find}"


def docx_uncantsplit(d):
    from docx.oxml.ns import qn
    hit = False
    for t in d.tables:
        if any("Additional file" in c.text for r in t.rows for c in r.cells):
            for r in t.rows:
                trPr = r._tr.find(qn("w:trPr"))
                if trPr is not None:
                    cs = trPr.find(qn("w:cantSplit"))
                    if cs is not None:
                        trPr.remove(cs)
                        hit = True
    assert hit, "NO-OP: no cantSplit found to remove"


# ---------- the ladder: (expected-failing check label, [files to restore], apply) ----------------
_ARROWS = r"body-mass index"
# ---- targets DERIVED from the live package, never typed ------------------------------------------
# Literal targets ("(99 files)", "main text **10,617**", "**52 references**") went stale as the package
# moved and made the ladder refuse. These are read at run time so they cannot drift.
_CF = json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
_MAIN, _REFS = _CF["main_text_words"], _CF["references_cited"]
_NFILES = sum(len(_f) for _r, _d, _f in os.walk(R_PKG))
_DEP = json.load(io.open(os.path.join(BASE, "manifest", "DEPOSIT.json"), encoding="utf-8"))

MUT = [
    # ---- letter-side ----
    ("§1 the letter names the package", ["letter"],
     lambda: L(r"submission package v[\d.]+", "submission package v9.9")),
    ("§1 the file count in the letter", ["letter"],
     lambda: L(rf"\({_NFILES} files\)", f"({_NFILES - 1} files)", 1)),
    ("§1 the letter's must-fix tally", ["letter"], lambda: L(r"8 of 10", "7 of 10")),
    ("§1 the letter's R1-R5 tally", ["letter"], lambda: L(r"5 of 5", "4 of 5")),
    ("§1 the letter's R6-R10 tally", ["letter"], lambda: L(r"0 of 5", "1 of 5")),
    # RETIRED 2026-09-17: the R10 dialect-count checks and the placeholder-count check were removed
    # from verify_rebuttal_r5.py in R6 (dialect harmonised; every placeholder resolved, and the Zenodo
    # DOI filled at v1.2.0). Their mutations tripped NOTHING -- a mutation for a check that no longer
    # exists reports a permanent MISS that reads as a broken gate. Removed with this record.
    ("§8 the letter does not claim a DOI is already minted", ["letter"],
     lambda: L(r"(## 1\. Summary)", r"Archived at 10.5281/zenodo.99999.\n\n\1", 1)),
    # 28 September 2026: the check was re-pointed (the pending wording is history; M8 must carry the dated
    # note that it was resolved) and renamed; the historical wording rewritten away still trips it.
    ("§8 the letter's 'pending' repository/DOI wording stands as history", ["letter"],
     lambda: L(r"inserted on issuance", "inserted eventually")),
    # 28 September 2026: new letter-side checks. The M4 range "updated" to a later workbook's heights
    # (which v4.5 never had), and the R1 note reverted to the retired "pointed from" wording.
    ("§2 M4: the letter's title-row range is what v4.5 measured", ["letter"],
     lambda: L(r"carry title rows of 44–107 pt", "carry title rows of 53–116 pt", 1)),
    ("§3 R1: the reworded staging phrase", ["letter"],
     lambda: L(r"edges ran from lower to higher stages", "edges pointed from lower to higher stages", 1)),
    ("§3 R1: the reworded MVMR phrase", ["letter"],     # the letter hard-wraps inside this quotation
     lambda: L(r"higher body mass index \(BMI\)\s+retained associations",
               "higher body mass index (BMI) was associated", 1)),
    # each dated note the verifier requires, deleted from the letter (each pattern is unique in the letter,
    # and none spans a "]" inside the note, so the non-greedy match ends at the note's own bracket)
    ("§1 the header's audit-provenance sentence carries the dated correction", ["letter"],
     lambda: L(r"(?s)\s*\[28 September 2026: correction — the 2026-08-15 audit ran on v4\.3.*?\]", "", 1)),
    ("§8 the letter's 'pending' repository/DOI wording stands as history", ["letter"],
     lambda: L(r"(?s)\n\*\*\[28 September 2026: superseded — both items were later resolved\..*?\]\*\*\n",
               "\n", 1)),
    ("§8 the letter's §7 residual items 1–2 carry the dated note", ["letter"],
     lambda: L(r"\n   \*\*\[28 September 2026: superseded — items 1 and 2 were later resolved; "
               r"see the note under M8\.\]\*\*", "", 1)),
    ("§5 the letter's confirmation-gate section carries the dated note", ["letter"],
     lambda: L(r"(?s)\n\*\*\[28 September 2026: superseded — round 6 removed the confirmation gate.*?\]\*\*",
               "", 1)),
    ("§4 the letter's Taiwan Biobank paragraph carries the dated Round-11 note", ["letter"],
     lambda: L(r"(?s)\n\*\*\[28 September 2026: superseded — Round 11 removed the Taiwan Biobank.*?\]\*\*",
               "", 1)),
    ("§7 the letter's Wei 2021 deferral carries the dated note", ["letter"],
     lambda: L(r"(?s) \*\*\[28 September 2026: superseded — the citation was later.*?\]\*\*", "", 1)),
    # ---- package .md ----
    ("§2 M1: 'largely holds' absent", ["01_manuscript/RESULTS.md"],
     lambda: M_append("01_manuscript/RESULTS.md", "\nThe architecture largely holds.\n")),
    ("§2 M5: exactly four Additional files", ["02_cover_declarations/DECLARATIONS.md"],
     lambda: M("02_cover_declarations/DECLARATIONS.md", r"Additional file 4 \|", "Additional file X |", 1)),
    ("§2 M8: the funders are named", ["02_cover_declarations/DECLARATIONS.md"],
     lambda: M("02_cover_declarations/DECLARATIONS.md", "National Science and Technology Council", "Redacted Agency")),
    ("§2 M8: the competing-interests statement is present", ["02_cover_declarations/DECLARATIONS.md"],
     lambda: M("02_cover_declarations/DECLARATIONS.md", "no competing interests", "several competing interests")),
    ("§2 M9: README names Cardiovascular Diabetology", ["README_SUBMISSION.md"],
     lambda: M("README_SUBMISSION.md", "Cardiovascular Diabetology", "Some Other Journal")),
    ("§3 R1: the reworded staging phrase", ["01_manuscript/ABSTRACT.md"],
     # round 7 tightened this clause ("pointed from" -> "ran from"); the verifier followed, the ladder had not
     lambda: M("01_manuscript/ABSTRACT.md", "25 of 27 cross-stage edges ran from lower to higher stages", "the edges were concordant")),
    # 28 September 2026: the MVMR pin (verifier §3 R1, second check) had no rung; Round 11 rewrote the
    # sentence around it ("Adiposity retained conditional associations ...; in MVMR, ...").
    ("§3 R1: the reworded MVMR phrase", ["01_manuscript/ABSTRACT.md"],
     lambda: M("01_manuscript/ABSTRACT.md", r"a 1-SD higher body mass index \(BMI\) retained associations",
               "a 1-SD higher body mass index (BMI) was associated", 1)),
    ("§3 R2: 'directed causal graph' is gone", ["01_manuscript/RESULTS.md"],
     lambda: M_append("01_manuscript/RESULTS.md", "\nWe built a directed causal graph.\n")),
    ("§3 R8: 'correlated-marker negative control' is still present", ["01_manuscript/RESULTS.md"],
     lambda: M("01_manuscript/RESULTS.md", "correlated-marker negative control", "calibration marker")),
    # 28 September 2026: Round 11 removed Taiwan Biobank, so "Taiwan Biobank is named in the Methods" was
    # split into the v4.5 statement and the live successor. Each gets its own defect: the retired clause
    # comes BACK into the live Methods, and the cohort is struck from the v4.5 copy.
    ("§4 [Round 11] Taiwan Biobank is gone from the Methods", ["01_manuscript/METHODS.md"],
     lambda: M("01_manuscript/METHODS.md", r"(TPMI \[\d+\]) and KoGES statistics",
               r"\1, Taiwan Biobank and KoGES statistics", 1)),
    ("§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the Methods", ["hist:01_manuscript/METHODS.md"],
     lambda: MH("01_manuscript/METHODS.md", r"Taiwan Biobank \[47\] and ", "", 1)),
    # 28 September 2026 (non-vacuity pass): the build's own cohort pattern is case-insensitive, and so is
    # the verifier's now -- a lowercase regression must not pass.
    ("§4 [Round 11] Taiwan Biobank is gone from the Methods", ["01_manuscript/METHODS.md"],
     lambda: M("01_manuscript/METHODS.md", r"(TPMI \[\d+\]) and KoGES statistics",
               r"\1, Taiwan biobank and KoGES statistics", 1)),
    # the other two per-file splits, each side: the live file REVERTED to v4.5 (Declarations) or its clause
    # THINNED (Supplementary Methods loses TPMI), and the v4.5 slot given the live Round-11 file
    ("§4 [Round 11] Taiwan Biobank is gone from the Declarations Availability",
     ["02_cover_declarations/DECLARATIONS.md"],
     lambda: M_revert("02_cover_declarations/DECLARATIONS.md")),
    ("§4 [Round 11] Taiwan Biobank is gone from the Supplementary Methods",
     ["04_supplementary/SUPPLEMENTARY_INFORMATION.md"],
     lambda: M("04_supplementary/SUPPLEMENTARY_INFORMATION.md", r"rather than rsID \(TPMI and the ApoB statistics\)",
               "rather than rsID (the ApoB statistics)", 1)),
    ("§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the Declarations Availability",
     ["hist:02_cover_declarations/DECLARATIONS.md"],
     lambda: H_from_live("02_cover_declarations/DECLARATIONS.md")),
    ("§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the Supplementary Methods",
     ["hist:04_supplementary/SUPPLEMENTARY_INFORMATION.md"],
     lambda: H_from_live("04_supplementary/SUPPLEMENTARY_INFORMATION.md")),
    ("§7 [v4.5, pre-Round-11] Wei 2021 was reference 47", ["hist:01_manuscript/REFERENCES_NUMBERED.md"],
     lambda: H_from_live("01_manuscript/REFERENCES_NUMBERED.md")),
    # the whole-upload check: the retired S6b label back on the figure PDF, and (separately) in a
    # Source_Data.zip member only, so the zip half of the stated scope is proven to be read
    ("§4 [Round 11] Taiwan Biobank / TWB is named in none of the", ["04_supplementary/SupplFig6.pdf"],
     lambda: PDF_add("04_supplementary/SupplFig6.pdf", "KoGES-DM->TWB-Waist")),
    ("§4 [Round 11] Taiwan Biobank / TWB is named in none of the", ["04_supplementary/Source_Data.zip"],
     lambda: Z_append("fig5_source.csv", "b,KoGES-DM->TWB-Waist (WM)\n")),
    ("§7 [v4.5, pre-Round-11] Wei 2021 was reference 47", ["01_manuscript/REFERENCES_NUMBERED.md"],
     lambda: M_append("01_manuscript/REFERENCES_NUMBERED.md",
                      "\n57. Wei CY, et al. Genetic profiles of 103,106 individuals in the Taiwan Biobank. "
                      "NPJ Genom Med. 2021.\n")),
    ("§4 the East-Asian data-access wording is calibrated", ["02_cover_declarations/DECLARATIONS.md"],
     lambda: M_append("02_cover_declarations/DECLARATIONS.md", "\nAccess required no institutional data-use agreement.\n")),
    ("§5 the Methods LLM statement names Anthropic Claude", ["01_manuscript/METHODS.md"],
     lambda: M("01_manuscript/METHODS.md", "Anthropic Claude", "an assistant")),
    # R6 removed the author-facing confirmation placeholder and the verifier replaced this check with
    # "publication-facing (confirmation instruction removed)". Mutate THAT: put the instruction back.
    ("§5 the LLM disclosure is publication-facing (R6: confirmation instruction removed)",
     ["01_manuscript/METHODS.md"],
     lambda: M_append("01_manuscript/METHODS.md",
                      "\n[AUTHOR-SUPPLIED — confirm that this statement covers every tool used.]\n")),
    ("§6 no surviving 'co-author' placeholder", ["02_cover_declarations/TITLE_PAGE.md"],
     lambda: M_append("02_cover_declarations/TITLE_PAGE.md", "\n[AUTHOR-SUPPLIED — co-author list to confirm]\n")),
    # ---- workbook (.xlsx) ----
    ("§2 M4: S14_overlap title row is expanded", ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: setattr(wb["S14_overlap"].row_dimensions[1], "height", 20))),
    ("§2 M4: revision-history phrase 'now the PRIMARY' absent", ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: wb["Contents"].append(["now the PRIMARY analysis"]))),
    # 28 September 2026: split like the Methods rung. The old one redacted cells containing "Taiwan
    # Biobank" with no no-op guard, so on v4.7 (no such cell) it would have saved an unchanged workbook.
    ("§4 [Round 11] Supplementary Table S1 carries no Taiwan Biobank or waist-circumference row",
     ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: wb["S1_data_sources"].append(
         ["Waist circumference", "Outcome (no-overlap population comparator)", "East Asian (Taiwan)",
          "Taiwan Biobank (population)", "controlled access", "80,465", "hg38",
          "Taiwan Biobank data-access statement"]))),
    ("§4 [v4.5, pre-Round-11] Supplementary Table S1 carried a Taiwan Biobank waist source row",
     ["hist:04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: _redact(wb, "S1_data_sources", "Waist circumference", "Waist"), root=TMP_HIST)),
    ("§4 [v4.5, pre-Round-11] Taiwan Biobank was named in the Supplementary Table S1",
     ["hist:04_supplementary/Supplementary_Tables.xlsx"],
     lambda: H_from_live("04_supplementary/Supplementary_Tables.xlsx")),
    # 28 September 2026 (non-vacuity pass): the retired S8 row as the build emits it with INCLUDE_TWB on,
    # label only, no note -- "TWB_WAIST", where the underscore defeats a \bTWB\b pattern
    ("§4 [Round 11] Taiwan Biobank / TWB is named in none of the", ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: wb["S8_triangulation"].append(["KoGES_DM", "TWB_WAIST", 9, -0.02, 0.04, 0.6]))),
    # the S1 note loses its controlled-access statement (the cell is unique in S1)
    ("§4 [Round 11] Taiwan Biobank is gone from the Supplementary Table S1 workbook",
     ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: _redact(wb, "S1_data_sources", "TPMI and KoGES are available under controlled access",
                                  "TPMI and KoGES are available on request"))),
    # the §0 liveness probe (re-pointed 28 September 2026): strip it from every sheet
    ("§0 the xlsx reader recovered real content", ["04_supplementary/Supplementary_Tables.xlsx"],
     lambda: X(lambda wb: _redact(wb, None, "KoGES (population)", "KoGES"))),
    # ---- title page / manuscript (.docx) ----
    ("§2 M7: 'Manuscript metrics' absent from the journal-facing title page",
     ["02_cover_declarations/TITLE_PAGE.docx"],
     lambda: D("02_cover_declarations/TITLE_PAGE.docx", lambda d: d.add_paragraph("Manuscript metrics"))),
    ("§2 M8: Son Tung Nguyen + ORCID 0009-0009-7546-7143 on the title page",
     ["02_cover_declarations/TITLE_PAGE.docx"],
     lambda: D("02_cover_declarations/TITLE_PAGE.docx", lambda d: docx_replace(d, "Son Tung Nguyen", "Author Redacted"))),
    ("§2 M6: every Additional-files row is set not to break across pages",
     ["01_manuscript/CKM_Paper4_manuscript.docx"],
     lambda: D("01_manuscript/CKM_Paper4_manuscript.docx", docx_uncantsplit)),
    # ---- figure PDFs ----
    ("§2 M2: no 'Fig 6' cross-reference on Supplementary Figure S2", ["04_supplementary/SupplFig2.pdf"],
     lambda: PDF_add("04_supplementary/SupplFig2.pdf", "Non-causal Fig 6")),
    ("§2 M3: 'Bonferroni survives' is present in full", ["04_supplementary/SupplFig6.pdf"],
     lambda: PDF_swap("04_supplementary/SupplFig6.pdf", "04_supplementary/SupplFig1.pdf")),
    # renamed in R6; the mutation already tripped the renamed check, only this label was stale
    ("§3 R7: 'qhet' relabelled 'Q-minimisation' on Figure 2 panel d", ["03_main_figures/Figure2.pdf"],
     lambda: PDF_swap("03_main_figures/Figure2.pdf", "03_main_figures/Figure1.pdf")),
    # round 7b inverted this check (the note is now ON the panel), so the defect is its absence:
    # replace Figure 1 with a figure that carries no "not comparable" note.
    ("§3 R6: the on-panel 'native units' note is on Figure 1", ["03_main_figures/Figure1.pdf"],
     lambda: PDF_swap("03_main_figures/Figure1.pdf", "03_main_figures/Figure2.pdf")),
]


def run_verifier():
    env = dict(os.environ, CKM_R5_LETTER=TMP_LETTER, CKM_R5_PKG=TMP_PKG, CKM_R5_HIST=TMP_HIST,
               CKM_R5_SKIP_RERUN="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, os.path.join(SCR, "verify_rebuttal_r5.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return (r.stdout or "") + (r.stderr or "")


def failed_labels(out):
    return set(re.findall(r"✗ FAILED: (.+?)(?:  \[|$)", out, flags=re.M))


TRIPPED, MISSED = [], []
try:
    # baseline: the untouched copy must be fully green, or nothing below can be trusted
    base = run_verifier()
    _bl = re.search(r"RESULT: (\d+) verified, (\d+) FAILED", base)
    assert _bl and _bl.group(2) == "0", "BASELINE COPY IS NOT GREEN — workspace is wrong:\n" + base[-1500:]
    print(f"baseline: {_bl.group(1)} verified, 0 FAILED (clean copy)\n")

    for label, files, apply in MUT:
        for f in files:
            restore(f)
        apply()                       # raises on a no-op mutation
        out = run_verifier()
        fl = failed_labels(out)
        hit = any(label in x for x in fl)
        (TRIPPED if hit else MISSED).append(label)
        print(("  ✓ tripped  " if hit else "  ✗ MISSED  ") + label
              + ("" if hit else f"   [failing checks were: {sorted(fl) or 'NONE'}]"))
        for f in files:               # leave the workspace clean for the next mutation
            restore(f)
finally:
    shutil.rmtree(WORK, ignore_errors=True)

print("\n" + "=" * 96)
print(f"LADDER: {len(TRIPPED)} of {len(MUT)} mutations tripped their named check")
if MISSED:
    print("\nVACUOUS OR MIS-TARGETED CHECKS (a defect that violates them did NOT make them fail):")
    for m in MISSED:
        print("  x", m)
print("=" * 96)
sys.exit(1 if MISSED else 0)
