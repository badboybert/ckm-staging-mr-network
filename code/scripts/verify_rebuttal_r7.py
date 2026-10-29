# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R7.md.

R7 responds to the round-7 biological and clinical pre-submission review of package v4.3
(17 September 2026). The revision is frozen as the package named by PKG_VERSION. Same inherited rules
as verify_rebuttal_r6.py, plus the ones this round needed:

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Counts stated in the letter are PARSED from the letter
    and compared with manifest/CANONICAL_FACTS.json AND with an independent recount of the shipped
    files; analysis numbers are re-derived from results/ (the kidney interaction is recomputed from
    renal_contrast.csv, not only read from renal_interaction.csv).
  * THE PACKAGE VERSION IS DERIVED from build_submission_v1.py; the PREVIOUS version is derived from
    the review's own "Package reviewed:" line, never from the letter.
  * ABSENCE CLAIMS ARE CHECKED AGAINST THE PACKAGE, never the letter (which legitimately quotes the
    phrases it removed), and every absence check is paired with a PRESENCE check on the previous
    package, so a blind reader cannot pass it.
  * CROSS-REPRESENTATION. Figure claims are read from the PDF glyph trace (positions, fonts, drawn
    vector shapes), page claims from Microsoft Word's own pagination of COPIES of the shipped .docx,
    registry claims from live PubMed and Crossref, deposit claims from git (read-only, no index lock).
  * SCRIPTS THAT WRITE INTO THE BUILD TREE (qa_manuscript.py -> build_numbered_refs.py; gate_package.py
    -> derive_facts.py; verify_rebuttal_r4/r5 -> qa_manuscript.py) are NEVER run in place: they run in
    a throw-away SANDBOX copy whose path literals are rewritten, the verifier refuses to run a script
    that still names the real tree, and it asserts afterwards that nothing in the real tree changed.

Environment overrides (for the mutation ladder, which must point this at COPIES):
  CKM_R7_PKG     the package folder (the archive is looked for next to it, as
                 CKM_Paper4_submission_package_<version>.zip)
  CKM_R7_LETTER  the letter
  CKM_R7_REPO    the deposit clone (read with git only)
  CKM_R7_SKIP_RERUN  skip the slow live re-runs (sandbox scripts, Word, refcheck). They are reported
                 as SKIPPED, never as verified, and the run then says it is NOT a full verification.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r7.py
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

import io, os, re, sys, json, glob, csv, math, hashlib, zipfile, shutil, subprocess, tempfile, time
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
RES = os.path.join(BASE, "results")

_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
_m = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M)
assert _m, "could not read PKG_VERSION from build_submission_v1.py"
PKG_VERSION = _m.group(1)
PKG = os.environ.get("CKM_R7_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
LETTER = os.environ.get("CKM_R7_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R7.md")
REPO = os.environ.get("CKM_R7_REPO") or os.path.join(ROOT, "repo")
ZIP = os.path.join(os.path.dirname(os.path.abspath(PKG)), f"CKM_Paper4_submission_package_{PKG_VERSION}.zip")
SKIP_RERUN = bool(os.environ.get("CKM_R7_SKIP_RERUN"))
_rv = glob.glob(os.path.join(ROOT, "CKM_Paper4_round7_biological_clinical_presubmission_review_*.docx"))
assert len(_rv) == 1, f"expected exactly one round-7 biological/clinical review .docx, found {_rv}"
REVIEW = _rv[0]

sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                # noqa: E402

TEXT_EXT = (".md", ".txt", ".csv", ".docx", ".xlsx", ".pdf")
SUPMAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻−", "0123456789--")
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


# ================================== readers ======================================================
def docx_text(p):
    import docx
    d = docx.Document(p)
    return "\n".join([q.text for q in d.paragraphs] +
                     [c.text for t in d.tables for r in t.rows for c in r.cells])


def xlsx_text(p):
    import openpyxl
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = "\n".join(list(wb.sheetnames) +
                    [str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                     for v in row if isinstance(v, str)])
    wb.close()
    return out


def read_surfaces(pkg):
    surf, other = {}, []
    for p in sorted(glob.glob(os.path.join(pkg, "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        r = os.path.relpath(p, pkg).replace("\\", "/")
        e = os.path.splitext(p)[1].lower()
        if e not in TEXT_EXT:
            other.append(r)
            continue
        try:
            if e in (".md", ".txt", ".csv"):
                surf[r] = io.open(p, encoding="utf-8", errors="replace").read()
            elif e == ".docx":
                surf[r] = docx_text(p)
            elif e == ".xlsx":
                surf[r] = xlsx_text(p)
            else:
                surf[r] = pdf_text(p)
        except Exception as exc:                  # a reader that fails must be loud, never "clean"
            print(f"  READER FAILED on {r}: {exc}")
            raise
    return surf, other


def norm(s):
    """Letter-quote normal form: drop * and ** emphasis, collapse whitespace."""
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


def md5b(b):
    return hashlib.md5(b).hexdigest()


def md5f(p):
    with open(p, "rb") as fh:
        return md5b(fh.read())


def pnum(s):
    """'4.9 × 10⁻⁸' | '0.0504' | '1.0 × 10−3' | '+0.42' -> (value, significant digits)."""
    t = s.translate(SUPMAP).replace("*", "").replace(" ", "").strip()
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)(?:[×x]10(-?\d+))?", t)
    if not m:
        raise ValueError(f"not a printed number: {s!r}")
    mant = m.group(1)
    exp = int(m.group(2)) if m.group(2) else 0
    digits = mant.lstrip("+-").replace(".", "").lstrip("0") or "0"
    return float(mant) * 10 ** exp, len(digits)


def same_at(printed, true):
    """Is `printed` the value `true` rounded to the printed number of significant digits?"""
    v, sig = pnum(printed)
    return v != 0 and abs(float(f"{true:.{sig}g}") - v) <= 1e-9 * abs(v)


def printed_ps(txt):
    t = txt.translate(SUPMAP)
    return [m.group(1) + (("×10" + m.group(3)) if m.group(3) else "")
            for m in re.finditer(r"P\s*=\s*(\d+(?:\.\d+)?)(\s*×\s*10\s*(-\s*\d+))?", t)]


def rows_csv(p):
    with io.open(p, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def edge_row(rows, e, o):
    r = [x for x in rows if x.get("exposure") == e and x.get("outcome") == o]
    return r[0] if r else None


def paras(md):
    return [p.strip() for p in re.split(r"\n\s*\n", re.sub(r"<!--.*?-->", "", md, flags=re.S)) if p.strip()]


def sentences(t):
    return [s for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])", t) if s]


# ================================== inputs =======================================================
LET = io.open(LETTER, encoding="utf-8").read()
LETC = re.sub(r"<!--.*?-->", "", LET, flags=re.S)
LETN = norm(LETC)
SEC = {}
for _mm in re.finditer(r"^## (\d+)\. [^\n]*\n(.*?)(?=^## \d+\. |\Z)", LETC, flags=re.M | re.S):
    SEC[int(_mm.group(1))] = _mm.group(2)
QUOTES = re.findall(r"^> (.+)$", LETC, flags=re.M)

import docx as _docx                                                        # noqa: E402
_rd = _docx.Document(REVIEW)
REV_TXT = "\n".join([p.text for p in _rd.paragraphs] +
                    [c.text for t in _rd.tables for r in t.rows for c in r.cells])
REV_TABLES = [[[c.text for c in r.cells] for r in t.rows] for t in _rd.tables]
_pv = re.search(r"Package reviewed:\s*CKM_Paper4_submission_package_(v[\d.]*\d)", REV_TXT)
assert _pv, "the review does not name the package it reviewed"
PREV_VERSION = _pv.group(1)
PREV = os.path.join(ROOT, f"submission package {PREV_VERSION}")
V_OLD = re.escape(PREV_VERSION)

SURF, OTHER = read_surfaces(PKG)
PSURF, _ = read_surfaces(PREV)
ALLTXT = "\n".join(SURF.values())
PALL = "\n".join(PSURF.values())
F = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))

# 28 September 2026: round 11 (author-approved) deliberately changed several states this letter quotes or
# pins - the Taiwan Biobank comparator and Reference 47 removed (48-56 became 47-55, the deposit is 56), the
# Introduction's clinical question, the Research Insights 80% highlight, the cover letter's treatment
# clauses, the Figure 2 "common driver" label, the title page, the Declarations and the Additional-file
# table. Each such check now reads v4.6, the last package that carried the round-7 state, by FIXED path
# (as round 10 pinned v4.5), and asserts the round-11 successor against the live package while refusing
# the retired wording.
P46 = os.path.join(ROOT, "submission package v4.6")
_P46C = {}


def p46(rel):
    """One file of package v4.6, read with the live package's readers (cached). A missing file raises."""
    if rel not in _P46C:
        p = os.path.join(P46, *rel.split("/"))
        e = os.path.splitext(p)[1].lower()
        _P46C[rel] = (io.open(p, encoding="utf-8", errors="replace").read() if e in (".md", ".txt", ".csv")
                      else docx_text(p) if e == ".docx" else xlsx_text(p) if e == ".xlsx" else pdf_text(p))
    return _P46C[rel]


def docx_units(p):
    """The paragraphs and table cells of a .docx, as docx_text joins them, kept as a list."""
    import docx
    d = docx.Document(p)
    return [q.text for q in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]


def md(rel, surf=None):
    # 2026-10-09: the prose sources carry U+00A0 inside "P = ..." and "x 10^-n"; the literals below use spaces.
    return (surf or SURF).get(rel, "").replace(" ", " ")


ABS, CONC, RESU, DISC = (md(f"01_manuscript/{n}.md") for n in ("ABSTRACT", "CONCLUSIONS", "RESULTS", "DISCUSSION"))
INTRO, METH, TAB, LEG = (md(f"01_manuscript/{n}.md") for n in ("INTRODUCTION", "METHODS", "TABLES", "FIGURE_LEGENDS"))
RI, REFS = md("01_manuscript/RESEARCH_INSIGHTS.md"), md("01_manuscript/REFERENCES_NUMBERED.md")
STROBE, COVER = md("02_cover_declarations/STROBE_MR_CHECKLIST.md"), md("02_cover_declarations/COVER_LETTER.md")
SIMD = md("04_supplementary/SUPPLEMENTARY_INFORMATION.md")
MAN_DOCX = md("01_manuscript/CKM_Paper4_manuscript.docx")
SHIPPED_MD = {k: norm(v) for k, v in SURF.items()
              if k.endswith(".md") and k.startswith(("01_manuscript/", "02_cover_declarations/"))}

OK, BAD, SKIPPED = [], [], []


def check(label, cond, detail=""):
    cond = bool(cond)
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  ✗ FAILED: ") + label + ("" if cond else f"  [{detail}]"))


def skipped(label):
    SKIPPED.append(label)
    print(f"  --   SKIPPED (CKM_R7_SKIP_RERUN): {label}")


def lint(pat, flags=0):
    """Parse one value out of the whitespace-normalised letter; None when the letter lacks it."""
    m = re.search(pat, LETN, flags)
    return m


def strobe_row(txt, item):
    for line in txt.split("\n"):
        if re.match(r"\|\s*\*\*" + re.escape(item) + r"\.", line):
            return line
    return ""


def results_subsection(txt, key):
    for s in re.split(r"^## ", txt, flags=re.M)[1:]:
        head, _, body = s.partition("\n")
        if key.lower() in head.lower():
            return head, body.strip()
    return "", ""


def csv_p_ok(rows, e, o, alpha=0.05):
    r = edge_row(rows, e, o)
    return r is not None and float(r["ivw_p"]) < alpha and float(r["ivw_b"]) > 0


print(f"verify_rebuttal_r7 — letter vs {os.path.basename(PKG)} (previous: {os.path.basename(PREV)})")
print(f"  {len(SURF)} text-bearing shipped surfaces read; {len(OTHER)} binary; {len(QUOTES)} blockquotes\n")

# ================================== 0. liveness ==================================================
_n_tb = lint(r"none of the package.s (\d+) text-bearing files")
check("§0 the package was fully read: every text-bearing file the letter counts was opened",
      _n_tb and int(_n_tb.group(1)) == len(SURF) and len(SURF) >= 60,
      f"letter={_n_tb and _n_tb.group(1)} read={len(SURF)}")
_all_files = [p for p in glob.glob(os.path.join(PKG, "**", "*"), recursive=True) if os.path.isfile(p)]
check("§0 every package file is either read as text or classified as binary (png/zip/lock)",
      len(_all_files) == len(SURF) + len(OTHER)
      and all(os.path.splitext(o)[1].lower() in (".png", ".zip", ".lock") for o in OTHER), f"{OTHER}")
check("§0 the docx reader recovered real content (manuscript .docx carries the Additional-file table)",
      "Additional file" in MAN_DOCX and "Research Insights" in MAN_DOCX)
# 28 September 2026: round 11 removed the Taiwan Biobank S1 row, which held the workbook's only "Waist
# circumference" - the string this probe read. The probe now reads a cell that ships (the European CKD
# source row), and still proves the reader on the old string: the same reader recovers it from the v4.6
# workbook, and it is gone from this one.
check("§0 the xlsx reader recovered real content",
      "CKDGen (Wuttke)" in md("04_supplementary/Supplementary_Tables.xlsx")
      and "Waist circumference" in p46("04_supplementary/Supplementary_Tables.xlsx")
      and "Waist circumference" not in md("04_supplementary/Supplementary_Tables.xlsx"))
_pdfs = {k: len(v) for k, v in SURF.items() if k.endswith(".pdf")}
check("§0 all 12 figure PDFs read, each in the plausible 200–8,000 char band",
      len(_pdfs) == 12 and all(200 <= n <= 8000 for n in _pdfs.values()), f"{_pdfs}")
check("§0 the previous package was read as fully (so its phrases can prove the absence checks live)",
      len(PSURF) >= 60 and "East-Asian-underpowered" in md("01_manuscript/CONCLUSIONS.md", PSURF))
# 28 September 2026: v4.6 is now a frozen baseline this verifier reads for every claim round 11 superseded,
# so it must still be the package that shipped: every row of its own manifest matches in md5 and size, and
# the manifest covers the whole folder.
_man46 = io.open(os.path.join(P46, "MANIFEST_checksums.txt"), encoding="utf-8").read()
_rows46 = re.findall(r"^([0-9a-f]{32})\s+(\d+)\s+(\S.*?)\s*$", _man46, flags=re.M)
_bad46 = [f for h, n, f in _rows46 if not os.path.isfile(os.path.join(P46, f))
          or os.path.getsize(os.path.join(P46, f)) != int(n) or md5f(os.path.join(P46, f)) != h]
_n46h = re.search(r"— (\d+) files", _man46.split("\n")[0])
_f46 = sorted(os.path.relpath(p, P46).replace("\\", "/") for p in glob.glob(os.path.join(P46, "**", "*"), recursive=True)
              if os.path.isfile(p) and not p.endswith("MANIFEST_checksums.txt"))
check("§0 the frozen v4.6 package, read for the claims round 11 superseded, matches its own manifest",
      _n46h and int(_n46h.group(1)) == len(_rows46) > 90 and not _bad46 and sorted(f for _, _, f in _rows46) == _f46,
      f"{len(_rows46)} rows; mismatched {_bad46[:3]}")
check("§0 the review was read: 8 mandatory items and a 19-row prose table",
      any(t[0][:2] == ["#", "Issue"] and len(t) - 1 == 8 for t in REV_TABLES)
      and any(t[0][:2] == ["Location", "Original"] and len(t) - 1 == 19 for t in REV_TABLES))
check("§0 the letter was parsed (sections 1–9 and at least ten blockquotes)",
      sorted(SEC) == list(range(1, 10)) and len(QUOTES) >= 10, f"sections={sorted(SEC)} quotes={len(QUOTES)}")
check("§0 the letter names the package the review actually reviewed",
      re.search(r"review of package " + V_OLD + r"\b", LET) is not None, PREV_VERSION)

# glyph-trace reader (second, independent PDF reader: positions + fonts), and its agreement with pdf_text
import fitz                                                                  # noqa: E402


def trace_chars(pdf):
    d = fitz.open(pdf)
    assert d.page_count == 1, f"{pdf}: expected a one-page figure PDF"
    pg = d[0]
    W, H = pg.rect.width, pg.rect.height
    out = []
    for sp in pg.get_texttrace():
        if sp.get("type") == 3:                               # invisible text
            continue
        font = re.sub(r"^[A-Z]{6}\+", "", sp["font"])
        for u, _gid, _o, bb in sp["chars"]:
            out.append((chr(u) if u > 0 else "", tuple(bb), font))
    d.close()
    return out, W, H


_agree = {}
for k in _pdfs:
    _ch, _, _ = trace_chars(os.path.join(PKG, k))
    a = sum(1 for c, _, _ in _ch if c.strip())
    b = sum(1 for c in SURF[k] if not c.isspace())
    _agree[k] = round(a / max(b, 1), 2)
check("§0 the glyph trace and pdf_text agree on every figure PDF (non-space chars within 15%)",
      all(0.85 <= v <= 1.15 for v in _agree.values()), f"{_agree}")

# ================================== 1. headline numbers ==========================================
def stated(pat, expected, label):
    m = lint(pat)
    check(label, m and int(m.group(1).replace(",", "")) == expected,
          f"letter={m and m.group(1)} expected={expected}")


def wc_section(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    return len(re.sub(r"^#.*$", "", t, flags=re.M).split())


_df = io.open(os.path.join(SCR, "derive_facts.py"), encoding="utf-8").read()
_ops = re.search(r"^OPERATORS\s*=\s*(\{[^}]*\})", _df, flags=re.M)
OPERATORS = eval(_ops.group(1)) if _ops else set()                          # a literal set, read not typed


def wc_abstract(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"^#.*$", "", t, flags=re.M)
    t = re.sub(r"^_.*_$", "", t, flags=re.M)
    t = t.replace("**", "").replace("---", " ")
    return len([w for w in t.split() if w not in OPERATORS])


_full = re.search(r"##\s*FULL abstract[^\n]*\n(.*?)(?:\n---|\Z)", ABS, flags=re.S)
_abs_full = _full.group(1) if _full else ""
stated(r"Abstract (\d+) words \(", F["abstract_full_words"], "§1 Abstract words = CANONICAL_FACTS abstract_full_words")
check("§1 an independent recount of the SHIPPED ABSTRACT.md gives the same full-abstract count",
      wc_abstract(_abs_full) == F["abstract_full_words"], f"recount={wc_abstract(_abs_full)}")
check("§1 the package convention does drop standalone '=' and '×' (derive_facts.OPERATORS)",
      {"=", "×"} <= OPERATORS, f"{OPERATORS}")
_lim = lint(r"limit (\d+)\);")
check("§1 the abstract limit the letter quotes is the one the shipped Abstract heading states",
      _lim and f"{_lim.group(1)}-word limit" in ABS, _lim and _lim.group(1))
stated(r"main text ([\d,]+) words", F["main_text_words"], "§1 main-text words = CANONICAL_FACTS")
for _sec, _pat in (("INTRODUCTION", r"Introduction ([\d,]+),"), ("METHODS", r"Methods ([\d,]+),"),
                   ("RESULTS", r"Results ([\d,]+),"), ("DISCUSSION", r"Discussion ([\d,]+),"),
                   ("CONCLUSIONS", r"Conclusions ([\d,]+)\)")):
    stated(_pat, F["word_counts"][_sec], f"§1 {_sec.title()} words = CANONICAL_FACTS")
    # Round 8b (review): the counts used to measure the author-date DRAFT (figures/<SEC>.md), which is
    # 89 words longer than what ships because "(Ndumele et al. 2023)" is three tokens and "[1]" is one.
    # They now describe the text a reader receives, so the recount reads the SHIPPED file - still
    # independent of derive_facts (it never applies the conversion itself, it reads the converted one).
    _src = io.open(os.path.join(PKG, "01_manuscript", f"{_sec}.md"), encoding="utf-8").read()
    check(f"§1 {_sec.title()}: an independent recount of the SHIPPED section agrees",
          wc_section(_src) == F["word_counts"][_sec], f"recount={wc_section(_src)}")
_mf = lint(r"(\d+) main figures in (\d+) panels")
_leg_panels = {}
for _mm in re.finditer(r"\*\*Figure (\d+) \|", LEG):
    _nx = LEG.find("**Figure", _mm.end())
    _leg_panels[_mm.group(1)] = set(re.findall(r"\(\*{0,2}([a-z])\*{0,2}\)", LEG[_mm.end(): _nx if _nx > 0 else len(LEG)]))
check("§1 4 main figures / 25 panels: letter = CANONICAL_FACTS = shipped legends = shipped files",
      _mf and (int(_mf.group(1)), int(_mf.group(2))) == (F["main_figures"], F["total_panels"])
      == (len(_leg_panels), sum(len(v) for v in _leg_panels.values()))
      and all(os.path.exists(os.path.join(PKG, "03_main_figures", f"Figure{i}.{e}"))
              for i in range(1, F["main_figures"] + 1) for e in ("pdf", "png")),
      f"letter={_mf and _mf.groups()} facts={(F['main_figures'], F['total_panels'])}")
_sf = lint(r"(\d+) supplementary figures;")
_si_ids = sorted(int(x) for x in re.findall(r"^\*\*Supplementary Figure S(\d+) \|", SIMD, flags=re.M))
check("§1 7 supplementary figures: letter = CANONICAL_FACTS = shipped legends = shipped files",
      _sf and int(_sf.group(1)) == F["supp_figures"] == len(_si_ids)
      and _si_ids == list(range(1, F["supp_figures"] + 1))
      and all(os.path.exists(os.path.join(PKG, "04_supplementary", f"SupplFig{i}.{e}"))
              for i in _si_ids for e in ("pdf", "png")), f"letter={_sf and _sf.group(1)} legends={_si_ids}")
# Round 8b (review): the letters state BOTH numbers now - the Contents index is a sheet, not a table.
_st = lint(r"Supplementary Tables S1–S(\d+) across (\d+) table worksheets \((\d+) sheets")
import openpyxl                                                              # noqa: E402
_wb = openpyxl.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True)
_sheets = list(_wb.sheetnames)
_wb.close()
_sids = sorted({int(x) for s in _sheets for x in re.findall(r"^S(\d+)", s)})
check("§1 S1–S22 across 28 table worksheets of 29 sheets: letter = CANONICAL_FACTS = the shipped workbook",
      _st and (int(_st.group(1)), int(_st.group(2)), int(_st.group(3)))
      == (max(F["supp_table_ids"]), F["supp_table_sheets"] - 1, F["supp_table_sheets"])
      == (max(_sids), len(_sheets) - 1, len(_sheets)) and _sids == list(range(1, max(_sids) + 1)),
      f"letter={_st and _st.groups()} workbook={(max(_sids), len(_sheets) - 1, len(_sheets))}")
stated(r"(\d+) references in numbered Vancouver order", F["references_cited"], "§1 reference count = CANONICAL_FACTS")
_refn = [int(x) for x in re.findall(r"^(\d+)\. ", REFS, flags=re.M)]
check("§1 the shipped reference list carries exactly that many entries, numbered 1..N",
      _refn == list(range(1, F["references_cited"] + 1)), f"{_refn[:3]}..{_refn[-2:]}")


def ref_entry(n, refs=None):
    m = re.search(rf"^{n}\. (.+)$", refs if refs is not None else REFS, flags=re.M)
    return m.group(1) if m else ""


# ================================== blockquotes ==================================================
# 28 September 2026: round 11 reworded two sentences this letter quotes (the Introduction's clinical
# question; the Packer clause, whose reference number moved when Reference 47 was dropped). The letter
# keeps its quotations - they record what round 7 shipped - and follows each with a dated note quoting the
# shipped successor. A quotation so marked must have been verbatim in v4.6 (.md and .docx), must ship
# nowhere now, and its successor must ship in a .md and a .docx; every other quotation must still ship. So
# a note cannot excuse a live quotation, and deleting a note re-imposes the live requirement.
_SUP = dict(re.findall(r'^> (.+)\n\s*\n\*\*\[28 September 2026: superseded — the shipped text now reads "([^"]+)"',
                       LETC, flags=re.M))
_LIVEQ = [q for q in QUOTES if q not in _SUP]
_miss = [q[:60] for q in _LIVEQ if not any(norm(q) in t for t in SHIPPED_MD.values())]
# 28 September 2026 (r7 non-vacuity review): these two labels said "every one of the letter's 12 quotations
# not dated superseded" and "every quotation", while both checks read only the 10 without a superseded note.
# The labels now name the total and the subset separately. The subset's size goes in the detail, not the
# label: a label that interpolated it would rename the check whenever a note is added or deleted. A letter
# whose every quotation carried a note would leave nothing to check, so an empty subset fails.
check(f"§Q of the letter's {len(QUOTES)} '> ' quotations, each one not dated superseded occurs verbatim in a "
      f"shipped 01_manuscript/ or 02_cover_declarations/ .md", QUOTES and _LIVEQ and not _miss,
      f"checked={len(_LIVEQ)} superseded={len(_SUP)} missing={_miss}")
_twins = {k: norm(v) for k, v in SURF.items() if k.endswith(".docx")}
_nodocx = [q[:60] for q in _LIVEQ if not any(norm(q) in t for t in _twins.values())]
check("§Q each quotation not dated superseded also reaches a shipped .docx (the representation the journal reads)",
      QUOTES and _LIVEQ and not _nodocx, f"checked={len(_LIVEQ)} missing={_nodocx}")
_P46FRONT = {os.path.relpath(p, P46).replace("\\", "/"): None
             for sub in ("01_manuscript", "02_cover_declarations") for e in ("md", "docx")
             for p in glob.glob(os.path.join(P46, sub, f"*.{e}"))}
_p46md = [norm(p46(k)) for k in _P46FRONT if k.endswith(".md")]
_p46dx = [norm(p46(k)) for k in _P46FRONT if k.endswith(".docx")]
_ALLN = norm(ALLTXT)
_supbad = [q[:60] for q, s in _SUP.items()
           if not (any(norm(q) in t for t in _p46md) and any(norm(q) in t for t in _p46dx)
                   and norm(q) not in _ALLN and len(s) >= 30 and norm(s) != norm(q)
                   and any(norm(s) in t for t in SHIPPED_MD.values()) and any(norm(s) in t for t in _twins.values()))]
check("§Q each quotation dated superseded (28 September 2026) was verbatim in v4.6 (.md and .docx), ships nowhere "
      "now, and the successor its note quotes ships in a .md and a .docx",
      _SUP and _p46md and _p46dx and not _supbad, f"superseded={len(_SUP)} failing={_supbad}")

# ================================== 2. mandatory corrections =====================================
_items = re.findall(r"^\*\*Item (\d+) — .*?\. (Done|Declined)\b", LETC, flags=re.M)
_sumrow = lint(r"Mandatory corrections \(review Section 2\) \| (\d+) of (\d+) addressed; item (\d+) declined")
_rev_items = next(t for t in REV_TABLES if t[0][:2] == ["#", "Issue"])
check("§2 eight items, 1–8, as the review numbers them; 7 Done and item 5 Declined, as the summary says",
      [int(n) for n, _ in _items] == list(range(1, len(_rev_items)))
      and [n for n, s in _items if s == "Declined"] == ["5"]
      and _sumrow and _sumrow.groups() == (str(len(_items)), str(len(_rev_items) - 1), "5"),
      f"items={_items} summary={_sumrow and _sumrow.groups()}")


def rx(phrase):
    """A phrase as a regex that also matches across a hard line-wrap (the .md files are wrapped);
    an absence check that cannot see a wrapped occurrence is a blind check."""
    return r"\s+".join(re.escape(w) for w in phrase.split())


def absent_everywhere(phrase, flags=re.I):
    hits = [k for k, v in SURF.items() if re.search(rx(phrase), v, flags)]
    return not hits, hits


def present_before(phrase, flags=re.I):
    return any(re.search(rx(phrase), v, flags) for v in PSURF.values())


# Item 1 — Conclusions
_q1 = next((q for q in QUOTES if q.startswith("The SBP→CKD association was positive")), "")
check("§2 item 1: the Conclusions carry the quoted SBP→CKD sentence", _q1 and norm(_q1) in norm(CONC))
_adapt = lint(r'the Biobank Japan null is attributed to "([^"]+)"')
check("§2 item 1: the adapted clause is in the Conclusions, and without 'earlier'",
      _adapt and _adapt.group(1) in norm(CONC) and not re.search(r"\bearlier\b", CONC)
      and "the earlier null in Biobank Japan" in REV_TXT, _adapt and _adapt.group(1))
_o = [norm(CONC).find(x) for x in ("adiposity-centred", "degree-matched", "SBP→CKD")]
check("§2 item 1: the Conclusions run mechanism, then staging bound, then East Asian findings",
      -1 not in _o and _o == sorted(_o), f"{_o}")
for _ph in ("European-supported", "East-Asian-underpowered"):
    _ok, _h = absent_everywhere(_ph)
    check(f"§2 items 1–2: '{_ph}' is in no shipped file (and was in {PREV_VERSION})",
          _ok and present_before(_ph), f"{_h}")
# Item 2 — STROBE 17
_q2 = next((q for q in QUOTES if q.startswith("the SBP→CKD association is positive")), "")
check("§2 item 2: STROBE-MR row 17 carries the quoted generalisability statement",
      _q2 and norm(_q2) in norm(strobe_row(STROBE, "17")))
_ph2 = lint(r'"([^"]+)" occurs in none of the package')
check("§2 item 2: the phrase the letter names is absent from every text-bearing file",
      _ph2 and absent_everywhere(_ph2.group(1))[0] and present_before(_ph2.group(1)), _ph2 and _ph2.group(1))
# Item 3 — "matched" / "reverses"
for _ph in ("outcome size was matched", "outcome size is matched"):
    check(f"§2 item 3: '{_ph}' is in no shipped file", absent_everywhere(_ph)[0])
check(f"§2 item 3: 'outcome size was matched' was in {PREV_VERSION} (the absence check is live)",
      present_before("outcome size was matched"))
# 'reverses' is scoped to the journal-facing text: Table S5b legitimately says a reverse edge
# "none reverses the staging order", which is not the renal claim the review retired.
_rev_hits = [k for k, v in SURF.items() if k.startswith(("01_manuscript/", "02_cover_declarations/"))
             and re.search(r"\breverses\b", v, re.I)]
check("§2 item 3: 'reverses' survives nowhere in the manuscript or front matter, and 'contrast reverses' "
      f"nowhere at all (it was in the renal sentence of {PREV_VERSION})",
      not _rev_hits and absent_everywhere("contrast reverses")[0] and present_before("renal contrast reverses"),
      f"{_rev_hits}")
check("§2 item 3: the Abstract carries the quoted Taiwanese-outcome clause",
      any(norm(q) in norm(ABS) for q in QUOTES if "Taiwanese outcome" in q))
_kh, _kb = results_subsection(RESU, "kidney")
_q3r = next((q for q in QUOTES if q.startswith("The blood-pressure–kidney contrast")), "")
check("§2 item 3: the Results kidney subsection OPENS with the quoted sentence",
      _q3r and sentences(norm(_kb))[:1] == [norm(_q3r)], f"{sentences(norm(_kb))[:1]}")
RC = rows_csv(os.path.join(RES, "renal_contrast.csv"))
_cases = {r["source"]: r["cases"] for r in RC}
_lc = lint(r"\(([\d,]+) European, ([\d,]+) Biobank Japan, ([\d,]+) Taiwanese\)")
check("§2 item 3: the case counts are renal_contrast.csv's (EUR / BBJ / both Taiwanese designs)",
      _lc and _lc.groups() == (_cases["EUR"], _cases["EAS_BBJ"], _cases["EAS_TPMI"])
      and _cases["EAS_TPMI"] == _cases["EAS_ZERO"], f"letter={_lc and _lc.groups()} csv={_cases}")
check("§2 item 3: the Results state all three case counts", _lc and all(c in RESU for c in _lc.groups()))
_match_sent = [s[:90] for k, v in SURF.items() if k.endswith(".md") for s in sentences(norm(v))
               if re.search(r"\bmatched\b", s) and any(c in s for c in _cases.values())]
check("§2 item 3: no shipped sentence that states a kidney case count calls it 'matched'",
      not _match_sent, f"{_match_sent}")


# Item 4 — Supplementary Figure S6 panel b
def offpage(pdf, tol=0.5):
    ch, W, H = trace_chars(pdf)
    return "".join(c for c, (x0, y0, x1, y1), _ in ch
                   if x1 > x0 and (x0 < -tol or y0 < -tol or x1 > W + tol or y1 > H + tol))


S6 = os.path.join(PKG, "04_supplementary", "SupplFig6.pdf")
_ax = lint(r'The axis title is now "([^"]+)" with (\w+) ticks')
_s6ch, _s6W, _ = trace_chars(S6)
_s6s = "".join(c for c, _, _ in _s6ch)
_ti = _s6s.find(_ax.group(1)) if _ax else -1
check("§2 item 4: S6 draws the new axis title (glyph trace and pdf_text agree)",
      _ti >= 0 and _ax.group(1) in SURF["04_supplementary/SupplFig6.pdf"]
      and "adiposity eff" not in _s6s, _ax and _ax.group(1))
_ticks, _words = [], []
if _ti >= 0:
    _ty0 = _s6ch[_ti][1][1]
    _tx0 = _s6ch[_ti][1][0]
    _row = sorted([(c, bb) for c, bb, _ in _s6ch if c.strip() and bb[0] > _s6W / 2
                   and bb[3] <= _ty0 + 0.5 and bb[1] >= _ty0 - 20], key=lambda t: t[1][0])
    _cur, _px = "", None
    for c, bb in _row:
        if _px is not None and bb[0] - _px > 1.0:
            _ticks.append(_cur)
            _cur = ""
        _cur += c
        _px = bb[2]
    if _cur:
        _ticks.append(_cur)
    _d = fitz.open(S6)
    _words = [w[4] for w in _d[0].get_text("words") if w[0] > _s6W / 2 and w[3] <= _ty0 + 0.5
              and w[1] >= _ty0 - 20 and re.fullmatch(r"-?\d+(?:\.\d+)?", w[4])]
    _d.close()
check("§2 item 4: panel b's x axis carries exactly the stated number of numeric ticks (two readers)",
      _ax and _ticks and all(re.fullmatch(r"-?\d+(?:\.\d+)?", t) for t in _ticks)
      and len(_ticks) == WORDNUM.get(_ax.group(2).lower(), -1) == len(_words), f"trace={_ticks} words={_words}")
_fec = lint(r'drawing "(\w+)" beyond the page edge')
_old_off = offpage(os.path.join(PREV, "04_supplementary", "SupplFig6.pdf"))
check(f"§2 item 4: the {PREV_VERSION} S6 drew exactly the letter's string beyond the page edge",
      _fec and _old_off == _fec.group(1), f"letter={_fec and _fec.group(1)} measured={_old_off!r}")
check(f"§2 item 4: the {PKG_VERSION} S6 draws nothing beyond the page edge (legend inside the page)",
      offpage(S6) == "" and "Population" in _s6s, offpage(S6))


def si_embeds(pkg):
    z = zipfile.ZipFile(os.path.join(pkg, "04_supplementary", "SUPPLEMENTARY_INFORMATION.docx"))
    rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
    rmap = {}
    for rel in re.findall(r"<Relationship [^>]*/>", rels):
        i, t = re.search(r'Id="([^"]+)"', rel), re.search(r'Target="([^"]+)"', rel)
        if i and t:
            rmap[i.group(1)] = t.group(1)
    doc = z.read("word/document.xml").decode("utf-8")
    out = [md5b(z.read("word/" + rmap[r])) for r in re.findall(r'r:embed="([^"]+)"', doc)]
    z.close()
    return out


_emb = si_embeds(PKG)
_png = [md5f(os.path.join(PKG, "04_supplementary", f"SupplFig{i}.png")) for i in _si_ids]
check("§2 item 4: the S6 image embedded in the supplementary .docx is byte-identical to SupplFig6.png",
      len(_emb) >= 6 and _emb[5] == _png[5])

# Item 5 — Reference 4
_r4 = ref_entry(4)
check("§2 item 5: Reference 4 is Zheng et al. and keeps the 2022 issue year, volume 50(6), pages, PMID",
      "Zheng" in _r4 and "Int J Epidemiol. 2022;50(6):1995-2010" in _r4 and "PMID: 34999880" in _r4
      and "2021;50(6)" not in REFS, _r4[:120])
_q5 = next((q for q in QUOTES if "Int J Epidemiol" in q), "")
check("§2 item 5: the quoted citation string is Reference 4's own", _q5 and norm(_q5) in norm(_r4))
_UA = {"User-Agent": "ckm-verify-rebuttal-r7/1.0"}


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=40).read().decode("utf-8")


_pm_pub = lint(r"PubDate (\d{4} \w{3} \d{2}); electronic ArticleDate (\d{4}-\d{2}-\d{2})")
_pm_med = lint(r'<JournalIssue CitedMedium="(\w+)">')
_cr = lint(r"Crossref \((10\.\d+/[^)\s]+)\): `?published-print`? (\d{4}-\d{2}-\d{2}); `?published-online`? and "
           r"`?issued`? (\d{4}-\d{2}-\d{2})")
try:
    _x = fetch("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=34999880&retmode=xml")
    _ji = re.search(r'<JournalIssue CitedMedium="(\w+)">.*?<PubDate><Year>(\d+)</Year><Month>(\w+)</Month>'
                    r'<Day>(\d+)</Day></PubDate>', _x, flags=re.S)
    _ad = re.search(r'<ArticleDate DateType="Electronic"><Year>(\d+)</Year><Month>(\d+)</Month><Day>(\d+)</Day>', _x)
    _pm = (_ji.group(1), f"{_ji.group(2)} {_ji.group(3)} {_ji.group(4)}", "-".join(_ad.groups())) if _ji and _ad else None
except Exception as exc:                          # a registry we cannot reach is a FAILURE, not a pass
    _pm = f"PubMed unreachable: {exc}"
check("§2 item 5: live PubMed — CitedMedium, issue PubDate and electronic ArticleDate are the letter's",
      isinstance(_pm, tuple) and _pm_pub and _pm_med and _pm == (_pm_med.group(1), _pm_pub.group(1), _pm_pub.group(2)),
      f"letter={_pm_med and _pm_med.group(1)},{_pm_pub and _pm_pub.groups()} live={_pm}")
try:
    _cj = json.loads(fetch("https://api.crossref.org/works/" + (_cr.group(1) if _cr else "10.1093/ije/dyab203")))["message"]
    _dp = lambda k: "-".join(f"{int(x):02d}" if i else str(x) for i, x in enumerate(_cj[k]["date-parts"][0]))
    _crl = (_dp("published-print"), _dp("published-online"), _dp("issued"), _cj.get("volume"), _cj.get("issue"), _cj.get("page"))
except Exception as exc:
    _crl = f"Crossref unreachable: {exc}"
check("§2 item 5: live Crossref — published-print, published-online and issued are the letter's; "
      "volume/issue/pages match Reference 4",
      isinstance(_crl, tuple) and _cr and _crl[:3] == (_cr.group(2), _cr.group(3), _cr.group(3))
      and f"{_crl[3]}({_crl[4]}):{_crl[5]}" in _r4, f"letter={_cr and _cr.groups()} live={_crl}")
check("§2 item 5: the DOI the letter checked is the one Reference 4 ships with",
      _cr and f"doi.org/{_cr.group(1)}".lower() in _r4.lower(), _r4[-60:])
check("§2 item 5: the reviewer did report 'December 2021' (the Oxford Academic issue label)",
      "December 2021" in REV_TXT)
_r6 = io.open(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R6.md"), encoding="utf-8").read()
check("§2 item 5: round 6 declined the same Reference 4 change on the same registry evidence",
      re.search(r"Reference 4 \(Zheng et al\.\).{0,80}DECLINED", _r6) is not None and "2022-01-06" in _r6)
# Item 6 — Research Insights
_q6 = next((q for q in QUOTES if q.startswith("Supports research")), "")
_rirow = next((l for l in RI.split("\n") if "clinical practice" in l), "")
_ril = re.findall(r"•\s*([^<|]+?)\s*(?=<br>|\|)", _rirow)
_n100 = lint(r"It is exactly (\d+) characters")
_bri = io.open(os.path.join(SCR, "build_research_insights.py"), encoding="utf-8").read()
_lim_ri = re.search(r"^CHAR_LIMIT\s*=\s*(\d+)", _bri, flags=re.M)
check("§2 item 6: the clinical-practice row holds exactly the quoted highlight",
      _ril == [_q6], f"{_ril}")
# Round 8: the highlight no longer sits exactly ON the cap, and it must not be required to. The old
# equality encoded the inference the round-8 review called false - that the cap forced dropping the
# word "research". What matters is that the letter's count is the true count and fits the cap.
check("§2 item 6: the letter's character count is the highlight's true length and fits the limit",
      _n100 and _lim_ri and len(_q6) == int(_n100.group(1)) <= int(_lim_ri.group(1))
      and "no more than 100 characters" in _bri, f"len={len(_q6)} letter={_n100 and _n100.group(1)}")
_rev6 = next((r[3] for r in _rev_items if r[0].strip() == "6"), "")
_rev6q = re.search(r"“([^”]+)”", _rev6)
_n172 = lint(r"The suggested sentence has (\d+)")
check("§2 item 6: the reviewer's suggested sentence has the character count the letter gives",
      _rev6q and _n172 and len(_rev6q.group(1)) == int(_n172.group(1)), f"{_rev6q and len(_rev6q.group(1))}")
check("§2 item 6: the highlight also reaches the manuscript .docx", _q6 and _q6 in MAN_DOCX)
for _ph in ("bypasses", "not glycaemia-directed"):
    check(f"§2 item 6: '{_ph}' is in no shipped file (and was in {PREV_VERSION})",
          absent_everywhere(_ph)[0] and present_before(_ph))
# Item 7 — HERMES priority
check(f"§2 item 7: 'first reported' is in no shipped file (and was in {PREV_VERSION})",
      absent_everywhere("first reported")[0] and present_before("first reported"),
      f"{absent_everywhere('first reported')[1]}")
_tab_hermes = next((l for l in TAB.split("\n") if "HERMES" in l), "")
check("§2 item 7: the Discussion and Table 1 say 'previously reported' of HERMES",
      "previously reported by the HERMES consortium" in DISC and "previously reported by HERMES" in _tab_hermes)
# Item 8 — package identity
_fz = lint(r"frozen as submission package (v[\d.]*\d)")
check("§2 item 8: the letter's frozen version is PKG_VERSION", _fz and _fz.group(1) == PKG_VERSION, _fz and _fz.group(1))
_manifest = io.open(os.path.join(PKG, "MANIFEST_checksums.txt"), encoding="utf-8").read()
check("§2 item 8: README and the manifest header carry the frozen version",
      f"package {PKG_VERSION}" in md("README_SUBMISSION.md").split("\n")[0]
      and f"submission package {PKG_VERSION}" in _manifest.split("\n")[0])
_zn = lint(r"(CKM_Paper4_submission_package_v[\d.]*\d\.zip) holds (\d+) entries")
check("§2 item 8: the archive the letter names exists next to the package, carrying the version",
      _zn and _zn.group(1) == os.path.basename(ZIP) and os.path.isfile(ZIP), f"{ZIP}")
_v43 = [k for k, v in SURF.items() if re.search(r"\b" + V_OLD + r"\b", v)]
check(f"§2 item 8: no text-bearing file names {PREV_VERSION}", not _v43, f"{_v43}")
_extra = [os.path.join(PKG, "renv.lock")]
_zsd = zipfile.ZipFile(os.path.join(PKG, "04_supplementary", "Source_Data.zip"))
_v43b = [n for n in _zsd.namelist() if re.search(r"\b" + V_OLD + r"\b", _zsd.read(n).decode("utf-8", "replace"))]
_zsd.close()
_v43b += [p for p in _extra if re.search(r"\b" + V_OLD + r"\b", io.open(p, encoding="utf-8").read())]
check(f"§2 item 8 (stricter): nor does renv.lock or any member of Source_Data.zip", not _v43b, f"{_v43b}")
_mh = re.search(r"— (\d+) files", _manifest.split("\n")[0])
_ml = [l for l in _manifest.split("\n") if l.strip() and not l.startswith("#")]
_mrows = {}
for l in _ml:
    mm = re.match(r"([0-9a-f]{32})\s+(\d+)\s+(.+)$", l)
    if mm:
        _mrows[mm.group(3).strip()] = (mm.group(1), int(mm.group(2)))
_folder = sorted(os.path.relpath(p, PKG).replace("\\", "/") for p in _all_files)
_ln = lint(r"MANIFEST_checksums\.txt lists (\d+) files")
_mbad = [r for r, (h, n) in _mrows.items()
         if not os.path.isfile(os.path.join(PKG, r)) or md5f(os.path.join(PKG, r)) != h
         or os.path.getsize(os.path.join(PKG, r)) != n]
check("§2 item 8: the manifest lists the letter's file count, every row matching the folder in md5 and size",
      _ln and _mh and int(_ln.group(1)) == int(_mh.group(1)) == len(_mrows) == len(_ml)
      and not _mbad and sorted(_mrows) == [f for f in _folder if f != "MANIFEST_checksums.txt"],
      f"letter={_ln and _ln.group(1)} header={_mh and _mh.group(1)} rows={len(_mrows)} bad={_mbad[:3]}")
_zbad, _zent = ["archive missing"], []
if os.path.isfile(ZIP):
    _z = zipfile.ZipFile(ZIP)
    _zent = [n for n in _z.namelist() if not n.endswith("/")]
    _pref = os.path.commonprefix(_zent) if len(_zent) > 1 else ""
    _pref = _pref[: _pref.rfind("/") + 1] if "/" in _pref else ""
    _zmap = {n[len(_pref):]: n for n in _zent}
    _zbad = [r for r in _folder if r not in _zmap or md5b(_z.read(_zmap[r])) != md5f(os.path.join(PKG, r))]
    _zbad += [r for r in _zmap if r not in _folder]
    _z.close()
check("§2 item 8: the archive holds the letter's entry count, each byte-identical to the folder; "
      "the one entry beyond the manifest rows is the manifest",
      _zn and int(_zn.group(2)) == len(_zent) == len(_folder) and not _zbad
      and set(_folder) - set(_mrows) == {"MANIFEST_checksums.txt"}, f"entries={len(_zent)} bad={_zbad[:3]}")

# ================================== 3. prose audit ===============================================
_pa = re.search(r"\| Location \| Recommendation \| Disposition \| Note \|\n\|[-| ]+\|\n((?:\|.*\|\n?)+)", SEC.get(3, ""))
_parows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in (_pa.group(1).strip().split("\n") if _pa else [])]
_disp = [r[2] for r in _parows if len(r) >= 4]
_psum = lint(r"Prose audit \(Section 4, (\d+) rows\) \| (\d+) applied, (\d+) adapted")
_rev_prose = next(t for t in REV_TABLES if t[0][:2] == ["Location", "Original"])
check("§3 the prose table has one row per review row, and the tally matches the summary",
      _psum and len(_parows) == len(_rev_prose) - 1 == int(_psum.group(1))
      and (_disp.count("Applied"), _disp.count("Adapted")) == (int(_psum.group(2)), int(_psum.group(3)))
      and len(_disp) == _disp.count("Applied") + _disp.count("Adapted"),
      f"rows={len(_parows)} applied={_disp.count('Applied')} adapted={_disp.count('Adapted')} summary={_psum and _psum.groups()}")
check("§3 Abstract: the 80% sentence opens 'in MVMR' and names the referent; 'in the specified model' not repeated",
      "in MVMR, a 1-SD higher" in ABS and "an estimated 80% of the BMI–HF association not mediated through CAD" in ABS
      and "in the specified model" not in _abs_full)
_t2 = lint(r'"(the total association was compatible with substantial, imprecisely quantified CAD mediation)"')
check("§3 Abstract: the T2D sentence quoted in the note is in the Abstract", _t2 and _t2.group(1) in ABS)
_bp = lint(r'"(In the specified model, ~80% of the BMI–HF association was not CAD-mediated\.)"')
# 28 September 2026: round 11 wrote "an estimated 80%" for "~80%" in this highlight. The quoted round-8
# wording is checked against v4.6, the last package that shipped it; the successor, which the letter's
# dated note quotes, against the live row and its .docx twin; and the retired wording must be gone.
_bp11 = lint(r'~80% of the BMI–HF association was not CAD-mediated\."[^"]{0,80}?\[28 September 2026: superseded — '
             r'the shipped text now reads "([^"]+)"')
_ri46 = p46("01_manuscript/RESEARCH_INSIGHTS.md")
check("§3 Research Insights: 'bypasses' replaced by the quoted highlight (v4.6), now by its round-11 successor",
      _bp and _bp.group(1) in _ri46 and _bp.group(1) not in RI and _bp.group(1) not in MAN_DOCX
      and _bp11 and _bp11.group(1) != _bp.group(1) and _bp11.group(1) in RI and _bp11.group(1) in MAN_DOCX
      and "bypasses" not in RI, f"{_bp11 and _bp11.group(1)}")
_ip = paras(INTRO)
_ix = next((i for i, p in enumerate(_ip) if p.startswith("The network comprises")), -1)
_q_intro = next((q for q in QUOTES if q.startswith("The clinically decisive question")), "")
_old_ip = paras(md("01_manuscript/INTRODUCTION.md", PSURF))
# 28 September 2026: round 11 reworded the sentence ("A clinically important question ..."). The split and
# the R7 sentence are checked in v4.6, the successor (from the letter's dated note) in the live paragraph
# before the split, and the R7 wording must be gone from the live Introduction.
_s_intro = _SUP.get(_q_intro, "")
_ip46 = paras(p46("01_manuscript/INTRODUCTION.md"))
_ix46 = next((i for i, p in enumerate(_ip46) if p.startswith("The network comprises")), -1)
check("§3 Introduction: split before 'The network comprises', the clinical question in the paragraph before "
      "(the R7 sentence through v4.6, its round-11 successor now)",
      _ix > 0 and _q_intro and _s_intro and norm(_s_intro) in norm(_ip[_ix - 1]) and norm(_q_intro) not in norm(INTRO)
      and _ix46 > 0 and norm(_q_intro) in norm(_ip46[_ix46 - 1])
      and not any(p.startswith("The network comprises") for p in _old_ip), f"idx={_ix} idx46={_ix46}")
_rp1 = next((p for p in paras(RESU) if not p.startswith("#")), "")
check("§3 Results opening: the biology comes first and the battery is referred to Methods in one sentence",
      "The dominant biological pattern was adiposity-centred" in _rp1
      and sum(1 for s in sentences(_rp1) if "Methods" in s) == 1
      and _rp1.find("adiposity-centred") < _rp1.find("Methods"))
MED = rows_csv(os.path.join(RES, "mediation_covariance_sensitivity.csv"))
_ind = next((r for r in MED if r["exposure"] == "T2D" and float(r["rho_ab"]) == 0
             and float(r["rho_total_direct"]) == 0 and float(r["rho_a_total"]) == 0), None)
_rng = lint(r"the T2D mediated proportion spans (\d+)–(\d+)%")
_subst = [s for s in sentences(norm(RESU)) if "substantially through CAD" in s]
check("§3 Results: 'substantially' (not 'predominantly'); the T2D span is the independence row of the sweep",
      len(_subst) == 1 and "predominantly" not in _subst[0] and _ind and _rng
      and (round(float(_ind["pm_product_lo"])), round(float(_ind["pm_product_hi"])))
      == (int(_rng.group(1)), int(_rng.group(2))) and f"{_rng.group(1)}–{_rng.group(2)}% under" in RESU,
      f"letter={_rng and _rng.groups()} csv={_ind and (_ind['pm_product_lo'], _ind['pm_product_hi'])}")
XC = rows_csv(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv"))
_TRAIT = {"total-cholesterol": "TC", "stroke": "Stroke"}
# Round 8 removed the "replicated" head claim; the sentence now opens "Most of those directions were
# nominally significant". The assertion underneath is unchanged: every edge it lists must hold in the
# zero-overlap file.
_zs = [s for s in sentences(norm(RESU)) if "nominally significant with no participant overlap" in s]
# the edges are READ from the shipped sentence, then looked up in the zero-overlap results file
_listed = [(_TRAIT.get(a, a), _TRAIT.get(b, b)) for a, b in re.findall(r"([\w-]+)→([\w]+)", _zs[0])] if _zs else []
check("§3 Results: the zero-overlap sentence is calibrated and every edge it lists has P < 0.05",
      len(_listed) >= 5 and all(edge_row(XC, e, o) is not None and csv_p_ok(XC, e, o) for e, o in _listed),
      f"{[(e, o, (edge_row(XC, e, o) or {}).get('ivw_p')) for e, o in _listed]}")
for _lab, _txt, _src in (("cohort-specific", "cohort-specific rather than a consistent East Asian feature", RESU),
                         ("index-event", "compatible with index-event bias and residual directional pleiotropy", RESU),
                         ("remained upstream", "remained upstream", DISC),
                         ("trial", "partly through pathways other than coronary disease", DISC),
                         ("determinant", "representing an upstream genetic determinant", DISC)):
    _nq = lint(re.escape(_txt))
    check(f"§3 '{_txt}' is quoted in the letter and present in the shipped section",
          _nq and _txt in _src)
for _ph in ("single-cohort Biobank Japan artefact", "index-event-type", "sat upstream", "proximal genetic lever",
            "cascade intermediate", "predicts that lowering body mass"):
    check(f"§3 the review-quoted wording '{_ph}' is in no shipped file (and was in {PREV_VERSION})",
          _ph in REV_TXT and absent_everywhere(_ph)[0] and present_before(_ph))
_sc = io.open(os.path.join(SCR, "scan_claims.py"), encoding="utf-8").read()
check("§3 scan_claims.py does carry the retracted-claim pattern 'fully mediated', and nothing ships it",
      re.search(r'"fully mediated",\s*r"fully mediated"', _sc) is not None and absent_everywhere("fully mediated")[0])
_anc = next((p for p in paras(DISC) if p.startswith("The blood-pressure–kidney relationship appeared shared")), "")
check("§3 Discussion ancestry paragraph opens on the organ-level message and also covers BMI→CKD",
      "appeared shared across ancestries rather than ancestry-specific" in _anc and "BMI→CKD" in _anc)
_pri = [s for s in sentences(norm(CONC)) if s.startswith("The priorities")]
check("§3 Conclusions: the priorities are one sentence carrying all four",
      len(_pri) == 1 and all(k in _pri[0] for k in ("East Asian staging meta-analysis", "sample-independent European",
                                                     "longitudinal designs", "experimental interrogation")))
_cov_n = norm(COVER)
_rev_cov = [r[2] for r in _rev_prose[1:] if r[0].startswith("Cover letter")]
_rc = [re.search(r"“([^”]+)”", x).group(1).rstrip(".") for x in _rev_cov]
_expand = lambda s: s.replace("HF", "heart failure").replace("CAD", "coronary disease")
# 28 September 2026: round 11 removed both treatment clauses from the cover letter (the glycaemic-treatment
# clause and the weight-loss-trial clause). R7's claim is checked in v4.6, the last cover letter that
# carried both; the live letter must keep the prioritisation stem of the first wording, say that therapies
# were not compared, and carry neither clause in the .md or the .docx.
_cov46 = norm(p46("02_cover_declarations/COVER_LETTER.md"))
_cov_dx = norm(md("02_cover_declarations/COVER_LETTER.docx"))
_stem = _expand(_rc[0]).split(", ")[0] if _rc else ""
_tails = ([_rc[0].split(", ", 1)[1], _rc[1]] if len(_rc) == 2 and ", " in _rc[0] else [])
check("§3 Cover letter: both recommended wordings were in the v4.6 cover letter (HF/CAD spelled out); round 11 "
      "removed both clauses and keeps the prioritisation stem with 'therapies were not compared'",
      len(_rc) == 2 and all(_expand(x) in _cov46 or x in _cov46 for x in _rc)
      and len(_tails) == 2 and not any(_expand(t) in c or t in c for t in _tails for c in (_cov_n, _cov_dx))
      and _stem.startswith("the genetics prioritise") and _stem in _cov_n and _stem in _cov_dx
      and "therapies were not compared" in _cov_n and "therapies were not compared" in _cov_dx, f"{_rc}")
for _ph in ("direction of travel", "rather than glycaemia, as the lever"):
    check(f"§3 Cover letter: '{_ph}' is gone (and was in the {PREV_VERSION} cover letter)",
          _ph in REV_TXT and absent_everywhere(_ph)[0]
          and re.search(rx(_ph), md("02_cover_declarations/COVER_LETTER.md", PSURF)) is not None)

# ================================== 4. narrative =================================================
HFS = rows_csv(os.path.join(RES, "hf_subtype_heterogeneity.csv"))
_cad = next(r for r in HFS if r["exposure"] == "CAD")
_dp_ = paras(DISC)
_mi = next((i for i, p in enumerate(_dp_) if "About 20% of the BMI→HF effect ran through CAD" in p), -1)
_ai = next((i for i, p in enumerate(_dp_) if "more strongly with HFrEF than HFpEF" in p), -1)
_anch = _dp_[_ai] if _ai >= 0 else ""
_lp = lint(r"more strongly with HFrEF than HFpEF \(between-subtype \*?P\*? = ([^)]+)\)")
check("§4 cardiac anchor: the CAD HFrEF>HFpEF sentence sits in the paragraph directly after the mediation split",
      _mi >= 0 and _ai == _mi + 1, f"mediation={_mi} anchor={_ai}")
# Round 8 dropped the magnitude comparison ("more than twice as strongly", +0.38 against +0.16),
# because the same paragraph reads these cross-ancestry outcomes on direction only. The check now
# asserts what the paper claims: the DIRECTION is the CSV's, and the between-subtype P is the CSV's.
# A check still demanding ">2x" would enforce a retired claim.
check("§4 cardiac anchor: HFrEF > HFpEF in direction and the between-subtype P is hf_subtype_heterogeneity.csv's",
      _lp and float(_cad["b_hfref"]) > float(_cad["b_hfpef"])
      and same_at(_lp.group(1), float(_cad["p_rho_0.00"])) and "2.2 × 10⁻⁹" in _anch
      and "more than twice as strongly" not in DISC,
      f"letter P={_lp and _lp.group(1)} csv={_cad['p_rho_0.00']}")
check("§4 the kidney pathway is carried in the Results heading, Figure 4e legend, Discussion, Abstract, Conclusions",
      "kidney" in _kh and re.search(r"\(\*\*e\*\*\) Both kidney-damage edges", LEG) is not None
      and "kidney" in DISC and "kidney" in ABS and "CKD" in CONC)
_lean = [s for s in sentences(norm(CONC)) if "lean-diabetes signature" in s]
_lean_old = [s for s in sentences(norm(md("01_manuscript/CONCLUSIONS.md", PSURF))) if "lean-diabetes signature" in s]
check(f"§4 the hedged lean-diabetes sentence is unchanged from {PREV_VERSION}", _lean and _lean == _lean_old)
_open_new = {k: sentences(norm(results_subsection(RESU, k)[1]))[:1]
             for k in ("stage-concordant", "BMI retains", "lipoprotein axis")}
_open_old = {k: sentences(norm(results_subsection(md("01_manuscript/RESULTS.md", PSURF), k)[1]))[:1]
             for k in _open_new}
check("§4 (1) the staging, MVMR and lipid subsections still open with their design sentences (unchanged)",
      all(_open_new[k] and _open_new[k] == _open_old[k] for k in _open_new), f"{_open_new}")
_flag = [p[:40] for p in paras(RESU) + paras(DISC)
         if re.search(r"edge family|null battery|node block", sentences(p)[0] if sentences(p) else "", re.I)]
_lcb = lint(r'only the methodological staging-bound paragraph opens with "([^"]+)"')
check("§4 (2) exactly one Results/Discussion paragraph opens on a flagged term, and it is the named one",
      _lcb and len(_flag) == 1 and _flag[0].startswith(_lcb.group(1)), f"{_flag}")
_f4t = lint(r'the Figure 4 legend title is "([^"]+)"')
# Round 10 superseded the R7 title ("biological directions" implied more than the displayed test).
# The R7 quote is checked against v4.5, the last package that carried it, and the successor against
# the live legend, so neither a revert nor a silent third wording can pass.
_leg45 = io.open(os.path.join(ROOT, "submission package v4.5", "01_manuscript", "FIGURE_LEGENDS.md"),
                 encoding="utf-8").read()
check("§4 (5) the Figure 4 legend title is as quoted (v4.5), and its round-10 successor ships",
      _f4t and f"**Figure 4 | {_f4t.group(1)}.**" in _leg45
      and "**Figure 4 | Cross-ancestry portability: shared directional MR signals, uncertain topology.**" in LEG,
      _f4t and _f4t.group(1))
check("§4 (6) the kidney paragraph names the open question and the limitations end on the next tests",
      "whether adiposity carries more kidney risk in East Asians is a question" in _anc
      and _dp_[-1].split(". ")[-1].startswith("The decisive next tests") if _dp_ else False)
_old_refs = md("01_manuscript/REFERENCES_NUMBERED.md", PSURF)


def ref_no(pattern, refs=None):
    """The number of the ONE reference entry whose text matches `pattern` (None unless exactly one does)."""
    hits = [int(m.group(1)) for m in re.finditer(r"^(\d+)\. (.+)$", refs if refs is not None else REFS, flags=re.M)
            if re.search(pattern, m.group(2))]
    return hits[0] if len(hits) == 1 else None


# 28 September 2026: round 11 dropped Reference 47 (Wei et al., the Taiwan Biobank) with the comparator, so
# 48-56 became 47-55, and appended the code deposit as 56. R7's claim - Packer at 53, the list unchanged
# from the reviewed package - is checked in v4.6, the last list it described. The live list must be
# EXACTLY v4.6's without Wei plus one new last entry, the deposit: so no haemodynamic source (or anything
# else) was added, and the retired Wei entry cannot return.
_refs46 = p46("01_manuscript/REFERENCES_NUMBERED.md")
_disc46 = p46("01_manuscript/DISCUSSION.md")
_n46 = len(re.findall(r"^\d+\. ", _refs46, flags=re.M))
_wei46 = ref_no(r"^Wei CY", _refs46)
# 29 September 2026: round 11 also wrote three abbreviated page ranges in full (512-25 -> 512-525, 304-14 ->
# 304-314 and one more); v4.6's entries are compared with their ranges expanded, so that and nothing else may differ.
_full_pp = lambda e: re.sub(r":(\d+)-(\d+)\.", lambda m: f":{m.group(1)}-{m.group(1)[:len(m.group(1)) - len(m.group(2))]}"
                           f"{m.group(2)}." if len(m.group(2)) < len(m.group(1)) else m.group(0), e)
# 1 October 2026: three author names were restored to their PubMed spelling; only these three may differ.
_DIA46 = {"Jurgenson T": "J\u00fcrgenson T", "Sveinbjornsson G": "Sveinbj\u00f6rnsson G", "Sipila TP": "Sipil\u00e4 TP"}
def _dia46(e):
    for a, b in _DIA46.items():
        e = e.replace(a, b)
    return e
_expect = [_dia46(_full_pp(ref_entry(i, _refs46))) for i in range(1, _n46 + 1) if i != _wei46]
check(f"§4 Reference 53 was Packer and the list unchanged from {PREV_VERSION} through v4.6; round 11 dropped only "
      "Wei [47] (Taiwan Biobank) and appended only the deposit [56], so Packer is 52 (no haemodynamic source added)",
      "Packer" in ref_entry(53, _refs46) and _n46 == 56
      and [ref_entry(i, _refs46) for i in range(1, 57)] == [ref_entry(i, _old_refs) for i in range(1, 57)]
      and all(ref_entry(i, _refs46) for i in (23, 24, 47, 54, 55))
      and _wei46 == 47 and "Taiwan Biobank" in ref_entry(47, _refs46)
      and _refn == list(range(1, len(_expect) + 2)) and [ref_entry(i) for i in range(1, len(_expect) + 1)] == _expect
      and "Zenodo" in ref_entry(len(_expect) + 1) and "[Software]" in ref_entry(len(_expect) + 1)
      and ref_no(r"^Wei CY") is None and "Taiwan Biobank" not in REFS
      and ref_no(r"^Packer M\. Epicardial") == 52, f"v4.6 entries={_n46} Wei={_wei46} live={len(_refn)}")
# 28 September 2026: the two trial references are renumbered by round 11 (54-55 -> 53-54). Their numbers are
# DERIVED from each list (the semaglutide and tirzepatide HFpEF trials), so the check asserts the claim -
# the trials are cited as context beside "Those trials came first" - in v4.6 and now.
_trials = lambda refs: (ref_no(r"^Kosiborod MN", refs), ref_no(r"^Packer M, Zile MR", refs))
_t46, _t47 = _trials(_refs46), _trials(REFS)
check("§4 the two HFpEF trial references stay context: 'Those trials came first' beside them "
      "([54,55] through v4.6, renumbered by round 11)",
      _t46 == (54, 55) and f"[{_t46[0]},{_t46[1]}]. Those trials came first" in _disc46
      and None not in _t47 and _t47[1] == _t47[0] + 1 and f"[{_t47[0]},{_t47[1]}]. Those trials came first" in DISC
      and DISC.count("Those trials came first") == 1, f"v4.6={_t46} live={_t47}")
# Round 8 reordered the clause so [53] follows the epicardial route it supports and haemodynamic load
# is left uncited; the round-7 form put haemodynamic load first, inside the cited clause.
# 28 September 2026: Packer's number is DERIVED from the live list (52 since round 11 dropped Reference 47).
_pk = ref_no(r"^Packer M\. Epicardial")
check(f"§4 the Packer citation follows the epicardial route only, haemodynamic load uncited (it did not in {PREV_VERSION})",
      _pk and re.search(rf"epicardial adiposity driving inflammatory myocardial remodelling \[{_pk}\], or haemodynamic load", DISC)
      and "haemodynamic load, epicardial adiposity and inflammatory myocardial remodelling"
      in md("01_manuscript/DISCUSSION.md", PSURF), f"Packer={_pk}")

# ================================== 5. figures ===================================================
_ga = SURF["03_main_figures/GraphicalAbstract.pdf"]
_ga_old = PSURF["03_main_figures/GraphicalAbstract.pdf"]
_gq = lint(r'"(\(80% estimated not via CAD\))"; still (\+0\.\d+)')
check("§5 graphical abstract: the qualifier and the value print as the letter says; the old qualifier is gone",
      _gq and _gq.group(1) in _ga and _gq.group(2) in _ga and "(~80% not mediated via CAD)" not in _ga
      and "(~80% not mediated via CAD)" in _ga_old)
_gsub = lambda t: next((l for l in t.split("\n") if l.startswith("Bidirectional Mendelian randomization")), None)
_title = re.search(r"\*\*Title:\*\* (.+)", ABS).group(1)
check("§5 graphical abstract: subtitle not adopted (unchanged, no 'genetically inferred'); its title is the "
      "manuscript title's main clause",
      _gsub(_ga) and _gsub(_ga) == _gsub(_ga_old) and "genetically inferred" not in _ga.lower()
      and _title.split(":")[0] in _ga.replace("\n", " "))
_f1 = SURF["03_main_figures/Figure1.pdf"]
_f1n = lint(r'"(\(native units; not comparable across rows\))"; "([^"]+)"')
check("§5 Figure 1: the panel-c axis note and the legend title are as quoted",
      _f1n and _f1n.group(1) in _f1 and f"**Figure 1 | {_f1n.group(2)}.**" in LEG)
_f2 = SURF["03_main_figures/Figure2.pdf"]
# 28 September 2026: round 11 relabelled panel a "estimated ~80% not via CAD" (dropping "(common driver)")
# and the legend's "(common driver)" became "in parallel". R7's "kept" is checked in v4.6, the last
# package that carried it; the successor label and legend are checked live, the retired label must be
# gone from both, and the review's optional "common upstream association" is still adopted nowhere.
_f2_46 = p46("03_main_figures/Figure2.pdf")
_leg2 = lambda leg: leg[leg.find("**Figure 2 |"): leg.find("**Figure 3 |")] if "**Figure 2 |" in leg else ""
_leg2_46, _leg2_now = _leg2(p46("01_manuscript/FIGURE_LEGENDS.md")), _leg2(LEG)
check("§5 Figure 2: 'common driver' kept through v4.6 beside '~80% not via CAD'; round 11 relabels panel a "
      "'estimated ~80% not via CAD' and the legend says 'in parallel'; 'common upstream association' nowhere",
      "common driver" in _f2_46 and "~80% not via CAD" in _f2_46 and "(common driver)" in _leg2_46
      and "estimated ~80% not via CAD" in _f2 and "common driver" not in _f2
      and _leg2_now and "(common driver)" not in _leg2_now and "in parallel" in _leg2_now
      and "common upstream association" not in ALLTXT)
check("§5 Figure 2: the Methods use the term (as 'common upstream driver')",
      re.search(r"common (upstream )?driver", METH) is not None)
_f3 = SURF["03_main_figures/Figure3.pdf"]
check("§5 Figure 3: the axis reads 'MR estimate' and the CAUSE calibration panel is kept",
      "MR estimate (log-OR)" in _f3 and "correlated-marker negative control" in re.sub(r"\s+", " ", _f3)
      and _f3.count("CAUSE Δ-ELPD z") == 2)
_causal = re.compile(r"causal (effect|estimate)", re.I)
for _fg in ("03_main_figures/Figure1.pdf", "03_main_figures/Figure3.pdf", "03_main_figures/Figure4.pdf",
            "04_supplementary/SupplFig2.pdf", "04_supplementary/SupplFig5.pdf", "04_supplementary/SupplFig6.pdf"):
    check(f"§5 {os.path.basename(_fg)}: no 'causal effect/estimate' axis text (it had one in {PREV_VERSION})",
          not _causal.search(SURF[_fg]) and _causal.search(PSURF[_fg]))
_s2 = SURF["04_supplementary/SupplFig2.pdf"]
check("§5 S2: 'Adiposity established (strong)' and 'IVW MR estimate'; no 'causal' label left",
      "Adiposity established (strong)" in _s2 and "IVW MR estimate" in _s2 and "causal" not in _s2.lower())
check("§5 S5 and S6 axes read as quoted",
      "IVW MR estimate (95% CI)" in SURF["04_supplementary/SupplFig5.pdf"]
      and "MR estimate (per SD)" in SURF["04_supplementary/SupplFig6.pdf"])
_s7s = lint(r'the S7 legend sentence "([^"]+)" is removed')
check(f"§5/§7 the S7 revision-history sentence is gone from both SI representations (it was in {PREV_VERSION})",
      _s7s and _s7s.group(1) not in norm(SIMD) and _s7s.group(1) not in norm(md("04_supplementary/SUPPLEMENTARY_INFORMATION.docx"))
      and _s7s.group(1) in norm(md("04_supplementary/SUPPLEMENTARY_INFORMATION.md", PSURF)))
# Round 10: the header is "v4.5 file"; replacing PKG_VERSION to match "v4.4 file" only worked while the
# build cut v4.5. The table is what is counted, whatever version its header names.
_f5t = re.search(r"\| Item \| Recommendation \| Disposition \| v[\d.]+ file \|\n\|[-| ]+\|\n((?:\|.*\|\n?)+)", SEC.get(5, ""))
_nad = sum(1 for l in (_f5t.group(1).split("\n") if _f5t else []) if re.search(r"not adopted|panel kept", l, re.I))
_n3 = lint(r"\((\w+) figure items,")
check("§5 the number of optional figure suggestions not adopted matches the introduction",
      _n3 and WORDNUM.get(_n3.group(1), -1) == _nad, f"table={_nad} intro={_n3 and _n3.group(1)}")
# Figure 4e / S6a swap
_f4 = SURF["03_main_figures/Figure4.pdf"]
_s6 = SURF["04_supplementary/SupplFig6.pdf"]
_f4o, _s6o = PSURF["03_main_figures/Figure4.pdf"], PSURF["04_supplementary/SupplFig6.pdf"]
check("§5 swap: Figure 4 now draws the kidney panel and S6 the anomalies — and the reverse held before",
      "SBP → CKD" in _f4 and "BMI → CKD" in _f4 and "HbA1c→HF" not in _f4
      and "HbA1c→HF" in _s6 and "CKD" not in _s6
      and "HbA1c→HF" in _f4o and "CKD" not in _f4o and "SBP → CKD" in _s6o)
_f4ps = printed_ps(_f4)
_used, _unmatched = set(), []
for r in RC:
    j = next((i for i, s in enumerate(_f4ps) if i not in _used and same_at(s, float(r["p"]))), None)
    if j is None:
        _unmatched.append((r["exposure"], r["source"], r["p"]))
    else:
        _used.add(j)
check("§5 Figure 4e prints each of renal_contrast.csv's eight P values at its printed precision",
      len(RC) == 8 and not _unmatched, f"unmatched={_unmatched} printed={_f4ps}")
_nd = lint(r"Figure 4e now shows both kidney-damage edges in (\w+) designs over (\w+) outcomes, per SD")
check("§5 Figure 4e: four designs over three outcomes (renal_contrast.csv), per SD, as the legend says",
      _nd and WORDNUM[_nd.group(1)] == len({r["source"] for r in RC})
      and WORDNUM[_nd.group(2)] == len({r["outcome_definition"] for r in RC})
      and f"in {_nd.group(1)} designs over {_nd.group(2)} outcomes, per SD" in LEG)
check("§5 swap carried through the Results callouts and the S6 legend",
      "(Figure 4e)" in _kb and "(Supplementary Figure S6a)" in RESU
      and re.search(r"\(\*\*a\*\*\) Three single-cohort Biobank Japan anomalies", SIMD) is not None)
check("§5 swap carried through STROBE rows 11d and 13e",
      "the kidney-damage edges across ancestries" in strobe_row(STROBE, "11d")
      and "Supplementary Figure S6 (the single-cohort Biobank Japan anomalies" in strobe_row(STROBE, "13e")
      and "the single-cohort adjudication" in strobe_row(md("02_cover_declarations/STROBE_MR_CHECKLIST.md", PSURF), "11d"))
_sdm = next((l for l in md("05_source_data/SOURCE_DATA_MANIFEST.md").split("\n") if l.startswith("| Figure 4 |")), "")
_f5 = rows_csv(os.path.join(PKG, "05_source_data", "fig5_source.csv"))
_f5k = [r for r in _f5 if "CKD" in r["row"]]
_rck = {(r["exposure"], r["source"]): r for r in RC}
_f5ok = len(_f5k) == 8 and all(
    (lambda k: k in _rck and abs(float(_rck[k]["b_perSD"]) - float(r["b"])) < 1e-9
     and abs(float(_rck[k]["se_perSD"]) - float(r["se"])) < 1e-9)((r["row"].split()[0], r["row"].split()[-1]))
    for r in _f5k)
check("§5 the source-data map lists fig5_source.csv under Figure 4, and it holds the eight kidney estimates",
      "`fig5_source.csv`" in _sdm and _f5ok, f"rows={len(_f5k)}")
check("§5 there are still four main figures", sorted(_leg_panels) == [str(i) for i in range(1, 5)])

# ================================== 6. front matter (Word) =======================================
_tp_l = lint(r"Title page: done\. (\d+) page \(" + V_OLD + r": (\d+)\)")
_cl_l = lint(r"Cover letter: done\. (\d+) page \(" + V_OLD + r": (\d+)\), dated ([A-Z][a-z]+ \d{1,2}, \d{4})")
_ri_l = lint(r"The heading and all (\w+) rows fall on manuscript page (\d+) \(" + V_OLD + r": split across pages (\d+)–(\d+)\)")
_ab_l = lint(r"(\d+) words over the four paragraphs \(" + V_OLD + r": (\d+)\)")
_ab_l1 = lint(r"\((\d+) words by Microsoft Word's own count")
check("§6 the cover letter carries the date the letter gives (.md and .docx), not the old one",
      _cl_l and _cl_l.group(3) in COVER and _cl_l.group(3) in md("02_cover_declarations/COVER_LETTER.docx")
      and _cl_l.group(3) not in md("02_cover_declarations/COVER_LETTER.md", PSURF))
# 28 September 2026: round 11 changed the title page (H1 "Title page"; BS/MS degrees for two authors), the
# Declarations and the Additional-file table. R7's "unchanged" is checked from the reviewed package through
# v4.6, the last package it described. The live files must be v4.6 plus EXACTLY the round-11 edits: the
# title page is v4.6 again once those three edits are undone (each must occur once, so a revert or any
# further change fails); the Declarations may differ only in the paragraphs round 11 names, each carrying
# its successor wording.
def _undo(text, pairs):
    for new, old in pairs:
        if text.count(new) != 1:
            return None
        text = text.replace(new, old)
    return text


_R11_TP = (("# Title page\n", "# Front Matter\n"), ("Son Tung Nguyen, BS —", "Son Tung Nguyen —"),
           ("Trang Huyen Nguyen, MS —", "Trang Huyen Nguyen —"))
_tp46 = p46("02_cover_declarations/TITLE_PAGE.md")
check(f"§6 title page wording unchanged from {PREV_VERSION} through v4.6; round 11 changed only the H1 ('Title page') "
      "and two degrees; the title itself unchanged",
      _tp46 == md("02_cover_declarations/TITLE_PAGE.md", PSURF)
      and _undo(md("02_cover_declarations/TITLE_PAGE.md"), _R11_TP) == _tp46)
_SW_FIELDS = ("Project name:", "Project home page:", "Archived version:", "Operating system(s):", "Programming language:",
              "Other requirements:", "Licence:", "Any restrictions to use by non-academics:")


def _decl_kind(u, new):
    """Which round-11 Declarations edit a changed paragraph (.md) or unit (.docx) is; None if none is."""
    s = re.sub(r"\s+", " ", u.replace("**", "")).strip()
    if s.startswith("Ethics approval and consent to participate."):
        return "ethics" if not new or "no new ethics approval or participant consent was required" in s else None
    if s.startswith("Availability of data and materials."):
        # 28 September 2026 (midpoint audit): the code sentence names the result tables, not the inputs, and
        # cites the deposit after its DOI.
        return "availability" if not new or ("Taiwan Biobank" not in s and "derived result tables it produces" in s
                                             and re.search(r"release v[\d.]+, https://doi\.org/10\.5281/zenodo\.\d+ \[56\]", s)) else None
    if s.startswith("Acknowledgements."):
        return "ack" if not new or "UK Biobank)" in s else None
    if new and s.startswith(_SW_FIELDS):
        return "software"
    if s.startswith("| File | Format"):                        # the .md table is one paragraph
        fm = [f.strip() for f in re.findall(r"\| Additional file \d \| ([^|]+) \|", s)]
        ok = fm == ([".docx", ".docx", ".xlsx", ".zip"] if new else ["DOCX", "DOCX", "XLSX", "ZIP"])
        return "table" if ok and (("29 worksheets" in s) != new) else None
    if s in ((".docx", ".xlsx", ".zip") if new else ("DOCX", "XLSX", "ZIP")):
        return "format"
    if s.startswith("Data sources, the complete 132-edge network"):
        return "af3" if (("29 worksheets" not in s and "one table per worksheet" not in s
                           and s.endswith("sensitivity tables, indexed by a contents sheet.")) if new else "29 worksheets" in s) else None
    return None


def _udiff(old, new):
    from collections import Counter
    co, cn = Counter(old), Counter(new)
    return sorted(str(_decl_kind(u, True)) for u in (cn - co).elements()), \
        sorted(str(_decl_kind(u, False)) for u in (co - cn).elements())


_decl46_md = p46("02_cover_declarations/DECLARATIONS.md")
_dmd = _udiff(paras(_decl46_md), paras(md("02_cover_declarations/DECLARATIONS.md")))
_ddx = _udiff(docx_units(os.path.join(P46, "02_cover_declarations", "DECLARATIONS.docx")),
              docx_units(os.path.join(PKG, "02_cover_declarations", "DECLARATIONS.docx")))
_K4 = ["ack", "availability", "ethics"]
check(f"§6 Declarations unchanged from {PREV_VERSION} through v4.6 (.md bytes and .docx text); round 11 changed only "
      "the ethics, data-availability (no Taiwan Biobank; software block; deposit [56]), acknowledgement and "
      "Additional-files entries",
      _decl46_md == md("02_cover_declarations/DECLARATIONS.md", PSURF)
      and p46("02_cover_declarations/DECLARATIONS.docx") == md("02_cover_declarations/DECLARATIONS.docx", PSURF)
      and _dmd == (sorted(_K4 + ["table"] + ["software"] * len(_SW_FIELDS)), sorted(_K4 + ["table"]))
      and _ddx == (sorted(_K4 + ["af3"] + ["software"] * len(_SW_FIELDS) + ["format"] * 4), sorted(_K4 + ["af3"] + ["format"] * 4))
      and "Taiwan Biobank" not in md("02_cover_declarations/DECLARATIONS.md") + md("02_cover_declarations/DECLARATIONS.docx"),
      f"md(new, gone)={_dmd} docx(new, gone)={_ddx}")


def addfile_table(pkg):
    d = _docx.Document(os.path.join(pkg, "01_manuscript", "CKM_Paper4_manuscript.docx"))
    for t in d.tables:
        cells = [[c.text for c in r.cells] for r in t.rows]
        if cells and cells[0][:2] == ["File", "Format"]:
            return cells
    return None


# 28 September 2026: round 11 wrote the formats as file extensions and dropped the worksheet count from
# Additional file 3. R7's "unchanged" is checked through v4.6; the live table must be v4.6's with exactly
# those two edits applied, so any other change - or a revert - fails.
def _af_r11(t):
    if not t or len(t) != 5 or ", across 29 worksheets." not in t[3][3]:
        return None
    out = [r[:] for r in t]
    for r in out[1:]:
        r[1] = "." + r[1].lower()
    out[3][3] = t[3][3].replace(", across 29 worksheets.", ", indexed by a contents sheet.")   # midpoint audit (2026-09-28)
    return out


_af46 = addfile_table(P46)
check(f"§6 the manuscript's Additional-file table is unchanged from {PREV_VERSION} through v4.6; round 11 changed only "
      "the Format column (.docx/.docx/.xlsx/.zip) and the Additional file 3 worksheet count",
      _af46 is not None and _af46 == addfile_table(PREV) and _af_r11(_af46) is not None
      and addfile_table(PKG) == _af_r11(_af46), f"{addfile_table(PKG)}")
# Round 10 changed the Methods again (the UK-Biobank-free refit, the overlap statement, seeding). This
# check is R7's claim about what changed from the reviewed package to the revision, so it compares
# against v4.5, the last package before round 10; round 10's changes are verified by its own letter.
_meth45 = io.open(os.path.join(ROOT, "submission package v4.5", "01_manuscript", "METHODS.md"),
                  encoding="utf-8").read()
_mp_new, _mp_old = paras(_meth45), paras(md("01_manuscript/METHODS.md", PSURF))
_mdiff = [p for p in _mp_new if p not in _mp_old]
# Between v4.3 and v4.4 only the kidney-interaction paragraph changed. Round 8 changed two further
# sentences, both of which the letter names: the study-design label (summary-data, predominantly
# two-sample) and the purpose of the KoGES triangulation. The check enumerates what may differ instead
# of counting to one, so a THIRD undocumented change still fails.
_kid = [p for p in _mdiff if "renal contrasts" in p]
_doc = [p for p in _mdiff if "summary-data Mendelian randomization" in p
        or "outside hospital-based ascertainment" in p]
check(f"§6 the Methods changed from {PREV_VERSION} only in the kidney paragraph and the two sentences the letter names",
      len(_mp_new) == len(_mp_old) and len(_kid) == 1
      and "interaction is tested against each of the three East Asian estimates" in _kid[0]
      and len(_mdiff) == len(_kid) + len(_doc), f"{len(_mdiff)} changed, {len(_doc)} documented")


def word_measure(jobs):
    import win32com.client as win32
    import pythoncom
    tmp = tempfile.mkdtemp(prefix="r7word_")
    out = {}
    pythoncom.CoInitialize()
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        for key, src, kind in jobs:
            dst = os.path.join(tmp, key + "_" + os.path.basename(src))
            shutil.copyfile(src, dst)                      # Word never opens the shipped file itself
            d = word.Documents.Open(os.path.abspath(dst), ReadOnly=True, AddToRecentFiles=False)
            try:
                d.Repaginate()
                r = {"pages": d.ComputeStatistics(2)}
                if kind == "manuscript":
                    ps = d.Paragraphs
                    idx, ri = {}, None
                    for i in range(1, min(ps.Count, 150) + 1):
                        tx = ps(i).Range.Text.strip()
                        lab = tx.split(".")[0]
                        if lab in ("Background", "Methods", "Results", "Conclusions") and tx.startswith(lab + ".") \
                                and lab not in idx:
                            idx[lab] = i
                        if tx == "Research Insights" and ri is None:
                            ri = i
                    r["abstract_paras"] = [ps(idx[k]).Range.Text.strip() for k in
                                           ("Background", "Methods", "Results", "Conclusions") if k in idx]
                    if len(idx) == 4:
                        rng = d.Range(ps(idx["Background"]).Range.Start, ps(idx["Conclusions"]).Range.End)
                        r["abstract_words"] = rng.ComputeStatistics(0)
                    r["ri_heading_page"] = ps(ri).Range.Information(3) if ri else None
                    for ti in range(1, d.Tables.Count + 1):
                        t = d.Tables(ti)
                        if t.Range.Text.strip().startswith("What is currently known"):
                            r["ri_table_pages"] = (d.Range(t.Range.Start, t.Range.Start).Information(3),
                                                   d.Range(t.Range.End - 1, t.Range.End - 1).Information(3))
                            r["ri_rows"] = t.Rows.Count
                            r["ri_rows_may_break"] = [bool(t.Rows(k).AllowBreakAcrossPages) for k in range(1, t.Rows.Count + 1)]
                            break
                if kind == "title":
                    ps = d.Paragraphs
                    kw = [i for i in range(1, ps.Count + 1) if ps(i).Range.Text.strip() == "Keywords"]
                    r["keywords_page"] = ps(kw[-1] + 1).Range.Information(3) if kw and kw[-1] < ps.Count else None
                out[key] = r
            finally:
                d.Close(False)
    finally:
        word.Quit()
        pythoncom.CoUninitialize()
        shutil.rmtree(tmp, ignore_errors=True)
    return out


_WORD_LABELS = ["§6 Word: the title page is the letter's page count (previous version: its count), keywords on page 1",
                "§6 Word: the cover letter is the letter's page count (previous version: its count)",
                "§6 Word: the Research Insights heading and every table row fall on the letter's page "
                "(previous version: split as stated); no row may break",
                "§6/§7 Word: ComputeStatistics over the four FULL-abstract paragraphs gives the letter's counts",
                "§6 Word: the paragraphs Word counted are the shipped ABSTRACT.md FULL paragraphs",
                "§6 Word rendered copies only: the shipped .docx files are byte-unchanged"]
if SKIP_RERUN:
    for _l in _WORD_LABELS:
        skipped(_l)
else:
    _dx = {k: os.path.join(pkg, sub, f) for k, pkg, sub, f in (
        ("tp_new", PKG, "02_cover_declarations", "TITLE_PAGE.docx"), ("tp_old", PREV, "02_cover_declarations", "TITLE_PAGE.docx"),
        ("cl_new", PKG, "02_cover_declarations", "COVER_LETTER.docx"), ("cl_old", PREV, "02_cover_declarations", "COVER_LETTER.docx"),
        ("ms_new", PKG, "01_manuscript", "CKM_Paper4_manuscript.docx"), ("ms_old", PREV, "01_manuscript", "CKM_Paper4_manuscript.docx"))}
    _pre = {k: md5f(p) for k, p in _dx.items()}
    try:
        WM = word_measure([(k, p, "title" if k.startswith("tp") else "manuscript" if k.startswith("ms") else "letter")
                           for k, p in _dx.items()])
    except Exception as exc:
        WM = {"error": str(exc)}
    _w = lambda k, f: WM.get(k, {}).get(f)
    check(_WORD_LABELS[0], _tp_l and (_w("tp_new", "pages"), _w("tp_old", "pages")) == tuple(map(int, _tp_l.groups()))
          and _w("tp_new", "keywords_page") == 1, f"letter={_tp_l and _tp_l.groups()} word={WM.get('tp_new')},{WM.get('tp_old')}")
    check(_WORD_LABELS[1], _cl_l and (_w("cl_new", "pages"), _w("cl_old", "pages")) == (int(_cl_l.group(1)), int(_cl_l.group(2))),
          f"letter={_cl_l and _cl_l.groups()} word={WM.get('cl_new')},{WM.get('cl_old')}")
    check(_WORD_LABELS[2], _ri_l and _w("ms_new", "ri_heading_page") == int(_ri_l.group(2))
          and _w("ms_new", "ri_table_pages") == (int(_ri_l.group(2)),) * 2
          and _w("ms_new", "ri_rows") == WORDNUM.get(_ri_l.group(1), -1)
          and _w("ms_old", "ri_heading_page") == int(_ri_l.group(3))
          and _w("ms_old", "ri_table_pages") == (int(_ri_l.group(3)), int(_ri_l.group(4)))
          and _w("ms_new", "ri_rows_may_break") and not any(_w("ms_new", "ri_rows_may_break")),
          f"letter={_ri_l and _ri_l.groups()} new={WM.get('ms_new', {}).get('ri_table_pages')} "
          f"old={WM.get('ms_old', {}).get('ri_table_pages')} break={WM.get('ms_new', {}).get('ri_rows_may_break')}")
    check(_WORD_LABELS[3], _ab_l and _ab_l1 and int(_ab_l1.group(1)) == int(_ab_l.group(1))
          and (_w("ms_new", "abstract_words"), _w("ms_old", "abstract_words")) == tuple(map(int, _ab_l.groups()))
          and _w("ms_new", "abstract_words") <= int(_lim.group(1)),
          f"letter={_ab_l and _ab_l.groups()} word=({_w('ms_new', 'abstract_words')}, {_w('ms_old', 'abstract_words')})")
    _mdp = [norm(p) for p in paras(_abs_full)]
    check(_WORD_LABELS[4], _w("ms_new", "abstract_paras") and [norm(p) for p in _w("ms_new", "abstract_paras")] == _mdp,
          f"{[p[:30] for p in (_w('ms_new', 'abstract_paras') or [])]}")
    check(_WORD_LABELS[5], all(md5f(p) == _pre[k] for k, p in _dx.items()))

# ================================== 7. further corrections =======================================
RI_ = rows_csv(os.path.join(RES, "renal_interaction.csv"))
_std = io.open(os.path.join(SCR, "14_standardise.py"), encoding="utf-8").read()
SD_SBP = float(re.search(r"^SD_SBP\s*=\s*([\d.]+)", _std, flags=re.M).group(1))


def ztest(b1, s1, b2, s2):
    z = (b1 - b2) / math.sqrt(s1 ** 2 + s2 ** 2)
    return math.erfc(abs(z) / math.sqrt(2))


_recomp = {}
for exp in ("SBP", "BMI"):
    e = _rck[(exp, "EUR")]
    for key in ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO"):
        a = _rck[(exp, key)]
        _recomp[(exp, key)] = ztest(float(e["b_perSD"]), float(e["se_perSD"]), float(a["b_perSD"]), float(a["se_perSD"]))
_ri_map = {(r["exposure"], r["comparator"]): float(r["p"]) for r in RI_}
check("§7.1 renal_interaction.csv is reproduced by a z-test on renal_contrast.csv (all six comparisons)",
      len(_ri_map) == 6 and all(abs(_recomp[k] - _ri_map[k]) <= 1e-6 * max(_ri_map[k], 1e-12) + 1e-12 for k in _recomp),
      f"{[(k, _recomp[k], _ri_map.get(k)) for k in _recomp]}")
NCKD = rows_csv(os.path.join(RES, "network_ckd.csv"))
_eur_sbp = edge_row(NCKD, "SBP", "CKD")
check("§7.1 the European SBP per-SD value is network_ckd.csv's per-mmHg IVW × SD_SBP (14_standardise.py)",
      _eur_sbp and abs(float(_rck[("SBP", "EUR")]["b_native"]) - float(_eur_sbp["ivw_b"])) < 5e-7
      and abs(float(_rck[("SBP", "EUR")]["b_perSD"]) - float(_rck[("SBP", "EUR")]["b_native"]) * SD_SBP) < 1e-5)
_lt = re.findall(r"^\| (SBP|BMI)→CKD \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", SEC.get(7, ""), flags=re.M)
_ltok = len(_lt) == 2 and all(same_at(cell.strip(), _ri_map[(exp, key)])
                              for exp, *cells in _lt for cell, key in zip(cells, ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO")))
check("§7.1 every interaction P in the letter's table is renal_interaction.csv's at the printed precision",
      _ltok, f"{_lt}")
check("§7.1 SBP→CKD: no interaction against any East Asian estimate; BMI→CKD: significant only within TPMI",
      all(_ri_map[("SBP", k)] >= 0.05 for k in ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO"))
      and [k for k in _ri_map if _ri_map[k] < 0.05] == [("BMI", "EAS_TPMI")]
      and 0.05 <= _ri_map[("BMI", "EAS_ZERO")] < 0.1)
_ee = lint(r"the East Asian estimates \((\+\d+\.\d+), (\+\d+\.\d+), (\+\d+\.\d+) per SD\) exceed the European (\+\d+\.\d+)")
check("§7.1 the BMI→CKD estimates the letter quotes (BBJ, TPMI, zero-overlap; EUR) are renal_contrast.csv's",
      _ee and all(same_at(v, float(_rck[("BMI", k)]["b_perSD"])) for v, k in
                  zip(_ee.groups(), ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO", "EUR")))
      and all(float(_rck[("BMI", k)]["b_perSD"]) > float(_rck[("BMI", "EUR")]["b_perSD"]) for k in ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO")),
      f"{_ee and _ee.groups()}")
check("§7.1 both Taiwanese designs use PheCode 585.3; Europe uses eGFR < 60",
      _rck[("BMI", "EAS_TPMI")]["outcome_definition"] == _rck[("BMI", "EAS_ZERO")]["outcome_definition"] == "PheCode 585.3"
      and _rck[("BMI", "EUR")]["outcome_definition"].startswith("eGFR < 60") and "PheCode 585.3" in RESU)
_old_res = md("01_manuscript/RESULTS.md", PSURF)
_oi = re.search(r"neither ancestry interaction approached significance \(SBP→CKD \*P\* = ([\d.]+); BMI→CKD \*P\* = ([\d.]+)\)", _old_res)
_li = lint(r"neither interaction approached significance \(SBP→CKD P = ([\d.]+); BMI→CKD P = ([\d.]+)\)")
check(f"§7.1 {PREV_VERSION} did report both as non-significant, and those were the Biobank Japan comparisons",
      _oi and _li and _oi.groups() == _li.groups() and same_at(_oi.group(1), _ri_map[("SBP", "EAS_BBJ")])
      and same_at(_oi.group(2), _ri_map[("BMI", "EAS_BBJ")]), f"old={_oi and _oi.groups()} letter={_li and _li.groups()}")
_q71 = next((q for q in QUOTES if q.startswith("Its East Asian estimates were larger")), "")
check("§7.1 the Results carry the quoted BMI→CKD sentence", _q71 and norm(_q71) in norm(RESU))
_tab_k = next((l for l in TAB.split("\n") if "kidney damage" in l), "")
_leg_e = re.search(r"\(\*\*e\*\*\)(.*?)\(\*\*f\*\*\)", LEG[LEG.find("**Figure 4 |"):], flags=re.S) \
    if "**Figure 4 |" in LEG else None
# The Methods diff legitimately holds three paragraphs now (round 8 changed the design label and the
# KoGES purpose), so the kidney paragraph is selected by name rather than by position.
_meth_k = next((p for p in _mdiff if "renal contrasts" in p), "")
_three = lambda t: all(re.search(p, t) for p in (r"TPMI", r"Biobank Japan", r"zero[ -]overlap"))
check("§7.1 the Discussion, Methods, Table 1 and Figure 4 legend report all three comparators",
      _three(_anc) and "each of the three East Asian estimates" in _meth_k and "Biobank Japan" in _meth_k
      and _three(_tab_k) and _leg_e and _three(_leg_e.group(1)))
_s17 = strobe_row(STROBE, "17")
check("§7.1 STROBE item 17 reports only SBP→CKD", "SBP→CKD" in _s17 and "BMI→CKD" not in _s17)
_ai_old = re.search(r"interaction \*P\* = ([\d.]+)\)", md("01_manuscript/ABSTRACT.md", PSURF))
_ai_new = re.search(r"zero-overlap ([+][\d.]+), \*P\* = [^;]+; interaction \*P\* = ([\d.]+)\)", ABS)
_lab = lint(r"The Abstract's interaction P moved from ([\d.]+) to ([\d.]+), the zero-overlap comparator")
check("§7.1 the Abstract's interaction P moved as stated, and is the zero-overlap comparator it sits beside",
      _ai_old and _ai_new and _lab and (_ai_old.group(1), _ai_new.group(2)) == _lab.groups()
      and same_at(_ai_new.group(2), _ri_map[("SBP", "EAS_ZERO")])
      and same_at(_ai_new.group(1), float(_rck[("SBP", "EAS_ZERO")]["b_perSD"])),
      f"old={_ai_old and _ai_old.group(1)} new={_ai_new and _ai_new.groups()} letter={_lab and _lab.groups()}")
_apc = lint(r'the blood-pressure–kidney association "([^"]+)"')
check("§7.1 the Abstract conclusion now says the association 'appears shared across ancestries'",
      _apc and f"the blood-pressure–kidney association {_apc.group(1)}" in ABS)
_old_rc = rows_csv(os.path.join(PREV, "05_source_data", "renal_contrast.csv"))
_old_rck = {(r["exposure"], r["source"]): r for r in _old_rc}
check(f"§1/§7.1 no new analysis: the TPMI and zero-overlap estimates were already shipped in {PREV_VERSION}",
      all(k in _old_rck and _old_rck[k]["b_perSD"] == _rck[k]["b_perSD"] and _old_rck[k]["se_perSD"] == _rck[k]["se_perSD"]
          for k in _rck))
# 7.2 Zheng
_q72 = next((q for q in QUOTES if "reported by Zheng et al. [4]" in q), "")
check("§7.2 the Zheng non-reproduction sentence is in the Discussion; Results and STROBE 13d say the same",
      _q72 and norm(_q72) in norm(DISC) and "is therefore not reproduced for SBP" in RESU
      and "does not reproduce" in strobe_row(STROBE, "13d"))
check(f"§7.2 'outcome size and case definition' is in no shipped file (and was in {PREV_VERSION})",
      absent_everywhere("outcome size and case definition")[0] and present_before("outcome size and case definition"))
# 7.3 SBP precision
_s73 = lint(r"printed as ([\d.]+) per mmHg .*? not ([\d.]+)\. The source value is ([\d.]+), and × ([\d.]+) mmHg it gives "
            r"the printed (\+[\d.]+) per SD; ([\d.]+) gives ([\d.]+)\.")
_srcv = float(_rck[("SBP", "EUR")]["b_native"])
check("§7.3 SBP precision: source value, SD, and both products are as the letter states",
      _s73 and float(_s73.group(3)) == _srcv and float(_s73.group(4)) == SD_SBP
      and same_at(_s73.group(1), _srcv) and same_at(_s73.group(5), _srcv * SD_SBP)
      and f"{float(_s73.group(6)) * SD_SBP:.2f}" == _s73.group(7) and _s73.group(7) != _s73.group(5).lstrip("+"),
      f"{_s73 and _s73.groups()} src={_srcv} SD={SD_SBP}")
check("§7.3 0.0145 per mmHg is printed in the Results, the Discussion and STROBE 11b; 0.014 per mmHg nowhere",
      _s73 and all(f"{_s73.group(1)} per mmHg" in t for t in (RESU, DISC, strobe_row(STROBE, "11b")))
      and absent_everywhere(f"{_s73.group(2)} per mmHg")[0] and present_before(f"{_s73.group(2)} per mmHg"))
# 7.4 Figure 1g
_g = lint(r"the no-stage-3 bar printed P = ([\d.]+ × 10⁻[⁰¹²³⁴⁵⁶⁷⁸⁹]+) while panels a and b printed ([\d.]+ × 10⁻[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")
_f1o = PSURF["03_main_figures/Figure1.pdf"]
_f1ops, _f1ps = printed_ps(_f1o), printed_ps(_f1)
_cac_old = rows_csv(os.path.join(PREV, "05_source_data", "fig1_cac_staging.csv"))
_cac_new = rows_csv(os.path.join(PKG, "05_source_data", "fig1_cac_staging.csv"))
_stat = {r["metric"]: r["value"] for r in rows_csv(os.path.join(PKG, "05_source_data", "fig1_staging_stat.csv"))}
check(f"§7.4 {PREV_VERSION} Figure 1 printed the stale value and the canonical one; {PKG_VERSION} prints only the canonical",
      _g and any(same_at(p, pnum(_g.group(1))[0]) for p in _f1ops)
      and any(abs(pnum(p)[0] - pnum(_g.group(2))[0]) < 1e-12 for p in _f1ops)
      and not any(abs(pnum(p)[0] - pnum(_g.group(1))[0]) < 1e-12 for p in _f1ps)
      and same_at(_g.group(2), float(_stat["perm_p"])), f"old={_f1ops} new={_f1ps}")
_chg = [(a["network"], a["p"], b["p"]) for a, b in zip(_cac_old, _cac_new) if a != b]
_cac3 = io.open(os.path.join(RES, "staging_cac_stage3.txt"), encoding="utf-8").read()
_lc3 = lint(r"the CAC result is unchanged \(([\d.]+); exact P = (\d+)/([\d,]+) = ([\d.]+ × 10⁻[⁰¹²³⁴⁵⁶⁷⁸⁹]+)\)")
# Round 8 also shortened the third category's LABEL (it wrapped over three lines and pushed the
# neighbouring panel's axis title down). The P-value assertion is unchanged; the label is compared
# separately so a silent value change still fails.
_chg_p = [c for c in _chg if c[1] != c[2]]
check("§7.4 after the re-run only the no-stage-3 reference value changed in the panel file",
      len(_cac_old) == len(_cac_new) == 3 and len(_chg_p) == 1 and _chg_p[0][0] == "no stage 3"
      and same_at(f"{float(_chg_p[0][2]):g}", float(_stat["perm_p"])), f"{_chg}")
check("§7.4 the CAC result the letter quotes is staging_cac_stage3.txt's (0.941; 3/25,740 = 1.2e-4)",
      _lc3 and f"concordance = {_lc3.group(1)}" in _cac3 and f"{_lc3.group(2)}/{_lc3.group(3)}" in _cac3
      and same_at(_lc3.group(4), int(_lc3.group(2)) / int(_lc3.group(3).replace(",", "")))
      and any(r["concordance"] == _lc3.group(1) for r in _cac_new))
# 7.5 glyphs
from fontTools.ttLib import TTFont                                           # noqa: E402
FDIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FMAP = {"ArialMT": "arial.ttf", "Arial-BoldMT": "arialbd.ttf", "Arial-ItalicMT": "ariali.ttf",
        "Arial-BoldItalicMT": "arialbi.ttf"}
_CM = {}


def cmap(font):
    if font not in _CM:
        _CM[font] = set(TTFont(os.path.join(FDIR, FMAP[font])).getBestCmap())
    return _CM[font]


def glyph_defects(pdf, tol=0.5):
    ch, W, H = trace_chars(pdf)
    miss, off, unm = set(), [], set()
    for c, (x0, y0, x1, y1), font in ch:
        if c.strip():
            if font.startswith("Symbol"):
                pass                                      # plotmath private encoding; not checkable this way
            elif font not in FMAP:
                unm.add(font)
            elif ord(c) not in cmap(font):
                miss.add(f"U+{ord(c):04X}")
        if x1 > x0 and (x0 < -tol or y0 < -tol or x1 > W + tol or y1 > H + tol):
            off.append(c)
    return len(ch), miss, "".join(off), unm


def defect_files(pkg):
    res = {}
    for p in sorted(glob.glob(os.path.join(pkg, "03_main_figures", "*.pdf")) + glob.glob(os.path.join(pkg, "04_supplementary", "*.pdf"))):
        n, miss, off, unm = glyph_defects(p)
        res[os.path.basename(p)] = (n, miss, off, unm)
    return res


_GD_new, _GD_old = defect_files(PKG), defect_files(PREV)
_bad_new = sorted(k for k, (n, m, o, u) in _GD_new.items() if m or o or u or n < 20)
_bad_old = sorted(k for k, (n, m, o, u) in _GD_old.items() if m or o or u or n < 20)
check("§7.5 U+207B is not in Arial (the installed font file's cmap)", 0x207B not in cmap("ArialMT") and 0x2212 in cmap("ArialMT"))
check(f"§7.5 {PREV_VERSION} Figures 1 and 4 used U+207B; {PKG_VERSION} Figures 1 and 4 (and every figure PDF) do not",
      all("U+207B" in _GD_old[f][1] for f in ("Figure1.pdf", "Figure4.pdf"))
      and not any("\u207b" in SURF[k] for k in SURF if k.endswith(".pdf"))
      and not any("U+207B" in v[1] for v in _GD_new.values()))
_gl = lint(r"glyph-in-font and page-box check, (\d+) figure PDFs \| (\d+) defects \(" + V_OLD + r": (\d+) files\)")
_lmiss = lint(V_OLD + r" PDFs of Figures (\d+) and (\d+) printed the exponent minus")
_loff = lint(V_OLD + r" Supplementary Figures S(\d+) and S(\d+) also drew characters beyond the page edge")
_old_miss = sorted(k for k, (n, m, o, u) in _GD_old.items() if m)
_old_off = sorted(k for k, (n, m, o, u) in _GD_old.items() if o)
check("§7.5/§8 every glyph in all 12 figure PDFs is in its font and on the page; in the previous package the "
      "missing-glyph files and the off-page files are exactly the ones the letter names, and the tally matches",
      _gl and _lmiss and _loff and int(_gl.group(1)) == len(_GD_new) and int(_gl.group(2)) == len(_bad_new) == 0
      and int(_gl.group(3)) == len(_bad_old)
      and _old_miss == [f"Figure{n}.pdf" for n in _lmiss.groups()]
      and _old_off == [f"SupplFig{n}.pdf" for n in _loff.groups()]
      and _bad_old == sorted(set(_old_miss) | set(_old_off)),
      f"new={_bad_new} old miss={_old_miss} off={_old_off} letter={_gl and _gl.groups()}")
_mfi = next((r for t in REV_TABLES for r in t if r and r[0].startswith("Main figure integrity")), None)
check("§7.5 the review's own figure-integrity check did pass", _mfi and _mfi[1].strip() == "PASS")


# 7.6 other figure defects (vector geometry, not pixels)
def panel_top(pdf, label):
    d = fitz.open(pdf)
    ys = [w[1] for w in d[0].get_text("words") if w[4] == label and w[0] < 30]
    d.close()
    return min(ys) if ys else None


def _node_shape(g):
    """A schematic node: a filled disc (four Bezier arcs, as drawn until 2026-09-25) or a filled rounded box
    (geom_label since the author's 2026-09-25 annotation rule: straight sides joined by four corner arcs)."""
    r, kinds = g["rect"], [it[0] for it in g["items"]]
    if "f" not in (g.get("type") or ""):
        return False
    if kinds == ["c"] * 4 and abs(r.width - r.height) < 1 and r.width > 15:
        return True
    # geom_label writes its rounded box as ONE filled polyline of ~49 straight segments (no Bezier arcs); white fills are
    # note boxes, not nodes
    return (set(kinds) == {"l"} and len(kinds) >= 12 and 10 < r.width < 80 and 5 < r.height < 30
            and g.get("fill") is not None and tuple(round(c, 2) for c in g["fill"]) != (1.0, 1.0, 1.0))


def arrowheads(pdf):
    ymax = panel_top(pdf, "b")
    d = fitz.open(pdf)
    dr = d[0].get_drawings()
    d.close()
    tris, discs = [], []
    for i, g in enumerate(dr):
        r = g["rect"]
        if ymax is None or r.y1 > ymax or r.x0 < 100:
            continue
        kinds = [it[0] for it in g["items"]]
        if "f" in (g.get("type") or "") and kinds == ["l", "l", "l"] and r.width < 10 and r.height < 10:
            tris.append((i, r))
        if _node_shape(g):
            discs.append((i, r))
    # a head is buried when its centre lies inside a node shape painted after it (disc: within its radius;
    # box: inside its rectangle)
    vis = sum(1 for i, r in tris if not any(
        j > i and (fitz.Rect(q).contains(fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)) if q.width - q.height > 1
                   else math.hypot((r.x0 + r.x1) / 2 - (q.x0 + q.x1) / 2, (r.y0 + r.y1) / 2 - (q.y0 + q.y1) / 2) < q.width / 2)
        for j, q in discs))
    return len(tris), vis, len(discs)


_ah_old = arrowheads(os.path.join(PREV, "03_main_figures", "Figure2.pdf"))
_ah_new = arrowheads(os.path.join(PKG, "03_main_figures", "Figure2.pdf"))
check(f"§7.6 Figure 2a: every arrowhead was hidden under a node disc in {PREV_VERSION}; all are visible now",
      _ah_old[0] > 0 and _ah_old[1] == 0 and _ah_new[0] > 0 and _ah_new[1] == _ah_new[0],
      f"(arrowheads, visible, discs) old={_ah_old} new={_ah_new}")


def cut_values(pdf):
    """Digits of Figure 2b's value labels whose glyph box straddles the top edge of the facet panel they
    sit in (ggplot clips at the panel edge, so such a label prints cut)."""
    d = fitz.open(pdf)
    pg = d[0]
    words = pg.get_text("words")
    yb = min((w[1] for w in words if w[4] == "b" and w[0] < 30), default=None)
    yd = min((w[1] for w in words if w[4] == "d" and w[0] < 30), default=None)
    xc = min((w[0] for w in words if yb is not None and w[4] == "c" and abs(w[1] - yb) < 2), default=None)
    if None in (yb, yd, xc):
        d.close()
        return None, None
    facets = [g["rect"] for g in pg.get_drawings() if g.get("fill") == (1.0, 1.0, 1.0)
              and [i[0] for i in g["items"]] == ["re"] and g["rect"].y0 > yb and g["rect"].y1 < yd
              and g["rect"].x1 <= xc and g["rect"].width < 200]
    n, cut = 0, ""
    for sp in pg.get_texttrace():
        for u, _g, _o, bb in sp["chars"]:
            c = chr(u)
            if c.isdigit() or c == ".":
                for r in facets:
                    if r.x0 <= (bb[0] + bb[2]) / 2 <= r.x1 and yb < bb[1] < yd:
                        n += 1
                        cut += c if bb[1] < r.y0 < bb[3] else ""
    d.close()
    return n, cut


_cv_old = cut_values(os.path.join(PREV, "03_main_figures", "Figure2.pdf"))
_cv_new = cut_values(os.path.join(PKG, "03_main_figures", "Figure2.pdf"))
check(f"§7.6 Figure 2b: value labels straddled a facet's top edge (cut) in {PREV_VERSION}; none do now",
      _cv_old[0] and _cv_new[0] and _cv_old[1] and not _cv_new[1], f"(digits in facets, cut) old={_cv_old} new={_cv_new}")


def yx_overprint(pdf):
    d = fitz.open(pdf)
    boxes = {}
    for b in d[0].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            s = "".join(sp["text"] for sp in l["spans"])
            if s.strip() == "y = x":
                boxes["yx"] = fitz.Rect(l["bbox"])
            if "0.436" in s and "EAS" in s:
                boxes["off"] = fitz.Rect(l["bbox"])
    d.close()
    return ("yx" in boxes and "off" in boxes), ("yx" in boxes and "off" in boxes and boxes["yx"].intersects(boxes["off"]))


_ov_old = yx_overprint(os.path.join(PREV, "03_main_figures", "Figure4.pdf"))
_ov_new = yx_overprint(os.path.join(PKG, "03_main_figures", "Figure4.pdf"))
check(f"§7.6 Figure 4c: 'y = x' overprinted the offset formula in {PREV_VERSION} and no longer does",
      _ov_old == (True, True) and _ov_new == (True, False), f"old={_ov_old} new={_ov_new}")


def disc_overlap(pdf):
    """(overlapping node pairs, node shapes) in panel a. Discs overlap when their centres are closer than their radii;
    boxes when their rectangles intersect by more than 0.5 pt."""
    ymax = panel_top(pdf, "b")
    d = fitz.open(pdf)
    dr = d[0].get_drawings()
    d.close()
    ds = [g["rect"] for g in dr if ymax and g["rect"].y1 < ymax and _node_shape(g)]

    def _ov(a, b):
        if abs(a.width - a.height) < 1 and abs(b.width - b.height) < 1:
            return math.hypot((a.x0 + a.x1 - b.x0 - b.x1) / 2, (a.y0 + a.y1 - b.y0 - b.y1) / 2) < (a.width + b.width) / 2 - 0.5
        i = fitz.Rect(a) & fitz.Rect(b)
        return not i.is_empty and i.width > 0.5 and i.height > 0.5
    return sum(1 for i in range(len(ds)) for j in range(i + 1, len(ds)) if _ov(ds[i], ds[j])), len(ds)


# The round-7 letter conceded the overlapping stage-2 discs, and this check held that concession true. The author's
# 2026-09-25 annotation rule redrew the nodes as boxes sized to 7-pt names, in two staggered columns; the check now
# requires the v4.5 overlap to have been real and the current Figure 1a to have none.
_do_old = disc_overlap(os.path.join(PREV, "03_main_figures", "Figure1.pdf"))
_do = disc_overlap(os.path.join(PKG, "03_main_figures", "Figure1.pdf"))
check(f"§7.6 Figure 1a: node discs overlapped in {PREV_VERSION}; the node boxes do not (2026-09-25 redesign)",
      _do_old[0] >= 1 and _do[0] == 0 and _do[1] >= 12, f"(overlaps, shapes) old={_do_old} new={_do}")
# 7.8 Table 1 cascade row, against the results files
BBJ = rows_csv(os.path.join(RES, "network_eas_edges.csv"))
TPMI = rows_csv(os.path.join(RES, "network_tpmi_full.csv"))
_row_edges = [("SBP", "CAD"), ("SBP", "HF"), ("SBP", "Stroke"), ("LDL", "CAD"), ("TC", "CAD"), ("BMI", "HF"), ("HbA1c", "T2D")]
_q78 = next((q for q in QUOTES if q.startswith("SBP→CAD/HF/stroke, LDL and total-cholesterol→CAD")), "")
_zero_fail = sorted(f"{e}→{o}" for e, o in _row_edges + [("BMI", "CAD")] if not csv_p_ok(XC, e, o))
check("§7.8 Table 1's cascade row is the quoted one and is true of the results files: every listed edge "
      "holds in BBJ and TPMI; BMI→CAD in TPMI only; with zero overlap all but SBP→CAD and SBP→HF",
      _q78 and norm(_q78) in norm(TAB)
      and all(csv_p_ok(BBJ, e, o) and csv_p_ok(TPMI, e, o) for e, o in _row_edges)
      and not csv_p_ok(BBJ, "BMI", "CAD") and csv_p_ok(TPMI, "BMI", "CAD")
      and _zero_fail == ["SBP→CAD", "SBP→HF"], f"zero-overlap failures={_zero_fail}")
_old_row = next((l for l in md("01_manuscript/TABLES.md", PSURF).split("\n") if "cascade replicates" in l), "")
check(f"§7.8 {PREV_VERSION}'s row did claim the edges held with zero overlap (which SBP→CAD/HF contradict)",
      "in a design sharing no participants" in _old_row and not csv_p_ok(XC, "SBP", "CAD"))
# 7.9 revision-history language
_old_strobe = md("02_cover_declarations/STROBE_MR_CHECKLIST.md", PSURF)
check(f"§7.9 the 'is now' narrations were in STROBE rows 16b and 17 of {PREV_VERSION} and are gone",
      "is now" in strobe_row(_old_strobe, "16b") and "is now" in strobe_row(_old_strobe, "17")
      and "is now" not in STROBE)
# 7.10 deposit (git, read-only: --no-optional-locks never takes the index lock)


def git(*args):
    r = subprocess.run(["git", "--no-optional-locks", "-C", REPO] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


_tag = lint(r"so tag (v[\d.]*\d) tracks no file there")
_rc1, _head = git("rev-parse", "HEAD")
_rc2, _tagc = git("rev-parse", (_tag.group(1) if _tag else "none") + "^{commit}")
_rc3, _gi_tag = git("show", (_tag.group(1) if _tag else "none") + ":.gitignore")
_gi_now = io.open(os.path.join(REPO, ".gitignore"), encoding="utf-8").read()
# Round 8b: this required HEAD to SIT at the tag the letter names, which was only true in the
# pre-release snapshot - releasing v1.2.2 turned it red. The letter's claim is about the DEFECT and
# its REPAIR (the tag carried an unanchored data/ and tracked nothing there; the deposit now has it
# anchored and tracked), and that claim does not depend on where HEAD is.
check("§7.10 the tag the letter names carries the unanchored data/, the deposit now the anchored /data/",
      _tag and _rc1 == _rc3 == 0
      and "data/" in _gi_tag.split("\n") and "/data/" in _gi_now.split("\n") and "data/" not in _gi_now.split("\n"))
_rc4, _tracked = git("ls-tree", "-r", "--name-only", (_tag.group(1) if _tag else "none"), "--", "code/figures/data")
check("§7.10 the tag tracks no file in code/figures/data", _rc4 == 0 and _tracked.strip() == "", _tracked[:200])
_readers = sorted(os.path.basename(p) for p in glob.glob(os.path.join(REPO, "code", "figures", "*.R"))
                  if re.search(r'file\.path\(\s*FIG\s*,\s*"data"', io.open(p, encoding="utf-8").read()))
_lr = lint(r"Yet `fig1\.R`–`fig(\d)\.R`, `fig6\.R` and `graphical_abstract\.R` read their panel data from that folder")
check("§7.10 the figure scripts that read code/figures/data are exactly those the letter names",
      _lr and _readers == sorted([f"fig{i}.R" for i in range(1, int(_lr.group(1)) + 1)] + ["fig6.R", "graphical_abstract.R"]),
      f"{_readers}")
_rc5, _st_ = git("status", "--porcelain=v1", "-uall")
_TRACKED = set(git("ls-files")[1].split())


def _is_seen_by_git(_f):
    """In the index, or pending in the working tree - either way it reaches the commit."""
    return _f in _TRACKED or any(_l[3:] == _f for _l in _st_.split("\n") if _l[:2].strip())

# Round 8b (review): this required every panel-data file to be UNTRACKED, so staging them - the very
# step the letter asks for - failed the check. The defect it exists to catch is that these files were
# INVISIBLE to git for two releases (an unanchored "data/" in .gitignore). So it now asserts they are
# all present and all pending-or-tracked, and that none is ignored.
_pend = {l[3:] for l in _st_.split("\n") if l[:2].strip()}
_disk = sorted("code/figures/data/" + f for f in os.listdir(os.path.join(REPO, "code", "figures", "data")))
_rc_ign, _ign = git("status", "--porcelain=v1", "--ignored", "-uall")
_ignored = [l[3:] for l in _ign.split("\n") if l.startswith("!! ") and "code/figures/data" in l]
_l15 = lint(r"the (\d+) panel-data files")
check("§7.10 every panel-data file is present, pending or tracked, and none is git-ignored",
      _rc5 == 0 and _l15 and len(_disk) == int(_l15.group(1)) and not _ignored
      and all(_is_seen_by_git(f) for f in _disk), f"{len(_disk)} on disk, {len(_ignored)} ignored")
# Round 8b: this used to glob EVERY .py and .R in the deposit - including the mutation ladder,
# whose rung definitions name the very files it injects, so the check could not fail (the ladder
# caught it: rung 182 MISSED). The claim is that a CONSUMER of panel data reads the file, so the
# haystack is the figure renderers and their prep scripts, nothing else.
_consumers = sorted(glob.glob(os.path.join(REPO, "code", "figures", "*.R"))
                    + glob.glob(os.path.join(REPO, "code", "figures", "prep_*.py")))
assert len(_consumers) >= 10, f"only {len(_consumers)} panel-data consumers found"
_code = "\n".join(io.open(p, encoding="utf-8", errors="replace").read() for p in _consumers)
_stray = [u for u in _disk if os.path.basename(u) not in _code]
check("§7.10/§9 each panel-data file is one some deposit script reads, and so belongs in the commit",
      not _stray, f"not read by any script: {_stray}")
_readme = io.open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
_rc6, _readme_tag = git("show", (_tag.group(1) if _tag else "none") + ":README.md")
_zj = json.load(io.open(os.path.join(REPO, ".zenodo.json"), encoding="utf-8"))["description"]
check("§7.10 README names the two figures a clone cannot regenerate and no longer tells readers to run "
      "qa_manuscript.py (the tag's README did)",
      "two exceptions" in _readme and "suppfig3.R" in _readme and "graphical_abstract.R" in _readme
      and not re.search(r"^\s*python\s+\S*qa_manuscript\.py", _readme, flags=re.M)
      and re.search(r"^\s*python\s+\S*qa_manuscript\.py", _readme_tag, flags=re.M) is not None)
check("§7.10 .zenodo.json matches: the same two exceptions, and no 'every figure is regenerated' claim",
      "Supplementary Figure S3" in _zj and "graphical abstract" in _zj and "Every figure and supplementary table is regenerated" not in _zj)
_mods = {l[3:] for l in _st_.split("\n") if l[:2].strip() == "M"}
# Round 8b (review): this pinned one file's git STATUS LETTER - "?? code/results/renal_interaction.csv".
# Staging that file, which is a step TOWARDS the commit the letter asks for, turned the check red. The
# letter's claim is that the deposit is not COMMITTED and that this content is pending, so that is what
# is asserted: pending in any state (modified, staged or untracked), and nothing committed yet.
# `git status` reports ' M' for a file whose CONTENT matches the tag, because the clone's index records
# CRLF-checkout sizes against LF working files - which made a rung that reverts renv.lock to the tag MISS
# for four days. Ask git what actually differs, then add what status alone can see (untracked files).
_rc_d, _d1 = git("diff", "--name-only")
_rc_d2, _d2 = git("diff", "--cached", "--name-only")
_pending = set(_d1.split()) | set(_d2.split()) | {
    l[3:] for l in _st_.split("\n") if l.startswith("?? ")}
_rel_m = lint(r"released as (v[\d.]*\d)")   # lint reads the NORMALISED letter: ** is stripped
_RELEASE = _rel_m.group(1) if _rel_m else "none"
# Round 8b: the letter used to say the clone was not pushed and list what was pending. It IS pushed
# now, released as v1.2.2, so the pending-set assertion is retired and replaced by the claim that
# actually matters to a reader of the manuscript: the release exists, and it carries the panel data
# that the two previous archives could not render without.
_rc_rel, _rel = git("rev-parse", "--verify", "--quiet", _RELEASE + "^{commit}")
_rc_pd, _pd = git("ls-tree", "-r", "--name-only", _RELEASE, "--", "code/figures/data")
_n_panel = len([x for x in _pd.split() if x.strip()])
# The label must NOT interpolate _RELEASE: it is parsed from the letter, so a mutation of the
# version would rename the check and the ladder could not match its own rung to it (it reported
# MISSED while the check was failing correctly). Parsed values go in the detail.
# The floor is derived from the working tree rather than typed, so adding a panel-data file cannot
# leave the release short without the check noticing.
_n_panel_disk = len([f for f in os.listdir(os.path.join(REPO, "code", "figures", "data"))
                     if f.endswith(".csv")]) if os.path.isdir(
                         os.path.join(REPO, "code", "figures", "data")) else 0
check("§7.10/§9 the deposit is released at the tag the letter names, and that release tracks the panel data",
      _rc_rel == 0 and _rc_pd == 0 and _n_panel_disk > 0 and _n_panel >= _n_panel_disk,
      f"release={_RELEASE} commit={_rel.strip()[:8] or 'MISSING'} "
      f"panel-data in release={_n_panel} on disk={_n_panel_disk}")

# Round 8b (review): this letter's verification table said "9 scripts / 9 green" for four days after
# the suite grew to eleven, while the R8 letter said 11/11 - two shipped documents describing the same
# suite differently. The size is read from verify_all.py, the way the R8 verifier already reads it.
_va_src = io.open(os.path.join(BASE, "scripts", "verify_all.py"), encoding="utf-8").read()
# A dated verification table states the suite as it stood THEN. Round 10 had rewritten these tables to
# the live size, which made a dated record false; the size is now the suite minus the scripts later
# rounds added.
# 28 September 2026: round 11's verifier joined SUITE; it is filtered too, as r8 and r9b already do.
_LATER = {"verify_rebuttal_r10.py", "verify_rebuttal_r11.py"}
_suite_n = len([s for s in re.findall(r'\("([A-Za-z0-9_]+\.py)"', re.search(r"^SUITE = \[(.*?)^\]", _va_src, re.S | re.M).group(1)) if s not in _LATER])
check("§8 the letter's suite size is verify_all.py's",
      f"({_suite_n} scripts)" in LET and f"{_suite_n} / {_suite_n} green" in LET, f"suite={_suite_n}")

# ================================== 8. verification table (live re-runs) =========================
_vt = {}
for _l in SEC.get(8, "").split("\n"):
    _c = [c.strip() for c in _l.strip().strip("|").split("|")]
    if len(_c) == 2 and not _c[0].startswith("-") and _c[0] != "check":
        _vt[_c[0]] = _c[1]
_emb_ok = sum(1 for a, b in zip(_emb, _png) if a == b)
_row = lambda key: next((v for k, v in _vt.items() if key in k), "")
check("§8 SI-embedded figures vs shipped PNGs: the letter's tally, in document order",
      re.fullmatch(r"(\d+) / (\d+) identical", _row("embedded")) is not None
      and tuple(map(int, re.findall(r"\d+", _row("embedded")))) == (_emb_ok, len(_png)) and _emb_ok == len(_png) == len(_emb))
_mz = re.fullmatch(r"(\d+) / (\d+); (\d+) / (\d+)", _row("manifest md5"))
check("§8 manifest and zip tallies are the ones measured in §2 item 8",
      _mz and tuple(map(int, _mz.groups())) == (len(_mrows) - len(_mbad), len(_mrows), len(_zent) - len(_zbad), len(_zent)))
_w8 = re.fullmatch(r"(\d+) page; (\d+) page; page (\d+) only; (\d+) words", _row("Word:"))
check("§8 the Word row agrees with §6 and §7.7 of the letter",
      _w8 and _tp_l and _cl_l and _ri_l and _ab_l
      and _w8.groups() == (_tp_l.group(1), _cl_l.group(1), _ri_l.group(2), _ab_l.group(1)))
# retired phrases: DERIVED from the review's quoted "Original"/"Current" wording, never typed
_frags = []
for _t, _col in ((_rev_items, 2), (_rev_prose, 1)):
    for _r in _t[1:]:
        for _q in re.findall(r"“([^”]+)”", _r[_col]):
            for _f in re.split(r"\s*…\s*", _q):
                _f = _f.strip(" .,;:")
                if len(_f.split()) >= 2:
                    _frags.append(_f)
_rec_txt = norm(" ".join(r[2] for r in _rev_prose[1:]) + " " + " ".join(r[3] for r in _rev_items[1:]))
_rec_txt_x = _rec_txt.replace("T2D", "type 2 diabetes")
_ret = []
for _f in dict.fromkeys(_frags):
    if not re.search(re.escape(_f), PALL, re.I):
        continue                                          # not verbatim in the previous package: not checkable
    if _f in _rec_txt or _f in _rec_txt_x:
        continue                                          # the review's own recommendation keeps this wording
    _ret.append(_f)
_ret = [f for f in _ret if not any(f != g and f.lower() in g.lower() for g in _ret)]
_ret_hits = {f: [k for k, v in SURF.items() if re.search(re.escape(f), v, re.I)] for f in _ret}
_ret_hits = {f: h for f, h in _ret_hits.items() if h}
_lret = lint(r"(\d+) phrases this review retired, (\d+) text-bearing files \| (\d+) hits \(all present in " + V_OLD + r"\)")
check("§8 every phrase the review retired (derived from its quotations; each verbatim in the previous package) "
      "is in none of the text-bearing files; the letter's phrase count does not exceed the derivable set",
      _lret and not _ret_hits and int(_lret.group(3)) == 0 and int(_lret.group(2)) == len(SURF)
      and 1 <= int(_lret.group(1)) <= len(_ret),
      f"derived={len(_ret)} letter={_lret and _lret.groups()} surviving={_ret_hits}")
print(f"       (retired-phrase set derived from the review: {len(_ret)} phrases)")


def snapshot():
    snap = {}
    for d in [os.path.join(BASE, x) for x in ("figures", "results", "manifest", "manuscript")] + [PKG]:
        for p in glob.glob(os.path.join(d, "**", "*"), recursive=True):
            if os.path.isfile(p):
                st = os.stat(p)
                # Round 9: this used (size, mtime_ns), so a resident sync client touching a
                # BYTE-IDENTICAL file turned the suite red - 5 of 7 standalone runs failed while both
                # flagged files' md5 never moved. The claim is that nothing CHANGED, so hash the
                # content; fall back to size+mtime only for files too large to hash cheaply.
                if st.st_size <= 8 << 20:
                    with open(p, "rb") as _fh:
                        snap[p] = (st.st_size, hashlib.md5(_fh.read()).hexdigest())
                else:
                    snap[p] = (st.st_size, st.st_mtime_ns)
    return snap


_RERUN_LABELS = ["§8 sandbox: after path rewriting no sandbox script names the real tree (refuse to run otherwise)",
                 "§8 qa_manuscript.py (sandbox) returns the letter's pass / fail tally",
                 "§8 qa_manuscript.py and gate_package.py do write into the build tree (why a sandbox was needed)",
                 "§8 gate_package.py (sandbox) is green over the letter's file and figure-PDF counts",
                 "§8 verify_rebuttal_r2..r6 (sandbox) each report 0 failed",
                 "§8 scan_claims.py over the package reports the letter's hit count",
                 "§8 derive_facts.py re-run (sandbox) is identical to manifest/CANONICAL_FACTS.json",
                 "§8 refcheck.py live, no cache: the letter's entry count, CLEAN",
                 "§8 the sandbox runs changed nothing in the real tree or package"]
if SKIP_RERUN:
    for _l in _RERUN_LABELS:
        skipped(_l)
else:
    _before = snapshot()
    SB = tempfile.mkdtemp(prefix="r7verify_")
    SROOT = os.path.join(SB, "paper 4").replace("\\", "/")
    SBASE = SROOT + "/independent_build"
    SPKG = SROOT + f"/submission package {PKG_VERSION}"
    try:
        for d in ("figures", "results", "manuscript", "manifest", "scripts"):
            shutil.copytree(os.path.join(BASE, d), os.path.join(SBASE, d), ignore=shutil.ignore_patterns("__pycache__"))
        for p in glob.glob(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R*.md")):
            shutil.copy2(p, SBASE)
        shutil.copytree(PKG, SPKG)
        # 28 September 2026: round 11 re-pointed verify_rebuttal_r3/r5/r6 at frozen earlier packages (v4.6,
        # v4.5) under the paper root, which this sandbox did not carry - so they crashed here with no RESULT
        # line while green in the real tree. Copy in every frozen package the sandboxed scripts name, derived
        # from their own source (never typed); the real ones are only read.
        _frozen = set()
        for _s in [f"verify_rebuttal_r{n}.py" for n in range(2, 7)] + ["qa_manuscript.py", "gate_package.py",
                                                                        "derive_facts.py", "scan_claims.py"]:
            if os.path.isfile(os.path.join(SCR, _s)):
                _frozen |= set(re.findall(r'"submission package (v\d+(?:\.\d+)*)"',
                                          io.open(os.path.join(SCR, _s), encoding="utf-8").read()))
        for _v in sorted(_frozen - {PKG_VERSION}):
            if os.path.isdir(os.path.join(ROOT, f"submission package {_v}")):
                shutil.copytree(os.path.join(ROOT, f"submission package {_v}"), SROOT + f"/submission package {_v}")
        # Rewrite the paper root to the sandbox, then the PARENT root (some analysis scripts and lib_formats
        # name "…/CKM papers") to a non-existent sandbox folder, so no sandbox script can reach the real tree.
        _PARENT = os.path.dirname(ROOT)
        _SPARENT = (SB + "/no_real_parent").replace("\\", "/")
        _subs = [(v, SROOT) for v in (ROOT, ROOT.replace("/", "\\"), ROOT.replace("/", "\\\\"))] + \
                [(v, _SPARENT) for v in (_PARENT, _PARENT.replace("/", "\\"), _PARENT.replace("/", "\\\\"))]
        _left = []
        for p in glob.glob(os.path.join(SBASE, "scripts", "*.py")):
            t = io.open(p, encoding="utf-8").read()
            t2 = t
            for a_, b_ in _subs:
                t2 = t2.replace(a_, b_)
            if t2 != t:
                io.open(p, "w", encoding="utf-8").write(t2)
            if re.search(r"Downloads[/\\]+CKM papers", t2):
                _left.append(os.path.basename(p))
        check(_RERUN_LABELS[0], not _left, f"{_left}")
        if _left:
            raise RuntimeError("refusing to run sandbox scripts that still name the real tree")
        _env = dict(os.environ, PYTHONIOENCODING="utf-8")

        def srun(script, *args):
            r = subprocess.run([sys.executable, os.path.join(SBASE, "scripts", script)] + list(args), capture_output=True,
                               text=True, encoding="utf-8", errors="replace", env=_env, cwd=SBASE)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        _rq, _qa = srun("qa_manuscript.py")
        _mq = re.search(r"QA RESULTS: (\d+) PASS, (\d+) FAIL", _qa)
        _lq = re.fullmatch(r"(\d+) / (\d+)", _row("qa_manuscript"))
        check(_RERUN_LABELS[1], _mq and _lq and _mq.groups() == _lq.groups(), f"letter={_lq and _lq.groups()} live={_mq and _mq.groups()}")
        _bnr = io.open(os.path.join(SCR, "build_numbered_refs.py"), encoding="utf-8").read()
        _qas = io.open(os.path.join(SCR, "qa_manuscript.py"), encoding="utf-8").read()
        _gps = io.open(os.path.join(SCR, "gate_package.py"), encoding="utf-8").read()
        check(_RERUN_LABELS[2], "build_numbered_refs.py" in _qas and re.search(r'REFERENCES_NUMBERED\.md"\), "w"', _bnr)
              and "derive_facts.py" in _gps and re.search(r'json\.dump\(facts, open\(out, "w"', _df))
        _rg, _gp = srun("gate_package.py")
        _mg = re.search(r"GATE PASSED — Gates ([A-F, ]+) clean over all (\d+) files \((\d+) of them figure PDFs", _gp)
        _lg = re.search(r"Gates A–F, (\d+) files, (\d+) figure PDFs", " ".join(k for k in _vt if "gate_package" in k))
        check(_RERUN_LABELS[3], _rg == 0 and _mg and _lg and _row("gate_package") == "green"
              and (_mg.group(2), _mg.group(3)) == _lg.groups() and int(_mg.group(2)) == len(_all_files)
              and _mg.group(1).replace(" ", "") == "A,B,C,D,E,F",
              f"rc={_rg} live={_mg and _mg.groups()} letter={_lg and _lg.groups()} tail={_gp.strip()[-300:]}")
        _lr6 = re.search(r"verify_rebuttal_r(\d)\.py` to `_r(\d)\.py", " ".join(_vt))
        _rr = {}
        if _lr6:
            for n in range(int(_lr6.group(1)), int(_lr6.group(2)) + 1):
                rc, out = srun(f"verify_rebuttal_r{n}.py")
                m = re.search(r"RESULT: (\d+) verified, (\d+) FAILED", out)
                _rr[n] = (rc, m and int(m.group(2)))
        check(_RERUN_LABELS[4], _lr6 and _row("verify_rebuttal") == "0 failed each" and _rr
              and all(v == (0, 0) for v in _rr.values()), f"{_rr}")
        _rs, _scn = srun("scan_claims.py", PKG)
        _ms = re.search(r"(\d+) hit\(s\)", _scn)
        _ls = re.fullmatch(r"(\d+) hits", _row("scan_claims"))
        check(_RERUN_LABELS[5], _rs == 0 and _ms and _ls and _ms.group(1) == _ls.group(1), f"live={_ms and _ms.group(0)}")
        _rd_, _ = srun("derive_facts.py")
        _sf_ = json.load(open(os.path.join(SBASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
        check(_RERUN_LABELS[6], _rd_ == 0 and _sf_ == F and _row("derive_facts") == "identical")
        try:
            import refcheck
            _rcres = refcheck.check(os.path.join(PKG, "01_manuscript", "REFERENCES_NUMBERED.md"))
            _rcbad = len(_rcres["findings"]) + len(_rcres["unverifiable"]) + len(_rcres["complaints"])
            _rcn = _rcres["n_entries"]
        except Exception as exc:
            _rcbad, _rcn = f"refcheck failed: {exc}", -1
        _lrc = re.fullmatch(r"(\d+) entries CLEAN", _row("refcheck"))
        check(_RERUN_LABELS[7], _lrc and _rcbad == 0 and _rcn == int(_lrc.group(1)) == F["references_cited"],
              f"entries={_rcn} problems={_rcbad}")
    except Exception as exc:
        check("§8 sandbox re-runs completed", False, f"{exc}")
    finally:
        shutil.rmtree(SB, ignore_errors=True)
    _after = snapshot()
    _changed = sorted(os.path.relpath(p, ROOT) for p in set(_before) | set(_after) if _before.get(p) != _after.get(p))
    check(_RERUN_LABELS[8], not _changed, f"{_changed[:5]}")

# ================================== 9. what remains / does not ship ==============================
_sim = lambda key: next((p for p in paras(SIMD) if p.startswith(f"**Supplementary Figure {key} |")), "")
# Round 8b (review): this confirmed two open items were STILL THERE, so closing them failed it. The
# letter now records them as done, and the check asserts the closure - which is the stronger claim,
# and it covers the workbook as well as the legends.
check("§9 the legend wording the letter lists as done really is: no 'IVW causal estimate' in the S1/S2 "
      "legends and no 'strongly causal' in the S4 legend or the S4_CAUSE worksheet",
      "IVW causal estimate" not in _sim("S1") and "IVW causal estimate" not in _sim("S2")
      and "IVW estimate" in _sim("S1") and "IVW estimate" in _sim("S2")
      and "strongly causal" not in _sim("S4")
      and "strongly causal" not in md("04_supplementary/Supplementary_Tables.xlsx"))
_todo = md("_author_todo/AUTHOR_TODO.md")
# Round 9b: this asserted the two items were still OPEN, so confirming them turned it red. What
# matters is that they are RECORDED - an author confirmation that leaves no trace is not a
# confirmation - and that the record says which state they are in. Both halves are asserted.
_todo_open = _todo.split("Done, and no longer author decisions")[0]
_todo_done = _todo.split("Done, and no longer author decisions")[-1]
for _item in ("TPMI and KoGES data-access wording", "arge-language-model disclosure"):
    check(f"§9 AUTHOR_TODO.md records the {_item.split()[0]} item, and records it as confirmed",
          _item in _todo and _item in _todo_done and _item not in _todo_open,
          "missing, or still listed as outstanding")
check("§9 the confirmation is dated, so the record says WHEN the authors signed off",
      _todo_done.count("CONFIRMED by the authors (2026-") >= 2,
      "confirmations carry no date")
check("§9 the response letter does not ship (no file, no heading, no opening sentence in any surface or the archive)",
      not glob.glob(os.path.join(PKG, "**", "RESPONSE_TO_INTERNAL_REVIEW*"), recursive=True)
      and not any("Response to the round-7 biological and clinical" in t or "We thank the reviewer for pushing the paper" in t
                  for t in SURF.values())
      and not any("RESPONSE_TO_INTERNAL_REVIEW" in n for n in _zent))
_rv_hits = [k for k, t in SURF.items() if re.search(r"internal review|pre-submission review|round[- ]?7|"
                                                    r"biological and clinical (pre-submission )?review", t, re.I)]
check("§9 no shipped surface names the internal review", not _rv_hits, f"{_rv_hits}")

# ---- report -------------------------------------------------------------------------------------
print("\nNOT MACHINE-CHECKED HERE (stated so that silence is not read as verification):")
for _n in ("that the v4.3 PNG twins 'fell back to another font and looked right' (raster font identity; no OCR here)",
           "editorial judgements: 'every Results heading states a conclusion'; 'most paragraphs end on their bound'",
           "the Oxford Academic issue label (the letter itself says it was not re-checked)",
           "process statements: which checks ran on a sandbox copy in the authors' own run; verify_repo.py not re-run",
           # 28 September 2026: the §8 dated note describes this verifier (which table rows it checks live).
           "the §8 dated note's account of which table rows this verifier checks live and which record 2026-09-22"):
    print("  -", _n)
if SKIPPED:
    print(f"\nSKIPPED: {len(SKIPPED)} live re-run check(s) (CKM_R7_SKIP_RERUN) — this run is NOT a full verification")
print(f"\nRESULT: {len(OK)} verified, {len(BAD)} FAILED")
if BAD:
    print("FAILED CHECKS:")
    for b in BAD:
        print("  -", b)
sys.exit(1 if BAD else 0)
