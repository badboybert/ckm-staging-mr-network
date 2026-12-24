# -*- coding: utf-8 -*-
"""Assemble the CKM Paper 4 manuscript for eBioMedicine as one .docx from the section files in figures/ (P3a, 2026-12-23).

The CD (Cardiovascular Diabetology) builder this replaces is in independent_build/_pre_p3/independent_build/scripts/. Output is
a NEW file, manuscript/CKM_Paper4_eBioMedicine_manuscript.docx, so the v4.11 source docx (CKM_Paper4_manuscript.docx) is never
overwritten (audit M1).

Order (EBIOM_AUTHOR_RULES_2026-04.md, "Section order (p6)"): Title page, Abstract, Keywords (4-6), Research in context,
Introduction, Methods (ending with Ethics, Statistics, Role of the funding source), Results, Discussion, Contributors,
Declaration of interests, Acknowledgements, Data sharing statement, AI declaration (rule 8: "in a separate AI declaration
statement at the end of their manuscript"), References, Figure legends; then Tables (rule 2: editable Word format; the order
rule does not place them, so they follow the legends).

House style at build (lib_house_style, ONE implementation): midline decimals and the p-value rule in body text, tables and
legends, never in the reference list, URLs, DOIs, versions or file names; citations -> Vancouver numbers (lib_vancouver) ->
superscript runs after punctuation, ranges with an en dash, AFTER the decimal transform (audit M3). The transform log is
written to manuscript/HOUSE_STYLE_LOG.tsv; the gates invert the docx through it (audit M4).
Author/creator metadata = Bertrand Chin-Ming Tan (global rule 8)."""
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

import csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_vancouver as VAN
import lib_docx
import lib_house_style as HS
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

FIG = VAN.FIG
OUT = os.environ.get("CKM_EBIOM_OUT") or os.path.join(P4_BASE, "manuscript")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCX_NAME = "CKM_Paper4_eBioMedicine_manuscript.docx"
os.makedirs(OUT, exist_ok=True)
LOG = []

# p values printed with fewer or more than two significant figures, re-derived from the canonical result file (audit M5).
# (section, the printed context, file, row filter, column). The printed value must round to the canonical one.
P_REDERIVE = [("DISCUSSION.md", "between-subtype *P* = 0.008", os.path.join(BASE, "results", "hf_subtype_heterogeneity.csv"),
               {"exposure": "T2D"}, "p_rho_0.00")]


def strip_comment(t):
    return re.sub(r"<!--.*?-->", "", t, flags=re.S).strip()


MASTER, REF_ORDER, AMAP = VAN.numbering()


def _two_sf(x):
    s = f"{x:.2g}"
    if "e" in s:
        raise AssertionError(f"{x}: below the fixed-point range; not formatted here")
    assert len(s.replace(".", "").lstrip("0")) == 2, s
    return s


def rederive_p(name, t):
    for sec, ctx, path, filt, col in P_REDERIVE:
        if sec != name:
            continue
        rx = re.compile(r"\s".join(re.escape(w) for w in ctx.split(" ")))       # the source carries no-break spaces inside P tokens
        hits = rx.findall(t)
        assert len(hits) == 1, f"{sec}: p-value context {ctx!r} occurs {len(hits)} times"
        ctx = hits[0]
        rows = [r for r in csv.DictReader(open(path, encoding="utf-8")) if all(r[k] == v for k, v in filt.items())]
        assert len(rows) == 1, (path, filt)
        val = float(rows[0][col])
        printed = re.search(r"([0-9.]+)$", ctx).group(1)
        assert round(val, len(printed.split('.')[1])) == float(printed), (ctx, val)   # the printed value is the canonical one, rounded
        new = _two_sf(val)
        LOG.append((sec, printed, new, "p-rederived", f"{os.path.basename(path)} {filt} {col} = {val!r}"))
        t = t.replace(ctx, ctx[: -len(printed)] + new)
    return t


def read(name, convert=True):
    """A section: comments stripped, author-date -> Vancouver numbers (REWRITE sections), p re-derivation, house style."""
    t = strip_comment(open(os.path.join(FIG, name), encoding="utf-8").read())
    if convert and name in VAN.REWRITE:
        src = t
        t = VAN.to_vancouver(t, AMAP, MASTER)
        left = VAN.unconverted(t, MASTER, AMAP)
        assert not left, f"{name}: citations left unconverted -> {left[:5]}"
        bd = VAN.bracket_delta(src, t)
        assert bd["("] == bd[")"] and bd["["] == bd["]"], f"{name}: rewrite unbalanced brackets {bd}"
    return style(rederive_p(name, t), name)


def style(t, where):
    t, log = HS.house_style(t, where)
    LOG.extend(log)
    t, _n = HS.cite_markers(t)
    return t


# --- inline **bold** / *italic* / ^sup^ / ⟦citation⟧ -> runs
INLINE = re.compile(r"\*\*(.+?)\*\*|\*(.+?)\*|\^([^\^\n]+)\^|" + HS.SUP_OPEN + r"([^" + HS.SUP_CLOSE + r"]+)" + HS.SUP_CLOSE)


def add_inline(p, text):
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            p.add_run(text[pos:m.start()])
        if m.group(1) is not None:
            p.add_run(m.group(1)).bold = True
        elif m.group(2) is not None:
            p.add_run(m.group(2)).italic = True
        elif m.group(3) is not None:
            p.add_run(m.group(3)).font.superscript = True
        else:
            p.add_run(m.group(4)).font.superscript = True
        pos = m.end()
    if pos < len(text):
        p.add_run(text[pos:])


def blocks(md):
    """Markdown blocks: consecutive non-blank lines form ONE paragraph (markdown semantics; several sources are hard-wrapped)."""
    out, cur = [], []
    for line in md.split("\n"):
        s = line.rstrip()
        if not s:
            if cur:
                out.append(("p", " ".join(cur))); cur = []
            continue
        if s.startswith("#") or lib_docx.is_table_row(s):
            if cur:
                out.append(("p", " ".join(cur))); cur = []
            out.append(("t" if lib_docx.is_table_row(s) else "h", s))
            continue
        cur.append(s.strip())
    if cur:
        out.append(("p", " ".join(cur)))
    return out


def add_body(doc, md, h1_title=None, skip_h1=False):
    bl = blocks(md)
    i = 0
    while i < len(bl):
        kind, s = bl[i]
        if kind == "t":
            rows = []
            while i < len(bl) and bl[i][0] == "t":
                rows.append(bl[i][1]); i += 1
            lib_docx.render_md_table(doc, rows, add_inline)
            continue
        if kind == "h":
            lvl = len(s) - len(s.lstrip("#"))
            txt = s.lstrip("#").strip()
            if lvl == 1:
                if not skip_h1:
                    doc.add_heading(h1_title or txt, level=1)
            else:
                doc.add_heading(txt, level=2)
        elif re.fullmatch(r"_.+_", s):
            pass                                              # whole-line italic meta note
        else:
            _p = doc.add_paragraph()
            add_inline(_p, s)
            if re.fullmatch(r"\*\*(?:Figure|Table) \d+ \|.+\*\*", s.strip()):
                _p.paragraph_format.keep_with_next = True   # a legend title never sits alone at a page foot (P3b, VERIFY_END m4)
        i += 1


doc = Document()
from docx.shared import Mm
doc.sections[0].page_width, doc.sections[0].page_height = Mm(210), Mm(297)   # A4: the Discussion limit is in A4 pages
st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(11)
st.paragraph_format.space_after = Pt(8)
st.paragraph_format.line_spacing = 2.0   # double spacing (no eBioMedicine rule found; the Discussion page count is measured at this spacing)

# ================= TITLE PAGE =================
_front_src = open(os.path.join(FIG, "FRONT_MATTER.md"), encoding="utf-8").read()
_mt = re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", _front_src, flags=re.S)
assert _mt, "could not read the canonical title from FRONT_MATTER.md"
title = " ".join(_mt.group(1).split())
h = doc.add_paragraph(); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = h.add_run(title); r.bold = True; r.font.size = Pt(15)
doc.add_paragraph()
_ma = re.search(r"##\s*Authors\s*\n(.+?)\n\s*\n", _front_src, flags=re.S)
assert _ma, "could not read the author list from FRONT_MATTER.md"
authors = doc.add_paragraph(); authors.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_inline(authors, " ".join(_ma.group(1).split()))
_mn = re.search(r"^##\s*Authors\s*\n(.*?)(?=^##\s|\Z)", _front_src, flags=re.S | re.M)
for _line in [" ".join(x.split()) for x in re.split(r"\n\s*\n", _mn.group(1).strip())[1:] if x.strip()]:
    _p = doc.add_paragraph(); _p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_inline(_p, _line)
    for _r in _p.runs:
        _r.font.size = Pt(9)
_maf = re.search(r"##\s*Affiliations\s*\n(.+?)\n##", _front_src, flags=re.S)
assert _maf, "could not read the affiliations from FRONT_MATTER.md"
for _line in [x.strip() for x in _maf.group(1).split("\n") if x.strip()]:
    _p = doc.add_paragraph(); _p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _p.add_run(_line).font.size = Pt(9)
_mcs = list(re.finditer(r"Corresponding author: \*\*(.+?)\*\*\n(.*?)(?:\n\s*\n|\n##)", _front_src, flags=re.S))
assert _mcs, "could not read the corresponding-author block from FRONT_MATTER.md"
for _mc in _mcs:
    _clines = [" ".join(x.split()) for x in _mc.group(2).split("\n") if x.strip()]
    _cblock = " ".join(x if (_k == len(_clines) - 1 or x[-1] in ".,;:") else x + "." for _k, x in enumerate(_clines))
    assert re.search(r"Email:\s*(\S+)", _cblock), "the corresponding-author block carries no email address"
    corr = doc.add_paragraph()
    corr.add_run("Corresponding author: ").bold = True
    corr.add_run(f"{_mc.group(1)}. {_cblock}")

# ================= ABSTRACT (audit M2: exactly five headed paragraphs, asserted) + Keywords (one source) =================
doc.add_heading("Abstract", level=1)
abs_txt = read("ABSTRACT.md")
ABS_HEADS = ["Background", "Methods", "Findings", "Interpretation", "Funding"]
paras = [b for k, b in blocks(abs_txt) if k == "p"]
got = [re.match(r"\*\*(\w+)\*\*", p).group(1) for p in paras if re.match(r"\*\*(\w+)\*\*", p)]
assert got == ABS_HEADS + ["Keywords"], f"abstract headings {got}"
for p_ in paras[:5]:
    body = p_.split("**", 2)[2].strip()
    assert body, f"empty abstract paragraph {p_[:30]}"
    p = doc.add_paragraph(); add_inline(p, p_)
kw = paras[5].split("**", 2)[2].strip()
KEYWORDS = [k.strip() for k in kw.split(";") if k.strip()]
assert 4 <= len(KEYWORDS) <= 6, KEYWORDS
_kw = doc.add_paragraph(); _kw.add_run("Keywords: ").bold = True; _kw.add_run("; ".join(KEYWORDS))

# ================= RESEARCH IN CONTEXT (three bold-headed paragraphs; no references) =================
add_body(doc, read("RESEARCH_IN_CONTEXT.md", convert=False))

# ================= BODY =================
add_body(doc, read("INTRODUCTION.md"))
add_body(doc, read("METHODS.md"))
add_body(doc, read("RESULTS.md"))
add_body(doc, read("DISCUSSION.md"))

# ================= BACK MATTER (FRONT_MATTER after '# Declarations': ## headings -> Heading 1) =================
_dec = VAN.convert_declarations(VAN.declarations_text(strip_comment(_front_src)), AMAP, MASTER)
_dec = style(_dec, "FRONT_MATTER.md")
BACK = []
for kind, s in blocks(_dec):
    if kind == "h":
        BACK.append(s.lstrip("#").strip()); doc.add_heading(s.lstrip("#").strip(), level=1)
    elif kind == "p":
        add_inline(doc.add_paragraph(), s)
assert BACK == ["Contributors", "Declaration of interests", "Acknowledgements", "Data sharing statement", "AI declaration"], BACK

# ================= REFERENCES (Vancouver, by first appearance; no house-style transform) =================
doc.add_heading("References", level=1)
for cite in VAN.reference_list(MASTER, REF_ORDER):
    p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(4)
    add_inline(p, cite)

# ================= FIGURE LEGENDS =================
add_body(doc, read("FIGURE_LEGENDS.md"), h1_title="Figure legends")

# ================= TABLES =================
TABLE1_COLUMN_SHARES = (0.07, 0.22, 0.33, 0.38)   # round 2: rebalanced to the landscape text (column 1 holds labels of <= 17 characters)


def _fit_columns(tbl, document, shares):
    from docx.oxml.ns import qn
    assert len(shares) == len(tbl.columns) and abs(sum(shares) - 1.0) < 1e-9
    sec = document.sections[-1]   # the landscape Tables section
    total = sec.page_width - sec.left_margin - sec.right_margin
    twips = [round(total * f / 635) for f in shares]
    tbl.autofit = False
    for gc, w in zip(tbl._tbl.tblGrid.findall(qn("w:gridCol")), twips):
        gc.set(qn("w:w"), str(w))
    for row in tbl.rows:
        for cell, w in zip(row.cells, twips):
            cell.width = w * 635
    tblW = tbl._tbl.tblPr.find(qn("w:tblW"))
    if tblW is not None:
        tblW.set(qn("w:type"), "dxa"); tblW.set(qn("w:w"), str(sum(twips)))


# Round 2 (author decision 2026-12-23): line/page numbering is set on the body section BEFORE the Tables section is added, so the
# new section's sectPr (a copy, python-docx add_section) carries both. Table 1 then sits on its own A4 LANDSCAPE page at 8 pt.
# ================= line + page numbering =================
from docx.oxml.ns import qn as _qn
from docx.oxml import OxmlElement as _El
_sect = doc.sections[0]
_ln = _El("w:lnNumType"); _ln.set(_qn("w:countBy"), "1"); _ln.set(_qn("w:restart"), "continuous")
_after = [e for e in (_sect._sectPr.find(_qn(t)) for t in ("w:pgNumType", "w:cols", "w:formProt", "w:vAlign", "w:noEndnote",
          "w:titlePg", "w:textDirection", "w:bidi", "w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange")) if e is not None]
(_after[0].addprevious(_ln) if _after else _sect._sectPr.append(_ln))
lib_docx.add_page_number_footer(_sect)

from docx.enum.section import WD_SECTION, WD_ORIENT
_ts = doc.add_section(WD_SECTION.NEW_PAGE)
_ts.orientation = WD_ORIENT.LANDSCAPE
_ts.page_width, _ts.page_height = Mm(297), Mm(210)
_ts.left_margin = _ts.right_margin = Mm(12); _ts.top_margin = _ts.bottom_margin = Mm(10)   # one landscape page for Table 1 and its notes at 8 pt
assert _ts._sectPr.find(_qn("w:lnNumType")) is not None, "Tables section lost line numbering"
TABLE_PT = Pt(8)
TABLE_LEAD = Pt(9.2)   # exact leading for 8 pt text (single spacing would be ~12 pt in Word)
_th = doc.add_heading("Tables", level=1)
_th.paragraph_format.space_before = Pt(0); _th.paragraph_format.space_after = Pt(4)   # room for Table 1 and its notes on one page
_bl = blocks(read("TABLES.md"))
_i = 0
while _i < len(_bl):
    kind, s = _bl[_i]
    if kind == "h":
        _i += 1; continue
    if kind == "t":
        rows = []
        while _i < len(_bl) and _bl[_i][0] == "t":
            rows.append(_bl[_i][1]); _i += 1
        _t = lib_docx.render_md_table(doc, rows, add_inline)
        _fit_columns(_t, doc, TABLE1_COLUMN_SHARES)
        for _row in _t.rows:
            for _cell in _row.cells:
                for _cp in _cell.paragraphs:
                    _cp.paragraph_format.line_spacing = TABLE_LEAD
                    _cp.paragraph_format.space_after = Pt(0)
                    for _rn in _cp.runs:
                        _rn.font.size = TABLE_PT
        continue
    _p = doc.add_paragraph(); add_inline(_p, s); _p.paragraph_format.line_spacing = TABLE_LEAD; _p.paragraph_format.space_after = Pt(2)
    for _rn in _p.runs:
        _rn.font.size = TABLE_PT
    if _i + 1 < len(_bl) and _bl[_i + 1][0] == "t":
        _p.paragraph_format.keep_with_next = True
    _i += 1

cp = doc.core_properties
cp.author = cp.last_modified_by = "Bertrand Chin-Ming Tan"
cp.title = title; cp.comments = ""; cp.subject = ""; cp.keywords = "; ".join(KEYWORDS)
import datetime as _dt
cp.created = cp.modified = _dt.datetime.now(_dt.timezone.utc)
path = os.path.join(OUT, DOCX_NAME)
doc.save(path)
lib_docx.scrub_generator_props(path)
with open(os.path.join(OUT, "HOUSE_STYLE_LOG.tsv"), "w", encoding="utf-8", newline="") as fh:
    fh.write("where\told\tnew\tclass\tcontext\n")
    for row in LOG:
        fh.write("\t".join(re.sub(r"[\t\r\n]+", " ", str(x)) for x in row) + "\n")
print(f"wrote {path}")
print(f"references rendered: {len(REF_ORDER)}; house-style log entries: {len(LOG)} "
      f"({sum(1 for x in LOG if x[3] == 'decimal')} decimal, {sum(1 for x in LOG if x[3].startswith('p-'))} p)")
