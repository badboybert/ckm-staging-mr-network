# -*- coding: utf-8 -*-
"""verify_word.py -- the checks only Microsoft Word can answer, as a live SUITE member (v4.8 A1b, 2026-10-20).

WHY THIS EXISTS
---------------
Until v4.8 the only Word (win32com) measurements in this project lived in verify_rebuttal_r7.py. The v4.8 revision sealed
R2-R11 as history (verify_all.py HISTORY), which would have silently dropped every check the XML cannot answer:
  * the Abstract's word count BY WORD'S OWN COUNT against the journal limit (the build's two text conventions give 329
    and 344 where Word gives 349 -- one word of headroom),
  * the Research Insights table entirely on manuscript page 4 with no row split (R11's final reword pushed its last row
    to page 5 with a ~9 pt margin and only this check saw it),
  * the cover letter at one page and the title page at its pinned length (two pages since 2026-11-14),
  * (A3.3, 2026-10-22) no 'ρ = <number>' or 'P = <number> × 10<sup>' token of SUPPLEMENTARY_INFORMATION.docx broken across two lines: the A3.2f verifier
    found 'ρ = 0.052' split twice because Supplementary Methods carried ordinary spaces; W8 reads the line (and page) number of the first and of the
    last character of every such token from Word itself (wdFirstCharacterLineNumber, wdActiveEndPageNumber).
  * (A4 F1, 2026-10-24) W9's paragraph prefilter (a paragraph without rho, P or x was never read) is gone, so z / q / F / I2 / chi2 tokens are measured in every paragraph of the manuscript and the SI (W11 floors
    the new class); and W10 reads the first and the last line of every WORD of every Table 1 cell from Word, because the A3.7 column widths split every tier label mid-word ('confidenc|e').
The measures themselves are in the SHARED module ~/.claude/lib/docxcheck.py (word_measure and friends); this file only
decides what the current package must satisfy. It measures the package named by PKG_VERSION in build_submission_v1.py
(the live package, not a frozen one), so the v4.8 rebuild is judged by the same numbers.

HOW EACH CHECK IS GUARDED (tools/mutate_a30.py, groups L, P, R and T: each injects the defect a check names into a COPY, with Word-made .docx mutants for W8-W11;
scripts/verify_word_mutations.py, the v4.8 A1b ladder for W1-W7, is RETIRED since A4f: it assumed 14 ids and a package mirror without the SI, and no longer runs)
------------------------------------------------------------------------------------------------------------
  * Word never opens a shipped file: docxcheck copies it to a temp dir first, and W6 re-hashes the originals afterwards.
  * A measure Word could not take is ABSENT, never 0 (a 0 passes "<= 350"). W4b cross-checks Word's count against a
    second reader (python-docx, same paragraphs) so a Word that returns too little or too much cannot pass W4a.
  * Every page claim has a second reader: Word's own PDF export, read with PyMuPDF (W1a/W2/W3e).
  * A Word that survives the run fails W7 (and word_session itself raises WordOrphan).
  * If Word cannot run at all, every Word-dependent check FAILS. There is deliberately no skip switch: a skipped
    Word check is a check that reads clean while blind.

RESEARCH_INSIGHTS_PAGE is a PINNED LAYOUT EXPECTATION (manuscript page 4 in v4.7), not a derived fact. If a v4.8 edit
moves the table, W3a (one page, no row split) is the real defect test; W3b is the pin, and changing it is an author-visible
decision to be recorded where this constant is edited, not a way to make a red check green.

USAGE
    python scripts/verify_word.py                 # the live package; exits 1 on any failed check
    python scripts/verify_word.py --pkg <dir>     # a copy of the package layout (the mutation harness does this)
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

import argparse, hashlib, io, os, re, shutil, sys, tempfile, time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, SHARED_LIB)      # the shared checkers (same convention as gate_package.py)
import docxcheck as DC                                # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
ROOT = os.path.dirname(BASE)

_bsv = io.open(os.path.join(HERE, "build_submission_v1.py"), encoding="utf-8").read()
_pv = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, re.M)
assert _pv, "could not read PKG_VERSION from build_submission_v1.py"
PKG_VERSION = _pv.group(1)

# The journal's limit is gate_package.py's constant (Cardiovascular Diabetology: "should not exceed 350 words"); read, not typed,
# so the two gates cannot drift apart.
_gp = io.open(os.path.join(HERE, "gate_package.py"), encoding="utf-8").read()
_lim = re.search(r"^CVD_ABSTRACT_LIMIT\s*=\s*(\d+)", _gp, re.M)
assert _lim, "gate_package.py no longer defines CVD_ABSTRACT_LIMIT"
ABSTRACT_LIMIT = int(_lim.group(1))

# The cover letter is one page. The title page was one page until the authorship change of 2026-11-14 (seven authors, two notes
# under the author line, a second corresponding-author block) took it to two, with Keywords on page 2; the author accepted two
# pages that day ("Yes, re-pin to 2"). Trimming Fatumo's affiliation line and Tan's 'Additional affiliations' line, measured on a
# copy, still left two pages. A pinned layout expectation, like RESEARCH_INSIGHTS_PAGE: W1a/W1b fail if the page count moves.
PAGES_EXPECTED = {"tp": 2, "cl": 1}
RESEARCH_INSIGHTS_PAGE = 4              # pinned layout expectation, see the module docstring
TOLERANCE_WORDS = 5                     # Word vs the second reader (they agree exactly on v4.7: 349 / 349)

SI_REL = ("04_supplementary", "SUPPLEMENTARY_INFORMATION.docx")
SI_TOKEN_FLOOR = 20                     # W8a: a reader that locates fewer rho/P tokens than this in the SI is blind (the shipped SI carried 33 when A3.3 measured it: 14 rho, 19 P; the "~80" this comment held before 2026-10-23 was never measured)
_WS = r"[\s\u00a0]"                     # \s already covers U+00A0 in Python 3 str patterns; spelled out so the intent survives a flag change
SI_TOKEN_RE = re.compile(
    r"ρ" + _WS + r"*=" + _WS + r"*[−\-+]?\d+(?:[.,]\d+)*"
    r"|(?<![A-Za-z*])P" + _WS + r"*[=<>≤≥]" + _WS + r"*\d+(?:[.,]\d+)*(?:" + _WS + r"*×" + _WS + r"*10[⁻⁰¹²³⁴⁵⁶⁷⁸⁹−\-]*\d*)?"
    # 2026-10-23 (v4.8 A3.7): 'z = +0.07', 'q = 0.03', 'F = 30', 'I² = 0.97', 'χ² = 4.1' (italic or not): the same split test. The V8 verifier found z, q and I² tokens typed with plain spaces and split.
    r"|(?:(?<![A-Za-z*])[zqF](?![A-Za-z])|I²|χ²)" + _WS + r"*[=<>≤≥]" + _WS + r"*[−\-+]?\d+(?:[.,]\d+)*"
    # 2026-10-23 (v4.8 A3.4): any '<number> × 10<sup>' expression, with or without a P in front of it ('|Δβ| < 1 × 10⁻¹⁵', 'and 2.6 × 10⁻⁴ in FinnGen'). The A3.3 verifier's mutant
    # 'a plain-space 2.6 × 10⁻⁴ forced to split' passed W8b because no alternative above reached a number that is not directly after a P and a sign.
    r"|(?<![\d.,⁻⁰¹²³⁴⁵⁶⁷⁸⁹])\d+(?:[.,]\d+)*" + _WS + r"*×" + _WS + r"*10[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+")

SI_NEW_CLASS_FLOOR = 2                  # W11b (A4 F1): a reader that locates fewer z / q / F / I2 / chi2 tokens than this in the SI is blind to the class (4 measured by V9 on 2026-10-24; 12 by regex on 2026-10-25 after the Supplementary Results arrived, floor unchanged)
MS_NEW_CLASS_FLOOR = 5                  # W11a (A4 F1): the same for the manuscript (17 measured by V9 and by F1 on 2026-10-24; 2026-10-25 A5.1r B12: RE-CALIBRATED from 10 to 5 because the shorter Results moved 8 z / F tokens to the Supplementary Results: python-docx's regex finds 9 in the manuscript text and Word located 9, so a floor of 10 asked a reader that sees every token for more than exist; 5 is about half the true count, as 10 was of 17)
NEW_CLASS_RE = re.compile(r"^(?:[zqF]|I\u00b2|\u03c7\u00b2)")      # the first characters of a token of the A3.7 class (the pattern's third alternative); rho, P and 'n x 10^e' tokens never start with these
T1_WORD_FLOOR = 300                     # W10a: Table 1 words located by Word (698 measured on 2026-10-24; W10a also requires the count to equal python-docx's, so the floor only guards against a table that has shrunk away)
# a Table 1 'word' = a maximal run with no space, tab, line break, hyphen, dash or slash: Word may break a line after any of those, and the defect W10 names is a break INSIDE a run of letters or digits.
# U+00A0 stays inside the run on purpose: a non-breaking token ('z = +3.32') must also stay on one line.
T1_WORD_RE = re.compile(r"[^ \t\r\n\x07\x0b\x0c\-\u2010-\u2015/]+")
ABS_RULE_RX = re.compile(r"[Aa]bstract\s+is\s+(\d+)\s+words\s+by\s+Microsoft\s+Word's\s+counting\s+rule")      # 2026-10-29 (v4.8 A5.3, B16): the sentence README_SUBMISSION.md and AUTHOR_TODO.md state (build_submission_v1.py)
MS_TOKEN_FLOOR = 83                     # 2026-12-13 (v126/nhan1213, release v1.2.7): 85 -> 83, AT the count. The third Methods pass moved Methods statistics into the Supplementary Methods; Word located 83 tokens in the rebuilt manuscript (0 unlocated) and the document XML read without Word finds the same 83 with SI_TOKEN_RE (89 in the released v4.10 zip's manuscript). Before that, 2026-10-27 (v4.8 A5.2, B14b): 85 = 100 -> 85. Word located 85 rho / P / z / F / x 10 tokens in the A5.2 manuscript (read inside ladder rung R.4f, p_measure on a copy of the shipped .docx, 14:19; the regex over the .docx text finds the same 85); A5.2 removed about 18 Discussion tokens and the Abstract's P values (109 by regex at A5.1rf). Rounded down to a multiple of 5 it is 85, so the floor sits AT the count (a reader that misses one token fails W9a). NOT yet confirmed by a verify_word.py run: the lead's V14 pass must confirm it. W9a: a reader that locates fewer rho/P tokens than this in the MANUSCRIPT is blind (the manuscript carried 160 when A3.6 measured it, 2026-10-23, before and after the NBSP repair; 2026-10-25 A5.1r B12: RE-CALIBRATED from 100 to 65 because the shorter Results moved tokens to the Supplementary Results: Word located 105 and the regex over the text finds the same, so a floor of 100 sat at 95% of the true count; 65 is 62% of it, the ratio 100 had to 160; the blind reader of rung T.2e still locates 96); 2026-10-26 A5.1rf (m3): RESTORED to 100. The drop to 65 was unforced: the manuscript holds 109 such tokens by regex (105 when B12 measured it), so 100 is 92% of the count and 65 was a ceiling nobody needed; measured on the final manuscript of A5.1rf, not typed from the brief

FILES = {                                # key -> (path under the package, docxcheck kind)
    "tp": (("02_cover_declarations", "TITLE_PAGE.docx"), "title"),
    "cl": (("02_cover_declarations", "COVER_LETTER.docx"), "letter"),
    "ms": (("01_manuscript", "CKM_Paper4_manuscript.docx"), "manuscript"),
}


def md5f(p):
    with open(p, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def norm(s):
    """Letter-quote normal form: drop * and ** emphasis, collapse whitespace (verify_rebuttal_r7.py's)."""
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


def paras(md):
    return [p.strip() for p in re.split(r"\n\s*\n", re.sub(r"<!--.*?-->", "", md, flags=re.S)) if p.strip()]


def pdf_info(path):
    """Pages and per-page text of a PDF Word exported, from PyMuPDF. Raises if it recovers nothing."""
    import fitz
    d = fitz.open(path)
    try:
        pages = [p.get_text() for p in d]
    finally:
        d.close()
    if not pages or sum(len(t) for t in pages) < 100:
        raise DC.Blind(f"{os.path.basename(path)}: PyMuPDF recovered {sum(len(t) for t in pages)} chars from {len(pages)} pages")
    return {"pages": len(pages), "text": [norm(t) for t in pages]}


def first_page(info, needle):
    """First 1-based page whose text contains `needle` (whitespace-normalised), else None."""
    n = norm(needle)
    for i, t in enumerate(info["text"]):
        if n in t:
            return i + 1
    return None


# --------------------------------------------------------------------------- measurement
WD_ACTIVE_END_PAGE = 3                  # Range.Information(wdActiveEndPageNumber)
WD_FIRST_CHAR_LINE = 10                 # Range.Information(wdFirstCharacterLineNumber)


def si_tokens_from_doc(d):
    """Every 'rho = n' / 'P = n [x 10^e]' / 'z|q|F|I2|chi2 = n' / 'n x 10^e' token of an OPEN Word document with the (page, line) of its first and of its last character, from Word's layout.
    Returns {"tokens": [(text, (page, line), (page, line))], "unlocated": n, "paragraphs": n}. A token whose character range does not read back as the matched text is
    counted as unlocated (offsets drift after fields), never skipped silently."""
    ps = d.Paragraphs
    toks, unloc = [], 0
    n = ps.Count
    for i in range(1, n + 1):
        r = ps(i).Range
        t = r.Text
        # A4 F1 (2026-10-24): no prefilter. A3.4 skipped a paragraph holding none of 'ρ', 'P', '×', which also skipped the A3.7 class (z / q / F / I2 / chi2) in a paragraph without them
        # ('z = -21.7', p34: V9's split plain-space mutant passed verify_word 20/20). The regex runs on every paragraph's text, which the loop reads anyway; the COM calls below run only on a match.
        for m in SI_TOKEN_RE.finditer(t):
            a, b = r.Start + m.start(), r.Start + m.end()
            if d.Range(a, b).Text != m.group(0):
                unloc += 1
                continue
            first, last = d.Range(a, a + 1), d.Range(b - 1, b)
            toks.append((m.group(0), (first.Information(WD_ACTIVE_END_PAGE), first.Information(WD_FIRST_CHAR_LINE)),
                         (last.Information(WD_ACTIVE_END_PAGE), last.Information(WD_FIRST_CHAR_LINE))))
    return {"tokens": toks, "unlocated": unloc, "paragraphs": n}


def table1_words_from_doc(d):
    """Every word of every cell of Table 1 (the table whose first cell reads 'Tier') of an OPEN Word document, with the (page, line) of its first and of its last character from Word's layout.
    Returns {"words": [(text, (page, line), (page, line))], "unlocated": n, "cells": n} or {"error": ...}.
    Cost: Word answers a layout question about a table cell in about 65 ms, so the page is asked once for the first and once for the last character of each CELL (a cell that does not
    straddle two pages puts every word of it on that page) and the line twice per word; a cell that does straddle a page is asked word by word. A cell whose text does not read back
    from its character range makes every one of its words unlocated (offsets drift after fields), never silently skipped."""
    tb = next((t for t in d.Tables if t.Cell(1, 1).Range.Text.startswith("Tier")), None)
    if tb is None:
        return {"error": "Table 1 (the table whose first cell reads 'Tier') was not found"}
    words, unloc, cells = [], 0, 0
    for i in range(1, tb.Rows.Count + 1):
        for j in range(1, tb.Columns.Count + 1):
            r = tb.Cell(i, j).Range
            cells += 1
            t = r.Text
            found = list(T1_WORD_RE.finditer(t))
            if not found:
                continue
            if d.Range(r.Start, r.End).Text != t:
                unloc += len(found)
                continue
            a0, b1 = r.Start + found[0].start(), r.Start + found[-1].end()
            pg0, pg1 = d.Range(a0, a0 + 1).Information(WD_ACTIVE_END_PAGE), d.Range(b1 - 1, b1).Information(WD_ACTIVE_END_PAGE)
            for m in found:
                a, b = r.Start + m.start(), r.Start + m.end()
                first, last = d.Range(a, a + 1), d.Range(b - 1, b)
                p1, p2 = (pg0, pg0) if pg0 == pg1 else (first.Information(WD_ACTIVE_END_PAGE), last.Information(WD_ACTIVE_END_PAGE))
                words.append((m.group(0), (p1, first.Information(WD_FIRST_CHAR_LINE)), (p2, last.Information(WD_FIRST_CHAR_LINE))))
    return {"words": words, "unlocated": unloc, "cells": cells}


def table1_words_expected(path):
    """The word count of Table 1 by a second reader (python-docx on the same .docx), with the same word rule."""
    import docx as _docx
    t = next((t_ for t_ in _docx.Document(path).tables if t_.cell(0, 0).text.strip() == "Tier"), None)
    if t is None:
        return None
    return sum(len(T1_WORD_RE.findall(c.text)) for r in t.rows for c in r.cells)


def measure_si(path, table1=False):
    """Open a COPY of a supplementary-information .docx in Word and read the layout position of every rho / P / z / q / F / I2 / chi2 / 'n x 10^e' token (read-only; Word never opens the original).
    With table1=True (the manuscript) the layout position of every Table 1 word is read in the same session and returned under "table1"."""
    tmp = tempfile.mkdtemp(prefix="vword_si_")
    try:
        dst = os.path.join(tmp, "si.docx")
        shutil.copyfile(path, dst)
        with DC.word_session() as word:
            d = word.Documents.Open(os.path.abspath(dst), ReadOnly=True, AddToRecentFiles=False)
            try:
                d.Repaginate()
                out = si_tokens_from_doc(d)
                if table1:
                    out["table1"] = table1_words_from_doc(d)
                return out
            finally:
                d.Close(False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def measure(pkg):
    """Take every measurement the checks below judge. Never raises: a failure becomes m['error'] and fails the checks."""
    m = {"pkg": pkg, "error": None, "word": None, "pdf": {}, "indep": {}, "md": {}, "md5_pre": {}, "md5_post": {},
         "pids_left": None, "secs": None}
    paths = {k: os.path.join(pkg, *rel) for k, (rel, _) in FILES.items()}
    abs_md = os.path.join(pkg, "01_manuscript", "ABSTRACT.md")
    ri_md = os.path.join(pkg, "01_manuscript", "RESEARCH_INSIGHTS.md")
    try:
        m["md5_pre"] = {k: md5f(p) for k, p in paths.items()}
        a = io.open(abs_md, encoding="utf-8").read()
        full = re.search(r"##\s*FULL abstract[^\n]*\n(.*?)(?:\n---|\Z)", a, flags=re.S)
        head = re.search(r"##\s*FULL abstract[^\n]*", a)
        # 2026-10-29 (v4.8 A5.3, B16): the Abstract count by Word's rule that README_SUBMISSION.md and AUTHOR_TODO.md state (W4d). A file that is missing is an 'inputs' error (loud), a statement that is missing is [] (W4d fails).
        for _k, _rel in (("readme_abs", ("README_SUBMISSION.md",)), ("todo_abs", ("_author_todo", "AUTHOR_TODO.md"))):
            m["md"][_k] = [int(x) for x in ABS_RULE_RX.findall(io.open(os.path.join(pkg, *_rel), encoding="utf-8").read())]
        m["md"]["abs_paras"] = paras(full.group(1)) if full else []
        m["md"]["abs_heading"] = head.group(0) if head else ""
        rows = [ln for ln in io.open(ri_md, encoding="utf-8").read().split("\n")
                if ln.startswith("| ") and not re.match(r"^\|[-| ]+\|$", ln) and not ln.startswith("| Question |")]
        m["md"]["ri_questions"] = [norm(r.strip().strip("|").split("|")[0]) for r in rows]
    except Exception as exc:                                       # noqa: BLE001
        m["error"] = f"inputs: {type(exc).__name__}: {exc}"
        return m
    pids0 = DC.winword_pids()
    pdf_dir = tempfile.mkdtemp(prefix="vword_pdf_")
    t0 = time.time()
    try:
        # Only the first pages are exported: the manuscript is 67 pages and the PDF is read for page 4 alone (exporting
        # it whole took ~55 s of a 71 s run). Title page and letter are shorter than this, so they export whole; a longer
        # one still exports more than one page and W1a/W2 still see it.
        m["word"] = DC.word_measure([(k, paths[k], kind) for k, (_, kind) in FILES.items()], pdf_dir=pdf_dir,
                                    pdf_to_page=RESEARCH_INSIGHTS_PAGE + 4)
        for k, r in m["word"].items():
            m["pdf"][k] = pdf_info(r["pdf"])
    except Exception as exc:                                       # noqa: BLE001
        m["error"] = f"Word: {type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(pdf_dir, ignore_errors=True)
    m["secs"] = round(time.time() - t0, 1)
    si_path = os.path.join(pkg, *SI_REL)
    try:
        m["si_md5_pre"] = md5f(si_path)
        m["si"] = measure_si(si_path)
        m["si_md5_post"] = md5f(si_path)
    except Exception as exc:                                       # noqa: BLE001
        m["si"] = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        # A3.6 (2026-10-23): the same Word-layout read of every rho / P / '<number> x 10<exponent>' token, on a COPY of the manuscript (W9; the A3.3 verifier found
        # 5 split tokens on pp. 60-63 of it and 29 tokens typed with ordinary spaces; W8 had been written for the SI alone)
        m["ms_tok"] = measure_si(paths["ms"], table1=True)
        m["t1_expected"] = table1_words_expected(paths["ms"])
    except Exception as exc:                                       # noqa: BLE001
        m["ms_tok"] = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        p, n = DC.abstract_independent_words(paths["ms"])
        m["indep"] = {"paras": p, "words": n}
    except Exception as exc:                                       # noqa: BLE001
        m["indep"] = {"error": f"{type(exc).__name__}: {exc}"}
    m["md5_post"] = {k: md5f(p) for k, p in paths.items()}
    try:
        m["pids_left"] = sorted(DC.winword_pids() - pids0)
    except Exception as exc:                                       # noqa: BLE001
        m["pids_left"] = f"probe failed: {exc}"
    return m


# --------------------------------------------------------------------------- judgement (pure: measurements in, verdicts out)
def judge(m, abstract_limit=None, ri_page=None, pages_expected=None, tol=None):
    """[(id, ok, label, detail)] from a measurement dict. Pure, so reader failures can be injected without Word."""
    lim = ABSTRACT_LIMIT if abstract_limit is None else abstract_limit
    rip = RESEARCH_INSIGHTS_PAGE if ri_page is None else ri_page
    pexp = PAGES_EXPECTED if pages_expected is None else pages_expected
    tl = TOLERANCE_WORDS if tol is None else tol
    out = []

    def add(cid, ok, label, detail=""):
        out.append((cid, bool(ok), label, detail))

    w = m.get("word") or {}
    wk = lambda key, field: (w.get(key) or {}).get(field)        # noqa: E731
    err = m.get("error")
    nd = f"no Word measurement ({err})" if err or not w else ""     # detail used when a measure is missing

    # W1 - the title page: its pinned page count, keywords on its last page, by Word's count AND on the printed page.
    tp_pdf = m.get("pdf", {}).get("tp")
    add("W1a", wk("tp", "pages") == pexp["tp"] and tp_pdf and tp_pdf["pages"] == pexp["tp"],
        f"the title page is {pexp['tp']} page(s) by Word's count and by the printed PDF",
        nd or f"word={wk('tp', 'pages')} pdf={tp_pdf and tp_pdf['pages']}")
    add("W1b", wk("tp", "keywords_page") == pexp["tp"] and tp_pdf and first_page(tp_pdf, "Keywords") == pexp["tp"],
        f"the Keywords paragraph is on title-page page {pexp['tp']} (its last) by Word and on the printed PDF",
        nd or f"word={wk('tp', 'keywords_page')} pdf={tp_pdf and first_page(tp_pdf, 'Keywords')}")
    # W2 - the cover letter.
    cl_pdf = m.get("pdf", {}).get("cl")
    add("W2", wk("cl", "pages") == pexp["cl"] and cl_pdf and cl_pdf["pages"] == pexp["cl"],
        f"the cover letter is {pexp['cl']} page by Word's count and by the printed PDF",
        nd or f"word={wk('cl', 'pages')} pdf={cl_pdf and cl_pdf['pages']}")

    # W3 - Research Insights.
    head, tbl, rowp = wk("ms", "ri_heading_page"), wk("ms", "ri_table_pages"), wk("ms", "ri_row_pages")
    every = [head] + list(tbl or ()) + [p for r in (rowp or ()) for p in r]
    add("W3a", head is not None and tbl and rowp and len(set(every)) == 1,
        "the Research Insights heading and every row (first and last line) fall on ONE page",
        nd or f"heading={head} table={tbl} rows={rowp}")
    add("W3b", head == rip and tuple(tbl or ()) == (rip, rip),
        f"...and that page is manuscript page {rip}",
        nd or f"heading={head} table={tbl}")
    brk = wk("ms", "ri_rows_may_break")
    add("W3c", brk and not any(brk),
        "no Research Insights row may break across a page (every row cantSplit)", nd or f"may_break={brk}")
    q = m.get("md", {}).get("ri_questions") or []
    add("W3d", q and wk("ms", "ri_rows") == len(q),
        "the Research Insights table was found and has one row per question in RESEARCH_INSIGHTS.md",
        nd or f"rows={wk('ms', 'ri_rows')} questions={len(q)}")
    ms_pdf = m.get("pdf", {}).get("ms")
    pg = [first_page(ms_pdf, x) for x in q] if ms_pdf and q else []
    add("W3e", pg and all(p == rip for p in pg),
        f"the printed PDF prints every Research Insights question on page {rip} (second reader)",
        nd or f"first page of each question={pg}")

    # W4 - the Abstract's word count.
    words, indep = wk("ms", "abstract_words"), (m.get("indep") or {}).get("words")
    add("W4a", isinstance(words, int) and not isinstance(words, bool) and 0 < words <= lim,
        f"Word's own count of the four Abstract paragraphs is present and <= {lim}: {words if isinstance(words, int) and not isinstance(words, bool) else 'not measured'} words",
        nd or f"word={words!r} limit={lim}")
    add("W4b", isinstance(words, int) and isinstance(indep, int) and abs(words - indep) <= tl,
        f"...and Word's count agrees with a second reader (python-docx, same paragraphs) within {tl} words",
        nd or f"word={words!r} second_reader={indep!r} ({(m.get('indep') or {}).get('error', '')})")
    hd = m.get("md", {}).get("abs_heading", "")
    add("W4c", f"{lim}-word limit" in hd, f"ABSTRACT.md's FULL-abstract heading states the same {lim}-word limit",
        f"heading={hd!r}")
    # 2026-10-29 (v4.8 A5.3, B16): README_SUBMISSION.md and AUTHOR_TODO.md state the Abstract count by Word's rule (whitespace and en / em dashes split words; the build computes it with docxcheck.abstract_independent_words on the
    # built .docx). The package used to state its own count (317: whitespace-separated, standalone operators excluded) while Word counts 326. Exactly one statement in each file, and it equals W4a's count: a statement that is missing, repeated or stale fails.
    rs, ts = m.get("md", {}).get("readme_abs"), m.get("md", {}).get("todo_abs")
    add("W4d", isinstance(words, int) and not isinstance(words, bool) and rs == [words] and ts == [words],
        f"README_SUBMISSION.md and AUTHOR_TODO.md each state the Abstract count by Word's rule once, and it equals Word's own count of W4a ({words if isinstance(words, int) and not isinstance(words, bool) else 'not measured'} words)",
        nd or f"word={words!r} readme={rs!r} author_todo={ts!r}")
    # W5 - the paragraphs Word counted ARE the shipped ABSTRACT.md FULL paragraphs.
    wp = [norm(x) for x in (wk("ms", "abstract_paras") or [])]
    mp = [norm(x) for x in m.get("md", {}).get("abs_paras", [])]
    add("W5", wp and wp == mp, "the four paragraphs Word counted are the shipped ABSTRACT.md FULL paragraphs",
        nd or f"word={[x[:30] for x in wp]} md={[x[:30] for x in mp]}")

    # W8 - Supplementary Information: no 'rho = n' or 'P = n x 10^e' token is split across two lines (A3.3). First and last character of each token must share
    #      page AND line number. W8a is the blind-reader guard (a reader that finds no tokens would pass W8b), W8c the read-only guard for the SI file.
    si = m.get("si") or {}
    toks = si.get("tokens") or []
    add("W8a", not si.get("error") and len(toks) >= SI_TOKEN_FLOOR and si.get("unlocated") == 0,
        f"Word located the rho / P / z / q / F / I2 / chi2 / x 10 tokens of SUPPLEMENTARY_INFORMATION.docx, in every paragraph (at least {SI_TOKEN_FLOOR}, none unlocated)",
        si.get("error") or f"located={len(toks)} unlocated={si.get('unlocated')}")
    split = [t for t in toks if t[1] != t[2]]
    add("W8b", not si.get("error") and bool(toks) and not split,
        "no 'rho = n', 'P = n', 'z|q|F|I2|chi2 = n' or 'n x 10^e' token of SUPPLEMENTARY_INFORMATION.docx is split across two lines (or pages)",
        si.get("error") or "; ".join(f"{t[0]!r} p{t[1][0]} line {t[1][1]} -> p{t[2][0]} line {t[2][1]}" for t in split[:4]))
    add("W8c", bool(m.get("si_md5_pre")) and m.get("si_md5_pre") == m.get("si_md5_post"),
        "Word measured a copy: the shipped SUPPLEMENTARY_INFORMATION.docx is byte-unchanged", f"pre={m.get('si_md5_pre')} post={m.get('si_md5_post')}")

    # W9 - the MANUSCRIPT (A3.6): W8's logic on CKM_Paper4_manuscript.docx, with its own ids. W9a is the blind-reader guard, W9b the split test, W9c the typing test (a token
    #      typed with an ordinary space can break on the next edit even when it fits today). The read-only guard is W6, which hashes the manuscript before and after.
    mt = m.get("ms_tok") or {}
    mtoks = mt.get("tokens") or []
    add("W9a", not mt.get("error") and len(mtoks) >= MS_TOKEN_FLOOR and mt.get("unlocated") == 0,
        f"Word located the rho / P / z / q / F / I2 / chi2 / x 10 tokens of the manuscript, in every paragraph (at least {MS_TOKEN_FLOOR}, none unlocated): {len(mtoks)} located",
        mt.get("error") or f"located={len(mtoks)} unlocated={mt.get('unlocated')}")
    msplit = [t for t in mtoks if t[1] != t[2]]
    add("W9b", not mt.get("error") and bool(mtoks) and not msplit,
        "no 'rho = n', 'P = n', 'z|q|F|I2|chi2 = n' or 'n x 10^e' token of the manuscript is split across two lines (or pages)",
        mt.get("error") or "; ".join(f"{t[0]!r} p{t[1][0]} line {t[1][1]} -> p{t[2][0]} line {t[2][1]}" for t in msplit[:4]))
    mplain = [t for t in mtoks if " " in t[0]]
    add("W9c", not mt.get("error") and bool(mtoks) and not mplain,
        "every rho / P / z / q / F / I2 / chi2 / x 10 token of the manuscript is typed with non-breaking spaces (none with an ordinary space)",
        mt.get("error") or f"{len(mplain)} tokens with an ordinary space, e.g. " + "; ".join(f"{t[0]!r} p{t[1][0]}" for t in mplain[:4]))

    # W10 - Table 1 (A4 F1): no WORD of any cell is laid out across two lines. The A3.7 widths (Tier 10%) broke 'confidence', 'Supportive' and 'Exploratory' mid-word in Word and
    #       no check read it (S.5d counted pages only). W10a is the blind-reader guard: Word must have located exactly as many words as a second reader (python-docx) counts in the same
    #       table, none unlocated, and no fewer than the floor; W10b is the split test (first and last character on the same page and line); W10c names the cells.
    t1 = mt.get("table1") or {}
    t1w = t1.get("words") or []
    exp1 = m.get("t1_expected")
    add("W10a", not mt.get("error") and not t1.get("error") and len(t1w) >= T1_WORD_FLOOR and t1.get("unlocated") == 0 and isinstance(exp1, int) and len(t1w) == exp1,
        f"Word located every word of Table 1 (as many as python-docx counts, at least {T1_WORD_FLOOR}, none unlocated)",
        mt.get("error") or t1.get("error") or f"located={len(t1w)} unlocated={t1.get('unlocated')} second_reader={exp1!r}")
    t1split = [w_ for w_ in t1w if w_[1] != w_[2]]
    add("W10b", not mt.get("error") and not t1.get("error") and bool(t1w) and not t1split,
        "no word of any Table 1 cell is split across two lines (or pages): first and last character on the same page and line",
        mt.get("error") or t1.get("error") or f"{len(t1split)} split words, e.g. " + "; ".join(f"{w_[0]!r} p{w_[1][0]} line {w_[1][1]} -> p{w_[2][0]} line {w_[2][1]}" for w_ in t1split[:4]))

    # W11 - the A3.7 token class has its own floor (A4 F1): the W8a / W9a floors count every class together, so a reader blind to z / q / F / I2 / chi2 alone (the prefilter was one) could
    #       still clear them on the rho / P tokens.
    nm = [t for t in mtoks if NEW_CLASS_RE.match(t[0])]
    ns = [t for t in toks if NEW_CLASS_RE.match(t[0])]
    add("W11a", not mt.get("error") and len(nm) >= MS_NEW_CLASS_FLOOR,
        f"Word located at least {MS_NEW_CLASS_FLOOR} z / q / F / I2 / chi2 tokens in the manuscript (the class W9 read only in paragraphs holding a rho, a P or a x before A4)",
        mt.get("error") or f"located={len(nm)}")
    add("W11b", not si.get("error") and len(ns) >= SI_NEW_CLASS_FLOOR,
        f"Word located at least {SI_NEW_CLASS_FLOOR} z / q / F / I2 / chi2 tokens in SUPPLEMENTARY_INFORMATION.docx",
        si.get("error") or f"located={len(ns)}")

    # W6 - the verifier left the shipped files alone; W7 - and Word.
    pre, post = m.get("md5_pre") or {}, m.get("md5_post") or {}
    add("W6", pre and pre == post and len(pre) == len(FILES), "Word measured copies only: the shipped .docx files are byte-unchanged",
        f"pre={pre} post={post}")
    left = m.get("pids_left")
    add("W7", left == [] and not (err and "WordOrphan" in err),
        "no WINWORD.EXE is left running after the measurement", f"left={left!r} {err or ''}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pkg", help="package directory to measure (default: the live package named by PKG_VERSION)")
    a = ap.parse_args(argv)
    pkg = os.path.abspath(a.pkg) if a.pkg else os.path.join(ROOT, f"submission package {PKG_VERSION}")
    print(f"verify_word: package {pkg}" + ("" if not a.pkg else "  (OVERRIDE: not the live package)"))
    m = measure(pkg)
    res = judge(m)
    print(f"  Word measured {len(FILES)} documents in {m['secs']} s"
          + (f"; ERROR {m['error']}" if m["error"] else ""))
    for cid, ok, label, detail in res:
        print(("  ok   " if ok else "  FAIL ") + f"{cid}  {label}" + ("" if ok else f"  [{detail}]"))
    bad = [c for c, ok, _l, _d in res if not ok]
    print(f"WORD RESULT: {len(res) - len(bad)} verified, {len(bad)} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
