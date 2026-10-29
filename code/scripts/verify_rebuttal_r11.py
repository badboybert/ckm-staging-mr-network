# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R11.md.

R11 answers the round-11 "Final Pre-submission Audit" of package v4.6 with package v4.7. Inherited rules
(r7, r8, r9b, r10):

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Counts in the letter are PARSED from the letter and
    re-derived from the package, results/, the review .docx, manifest/DEPOSIT.json, the saved audit output,
    or the last archived release (git tag, read-only).
  * ABSENCE IS PAIRED WITH PRESENCE. Every retired phrase must be absent from v4.7 AND present in the frozen
    v4.6, so a reader that sees nothing cannot pass it; every reader proves it recovers a known string first.
  * CROSS-REPRESENTATION. Numbers are asserted in the .md AND its .docx twin. Where one .docx carries several
    .md files (the manuscript .docx: Methods, Results, Discussion, Declarations; the Supplementary Information
    .docx: Supplementary Methods 11), the .docx side is the SAME SECTION of it, sliced at its headings, so a
    phrase elsewhere in the document cannot stand in for a missing one (fix pass, 28 September 2026).
  * QUOTATIONS. Every "> " block quotation must occur verbatim in a shipped .md. This letter has none: it quotes
    inline, so every straight-double-quoted string in it is classified (new wording, retired wording, wording
    introduced and fixed within this round, a review phrase, or not a quotation of package text) and checked
    accordingly; an unclassified quotation fails. New wording must be NEW: its count rose from v4.6 on the
    surfaces named for it. Retired wording is matched case-insensitively.
  * THE LETTER'S ARITHMETIC MUST CLOSE, and the change register must name every changed paragraph and pin each
    file's v4.6 -> v4.7 diff with a digest, so an edit inside an already-anchored paragraph cannot pass unseen.
  * A FILE THAT WILL NOT OPEN IS A NAMED FAILURE (X5, and the md5 comparisons), never a crash that hides the
    checks after it.

Every check carries an ID in square brackets. verify_rebuttal_r11_mutations.py matches the ID of the check a
rung names EXACTLY (a rung for B2 cannot be satisfied by B2a, nor N1 by N12).

The section 6 "Final" paragraph and the section 9 table are filled after the final audit from
r11_triage/final/final.json and r11_triage/ladders.json. Until then the letter carries {{...}} placeholders and
checks F1-F6 FAIL: that is intended, not skipped. There is no in-ladder skip: the ladder gives F3-F5 a
ladders.json of its own, consistent with the letter it runs on, so they are mutation-tested like every other check.

Env overrides (for the mutation ladder): CKM_R11_PKG, CKM_R11_LETTER, CKM_R11_RES, CKM_R11_PKG46, and
CKM_R11_ZIP, CKM_R11_MID, CKM_R11_FIN, CKM_R11_LAD, CKM_R11_COUNTS (lib_steiger_counts.R), CKM_R11_EXTRA_SCRIPTS (an
extra folder the script scans of B2e/B2f read, so a rung can plant a script without writing the build tree),
CKM_R11_RUNREC (verify_all.py's run record, manifest/VERIFY_LASTRUN.json, read by F6) and CKM_R11_BUILT_XLSX (the
build tree's Supplementary_Tables.xlsx, read by T1/T2).
Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r11.py
      python scripts/verify_rebuttal_r11.py --expect-final <audit.json>   (the Final paragraph's derived phrases)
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

import csv, datetime, difflib, glob, hashlib, html, io, json, math, os, re, statistics, subprocess, sys, zipfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                  # noqa: E402
import docx                                                                   # noqa: E402
import fitz                                                                   # noqa: E402
import openpyxl                                                               # noqa: E402

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
FIG = os.path.join(BASE, "figures")
sys.path.insert(0, SCR)
import lib_package as _LP                                                     # noqa: E402

_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
PKG = os.environ.get("CKM_R11_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
PKG46 = os.environ.get("CKM_R11_PKG46") or os.path.join(ROOT, "submission package v4.6")
LETTER = os.environ.get("CKM_R11_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R11.md")
RES = os.environ.get("CKM_R11_RES") or os.path.join(BASE, "results")
ZIP = os.environ.get("CKM_R11_ZIP") or os.path.join(ROOT, f"CKM_Paper4_submission_package_{PKG_VERSION}.zip")
MID = os.environ.get("CKM_R11_MID") or os.path.join(BASE, "r11_triage", "midpoint", "midpoint.json")
FIN = os.environ.get("CKM_R11_FIN") or os.path.join(BASE, "r11_triage", "final", "final.json")
LAD = os.environ.get("CKM_R11_LAD") or os.path.join(BASE, "r11_triage", "ladders.json")
EXTRA = os.environ.get("CKM_R11_EXTRA_SCRIPTS") or ""
COUNTS = os.environ.get("CKM_R11_COUNTS") or os.path.join(BASE, "scripts", "lib_steiger_counts.R")
RUNREC = os.environ.get("CKM_R11_RUNREC") or os.path.join(BASE, "manifest", "VERIFY_LASTRUN.json")
BUILT_XLSX = os.environ.get("CKM_R11_BUILT_XLSX") or os.path.join(BASE, "manuscript", "Supplementary_Tables.xlsx")
REPO = os.path.join(ROOT, "repo")                  # read only (git show / ls-tree, os.path.exists)
REVTXT = os.path.join(BASE, "r11_triage", "review_r11_extracted.txt")
DEP = json.load(io.open(os.path.join(BASE, "manifest", "DEPOSIT.json"), encoding="utf-8"))
for _p in (PKG, PKG46, LETTER, RES, ZIP, MID, REVTXT):
    assert os.path.exists(_p), f"missing {_p}"

OK, BAD, _IDS = [], [], set()


def check(cid, label, cond, detail=""):
    assert cid not in _IDS, f"check id {cid} used twice"     # the ladder matches ids exactly
    _IDS.add(cid)
    cond = bool(cond)
    (OK if cond else BAD).append(cid)
    print(("  ok   " if cond else "  \u2717 FAIL "), f"[{cid}] {label}", "" if cond else f" [{detail}]")


def safe(fn, default=None):
    try:
        return fn()
    except Exception as e:                                           # noqa: BLE001 - reported, never silent
        print(f"  !!   {type(e).__name__}: {str(e)[:160]}")
        return default


def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


def qn(s):
    """norm(), plus the spacing around arrows that differs between prose and a figure's text layer."""
    return re.sub(r"\s*\u2192\s*", "\u2192", norm(s))


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def words(n):
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + ("" if o == 0 else "-" + _ONES[o])


SUP = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"


def sci0(p):
    """One significant figure, as the manuscript prints a P value: 5 × 10⁻⁷⁸."""
    m, e = f"{float(p):.0e}".split("e")
    return f"{m} \u00d7 10\u207b" + "".join(SUP[int(c)] for c in str(abs(int(e))))


# ---------------------------------------------------------------------------------------------- readers
def docx_text(p):
    d = docx.Document(p)
    return "\n".join([q.text for q in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


def docx_units(p):
    """Paragraphs, and each table row as one ' | '-joined unit."""
    d = docx.Document(p)
    return [q.text for q in d.paragraphs] + [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]


def xlsx_text(p):
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = "\n".join(str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                    for v in row if isinstance(v, str))
    wb.close()
    return out


def ooxml_text(p):
    """Every XML part of a .docx/.xlsx (body, headers, footnotes, shared strings, document properties), tags
    stripped: the absence scans read the whole container, not the parts python-docx exposes."""
    out = []
    with zipfile.ZipFile(p) as z:
        for n in z.namelist():
            if n.endswith((".xml", ".rels")):
                out.append(html.unescape(re.sub(r"<[^>]+>", "", z.read(n).decode("utf-8", "replace"))))
    return "\n".join(out)


def pdf_txt(p):
    return safe(lambda: pdf_text(p), "")


# Fix pass (28 September 2026): a file its reader cannot open (a stray Office lock file '~$x.docx', a truncated
# workbook) used to raise out of the loop and end the run before most checks printed. It is now recorded here and
# fails X5 (and S8/Z1/Z2, which count and hash the folder), and the run completes.
UNREADABLE = {}


def _open_with(bucket, p, fn):
    try:
        return fn(p)
    except Exception as e:                                           # noqa: BLE001 - recorded, never silent
        UNREADABLE.setdefault(bucket, []).append(f"{os.path.basename(p)}: {type(e).__name__}")
        return ""


def surfaces(pkg):
    s = {}
    for p in sorted(glob.glob(os.path.join(pkg, "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        k = os.path.relpath(p, pkg).replace("\\", "/")
        ext = os.path.splitext(p)[1].lower()
        if ext == ".md":
            s[k] = _open_with(pkg, p, lambda q: io.open(q, encoding="utf-8").read())
        elif ext == ".docx":
            s[k] = _open_with(pkg, p, docx_text)
        elif ext == ".xlsx":
            s[k] = _open_with(pkg, p, xlsx_text)
        elif ext == ".pdf":
            s[k] = _open_with(pkg, p, pdf_text)
    return s


def raw_surfaces(pkg):
    """(reader class, key, text) for every journal-facing file of folders 01-05, zip members included."""
    out = []
    for p in sorted(glob.glob(os.path.join(pkg, "0[1-5]_*", "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        k = os.path.relpath(p, pkg).replace("\\", "/")
        ext = os.path.splitext(p)[1].lower()
        if ext in (".md", ".csv", ".txt", ".json"):
            out.append(("text", k, _open_with(pkg, p, lambda q: io.open(q, encoding="utf-8", errors="replace").read())))
        elif ext in (".docx", ".xlsx"):
            out.append((ext[1:], k, _open_with(pkg, p, ooxml_text)))
        elif ext == ".pdf":
            out.append(("pdf", k, _open_with(pkg, p, pdf_text)))
        elif ext == ".zip":
            def _members(q):
                with zipfile.ZipFile(q) as z:
                    return [(n, z.read(n).decode("utf-8", "replace")) for n in z.namelist()]
            for n, t in _open_with(pkg, p, _members) or []:
                out.append(("zip", f"{k}:{n}", t))
    return out


def md_section(t, head):
    """A markdown section: from the heading line that starts with `head` (any level) to the next heading of the
    same or a higher level; "" if there is no such heading."""
    m = re.search(rf"^(#+) {re.escape(head)}.*$", t, flags=re.M)
    if not m:
        return ""
    rest = t[m.end():]
    n = re.search(rf"^#{{1,{len(m.group(1))}}} ", rest, flags=re.M)
    return rest[:n.start()] if n else rest


_BLOCKS = {}


def docx_blocks(p):
    """(heading level or 0, text, cells or None) for every body paragraph and table row, in document order.
    Parsed once per file per run (files do not change while this script runs)."""
    if p not in _BLOCKS:
        _BLOCKS[p] = _docx_blocks(p)
    return _BLOCKS[p]


def _docx_blocks(p):
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = docx.Document(p)
    out = []
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            q = Paragraph(el, d)
            hm = re.match(r"Heading (\d)$", q.style.name if q.style is not None else "")
            out.append((int(hm.group(1)) if hm else 0, q.text, None))
        elif tag == "tbl":
            for r in Table(el, d).rows:
                out.append((0, " | ".join(c.text for c in r.cells), [c.text for c in r.cells]))
    return out


def docx_section(p, head):
    """(units, text) of the .docx section whose heading starts with `head`, to the next heading of the same or a
    higher level. units are paragraphs and ' | '-joined table rows (as docx_units); text joins cells like docx_text.
    None if the heading is absent."""
    bl = docx_blocks(p)
    for i, (lv, t, _) in enumerate(bl):
        if lv and t.strip().startswith(head):
            j = next((k for k in range(i + 1, len(bl)) if bl[k][0] and bl[k][0] <= lv), len(bl))
            sub = bl[i + 1:j]
            return [t for _, t, _ in sub], "\n".join("\n".join(c) if c is not None else t for _, t, c in sub)
    return None


_SECC = {}


def section_of(pkg, surf, rel, units=False):
    """'file#Heading' -> that section of the file (md or docx) in package `pkg`; units=True gives docx units."""
    key = (pkg, rel, units)
    if key not in _SECC:
        f, h = rel.split("#", 1)
        p = os.path.join(pkg, *f.split("/"))
        if f.endswith(".md"):
            _SECC[key] = md_units(md_section(surf.get(f, ""), h)) if units else md_section(surf.get(f, ""), h)
        else:
            r = safe(lambda: docx_section(p, h), None) if os.path.isfile(p) else None
            _SECC[key] = ([] if units else "") if r is None else (r[0] if units else r[1])
    return _SECC[key]


def res_rows(name):
    with io.open(os.path.join(RES, name), encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def md5f(p):
    """md5 of a file. A missing or unreadable file yields a string no other file's md5 can equal, so a comparison
    of two missing files cannot pass, and the run goes on to name the check (it used to raise)."""
    try:
        return hashlib.md5(open(p, "rb").read()).hexdigest()
    except OSError as e:
        return f"<unreadable {p}: {type(e).__name__}>"


def sha16(p):
    """verify_all.py's fingerprint hash (sha256, first 16 hex characters); unreadable -> a sentinel."""
    try:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()[:16]
    except OSError as e:
        return f"<unreadable: {type(e).__name__}>"


T = lambda x: str(x).strip().upper() == "TRUE"                               # R and Python booleans alike
F = lambda x: float(x)

def load_audit(path):
    """(n lenses, auditor findings [(id, lens)], verdict by id, verifier-originated findings) from a saved audit run,
    in either saved schema: {res: [{a, v}]} (round 11) or {lenses: [{audit, refute}]} (round 10)."""
    j = json.load(io.open(path, encoding="utf-8"))
    L = [(x["a"], x["v"]) for x in j["res"]] if "res" in j else [(x["audit"], x.get("refute")) for x in j["lenses"]]
    finds = [f["id"] for a, _ in L for f in a["findings"]]
    verd = {}
    newf = []
    for a, v in L:
        ids = {f["id"] for f in a["findings"]}
        for x in (v or {}).get("verdicts", []):
            (verd.__setitem__(x["id"], x) if x["id"] in ids else newf.append(x))
        newf += list((v or {}).get("new_findings", []))
    return len(L), finds, verd, newf


def audit_agents(path):
    """The agents a saved audit run actually holds: one auditor per lens that returned an audit, one verifier per
    lens that returned verdicts, and the completeness critic if its report is saved. Read from the run, not from
    the 2 x lenses + 1 formula (fix pass, 28 September 2026): a run that lost its critic or a verifier must not
    still be reported as the full count."""
    j = json.load(io.open(path, encoding="utf-8"))
    L = [(x.get("a"), x.get("v")) for x in j["res"]] if "res" in j else [(x.get("audit"), x.get("refute")) for x in j["lenses"]]
    return sum(1 for a, _ in L if a) + sum(1 for _, v in L if v) + (1 if str(j.get("critic") or "").strip() else 0)


def split_counts(finds, verd):
    c = {"blocker": 0, "major": 0, "minor": 0, "refuted": 0}
    for f in finds:
        v = verd.get(f)
        if v is None:
            continue
        stands = v.get("stands")
        refuted = (v.get("verdict") == "refuted") if stands is None else not stands
        c["refuted" if refuted else str(v.get("severity", "")).lower()] = c.get("refuted" if refuted else str(v.get("severity", "")).lower(), 0) + 1
    return c


def split_phrase(c):
    parts = [f"{words(c[k])} {k}" for k in ("blocker", "major", "minor") if c.get(k)]
    return ", ".join(parts + ([f"{words(c['refuted'])} refuted"] if c.get("refuted") else []))


if "--expect-final" in sys.argv:          # the phrases F2 requires, for the ladder's completed-letter fixture
    _ef = sys.argv[sys.argv.index("--expect-final") + 1]
    _L, _f, _v, _n = load_audit(_ef)
    print(json.dumps({"agents": words(audit_agents(_ef)), "lenses": words(_L), "n": len(_f),
                      "split": split_phrase(split_counts(_f, _v)), "new": words(len(_n)) if _n else ""}))
    sys.exit(0)

SURF, SURF46 = surfaces(PKG), surfaces(PKG46)
# 'file#Heading' names one section of a file: the manuscript .docx carries four of the .md files, and a phrase
# anywhere in it satisfied a check about one of them (fix pass, 28 September 2026)
MD = lambda rel: section_of(PKG, SURF, rel) if "#" in rel else SURF.get(rel, "")
MD46 = lambda rel: section_of(PKG46, SURF46, rel) if "#" in rel else SURF46.get(rel, "")
_raw47, _raw46 = raw_surfaces(PKG), raw_surfaces(PKG46)
TEXTS = {k: v for k, v in SURF.items() if re.match(r"0[1-4]_", k)}
TEXTS46 = {k: v for k, v in SURF46.items() if re.match(r"0[1-4]_", k)}
LET_RAW = io.open(LETTER, encoding="utf-8").read()
LET = re.sub(r"<!--.*?-->", "", LET_RAW, flags=re.S)
LETN = norm(LET)
print(f"verify_rebuttal_r11 \u2014 {os.path.basename(LETTER)} against submission package {PKG_VERSION} "
      f"({len(SURF)} surfaces; v4.6 {len(SURF46)})\n")


def section(n):
    m = re.search(rf"^## {n}\. .*?(?=^## \d+\. |^## Appendix|\Z)", LET, flags=re.M | re.S)
    return m.group(0) if m else ""


def table(sec, head):
    """Rows of the pipe table in `sec` whose header row starts with `head`."""
    m = re.search(r"^\| " + re.escape(head) + r".*?\n\|[-| ]+\|\n((?:\|.*\|\n?)+)", sec, flags=re.M)
    return [l for l in (m.group(1).split("\n") if m else []) if l.startswith("| ")]


def md_units(t):
    """Units of change: paragraphs; every pipe-table row, numbered-list line and 'key -> [n]' map line is a unit
    of its own (a whole table or reference list as one unit let one anchor excuse any row - r10 final audit M-3)."""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    out = []
    for p in re.split(r"\n\s*\n", t):
        if not p.strip():
            continue
        lines = [l for l in p.split("\n") if l.strip()]
        if lines and all(re.match(r"^\s*(\|.*\||\d+\.\s.+|.+ -> \[\d+(?:,\s*\d+)*\])\s*$", l) for l in lines):
            out += [re.sub(r"\s+", " ", l).strip() for l in lines if not re.fullmatch(r"\s*\|[-:| ]+\|\s*", l)]
        else:
            out.append(re.sub(r"\s+", " ", p).strip())
    return out


# ================================== 0. the readers see what they read =============================
_meth = MD("01_manuscript/METHODS.md")
_frag = next((u for u in md_units(_meth) if u.startswith("To show whether these direction calls are fragile")), "")
check("X1", "docx reader: the manuscript .docx carries the Methods Steiger-margin paragraph's opening sentence",
      _frag and norm(_frag.split(". ")[0]) in norm(MD("01_manuscript/CKM_Paper4_manuscript.docx")))
check("X2", "xlsx reader: the workbook carries the S20 caption",
      "Table S20 | Steiger direction margins" in MD("04_supplementary/Supplementary_Tables.xlsx"))
check("X3", "pdf reader: Figure 2 carries its panel-a label 'estimated ~80% not via CAD' (v4.7) and v4.6's '(common driver)'",
      "estimated ~80% not via CAD" in qn(MD("03_main_figures/Figure2.pdf"))
      and "(common driver)" in qn(MD46("03_main_figures/Figure2.pdf")))
def _pages(p):
    d = fitz.open(p)
    n = d.page_count
    d.close()
    return n


_band = {}
for _p in sorted(glob.glob(os.path.join(PKG, "0[34]_*", "*.pdf"))):
    _band[os.path.basename(_p)] = len(MD(os.path.relpath(_p, PKG).replace("\\", "/"))) / max(safe(lambda: _pages(_p), 0) or 0, 1)
check("X4", f"pdf reader: every figure PDF ({len(_band)}) yields a plausible 40-20,000 characters per page (neither blind nor flooded)",
      len(_band) >= 12 and all(40 <= v <= 20000 for v in _band.values()),
      f"{ {k: round(v) for k, v in _band.items() if not 40 <= v <= 20000} }")
_unread = sorted(set(UNREADABLE.get(PKG, [])))
check("X5", f"every file of the package opens in its reader (md, docx, xlsx, pdf, zip; {len(_raw47)} journal-facing surfaces "
            f"and {len(SURF)} text surfaces): {len(_unread)} do not", not _unread, f"{_unread[:6]}")
# The slicer must recover known strings from each section it serves, and must stop at the section's end: each
# slice carries the first and the last sentence of its .md and NOT the first sentence of the section after it.
_SLICES = [("01_manuscript/METHODS.md", "01_manuscript/CKM_Paper4_manuscript.docx#Methods", "01_manuscript/RESULTS.md"),
           ("01_manuscript/RESULTS.md", "01_manuscript/CKM_Paper4_manuscript.docx#Results", "01_manuscript/DISCUSSION.md"),
           ("01_manuscript/DISCUSSION.md", "01_manuscript/CKM_Paper4_manuscript.docx#Discussion", "01_manuscript/CONCLUSIONS.md"),
           ("02_cover_declarations/DECLARATIONS.md", "01_manuscript/CKM_Paper4_manuscript.docx#Declarations",
            "01_manuscript/REFERENCES_NUMBERED.md"),
           ("04_supplementary/SUPPLEMENTARY_INFORMATION.md#Supplementary Methods 11 |",
            "04_supplementary/SUPPLEMENTARY_INFORMATION.docx#Supplementary Methods 11 |",
            "04_supplementary/SUPPLEMENTARY_INFORMATION.md#Supplementary Methods 12 |")]
_sl_bad = []
_prose = lambda rel: [norm(u) for u in md_units(re.sub(r"^#.*$", "", MD(rel), flags=re.M))
                      if len(norm(u)) > 80 and not u.startswith("|")]
for _m, _d, _nx in _SLICES:
    _mu, _nu, _dt = _prose(_m), _prose(_nx), norm(MD(_d))
    if not _mu or not _nu or _mu[0][:60] not in _dt or _mu[-1][-60:] not in _dt or _nu[0][:60] in _dt:
        _sl_bad.append(f"{_d.split('#')[1]}: first {bool(_mu) and _mu[0][:60] in _dt}, last {bool(_mu) and _mu[-1][-60:] in _dt}, "
                       f"next {bool(_nu) and _nu[0][:60] in _dt}")
check("X6", f"section slicer: each of the {len(_SLICES)} .docx sections the per-section checks read carries the opening and closing "
            "words of its .md's prose and not the opening words of the next section", not _sl_bad, f"{_sl_bad}")

# ================================== 1. the letter's arithmetic ====================================
_S1 = {k.strip(): v.strip() for k, v in re.findall(r"^\| ([^|\n]+?) \| ([^|\n]+?) \|$", section(1), flags=re.M)}
_num = lambda k: int(re.match(r"\d+", _S1.get(k, "x")).group(0)) if re.match(r"\d+", _S1.get(k, "x")) else None
_DISP = {"Applied as written": "Applied as written", "Applied as adapted": "Applied as adapted",
         "Done differently": "Done differently", "Not adopted (optional)": "Not adopted",
         "No action needed": "No action needed"}
_items = _num("Review items")
_tally = {v: _num(k) for k, v in _DISP.items()}
check("S1", "\u00a71 the summary table carries every tally", _items is not None and None not in _tally.values(),
      f"{_items} {_tally}")
check("S2", "\u00a71 items = the sum of the disposition tallies",
      _items is not None and None not in _tally.values() and _items == sum(_tally.values()), f"{_items} vs {_tally}")
_rows3 = re.findall(r"^\| (\d+) \| ([^|\n]+?) \| ([^|\n]+?) \| (.*) \|$", section(3), flags=re.M)
check("S3", "\u00a73 the item table has one row per review item, numbered 1..N",
      [int(r[0]) for r in _rows3] == list(range(1, (_items or 0) + 1)), f"{len(_rows3)} rows vs {_items}")
_disp3 = [r[2].strip() for r in _rows3]
check("S4", "\u00a73 every row carries one of the summary's dispositions",
      _disp3 and all(d in _DISP.values() for d in _disp3), f"{sorted(set(_disp3) - set(_DISP.values()))}")
for _i, (_lab, _v) in enumerate(_tally.items(), 1):
    check(f"S4.{_i}", f"\u00a73 '{_lab}' rows = the summary tally ({_v})", sum(1 for x in _disp3 if x == _lab) == _v,
          f"{sum(1 for x in _disp3 if x == _lab)}")
# the review document the letter's header comment names, and its numbered top-level sections
_rvname = re.search(r"\(file (\S+?\.docx)", LET_RAW)
REVIEW = os.path.join(ROOT, _rvname.group(1)) if _rvname else ""
_rvdoc = docx.Document(REVIEW) if REVIEW and os.path.isfile(REVIEW) else None
_rvtext = ("\n".join(p.text for p in _rvdoc.paragraphs) + "\n" +
           "\n".join(c.text for t in _rvdoc.tables for r in t.rows for c in r.cells)) if _rvdoc else ""
_rvsec = sorted({int(re.match(r"(\d+)\. ", p.text).group(1)) for p in (_rvdoc.paragraphs if _rvdoc else [])
                 if p.style.name.startswith("Heading 1") and re.match(r"\d+\. ", p.text)})
_rvsec_txt = sorted({int(m) for m in re.findall(r"^\[Heading 1\] (\d+)\. ", io.open(REVTXT, encoding="utf-8").read(), flags=re.M)})
_cited = sorted({int(m) for r in _rows3 for m in re.findall(r"\u00a7(\d+)", r[1])})
check("S5", f"\u00a73 the item table's \u00a7-references cover every numbered section of the review "
            f"({len(_rvsec)} in the .docx, the same in the extracted text)",
      _rvsec and _rvsec == _rvsec_txt and set(_rvsec) <= set(_cited),
      f"uncited review sections {sorted(set(_rvsec) - set(_cited))}; docx {_rvsec} txt {_rvsec_txt}")
_nd = len(re.findall(r"^\d+\. ", section(5), flags=re.M))
check("S6", "\u00a71 'Author decisions taken this round' = the \u00a75 list", _num("Author decisions taken this round") == _nd,
      f"{_num('Author decisions taken this round')} vs {_nd}")
_rows4 = table(section(4), "Defect")
check("S7", "\u00a71 'Defects the review did not name, fixed' = the \u00a74 table's rows",
      _num("Defects the review did not name, fixed") == len(_rows4), f"{_num('Defects the review did not name, fixed')} vs {len(_rows4)}")
_nf = sum(len(fs) for _, _, fs in os.walk(PKG))
_pk = re.search(r"\*\*Package this response describes:\*\* \*\*submission package (v[\d.]+)\*\* \((\d+) files\)", LET)
check("S8", "\u00a71 the letter names the package the build cuts, with its file count (header and summary row)",
      _pk is not None and _pk.group(1) == PKG_VERSION and int(_pk.group(2)) == _nf
      and _S1.get("Package") == f"**submission package {PKG_VERSION}** ({_nf} files)",
      f"{_pk and _pk.groups()} / {_S1.get('Package')} vs {PKG_VERSION}/{_nf}")
check("S9", "\u00a71 the review audited v4.6, the package the letter says it reviewed, on the date the header gives",
      "CKM_Paper4_submission_package_v4.6.zip" in _rvtext and "**Package reviewed:** submission package v4.6" in LET
      and "25 September 2026" in _rvtext and "audit date 25 September 2026" in LET_RAW
      and "final pre-submission audit" in _rvtext.lower(), f"review={os.path.basename(REVIEW)}")

# Round 11 grew the main text past its pre-trim length (the R3 letter's baseline, 12,436 words). The line in
# section 10 that says so is generated here from the two packages' own README word tables and must match exactly.
_SECS = ("Introduction", "Methods", "Results", "Discussion", "Conclusions")


def _readme_words(pkg):
    t = io.open(os.path.join(pkg, "README_SUBMISSION.md"), encoding="utf-8").read()
    d = {k: int(v.replace(",", "")) for k, v in re.findall(r"^\| ([A-Za-z ]+?) \| ([\d,]+) words \|$", t, flags=re.M)}
    return d if all(k in d for k in _SECS + ("Main text total",)) else {}


_W47, _W46 = _readme_words(PKG), _readme_words(PKG46)
_sgn = lambda n: f"+{n:,}" if n >= 0 else f"\u2212{-n:,}"
_S11 = (f"The main text is {_W47['Main text total']:,} words, "
        f"{_W47['Main text total'] - _W46['Main text total']:,} more than v4.6 ("
        + ", ".join(f"{k} {_sgn(_W47[k] - _W46[k])}" for k in _SECS)
        + f"), and {_W47['Main text total'] - 12436:,} above its length before the round-3 trim (12,436); the journal "
          f"sets no main-text limit (this round).") if _W47 and _W46 else ""
check("S11", "\u00a710 the main-text growth line is the one both packages' README word tables give, each total the "
             "sum of its sections",
      bool(_S11) and all(sum(w[k] for k in _SECS) == w["Main text total"] for w in (_W47, _W46))
      and norm(_S11) in norm(section(10)),
      f"want {_S11!r}")

# ================================== 2. blocker 1: the release ====================================
_cit, _con = DEP["cited_version"], DEP["concept_doi"]
_released = DEP["released_version_records"]
check("B1a", f"\u00a72 the letter's release facts are DEPOSIT.json's: {DEP['version']} archives {DEP['version_archives_package']}, "
             f"{_cit} is named beside {_con} and is not yet released",
      _cit not in _released and DEP["version"] in _released
      and f"Release {DEP['version']} archives the code of package {DEP['version_archives_package']}" in LETN
      and f'"release {_cit}", beside the concept DOI {_con}' in LETN
      and f"the latest version under the concept DOI is {_cit}" in LETN)
_md_sel = {
    "Methods .md": ("01_manuscript/METHODS.md", lambda u: "Code availability" in u),
    "Declarations .md": ("02_cover_declarations/DECLARATIONS.md", lambda u: u.startswith("Availability of data and materials.")),
    "Declarations .md, archived version": ("02_cover_declarations/DECLARATIONS.md", lambda u: u.startswith("Archived version:")),
    "STROBE item 19 .md": ("02_cover_declarations/STROBE_MR_CHECKLIST.md", lambda u: u.startswith("| 19.")),
    "cover letter .md": ("02_cover_declarations/COVER_LETTER.md", lambda u: "archived on Zenodo" in u),
}
# The manuscript .docx selectors read their own section of it; the two 'Archived version:' .docx selectors were
# missing, so that line was checked in the .md alone (fix pass, 28 September 2026). New selectors are APPENDED:
# the check ids are list positions and the ladder names them.
_dx_sel = {
    "manuscript .docx, Methods": ("01_manuscript/CKM_Paper4_manuscript.docx#Methods", lambda u: "Code availability" in u),
    "manuscript .docx, Declarations": ("01_manuscript/CKM_Paper4_manuscript.docx#Declarations",
                                       lambda u: u.startswith("Availability of data and materials.")),
    "Declarations .docx": ("02_cover_declarations/DECLARATIONS.docx", lambda u: u.startswith("Availability of data and materials.")),
    "STROBE item 19 .docx": ("02_cover_declarations/STROBE_MR_CHECKLIST.docx", lambda u: u.startswith("19.")),
    "cover letter .docx": ("02_cover_declarations/COVER_LETTER.docx", lambda u: "archived on Zenodo" in u),
    "Declarations .docx, archived version": ("02_cover_declarations/DECLARATIONS.docx", lambda u: u.startswith("Archived version:")),
    "manuscript .docx, Declarations, archived version": ("01_manuscript/CKM_Paper4_manuscript.docx#Declarations",
                                                         lambda u: u.startswith("Archived version:")),
}


def _units(rel):
    if rel.endswith(".md"):
        return md_units(MD(rel))
    if "#" in rel:
        return section_of(PKG, SURF, rel, units=True)
    p = os.path.join(PKG, *rel.split("/"))
    return safe(lambda: docx_units(p), []) if os.path.isfile(p) else []


_i = 0
for _lab, (_rel, _sel) in list(_md_sel.items()) + list(_dx_sel.items()):
    _i += 1
    _us = [u for u in _units(_rel) if _sel(norm(u))]
    check(f"B1b.{_i}", f"\u00a72 {_lab} names 'release {_cit}' beside the concept DOI, in the same paragraph",
          _us and all(f"release {_cit}" in u and _con in u for u in _us), f"{len(_us)} units: {[u[:60] for u in _us]}")
# Every version label anywhere journal-facing (every XML part of every .docx/.xlsx, PDF text, zip members, text
# files; whitespace of any kind between the words) is 'release <cited_version>': an unreleased 'release v1.2.5' in
# one .docx passed every selector-based check above (fix pass, 28 September 2026).
_VRX = re.compile(r"(?:\brelease[\s\u00a0]+)?\bv\d+(?:\.\d+)+\b", re.I)
_vlab = [(k, re.sub(r"\s+", " ", m.group(0))) for _c, k, t in _raw47 for m in _VRX.finditer(t)]
_vbad = sorted({f"{k}: {v}" for k, v in _vlab if v != f"release {_cit}"})
check("B1e", f"\u00a72 every version label on a journal-facing surface of folders 01-05 ({len(_vlab)}) reads 'release {_cit}'",
      _vlab and not _vbad, f"{_vbad[:4]}")
_other = [v for v in _released if v != _cit] + list(_released.values()) + [DEP["version_doi"]]
_hits = sorted({f"{k}: {v}" for k, t in TEXTS.items() for v in _other
                if re.search(rf"(?<![\w.]){re.escape(v)}(?![\w])", t)})
check("B1c", f"\u00a72 no journal-facing text names a released version, its record or its version DOI ({len(_other)} identifiers)",
      len(_other) >= 3 and not _hits, f"{_hits[:4]}")
_todo = MD("_author_todo/AUTHOR_TODO.md")
_req = _todo.split("## Required", 1)[1].split("\n## ", 1)[0] if "## Required" in _todo else ""
check("B1d", "\u00a72/\u00a710 the release is still an open author item ('- [ ] **Deposit release.**' under Required)",
      re.search(r"^- \[ \] \*\*Deposit release\.\*\*", _req, flags=re.M) is not None)

# ================================== 2. blocker 2: the Steiger inputs =============================
_lib = io.open(COUNTS, encoding="utf-8").read()
_LISTRX = r"^\s*(\w+)\s*=\s*list\(\s*ncase\s*=\s*(\d+),\s*ncontrol\s*=\s*(\d+)"
_bin = {m.group(1): (int(m.group(2)), int(m.group(3))) for m in re.finditer(_LISTRX, _lib, flags=re.M)}
_tot = {m.group(1): int(m.group(2)) for m in re.finditer(r"STEIGER_BIN\$(\w+)\$ncase \+ STEIGER_BIN\$\1\$ncontrol == (\d+)", _lib)}
_EX = ("CAD", "HF", "T2D", "Stroke")


def _r_counts(path):
    """STEIGER_BIN as R builds it when the file is sourced (base R only; a failing stopifnot fails the source)."""
    code = ("a <- commandArgs(TRUE); source(a[1]); for (k in names(STEIGER_BIN)) "
            "cat(sprintf('%s %.0f %.0f\\n', k, STEIGER_BIN[[k]]$ncase, STEIGER_BIN[[k]]$ncontrol))")
    r = subprocess.run(["Rscript", "--no-save", "--no-restore", "-e", code, path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"Rscript: {(r.stderr or '').strip()[-160:]}")
    return {k: (int(a), int(b)) for k, a, b in re.findall(r"^(\w+) (\d+) (\d+)$", r.stdout, flags=re.M)}


# Fix pass (28 September 2026): the file was read as TEXT, so a count reassigned after the list (STEIGER_BIN$T2D$ncase
# <- 74124) passed. The values are now the ones R produces by sourcing it, and they must equal the list literal.
_binR = safe(lambda: _r_counts(COUNTS), {})
check("B2a", "\u00a72 the one count file, as R evaluates it, gives exactly the pairs its list literal states for every trait; "
             "it defines the four exercised traits, and its asserted totals are their sums",
      _binR and _binR == _bin and set(_EX) <= set(_bin) and set(_EX) <= set(_tot) and all(sum(_bin[t]) == _tot[t] for t in _EX),
      f"R {_binR} vs list {_bin}; totals {_tot}")
# ... and nothing in it assigns to STEIGER_BIN, or to a count, outside that one list literal
_code = re.sub(r"#[^\n]*", "", _lib)
_lm = re.search(r"STEIGER_BIN\s*<-\s*list\(", _code)
_lend = None
if _lm:
    _depth = 0
    for _j in range(_lm.end() - 1, len(_code)):
        _depth += {"(": 1, ")": -1}.get(_code[_j], 0)
        if _depth == 0:
            _lend = _j
            break
_ARX = r"(?:<<?-|(?<![=!<>])=(?!=)|:=)"
_outside = ([m.group(0) for m in re.finditer(rf"\bSTEIGER_BIN\b[^\n;]*?{_ARX}", _code) if not _lm or m.start() != _lm.start()]
            + re.findall(r"->>?\s*STEIGER_BIN\b|assign\(\s*[\"']STEIGER_BIN", _code)
            + [m.group(0) for m in re.finditer(rf"\bn(?:case|control)\b\s*{_ARX}", _code)
               if _lend is None or not (_lm.end() <= m.start() < _lend)])
check("B2o", "\u00a72 the count file assigns STEIGER_BIN once, as one list literal, and assigns no count outside it",
      _lm is not None and _lend is not None and not _outside, f"outside the list: {_outside[:4]}")
_genv = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def _git(*a):
    r = subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_genv)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)} failed: {r.stderr.strip()[:200]}")
    return r.stdout


_TAG = DEP["version"]                                  # the last released version: the counts round 11 corrected
_old_src = safe(lambda: _git("show", f"{_TAG}:code/scripts/10a_steiger.R"), "")
_old = {m.group(1): (int(m.group(2)), int(m.group(3))) for m in
        re.finditer(r"^\s*(\w+)\s*=\s*list\(ncase\s*=\s*(\d+),\s*ncontrol\s*=\s*(\d+)", _old_src, flags=re.M)}
_retired = sorted({o for t in _EX if t in _old and t in _bin for o, n in zip(_old[t], _bin[t]) if o != n})
_mah = re.search(r"Mahajan 2018, ([\d,]+) cases / ([\d,]+) controls",
                 io.open(os.path.join(SCR, "35_sensitivity_noukb_extract.py"), encoding="utf-8").read())
_wrong = [t for t in _EX if _old.get(t) != _bin.get(t)]
check("B2b", f"\u00a72 the letter's old and new counts: old from release {_TAG}'s 10a_steiger.R, new from the count file; "
             f"{len(_wrong)} of the four exercised pairs changed",
      len(_retired) >= 3 and _mah is not None and set(_EX) <= set(_old)
      and _old["T2D"] == (int(_mah.group(1).replace(",", "")), int(_mah.group(2).replace(",", "")))
      and f"{words(len(_wrong)).capitalize()} of the four exercised pairs were wrong" in LETN
      and f"the CAD controls ({_old['CAD'][1]:,}; now {_bin['CAD'][1]:,})" in LETN
      and f"the T2D counts (Mahajan's; now Xue's {_bin['T2D'][0]:,} and {_bin['T2D'][1]:,})" in LETN
      and f"the HF controls ({_old['HF'][1]:,}; now {_bin['HF'][1]:,})" in LETN,
      f"old={_old} new={_bin} wrong={_wrong}")
_SM = MD("04_supplementary/SUPPLEMENTARY_INFORMATION.md")
_sm11 = re.search(r"^## Supplementary Methods 11 \|.*?(?=^## )", _SM, flags=re.M | re.S)
_sm11 = _sm11.group(0) if _sm11 else ""
_cc = next((s for s in re.split(r"(?<=\.)\s+", norm(_sm11)) if s.startswith("Case and control counts were taken")), "")
_LAB = {"CAD": "CAD", "HF": "HF", "T2D": "T2D", "Stroke": "stroke"}
_pairs_sm = {}
for _t, _l in _LAB.items():
    _m = re.search(rf"([\d,]+)(?: cases)? and ([\d,]+)(?: controls)? for {_l}\b", _cc)
    _pairs_sm[_t] = (int(_m.group(1).replace(",", "")), int(_m.group(2).replace(",", ""))) if _m else None
check("B2c", "\u00a72 Supplementary Methods 11 prints the count file's pairs for CAD, HF, T2D and stroke (.md), and the same section of its .docx twin the same sentence",
      _cc and all(_pairs_sm[t] == _bin.get(t) for t in _EX)
      and _cc in norm(MD("04_supplementary/SUPPLEMENTARY_INFORMATION.docx#Supplementary Methods 11 |")), f"{_pairs_sm}")
_wb = safe(lambda: openpyxl.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), data_only=True))
_WS = lambda name: list(_wb[name].iter_rows(values_only=True)) if _wb is not None and name in _wb.sheetnames else []
_S1ROW = {"Coronary artery disease": "CAD", "Heart failure": "HF", "Stroke": "Stroke", "Type 2 diabetes": "T2D"}
_s1 = {}
for _r in _WS("S1_data_sources"):
    if _r and _r[0] in _S1ROW and _r[2] == "European" and str(_r[1]).startswith("Exposure / Outcome"):
        _s1[_S1ROW[_r[0]]] = _r[5]
check("B2d", "\u00a72 Supplementary Table S1 prints the count file's pairs in the four European exposure/outcome rows (cells)",
      all(_s1.get(t) == f"{_bin[t][0]:,} cases / {_bin[t][1]:,} controls" for t in _EX if t in _bin) and len(_s1) == 4,
      f"{_s1}")
# which files take part in the liability-scale Steiger path: those that call get_r_from_lor or source the count file
_roots = [SCR, FIG, os.path.join(REPO, "code", "scripts"), os.path.join(REPO, "code", "figures")] + ([EXTRA] if EXTRA else [])
_scripts = sorted(p for r in _roots for p in glob.glob(os.path.join(r, "**", "*"), recursive=True)
                  if p.endswith((".R", ".py", ".r")) and not os.path.basename(p).startswith("verify_rebuttal"))
_src = {p: io.open(p, encoding="utf-8", errors="replace").read() for p in _scripts}
# The count file is exempt by PATH (the build copy and its deposited copy), not by name: a planted script called
# lib_steiger_counts.R in another folder is scanned like any other (fix pass, 28 September 2026).
_COUNT_FILES = {os.path.abspath(os.path.join(SCR, "lib_steiger_counts.R")),
                os.path.abspath(os.path.join(REPO, "code", "scripts", "lib_steiger_counts.R"))}
_steiger_files = [p for p, t in _src.items() if "get_r_from_lor(" in t or "lib_steiger_counts.R" in t
                  or os.path.basename(p) == "lib_steiger_counts.R"]
_srcs = [os.path.basename(p) for p in _steiger_files if "get_r_from_lor(" in _src[p]
         and os.path.abspath(p) not in _COUNT_FILES and "lib_steiger_counts.R" not in _src[p]]
# R assigns with '=', '<-', '<<-', '->' and assign(); Python also with a dict key. The scan was '=' only.
_ASSIGN_RX = re.compile(r"\bn(?:case|control)\b\s*(?:<<?-|(?<![=!<>])=(?!=)|:=)\s*[-+]?\d"
                        r"|\d[\d_,.eE]*\s*->>?\s*[\w$.\[\]\"']*\bn(?:case|control)\b"
                        r"|assign\(\s*[\"']n(?:case|control)[\"']\s*,\s*[-+]?\d"
                        r"|[\"']n(?:case|control)[\"']\s*:\s*[-+]?\d")
_assign = sorted(os.path.relpath(p, ROOT) for p, t in _src.items() if os.path.abspath(p) not in _COUNT_FILES
                 and _ASSIGN_RX.search(t))
check("B2e", f"\u00a72 every script that calls get_r_from_lor sources the one count file, and no other script assigns a numeric count "
             f"with =, <-, ->, assign() or a dict key ({len(_scripts)} scripts scanned)",
      len(_scripts) > 200 and not _srcs and not _assign
      and all("lib_steiger_counts.R" in _src.get(os.path.join(SCR, s), "") for s in ("10a_steiger.R", "61_steiger_prevalence_sweep.R", "61d_steiger_exact_r2.R")),
      f"unsourced={_srcs} assigned={_assign[:4]}")


def _numrx(v):
    s = str(v)
    g = f"{v:,}"
    return rf"(?<![\d.,_])(?:{s}|{re.escape(g)}|{g.replace(',', '_')})(?![\d])"


_big = [v for v in _retired if v >= 1_000_000]            # the two retired control counts: Steiger inputs and nothing else
# the count file itself (COUNTS, which the ladder points at a copy) is on the Steiger path too: it was not scanned
_scan = {**{p: t for p, t in _src.items()}, os.path.abspath(COUNTS): _lib}
_spath = set(_steiger_files) | {os.path.abspath(COUNTS)}
_carry = sorted({f"{os.path.relpath(p, ROOT) if p.startswith(ROOT) else os.path.basename(p)}: {v:,}" for p, t in _scan.items()
                 for v in _retired if (p in _spath or v in _big) and re.search(_numrx(v), t)})
check("B2f", f"\u00a72 no script carries a retired count ({', '.join(f'{v:,}' for v in _retired)}) in the Steiger path (the count "
             f"file included), nor a retired control count anywhere",
      len(_retired) >= 3 and not _carry, f"{_carry[:4]}")
_lor = res_rows("steiger_lor.csv")
_lor46 = safe(lambda: list(csv.DictReader(io.open(os.path.join(PKG46, "05_source_data", "steiger_lor.csv"), encoding="utf-8"))), [])
_ws11 = _WS("S11_Steiger")
_h11 = next((i for i, r in enumerate(_ws11) if r and r[0] == "Exposure"), None)
_c11 = []
for _r in _ws11[(_h11 or 0) + 1:]:
    if not (_r and _r[0]):
        break                                          # the note below the table is not a row
    _c11.append(_r)
_bad11 = []
for _r, _c in zip(_lor, _c11):
    _pcell = "<1E-300" if F(_r["steiger_p"]) == 0 else F(_r["steiger_p"])
    if (_c[0], _c[1], int(_c[2])) != (_r["exposure"], _r["outcome"], int(_r["nsnp"])) \
            or abs(F(_c[3]) - F(_r["snp_r2_exp"])) > 1e-12 or abs(F(_c[4]) - F(_r["snp_r2_out"])) > 1e-12 \
            or T(_c[5]) != T(_r["correct_dir"]) or (_c[6] != _pcell if isinstance(_pcell, str) else abs(F(_c[6]) / _pcell - 1) > 1e-9):
        _bad11.append(f"{_r['exposure']}->{_r['outcome']}")
check("B2g", f"\u00a72 the shipped steiger_lor.csv is the result file, and every S11 cell equals it ({len(_c11)} rows)",
      md5f(os.path.join(RES, "steiger_lor.csv")) == md5f(os.path.join(PKG, "05_source_data", "steiger_lor.csv"))
      and len(_c11) == len(_lor) and not _bad11, f"{len(_c11)} vs {len(_lor)}; {_bad11[:3]}")
_calls = {(r["exposure"], r["outcome"]): T(r["correct_dir"]) for r in _lor}
_calls46 = {(r["exposure"], r["outcome"]): T(r["correct_dir"]) for r in _lor46}
_sw = res_rows("steiger_prevalence_sweep.csv")
_sw_old_src = safe(lambda: _git("show", f"{_TAG}:code/results/steiger_prevalence_sweep.csv"), "")
_sw_old = list(csv.DictReader(io.StringIO(_sw_old_src)))
_key = lambda r: (r["exposure"], r["outcome"], r["prev_exp"], r["prev_out"])
_swc, _swc_old = {_key(r): T(r["correct_dir"]) for r in _sw}, {_key(r): T(r["correct_dir"]) for r in _sw_old}
check("B2h", f"\u00a72 no S11 direction call changed: steiger_lor.csv's {len(_calls)} calls are the v4.6 package's "
             f"({sum(_calls.values())} correct), as the letter says",
      _calls == _calls46 and len(_calls) == len(_lor) and f"the {len(_calls)} rows of Supplementary Table S11" in LETN,
      f"{ {k: (v, _calls46.get(k)) for k, v in _calls.items() if _calls46.get(k) != v} }")
check("B2i", f"\u00a72 the {len(_swc)} prevalence combinations give the calls release {_TAG}'s sweep gave, as the letter says",
      _swc and _swc == _swc_old and len(_sw) == len(_swc) and f"the {len(_swc)} prevalence combinations give the calls they gave" in LETN,
      f"{len(_swc)} now, {len(_swc_old)} in {_TAG}; differ {[k for k in _swc if _swc_old.get(k) != _swc[k]][:3]}")
_hfcad = next(r for r in _lor if r["exposure"] == "HF" and r["outcome"] == "CAD")
_hfcad46 = next((r for r in _lor46 if r["exposure"] == "HF" and r["outcome"] == "CAD"), {"steiger_p": "nan"})
_pn, _po = sci0(_hfcad["steiger_p"]), sci0(_hfcad46["steiger_p"])
_psurf = {"Results": ("01_manuscript/RESULTS.md", "01_manuscript/CKM_Paper4_manuscript.docx#Results"),
          "Discussion": ("01_manuscript/DISCUSSION.md", "01_manuscript/CKM_Paper4_manuscript.docx#Discussion"),
          "STROBE": ("02_cover_declarations/STROBE_MR_CHECKLIST.md", "02_cover_declarations/STROBE_MR_CHECKLIST.docx")}
_pbad = [f"{k}:{f}" for k, fs in _psurf.items() for f in fs if f"P = {_pn}" not in norm(MD(f))]
_pold = sorted(k for k, v in TEXTS.items() if f"P = {_po}" in norm(v))
_pold46 = [k for k, fs in _psurf.items() if f"P = {_po}" not in norm(MD46(fs[0]))]
check("B2j", f"\u00a72 the HF\u2192CAD P is steiger_lor.csv's at one significant figure ({_pn}) in the Results, Discussion and STROBE "
             f"(.md and the same section of the .docx), and v4.6's {_po} is gone (it was on all three)",
      not _pbad and not _pold and not _pold46 and _pn != _po, f"missing {_pbad}; old now {_pold}; old absent in v4.6 {_pold46}")
check("B2k", f"\u00a72 the letter's HF\u2192CAD move is the two result files' ({_po} \u2192 {_pn})",
      f"moves from {_po} to {_pn}" in LETN)
_marg = res_rows("steiger_margin.csv")
_gate = {(r["exposure"], r["outcome"]): r for r in res_rows("steiger_network_exact.csv") if T(r["in_staging_graph"])}
_ws20 = _WS("S20_Steiger_margins")
_h20 = next((i for i, r in enumerate(_ws20) if r and r[0] == "Exposure"), None)
_c20 = []
for _r in _ws20[(_h20 or 0) + 1:]:
    if not (_r and _r[0]):
        break
    _c20.append(_r)
_bad20 = []
for _r, _c in zip(_marg, _c20):
    _k = (_r["exposure"], _r["outcome"])
    _g = F(_gate[_k]["margin_floored"]) if _k in _gate else float("nan")
    _want = [_r["exposure"], _r["outcome"], _r["cross"].upper(), _r["direction"], F(_r["r2_exp"]), F(_r["r2_out"]),
             F(_r["margin"]), F(_r["margin_lo"]), F(_r["margin_hi"]), _g, "TRUE" if min(F(_r["margin"]), _g) < 1.5 else "FALSE"]
    for _j, (_a, _b) in enumerate(zip(_c[:11], _want)):
        if isinstance(_b, float):
            if not isinstance(_a, (int, float)) or abs(F(_a) - _b) > 1e-9 * max(1.0, abs(_b)):
                _bad20.append(f"{_k}/{_ws20[_h20][_j]}")
        elif str(_a).upper() != str(_b).upper():
            _bad20.append(f"{_k}/{_ws20[_h20][_j]}")
_61b = io.open(os.path.join(SCR, "61b_steiger_margin.py"), encoding="utf-8").read()
check("B2l", f"\u00a72/\u00a74 S20 is the {len(_marg)} rows 61b writes (steiger_margin.csv), plus each gating call's margin, cell for cell",
      len(_c20) == len(_marg) == len(_gate) and not _bad20 and re.search(r'"steiger_margin\.csv"\), "w"', _61b)
      and f"a script now writes all {len(_marg)} rows" in LETN and "One script writes all" in LETN,
      f"{len(_c20)} cells rows, {len(_marg)} csv, {len(_gate)} gate; {_bad20[:4]}")
# the S20 caption and note, re-derived from the result files
_cap20 = norm(str(_ws20[0][0] or "")) if _ws20 else ""
_note20 = norm(" ".join(str(r[0]) for r in _ws20[(_h20 or 0) + len(_c20) + 1:] if r and r[0]))
_liab = sorted((F(r["margin"]), f"{r['exposure']}\u2192{r['outcome']}") for r in _marg)
_quant = sorted((F(_gate[(r["exposure"], r["outcome"])]["margin_floored"]), f"{r['exposure']}\u2192{r['outcome']}") for r in _marg)
_BINN = {"CAD", "HF", "T2D", "Stroke", "CKD"}
_mbin = sorted((F(r["margin"]), f"{r['exposure']}\u2192{r['outcome']}") for r in _marg if r["exposure"] in _BINN or r["outcome"] in _BINN)
_ncont = sum(1 for r in _marg if r["exposure"] not in _BINN and r["outcome"] not in _BINN)
_p40 = res_rows("steiger_prevalence_40x.csv")
_rc = [abs(F(r["rel_change"])) for r in _p40]
# 'at most X%' is an upper bound, so X is the maximum rounded UP to the printed decimal, as N9 rounds its lower
# bound down. Rounded to nearest, 4.611% printed as 'at most 4.6%', a bound below the maximum (fix pass, 28 Sep 2026).
_UP40 = f"{math.ceil(round(1000 * max(_rc), 6)) / 10:.1f}" if _rc else "?"
_sbp = {(r["exposure"], r["outcome"]): r for r in res_rows("steiger_sbp_strict.csv")}
_xq = [(F(_gate[(r["exposure"], r["outcome"])]["margin_floored"]), r) for r in _marg if T(r["cross"])
       and F(_gate[(r["exposure"], r["outcome"])]["margin_floored"]) < 1.5]
_xqe = [r for r in _marg if T(r["cross"]) and F(_gate[(r["exposure"], r["outcome"])]["margin_exact"]) < 1.5]
_nfr = sum(1 for r in _marg if min(F(r["margin"]), F(_gate[(r["exposure"], r["outcome"])]["margin_floored"])) < 1.5)
_capw = []
if len(_xq) == 1 and _xqe == [_xq[0][1]]:
    _x = _xq[0][1]
    _xk = (_x["exposure"], _x["outcome"])
    _capw = [
        f"The smallest margin anywhere in the graph is {_liab[0][1]} at {_liab[0][0]:.2f}\u00d7 on both computations",
        f"the largest is {_liab[-1][1]}, at {_liab[-1][0]:.0f}\u00d7 on the liability scale and {_quant[-1][0]:.0f}\u00d7 on the quantitative call",
        f"The {words(sum(1 for r in _marg if r['outcome'] == 'SBP'))} edges into SBP use the position-only SBP extraction",
        f"the backward cross-stage edge {_x['exposure']}\u2192SBP is the only cross-stage edge below 1.5\u00d7, at {_xq[0][0]:.2f}\u00d7; "
        f"its call is unchanged on the allele-compatible set, where the margin is {F(_sbp[_xk]['margin_strict_floored']):.2f}\u00d7",
        f"the smallest margin on an edge with a binary exposure or outcome is {_mbin[0][1]} at {_mbin[0][0]:.2f}\u00d7",
        f"by at most {_UP40}% (median {100 * statistics.median(_rc):.1f}% over {len(_p40)} binary sides)",
        f"The fragile flag marks the {words(_nfr)} edges with either margin",
        f"CAD\u2192SBP remains the only cross-stage edge below 1.5\u00d7, at {F(_gate[_xk]['margin_exact']):.2f}\u00d7",
    ]
_capmiss = [w for w in _capw if norm(w) not in _cap20]
check("B2m", f"\u00a74 the S20 caption's {len(_capw)} derived statements, and its note's continuous-edge count, are the result files'",
      len(_capw) == 8 and not _capmiss and _liab[0][1] == _quant[0][1] and _liab[-1][1] == _quant[-1][1]
      and f"the {_ncont} continuous-to-continuous edges" in _note20
      and all(T(r["correct_positional_floored"]) and T(r["correct_strict_floored"]) for r in _sbp.values() if T(r["in_staging_graph"])),
      f"{[w[:50] for w in _capmiss]}")
_ws20_46 = safe(lambda: list(openpyxl.load_workbook(os.path.join(PKG46, "04_supplementary", "Supplementary_Tables.xlsx"),
                                                    data_only=True)["S20_Steiger_margins"].iter_rows(values_only=True)), [])
_h46 = next((i for i, r in enumerate(_ws20_46) if r and r[0] == "Exposure"), None)
_mcol46 = next((j for j, h in enumerate(_ws20_46[_h46]) if h and str(h).startswith("Margin")), None) if _h46 is not None else None
_max46 = max((F(r[_mcol46]) for r in _ws20_46[_h46 + 1:] if r and r[0] and isinstance(r[_mcol46], (int, float))),
             default=float("nan")) if _mcol46 is not None else float("nan")
_max47 = max(F(r[6]) for r in _c20) if _c20 else float("nan")
check("B2n", f"\u00a72/\u00a74 the largest S20 margin falls from {_max46:.0f}\u00d7 (v4.6 workbook) to {_max47:.0f}\u00d7 (v4.7), as the letter says twice",
      f"the largest S20 margin falls from {_max46:.0f}\u00d7 to {_max47:.0f}\u00d7" in LETN
      and f"the S20 maximum is {_max47:.0f}\u00d7, not {_max46:.0f}\u00d7" in LETN and round(_max47) == round(_liab[-1][0]))

# ================================== 2. blocker 3: the Taiwan Biobank comparator ====================
_ref = lambda t: re.findall(r"^(\d+)\. (.+)$", t.split("## References", 1)[-1].split("\n---", 1)[0], flags=re.M)
_map = lambda t: {k.strip(): int(n) for k, n in re.findall(r"^(.+?) -> \[(\d+)\]\s*$", t, flags=re.M)}
_R47, _R46 = MD("01_manuscript/REFERENCES_NUMBERED.md"), MD46("01_manuscript/REFERENCES_NUMBERED.md")
_e47, _e46 = [(int(n), t) for n, t in _ref(_R47)], [(int(n), t) for n, t in _ref(_R46)]
_m47, _m46 = _map(_R47), _map(_R46)
_gone, _new = sorted(set(_m46) - set(_m47)), sorted(set(_m47) - set(_m46))
DROP = _m46[_gone[0]] if len(_gone) == 1 else None
_drop_entry = dict(_e46).get(DROP, "")
_pmid = re.search(r"PMID: (\d+)", _drop_entry)
_doi = re.search(r"https://doi\.org/(\S+?)\.?$", _drop_entry)
_au = _drop_entry.split(",")[0]
_WEI = re.compile("|".join([re.escape(x) for x in ([_pmid.group(1)] if _pmid else []) + ([_doi.group(1)] if _doi else [])
                           + ([_au, f"{_au.split()[0]} et al", _gone[0]] if _gone else [])]) or "(?!)")
# Fix pass (28 September 2026): the build's pattern allows one space, '_' or '-' between the words, so a
# non-breaking space, a hard-wrapped .md line or a two-line figure label hid a surviving mention. Any run of
# whitespace (NBSP and line breaks included), hyphens, soft hyphens or zero-width spaces now counts, and the Wei
# patterns are matched on whitespace-collapsed text. The build's pattern is kept as well (a superset, not a swap).
_GAP = r"[\s_\-­‐‑​⁠]*"
_TWB_WIDE = re.compile(rf"Taiwan{_GAP}Bio{_GAP}bank", re.I)
_collapse = lambda t: re.sub(r"[\s​⁠]+", " ", t)
_ANY = lambda t: _LP.TWB_ANY_RX.search(t) or _TWB_WIDE.search(t) or _WEI.search(_collapse(t))
_now = sorted(f"{c}:{k}" for c, k, t in _raw47 if _ANY(t))
_then = {}
for _c, _k, _t in _raw46:
    if _ANY(_t):
        _then.setdefault(_c, []).append(_k)
_classes = {"text", "docx", "xlsx", "pdf", "zip"}
check("B3a", f"\u00a72 the Taiwan Biobank / TWB / {_gone[0] if _gone else '?'} (PMID {_pmid.group(1) if _pmid else '?'}) is on no journal-facing "
             f"surface of folders 01-05 ({len(_raw47)} surfaces: md, csv, docx and xlsx XML parts, PDF text, zip members), "
             f"and each reader class finds it in v4.6",
      len(_raw47) > 100 and not _now and _classes <= set(_then) and not _LP.INCLUDE_TWB,
      f"now={_now[:4]} v4.6 classes={sorted(_then)}")
_dx_refs = []
_md_doc = safe(lambda: docx.Document(os.path.join(PKG, "01_manuscript", "CKM_Paper4_manuscript.docx")))
_after = False
for _q in (_md_doc.paragraphs if _md_doc is not None else []):
    if _q.style.name.startswith("Heading") and _q.text.strip() == "References":
        _after = True
        continue
    if _after and _q.style.name.startswith("Heading"):
        break
    if _after and re.match(r"\d+\. ", _q.text):
        _dx_refs.append((int(_q.text.split(".")[0]), _q.text.split(". ", 1)[1]))
_tp = MD("02_cover_declarations/TITLE_PAGE.md")
_title = re.search(r"^## Title\s*\n(.*?)\n\s*\n", _tp, flags=re.M | re.S)
_title = norm(_title.group(1)) if _title else ""
_last = dict(_e47).get(len(_e47), "")
check("B3b", f"\u00a72 the reference list has {len(_e47)} entries numbered 1..N in the .md and, with literal numerals and the same text, "
             f"in the manuscript .docx; entry N is the Zenodo deposit under the concept DOI and the record title",
      [n for n, _ in _e47] == list(range(1, len(_e47) + 1)) and len(_e47) == len(_m47) and _dx_refs == _e47
      and _con in _last and "[Software]" in _last and "Zenodo" in _last and _title
      and _last.split(". ", 1)[-1].startswith(f"{_title}{DEP['record_title_suffix']} [Software]")
      and _m47.get(_new[0] if len(_new) == 1 else "") == len(_e47),
      f"{len(_e47)} md, {len(_dx_refs)} docx; last={_last[:80]}")
# 29 September 2026: round 11 also wrote three abbreviated page ranges in full (512-25 -> 512-525 and two more), which
# the register anchors; v4.6's text is compared with its ranges expanded, so that and nothing else may differ.
_full_pp = lambda e: re.sub(r":(\d+)-(\d+)\.", lambda m: f":{m.group(1)}-{m.group(1)[:len(m.group(1)) - len(m.group(2))]}"
                           f"{m.group(2)}." if len(m.group(2)) < len(m.group(1)) else m.group(0), e)
# 1 October 2026: three author names were restored to their PubMed spelling; only these three may differ.
_DIA46 = {"Jurgenson T": "J\u00fcrgenson T", "Sveinbjornsson G": "Sveinbj\u00f6rnsson G", "Sipila TP": "Sipil\u00e4 TP"}
def _dia46(e):
    for a, b in _DIA46.items():
        e = e.replace(a, b)
    return e
_d46 = {n: _dia46(_full_pp(t)) for n, t in _e46}
_shift = [n for n, t in _e47 if t != _d46.get(n if (DROP is None or n < DROP) else n + 1)
          and n != len(_e47)]
_mapbad = [k for k in set(_m47) & set(_m46) if _m47[k] != _m46[k] - (1 if DROP and _m46[k] > DROP else 0)]
check("B3c", f"\u00a72 renumbering: every v4.6 entry n>={(DROP or 0) + 1} is v4.7 entry n-1 with the same text, the rest keep "
             f"their numbers, and the author-date map moves the same way ({len(_gone)} key dropped, {len(_new)} added)",
      DROP is not None and not _shift and not _mapbad and len(_new) == 1 and len(_e46) == len(_e47),
      f"drop={DROP} shifted-wrong={_shift[:5]} map-wrong={_mapbad[:5]} new={_new}")


def _cites(t):
    return [int(n) for m in re.finditer(r"\[(\d+(?:\s*,\s*\d+)*)\]", t) for n in re.findall(r"\d+", m.group(1))]


def _cmap(ns):
    return sorted(n - (1 if n > DROP else 0) for n in ns if n != DROP)


_mdk = [k for k in TEXTS if k.endswith(".md") and "REFERENCES_NUMBERED" not in k and re.match(r"0[124]_", k)]
_dxk = [k for k in TEXTS if k.endswith(".docx")]
_cm7 = sorted(n for k in _mdk for n in _cites(MD(k)))
_cm6 = sorted(n for k in _mdk for n in _cites(MD46(k)))
_cd7 = sorted(n for k in _dxk for n in _cites(MD(k)))
_cd6 = sorted(n for k in _dxk for n in _cites(MD46(k)))
_nn = _m47.get(_new[0], -1) if len(_new) == 1 else -1
check("B3d", "\u00a72 in-text citations: v4.6's, less the dropped reference and renumbered, plus the deposit's, are v4.7's (.md and .docx)",
      DROP is not None and _cm7 and sorted(_cmap(_cm6) + [_nn] * _cm7.count(_nn)) == _cm7
      and sorted(_cmap(_cd6) + [_nn] * _cd7.count(_nn)) == _cd7 and _nn not in _cmap(_cm6),
      f"md {len(_cm6)}->{len(_cm7)} docx {len(_cd6)}->{len(_cd7)}")
_where = sorted(k for k in TEXTS if k.endswith((".md", ".docx")) and "REFERENCES" not in k and _nn in _cites(MD(k)))
check("B3e", f"\u00a73 item 25: the deposit, reference {_nn}, is cited only in the Declarations (.md, .docx and the manuscript's copy)",
      _where == sorted(["01_manuscript/CKM_Paper4_manuscript.docx", "02_cover_declarations/DECLARATIONS.docx",
                        "02_cover_declarations/DECLARATIONS.md"])
      and all(_cites(MD(k)).count(_nn) == 1 for k in _where), f"{_where}")
_dep_scripts = set(os.listdir(os.path.join(REPO, "code", "scripts")))
check("B3f", f"\u00a72 the deposit excludes the {words(len(_LP.TWB_ONLY_SCRIPTS))} comparator scripts (lib_package.TWB_ONLY_SCRIPTS)",
      not _LP.INCLUDE_TWB and _LP.TWB_ONLY_SCRIPTS and not (set(_LP.TWB_ONLY_SCRIPTS) & _dep_scripts)
      and f"The deposit excludes the {words(len(_LP.TWB_ONLY_SCRIPTS))} comparator scripts" in LETN)
_wald = res_rows("koges_dm_bmi_persnp_wald.csv")
_f5 = [r for r in safe(lambda: list(csv.DictReader(io.open(os.path.join(PKG, "05_source_data", "fig5_source.csv"),
                                                              encoding="utf-8"))), []) if r["panel"] == "c"]
_f5d = {r["row"]: r for r in _f5}
# prep_fig5.py keeps the 3-dp values once, as an equality assertion against the file (DRAWN_3DP); what it DRAWS must be
# the file's column, and the renderer must type none of them
_p5 = io.open(os.path.join(FIG, "prep_fig5.py"), encoding="utf-8").read()
# only 3-decimal values are distinctive: fig5.R's axis limit -0.1 is not rs60808706's ratio (-0.100, written -0.1)
_lit = [r["wald"] for r in _wald if re.search(r"\.\d{3}$", r["wald"])
        and re.search(rf"(?<![\d.]){re.escape(r['wald'])}(?!\d)", io.open(os.path.join(FIG, "fig5.R"), encoding="utf-8").read())]
check("B3g", f"\u00a72 the S6c per-SNP Wald ratios come from the saved file: the {len(_wald)} source-data rows equal it and name it, "
             f"the package ships it, prep_fig5.py reads it and draws its columns, and fig5.R types no ratio",
      len(_wald) >= 5 and len(_f5) == len(_wald)
      and all(_f5d.get(r["SNP"]) and F(_f5d[r["SNP"]]["b"]) == F(r["wald"]) and F(_f5d[r["SNP"]]["se"]) == F(r["wald_se"])
              and "koges_dm_bmi_persnp_wald.csv" in _f5d[r["SNP"]]["source_file"] for r in _wald)
      and md5f(os.path.join(RES, "koges_dm_bmi_persnp_wald.csv")) == md5f(os.path.join(PKG, "05_source_data", "koges_dm_bmi_persnp_wald.csv"))
      and 'rd("koges_dm_bmi_persnp_wald.csv")' in _p5
      and re.search(r'add\("c",[^\n]*\n?[^\n]*r\["wald"\], r\["wald_se"\]', _p5) is not None
      and not _lit, f"{len(_f5)} rows; fig5.R types {_lit[:3]}")
check("B3h", f"\u00a72 the letter's reference statement is the lists': reference {DROP} ({_au.split()[0] if _au else '?'} et al. "
             f"{_gone[0].split()[-1] if _gone else '?'}) dropped, references {(DROP or 0) + 1}\u2013{len(_e46)} became {DROP}\u2013{len(_e46) - 1}",
      DROP is not None and f"Reference {DROP} ({_au.split()[0]} et al. {_gone[0].split()[-1]}), cited only for it, is dropped, "
                           f"so references {DROP + 1}\u2013{len(_e46)} became {DROP}\u2013{len(_e46) - 1}" in LETN
      and f"renumbering of references {DROP + 1}\u2013{len(_e46)} to {DROP}\u2013{len(_e46) - 1}" in LETN)

# ================================== D. section 4's last row: the documents' own metadata ============
# "The documents carried the internal paper label and generator metadata, with local times labelled UTC | Article
# titles, the author as creator, true UTC". True UTC is tested against a second representation: the file's own
# modification time, which the build's copies preserve (a local time labelled UTC is off by the zone offset).
_corr = re.search(r"^Corresponding author: \*\*(.+?)\*\*", _tp, flags=re.M)
_corr = re.sub(r",\s*[A-Za-z.]+$", "", _corr.group(1)) if _corr else ""


def _meta(p):
    try:
        return _meta1(p)
    except Exception as e:                                           # noqa: BLE001 - an unreadable file fails D1 by name
        return {"who": None, "title": f"<unreadable: {type(e).__name__}>", "app": "?", "skew_h": 99}


def _meta1(p):
    with zipfile.ZipFile(p) as z:
        app = z.read("docProps/app.xml").decode("utf-8", "replace") if "docProps/app.xml" in z.namelist() else ""
    if p.endswith(".docx"):
        c = docx.Document(p).core_properties
        who, created = c.author, c.created
    else:
        c = openpyxl.load_workbook(p, read_only=True).properties
        who, created = c.creator, c.created
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=datetime.timezone.utc)          # dcterms:created is W3CDTF, UTC
    mt = datetime.datetime.fromtimestamp(os.path.getmtime(p), datetime.timezone.utc)
    appm = re.search(r"<Application>([^<]*)</Application>", app)
    return {"who": who, "title": c.title or "", "app": appm.group(1) if appm else "",
            "skew_h": round(abs((created - mt).total_seconds()) / 3600, 2) if created else 99}


_docs = lambda pkg: sorted(p for e in ("docx", "xlsx") for p in glob.glob(os.path.join(pkg, "0[1-4]_*", f"*.{e}")))
_M7 = {os.path.basename(p): _meta(p) for p in _docs(PKG)}
_M6 = {os.path.basename(p): _meta(p) for p in _docs(PKG46)}
_bad_meta = [f"{k}: {v}" for k, v in _M7.items() if v["who"] != _corr or "CKM Paper 4" in v["title"] or v["app"] or v["skew_h"] > 1]
check("D1", f"§4 last row: every .docx/.xlsx of folders 01-04 ({len(_M7)}) names the corresponding author ({_corr}) as creator, "
            "has no internal 'CKM Paper 4' title and no generator Application, and records its creation in true UTC (within an "
            "hour of the file's own time); v4.6 had each of the three defects",
      _corr and len(_M7) >= 7 and not _bad_meta
      and any("CKM Paper 4" in v["title"] for v in _M6.values()) and any(v["app"] for v in _M6.values())
      and any(v["skew_h"] > 1 for v in _M6.values()), f"{_bad_meta[:3]}")

# ================================== N. the new Steiger prose, numbers vs source ====================
# each .md with the SAME SECTION of its .docx: the manuscript .docx carries Methods, Results and Discussion, and the
# SI .docx every Supplementary Methods, so the whole-document test let a phrase in one section stand in for another
_TW = {"METHODS": ("01_manuscript/METHODS.md", "01_manuscript/CKM_Paper4_manuscript.docx#Methods"),
       "SM11": ("04_supplementary/SUPPLEMENTARY_INFORMATION.md#Supplementary Methods 11 |",
                "04_supplementary/SUPPLEMENTARY_INFORMATION.docx#Supplementary Methods 11 |"),
       "STROBE": ("02_cover_declarations/STROBE_MR_CHECKLIST.md", "02_cover_declarations/STROBE_MR_CHECKLIST.docx"),
       "DISCUSSION": ("01_manuscript/DISCUSSION.md", "01_manuscript/CKM_Paper4_manuscript.docx#Discussion")}
_mex = {(r["set"], r["exposure"], r["outcome"]): r for r in res_rows("steiger_margin_exact.csv")}
_liabx = sorted((F(r["margin_exact"]), r) for (s, _, _), r in _mex.items() if s == "staging")
_nl = res_rows("steiger_network_liability.csv")
_E = lambda r: f"{r['exposure']}\u2192{r['outcome']}"
_LIP = {"HDL", "LDL", "TC", "TG"}


def num_check(cid, what, surfaces, phrase, cond=True, detail=""):
    miss = [f"{s}:{f.split('/')[-1]}" for s in surfaces for f in _TW[s] if norm(phrase) not in norm(MD(f))]
    check(cid, f"numbers vs source, {what}: '{phrase[:90]}{'...' if len(phrase) > 90 else ''}' in {', '.join(surfaces)} "
               f"(.md and the same section of its .docx)",
          cond and not miss, f"missing in {miss}; {detail}")


_qf = sorted((F(g["margin_floored"]), f"{k[0]}\u2192{k[1]}", g) for k, g in _gate.items())
_q15 = [x for x in _qf if x[0] < 1.5]
_q15_in = [x for x in _q15 if not T(next(r for r in _marg if (r["exposure"], r["outcome"]) == (x[2]["exposure"], x[2]["outcome"]))["cross"])]
_q15_x = [x for x in _q15 if x not in _q15_in]
_cross = [r for r in _marg if T(r["cross"])]
_fw = sum(1 for r in _cross if r["direction"] == "forward")
num_check("N1", "the smallest quantitative-call margin in the staging graph (steiger_network_exact.csv)", ["METHODS"],
          f"the smallest margin anywhere in the graph is {_qf[0][0]:.2f}\u00d7 ({_qf[0][1]})")
num_check("N2", "STROBE 12a's smallest margin (steiger_network_exact.csv)", ["STROBE"],
          f"its smallest value being {_qf[0][0]:.2f}\u00d7 for {_qf[0][1]}")
_q15_in_s = sorted(_q15_in, key=lambda x: x[0])
num_check("N3", "the quantitative-call edges below 1.5\u00d7 (steiger_network_exact.csv)", ["METHODS"],
          f"{words(len(_q15))} edges sit below a 1.5\u00d7 fragility threshold: the within-stage lipid edges "
          + ", ".join(f"{e} ({v:.2f}\u00d7)" for v, e, _ in _q15_in_s[:-1]) + f" and {_q15_in_s[-1][1]} ({_q15_in_s[-1][0]:.2f}\u00d7), "
          f"and one cross-stage edge, the backward {_q15_x[0][1]} ({_q15_x[0][0]:.2f}\u00d7)" if _q15_in_s and len(_q15_x) == 1 else "<no derivation>",
          all(e.split("\u2192")[0] in _LIP and e.split("\u2192")[1] in _LIP for _, e, _ in _q15_in)
          and len(_q15_x) == 1 and next(r for r in _marg if _E(r) == _q15_x[0][1])["direction"] == "backward")
num_check("N4", "STROBE 12a's quantitative-call edges below 1.5\u00d7 (steiger_network_exact.csv)", ["STROBE"],
          f"on the quantitative call {words(len(_q15))} edges fall below a 1.5\u00d7 threshold, {words(len(_q15_in))} within-stage lipid edges "
          f"({', '.join(e for _, e, _ in _q15_in_s[:-1])} and {_q15_in_s[-1][1]}) and the backward, discordant {_q15_x[0][1]} ({_q15_x[0][0]:.2f}\u00d7)"
          if _q15_in_s and len(_q15_x) == 1 else "<no derivation>")
num_check("N5", f"cross-stage concordance {_fw} of {len(_cross)} (steiger_margin.csv)", ["METHODS"],
          f"cannot inflate the {_fw}-of-{len(_cross)} concordance")
num_check("N6", f"concordance unchanged at {_fw} of {len(_cross)} after the 76-edge check (steiger_network_liability.csv)", ["METHODS", "DISCUSSION"],
          f"at {_fw} of {len(_cross)}")
_cadsbp = _sbp.get(("CAD", "SBP"), {})
num_check("N7", "CAD\u2192SBP on the allele-compatible set (steiger_sbp_strict.csv)", ["METHODS"],
          f"its call is unchanged on the allele-compatible SBP instrument set ({F(_cadsbp.get('margin_strict_floored', 'nan')):.2f}\u00d7)")
num_check("N8", "SM11's CAD\u2192SBP on the allele-compatible set, and none of its calls changes (steiger_sbp_strict.csv)", ["SM11"],
          f"none of the {words(len(_sbp)) if len(_sbp) < 10 else len(_sbp)} calls changes and CAD\u2192SBP is {F(_cadsbp.get('margin_strict_floored', 'nan')):.2f}\u00d7",
          not any(T(r[c]) for r in _sbp.values() for c in ("call_change_floored", "liab_call_change_floored", "call_change_exact", "liab_call_change_exact")))
_xl = sorted((F(r["margin"]), _E(r)) for r in _cross)
num_check("N9", "every liability-scale cross-stage call clears the bound (steiger_margin.csv; the bound is the minimum's first decimal, rounded down)",
          ["METHODS"], f"On the liability scale every cross-stage call clears {int(_xl[0][0] * 10) / 10:.1f}\u00d7", _xl[0][0] > int(_xl[0][0] * 10) / 10)
num_check("N10", f"the 40-fold prevalence change, an upper bound so rounded UP ({100 * max(_rc):.3f}% -> {_UP40}%; "
                 f"steiger_prevalence_40x.csv)", ["METHODS", "STROBE"],
          f"moves the summed variance explained by at most {_UP40}%")
_lf = [x for x in _liab]
num_check("N11", "SM11's smallest liability-scale margin, floored and floor-free (steiger_margin.csv, steiger_margin_exact.csv)", ["SM11"],
          f"the smallest staging-graph margin moves from {_liab[0][0]:.2f}\u00d7 to {_liabx[0][0]:.2f}\u00d7 ({_E(_liabx[0][1])})",
          _liab[0][1] == _E(_liabx[0][1]))
_x15 = [(round(v, 2), _E(r)) for v, r in _liabx if v < 1.5]
_grp = []
for _v, _e in _x15:
    if _grp and _grp[-1][0] == _v:
        _grp[-1][1].append(_e)
    else:
        _grp.append((_v, [_e]))
num_check("N12", "SM11's floor-free liability-scale edges below 1.5\u00d7 (steiger_margin_exact.csv)", ["SM11"],
          f"{words(len(_x15))} within-stage lipid edges fall below 1.5\u00d7 ("
          + ", ".join(f"{' and '.join(es)} {v:.2f}\u00d7" for v, es in _grp) + ")",
          all(not T(r["cross"]) and r["exposure"] in _LIP and r["outcome"] in _LIP for v, r in _liabx if v < 1.5))
_xx = sorted((F(r["margin_exact"]), _E(r)) for (s, _, _), r in _mex.items() if s == "staging" and T(r["cross"]))
num_check("N13", "SM11's smallest floor-free cross-stage margin (steiger_margin_exact.csv)", ["SM11"],
          f"the smallest cross-stage margin is {_xx[0][0]:.2f}\u00d7 ({_xx[0][1]})")
num_check("N14", "SM11's quantitative CAD\u2192SBP margin, floored to floor-free (steiger_network_exact.csv)", ["SM11"],
          f"the one cross-stage edge below 1.5\u00d7, {_q15_x[0][1]}, moves from {_q15_x[0][0]:.2f}\u00d7 to "
          f"{F(_q15_x[0][2]['margin_exact']):.2f}\u00d7" if len(_q15_x) == 1 else "<no derivation>")
_adm = [r for r in _nl if T(r["bonferroni"]) and not T(r["in_staging_graph"]) and T(r["correct_exact"])]
num_check("N15", f"the {len(_nl)} network edges with a binary exposure or outcome (steiger_network_liability.csv)",
          ["METHODS", "SM11", "STROBE", "DISCUSSION"], f"for all {len(_nl)} network edges with a binary exposure or outcome",
          all(r["exposure"] in _BINN or r["outcome"] in _BINN for r in _nl) and len(_nl) == len({(r["exposure"], r["outcome"]) for r in _nl}))
num_check("N16", "the one further edge admitted without the floor (steiger_network_liability.csv)", ["SM11"],
          f"admits one further Bonferroni-significant edge, {_E(_adm[0])} ({F(_adm[0]['margin_exact']):.2f}\u00d7, within a stage), and no cross-stage edge"
          if len(_adm) == 1 else "<no derivation>", len(_adm) == 1 and not T(_adm[0]["cross"]))
num_check("N17", "the Methods' and Discussion's statement of that edge (steiger_network_liability.csv)", ["METHODS"],
          f"one further Bonferroni-significant edge would enter ({_E(_adm[0])}, within a stage) and no cross-stage edge would"
          if len(_adm) == 1 else "<no derivation>")
_flr = sorted(((F(r["margin_floored"]), r) for r in _nl if T(r["bonferroni"]) and not T(r["in_staging_graph"])
               and T(r["correct_floored"]) and T(r["cross"])), key=lambda x: x[0])
num_check("N18", "the two backward edges the floor would admit, their floor-free reversal and the concordance they would give "
                 "(steiger_network_liability.csv)", ["SM11"],
          f"two backward edges, {_E(_flr[0][1])} ({_flr[0][0]:.2f}\u00d7) and {_E(_flr[1][1])} ({_flr[1][0]:.2f}\u00d7), which would lower "
          f"cross-stage concordance to {_fw} of {len(_cross) + len(_flr)}; both reverse once the floor is removed "
          f"({F(_flr[0][1]['margin_exact']):.2f}\u00d7 and {F(_flr[1][1]['margin_exact']):.2f}\u00d7), because the "
          f"{_flr[0][1]['outcome']} and {_flr[1][1]['outcome']} outcome sides carry {int(_flr[0][1]['n_floored_out'])} floored variants each"
          if len(_flr) == 2 else "<no derivation>",
          len(_flr) == 2 and all(r["direction"] == "backward" and not T(r["correct_exact"]) for _, r in _flr)
          and _flr[0][1]["n_floored_out"] == _flr[1][1]["n_floored_out"])
_flip = [k for k, r in _mex.items() if T(r["flip"])] + [k for k, g in _gate.items() if not T(g["correct_exact"])]
num_check("N19", "no call flips without the floor (steiger_margin_exact.csv, steiger_network_exact.csv)", ["SM11"],
          f"no direction call changes among the {sum(1 for k in _mex if k[0] == 'staging')} staging-graph edges or the "
          f"{sum(1 for k in _mex if k[0] == 'headline')} edges of Supplementary Table S11", not _flip, f"flips {_flip[:3]}")

# ================================== Q. every quotation in the letter ===============================
_quotes = [q.strip() for q in re.findall(r"^>\s?(.+)$", LET, flags=re.M)]
_allmd = norm("\n".join(v for k, v in SURF.items() if k.endswith(".md")))
check("Q1", f"every '> ' block quotation ({len(_quotes)}) occurs verbatim in a shipped .md"
            + (" - there are none: this letter quotes inline, and Q2-Q5 check those quotations" if not _quotes else ""),
      not [q for q in _quotes if norm(q) not in _allmd])
# New wording, each with the surfaces on which it is new. A phrase that was already in v4.6 is not evidence of an
# edit, so its count must RISE from v4.6 to v4.7 on every named surface: six of these passed with v4.6 posing as
# v4.7 when presence alone was tested (fix pass, 28 September 2026). The surfaces are the ones where the count rose
# when the list was written; a later build that moves the wording fails here and the list is updated, not skipped.
_MS = "01_manuscript/CKM_Paper4_manuscript.docx#"
_DEC, _STR, _COV = "02_cover_declarations/DECLARATIONS", "02_cover_declarations/STROBE_MR_CHECKLIST", "02_cover_declarations/COVER_LETTER"
_XL, _SI = "04_supplementary/Supplementary_Tables.xlsx", "04_supplementary/SUPPLEMENTARY_INFORMATION"
QNEW = [("release v1.2.4", ("01_manuscript/METHODS.md", _MS + "Methods", _MS + "Declarations", f"{_DEC}.md", f"{_DEC}.docx",
                            f"{_STR}.md", f"{_STR}.docx", f"{_COV}.md", f"{_COV}.docx")),
        ("\u2026no new ethics approval or participant consent was required",
         (_MS + "Declarations", f"{_DEC}.md", f"{_DEC}.docx", f"{_STR}.md", f"{_STR}.docx")),
        ("adiposity \u2192 HF: estimated ~80% not via CAD", ("03_main_figures/Figure2.pdf",)),
        ("Before fitting this post-hoc refit, we recorded three stability criteria\u2026", ("01_manuscript/METHODS.md", _MS + "Methods")),
        ("A clinically important question", ("01_manuscript/INTRODUCTION.md", _MS + "Background")),
        ("fitting one multiplicative factor \u2026 after absorbing it", ("01_manuscript/METHODS.md", _MS + "Methods")),
        ("\u2026consistent with a global multiplicative scaling factor", ("01_manuscript/RESULTS.md", _MS + "Results")),
        ("a single scaling factor", ("01_manuscript/RESULTS.md", _MS + "Results")),
        ("the fitted multiplicative scaling line", ("01_manuscript/FIGURE_LEGENDS.md", _MS + "Figure Legends")),
        ("\u2026but graph-level portability remains uncertain", ("01_manuscript/FIGURE_LEGENDS.md", _MS + "Figure Legends")),
        ("in parallel", ("01_manuscript/FIGURE_LEGENDS.md", _MS + "Figure Legends")),
        ("In the specified model, an estimated 80% of the BMI\u2013HF association was not CAD-mediated.",
         ("01_manuscript/RESEARCH_INSIGHTS.md", _MS + "Research Insights")),
        ("\u2026estimated not to operate through coronary disease; the estimate remained stable against two UK-Biobank-free heart-failure outcomes",
         (f"{_COV}.md", f"{_COV}.docx")),
        ("scales differ", ("01_manuscript/FIGURE_LEGENDS.md", _MS + "Figure Legends")),
        ("filled marks, *P* < 0.05; open, non-significant", ("01_manuscript/FIGURE_LEGENDS.md", _MS + "Figure Legends")),
        ("is genetically unresolved", ("01_manuscript/ABSTRACT.md", _MS + "Abstract")),
        ("to our knowledge", ("01_manuscript/INTRODUCTION.md", _MS + "Background")),
        ("quantitative-trait approximation", (_XL,)),
        ("misses the threshold", (_XL,)),
        ("P < 0.05 in both", ("03_main_figures/Figure4.pdf",)),
        ("P < 0.05 in one or neither", ("03_main_figures/Figure4.pdf",)),
        ("Title page", ("02_cover_declarations/TITLE_PAGE.md", "02_cover_declarations/TITLE_PAGE.docx")),
        ("<1E-300", (_XL,)),
        ("indexed by a contents sheet", (_MS + "Declarations", f"{_DEC}.md", f"{_DEC}.docx")),
        ("the absence of a detectable direct effect", ("01_manuscript/RESULTS.md", _MS + "Results")),
        ("the derived result tables it produces", ("01_manuscript/METHODS.md", _MS + "Methods", _MS + "Declarations",
                                                   f"{_DEC}.md", f"{_DEC}.docx", f"{_STR}.md", f"{_STR}.docx")),
        ("clears 2.3\u00d7", ("01_manuscript/METHODS.md", _MS + "Methods")),
        ("are deposited", (f"{_SI}.md", f"{_SI}.docx")),
        ("CAD-independent T2D\u2192HF: not detected", ("03_main_figures/Figure2.pdf",)),
        # 29 September 2026: quoted by the final-check table
        ("at most 4.7%", ("01_manuscript/METHODS.md", _MS + "Methods", f"{_STR}.md", f"{_STR}.docx", _XL)),
        ("every cross-stage call clears 2.3\u00d7", ("01_manuscript/METHODS.md", _MS + "Methods")),
        ("retains conditional associations with", ("01_manuscript/CONCLUSIONS.md", _MS + "Conclusions"))]   # appended: ids are list positions
QOLD = ["clinically decisive", "no external MR service", "(common driver)", "is genetically untested",
        "every cross-stage call clears 1.9\u00d7", "every pleiotropy-robust estimator", "below the threshold",
        "EUR-anchored only", "vanished", "dissolve", "null direct effect", "Front Matter", "clears 1.9\u00d7",
        "every cross-stage direction call clears 1.9\u00d7", "is consistent with acting"]          # appended: ids are list positions
QINTRO = ["Five within-stage lipid pairs", "one table per worksheet", "the undetected direct effect", "the derived data it reads",
          "at most 4.6%"]
QREVIEW = ["Final Pre-submission Audit"]
# wording the letter says is KEPT: it must print on the title page of both packages, the same number of times (Q11)
QKEPT = ["Adiposity-centred", "causal architecture"]
QMETA = {"> ": "letter syntax", "Additional file N": "a naming pattern", "offset": "the class word (Q7)",
         "common driver": "scoped to Figure 2a (Q8)", "estimated": "a single word the review proposed",
         "multivariable MR": "the review's proposed footer text, not adopted", "median": "a word S1 misused",
         "edges": "a single word", "1.92": "a pattern a gate matched", "deleted:": "register syntax",
         "renumbered only": "register syntax", "12": "a number, not wording: the whole-number F label (G2)",
         "association": "a single word", "stroke": "a single word", "clinical": "a single word",
         "Introduction": "a section name", "Background": "a section name",
         "\u2212-0.2%": "the R3 letter's length figure as the letter builder printed it (verify_rebuttal_r3 asserts the fix)"}
# the letter quotes with straight double quotes; the register's \u00abanchors\u00bb are not quotations (one holds a lone quote)
_LQ_SRC = re.sub(r"\u00ab.*?\u00bb", "", LET.split("\n## Appendix", 1)[0])
_lq = [m.group(1) for m in re.finditer(r'"([^"\n]+?)"', _LQ_SRC)]
_known = {q for q, _ in QNEW} | set(QOLD) | set(QINTRO) | set(QREVIEW) | set(QMETA) | set(QKEPT)
check("Q2", f"every straight-double-quoted string in the letter ({len(_lq)}) is classified (new, retired, introduced-and-fixed, "
            f"kept, review, or not a quotation)",
      _lq and all(q in _known for q in _lq), f"unclassified {[q for q in _lq if q not in _known][:4]}")
_Q47 = {k: qn(v) for k, v in TEXTS.items()}
_Q46 = {k: qn(v) for k, v in TEXTS46.items()}
_L47 = {k: v.lower() for k, v in _Q47.items()}
_L46 = {k: v.lower() for k, v in _Q46.items()}
_used = set(_lq)
for _i, (_q, _where) in ((i, x) for i, x in enumerate(QNEW, 1) if x[0] in _used):
    _parts = [qn(x).strip(" ,;") for x in _q.split("\u2026") if qn(x).strip(" ,;")]
    _long = max(_parts, key=len)
    _rise = {w: (qn(MD(w)).count(_long), qn(MD46(w)).count(_long)) for w in _where}
    check(f"Q3.{_i}", f"new wording the letter quotes ships (every '\u2026' fragment on one v4.7 surface) and is new (its count "
                      f"rose from v4.6 on the {len(_where)} surface(s) where it was written): \u201c{_q[:60]}\u201d",
          any(all(p in v for p in _parts) for v in _Q47.values()) and all(a > b for a, b in _rise.values()),
          f"(v4.7, v4.6) counts {_rise}")
for _i, _q in ((i, q) for i, q in enumerate(QOLD, 1) if q in _used):
    _lo = qn(_q).lower()                   # case-insensitive: the wording at a sentence start is the same wording
    _now_ = sorted(k for k, v in _L47.items() if _lo in v)
    _then_ = sorted(k for k, v in _L46.items() if _lo in v)
    check(f"Q4.{_i}", f"retired wording the letter quotes is on no v4.7 surface, in any case, and was, verbatim, on a v4.6 one: "
                      f"\u201c{_q[:60]}\u201d",
          not _now_ and _then_ and any(qn(_q) in v for v in _Q46.values()), f"now={_now_[:3]} v4.6={len(_then_)}")
for _i, _q in ((i, q) for i, q in enumerate(QINTRO, 1) if q in _used):
    _lo = qn(_q).lower()
    check(f"Q5.{_i}", f"wording introduced and fixed within this round is on neither v4.7 nor v4.6, in any case: \u201c{_q[:60]}\u201d",
          not any(_lo in v for v in _L47.values()) and not any(_lo in v for v in _L46.values()))
_rvtitle = re.search(r'internal review, "([^"]+)" of package', LET_RAW)
check("Q6", f"the review title the header comment quotes (\u201c{_rvtitle.group(1) if _rvtitle else '?'}\u201d) is the review document's",
      _rvtitle is not None and _rvtitle.group(1) in QREVIEW and _rvtitle.group(1).lower() in _rvtext.lower())
_off = sorted({f"{k}: \u2026{s[:70]}" for k, v in TEXTS.items() for s in re.split(r"(?<=[.;])\s+", norm(v))
               if re.search(r"\boffset", s, flags=re.I) and "treated participants" not in s})
_offrx = r"(?:global|scaling|global-scaling|multiplicative)[ -]offset|fitting one offset"
check("Q7", "\u00a73 items 8 and 39: every 'offset' left is the additive SBP-treatment one; the global-offset wording is gone "
            "(it was in v4.6); the workbook carries no 'offset' in v4.7 or v4.6",
      not _off and not any(re.search(_offrx, norm(v), flags=re.I) for v in TEXTS.values())
      and any(re.search(_offrx, norm(v), flags=re.I) for v in TEXTS46.values())
      and "offset" not in MD("04_supplementary/Supplementary_Tables.xlsx").lower()
      and "offset" not in MD46("04_supplementary/Supplementary_Tables.xlsx").lower(), f"{_off[:3]}")
check("Q8", "\u00a73 item 9 and \u00a75 decision 13: 'common driver', in any case, is gone from the Figure 2 PDF (it was there in "
            "v4.6) and from the Figure 2 legend's panel-a sentence",
      "common driver" not in qn(MD("03_main_figures/Figure2.pdf")).lower() and "common driver" in qn(MD46("03_main_figures/Figure2.pdf"))
      and "(common driver)" not in norm(MD("01_manuscript/FIGURE_LEGENDS.md")).lower())
_WORDS = lambda s: len([t for t in re.split(r"[\s\u2013\u2014]+", s.strip()) if t])
_abs = MD("01_manuscript/ABSTRACT.md")
_absf = re.search(r"\*\*Background\.\*\*.*?(?=\n\s*\n##|\Z)", _abs, flags=re.S)
_absw = _WORDS(re.sub(r"\*\*(Background|Methods|Results|Conclusions)\.\*\*", "", _absf.group(0)).replace("**", "")) + 4 if _absf else -1
check("Q9", f"\u00a73 item 10: the abstract is {_absw} words by the Word convention the r10 verifier uses, within 350, as the letter says",
      0 < _absw <= 350 and f"{_absw} Microsoft Word words" in LETN)
_ri = MD("01_manuscript/RESEARCH_INSIGHTS.md")
_rib = [b.strip() for b in re.split(r"\u2022|<br>", _ri.split("**What is new?**")[1].split("\n")[0]) if b.strip(" |")] if "**What is new?**" in _ri else []
_rib = [b.strip(" |") for b in _rib if b.strip(" |")]
_q22 = "In the specified model, an estimated 80% of the BMI\u2013HF association was not CAD-mediated."
check("Q10", f"\u00a73 item 22: the bullet is in 'What is new?' and is {len(_q22)} characters, as the letter says; every bullet <= 100",
      _q22 in _rib and f"({len(_q22)} characters)" in LETN and all(len(b) <= 100 for b in _rib), f"{_rib}")
_tp47, _tp46 = MD("02_cover_declarations/TITLE_PAGE.md"), MD46("02_cover_declarations/TITLE_PAGE.md")
_kept = {q: (_tp47.count(q), _tp46.count(q)) for q in QKEPT if q in _used}
check("Q11", f"wording the letter says is kept ({', '.join(_kept)}) prints on the v4.7 title page as often as on v4.6's",
      len(_kept) == len(QKEPT) and all(a == b >= 1 for a, b in _kept.values()), f"(v4.7, v4.6) counts {_kept}")

# ================================== G. the final check's figure fixes (2026-09-28) =====================
# The letter's final-check table says three figure defects are fixed in v4.7: Figure 2a's note, Figure 2's conditional-F
# labels, and Figure 3c's unlabelled x axis. Each is pinned to the figure's text layer here, and the F labels also to
# their source table, so a re-render that reverts one of them fails. Each check also requires what the reader must
# see (a blank or unreadable PDF reads as "" and would pass an absence test on its own).
_F2, _F2o = qn(MD("03_main_figures/Figure2.pdf")), qn(MD46("03_main_figures/Figure2.pdf"))
# The retired note is matched on its arrow-free opening: a planted arrow reaches the text layer as '\u00b7' (base-14
# font) or with soft hyphens (Arial), so a test on the whole old label could not be shown to trip.
_G1new, _G1old = "CAD-independent T2D\u2192HF: not detected", "no CAD-independent T2D"
check("G1", "Figure 2a's note reads 'CAD-independent T2D\u2192HF: not detected'; v4.6's 'no CAD-independent T2D\u2192HF "
            "association' (matched on 'no CAD-independent T2D') is gone from v4.7 and was in v4.6",
      _F2.count(_G1new) == 1 and _G1old not in _F2 and _G1old in _F2o,
      f"new label x{_F2.count(_G1new)}, old label in v4.7={_G1old in _F2}, in v4.6={_G1old in _F2o}")
# The plotted rows are the generator's: fig2.R keeps the mvmr_cascade.csv models named in its OUTMAP (panels b and e).
_om = re.search(r"OUTMAP\s*<-\s*c\(([^)]*)\)", io.open(os.path.join(FIG, "fig2.R"), encoding="utf-8").read())
_G2m = re.findall(r"(\w+)\s*=", _om.group(1)) if _om else []
_G2w = sorted(f"{float(r['cond_F']):.1f}" for r in res_rows("mvmr_cascade.csv") if r["model"] in _G2m)
_G2b = sorted(re.findall(r"F=(\d+(?:\.\d+)?)", _F2))                              # panel b: 'F=12.2'
_G2e = re.findall(r"(?<![=\d.])\b(\d+\.\d)\b(?![\d%])", _F2)                      # panel e bar labels: bare '12.2'
_G2miss = [v for v in _G2w if _G2e.count(v) < _G2w.count(v)]
check("G2", f"Figure 2's conditional-F labels are mvmr_cascade.csv's cond_F to one decimal for the {len(_G2w)} plotted "
            f"rows (fig2.R OUTMAP {_G2m}): panel b's 'F=' labels equal them and panel e prints each; v4.6 printed whole "
            f"numbers ('F=12')",
      bool(_G2w) and _G2b == _G2w and not _G2miss
      and re.search(r"F=\d+(?![.\d])", _F2) is None and re.search(r"F=\d+(?![.\d])", _F2o) is not None,
      f"want {_G2w}; panel b {_G2b}; panel e missing {_G2miss}")
_F3, _F3o = MD("03_main_figures/Figure3.pdf"), MD46("03_main_figures/Figure3.pdf")
_G3t, _G3o = re.findall(r"[A-Za-z]+", _F3), re.findall(r"[A-Za-z]+", _F3o)
check("G3", "Figure 3c's x axis names its two stages: the words 'raw' and 'corrected' print (neither was in v4.6); the "
            "reader sees both pages ('MR estimate')",
      "raw" in _G3t and "corrected" in _G3t and "raw" not in _G3o and "corrected" not in _G3o
      and "MR estimate" in _F3 and "MR estimate" in _F3o,
      f"v4.7 raw x{_G3t.count('raw')} corrected x{_G3t.count('corrected')}; v4.6 raw x{_G3o.count('raw')} "
      f"corrected x{_G3o.count('corrected')}")

# ================================== M. the midpoint audit ===========================================


def audit_paragraph(tag):
    m = re.search(rf"^\*\*{tag}\.\*\*.*?(?=\n\s*\n)", section(6), flags=re.M | re.S)
    return norm(m.group(0)) if m else ""


_nl_m, _fm, _vm, _newm = load_audit(MID)
_ag_m = audit_agents(MID)
_cm = split_counts(_fm, _vm)
_pm = audit_paragraph("Midpoint")
check("M1", f"\u00a71 the midpoint row is the saved run's: {len(_fm)} findings ({_cm['blocker']} blocker, {_cm['major']} major, "
            f"{_cm['minor']} minor, {_cm['refuted']} refuted)",
      _S1.get("Findings of the midpoint audit of our own edits", "").startswith(
          f"{len(_fm)} ({_cm['blocker']} blocker, {_cm['major']} major, {_cm['minor']} minor, {_cm['refuted']} refuted)")
      and sum(_cm.values()) == len(_fm), f"{_S1.get('Findings of the midpoint audit of our own edits')} vs {_cm}")
check("M2", f"\u00a76 the midpoint paragraph: {words(_ag_m)} agents (auditors, verifiers and critic counted in the saved run) "
            f"over {words(_nl_m)} lenses, and 'They returned {len(_fm)} findings: {split_phrase(_cm)}'",
      f"{words(_ag_m)} agents audited" in _pm and f"over {words(_nl_m)} lenses" in _pm
      and f"They returned {len(_fm)} findings: {split_phrase(_cm)}" in _pm, _pm[:120])
check("M3", f"every auditor finding of the saved midpoint run has exactly one verifier verdict ({len(_fm)})",
      len(_fm) == len(set(_fm)) and set(_fm) == set(_vm), f"unadjudicated {sorted(set(_fm) - set(_vm))[:4]}")
_disc = lambda para, n: n == 0 or re.search(rf"verifiers? (?:found|added|returned) {words(n)} (?:more|further)", para) is not None
check("M4", f"\u00a76 the midpoint paragraph discloses the {len(_newm)} finding(s) the verifiers raised themselves "
            f"({', '.join(x.get('id', '?') for x in _newm)}), which its count of {len(_fm)} leaves out",
      _disc(_pm, len(_newm)), f"no 'the verifiers found {words(len(_newm))} more' in the midpoint paragraph")

# ================================== F. the final audit and the verification table ==================
_ph = sorted(set(re.findall(r"\{\{[A-Z_]+\}\}", LET_RAW)))
check("F1", "the letter carries no {{...}} placeholder (section 6 'Final' and the section 9 table are filled)", not _ph, f"{_ph}")
_pf = audit_paragraph("Final")
if os.path.isfile(FIN):
    _nl_f, _ff, _vf, _newf = safe(lambda: load_audit(FIN), (0, [], {}, []))
    _ag_f = safe(lambda: audit_agents(FIN), 0)
    _cf = split_counts(_ff, _vf)
    check("F2", f"\u00a76 the 'Final' paragraph is the saved final run's: {words(_ag_f)} agents (counted in the saved run) over "
                f"{words(_nl_f)} lenses, 'They returned {len(_ff)} findings: {split_phrase(_cf)}', verifier-raised findings disclosed",
          _nl_f > 0 and f"{words(_ag_f)} agents" in _pf and f"over {words(_nl_f)} lenses" in _pf
          and f"They returned {len(_ff)} findings: {split_phrase(_cf)}" in _pf and _disc(_pf, len(_newf))
          and set(_ff) == set(_vf), _pf[:120] or "no **Final.** paragraph")
else:
    check("F2", "\u00a76 the 'Final' paragraph can be checked: the final audit is saved (r11_triage/final/final.json)", False,
          f"missing {os.path.relpath(FIN, BASE)}")
_md5_self = lambda n: md5f(os.path.join(SCR, n))
_lad = safe(lambda: json.load(io.open(LAD, encoding="utf-8")), {}) if os.path.isfile(LAD) else {}
check("F3", "the R7 and R11 ladders' LADDER-JSON lines are saved (r11_triage/ladders.json)", {"r7", "r11"} <= set(_lad),
      f"{sorted(_lad)}")
_rows_ok = []
for _nm_l, _key in (("R7", "r7"), ("R11", "r11")):
    _j = _lad.get(_key, {"tripped": -1, "rungs": 0, "misses": ["absent"], "control_green": False})
    _rows_ok.append(f"| {_nm_l} mutation ladder | {_j['tripped']} / {_j['rungs']} rungs trip the check they name; 0 missed |" in LET
                    and _j["tripped"] == _j["rungs"] > 0 and not _j.get("misses") and not _j.get("refused")
                    and not _j.get("orphans") and _j.get("control_green") and not _j.get("fixture")
                    # a partial R7 run (--fast/--only/--dry) is not the ladder; every R11 check has a rung or a reason
                    and (_j.get("partial") is False if _key == "r7" else _j.get("unrunged") == []))
check("F4", "the letter's R7 and R11 ladder rows are the saved LADDER-JSON (every rung trips, none missed or refused, "
            "control green on the real letter, no fixture; the R7 run was not partial, and every R11 check has a rung "
            "or a stated reason)", all(_rows_ok), f"{_rows_ok}")
# Fix pass (28 September 2026): each ladder now records the md5 of the verifier it exercised and (R11) of the letter
# its control ran on; the R7 ladder prints its own md5s rather than relying on one typed into the record by hand.
# An edit to either verifier, or to this letter, after the ladder ran leaves the saved '101 / 101' describing
# something that no longer exists.
_F5 = {"r7 ladder script": (_lad.get("r7", {}).get("script_md5"), _md5_self("verify_rebuttal_r7_mutations.py")),
       "r7 verifier": (_lad.get("r7", {}).get("verifier_md5"), _md5_self("verify_rebuttal_r7.py")),
       "r11 ladder script": (_lad.get("r11", {}).get("script_md5"), _md5_self("verify_rebuttal_r11_mutations.py")),
       "r11 verifier": (_lad.get("r11", {}).get("verifier_md5"), _md5_self("verify_rebuttal_r11.py")),
       "letter": (_lad.get("r11", {}).get("letter_md5"), md5f(LETTER))}
check("F5", "the saved ladders ran against the current r7 and r11 mutation scripts, the current r7 and r11 verifiers, and "
            "(R11) this letter as it now stands (md5s the ladders printed)",
      all(a == b for a, b in _F5.values()), f"stale: {[k for k, (a, b) in _F5.items() if a != b]}")
_va = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
_suite = re.findall(r'\("([A-Za-z0-9_]+\.py)"', re.search(r"^SUITE = \[(.*?)^\]", _va, re.S | re.M).group(1))
# Fix pass (28 September 2026): F6 read only the suite's SIZE, so '14 / 14 green' passed while two members were red.
# It now reads verify_all.py's run record: every other member passed in the last full run, with the script md5 it
# has now, and every file of the run's read-set (which must cover this package) is unchanged since. This verifier's
# own entry is not used: it cannot certify itself, and it is green only if every check here is.
_rec = (safe(lambda: json.load(io.open(RUNREC, encoding="utf-8")), {}) or {}) if os.path.isfile(RUNREC) else {}
_rres = _rec.get("results") or {}
_others = [x for x in _suite if x != "verify_rebuttal_r11.py"]
_red = [x for x in _others if not (_rres.get(x) or {}).get("ok")]
_moved = [x for x in _others if (_rres.get(x) or {}).get("md5") != md5f(os.path.join(SCR, x))]
_inp = _rec.get("inputs") or {}
_covers = any(f"submission package {PKG_VERSION}" in k.replace("\\", "/") for k in _inp)
_stale_in = [os.path.basename(k) for k, h in _inp.items() if sha16(k) != h]
check("F6", f"this verifier is in the suite; the letter's suite row is verify_all's size ({len(_suite)}); and the last full run "
            f"(manifest/VERIFY_LASTRUN.json) had the other {len(_others)} members green, with their current md5s, over a read-set "
            f"that covers submission package {PKG_VERSION} and is unchanged since ({len(_inp)} files)",
      "verify_rebuttal_r11.py" in _suite and f"`verify_all.py` ({len(_suite)} scripts) | {len(_suite)} / {len(_suite)} green" in LETN
      and _rec.get("suite") == _suite and not _red and not _moved and _inp and _covers and not _stale_in,
      f"suite={len(_suite)}; record {'absent' if not _rec else 'present'}; red {_red}; edited since {_moved}; "
      f"read-set covers {PKG_VERSION}: {_covers}; changed since {_stale_in[:4]} ({len(_stale_in)})")

# ================================== T. staleness: outputs post-date what makes them ================
# a missing OUTPUT is older than everything and a missing input newer than everything, so either fails by name
_mt = lambda p, missing=float("inf"): os.path.getmtime(p) if os.path.exists(p) else missing
_R = lambda n: os.path.join(RES, n)
_S = lambda n: os.path.join(SCR, n)
_lib_p = _S("lib_steiger_counts.R")
_ST = [
    (_R("steiger_lor.csv"), _S("10a_steiger.R"), [_lib_p]),
    (_R("steiger_prevalence_sweep.csv"), _S("61_steiger_prevalence_sweep.R"), [_lib_p]),
    (_R("steiger_prevalence_40x.csv"), _S("61_steiger_prevalence_sweep.R"), [_lib_p]),
    (_R("steiger_margin.csv"), _S("61b_steiger_margin.py"),
     [_R(x) for x in ("steiger_prevalence_sweep.csv", "steiger_prevalence_40x.csv", "steiger_margin_continuous.csv", "steiger_lor.csv")]),
] + [(_R(o), _S("61d_steiger_exact_r2.R"), [_lib_p, _R("steiger_lor.csv"), _R("steiger_margin.csv"), _R("sbp_strict_mr.csv")])
     for o in ("steiger_margin_exact.csv", "steiger_network_exact.csv", "steiger_network_liability.csv", "steiger_sbp_strict.csv")] + [
    (_R("koges_dm_bmi_persnp_wald.csv"), _S("29b_koges_diag.R"), []),
    (os.path.join(FIG, "suppfig_data", "fig5_source.csv"), os.path.join(FIG, "prep_fig5.py"), [_R("koges_dm_bmi_persnp_wald.csv")]),
    (os.path.join(FIG, "SupplFig6.pdf"), os.path.join(FIG, "fig5.R"), [os.path.join(FIG, "suppfig_data", "fig5_source.csv")]),
    (BUILT_XLSX, _S("build_supp_tables.py"),
     [_R(x) for x in ("steiger_lor.csv", "steiger_margin.csv", "steiger_margin_exact.csv", "steiger_network_exact.csv",
                      "steiger_network_liability.csv", "steiger_sbp_strict.csv", "steiger_prevalence_40x.csv")]),
]
for _i, (_out, _gen, _ins) in enumerate(_ST, 1):
    _names = os.path.splitext(os.path.basename(_out))[0] in (safe(lambda: io.open(_gen, encoding="utf-8").read(), "") or "")
    _stale = [os.path.basename(p) for p in [_gen] + _ins if _mt(p) > _mt(_out, float("-inf")) + 1]
    check(f"T1.{_i}", f"{os.path.basename(_out)} post-dates {os.path.basename(_gen)} (which names it) and its {len(_ins)} inputs",
          _names and not _stale, f"names={_names}; older than {_stale}")
_SHIP = [(BUILT_XLSX, "04_supplementary/Supplementary_Tables.xlsx"),
         (os.path.join(FIG, "SupplFig6.pdf"), "04_supplementary/SupplFig6.pdf"),
         (os.path.join(FIG, "suppfig_data", "fig5_source.csv"), "05_source_data/fig5_source.csv"),
         (_R("koges_dm_bmi_persnp_wald.csv"), "05_source_data/koges_dm_bmi_persnp_wald.csv")]
for _i, (_b, _s) in enumerate(_SHIP, 1):
    check(f"T2.{_i}", f"the shipped {_s} is the built one (md5)", md5f(_b) == md5f(os.path.join(PKG, *_s.split("/"))))

# ================================== Z. the package, its manifest and its archive ===================
_files = sorted(os.path.relpath(p, PKG).replace("\\", "/") for p in glob.glob(os.path.join(PKG, "**", "*"), recursive=True)
                if os.path.isfile(p))
def _zmembers(p):
    with zipfile.ZipFile(p) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def _rb(p):
    try:
        return open(p, "rb").read()
    except OSError:
        return None


_zi = safe(lambda: _zmembers(ZIP), {}) or {}
_pre = os.path.commonprefix(list(_zi)) if _zi else ""
_pre = _pre[:_pre.rfind("/") + 1]
_zd = {n[len(_pre):]: b for n, b in _zi.items()}
_zbad = [f for f in _files if _zd.get(f) is None or _zd.get(f) != _rb(os.path.join(PKG, *f.split("/")))]
check("Z1", f"the archive {os.path.basename(ZIP)} equals the folder byte for byte ({len(_files)} files, no extra member), "
            "and was written after the manifest",
      len(_zd) == len(_files) and not _zbad and set(_zd) == set(_files)
      and _mt(ZIP) >= _mt(os.path.join(PKG, "MANIFEST_checksums.txt")), f"{len(_zd)} vs {len(_files)}; differ {_zbad[:3]}")


def _manifest_ok(pkg, tag):
    man = safe(lambda: io.open(os.path.join(pkg, "MANIFEST_checksums.txt"), encoding="utf-8").read(), "") or ""
    rows = [(m.group(3), m.group(1), int(m.group(2))) for m in re.finditer(r"^([0-9a-f]{32})\s+(\d+)\s+(\S.*?)\s*$", man, flags=re.M)]
    bad = [f for f, h, n in rows if not os.path.isfile(os.path.join(pkg, f)) or os.path.getsize(os.path.join(pkg, f)) != n
           or md5f(os.path.join(pkg, f)) != h]
    listed = {f for f, _, _ in rows}
    allf = {os.path.relpath(p, pkg).replace("\\", "/") for p in glob.glob(os.path.join(pkg, "**", "*"), recursive=True)
            if os.path.isfile(p)} - {"MANIFEST_checksums.txt"}
    return f"submission package {tag}" in man and len(rows) > 90 and not bad and listed == allf, f"{len(rows)} rows; bad {bad[:3]}; unlisted {sorted(allf - listed)[:3]}"


_ok7, _d7 = _manifest_ok(PKG, PKG_VERSION)
check("Z2", f"the {PKG_VERSION} manifest matches the folder (every file listed, md5 and size)", _ok7, _d7)
_ok6, _d6 = _manifest_ok(PKG46, "v4.6")
check("Z3", "the frozen v4.6 package matches its own manifest (the pairing record is the v4.6 that was cut)", _ok6, _d6)

# ================================== A. the change register ========================================
_appm = re.search(r"^## Appendix\. Change register.*", LET, flags=re.M | re.S)
_reg, _renum_decl, _date_decl, _dup, _reg_dig = {}, {}, set(), [], {}
for _line in (_appm.group(0).split("\n") if _appm else []):
    _m = re.match(r"^- `([A-Za-z_]+\.md)`: (.*)$", _line)
    if not _m:
        continue
    _f, _body = _m.group(1), _m.group(2)
    if _f in _reg:
        _dup.append(_f)
    _reg[_f] = [(bool(a.group(1)), norm(a.group(2))) for a in re.finditer(r"(deleted:\s*)?\u00ab(.+?)\u00bb", _body)]
    _rn = re.search(r"renumbered only: (\d+)\b", _body)
    _renum_decl[_f] = int(_rn.group(1)) if _rn else 0
    if "the build date" in _body:
        _date_decl.add(_f)
    _dg = re.findall(r"\bdiff ([0-9a-f]{8})\b", _body)
    if _dg:
        _reg_dig[_f] = _dg
check("A1", f"the letter carries a change register, one line per file ({len(_reg)} files)", _appm is not None and _reg and not _dup, f"dup {_dup}")


def renum(u):
    if DROP is None:
        return u

    def f(m):
        ns = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if DROP in ns:
            return "[\x00]"
        return "[" + re.sub(r"\d+", lambda k: str(int(k.group(0)) - (1 if int(k.group(0)) > DROP else 0)), m.group(1)) + "]"
    u = re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", f, u)
    m = re.match(r"^(\d+)\. ", u)
    if m:
        n = int(m.group(1))
        u = ("\x00" if n == DROP else str(n - (1 if n > DROP else 0))) + u[len(m.group(1)):]
    return u


def _starts(ws):
    s, pos = [], 0
    for w in ws:
        s.append(pos)
        pos += len(w) + 1
    return s


def spans(a, b):
    """Changed character spans of norm(b) (replaced/inserted words) and of norm(a) (replaced/deleted words)."""
    A, B = norm(a).split(" "), norm(b).split(" ")
    sa, sb = _starts(A), _starts(B)
    ns, os_ = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op in ("replace", "insert") and j2 > j1:
            ns.append((sb[j1], sb[j2 - 1] + len(B[j2 - 1])))
        if op in ("replace", "delete") and i2 > i1:
            os_.append((sa[i1], sa[i2 - 1] + len(A[i2 - 1])))
    # 2026-10-09: an edit that changes only emphasis markers (an upright P made italic) has identical norm() words,
    # so no word span exists and no anchor could ever name it. The whole unit is then the changed span: the
    # register still has to carry an anchor that occurs inside the unit.
    if not ns and A == B and a != b:
        ns.append((0, len(norm(b))))
    return ns, os_


def hits(anchor, text, sp):
    return any(m.start() < e and s < m.end() for m in re.finditer(re.escape(anchor), text) for s, e in sp)


def ratio(a, b):
    return difflib.SequenceMatcher(None, norm(a).split(" "), norm(b).split(" "), autojunk=False).ratio()


_bd = re.search(r"dated with the day the package was assembled\s*\((\d{4}-\d{2}-\d{2})\)", _todo)
_BUILD = datetime.date.fromisoformat(_bd.group(1)) if _bd else None
_BUILD_S = f"{_BUILD:%B} {_BUILD.day}, {_BUILD.year}" if _BUILD else "<no build date>"
_DATE_RX = re.compile(r"^[A-Z][a-z]+ \d{1,2}, \d{4}$")
_unnamed, _vanished, _renum_count, _changed_files, _chg_new, _chg_old, _all_new = [], [], {}, set(), {}, {}, {}
_digest = {}
_scope = sorted(set(os.path.relpath(p, PKG).replace("\\", "/") for p in glob.glob(os.path.join(PKG, "0[124]_*", "*.md")))
                | set(os.path.relpath(p, PKG46).replace("\\", "/") for p in glob.glob(os.path.join(PKG46, "0[124]_*", "*.md"))))
for _k in _scope:
    _f = _k.split("/")[-1]
    _O, _N = md_units(MD46(_k)), md_units(MD(_k))
    _anc = _reg.get(_f, [])
    _norm_new = [norm(u) for u in _N]
    _nrm = [a for d, a in _anc if not d]
    _del = [a for d, a in _anc if d and not any(a in u for u in _norm_new)]
    # Pairing inside each changed block: (1) a renumber-only successor; (2) a clearly similar successor (word ratio
    # >= 0.5); (3) what is left pairs only with what is left in the SAME gap between those pairs, i.e. a paragraph
    # rewritten in place. A unit left over after that was deleted (v4.6) or inserted (v4.7): a v4.6 entry removed at
    # one end of a renumbered run and a new entry added at the other are a deletion and an insertion, not a rewrite.
    _pair, _used, _un_new, _un_old = {}, set(), [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, _O, _N, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        _changed_files.add(_f)
        for j in range(j1, j2):
            i = next((i for i in range(i1, i2) if i not in _used and renum(_O[i]) == _N[j]), None)
            if i is not None:
                _pair[j] = (i, "renum")
                _used.add(i)
        cand = sorted(((ratio(_O[i], _N[j]), i, j) for i in range(i1, i2) for j in range(j1, j2)
                       if i not in _used and j not in _pair), reverse=True)
        for r, i, j in cand:
            if r < 0.5:
                break
            if i in _used or j in _pair:
                continue
            _pair[j] = (i, "edit")
            _used.add(i)
        _pj = sorted((i, j) for j, (i, _) in _pair.items() if j1 <= j < j2)
        _gap_o = lambda i: sum(1 for pi, _ in _pj if pi < i)
        _gap_n = lambda j: sum(1 for _, pj in _pj if pj < j)
        cand = sorted(((ratio(_O[i], _N[j]), i, j) for i in range(i1, i2) for j in range(j1, j2)
                       if i not in _used and j not in _pair and _gap_o(i) == _gap_n(j)), reverse=True)
        for r, i, j in cand:
            if i in _used or j in _pair:
                continue
            _pair[j] = (i, "edit")
            _used.add(i)
        _un_new += [j for j in range(j1, j2) if j not in _pair]
        _un_old += [i for i in range(i1, i2) if i not in _used]
    _all_new[_f] = _norm_new
    _chg_new[_f] = [_norm_new[j] for j in _pair if _pair[j][1] == "edit"] + [_norm_new[j] for j in _un_new]
    _chg_old[_f] = [norm(renum(_O[i])) for i, kind in _pair.values() if kind == "edit"] + [norm(_O[i]) for i in _un_old]
    _renum_count[_f] = sum(1 for v in _pair.values() if v[1] == "renum")
    _removed = []                     # (removed words of an edited unit, registered by a deleted: anchor?)
    _ditems = [f"+\t{norm(_N[j])}" for j in _un_new] + [f"-\t{norm(_O[i])}" for i in _un_old]
    for j, (i, kind) in _pair.items():
        if kind == "renum":
            continue
        o, n = renum(_O[i]), _N[j]
        if _f in _date_decl and _DATE_RX.match(norm(o)) and _DATE_RX.match(norm(n)) and norm(n) == _BUILD_S:
            continue
        _ditems.append(f"E\t{norm(o)}\t{norm(n)}")
        ns, os_ = spans(o, n)
        _dhit = any(hits(d, norm(o), os_) for d in _del)
        _removed += [(norm(o)[s:e], _dhit) for s, e in os_]
        if not (any(hits(a, norm(n), ns) for a in _nrm) or _dhit):
            _unnamed.append(f"{_f}: {n[:70]}")
    # Moved text: an inserted unit that is VERBATIM the words removed from another unit of the same file, where that
    # removal is registered by a deleted: anchor (Table 1: the v4.6 title-plus-legend paragraph lost its legend,
    # which now stands below the table). Changed moved text is not verbatim and needs an anchor of its own.
    _moved = {j for j in _un_new if any(txt == _norm_new[j] and ok for txt, ok in _removed)}
    for j in _un_new:
        if j in _moved or any(a in _norm_new[j] for a in _nrm):
            continue
        _unnamed.append(f"{_f} (new): {_N[j][:70]}")
    for i in _un_old:
        if not any(d in norm(_O[i]) for d in _del):
            _vanished.append(f"{_f}: {_O[i][:70]}")
    if _ditems:
        _digest[_f] = hashlib.md5("\n".join(sorted(_ditems)).encode("utf-8")).hexdigest()[:8]
check("A2", "every changed manuscript paragraph, table row and list line (v4.6 -> v4.7) carries a register anchor inside its "
            "changed words, is renumber-only, is the build date, or is one half of a registered split",
      _reg and not _unnamed, f"{len(_unnamed)}: {_unnamed[:6]}")
check("A3", "every v4.6 paragraph, row or line with no v4.7 successor is named by a 'deleted:' anchor that occurs in it and in no v4.7 unit",
      not _vanished, f"{len(_vanished)}: {_vanished[:6]}")
_rn_bad = {f: (_renum_decl.get(f, 0), n) for f, n in _renum_count.items() if n != _renum_decl.get(f, 0)}
_rn_bad.update({f: (n, _renum_count.get(f, 0)) for f, n in _renum_decl.items() if n != _renum_count.get(f, 0)})
check("A4", "each 'renumbered only: N' is the mechanical count of that file's renumber-only units, and no file has undeclared ones",
      not _rn_bad, f"(declared, found): {_rn_bad}")
_anc_bad = []
for _f, _anc in _reg.items():
    for _d, _a in _anc:
        if _d:
            if not any(_a in u for u in _chg_old.get(_f, [])) or any(_a in u for u in _all_new.get(_f, [])):
                _anc_bad.append(f"{_f}: deleted: {_a[:40]}")
        elif not any(_a in u for u in _chg_new.get(_f, [])):
            _anc_bad.append(f"{_f}: {_a[:40]}")
check("A5", "every anchor exists where it claims: a plain anchor in a changed v4.7 unit of its file, a 'deleted:' anchor in a changed or "
            "removed v4.6 unit and in no v4.7 unit", not _anc_bad, f"{len(_anc_bad)}: {_anc_bad[:5]}")
check("A6", "the register names exactly the files that changed",
      set(_reg) == _changed_files, f"named, unchanged: {sorted(set(_reg) - _changed_files)}; changed, unnamed: {sorted(_changed_files - set(_reg))}")
_cl_date = next((norm(u) for u in md_units(MD("02_cover_declarations/COVER_LETTER.md")) if _DATE_RX.match(norm(u))), "")
check("A7", f"the cover letter's date is the build date AUTHOR_TODO records ({_BUILD_S}), and the register calls it that",
      _BUILD is not None and _cl_date == _BUILD_S and "COVER_LETTER.md" in _date_decl, f"{_cl_date!r}")
# Fix pass (28 September 2026): A2 asks for one anchor per changed unit, so any further edit inside an anchored
# paragraph ('strong' -> 'decisive', '-0.098' -> '-0.099') passed; 63 of 65 edited units carried changed words no
# anchor touched. Anchoring every changed span would turn the register into the diff, so each file's line instead
# pins its diff: 'diff <8 hex>', the md5 of that file's edited, inserted and deleted units (v4.6 -> v4.7; renumber-
# only units and the stamped build date excluded, as A4 and A7 check those). Any edit after the register was
# written changes the digest.
_dg_bad = {f: (_reg_dig.get(f), d) for f, d in _digest.items() if _reg_dig.get(f) != [d]}
_dg_bad.update({f: (v, None) for f, v in _reg_dig.items() if f not in _digest})
check("A8", f"each changed file's register line pins its v4.6 -> v4.7 diff ('diff <digest>'; {len(_digest)} files), so no edit "
            "made after the register was written, anchored paragraph or not, passes", _reg and not _dg_bad,
      f"(register, current) {_dg_bad}")
print("REGISTER-DIGESTS: " + json.dumps(_digest, sort_keys=True))

# ================================== P. section 8's process claims =================================
_s8 = section(8)
_rp_blk = _s8.split("**Checks that could not see what they claimed to**")[0]
_rp = sorted({m for l in re.findall(r"^\s+- (r[\d, and]+b?\b.*?):", _rp_blk, flags=re.M) for m in re.findall(r"\br(\d+b?)\b", l)},
             key=lambda x: (len(x), x))
_DATED = re.compile(r"28 September 2026|\bround[ -]11\b", re.I)
_rp_script = [r for r in _rp if not (os.path.isfile(os.path.join(SCR, f"verify_rebuttal_r{r}.py")) and
                                     re.search(r"#[^\n]*(?:" + _DATED.pattern + ")", io.open(os.path.join(SCR, f"verify_rebuttal_r{r}.py"),
                                                                                           encoding="utf-8").read(), re.I))]
check("P1", f"\u00a78: every verifier the letter says was re-pointed ({', '.join('r' + r for r in _rp)}) carries a dated round-11 comment",
      len(_rp) >= 3 and not _rp_script, f"no dated comment: {_rp_script}")
_rp_letter = [r for r in _rp if not (os.path.isfile(os.path.join(BASE, f"RESPONSE_TO_INTERNAL_REVIEW_R{r}.md")) and
                                     _DATED.search(io.open(os.path.join(BASE, f"RESPONSE_TO_INTERNAL_REVIEW_R{r}.md"), encoding="utf-8").read()))]
check("P2", f"\u00a78 'older letters carry dated notes': the letters of those rounds each carry a dated round-11 note (checked for "
            f"these {len(_rp)} letters only)", len(_rp) >= 3 and not _rp_letter, f"no dated note: {_rp_letter}")
_gid = re.search(r"\*\*Gate (F\d+)\*\* now requires", _s8)
_gp = io.open(os.path.join(SCR, "gate_package.py"), encoding="utf-8").read()
_gblk = _gp.split(f"# {_gid.group(1)}.", 1)[1][:2500] if _gid and f"# {_gid.group(1)}." in _gp else ""
check("P3", f"\u00a78: the gate the letter names ({_gid.group(1) if _gid else '?'}) exists in gate_package.py, reads manifest/DEPOSIT.json and "
            "carries its 2026-09-28 extension requiring 'release <cited_version>' (its behaviour is gate_package.py's, which F6 "
            "requires green)",
      _gblk and "DEPOSIT.json" in _gblk and "2026-09-28" in _gblk and "cited_version" in _gblk, f"{_gid and _gid.group(1)}")

# ================================== S10. the blockers the letter calls closed ======================
_b2 = all(c in OK for c in ("B2a", "B2b", "B2c", "B2d", "B2e", "B2f", "B2g", "B2h", "B2i", "B2j", "B2l", "B2m"))
_b3 = all(c in OK for c in ("B3a", "B3b", "B3c", "B3d", "B3f"))
_closed = int(_b2) + int(_b3)
check("S10", f"\u00a71 'Blockers closed in the package' is the number whose checks are green ({_closed} of 3; the release is open)",
      _S1.get("Blockers closed in the package", "").startswith(f"{_closed} of 3") and "B1d" in OK and _cit not in _released,
      f"{_S1.get('Blockers closed in the package')}")
# LAST check: the saved R11 ladder's control printed exactly as many checks as this run does (this one included)
_n_live = len(_IDS) + 1
check("F7", f"the saved R11 ladder's control printed as many checks as this run ({_n_live})",
      _lad.get("r11", {}).get("checks_printed") == _n_live, f"saved {_lad.get('r11', {}).get('checks_printed')}")

print(f"\nRESULT: {len(OK)} verified, {len(BAD)} FAILED")
if BAD:
    print("FAILED CHECKS:")
    for b in BAD:
        print("  -", b)
print("\nNOT MACHINE-CHECKED HERE (stated so that silence is not read as verification):")
print("  - Microsoft Word page counts and Word's own abstract count: verify_rebuttal_r7.py measures them in Word")
print("  - PNG rasters are not OCR'd for the Taiwan Biobank scan; their PDF twins are read")
print("  - the release itself: `python scripts/verify_repo.py --release` after the author publishes it")
print("  - editorial judgements: that an adaptation's wording is the better one, that the midpoint's majors 'reduced to")
print("    six problems', that section 7's underselling proposals were rightly declined")
print("  - the R7 and R11 ladders are run standalone; F3-F5 and F7 check the letter against their saved LADDER-JSON")
print("  - \u00a73 item 41 (identifiers checked against DataCite, the reference list re-resolved against PubMed): no saved")
print("    refcheck or DataCite output is read here")
print("  - \u00a72 'the deposit is rebuilt from the v4.7 tree and staged' and \u00a76 'one page in Word' are checked by")
print("    verify_repo.py (staleness) and verify_rebuttal_r7.py (Word page counts); F6 requires both green in the last")
print("    full suite run, over unchanged inputs; they are not re-derived here")
print("  - \u00a78 'older letters carry dated notes wherever a quotation or status they give was superseded': P2 checks only")
print("    that the letters of the rounds \u00a78 names carry a dated note, not that every superseded passage has one")
sys.exit(1 if BAD else 0)
