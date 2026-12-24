# -*- coding: utf-8 -*-
"""Package-level gates for the eBioMedicine package v5.0 (P3b, 2026-12-23). Ids GP-1 .. GP-17, unique, printed on pass and fail.

The manuscript-level gates are gate_ebiom.py (EB-1 .. EB-33). This file reads the PACKAGE FOLDER and the appendix PDF and
re-derives what they should hold from the sources with its OWN code: its own copy map, its own number formatter, its own
grid reader (every cell rectangle and word recovered from the PDF with PyMuPDF), its own citation ordering. It imports from
the appendix builder only the declared correction lists (DISPLAY_MAP, TABLE_CITES, KEY_COLS), which are the specification, and
the manuscript's midline-decimal implementation (lib_house_style), the one the docx build uses (author decision 2026-12-23).

Environment overrides, for the mutation ladder only: CKM_EBIOM_PKG (package folder), CKM_EBIOM_WORDJSON (Word page count file).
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

import os, re, sys, json, hashlib
from decimal import Decimal, ROUND_HALF_UP

BASE = P4_BASE
ROOT = P4_ROOT
FIG, MAN, SCR = (os.path.join(BASE, d) for d in ("figures", "manuscript", "scripts"))
EDIR = os.path.join(ROOT, "working_notes")
sys.path.insert(0, SCR)
import build_appendix_pdf as BA   # declared correction lists only
import lib_package as LP
import lib_house_style as HS
import fitz, openpyxl

AUTHOR = "Bertrand Chin-Ming Tan"
_bsv = open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
PKG_DERIVED = os.path.join(ROOT, f"submission package {PKG_VERSION}")
PKG = os.environ.get("CKM_EBIOM_PKG", PKG_DERIVED)
WORDJSON = os.environ.get("CKM_EBIOM_WORDJSON", os.path.join(EDIR, "P3B_WORD_CHECK.json"))
APPX = os.path.join(PKG, "03_appendix", "CKM_Paper4_eBioMedicine_appendix.pdf")

RES, IDS = [], set()


def gate(gid, ok, msg):
    assert gid not in IDS, f"duplicate gate id {gid}"
    IDS.add(gid)
    RES.append((gid, bool(ok), msg))
    print(f"{'PASS' if ok else 'FAIL'} {gid}: {msg}", flush=True)


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def rd(p):
    return open(p, encoding="utf-8").read()


def nows(s):
    return re.sub(r"\s+", "", s.replace("\xad", "-"))


def clean(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    return "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))


TITLE = " ".join(re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", rd(os.path.join(FIG, "FRONT_MATTER.md")), flags=re.S).group(1).split())
print(f"package folder: {PKG}")

# ---------------- GP-1 folder derived from PKG_VERSION; v4.11 untouched -------------------------------------------------
pk = os.path.join(ROOT, "submission package v4.11")
rows411 = re.findall(r"^([0-9a-f]{32})\s+(?:\d+\s+)?\*?(.+?)\s*$", rd(os.path.join(pk, "MANIFEST_checksums.txt")), flags=re.M)
bad411 = [f for h, f in rows411 if not os.path.exists(os.path.join(pk, f)) or md5(os.path.join(pk, f)) != h]
gate("GP-1", PKG_VERSION == "v5.0" and os.path.basename(PKG_DERIVED) == "submission package v5.0" and os.path.isdir(PKG) and rows411 and not bad411,
     f"PKG_VERSION {PKG_VERSION} -> {os.path.basename(PKG_DERIVED)}; v4.11 manifest {len(rows411)} rows verified, mismatches {bad411[:3]}")

# ---------------- GP-2 inventory: walk == expected == MANIFEST == README -----------------------------------------------
EXPECT = {f"01_manuscript/CKM_Paper4_eBioMedicine_manuscript.docx": os.path.join(MAN, "CKM_Paper4_eBioMedicine_manuscript.docx"),
          "03_appendix/CKM_Paper4_eBioMedicine_appendix.pdf": os.path.join(MAN, "CKM_Paper4_eBioMedicine_appendix.pdf"),
          "04_checklist/STROBE_MR_checklist.docx": os.path.join(MAN, "STROBE_MR_checklist_ebiom.docx"),
          "05_covering_letter/Covering_letter_DRAFT.docx": os.path.join(MAN, "Covering_letter_ebiom.docx"),
          "05_covering_letter/COVERING_LETTER_EBIOM.md": os.path.join(FIG, "COVERING_LETTER_EBIOM.md"),
          "06_deposit_copy/Supplementary_Tables_S1-S26.xlsx": LP.SUPP_TABLES_SRC}
for i in range(1, 6):
    for e in ("pdf", "png"):
        EXPECT[f"02_figures/Figure{i}.{e}"] = os.path.join(FIG, f"Figure{i}.{e}")
NONCOPY = {"README.md", "MANIFEST_checksums.txt", "_author_todo/AUTHOR_TODO.md"}
walk = set()
for dp, _, fs in os.walk(PKG):
    for f in fs:
        walk.add(os.path.relpath(os.path.join(dp, f), PKG).replace("\\", "/"))
man_txt = rd(os.path.join(PKG, "MANIFEST_checksums.txt")) if os.path.exists(os.path.join(PKG, "MANIFEST_checksums.txt")) else ""
man_rows = re.findall(r"^([0-9a-f]{32})\s+(\d+)\s+(.+?)\s*$", man_txt, flags=re.M)
readme = rd(os.path.join(PKG, "README.md")) if os.path.exists(os.path.join(PKG, "README.md")) else ""
rd_rows = re.findall(r"^\| `([^`]+)` \| [^|]+ \| `([0-9a-f]{32})` \|$", readme, flags=re.M)
exp_all = set(EXPECT) | NONCOPY
gate("GP-2", walk == exp_all and {p for _, _, p in man_rows} == walk - {"MANIFEST_checksums.txt"}
     and {p for p, _ in rd_rows} == walk - {"README.md", "MANIFEST_checksums.txt"},
     f"{len(walk)} files on disk; expected {len(exp_all)}; MANIFEST {len(man_rows)} rows; README {len(rd_rows)} rows; "
     f"unexpected {sorted(walk - exp_all)[:3]}; missing {sorted(exp_all - walk)[:3]}")

# ---------------- GP-3 every package copy is byte-identical to its build-tree source ------------------------------------
diff3 = [r for r, s in EXPECT.items() if not os.path.exists(os.path.join(PKG, r)) or not os.path.exists(s) or md5(os.path.join(PKG, r)) != md5(s)]
gate("GP-3", not diff3, f"{len(EXPECT)} copies compared by md5 with the build tree; differing {diff3[:3]}")

# ---------------- GP-4 README and MANIFEST md5 rows equal the files ----------------------------------------------------
bad4 = [p for h, s, p in man_rows if not os.path.exists(os.path.join(PKG, p)) or md5(os.path.join(PKG, p)) != h or os.path.getsize(os.path.join(PKG, p)) != int(s)]
bad4 += [p for p, h in rd_rows if not os.path.exists(os.path.join(PKG, p)) or md5(os.path.join(PKG, p)) != h]
gate("GP-4", man_rows and rd_rows and not bad4, f"{len(man_rows)} MANIFEST and {len(rd_rows)} README md5 rows re-hashed; wrong {bad4[:3]}")

# ---------------- appendix: reader, outline, parts ----------------------------------------------------------------------
D = fitz.open(APPX)
PT = [D[k].get_text() for k in range(len(D))]
toc = D.get_toc()
part = {t: p for l, t, p in toc if l == 1}
P = {k: part.get(v) for k, v in (("meth", "Supplementary Methods"), ("res", "Supplementary Results"), ("fig", "Supplementary Figures"),
                                   ("tab", "Supplementary Tables"), ("ref", "Supplementary References"))}


def pages(a, b):
    return range(P[a] - 1, (P[b] - 1) if b else len(D))


def body_text(rng):
    """Page text without the page-number line (the last line equal to the page number; GP-7 checks its position)."""
    out = []
    for k in rng:
        ls = PT[k].rstrip("\n").split("\n")
        idx = [i for i, l in enumerate(ls) if l.strip() == str(k + 1)]
        if idx:
            del ls[idx[-1]]
        out.append("\n".join(ls))
    return "\n".join(out)


# ---------------- citation numbering, derived here from the sources ------------------------------------------------------
def mapped(name):
    return HS.house_style(clean(rd(os.path.join(FIG, name))))[0]


meth_src, res_src, leg_src = mapped("SUPPL_METHODS.md"), mapped("SUPPL_RESULTS.md"), mapped("SUPPL_FIGURES.md")
LEG = {}
for i in range(1, 11):
    m = re.search(rf"\*\*Supplementary Figure S{i} \|.*?(?=\n\n|\*\*Supplementary Figure S\d+ \||\Z)", leg_src, flags=re.S)
    LEG[i] = " ".join(m.group(0).split()) if m else ""
CRX = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")
order = []
for txt in (meth_src, res_src, " ".join(LEG.values())):
    for m in CRX.finditer(txt):
        for n in re.findall(r"\d+", m.group(1)):
            if ("SUPPL", int(n)) not in order:
                order.append(("SUPPL", int(n)))
for sh, key, src in BA.TABLE_CITES:
    if src not in order:
        order.append(src)
NEW = {s: k + 1 for k, s in enumerate(order)}
CITE_KEY = {key: NEW[src] for _, key, src in BA.TABLE_CITES}


def renum(t):
    return CRX.sub(lambda m: "[" + ", ".join(f"S{NEW[('SUPPL', int(n))]}" for n in re.findall(r"\d+", m.group(1))) + "]", t)


def strip_md(t):
    t = re.sub(r"^#{1,3}\s+", "", t, flags=re.M)
    t = t.replace("**", "")
    t = re.sub(r"(?<![A-Za-z0-9*])\*(?!\s)(.+?)(?<!\s)\*(?![A-Za-z0-9*])", r"\1", t)   # IR1 A9: '*I*²' closes before a superscript
    t = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"\1", t)
    return t


# ---------------- GP-5 every table cell in the PDF equals the workbook ---------------------------------------------------
alltxt = "".join(PT)
cpp = [len(t) for t in PT]
probe = ("Table S1 | GWAS data sources" in alltxt) and ("Supplementary Methods 25 |" in alltxt)
# the figure pages carry the figure PDFs' own text layers (ggplot fonts), which are not this build's; the no-break-space and
# soft-hyphen check covers every page this build typeset
own = "".join(PT[k] for k in range(len(D)) if not (P["fig"] - 1 <= k < P["tab"] - 1))
live = probe and min(cpp) >= 100 and max(cpp) <= 9000 and "\xa0" not in own and "\xad" not in own


def xfmt(v, nf):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if nf == "General":
        return str(int(v)) if float(v) == int(v) else repr(v)
    if nf == "0.00E+00":
        if v == 0:
            return "0.00E+00"
        d = Decimal(repr(float(v))); e = d.adjusted()
        q = (d / (Decimal(10) ** e)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(q) >= 10:
            e += 1; q = (d / (Decimal(10) ** e)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{q}E{'+' if e >= 0 else '-'}{abs(e):02d}"
    m = re.fullmatch(r"0(?:\.(0+))?", nf)
    assert m, f"format {nf}"
    dp = len(m.group(1) or "")
    return str(Decimal(repr(float(v))).quantize(Decimal(10) ** -dp, rounding=ROUND_HALF_UP))


def within(s, v):
    """Independent of the formatter: the printed string, read as a number, is within half a unit of its last digit of v."""
    try:
        x = float(s)
    except ValueError:
        return False
    if "E" in s:
        mant, ex = s.split("E"); dp = len(mant.split(".")[1]) if "." in mant else 0
        unit = 10 ** (int(ex) - dp)
    else:
        dp = len(s.split(".")[1]) if "." in s else 0
        unit = 10 ** -dp
    return abs(x - v) <= unit / 2 * (1 + 1e-9) + 1e-15


NUMLIKE = re.compile(r"[−\-+<>]?\s*[\d.,]+(?:E[−\-+]?\d+)?%?")


def expected_rows(ws):
    """Rows as ("span", cells) or ("row", cells); SUBHDR[ws.title] lists, in order, which "row" items open a sub-table: row 2, and
    (this gate's own rule, independent of the builder's declared list) any row right after a merged span row with at least three
    non-empty cells, none of them a number."""
    ncol = ws.max_column
    merged = {mr.min_row for mr in ws.merged_cells.ranges}
    out, subs = [], []
    for r in range(1, ws.max_row + 1):
        if r in merged:
            t = xfmt(ws.cell(r, 1).value, ws.cell(r, 1).number_format)
            if t.strip():
                out.append(("span", [(t, None)]))
            continue
        cells = [(xfmt(ws.cell(r, c).value, ws.cell(r, c).number_format), ws.cell(r, c).value) for c in range(1, ncol + 1)]
        if any(s.strip() for s, _ in cells):
            vals = [v for _, v in cells if v not in (None, "")]
            subs.append(r == 2 or ((r - 1) in merged and len(vals) >= 3 and not any(
                isinstance(v, (int, float)) or (isinstance(v, str) and NUMLIKE.fullmatch(v.strip())) for v in vals)))
            out.append(("row", cells))
    SUBHDR[ws.title] = subs
    return out


SUBHDR = {}
f17, n17 = [], [0, 0]


def disp(sheet, s):
    for sh, a, b in BA.DISPLAY_MAP:
        if sh == sheet:
            s = s.replace(a, b)
    for sh, key, _ in BA.TABLE_CITES:
        if sh == sheet:
            s = s.replace(key, f"{key.rsplit(' ', 1)[0]} [S{CITE_KEY[key]}]")
    return s


CAP = re.compile(r"^(.+?) \(sheet (\S+)\)(?: \(columns ([\d, –]+) of (\d+)\))?( \(continued\))?$")


def page_grid(k):
    pg = D[k]
    rects = []
    for d in pg.get_drawings():
        for it in d["items"]:
            if it[0] == "re":
                rects.append(fitz.Rect(it[1]))
            elif it[0] == "qu":
                rects.append(it[1].rect)
    words = pg.get_text("words")
    cells = {}
    outside = []
    for w in words:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        hit = [r for r in rects if r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1]
        if hit:
            r = min(hit, key=lambda q: q.width * q.height)
            cells.setdefault((round(r.y0, 1), round(r.x0, 1)), []).append(w)
        else:
            outside.append(w)
    rows = {}
    for r in rects:
        rows.setdefault(round(r.y0, 1), []).append(r)
    grid = []
    for y in sorted(rows):
        row = []
        for r in sorted(rows[y], key=lambda q: q.x0):
            ws_ = sorted(cells.get((round(r.y0, 1), round(r.x0, 1)), []), key=lambda w: (round((w[1] + w[3]) / 2), w[0]))
            row.append(" ".join(w[4] for w in ws_))
        grid.append(row)
    return grid, outside


wb = openpyxl.load_workbook(LP.SUPP_TABLES_SRC)
ncells = nnum = nmid = 0
MIDDEC = re.compile(r"(?<=\d)" + HS.MID + r"(?=\d)")
f5 = []
tab_pages = range(P["tab"] - 1, P["ref"] - 1)
caps = {}
for k in tab_pages:
    first = [l for l in PT[k].split("\n") if l.strip() and l.strip() != "Supplementary Tables"]
    m = CAP.match(first[0].strip()) if first else None
    if not m:
        f5.append(f"page {k + 1}: no table caption"); continue
    caps.setdefault(m.group(2), []).append((k, m))
for ws in wb.worksheets:
    if ws.title not in caps:
        f5.append(f"{ws.title}: no page"); continue
    exp = expected_rows(ws)
    hdr = next(c for kind, c in exp if kind == "row")
    ncol = ws.max_column
    groups = {}
    for k, m in caps[ws.title]:
        cols = list(range(1, ncol + 1))
        if m.group(3):
            cols = []
            for part_ in m.group(3).split(","):
                a = [int(x) for x in re.findall(r"\d+", part_)]
                cols += list(range(a[0], a[-1] + 1))
            assert int(m.group(4)) == ncol
        groups.setdefault(tuple(cols), []).append((k, bool(m.group(5))))
    covered = set()
    for gi, (cols, pgs) in enumerate(groups.items()):
        covered |= set(cols)
        if len(groups) > 1:
            hn = [str(v) for _, v in hdr]
            kc = [hn.index(h_) + 1 for h_ in BA.KEY_COLS.get(ws.title, ("?",)) if h_ in hn]
            if len(kc) != len(BA.KEY_COLS.get(ws.title, ())) or not kc or not set(kc) <= set(cols):
                f5.append(f"{ws.title} cols {cols[:4]}: key identifying columns {kc} not all repeated")
        # IR1 A1 (GP-17): sub-tables from this gate's own rule; sid per item (a span belongs to the sub-table it introduces)
        it, sid, si = [], -1, iter(SUBHDR[ws.title])
        for kind, c in exp:
            if kind == "row" and next(si):
                sid += 1; it.append(["header", c, sid])
            else:
                it.append(["data" if kind == "row" else "span", c, sid])
        nx = -1
        for e in reversed(it):
            if e[0] == "span":
                e[2] = nx
            else:
                nx = e[2]
        hdrs = {e[2]: e[1] for e in it if e[0] == "header"}
        keyidx = set()
        if len(groups) > 1:
            hn = [str(v) for _, v in hdr]
            keyidx = {hn.index(h_) + 1 for h_ in BA.KEY_COLS.get(ws.title, ()) if h_ in hn}
        skip = set()
        if gi:
            for s_ in hdrs:
                dat = [e[1] for e in it if e[2] == s_ and e[0] == "data"]
                if not any(e[j - 1][0].strip() for e in dat for j in cols if j not in keyidx):
                    skip.add(s_)
        wit = [e for e in it if not (gi and (e[0] == "span" or e[2] in skip))]
        want = [(("span" if e[0] == "span" else "row"), e[1] if e[0] == "span" else [e[1][j - 1] for j in cols]) for e in wit]
        norm_ = lambda cells_: [nows(disp(ws.title, s)) for s, _ in cells_]
        got = []
        for k, cont in pgs:
            g, outside = page_grid(k)
            pos = len(got)
            if cont and pos < len(wit) and wit[pos][0] == "data":
                n17[0] += 1
                eh = [hdrs[wit[pos][2]][j - 1] for j in cols]
                if not g or [nows(MIDDEC.sub(".", x)) for x in g[0]] != norm_(eh):
                    f17.append(f"{ws.title} page {k + 1}: first row is not the header of its sub-table ({eh[0][0][:20]!r}, {eh[1][0][:20] if len(eh) > 1 else ''!r})")
                else:
                    g = g[1:]
            last = pos + len(g) - 1
            if g and last < len(wit) - 1 and wit[last][0] == "header":
                f17.append(f"{ws.title} page {k + 1}: ends on a header row with its data on the next page")
            n17[1] += 1
            got += g
        if len(got) != len(want):
            f5.append(f"{ws.title} cols {cols[0]}-{cols[-1]}: {len(got)} rows in the PDF, {len(want)} in the workbook"); continue
        for gr, (kind, cells) in zip(got, want):
            if len(gr) != len(cells):
                f5.append(f"{ws.title}: a row has {len(gr)} cells in the PDF, {len(cells)} expected ({cells[0][0][:30]!r})"); continue
            for pc, (s, v) in zip(gr, cells):
                ncells += 1
                if HS.house_style(pc)[0] != pc:
                    f5.append(f"{ws.title}: ASCII decimal outside the exemption classes {pc[:40]!r}")
                nmid += len(MIDDEC.findall(pc))
                pc = MIDDEC.sub(".", pc)       # only a point BETWEEN digits; "a·b/T" and "m·P(k)" are products and stay
                if nows(pc) != nows(disp(ws.title, s)):
                    f5.append(f"{ws.title}: PDF {pc[:40]!r} != workbook {disp(ws.title, s)[:40]!r}")
                elif isinstance(v, (int, float)) and not isinstance(v, bool):
                    nnum += 1
                    if not within(pc.replace(" ", ""), float(v)):
                        f5.append(f"{ws.title}: printed {pc!r} is not {v!r} to its precision")
    if covered != set(range(1, ncol + 1)):
        f5.append(f"{ws.title}: columns not printed {sorted(set(range(1, ncol + 1)) - covered)[:5]}")
gate("GP-5", live and not f5 and ncells > 15000 and nmid > 5000,
     f"reader live={live} (probes found {probe}; chars/page {min(cpp)}-{max(cpp)}, band 100-9000; NBSP/soft hyphens on typeset pages {own.count(chr(160)) + own.count(chr(173))}); "
     f"{len(wb.worksheets)} sheets, {ncells} cells compared cell by cell through the PDF grid, {nnum} numbers within half a unit; {nmid} midline points; key-column failures {sum('key identifying columns' in x for x in f5)}; failures {len(f5)} {f5[:4]}")

gate("GP-17", n17[0] > 50 and sum(len(v) for v in SUBHDR.values()) > 0 and sum(sum(v) for v in SUBHDR.values()) - len(SUBHDR) >= 15 and not f17,
     f"{n17[1]} table pages; {n17[0]} continued pages whose first row must be the header of the sub-table of their first data row; "
     f"{sum(sum(v) for v in SUBHDR.values()) - len(SUBHDR)} sub-table headers found by this gate's own rule; failures {len(f17)} {f17[:3]}")

# ---------------- GP-6 Supplementary Methods, Results and legends: PDF text == source text --------------------------------
f6 = []
for key, src, a, b in (("meth", meth_src, "meth", "res"), ("res", res_src, "res", "fig")):
    want = nows(strip_md(renum(re.sub(r"(?<!\n)\n(?!\n)", " ", src))))   # markup is read per paragraph, as typeset
    got = nows(body_text(pages(a, b)))
    if want != got:
        i = next((j for j in range(min(len(want), len(got))) if want[j] != got[j]), min(len(want), len(got)))
        f6.append(f"{key}: differs at char {i}: source {want[i:i + 40]!r} / PDF {got[i:i + 40]!r}")
figtxt = nows(body_text(pages("fig", "tab")))
pos = 0
for i in range(1, 11):
    w = nows(strip_md(renum(LEG[i])))
    j = figtxt.find(w, pos)
    if not LEG[i] or j < 0:
        f6.append(f"legend S{i} not found in order"); continue
    pos = j + len(w)
f6b = []
for _k in range(P["tab"] - 1):   # typeset pages before the tables; figure artwork is in its own fonts and is excluded
    for _b in D[_k].get_text("dict")["blocks"]:
        for _l in _b.get("lines", []):
            for _s in _l["spans"]:
                if "*" in _s["text"] and "Times" in _s["font"]:
                    f6b.append(f"page {_k + 1}: {_s['text'].strip()[:60]!r}")
f6 += [f"literal asterisk in appendix text (unclosed emphasis): {x}" for x in f6b]
gate("GP-6", not f6 and len(meth_src) > 1000, f"Supplementary Methods and Results equal their sources character for character (whitespace aside); 10 legends in order; {f6[:3]}")

# ---------------- GP-7 structure: numbered pages, contents targets, fonts, vector figures --------------------------------
f7 = []
for k in range(len(D)):
    r_ = D[k].rect
    if not any(w[4] == str(k + 1) and w[1] > r_.height - 60 and abs((w[0] + w[2]) / 2 - r_.width / 2) < 20 for w in D[k].get_text("words")):
        f7.append(f"page {k + 1} unnumbered (no centred page number in the bottom margin)")
contents = nows(body_text(range(1, P["meth"] - 1)))
for l, t, p in toc:
    if t == "Contents":
        continue
    if nows(t) not in nows(PT[p - 1]):
        f7.append(f"outline {t[:40]!r} -> page {p} does not carry it")
    if not re.search(re.escape(nows(t)) + str(p) + r"(?!\d)", contents):
        f7.append(f"contents line {t[:40]!r} does not print page {p}")
if TITLE not in " ".join(PT[0].split()):
    f7.append("title page lacks the title")
sz = {}
for name, rng, want in (("text", list(pages("meth", "fig")) + list(pages("ref", None)), 10.0), ("tables", list(tab_pages), 8.0)):
    tot = hit = tnr = 0
    for k in rng:
        for b in D[k].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for s in ln["spans"]:
                    n = len(s["text"].strip()); tot += n
                    hit += n if abs(s["size"] - want) < 0.05 else 0
                    tnr += n if "Times" in s["font"] else 0
    sz[name] = (round(hit / tot, 3), round(tnr / tot, 3))
    if hit / tot < 0.9 or tnr / tot < 0.99:
        f7.append(f"{name}: {hit / tot:.3f} of characters at {want} pt, {tnr / tot:.3f} Times New Roman")
log = json.load(open(os.path.join(MAN, "APPENDIX_BUILD_LOG.json"), encoding="utf-8"))
for i in range(1, 11):
    k = int(log["figure_pages"][str(i)]) - 1
    src = fitz.open(os.path.join(FIG, f"SupplFig{i}.pdf"))
    si = [(x[2], x[3]) for x in src[0].get_images()]
    pi = [(x[2], x[3]) for x in D[k].get_images()]
    if sorted(si) != sorted(pi) or len(D[k].get_drawings()) < 10:
        f7.append(f"Supplementary Figure S{i}: images {pi} vs source {si}, {len(D[k].get_drawings())} vector paths")
land = sum(1 for k in tab_pages if D[k].rect.width > D[k].rect.height)
gate("GP-7", not f7, f"{len(D)} pages all numbered; {len(toc)} outline entries land on their pages and print in the contents; "
     f"size/Times shares {sz}; 10 figures vector with source images only; {land} landscape table pages; {f7[:3]}")

# ---------------- GP-8 appendix references: numbered by first mention, list equals the sources ---------------------------
reftxt = body_text(pages("ref", None))
ents = re.findall(r"\[S(\d+)\] (.+?)(?=\n?\[S\d+\] |\Z)", reftxt.replace("Supplementary References", "", 1), flags=re.S)
supp = {int(n): b.strip() for n, b in re.findall(r"^(\d+)\.\s+(.+)$", clean(rd(os.path.join(FIG, "SUPPL_REFERENCES.md"))), flags=re.M)}
mst = rd(os.path.join(FIG, "REFERENCES_MASTER.md"))
f8 = []
if [int(n) for n, _ in ents] != list(range(1, len(order) + 1)):
    f8.append(f"list numbers {[int(n) for n, _ in ents][:5]}... for {len(order)} cited")
for (n, body), src in zip(ents, order):
    if src[0] == "SUPPL":
        want = supp.get(src[1])
    else:   # | **key** | citation | PMID | DOI | note |  ->  "citation PMID: n; doi:x" (the note is never printed)
        row = re.search(r"^\|\s*\*\*" + re.escape(src[1]) + r"\*\*\s*\|(.+)\|\s*$", mst, flags=re.M).group(1).split("|")
        want = f"{row[0].strip()} PMID: {row[1].strip()}; doi:{row[2].strip()}"
    if nows(strip_md(want)) != nows(body):
        f8.append(f"[S{n}] differs from its source entry")
    flat = " ".join(body.split())
    if "|" in flat or re.search(r"VERIFIED|PMID located|none supplied", flat, flags=re.I) or not re.search(r"(?:PMID: \d{6,9}; )?doi:10\.\d{4,9}/\S+$|PMID: \d{6,9}$", flat):
        f8.append(f"[S{n}] is not in the house reference form (raw source cell or missing identifier): {flat[-80:]!r}")
seen, firsts = set(), []
for m in re.finditer(r"\[(S\d+(?:, S\d+)*)\]", body_text(pages("meth", "ref"))):
    for n in re.findall(r"\d+", m.group(1)):
        if n not in seen:
            seen.add(n); firsts.append(int(n))
if firsts != list(range(1, len(firsts) + 1)) or len(firsts) != len(order):
    f8.append(f"first mentions in the PDF run {firsts[:8]}..., not 1..{len(order)}")
gate("GP-8", not f8, f"{len(ents)} appendix references, first cited in order 1..{len(order)} across Methods, Results, Figures and Tables; {f8[:3]}")

# ---------------- GP-9 author metadata on every generated document --------------------------------------------------------
from docx import Document
f9 = []
for r in sorted(walk):
    p = os.path.join(PKG, r)
    if r.endswith(".docx"):
        cp = Document(p).core_properties
        if cp.author != AUTHOR or cp.last_modified_by != AUTHOR or (cp.comments or "").strip():
            f9.append(r)
    elif r.endswith(".pdf"):
        md = fitz.open(p).metadata
        if md.get("author") != AUTHOR or not (md.get("creator") or "").startswith(AUTHOR):
            f9.append(r)
    elif r.endswith(".xlsx"):
        if openpyxl.load_workbook(p, read_only=True).properties.creator != AUTHOR:
            f9.append(r)
gate("GP-9", not f9, f"docx/pdf/xlsx author {AUTHOR!r} in every package file; wrong {f9}")

# ---------------- GP-10 the title is identical on every surface ------------------------------------------------------------
def docx_paras(p):
    d = Document(p)
    out = [x.text for x in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            out += [c.text for c in row.cells]
    return out


mpar = next(x for x in docx_paras(os.path.join(PKG, "01_manuscript", "CKM_Paper4_eBioMedicine_manuscript.docx")) if x.strip())
surf = {"manuscript first paragraph": " ".join(mpar.split()) == TITLE,
        "appendix title page": TITLE in " ".join(PT[0].split()),
        "appendix metadata subject": D.metadata.get("subject") == TITLE,
        "letter .md": TITLE in " ".join(rd(os.path.join(PKG, "05_covering_letter", "COVERING_LETTER_EBIOM.md")).split()),
        "letter .docx": TITLE in " ".join(" ".join(docx_paras(os.path.join(PKG, "05_covering_letter", "Covering_letter_DRAFT.docx"))).split()),
        "letter core title": Document(os.path.join(PKG, "05_covering_letter", "Covering_letter_DRAFT.docx")).core_properties.title == TITLE,
        "STROBE core title": Document(os.path.join(PKG, "04_checklist", "STROBE_MR_checklist.docx")).core_properties.title.endswith(TITLE),
        "README": TITLE in " ".join(readme.split()),
        "workbook subject": openpyxl.load_workbook(os.path.join(PKG, "06_deposit_copy", "Supplementary_Tables_S1-S26.xlsx"), read_only=True).properties.subject == TITLE + " — Supplementary Tables"}
gate("GP-10", all(surf.values()), f"Title A on {sum(surf.values())} of {len(surf)} surfaces; differing {[k for k, v in surf.items() if not v]}")

# ---------------- GP-11 covering letter: one page (Word), the author's fields, numbers from the Abstract --------------------
lt = rd(os.path.join(PKG, "05_covering_letter", "COVERING_LETTER_EBIOM.md"))
lbody = clean(lt).replace("·", ".")
wj = json.load(open(WORDJSON, encoding="utf-8")) if os.path.exists(WORDJSON) else {}
ldocx = os.path.join(PKG, "05_covering_letter", "Covering_letter_DRAFT.docx")
w_ok = wj.get("letter_md5") == md5(ldocx) and wj.get("letter_pages") == 1
# IR1e (author decision 2026-12-24): the fields are FILLED; the gate asserts the decided values and that no square-bracket
# placeholder survives (markdown links '[text](url)' excepted). The retired form asserted the placeholders were present.
_left = re.findall(r"\[[^\]\n]*\](?!\()", lbody)
fields = (not _left and all(x in lbody for x in ("24 December 2026", "The Editors, *eBioMedicine*", "Dear Editors,",
                                                 "Preprint: This manuscript has not been posted as a preprint.", "Related papers: None.")))
banned = re.findall(r"desk|reject|Cardiovascular Diabetology|Additional file|Research Insights|Collection", lbody, flags=re.I)
abstract = rd(os.path.join(FIG, "ABSTRACT.md"))
scan = re.sub(r"\b24 December 2026\b|10\.5281/zenodo\.\d+|ORCID [\d-]+X?|\b\d{5}\b|[\w.]+@[\w.]+|version \d+\.\d+ of the deposit|Tables S1–S26|STROBE-MR", "", lbody)
nums = re.findall(r"\d+(?:\.\d+)?", scan)
lost = [n for n in nums if not re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d])", abstract)]
gate("GP-11", w_ok and fields and not banned and nums and not lost,
     f"Word pages {wj.get('letter_pages')} (md5 match {wj.get('letter_md5') == md5(ldocx)}); author fields filled {fields} (placeholders left {_left}); banned {banned}; "
     f"{len(nums)} numbers, not in the Abstract {lost}")

# ---------------- GP-12 provenance: data files the appendix was built from are the current ones --------------------------
cur = {os.path.basename(p): md5(p) for p in [os.path.join(FIG, f) for f in ("SUPPL_METHODS.md", "SUPPL_RESULTS.md", "SUPPL_FIGURES.md",
       "SUPPL_REFERENCES.md", "REFERENCES_MASTER.md", "FRONT_MATTER.md")] + [os.path.join(FIG, f"SupplFig{i}.pdf") for i in range(1, 11)]
       + [LP.SUPP_TABLES_SRC, os.path.join(SCR, "build_appendix_pdf.py")]}
stale = [k for k, v in cur.items() if log["inputs"].get(k) != v] + ([] if log["md5"] == md5(APPX) else ["appendix md5"])
lsrc = os.path.join(FIG, "COVERING_LETTER_EBIOM.md")
stale += [] if os.path.getmtime(os.path.join(MAN, "Covering_letter_ebiom.docx")) >= os.path.getmtime(lsrc) else ["letter docx older than its .md"]
stale += [] if os.path.getmtime(os.path.join(MAN, "STROBE_MR_checklist_ebiom.docx")) >= os.path.getmtime(os.path.join(FIG, "STROBE_MR_CHECKLIST.md")) else ["STROBE docx older than its .md"]
gate("GP-12", not stale, f"appendix built from the current {len(cur)} inputs (md5, from its build log); letter and STROBE .docx newer than their .md; stale {stale}")

def text_of(p):
    if p.endswith((".md", ".txt", ".json", ".csv")) or os.path.basename(p).startswith("."):
        return rd(p)
    if p.endswith(".docx"):
        return "\n".join(docx_paras(p))
    if p.endswith(".pdf"):
        return "".join(x.get_text() for x in fitz.open(p))
    if p.endswith(".xlsx"):
        w_ = openpyxl.load_workbook(p, read_only=True)
        return "\n".join(str(v) for s in w_.worksheets for r in s.iter_rows(values_only=True) for v in r if v is not None) + "\n" + "\n".join(w_.sheetnames)
    return None


# ---------------- GP-14 dialect and journal residues: no "randomization", no "Additional file N" (author decision 2026-12-23) --
# Over every manuscript and supplementary SOURCE the package is built from, and every built file in the package. Titles of
# cited works stay as published: the reference lists are excluded (SUPPL_REFERENCES/REFERENCES_MASTER are not scanned; the
# appendix's References pages and the docx's References section are cut), and the guideline name "... using Mendelian
# Randomization" (STROBE-MR) is allowed as a phrase.
SRC14 = ["FRONT_MATTER.md", "ABSTRACT.md", "RESEARCH_IN_CONTEXT.md", "INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md",
         "FIGURE_LEGENDS.md", "TABLES.md", "SUPPL_METHODS.md", "SUPPL_RESULTS.md", "SUPPL_FIGURES.md", "STROBE_MR_CHECKLIST.md",
         "COVERING_LETTER_EBIOM.md"]
RX14 = re.compile(r"randomization|Additional file \d", re.I)
# ... and the literature-search query of Research in context, quoted as it was run ("mendelian randomization" is a search term)
OK14 = re.compile(r"Epidemiology [Uu]sing Mendelian Randomization|query was\s+\(\"mendelian\s+randomization\"")
f14, n14 = [], 0
def scan14(name, t):
    global n14
    n14 += 1
    for m in RX14.finditer(OK14.sub("#", t)):
        f14.append(f"{name}: {' '.join(OK14.sub('#', t)[max(0, m.start() - 40):m.end() + 20].split())!r}")
RX14REF = re.compile(r"Additional file \d|VERIFIED|PMID located|\|\s*\d{6,9}\s*\|", re.I)
n14ref = [0]
def scan14ref(name, t):
    n14ref[0] += 1
    for m in RX14REF.finditer(t):
        f14.append(f"{name}: {' '.join(t[max(0, m.start() - 40):m.end() + 20].split())!r}")
for f in SRC14:
    scan14("source " + f, rd(os.path.join(FIG, f)))
for r in sorted(walk):
    p_ = os.path.join(PKG, r)
    if r.endswith(".pdf") and "03_appendix" in r:
        t_ = "".join(D[k].get_text() for k in range(P["ref"] - 1))
        scan14ref(r + " (references)", "".join(D[k].get_text() for k in range(P["ref"] - 1, len(D))))
    elif r.endswith(".docx") and "01_manuscript" in r:
        ps = docx_paras(p_)
        i0 = max(i for i, x in enumerate(ps) if x.strip() == "References"); i1 = next(i for i, x in enumerate(ps) if x.strip() == "Figure legends")
        assert i1 > i0 + 10, "docx References section not found"
        t_ = "\n".join(ps[:i0] + ps[i1:])
        scan14ref(r + " (references)", "\n".join(ps[i0:i1]))
    else:
        t_ = text_of(p_)
    if t_ is not None:
        scan14(r, t_)
probe14 = bool(RX14.search("Mendelian randomization")) and bool(RX14.search("Additional file 4"))
gate("GP-14", probe14 and n14 >= len(SRC14) + 14 and n14ref[0] == 2 and not f14,
     f"{n14} texts scanned ({len(SRC14)} sources + package files) + {n14ref[0]} reference lists (scanned for journal residue and raw table cells; titles keep their spelling); STROBE-MR name allowed; hits {len(f14)} {f14[:4]}")

# ---------------- GP-15 legend titles keep with their legend body in Word's layout (VERIFY_END m4) ----------------------
mdoc = os.path.join(PKG, "01_manuscript", "CKM_Paper4_eBioMedicine_manuscript.docx")
lg = wj.get("legend_pages", [])
split_ = [x for x in lg if x[1] != x[2]]
gate("GP-15", wj.get("manuscript_md5") == md5(mdoc) and len(lg) >= 1 and not split_,
     f"Word: {len(lg)} legend titles, each on the page of its body: split {split_}; Word read the shipped docx (md5 match {wj.get('manuscript_md5') == md5(mdoc)})")

# ---------------- GP-16 no figure text runs off the page, in either twin (VERIFY_MINOR4 a: the Figure 2c axis title lost its ')')
# PDF: every non-blank text span's bbox (PyMuPDF) must lie at least 0.5 pt inside the page rectangle. PNG: the outermost two pixel
# columns and rows must carry no ink (< 200 grey), since the PNG is rasterised from the PDF and clipped text reaches the edge.
# Liveness: each PDF must yield at least 50 spans, so a blind reader cannot pass.
from PIL import Image as _Img
f16, n16 = [], []
for i in range(1, 6):
    pp = os.path.join(PKG, "02_figures", f"Figure{i}.pdf")
    d16 = fitz.open(pp); pg16 = d16[0]; R16 = pg16.rect; k = 0
    for b in pg16.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if not s["text"].strip():
                    continue
                k += 1; x0, y0, x1, y1 = s["bbox"]
                mg = min(x0 - R16.x0, R16.x1 - x1, y0 - R16.y0, R16.y1 - y1)
                if mg < 0.5:
                    f16.append(f"Figure{i}.pdf: {s['text'][:40]!r} {mg:.1f} pt from the page edge")
    d16.close(); n16.append(k)
    im = _Img.open(pp[:-4] + ".png").convert("L"); W, H = im.size; px = im.load()
    edge = [(x, y) for x in (0, 1, W - 2, W - 1) for y in range(H) if px[x, y] < 200] + \
           [(x, y) for y in (0, 1, H - 2, H - 1) for x in range(W) if px[x, y] < 200]
    if edge:
        f16.append(f"Figure{i}.png: {len(edge)} ink pixels on the outer two columns/rows, e.g. {edge[0]}")
gate("GP-16", min(n16) >= 50 and not f16,
     f"text spans per figure PDF {n16} (each >= 0.5 pt inside the page); PNG outer edges ink-free; failures {len(f16)} {f16[:3]}")

# ---------------- GP-13 privacy, run last over EVERY file in the package ----------------------------------------------------
# "gate" is a defined term of the pathway models (the instrument-strength gate of Supplementary Methods 23-25, Table S24's gate
# columns and sheet S25_LV_remodelling_gate); "round-2" is the Neale UK Biobank release name. Each allowance is a PHRASE.
# In the appendix and the deposited workbook only, "gate" is the defined analysis term of the pathway models (Supplementary
# Methods 23-25: the instrument-strength gate, the remodelling gate); it is allowed there, by file, and counted.
ALLOW_IN = {"03_appendix/CKM_Paper4_eBioMedicine_appendix.pdf": [r"\bgate[sd]?\b", r"\bprimary-gate\b"],
            "06_deposit_copy/Supplementary_Tables_S1-S26.xlsx": [r"\bgate[sd]?\b", r"\bprimary-gate\b", r"remodelling_gate"]}
ALLOW = [r"Neale Lab(?: UK Biobank)?,? round[- ]2", r"Neale Lab\. UK Biobank GWAS results, round 2", r"\blead rs\d+", r"\bgate[- ]?F\b", r"\bF[- ]gate\b", r"remodelling[ _]gate", r"\bthe gate\b", r"\bgate (?:decision|rule|failed|passed|fails|passes|columns?|labels?)\b",
         r"\bgates\b(?= (?:on|for|were|are))", r"\bPart B gate\b", r"\bround-2\b", r"\bgated\b", r"primary model's gate"]
BAD = [(r"[A-Za-z]:[\\/]Users[\\/]|/c/Users/|\\Users\\", "absolute path"),
       (r"\b(?:verifier|verifiers|brief|briefs|round|rounds|gate|gates|lead)\b", "workflow word"),
       (r"(?-i:\bP3[ab]\b|\bDEVIATIONS\b|\bprespec\b|\bF18\b|\bH\d{1,2}\b|\b[BFI]\d{1,2}\b|NOT b_m|\bb_m\b)", "internal label"),
       (r"\bshipped\b|pre-fallback|known-answer|not confirmed verbatim|(?-i:VERIFIED)|PMID located|none supplied|\|\s*\d{6,9}\s*\|", "workflow or raw-table text")]
f13, nfiles, nchars, allowed = [], 0, 0, {}
for r in sorted(walk):
    t = text_of(os.path.join(PKG, r))
    if t is None:
        continue
    nfiles += 1; nchars += len(t)
    masked = t
    for a in ALLOW + ALLOW_IN.get(r, []):
        for m in re.finditer(a, masked, flags=re.I):
            allowed[a] = allowed.get(a, 0) + 1
        masked = re.sub(a, lambda m: "#" * len(m.group(0)), masked, flags=re.I)
    for pat, why in BAD:
        for m in re.finditer(pat, masked, flags=re.I):
            # "lead" as a verb or noun of the science (lead variant, lead to) is not workflow vocabulary
            if why == "workflow word" and m.group(0).lower() == "lead" and re.match(r"\s+(?:to|variant|SNP|SNPs|variants)\b", masked[m.end():m.end() + 10], flags=re.I):
                continue
            f13.append(f"{r}: {why} {' '.join(masked[max(0, m.start() - 40):m.end() + 30].split())!r}")
gate("GP-13", nfiles == len([w for w in walk if not w.endswith(".png")]) and nchars > 100000 and not f13,
     f"{nfiles} files scanned ({nchars} characters; PNG images have no text layer); allowances used {allowed}; hits {len(f13)} {f13[:4]}")

nf = sum(1 for _, ok, _ in RES if not ok)
print(f"gate_package_ebiom: {len(RES) - nf} PASS, {nf} FAIL")
sys.exit(1 if nf else 0)
