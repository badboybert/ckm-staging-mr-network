# -*- coding: utf-8 -*-
"""Build the eBioMedicine supplementary appendix: ONE PDF (P3b, 2026-12-23).

eBioMedicine Information for Authors (April 2026), p11: "All material should be submitted as one PDF (with a table of
contents and numbered pages)"; text 10 pt Times New Roman, tables 8 pt, headings bold; references numbered in order of
mention in the appendix and separately from the main paper.

Parts, in order: title page, table of contents, Supplementary Methods, Supplementary Results, Supplementary Figures
(the figure PDFs placed as VECTORS with PyMuPDF show_pdf_page; never rasterised), Supplementary Tables (every sheet of the
workbook, cell values read from the workbook and formatted by each cell's own number format; 8 pt; wide sheets on A4
landscape; sheets too wide for landscape split into column groups that repeat the sheet's key identifying columns; the header row repeated on
every continuation page), Supplementary References (renumbered by first mention: Methods, Results, Figures, Tables).

Every table cell is drawn as its own rectangle, so a reader can recover the grid from the PDF itself
(gate_package_ebiom GP-5 does, with PyMuPDF, and compares every cell with the workbook).

Decimals take the midline point with the manuscript's exemption classes (lib_house_style, imported; author decision
2026-12-23). Author/creator: Bertrand Chin-Ming Tan (rule 8).

Importable without side effects (the gate imports the display maps); run as a script to build.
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

import os, re, io, sys, json, hashlib
from decimal import Decimal, ROUND_HALF_UP

BASE = P4_BASE
FIG = os.path.join(BASE, "figures")
MAN = os.path.join(BASE, "manuscript")
sys.path.insert(0, os.path.join(BASE, "scripts"))
OUT = os.path.join(MAN, "CKM_Paper4_eBioMedicine_appendix.pdf")
LOG = os.path.join(MAN, "APPENDIX_BUILD_LOG.json")
AUTHOR = "Bertrand Chin-Ming Tan"
FONTDIR = "C:/Windows/Fonts"
M = 56.0          # page margin, pt
FOOT = 26.0       # space kept for the page number
TXT_PT, TAB_PT, LEAD = 10.0, 8.0, 9.4
PAD, PADV = 2.2, 1.6
N_FIGS = 10

# Reader-facing internal labels in S26 (lead, P3b start notes): replaced at build, each must fire at least once.
DISPLAY_MAP = ()   # the S26 "prespec"/"F18" labels and the S24 "DEVIATIONS I3" pointer are relabelled in the workbook itself
                   # (build_supp_tables_mech.H_RELABEL, P3b), so the appendix prints the workbook's text unchanged
# Midline decimals (author decision 2026-12-23): the manuscript's own implementation and exemption classes, imported, not copied.
import lib_house_style as HS


def styled(text):
    return HS.house_style(text)[0]


# Split wide tables repeat these key identifying columns (by header text) on every column group (author decision 2026-12-23).
KEY_COLS = {"S5_staging_ledger": ("Transition",),
            "S12_UKBfree_sensitivity": ("Exposure", "Outcome", "Outcome GWAS"),
            "S24_pathway_shares": ("Ancestry", "Model variant", "Mediator"),
            "S25_LV_remodelling_gate": ("Trait", "Role", "Clump rule"),
            "S26_robustness_checks": ("Arm", "Ancestry", "Path", "Method")}


def col_runs(cols):
    """1-based column list -> '1–3, 17–32' (consecutive runs; a run of two is written '1, 2')."""
    out, i = [], 0
    while i < len(cols):
        j = i
        while j + 1 < len(cols) and cols[j + 1] == cols[j] + 1:
            j += 1
        out.append(f"{cols[i]}–{cols[j]}" if j - i >= 2 else ", ".join(str(c) for c in cols[i:j + 1]))
        i = j + 1
    return ", ".join(out)


# Author-date citations in table notes -> the appendix's own numbered list (audit S5). Key -> reference source.
TABLE_CITES = (
    ("S3_MVMR_cascade", "Sanderson et al. 2019", ("MASTER", "Sanderson 2019")),
    ("S24_pathway_shares", "Sanderson et al. 2021", ("SUPPL", 14)),
    ("S25_LV_remodelling_gate", "Pirruccello et al. 2020", ("SUPPL", 15)),
)


# IR1 A1 (2026-12-24; review P1): sheets that hold more than one sub-table. Each listed row is the header row of its own sub-table
# (it follows a merged span row); it is drawn as a header and repeated on the pages its rows continue onto. Declared, not guessed;
# gate GP-17 re-derives the sub-tables from the workbook with its own rule and checks every continued page.
SUBHEADERS = {"S3_MVMR_cascade": (17, 32, 56, 65, 78), "S3b_MVMR_robust": (17,), "S7b_EAS_meta": (39, 44), "S8_triangulation": (9, 18),
              "S12_UKBfree_sensitivity": (86,), "S13b_kidney_crossancestry": (13,), "S17_HF_subtypes": (21,), "S18_WHRadjBMI": (8,),
              "S23_EAS_conditional_HF": (179,), "S24_pathway_shares": (79, 105)}


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def rd(p):
    return open(p, encoding="utf-8").read()


def clean_md(t):
    """Same rule as build_submission_v1.clean_md: HTML comments and whole-line italic meta notes are not shipped."""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))
    return re.sub(r"\n{3,}", "\n\n", t).strip() + "\n"


def title_a():
    m = re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", rd(os.path.join(FIG, "FRONT_MATTER.md")), flags=re.S)
    assert m, "no title in FRONT_MATTER.md"
    return " ".join(m.group(1).split())


def author_names():
    m = re.search(r"##\s*Authors\s*\n(.+?)\n", rd(os.path.join(FIG, "FRONT_MATTER.md")))
    assert m, "no author line in FRONT_MATTER.md"
    s = re.sub(r"\^[^^]*\^", "", m.group(1))
    names = [x.strip() for x in s.split(",") if x.strip()]
    assert len(names) >= 2, names
    return names


def fmt_cell(v, nf):
    """A cell as Excel displays it under its number format (half away from zero). Unknown formats refuse."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if nf == "General":
        if float(v) == int(v) and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}"
    m = re.fullmatch(r"0(?:\.(0+))?", nf)
    if m:
        dp = len(m.group(1) or "")
        return str(Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_UP))
    if nf == "0.00E+00":
        if v == 0:
            return "0.00E+00"
        d = Decimal(repr(float(v)))
        e = d.adjusted()
        mm = d.scaleb(-e).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(mm) >= 10:
            e += 1
            mm = d.scaleb(-e).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{mm}E{'+' if e >= 0 else '-'}{abs(e):02d}"
    raise ValueError(f"number format {nf!r} not handled")


def sheet_label(ws):
    """The table's number as the workbook's Contents sheet gives it (so S7_EAS_TPMI is 'S7 (cont.)', not a second 'S7';
    VERIFY_END m11), cross-checked against the sheet's own A1 number."""
    a1 = str(ws.cell(1, 1).value or "")
    if ws.title == "Contents":
        return "Index of Supplementary Tables"
    m = re.match(r"Table (S\d+[a-z]?)\b", a1)
    assert m, f"{ws.title}: A1 does not start 'Table S<n>': {a1[:60]!r}"
    wb = ws.parent
    labs = [str(r[0]).strip() for r in wb["Contents"].iter_rows(values_only=True) if r[0] and re.fullmatch(r"S\d+[a-z]?(?: \(cont\.\))?", str(r[0]).strip())]
    data = [s.title for s in wb.worksheets if s.title != "Contents"]
    assert len(labs) == len(data), f"Contents lists {len(labs)} tables for {len(data)} sheets"
    lab = labs[data.index(ws.title)]
    assert lab.split(" ")[0] == m.group(1), f"{ws.title}: Contents says {lab!r}, A1 says {m.group(1)!r}"
    return f"Supplementary Table {lab}"


def sheet_rows(ws):
    """[(kind, [cell strings])], kind in title/header/data/span. Empty rows dropped. Merged ranges must be whole rows."""
    ncol = ws.max_column
    full = {}
    for mr in ws.merged_cells.ranges:
        assert mr.min_row == mr.max_row and mr.min_col == 1 and mr.max_col == ncol, f"{ws.title}: merged range {mr} is not a whole row"
        full[mr.min_row] = True
    assert 1 in full, f"{ws.title}: row 1 is not a merged title row"
    out = []
    for r in range(1, ws.max_row + 1):
        if r in full:
            t = fmt_cell(ws.cell(r, 1).value, ws.cell(r, 1).number_format)
            for c in range(2, ncol + 1):
                assert ws.cell(r, c).value is None, f"{ws.title}!{ws.cell(r, c).coordinate} holds a value under a merged row"
            if t.strip():
                out.append(("title" if r == 1 else "span", [t]))
            continue
        vals = [fmt_cell(ws.cell(r, c).value, ws.cell(r, c).number_format) for c in range(1, ncol + 1)]
        if not any(v.strip() for v in vals):
            continue
        sub = r in SUBHEADERS.get(ws.title, ())
        if sub:
            assert (r - 1) in full and sum(bool(v.strip()) for v in vals) >= 3, f"{ws.title}: declared sub-header row {r} does not follow a span row"
        out.append(("header" if r == 2 or sub else "data", vals))
    assert out[1][0] == "header", f"{ws.title}: row 2 is not a header row"
    assert sum(k == "header" for k, _ in out) == 1 + len(SUBHEADERS.get(ws.title, ())), f"{ws.title}: declared sub-headers not all found"
    return out


def apply_display(sheet, s, cite_num):
    """The reader-facing form of a cell: DISPLAY_MAP, then author-date table citations -> [Sn]. Returns (text, hits)."""
    hits = []
    for sh, a, b in DISPLAY_MAP:
        if sh == sheet and a in s:
            hits.append(("map", a, s.count(a)))
            s = s.replace(a, b)
    for sh, key, _src in TABLE_CITES:
        if sh == sheet and key in s:
            hits.append(("cite", key, s.count(key)))
            au = key.rsplit(" ", 1)[0]
            s = s.replace(key, f"{au} [S{cite_num[key]}]")
    return styled(s), hits


# ------------------------------------------------------------------ citations -------------------------------------------
CITE_RX = re.compile(r"\[(S\d+(?:\s*[,–-]\s*S?\d+)*)\]")


def parse_supp_refs():
    t = clean_md(rd(os.path.join(FIG, "SUPPL_REFERENCES.md")))
    ents = re.findall(r"^(\d+)\.\s+(.+)$", t, flags=re.M)
    nums = [int(n) for n, _ in ents]
    assert nums == list(range(1, len(nums) + 1)), f"SUPPL_REFERENCES not numbered 1..N: {nums}"
    return {int(n): b.strip() for n, b in ents}


def master_entry(key):
    t = rd(os.path.join(FIG, "REFERENCES_MASTER.md"))
    # a REFERENCES_MASTER row is | **key** | citation | PMID | DOI | verification note |: the appendix prints the citation
    # and its identifiers in the form of every other entry, and never the verification note (VERIFY_END M1)
    m = re.search(r"^\|\s*\*\*" + re.escape(key) + r"\*\*\s*\|(.+)\|\s*$", t, flags=re.M)
    assert m, f"REFERENCES_MASTER has no entry {key!r}"
    cells = [c.strip() for c in m.group(1).split("|")]
    assert len(cells) >= 3, f"{key}: expected citation | PMID | DOI, got {cells}"
    cit, pmid, doi = cells[0], cells[1], cells[2]
    assert re.fullmatch(r"\d{6,9}", pmid) and re.fullmatch(r"10\.\d{4,9}/\S+", doi), f"{key}: PMID {pmid!r} or DOI {doi!r} malformed"
    body = f"{cit.rstrip()} PMID: {pmid}; doi:{doi}"
    assert "|" not in body and "VERIFIED" not in body.upper(), f"{key}: raw table text in the entry"
    return body


def expand(tok):
    out = []
    for part in re.split(r"\s*,\s*", tok):
        m = re.fullmatch(r"S?(\d+)\s*[–-]\s*S?(\d+)", part)
        if m:
            out += list(range(int(m.group(1)), int(m.group(2)) + 1))
        else:
            out.append(int(part.lstrip("S")))
    return out


# ------------------------------------------------------------------ build -----------------------------------------------
def build():
    import fitz, openpyxl, lib_package as LP
    TITLE = title_a()
    arch = fitz.Archive(FONTDIR)
    fR = fitz.Font(fontfile=os.path.join(FONTDIR, "times.ttf"))
    fB = fitz.Font(fontfile=os.path.join(FONTDIR, "timesbd.ttf"))
    fC = fitz.Font(fontfile=os.path.join(FONTDIR, "cambria.ttc"))
    USED = {}

    class TW(fitz.TextWriter):
        """Records which characters each font was asked to draw, so the ToUnicode maps can be corrected afterwards."""
        def append(self, pos, text, font=None, fontsize=11, **kw):
            USED.setdefault(font.name, set()).update(text)
            return super().append(pos, text, font=font, fontsize=fontsize, **kw)

    CSS = """
@font-face {font-family: tnr; src: url(times.ttf);}
@font-face {font-family: tnr; src: url(timesbd.ttf); font-weight: bold;}
@font-face {font-family: tnr; src: url(timesi.ttf); font-style: italic;}
@font-face {font-family: tnr; src: url(timesbi.ttf); font-weight: bold; font-style: italic;}
body {font-family: tnr; font-size: 10pt; line-height: 1.3;}
h1 {font-family: tnr; font-size: 13pt; font-weight: bold; margin-top: 0pt; margin-bottom: 8pt;}
h2 {font-family: tnr; font-size: 10.5pt; font-weight: bold; margin-top: 10pt; margin-bottom: 4pt;}
p {margin-top: 0pt; margin-bottom: 6pt;}
"""
    xlsx = LP.SUPP_TABLES_SRC
    wb = openpyxl.load_workbook(xlsx)
    supp = parse_supp_refs()

    meth = styled(clean_md(rd(os.path.join(FIG, "SUPPL_METHODS.md"))))
    res = styled(clean_md(rd(os.path.join(FIG, "SUPPL_RESULTS.md"))))
    leg = styled(clean_md(rd(os.path.join(FIG, "SUPPL_FIGURES.md"))))
    leg = re.sub(r"^#\s+Paper \d+\s+—\s+Supplementary Figure Legends\s*$", "", leg, flags=re.M).strip() + "\n"
    legends = {}
    for i in range(1, N_FIGS + 1):
        m = re.search(rf"\*\*Supplementary Figure S{i} \|.*?(?=\n\n|\*\*Supplementary Figure S\d+ \||\Z)", leg, flags=re.S)
        assert m, f"no legend for Supplementary Figure S{i}"
        legends[i] = re.sub(r"[ \t\r\n]+", " ", m.group(0)).strip()

    # ---- citation order: Methods, Results, Figures, Tables (notes) ----
    order = []
    for txt in (meth, res, " ".join(legends[i] for i in range(1, N_FIGS + 1))):
        for m in CITE_RX.finditer(txt):
            for n in expand(m.group(1)):
                if ("SUPPL", n) not in order:
                    order.append(("SUPPL", n))
    cite_num = {}
    for sh, key, src in TABLE_CITES:
        assert sh in wb.sheetnames, sh
        if src not in order:
            order.append(src)
    newnum = {src: k + 1 for k, src in enumerate(order)}
    for sh, key, src in TABLE_CITES:
        cite_num[key] = newnum[src]
    uncited = [n for n in supp if ("SUPPL", n) not in newnum]
    assert not uncited, f"SUPPL_REFERENCES entries never cited in the appendix: {uncited}"
    ref_list = [(newnum[src], supp[src[1]] if src[0] == "SUPPL" else master_entry(src[1])) for src in order]

    def renum(txt):
        def sub(m):
            ns = [newnum[("SUPPL", n)] for n in expand(m.group(1))]
            return "[" + ", ".join(f"S{n}" for n in ns) + "]"
        return CITE_RX.sub(sub, txt)

    # ---- text engine (PyMuPDF TextWriter; real spaces and hyphens in the text layer, which fitz.Story did not give) ----
    fI = fitz.Font(fontfile=os.path.join(FONTDIR, "timesi.ttf"))
    fBI = fitz.Font(fontfile=os.path.join(FONTDIR, "timesbi.ttf"))
    STY = {(0, 0): fR, (1, 0): fB, (0, 1): fI, (1, 1): fBI}
    A4 = fitz.paper_rect("a4")
    W = A4.width - 2 * M

    def segs(text, font):
        out, cur, cf = [], "", None
        for ch in text:
            f = font if font.has_glyph(ord(ch)) or ch == " " else fC
            if f is not cf and cur:
                out.append((cur, cf)); cur = ""
            cf = f; cur += ch
        if cur:
            out.append((cur, cf))
        return out

    def tw_len(text, font, size):
        return sum(f.text_length(s, fontsize=size) for s, f in segs(text, font))

    def md_runs(s, force_bold=False):
        s = re.sub(r"\*\*(.+?)\*\*", "\x01\\1\x02", s)
        s = re.sub(r"(?<![A-Za-z0-9*])\*(?!\s)(.+?)(?<!\s)\*(?![A-Za-z0-9*])", "\x03\\1\x04", s)   # IR1 A9: ASCII classes, not \w
        s = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", "\x03\\1\x04", s)
        out, b, i, cur = [], int(force_bold), 0, ""
        for ch in s:
            if ch in "\x01\x02\x03\x04":
                if cur:
                    out.append((cur, STY[(b, i)])); cur = ""
                b = 1 if ch == "\x01" else (int(force_bold) if ch == "\x02" else b)
                i = 1 if ch == "\x03" else (0 if ch == "\x04" else i)
            else:
                cur += ch
        if cur:
            out.append((cur, STY[(b, i)]))
        return out

    def rich_lines(runs, size, maxw):
        words, cur = [], []
        for text, font in runs:
            for k, ptxt in enumerate(text.split(" ")):
                if k > 0 and cur:
                    words.append(cur); cur = []
                if ptxt:
                    cur.append((ptxt, font))
        if cur:
            words.append(cur)
        sp = fR.text_length(" ", fontsize=size)
        lines, line, lw = [], [], 0.0
        for w in words:
            ww = sum(tw_len(t, f, size) for t, f in w)
            if ww > maxw:                      # an over-long token (a URL): break it by characters
                chunks, ck, cw = [], [], 0.0
                for t, f in w:
                    for ch in t:
                        c_w = tw_len(ch, f, size)
                        if ck and cw + c_w > maxw:
                            chunks.append(ck); ck, cw = [], 0.0
                        ck.append((ch, f)); cw += c_w
                if ck:
                    chunks.append(ck)
                if line:
                    lines.append(line); line, lw = [], 0.0
                for c in chunks[:-1]:
                    lines.append([c])
                w = chunks[-1]; ww = sum(tw_len(t, f, size) for t, f in w)
            need = ww + (sp if line else 0)
            if line and lw + need > maxw:
                lines.append(line); line, lw, need = [], 0.0, ww
            line.append(w); lw += need
        if line:
            lines.append(line)
        return lines

    class Flow:
        def __init__(self, doc, rect=None):
            self.doc, self.r, self.pg, self.tw, self.y = doc, rect or A4, None, None, 0.0

        def page(self):
            self.flush()
            self.pg = self.doc.new_page(width=self.r.width, height=self.r.height)
            self.tw, self.y = TW(self.pg.rect), M

        def attach(self, pg, y):
            self.flush()
            self.pg, self.tw, self.y = pg, TW(pg.rect), y

        def flush(self):
            if self.pg is not None and self.tw is not None:
                self.tw.write_text(self.pg)
            self.tw = None

        def bottom(self):
            return self.r.height - M - FOOT

        def emit(self, ln, size):
            x, base = M, self.y + size * 0.86
            sp = fR.text_length(" ", fontsize=size)
            for wi, w in enumerate(ln):
                if wi:
                    self.tw.append((x, base), " ", font=fR, fontsize=size); x += sp
                for t, f in w:
                    for s, ff in segs(t, f):
                        self.tw.append((x, base), s, font=ff, fontsize=size); x += ff.text_length(s, fontsize=size)

        def para(self, runs, size=TXT_PT, before=0.0, after=6.0, keep=1, newpage_ok=True):
            lead = size * 1.25
            lines = rich_lines(runs, size, self.r.width - 2 * M)
            if self.pg is None:
                self.page()
            if self.y + before + lead * max(keep, 1) > self.bottom():
                assert newpage_ok, "text does not fit"
                self.page()
            elif self.y > M:
                self.y += before
            for ln in lines:
                if self.y + lead > self.bottom():
                    assert newpage_ok, "text does not fit"
                    self.page()
                if self.tw is None:
                    self.tw = TW(self.pg.rect)
                self.emit(ln, size)
                self.y += lead
            self.y += after
            return len(lines)

    def heading(fl, text, lvl):
        if lvl == 1:
            fl.para(md_runs(text, True), size=13.0, after=8.0, keep=5)
        else:
            fl.para(md_runs(text, True), size=10.5, before=6.0, after=4.0, keep=5)

    def md_flow(txt):
        d = fitz.open()
        fl = Flow(d)
        for blk in re.split(r"\n\s*\n", txt.strip()):
            b = " ".join(blk.split())
            if not b:
                continue
            m = re.match(r"^(#{1,3})\s+(.+)$", b)
            if m:
                heading(fl, m.group(2), min(len(m.group(1)), 2))
            else:
                fl.para(md_runs(b))
        fl.flush()
        return d

    parts = []   # (name, doc)
    parts.append(("methods", md_flow(renum(meth))))
    parts.append(("results", md_flow(renum(res))))

    # ---- figures, as vectors (show_pdf_page keeps the figure PDF's vector content) ----
    figdoc = fitz.open()
    fig_pages = {}
    for i in range(1, N_FIGS + 1):
        src = fitz.open(os.path.join(FIG, f"SupplFig{i}.pdf"))
        assert len(src) == 1
        sr = src[0].rect
        lruns = md_runs(renum(legends[i]))
        nl = len(rich_lines(lruns, TXT_PT, W))
        lh = nl * TXT_PT * 1.25
        fl = Flow(figdoc)
        fl.page()
        if i == 1:
            heading(fl, "Supplementary Figures", 1)
        top = fl.y
        placed = None
        for scale in (1.0, 0.92, 0.85, 0.78):
            fw = W * scale
            fh = fw * sr.height / sr.width
            if top + fh + 8 + lh <= fl.bottom():
                placed = (scale, fitz.Rect(M + (W - fw) / 2, top, M + (W + fw) / 2, top + fh))
                break
        if placed is None:      # full width; the legend continues on the next page
            fh = W * sr.height / sr.width
            assert top + fh <= fl.bottom(), f"Supplementary Figure S{i} taller than the page"
            placed = (1.0, fitz.Rect(M, top, M + W, top + fh))
        fl.pg.show_pdf_page(placed[1], src, 0)
        fig_pages[i] = (len(figdoc) - 1, placed[0])
        fl.y = placed[1].y1 + 8
        fl.para(lruns)
        fl.flush()
    parts.append(("figures", figdoc))

    # ---- tables ----
    def segs(text, font):
        out, cur, cf = [], "", None
        for ch in text:
            f = font if font.has_glyph(ord(ch)) or ch == " " else fC
            if f is not cf and cur:
                out.append((cur, cf)); cur = ""
            cf = f; cur += ch
        if cur:
            out.append((cur, cf))
        return out

    def tw_len(text, font, size):
        return sum(f.text_length(s, fontsize=size) for s, f in segs(text, font))

    def wrap(text, font, size, maxw):
        lines = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split(" "):
                cand = word if not cur else cur + " " + word
                if tw_len(cand, font, size) <= maxw:
                    cur = cand; continue
                if cur:
                    lines.append(cur); cur = ""
                while tw_len(word, font, size) > maxw:      # char-break an over-long token
                    k = len(word)
                    while k > 1 and tw_len(word[:k], font, size) > maxw:
                        k -= 1
                    lines.append(word[:k]); word = word[k:]
                cur = word
            lines.append(cur)
        return lines

    tabdoc = fitz.open()
    tabdoc_heads = {}
    sheet_pages, hits_all, PORT, LAND = {}, [], fitz.paper_rect("a4"), fitz.Rect(0, 0, 842, 595)
    for ws in wb.worksheets:
        rows = sheet_rows(ws)
        disp = []
        for kind, cells in rows:
            nc = []
            for s in cells:
                s2, h = apply_display(ws.title, s, cite_num)
                hits_all += [(ws.title,) + x for x in h]
                nc.append(s2)
            disp.append((kind, nc))
        ncol = ws.max_column
        grid = [c for k, c in disp if k in ("header", "data")]
        CAP, MINCAP = 150.0, 80.0
        nat, mn = [], []
        for j in range(ncol):
            nat.append(min(CAP, max(tw_len(r[j], fB if r is grid[0] else fR, TAB_PT) for r in grid)) + 2 * PAD)
            mn.append(min(MINCAP, max((tw_len(w, fB if r is grid[0] else fR, TAB_PT) for r in grid for w in r[j].replace("\n", " ").split(" ")), default=0)) + 2 * PAD)
        pw, lw = PORT.width - 2 * M, LAND.width - 2 * M
        if sum(nat) <= pw * 1.12 and sum(mn) <= pw:
            page_r, avail, groups = PORT, pw, [list(range(ncol))]
        else:
            page_r, avail = LAND, lw
            hdr0 = [str(ws.cell(2, c).value) for c in range(1, ncol + 1)]
            keys = [0]
            if ws.title in KEY_COLS:
                for h_ in KEY_COLS[ws.title]:
                    assert hdr0.count(h_) == 1, f"{ws.title}: key column {h_!r} not found once in the header"
                keys = sorted(hdr0.index(h_) for h_ in KEY_COLS[ws.title])
            assert sum(mn[k] for k in keys) < avail * 0.6, f"{ws.title}: key columns leave no room"
            groups, cur = [], list(keys)
            for j in range(ncol):
                if j in keys:
                    continue
                if len(cur) > len(keys) and sum(mn[k] for k in cur) + mn[j] > avail:
                    groups.append(sorted(cur)); cur = list(keys)
                cur.append(j)
            groups.append(sorted(cur))
            assert len(groups) == 1 or ws.title in KEY_COLS, f"{ws.title} splits into {len(groups)} column groups but has no KEY_COLS entry"

        def widths(cols):
            n = [nat[j] for j in cols]; m_ = [mn[j] for j in cols]
            if sum(n) <= avail:
                k = avail / sum(n)
                return [x * k for x in n]
            slack = sum(n) - sum(m_)
            k = (avail - sum(m_)) / slack if slack > 0 else 0
            assert k >= 0, f"{ws.title}: columns {cols} do not fit"
            return [a + (b - a) * k for a, b in zip(m_, n)]

        label = sheet_label(ws)
        ng = len(groups)
        sheet_pages[ws.title] = {"label": label, "pages": [], "groups": [[j + 1 for j in g] for g in groups],
                                 "orientation": "landscape" if page_r is LAND else "portrait"}
        for gi, cols in enumerate(groups):
            wd = widths(cols)
            x0s = [M]
            for w_ in wd[:-1]:
                x0s.append(x0s[-1] + w_)
            total_w = sum(wd)
            bottom = page_r.height - M - FOOT
            state = {"page": None, "y": 0.0, "tw": None}

            def caption(cont):
                cap = f"{label} (sheet {ws.title})"
                if ng > 1:
                    cap += f" (columns {col_runs([c + 1 for c in cols])} of {ncol})"
                if cont:
                    cap += " (continued)"
                return cap

            def new_page(cont):
                if state["page"] is not None:
                    state["tw"].write_text(state["page"])
                pg = tabdoc.new_page(width=page_r.width, height=page_r.height)
                tw = TW(pg.rect)
                y = M
                if not tabdoc_heads.get("done"):
                    tw.append((M, M + 11.0), "Supplementary Tables", font=fB, fontsize=13.0)
                    tabdoc_heads["done"] = True
                    y += 22
                for ln in wrap(caption(cont), fB, 9.0, page_r.width - 2 * M):
                    xx = M
                    for s, f in segs(ln, fB):
                        tw.append((xx, y + 9.0), s, font=f, fontsize=9.0)
                        xx += f.text_length(s, fontsize=9.0)
                    y += 11.0
                y += 3
                state.update(page=pg, y=y, tw=tw)
                sheet_pages[ws.title]["pages"].append(len(tabdoc) - 1)

            def draw_row(cells, bold, fill, span=False):
                fnt = fB if bold else fR
                if span:
                    cw = [total_w]; xs = [M]
                else:
                    cw = wd; xs = x0s
                lines = [wrap(c, fnt, TAB_PT, w_ - 2 * PAD) for c, w_ in zip(cells, cw)]
                h = max(len(l) for l in lines) * LEAD + 2 * PADV
                assert h <= bottom - M - 40, f"{ws.title}: a row is taller than the page"
                return lines, h, cw, xs, fnt, fill

            def emit(row):
                lines, h, cw, xs, fnt, fill = row
                pg, y, tw = state["page"], state["y"], state["tw"]
                for ls, x, w_ in zip(lines, xs, cw):
                    pg.draw_rect(fitz.Rect(x, y, x + w_, y + h), color=(0.55, 0.55, 0.55), fill=fill, width=0.3)
                    for li, ln in enumerate(ls):
                        xx = x + PAD
                        for s, f in segs(ln, fnt):
                            tw.append((xx, y + PADV + TAB_PT * 0.86 + li * LEAD), s, font=f, fontsize=TAB_PT)
                            xx += f.text_length(s, fontsize=TAB_PT)
                state["y"] = y + h

            # IR1 A1: sub-tables. sid numbers the sub-tables (each header row opens one); a span row belongs to the sub-table it
            # introduces. A continued page repeats the header of the sub-table its first data row belongs to. In a column group after
            # the first, a sub-table whose cells outside the key columns are all empty is not printed (no empty continuations).
            sids, sid = [], -1
            for kind, _c in disp:
                if kind == "header":
                    sid += 1
                sids.append(sid)
            nxt = -1
            for i in range(len(disp) - 1, -1, -1):
                if disp[i][0] in ("title", "span"):
                    sids[i] = nxt
                else:
                    nxt = sids[i]
            keyset = set(keys) if ng > 1 else set()
            skip = set()
            if gi:
                for s_ in set(sids):
                    dat = [c for (k, c), q in zip(disp, sids) if q == s_ and k == "data"]
                    if not any(c[j].strip() for c in dat for j in cols if j not in keyset):
                        skip.add(s_)
            vis = []
            for (kind, cells), s_ in zip(disp, sids):
                if gi and (kind in ("title", "span") or s_ in skip):
                    continue
                if kind in ("title", "span"):
                    vis.append((kind, draw_row(cells, kind == "title", None, span=True)))
                elif kind == "header":
                    vis.append((kind, draw_row([cells[j] for j in cols], True, (0.9, 0.9, 0.9))))
                else:
                    vis.append((kind, draw_row([cells[j] for j in cols], False, None)))
            new_page(False)
            top = state["y"]
            cur = None
            for k_, (kind, row) in enumerate(vis):
                if kind == "header":
                    cur = row
                need = row[1]
                if kind != "data":   # keep a span or header with what follows, up to and including the first data row
                    m_ = k_ + 1
                    while m_ < len(vis) and vis[m_][0] != "data":
                        need += vis[m_][1][1]; m_ += 1
                    if m_ < len(vis):
                        need += vis[m_][1][1]
                    if need > bottom - top:
                        need = row[1]
                if state["y"] + need > bottom and state["y"] > top:
                    new_page(True)
                    top = state["y"]
                    if kind == "data":
                        emit(cur)
                emit(row)
            state["tw"].write_text(state["page"])
    assert len(tabdoc) > 0
    parts.append(("tables", tabdoc))

    # ---- references ----
    refdoc = fitz.open()
    fl = Flow(refdoc)
    heading(fl, "Supplementary References", 1)
    for n, b_ in ref_list:
        fl.para(md_runs(f"[S{n}] {b_}"), after=4.0)
    fl.flush()
    parts.append(("references", refdoc))

    # ---- assemble body, then the front pages ----
    body = fitz.open()
    starts = {}
    for name, d in parts:
        starts[name] = len(body)
        body.insert_pdf(d)

    def page_of(text, start, stop):
        for k in range(start, stop):
            if re.sub(r"\s+", "", text) in re.sub(r"\s+", "", body[k].get_text().replace("\xad", "-")):
                return k
        body.save(os.path.join(os.environ.get("TEMP", "."), "appendix_body_debug.pdf"))
        raise AssertionError(f"heading not found in the body: {text[:70]!r}")

    toc = []
    bounds = {n: (starts[n], (starts[parts[i + 1][0]] if i + 1 < len(parts) else len(body))) for i, (n, _) in enumerate(parts)}
    toc.append((1, "Supplementary Methods", starts["methods"]))
    for m in re.finditer(r"^## (Supplementary Methods \d+ \| .+)$", meth, flags=re.M):
        toc.append((2, " ".join(m.group(1).split()), page_of(" ".join(re.sub(r"[*_]", "", m.group(1)).split()), *bounds["methods"])))
    toc.append((1, "Supplementary Results", starts["results"]))
    for m in re.finditer(r"^## (Supplementary Results \d+ \| .+)$", res, flags=re.M):
        toc.append((2, " ".join(m.group(1).split()), page_of(" ".join(re.sub(r"[*_]", "", m.group(1)).split()), *bounds["results"])))
    toc.append((1, "Supplementary Figures", starts["figures"]))
    for i in range(1, N_FIGS + 1):
        t = re.match(r"\*\*(Supplementary Figure S\d+ \| [^*]+?)\.?\*\*", legends[i])
        toc.append((2, t.group(1).strip(), starts["figures"] + fig_pages[i][0]))
    toc.append((1, "Supplementary Tables", starts["tables"]))
    for ws in wb.worksheets:
        sp = sheet_pages[ws.title]
        toc.append((2, f"{sp['label']} (sheet {ws.title})", starts["tables"] + sp["pages"][0]))
    toc.append((1, "Supplementary References", starts["references"]))
    toc = [(l, t.replace("**", "") if "(sheet " in t else re.sub(r"\*\*|(?<![\w*])\*|\*(?![\w*])", "", t), p) for l, t, p in toc]

    def front(offset):
        fd = fitz.open()
        names = author_names()
        fl = Flow(fd)
        fl.page(); fl.y = M + 60
        fl.para(md_runs(TITLE, True), size=16.0, after=14.0)
        fl.para(md_runs("Supplementary appendix", True), size=13.0, after=14.0)
        fl.para(md_runs(", ".join(names)))
        fl.para(md_runs(f"This appendix contains Supplementary Methods 1–{len(re.findall(r'^## Supplementary Methods ', meth, flags=re.M))}, "
                        f"Supplementary Results 1–{len(re.findall(r'^## Supplementary Results ', res, flags=re.M))}, Supplementary Figures S1–S{N_FIGS}, "
                        f"Supplementary Tables S1–S26 and the Supplementary References. The tables are also provided as an Excel workbook in the "
                        f"code and data deposit."))
        fl.flush()
        pg = fd.new_page(width=A4.width, height=A4.height)
        tw = TW(pg.rect)
        tw.append((M, M + 11.0), "Contents", font=fB, fontsize=13.0)
        y = M + 24
        links = []
        for lvl, t, p in toc:
            fnt = fB if lvl == 1 else fR
            ind = 0 if lvl == 1 else 12
            num = str(p + 1 + offset)
            ls = wrap(t, fnt, TXT_PT, A4.width - 2 * M - ind - 36)
            h = len(ls) * 12.0 + (3 if lvl == 1 else 0)
            if y + h > A4.height - M - FOOT:
                tw.write_text(pg)
                pg = fd.new_page(width=A4.width, height=A4.height); tw = TW(pg.rect); y = M
            if lvl == 1:
                y += 3
            for li, ln in enumerate(ls):
                xx = M + ind
                for s, f in segs(ln, fnt):
                    tw.append((xx, y + 10 + li * 12.0), s, font=f, fontsize=TXT_PT); xx += f.text_length(s, fontsize=TXT_PT)
            nl = fnt.text_length(num, fontsize=TXT_PT)
            tw.append((A4.width - M - nl, y + 10 + (len(ls) - 1) * 12.0), num, font=fnt, fontsize=TXT_PT)
            links.append((len(fd) - 1, fitz.Rect(M, y, A4.width - M, y + len(ls) * 12.0 + 2), p + offset))
            y += len(ls) * 12.0
        tw.write_text(pg)
        return fd, links

    fd, _ = front(2)
    off = len(fd)
    fd, links = front(off)
    assert len(fd) == off, "the contents changed length between passes"
    doc = fitz.open()
    doc.insert_pdf(fd)
    doc.insert_pdf(body)
    for pno, r, target in links:
        doc[pno].insert_link({"kind": fitz.LINK_GOTO, "from": r, "page": target})
    total = len(doc)
    for k in range(total):
        pg = doc[k]
        s = str(k + 1)
        tw = TW(pg.rect)
        tw.append(((pg.rect.width - fR.text_length(s, fontsize=9)) / 2, pg.rect.height - M + 14), s, font=fR, fontsize=9)
        tw.write_text(pg)
    doc.set_toc([[1, "Contents", 2]] + [[l, t, p + 1 + off] for l, t, p in toc])
    doc.set_metadata({"author": AUTHOR, "creator": AUTHOR, "producer": AUTHOR, "title": f"Supplementary appendix: {TITLE}",
                      "subject": TITLE, "keywords": "", "creationDate": fitz.get_pdf_now(), "modDate": fitz.get_pdf_now()})
    doc.del_xml_metadata()
    # A glyph that several code points share (Times New Roman: space/U+00A0, hyphen/U+00AD, ';'/U+037E, ...) is written to the
    # ToUnicode map with MuPDF's choice of code point, so the text layer read ';' as a Greek question mark and every space as a
    # no-break space. For OUR fonts only, each glyph is mapped back to the code point this build actually drew with it
    # (recorded by TW). A glyph drawn for two different characters is ambiguous and refuses the build.
    byname = {f.name: f for f in (fR, fB, fI, fBI, fC)}
    def own_font(basefont):
        b = basefont.split("+")[-1]
        if "Cambria" in b: return fC
        if "TimesNewRoman" not in b.replace(" ", ""): return None
        return fBI if "BoldItalic" in b else fB if "Bold" in b else fI if "Italic" in b else fR
    n_fix, seen_tu, amb = 0, set(), []
    for k in range(len(doc)):
        for fx in doc[k].get_fonts(full=True):
            f = own_font(fx[3])
            if f is None or fx[2] != "Type0":
                continue
            tu = doc.xref_get_key(fx[0], "ToUnicode")
            if tu[0] != "xref":
                continue
            tx = int(tu[1].split()[0])
            if tx in seen_tu:
                continue
            seen_tu.add(tx)
            used = USED.get(f.name, set())
            ug = {}
            for ch in used:
                ug.setdefault(f.has_glyph(ord(ch)), set()).add(ch)
            for g, v in ug.items():          # a no-break space shares the space glyph: the text layer reads it as a space
                if v == {" ", "\xa0"}:
                    ug[g] = {" "}
            amb += [(f.name, sorted(v)) for g, v in ug.items() if len(v) > 1 and g]
            s = doc.xref_stream(tx)
            assert b"beginbfrange" not in s or b"0 beginbfrange" in s, f"ToUnicode {tx} uses bfrange; not handled"
            def fix(m):
                # the source code is a CID (not the font's glyph id), so the glyph is found from the DESTINATION character:
                # a destination this build never drew, whose glyph is the glyph of exactly one character it did draw, is that character
                dst = bytes.fromhex(m.group(2).decode()).decode("utf-16-be")
                if dst in used and dst != "\xa0":
                    return m.group(0)
                g = f.has_glyph(ord(dst)) if len(dst) == 1 else 0
                c = ug.get(g, set()) - {dst}
                if g and len(c) == 1:
                    return m.group(0)[:6] + b" <" + next(iter(c)).encode("utf-16-be").hex().upper().encode() + b">"
                return m.group(0)
            s2 = re.sub(rb"<([0-9A-Fa-f]{4})>[ \t]*<([0-9A-Fa-f]{4,8})>", fix, s)
            if s2 != s:
                doc.update_stream(tx, s2); n_fix += 1
    assert not amb, f"glyphs drawn for two characters: {amb[:3]}"
    assert n_fix > 0, "no ToUnicode map was corrected"
    tmp = OUT + ".tmp"
    doc.save(tmp, garbage=3, deflate=True)
    doc.close()
    os.replace(tmp, OUT)

    for sh, a, _b in DISPLAY_MAP:
        assert any(h[0] == sh and h[1] == "map" and h[2] == a for h in hits_all), f"DISPLAY_MAP entry never applied: {sh} {a!r}"
    for sh, key, _s in TABLE_CITES:
        assert any(h[0] == sh and h[1] == "cite" and h[2] == key for h in hits_all), f"table citation never found: {sh} {key!r}"
    inputs = [os.path.join(FIG, f) for f in ("SUPPL_METHODS.md", "SUPPL_RESULTS.md", "SUPPL_FIGURES.md", "SUPPL_REFERENCES.md",
                                             "REFERENCES_MASTER.md", "FRONT_MATTER.md")] + \
             [os.path.join(FIG, f"SupplFig{i}.pdf") for i in range(1, N_FIGS + 1)] + [xlsx, os.path.abspath(__file__), os.path.abspath(HS.__file__)]
    log = {"pdf": os.path.basename(OUT), "md5": md5(OUT), "pages": total, "front_pages": off,
           "part_first_page": {n: starts[n] + 1 + off for n in starts},
           "sheets": {k: dict(v, pages=[p + 1 + off + starts["tables"] for p in v["pages"]]) for k, v in sheet_pages.items()},
           "figure_pages": {i: starts["figures"] + fig_pages[i][0] + 1 + off for i in fig_pages},
           "figure_scale": {i: fig_pages[i][1] for i in fig_pages},
           "citation_map": {f"{s[0]}:{s[1]}": n for s, n in newnum.items()},
           "display_hits": hits_all, "inputs": {os.path.basename(p): md5(p) for p in inputs},
           "midline_decimals": True}
    json.dump(log, open(LOG, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"appendix: {total} pages ({off} front), md5 {log['md5'][:8]}; parts {log['part_first_page']}")
    print(f"citations renumbered: {len(newnum)}; display hits {len(hits_all)}")
    for k, v in sheet_pages.items():
        if v["orientation"] == "landscape" or len(v["groups"]) > 1:
            print(f"  {k}: {v['orientation']}, {len(v['groups'])} column group(s), {len(v['pages'])} page(s)")


if __name__ == "__main__":
    build()
