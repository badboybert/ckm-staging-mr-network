# -*- coding: utf-8 -*-
"""Assemble the CKM Paper 4 Supplementary Tables workbook from the verified results/ CSVs.
Each sheet is a faithful, human-readable rendering of one results file (renamed columns +
rounding only; no re-computation). Author metadata = Bertrand Chin-Ming Tan (global rule 8).

Run:  python scripts/build_supp_tables.py
Out:  manuscript/Supplementary_Tables.xlsx

S1 (data sources) and S12 (UKB-free sensitivity) are appended by later blocks once the
reference-bibliography and sensitivity-pass agents deliver; the DATA-DRIVEN sheets below
(S2-S11) are complete now."""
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

import os, csv, io, re, math, statistics
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

BASE = P4_BASE
RES  = os.path.join(BASE, "results")
OUT  = os.path.join(BASE, "manuscript")
os.makedirs(OUT, exist_ok=True)

# Taiwan Biobank waist comparator (2026-09-28). False drops, in one place: the Taiwan Biobank row of
# Table S1 and the Taiwan Biobank clause of the S1 note; the two KoGES_DM->TWB_WAIST rows of the S8
# robust-estimator block, the Taiwan Biobank wording of that block's title and the S8 note sentence on
# the comparator's standard errors; the read of triangulation_summary.txt (used only for those rows);
# and that file's name in the Contents source list for S8. True restores all of them. The value is read
# from lib_package, the one switch the deposit and package builders also read (2026-09-28).
from lib_package import INCLUDE_TWB, EAS_MVMR_TABLE, mvmr_ivw_normal_p
_S23_SHEET = f"S{EAS_MVMR_TABLE}_EAS_conditional_HF"       # A3.7: the sheet that holds the East Asian multivariable fits; its number is lib_package's one constant

# ---------- styling ----------
# Every font is named, so wrapped-text line counts (and the row heights derived from them below) do
# not depend on whichever face a spreadsheet program substitutes for an unnamed font (2026-09-28).
FONT_NAME = "Calibri"
CAP_FILL  = PatternFill("solid", fgColor="1F3864")     # dark navy
HDR_FILL  = PatternFill("solid", fgColor="D9E1F2")     # light blue
CAP_FONT  = Font(name=FONT_NAME, bold=True, color="FFFFFF", size=11)
HDR_FONT  = Font(name=FONT_NAME, bold=True, size=10)
DATA_FONT = Font(name=FONT_NAME, size=9)
NOTE_FONT = Font(name=FONT_NAME, italic=True, size=9, color="595959")
THIN      = Side(style="thin", color="BFBFBF")
BORDER    = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
# Text cells wrap inside their column and sit at the top of the row; their rows carry no fixed height,
# so the spreadsheet program sizes each row to its wrapped text on opening (2026-09-28).
TEXT_ALIGN = Alignment(wrap_text=True, vertical="top")
NUM_ALIGN  = Alignment(horizontal="center", vertical="top")

# A P value that underflowed to exactly 0 in double precision is displayed as this bound, never as
# 0.00E+00. Every such P in these tables (TwoSampleMR IVW / weighted median / Steiger / Cochran Q) is
# computed directly as a tail probability (pnorm(-|z|), pchisq(lower.tail = FALSE)), not as 1 - CDF, so
# its smallest non-zero output is below 1e-300 and a zero means the true value is below 1e-300
# (2026-09-28).
P_UNDERFLOW = "<1E-300"
# A P value below the smallest normal double (about 2.2e-308) is a subnormal: a spreadsheet program cannot
# store it and shows 0.00E+00. Such a P is displayed as the same bound, and the sheet note then says that
# the bound covers subnormal values as well as exact zeros (2026-09-28).
import sys as _sys
P_SUBNORMAL = _sys.float_info.min


def logical(v):
    """One spelling for logical values across the workbook: the CSVs mix Python True/False with R
    TRUE/FALSE, sometimes within one column (2026-09-28)."""
    if isinstance(v, str) and v.strip().upper() in ("TRUE", "FALSE"):
        return v.strip().upper()
    return v

def to_num(x):
    if x is None: return None
    s = str(x).strip()
    if s in ("", "NA", "NaN", "nan", "None"): return None
    try:
        return float(s)
    except ValueError:
        return s  # keep strings like "<0.001", "TRUE"

def read_csv(fname):
    with open(os.path.join(RES, fname), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def read_csv_at(path):
    """Read a CSV by absolute path (figure-data files live outside results/)."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

_SUP = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")
def _sci(v, sig=2):
    """Format a P-value as 'm × 10⁻ⁿ' for a caption, from the stored value — never hand-typed."""
    x = float(v)
    if x == 0:
        return "0"
    e = math.floor(math.log10(abs(x)))
    m = round(x / (10 ** e), sig - 1)
    if m >= 10:                      # rounding can push 9.97 -> 10.0
        m, e = m / 10, e + 1
    ms = ("%g" % m)
    return (ms + " × 10" + str(e).translate(_SUP)) if e else ms

def typeset(v):
    """Typeset an ASCII edge key for display: "BMI->CAD" -> "BMI→CAD".

    Round 4 (T2-14) named the ASCII arrows on four supplementary FIGURES. The same notation was
    also in 259 cells of this workbook, which is Additional file 3 and is read as a table by
    reviewers. The machine-readable copies of these data keep the ASCII key: they ship separately
    in Additional file 5, and nothing joins on a workbook cell. One implementation, applied at the
    single point where every sheet writes a cell, so a new sheet cannot reintroduce the class.
    """
    return _re_disp.sub("→", v) if isinstance(v, str) else v

import re as _re_mod
_re_disp = _re_mod.compile(r"(?<=[A-Za-z0-9])->(?=[A-Za-z0-9])")


COL_W = 13.5          # the width every data column is set to, below
COL_W_A = 16          # column A is wider
CHARS_PER_UNIT = 1.0  # openpyxl column width is ~1 character per unit at the default font
# Line pitch of wrapped text as the spreadsheet program lays it out, in points per line, for the
# 11-pt bold caption font (15.75 pt, Excel's own AutoFit pitch), the 9-pt note font and the 10-pt
# bold header font (2026-09-28).
PT_PER_LINE = 15.75
PT_PER_LINE_NOTE = 12.0
PT_PER_LINE_HDR = 14.25


def wrap_lines(text, cap):
    """Number of lines a greedy word wrap of `text` at `cap` characters per line produces. A word
    longer than the line is broken across lines, as the spreadsheet program does."""
    cap = max(1, int(cap))
    n = 0
    for para in str(text).split("\n"):
        n += 1
        used = 0
        for w in para.split():
            L = len(w)
            if used == 0:
                while L > cap:
                    n += 1; L -= cap
                used = L
            elif used + 1 + L <= cap:
                used += 1 + L
            else:
                n += 1
                while L > cap:
                    n += 1; L -= cap
                used = L
    return n


def header_height(labels_widths, floor=28.0):
    """Row height that fits every wrapped header label in its own column: the line count of the
    longest-wrapping label at the header pitch, never below 28 pt (2026-09-28)."""
    lines = max([1] + [wrap_lines(lab, (w - 1.0) * 1.05) for lab, w in labels_widths if lab])
    return max(floor, lines * PT_PER_LINE_HDR + 4.0)


def cap_height(text, ncol, pt=PT_PER_LINE, floor=30.0, usable=None, cpu=CHARS_PER_UNIT):
    """Row height that actually fits a wrapped caption across a merged row.

    Round 5 (M4). Every caption row was pinned at 30 pt, which fits two lines. Captions here run to
    1,000+ characters, so the long ones were visibly CLIPPED in the shipped workbook — S14, S17, S18
    and S21 among them — and the workbook is Additional file 3, a published record. A fixed height is
    a hand-maintained constant standing in for a computed one: it was right for the captions that
    existed when it was typed and wrong for every one written since. Derive it instead.

    `usable` is the merged width in openpyxl column units; pass it when the sheet does not use the
    default widths (the Contents sheet is 8/62/46, not 16/13.5/13.5, and assuming the default
    under-counted its width by two thirds and left it the only clipped row in the book).
    """
    if usable is None:
        usable = COL_W_A + COL_W * max(0, ncol - 1)
    per_line = max(20.0, usable * cpu)
    # greedy word wrap, which never counts fewer lines than the character count alone (2026-09-28)
    lines = max(1, math.ceil(len(str(text)) / per_line), wrap_lines(text, per_line))
    return max(floor, lines * pt + 6.0)


# Characters per column-width unit for the 9-pt note font; the 11-pt caption font uses CHARS_PER_UNIT.
CHARS_PER_UNIT_NOTE = 1.15


def refit_heights(ws, contents=False):
    """Set every merged caption / block-title / note row and every header row from the sheet's FINAL
    column widths (2026-09-28). Several sheets widen their columns after write_sheet returns, so a
    height computed inside write_sheet from the default widths did not match the sheet as shipped.
    Data rows are left without a fixed height: their text cells wrap, and the spreadsheet program sizes
    those rows on opening."""
    def _w(ci):
        return ws.column_dimensions[get_column_letter(ci)].width or 13.0
    for mr in ws.merged_cells.ranges:
        if mr.min_row != mr.max_row:
            continue
        r = mr.min_row
        c = ws.cell(r, mr.min_col)
        if c.value is None:
            continue
        usable = sum(_w(ci) for ci in range(mr.min_col, mr.max_col + 1))
        big = (c.font.sz or 11) >= 11
        if big:
            floor = (44.0 if contents else 30.0) if r == 1 else 18.0
            ws.row_dimensions[r].height = cap_height(c.value, 0, pt=PT_PER_LINE, floor=floor,
                                                     usable=usable, cpu=CHARS_PER_UNIT)
        else:
            ws.row_dimensions[r].height = cap_height(c.value, 0, pt=PT_PER_LINE_NOTE, floor=14.0,
                                                     usable=usable, cpu=CHARS_PER_UNIT_NOTE)
    for row in ws.iter_rows():
        hdr = [(c.value, _w(c.column)) for c in row
               if c.fill is not None and c.fill.fgColor is not None and c.fill.fgColor.rgb in ("00D9E1F2", "FFD9E1F2", "D9E1F2")
               and isinstance(c.value, str)]
        if hdr:
            ws.row_dimensions[row[0].row].height = header_height(hdr)


def bh_q(pvals):
    """Benjamini-Hochberg adjusted P (q) for a list of P-values, preserving input order.

    Methods and Supplementary Methods 3 both promise "a Benjamini-Hochberg FDR computed over the
    same 132-edge table is provided as a supplement"; nothing in the workbook carried one, so the
    supplement the Methods point at did not exist. Computed here from the sheet's OWN IVW P column,
    so the family is exactly the table the reader is looking at. scipy is the reference
    implementation; the closed-form BH step-up below is the fallback and is asserted to agree with
    it when both are available."""
    idx = [i for i, p in enumerate(pvals) if isinstance(p, float)]
    ps = [pvals[i] for i in idx]
    m = len(ps)
    out = [None] * len(pvals)
    if m == 0:
        return out, 0
    order = sorted(range(m), key=lambda k: ps[k])
    q = [0.0] * m
    prev = 1.0
    for rank, k in enumerate(reversed(order), 1):        # step-up from the largest P
        val = min(prev, ps[k] * m / (m - rank + 1))
        q[k] = val
        prev = val
    try:
        from scipy.stats import false_discovery_control
        ref = list(false_discovery_control(ps, method="bh"))
        assert max(abs(a - b) for a, b in zip(q, ref)) < 1e-12, \
            "BH fallback disagrees with scipy.stats.false_discovery_control"
        q = ref
    except ImportError:
        pass
    for i, k in zip(idx, range(m)):
        out[i] = q[k]
    return out, m


def write_sheet(wb, name, caption, cols, rows, note=None, blocks=None):
    """cols = list of (src_key, display_name, kind) where kind in {b,bsci,se,p,int,str}.
    number formats: b=0.0000, bsci=0.00E+00, se=0.0000, p=0.00E+00, int=0, str=general.

    `blocks` appends one or more clearly separated sub-tables BELOW the main data and ABOVE the
    note, each as (title, [(display_name, kind), ...], [[value, ...], ...]). Three sheets cite an
    analysis the sheet did not contain (S8's robust-estimator suite, S17's between-subtype
    heterogeneity test, S7b's East-Asian staging result); one implementation serves all three so a
    fourth cannot invent a fourth layout."""
    caption = typeset(caption)
    note = typeset(note) if note else note
    ws = wb.create_sheet(name)
    ncol = len(cols)
    # Row heights for the caption, block titles, headers and note are set by refit_heights() from
    # the sheet's final column widths, just before the workbook is saved.
    # caption
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncol)
    c = ws.cell(1, 1, caption); c.fill = CAP_FILL; c.font = CAP_FONT
    c.alignment = Alignment(wrap_text=True, vertical="center")
    # header
    for j, (_, disp, _) in enumerate(cols, 1):
        h = ws.cell(2, j, disp); h.fill = HDR_FILL; h.font = HDR_FONT
        h.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        h.border = BORDER
    # data
    # "bsci" is an estimate shown in scientific notation: an Egger intercept is often below 5e-5, which
    # the fixed four-decimal format would print as 0.0000 (2026-09-28).
    fmt = {"b": "0.0000", "bsci": "0.00E+00", "se": "0.0000", "p": "0.00E+00", "int": "0", "str": None}
    underflow = []                               # display names of columns holding an underflowed P
    subnormal = []                               # the subset whose value was subnormal rather than zero

    def put(i, j, raw, kind, disp):
        v = logical(typeset(to_num(raw)))
        if kind == "p" and isinstance(v, float) and abs(v) < P_SUBNORMAL:
            if v != 0.0:
                subnormal.append(disp)
            v = P_UNDERFLOW
            underflow.append(disp)
        cell = ws.cell(i, j, v)
        cell.border = BORDER
        cell.font = DATA_FONT
        if isinstance(v, float) and fmt[kind]:
            cell.number_format = fmt[kind]
        if kind in ("b", "bsci", "se", "p", "int"):
            cell.alignment = (Alignment(horizontal="center", vertical="top", wrap_text=True)
                              if isinstance(v, str) else NUM_ALIGN)
        elif isinstance(v, str):
            cell.alignment = TEXT_ALIGN
        else:
            cell.alignment = Alignment(vertical="top")

    for i, r in enumerate(rows, 3):
        for j, (key, disp, kind) in enumerate(cols, 1):
            put(i, j, r.get(key), kind, disp)
    # appended sub-tables (see `blocks` above)
    r = 3 + len(rows) - 1
    for btitle, bcols, brows in (blocks or []):
        r += 2                                   # one blank spacer row separates the blocks
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
        bt = ws.cell(r, 1, typeset(btitle)); bt.fill = CAP_FILL; bt.font = CAP_FONT
        bt.alignment = Alignment(wrap_text=True, vertical="center")
        r += 1
        for j, (disp, _) in enumerate(bcols, 1):
            h = ws.cell(r, j, disp); h.fill = HDR_FILL; h.font = HDR_FONT
            h.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
            h.border = BORDER
        for brow in brows:
            r += 1
            for j, (v, (disp, kind)) in enumerate(zip(brow, bcols), 1):
                put(r, j, v, kind, disp)
    # One sentence explains the underflow bound wherever it is displayed (2026-09-28). The bound holds
    # for P values only: a Benjamini-Hochberg q is m·P(j)/j at some rank j, so a zero q is bounded by
    # the sheet that computes it (see S2), never by this one.
    if underflow:
        assert not any("(q)" in d for d in underflow), \
            f"{name}: a zero q value reached the P underflow bound {P_UNDERFLOW}, which does not bound a q value"
        if subnormal:
            uf = (f"A P value shown as {P_UNDERFLOW} underflowed in double-precision arithmetic, either to "
                  f"exactly zero or to a subnormal value below {_sci(P_SUBNORMAL)} that a spreadsheet cannot "
                  f"store; its true value lies below 1 × 10⁻³⁰⁰, and it is reported as that bound rather "
                  f"than as zero.")
        else:
            uf = (f"A P value shown as {P_UNDERFLOW} underflowed to exactly zero in double-precision "
                  f"arithmetic; its true value lies below 1 × 10⁻³⁰⁰, and it is reported as that bound "
                  f"rather than as zero.")
        note = (note.rstrip() + " " + uf) if note else uf
    # note row
    if note:
        nr = r + 2
        ws.merge_cells(start_row=nr, start_column=1, end_row=nr, end_column=ncol)
        nc = ws.cell(nr, 1, note); nc.font = NOTE_FONT
        nc.alignment = Alignment(wrap_text=True, vertical="top")
    # widths
    for j in range(1, ncol + 1):
        ws.column_dimensions[get_column_letter(j)].width = 13.5
    ws.column_dimensions["A"].width = 16
    # A column is widened (up to 28) to hold its longest single word, so wrapped text and headers
    # break between words rather than inside one (2026-09-28).
    _merged = {(rr, cc) for mr in ws.merged_cells.ranges
               for rr in range(mr.min_row, mr.max_row + 1) for cc in range(mr.min_col, mr.max_col + 1)}
    for j in range(1, ncol + 1):
        longest = 0.0
        for rr in range(2, ws.max_row + 1):
            cv = ws.cell(rr, j).value
            if (rr, j) in _merged or not isinstance(cv, str):
                continue
            scale = 1.1 if ws.cell(rr, j).font.b else 1.0
            longest = max([longest] + [len(t) * scale for t in re.split(r"\s+|(?<=[-/])", cv) if t])
        col = ws.column_dimensions[get_column_letter(j)]
        col.width = max(col.width, min(28.0, round(longest + 2.0, 1)))
    ws.freeze_panes = "A3"
    return ws

wb = openpyxl.Workbook()
wb.remove(wb.active)

# ---------- Contents sheet ----------
toc = wb.create_sheet("Contents")
toc.merge_cells("A1:C1")
# Read the title from the ONE place it is authored. Retyping it here is how this cell came to ship
# an older wording than the seven other places that carry the canonical title.
import re as _re
_front = open(os.path.join(BASE, "figures", "FRONT_MATTER.md"), encoding="utf-8").read()
_mt = _re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", _front, flags=_re.S)
assert _mt, "could not read the canonical title from FRONT_MATTER.md"
CANON_TITLE = " ".join(_mt.group(1).split())
tc = toc.cell(1, 1, f"{CANON_TITLE} — Supplementary Tables")
tc.fill = CAP_FILL; tc.font = CAP_FONT; tc.alignment = Alignment(wrap_text=True, vertical="center")
# The Contents title is built here rather than through write_sheet; its height, like every sheet's,
# is set by refit_heights() from this sheet's own column widths (8 + 62 + 46) before saving.
# Round 4 (T2-10): this column used to be headed "Source (results/)" — a directory in OUR build tree
# that no reader has. The filenames themselves are fine and useful: they name artifacts in the
# deposited analysis repository, which the Code availability statement points at. Only the location
# was a production note. Gate F15 bans any directory-qualified build path in reader-facing text.
for j, h in enumerate(["Table", "Title", "Source file (deposited analysis repository)"], 1):
    x = toc.cell(2, j, h); x.fill = HDR_FILL; x.font = HDR_FONT
    x.alignment = Alignment(wrap_text=True, vertical="center")
# Round 7 (C103): this list is keyed by the WORKSHEET it describes, and the assertion at the
# bottom of this script refuses to save a workbook whose data sheets and Contents rows disagree.
# The hand-maintained version shipped 26 entries for 28 data sheets — S11b had no line at all and
# the two S7 sheets shared one — because nothing compared the list to the book it indexes.
# Column C names bare artifact filenames only (Gate F15 bans directory-qualified build paths).
TOC = [
    # Journal-facing wording for the two rows that are not a single result file (2026-09-28).
    ("S1_data_sources", "S1", "GWAS data sources (accessions, ancestry, sample size, reference)",
     "compiled from the cited GWAS releases; each row gives the accession or distribution route"),
    ("S2_EUR_network", "S2", "Full European bidirectional MR network (132 directed edges), with Benjamini-Hochberg FDR", "forward_local_edges.csv / sbp_strict_pleiotropy.csv / steiger_sbp_strict.csv"),
    ("S3_MVMR_cascade", "S3", "Multivariable MR: direct and total effects of each upstream exposure, conditional F under seven covariance settings, and SBP-source sensitivity blocks (Supplementary Methods 13)", "mvmr_cascade.csv / condF_v48.csv / sbp_unadj_fits.csv / sbp_unadj_shift.csv / sbp_unadj_alpha.csv / sbp_unadj_bmi_sbp.csv"),      # 2026-11-12 (review1112 1b, V4/V7)
    ("S3b_MVMR_robust", "S3b", "Multivariable MR robustness (orientation-based multivariable Egger; Q-minimisation with bootstrap intervals)", "mvmr_robust.csv / mvmr_robust_v48.csv"),
    ("S4_CAUSE", "S4", "CAUSE: correlated-pleiotropy vs causation (10 headline edges)", "cause_headline.csv"),
    ("S4b_CAUSE_negcontrol", "S4b", "CAUSE correlated-marker negative control (confounded lipid pairs)", "cause_negcontrol_pairs.csv"),
    ("S5_staging_ledger", "S5", "Reverse associations across stages, native scale (15 AHA transitions)", "staging_ledger_native.csv"),
    ("S5b_ledger_bound_sensitivity", "S5b", "Reverse-association classifications across negligibility thresholds", "staging_ledger_bound_sensitivity.csv"),
    ("S6_crossanc_edges", "S6", "Cross-ancestry EUR-vs-EAS edge comparison", "eur_vs_eas_comparison.csv"),
    ("S7_EAS_BBJ", "S7", "East Asian MR network, Biobank Japan", "network_eas_edges.csv"),
    ("S7_EAS_TPMI", "S7 (cont.)", "East Asian MR network, Taiwan Precision Medicine Initiative", "network_tpmi_full.csv"),
    ("S7b_EAS_meta", "S7b", "East Asian BBJ+TPMI inverse-variance meta-analysis, with the enumerated staging result", "network_eas_meta_fixed.csv / network_eas_meta_random.csv / staging_eas_meta_exact.csv"),   # file names in full (2026-09-28)
    ("S8_triangulation", "S8", "Population-vs-hospital T2D→BMI triangulation (KoGES), with the robust-estimator suite",
     "koges_triangulation.csv / h4_leandiabetes.txt" + (" / triangulation_summary.txt" if INCLUDE_TWB else "")),
    ("S9_ApoB_MVMR", "S9", "Atherogenic-axis / ApoB multivariable MR", "mvmr_apob.csv / mvmr_lipid_fulldensity.csv"),
    ("S10_standardised", "S10", "Cross-ancestry scale standardisation", "edges_standardised.csv"),
    ("S11_Steiger", "S11", "Liability-scale Steiger directionality for headline edges", "steiger_lor.csv"),
    ("S11b_PRESSO", "S11b", "MR-PRESSO across every Bonferroni-significant edge (tiered tests)", "mrpresso_all_edges.csv"),
    ("S12_UKBfree_sensitivity", "S12", "UK-Biobank-free outcome sensitivity analysis, with the refitted headline heart-failure model", "sensitivity_noukb_edges.csv / mvmr_hf_noukb.csv / mediation_noukb.csv"),
    ("S13_CKD_node", "S13", "Binary chronic-kidney-disease node (Wuttke 2019)", "network_ckd.csv"),
    ("S13b_kidney_crossancestry", "S13b", "Cross-ancestry kidney comparison: SBP and BMI to CKD in four designs, with the ancestry-interaction tests and the comparison with earlier East Asian estimates",
     "network_ckd.csv / renal_eas_primary.csv / network_tpmi_full.csv / network_crosscohort_bbj_tpmi.csv / renal_interaction.csv / renal_prior_comparison_v48.csv"),
    ("S14_overlap", "S14", "Sample-overlap structure (EUR UK Biobank; EAS designs)",
     "compiled from the cohort composition of the source GWAS in Table S1"),
    ("S15_scale_dictionary", "S15", "Cross-ancestry scale dictionary", "scale_dictionary.md"),
    ("S16_CAC_node", "S16", "Coronary-artery-calcium node (Kavousi 2023, stage 3)", "network_cac.csv"),
    ("S17_HF_subtypes", "S17", "All-aetiology heart-failure subtypes (Enzan 2025), with the between-subtype heterogeneity test", "network_hfsubtypes_allcause.csv / hf_subtype_heterogeneity.csv / subtype_cad_share.csv"),
    ("S18_WHRadjBMI", "S18", "Waist-to-hip ratio: WHRadjBMI and unadjusted WHR (Pulit 2019)", "network_whradjbmi.csv / network_whr_unadj_v48.csv"),
    ("S19_crosscohort", "S19", "Zero-overlap cross-cohort MR (BBJ instruments → TPMI outcomes)", "network_crosscohort_bbj_tpmi.csv"),
    ("S20_Steiger_margins", "S20", "Steiger direction margins for every staging-graph edge",
     "steiger_margin.csv / steiger_prevalence_40x.csv / steiger_network_exact.csv / steiger_margin_exact.csv / steiger_sbp_strict.csv"),
    ("S21_SBP_strict_primary", "S21", "Strict allele-compatible X→SBP primary analysis with position-only sensitivity comparison", "sbp_strict_mr.csv"),
    ("S22_degree_null_mixing", "S22", "Degree-preserving null: mixing diagnostics across chain lengths and seeds", "degree_null_mixing.csv"),
    (_S23_SHEET, f"S{EAS_MVMR_TABLE}", "Prespecified East Asian multivariable MR of heart failure on BMI, conditional on CAD and T2D liability, with sensitivity models", "mvmr_eas_hf.csv / mvmr_eas_hf_mediation.csv"),
]
for i, (_sheet, label, title, src) in enumerate(TOC, 3):
    toc.cell(i, 1, label).font = Font(name=FONT_NAME, bold=True, size=9)
    toc.cell(i, 2, typeset(title)).font = DATA_FONT
    toc.cell(i, 3, src).font = NOTE_FONT
    for _j in (1, 2, 3):
        toc.cell(i, _j).alignment = TEXT_ALIGN
toc.column_dimensions["A"].width = 8
toc.column_dimensions["B"].width = 62
toc.column_dimensions["C"].width = 46
toc.freeze_panes = "A3"

# ---------- S1: data sources ----------
# Round 7 (C045/C048). Every "—" accession and every UK-Biobank-INCLUSIVE case count in the
# UK-Biobank-FREE rows is resolved here, and the sample sizes for the sensitivity providers are
# DERIVED from the shipped files rather than copied from the source papers: the papers' counts
# describe the full release, the shipped files are the UKB-free subsets actually analysed.
def _noukb_n(tag):
    """(min, median, max, n_distinct) of the per-SNP N column across every harmonised outcome file
    written for one UKB-free provider. This is the sample size the analysis actually saw."""
    import glob, statistics
    vals = []
    for f in glob.glob(os.path.join(BASE, "data/harmonised_noukb", f"*_{tag}.outcome.tsv")):
        with io.open(f, encoding="utf-8") as fh:
            hdr = fh.readline().rstrip("\n").split("\t")
            if "N" not in hdr:
                continue
            i = hdr.index("N")
            for ln in fh:
                try:
                    vals.append(float(ln.rstrip("\n").split("\t")[i]))
                except (ValueError, IndexError):
                    pass
    assert vals, f"S1: no per-SNP N recovered for the {tag} UKB-free provider"
    return min(vals), statistics.median(vals), max(vals), len(set(vals))


def _vcf_sample_meta(fname):
    """TotalCases / TotalControls from a GWAS-VCF ##SAMPLE header line."""
    import gzip
    path = os.path.join(BASE, "data/uploads/eur_noukb", fname)
    with gzip.open(path, "rt", errors="replace") as f:
        for ln in f:
            if ln.startswith("##SAMPLE="):
                d = dict(kv.split("=", 1) for kv in ln.strip().rstrip(">").split("<", 1)[1].split(",")
                         if "=" in kv)
                return d
            if not ln.startswith("##"):
                break
    raise AssertionError(f"S1: no ##SAMPLE header in {fname}")


_HERMES_N = _noukb_n("HF_HERMES")
_MEGA_N   = _noukb_n("Stroke_MEGASTROKE")
_MAHAJAN_N = _noukb_n("T2D_Mahajan")
_FINNGEN_N = _noukb_n("CAD_FinnGen")
_CKDGEN_N  = _noukb_n("eGFR_CKDGen")
_MEGA_META = _vcf_sample_meta("Stroke_MEGASTROKE_ebi-a-GCST005838.vcf.gz")
_CKDGEN_META = _vcf_sample_meta("eGFR_CKDGen_ebi-a-GCST003372.vcf.gz")

_CARDIO_N = _noukb_n("CAD_CARDIoGRAM")


def _instrument_n(fname):
    """The single per-SNP N carried by a clumped instrument file (asserted to be constant)."""
    vals = set()
    with io.open(os.path.join(BASE, "data/instruments", fname), encoding="utf-8") as fh:
        hdr = fh.readline().rstrip("\n").split("\t"); i = hdr.index("N")
        for ln in fh:
            try:
                vals.add(int(float(ln.rstrip("\n").split("\t")[i])))
            except (ValueError, IndexError):
                pass
    assert len(vals) == 1, f"S1: {fname} does not carry a single N: {sorted(vals)}"
    return vals.pop()


def _koges_n():
    """KoGES sample size, read from the KoGES instrument files the analysis clumped."""
    import glob
    vals = set()
    for f in glob.glob(os.path.join(BASE, "data/instruments", "KoGES_*.eas.clumped.tsv")):
        with io.open(f, encoding="utf-8") as fh:
            hdr = fh.readline().rstrip("\n").split("\t"); i = hdr.index("N")
            for ln in fh:
                try:
                    vals.add(int(float(ln.rstrip("\n").split("\t")[i])))
                except (ValueError, IndexError):
                    pass
    assert len(vals) == 1, f"S1: KoGES instrument files disagree on N: {sorted(vals)}"
    return vals.pop()


_KOGES_N = _koges_n()


def _eas_cad_n():
    """Per-SNP N of the Biobank Japan coronary release, read from its clumped instrument file."""
    vals = set()
    with io.open(os.path.join(BASE, "data/instruments", "CAD.eas.clumped.tsv"), encoding="utf-8") as fh:
        hdr = fh.readline().rstrip("\n").split("\t"); i = hdr.index("N")
        for ln in fh:
            try:
                vals.add(int(float(ln.rstrip("\n").split("\t")[i])))
            except (ValueError, IndexError):
                pass
    assert len(vals) == 1, f"S1: BBJ CAD instruments disagree on N: {sorted(vals)}"
    return vals.pop()


_EAS_CAD_N = _eas_cad_n()

S1_COLS = [("trait","Trait","str"),("role","Role","str"),("anc","Ancestry","str"),
           ("cohort","Cohort / consortium","str"),("acc","Accession","str"),
           ("n","Sample size","str"),("build","Build","str"),("ref","Reference","str")]

# ---------------------------------------------------------------------------------------------
# Round-7 provenance: exposure sample sizes are READ from the instrument files, never typed. Each
# instrument row carries the N its loader assigned when it read the source GWAS, so this is the N
# the analysis used - which is the number Table S1 is for.
def _instr_ns(stem):
    """Every per-SNP N in data/instruments/<stem>.clumped.tsv, one per instrument.

    Distinct from _instrument_n() above, which takes a FILE NAME and returns a single count."""
    _f = os.path.join(BASE, "data", "instruments", f"{stem}.clumped.tsv")
    if not os.path.exists(_f):
        raise SystemExit(f"S1: no instrument file for {stem}")
    with io.open(_f, encoding="utf-8") as _fh:
        _h = _fh.readline().rstrip("\n").split("\t")
        _j = _h.index("N")
        _ns = []
        for _ln in _fh:
            _t = _ln.rstrip("\n").split("\t")
            if len(_t) > _j:
                try:
                    _ns.append(int(float(_t[_j])))
                except ValueError:
                    pass
    if not _ns:
        raise SystemExit(f"S1: instrument file for {stem} carries no sample size")
    return _ns

def _instr_n_stats(stem):
    """(median N, max N, n instruments, min N) over the instruments of one stem."""
    _ns = _instr_ns(stem)
    return statistics.median(_ns), max(_ns), len(_ns), min(_ns)

# An exposure sample-size cell prints the median and range of the instrument Ns (the median, not the
# most frequent value); every such cell is parsed back and checked after S1_ROWS (2026-09-28).
_N_CELLS = []                                    # (stem, printed cell) for every _n_cell call

def _med_n(med):
    """A median sample size in whole persons: the median of an even number of Ns can end in .5, which is
    rounded half up (2026-09-28)."""
    return int(math.floor(float(med) + 0.5))

def _n_cell(stem, note=""):
    _med, _max, _k, _min = _instr_n_stats(stem)
    _medtxt = f"{_med_n(_med):,}"
    _s = (f"{_max:,}" if _min == _max
          else f"per-SNP N of the instruments: median {_medtxt} (range {_min:,}–{_max:,})")
    _s += (f" {note}" if note else "")
    _N_CELLS.append((stem, _s))
    return _s

def _n_multi(stems):
    """One cell for a row covering several traits from one release, each with its own N.

    Accepts "stem" or ("label", "stem") so the cell names the TRAIT, not the instrument file. Every
    file must carry one constant N, so the single value printed is that file's sample size (2026-09-28)."""
    _out = []
    for _s in stems:
        _lab, _stem = _s if isinstance(_s, tuple) else (_s, _s)
        _med, _max, _k, _min = _instr_n_stats(_stem)
        assert _min == _max, f"S1 {_stem}: the instrument Ns vary ({_min:,}–{_max:,}), so one value cannot stand for them"
        _out.append(f"{_lab} {_max:,}")
    return "; ".join(_out)


# A row covering several traits whose instrument Ns vary prints each trait's median and range, in the same
# form as _n_cell; every such cell is parsed back and checked after S1_ROWS (2026-09-28).
_N_MULTI_CELLS = []                              # (stems, printed cell)

def _n_multi_range(stems):
    _out = []
    for _lab, _stem in stems:
        _med, _max, _k, _min = _instr_n_stats(_stem)
        _out.append(f"{_lab} {_med_n(_med):,} ({_min:,}–{_max:,})")
    _s = "per-SNP N of the instruments, median (range): " + "; ".join(_out)
    _N_MULTI_CELLS.append((stems, _s))
    return _s


def _tpmi_n(node):
    """The constant per-trait N of one TPMI GWAS: from its instrument file, or, for a trait with no
    genome-wide-significant variant (an empty instrument file), from the outcome rows the analysis
    extracted from it (cases plus controls for a binary trait). Where both exist they must agree
    (2026-09-28)."""
    import glob
    vals = set()
    for f in ([os.path.join(BASE, "data", "instruments", f"{node}.tpmi.clumped.tsv")]
              + glob.glob(os.path.join(BASE, "data", "harmonised_tpmi", f"*__{node}.outcome.tsv"))):
        if not os.path.exists(f):
            continue
        with io.open(f, encoding="utf-8") as fh:
            h = fh.readline().rstrip("\n").split("\t"); i = h.index("N")
            for ln in fh:
                t = ln.rstrip("\n").split("\t")
                if len(t) > i and t[i].strip():
                    vals.add(int(float(t[i])))
    assert len(vals) == 1, f"S1 TPMI {node}: expected one constant N across its files, got {sorted(vals)}"
    return vals.pop()


_TPMI_NODES = [("BMI", "BMI"), ("SBP", "SBP"), ("HDL", "HDL"), ("LDL", "LDL"), ("TC", "TC"), ("TG", "TG"),
               ("HbA1c", "HbA1c"), ("T2D", "T2D"), ("CAD", "CAD"), ("HF", "HF"), ("ischaemic stroke", "Stroke"),
               ("CKD", "CKD")]
# The TPMI stroke file is PheCode 433.21 (cerebral artery occlusion with infarction), i.e. ischaemic stroke, and
# is labelled so in S1; the code is read from the extraction step (2026-09-28).
_m_tpst = re.search(r'"Stroke"\s*:\s*"([\d.]+)"',
                    io.open(os.path.join(BASE, "scripts", "20_tpmi_extract.py"), encoding="utf-8").read())
assert _m_tpst and _m_tpst.group(1) == "433.21", \
    "S1 TPMI: the stroke file is no longer PheCode 433.21, so the 'ischaemic stroke' label may be wrong"
_TPMI_STROKE_CODE = _m_tpst.group(1)
# TPMI roles (2026-09-28): the TPMI traits used only as outcomes are read from every table with a TPMI
# exposure (the two TPMI networks and the BBJ+TPMI meta-analyses), so the row's qualifier is the data's.
_TPMI_EXP, _TPMI_OUT = set(), set()
for _f in ("network_tpmi_full.csv", "network_tpmi_edges.csv", "network_eas_meta_fixed.csv",
           "network_eas_meta_random.csv"):
    for _r in read_csv(_f):
        _TPMI_EXP.add(_r["exposure"]); _TPMI_OUT.add(_r["outcome"])
assert all(nd in _TPMI_EXP | _TPMI_OUT for _, nd in _TPMI_NODES), "S1 TPMI: a listed trait is used in no analysis"
_TPMI_OUT_ONLY = [lab for lab, nd in _TPMI_NODES if nd in _TPMI_OUT and nd not in _TPMI_EXP]
_TPMI_N_CELL = ("N per trait (cases plus controls for a binary trait), constant within each file analysed: "
                + "; ".join(f"{lab} {_tpmi_n(node):,}" for lab, node in _TPMI_NODES))

# The European SBP instruments carry the constant the extraction step assigns (extract_sbp.py, N_SBP), which
# is the GWAS Catalog discovery sample of GCST006624 (757,601 European-ancestry individuals). The printed
# value is read from the instrument file and must equal both (2026-09-28).
_SBP_EUR_N = _instrument_n("SBP.clumped.tsv")
_m_nsbp = re.search(r"^N_SBP\s*=\s*(\d+)", io.open(os.path.join(BASE, "scripts", "extract_sbp.py"),
                                                   encoding="utf-8").read(), re.M)
assert _m_nsbp and int(_m_nsbp.group(1)) == _SBP_EUR_N == 757601, \
    f"S1 SBP: instrument N {_SBP_EUR_N} differs from extract_sbp.py N_SBP or the GCST006624 discovery sample"

# East Asian roles (2026-09-28). A release used as an exposure and as an outcome in the East Asian networks
# is labelled with both roles; the roles are read from the edge tables and checked after S1_ROWS.
_EAS_EDGE_FILES = ["network_eas_edges.csv", "network_crosscohort_bbj_tpmi.csv"]
_EAS_EXP, _EAS_OUT = set(), set()
for _f in _EAS_EDGE_FILES:
    for _r in read_csv(_f):
        _EAS_EXP.add(_r["exposure"])
        if _f == "network_eas_edges.csv":            # the cross-cohort outcomes are TPMI files, not BBJ
            _EAS_OUT.add(_r["outcome"])

# Final audit (round 10, m-12): S1 and S14 labelled the same GWAS differently (T2D 'Outcome' in S1,
# 'Exposure/Outcome' in S14). In the 132-edge bidirectional network each of the 12 European node GWAS
# is used as exposure AND outcome, so both tables now take the role from this one vocabulary.
NET_ROLE = "Exposure / Outcome"
S1_ROWS = [
 # EUR exposures
 dict(trait="BMI", role=NET_ROLE, anc="European", cohort="GIANT + UK Biobank", acc="GCST006900", n=_n_cell("BMI"), build="hg19", ref="Yengo 2018"),
 dict(trait="SBP", role=NET_ROLE, anc="European", cohort="ICBP + UK Biobank", acc="GCST006624", n=f"{_SBP_EUR_N:,} (GCST006624 discovery)", build="hg19", ref="Evangelou 2018"),
 # PROVENANCE CORRECTION (round 7). This row read "MAGIC / Chen 2021 / 146,806" and carried no
 # accession. The file the pipeline actually loads is data/raw/HbA1c_MAGIC_EUR.h.tsv.gz, downloaded
 # by 02_download.sh from the GWAS Catalog harmonised path 34017140-GCST90014006-EFO_0004541 —
 # i.e. GCST90014006, a UK Biobank HbA1c GWAS (Mbatchou 2021, PMID 34017140, 389,889 individuals),
 # not a MAGIC release. The filename had become the fact. Accession, cohort and N are corrected to
 # the shipped file; the Methods, Supplementary Table S14 and the reference list still name
 # MAGIC/Chen 2021 and must be reconciled by the manuscript owner (see the S1 footnote).
 # (2026-09-28) Build hg38: the GWAS Catalog records GCST90014006 as GRCh38 (GCST90014006_buildGRCh38.tsv.gz,
 # genome_assembly GRCh38), and the file analysed is the Catalog's harmonised file (md5 identical) with hg38
 # positions (a positional probe against the 1000 Genomes hg19 panel and its hg38 liftover: 42,379 hg38-only
 # vs 217 hg19-only matches). The pipeline joins this file on rsID.
 dict(trait="HbA1c", role=NET_ROLE, anc="European", cohort="UK Biobank", acc="GCST90014006", n="389,889", build="hg38", ref="Mbatchou 2021"),
 # GWAS Catalog accessions of the GLGC 2021 European-ancestry analyses (2026-09-28). Each accession hosts
 # the author-submitted file under the same name the pipeline downloads (<trait>_INV_EUR_HRC_1KGP3_others_
 # ALL.meta.singlevar.results.gz), and each local copy matches the hosted file's size to the byte.
 dict(trait="HDL, LDL, TC, TG", role=NET_ROLE, anc="European", cohort="Global Lipids Genetics Consortium",
      acc="GCST90239652 (HDL), GCST90239658 (LDL), GCST90239676 (TC), GCST90239664 (TG); GLGC 2021 "
          "ancestry-specific (European) release, also at csg.sph.umich.edu/willer/public/glgc-lipids2021",
      n=_n_multi_range([("HDL", "HDL"), ("LDL", "LDL"), ("TC", "TC"), ("TG", "TG")]), build="hg19", ref="Graham 2021"),
 dict(trait="ApoB", role="Exposure (MVMR)", anc="European", cohort="UK Biobank", acc="GCST90025952", n="435,744", build="hg19/hg38", ref="Barton 2021"),
 # EUR outcomes
 # Final check (2026-09-25): three rows printed "cases / N" with no unit, and N was a TOTAL for CAD and AGEN but
 # CONTROLS for Xue; beside the rows that say "controls", the totals read as control counts. From the abstracts:
 # Aragam 2022 (PMID 36474045) 181,522 cases among 1,165,690 participants; Xue 2018 (PMID 30054458) 62,892
 # cases and 596,424 controls; Spracklen 2020 (PMID 32499647) 77,418 cases and 356,122 controls (433,540 in all).
 # Source-matched case/control counts (2026-09-28): CAD and HF as the GWAS Catalog records them for
 # GCST90132314 (181,522 / 984,168; total 1,165,690 as in the Aragam abstract) and GCST90728695
 # (139,533 / 1,568,809; total 1,708,342); CKD is the Wuttke 2019 European-ancestry analysis
 # (41,395 / 439,303), whose per-SNP N in the analysed file (at most 444,971) stays below that total.
 dict(trait="Coronary artery disease", role=NET_ROLE, anc="European", cohort="CARDIoGRAMplusC4D + UKB (Aragam)", acc="GCST90132314", n="181,522 cases / 984,168 controls", build="hg19", ref="Aragam 2022"),
 dict(trait="Heart failure", role=NET_ROLE, anc="European", cohort="HERMES (Henry)", acc="GCST90728695", n="139,533 cases / 1,568,809 controls", build="hg19", ref="Henry 2025"),
 dict(trait="Stroke", role=NET_ROLE, anc="European", cohort="GIGASTROKE", acc="GCST90104539", n="73,652 cases / 1,234,808 controls", build="hg19", ref="Mishra 2022"),
 dict(trait="Type 2 diabetes", role=NET_ROLE, anc="European", cohort="DIAGRAM (Xue)", acc="GCST006867", n="62,892 cases / 596,424 controls", build="hg19", ref="Xue 2018"),
 dict(trait="eGFR", role=NET_ROLE, anc="European", cohort="CKDGen + UKB (Stanzick)", acc="GCST90103634", n=_n_cell("eGFR"), build="hg19", ref="Stanzick 2021"),
 dict(trait="Chronic kidney disease", role="Exposure / Outcome", anc="European", cohort="CKDGen (Wuttke)", acc="GCST008065", n="41,395 cases / 439,303 controls", build="hg19", ref="Wuttke 2019"),
 # Extension nodes (2026-09-28). Counts as the GWAS Catalog records them for each accession, except
 # CAC, whose analysed file is the European stratum with a largest per-SNP N of 26,909 (the Catalog
 # entry lists 28,655); WHRadjBMI is the Pulit 2019 total, equal to the largest per-SNP N in its file.
 # WHRadjBMI's accession, GCST008999, is the GWAS Catalog entry for the combined-sex analysis of
 # 694,649 European-ancestry individuals (PMID 30239722); the file analysed is the Zenodo distribution
 # of that analysis, which the Catalog hosts in a different file format.
 dict(trait="Coronary artery calcium", role=NET_ROLE, anc="European",
      cohort="Multi-ancestry CAC meta-analysis (Kavousi), European stratum", acc="GCST90278456",
      n="26,909 (European stratum; largest per-SNP N in the analysed file)", build="hg19", ref="Kavousi 2023"),
 dict(trait="HFpEF (heart failure with preserved ejection fraction; all aetiologies)", role="Outcome", anc="European + East Asian (cross-ancestry)",
      cohort="Enzan cross-ancestry meta-analysis (Biobank Japan + European studies)", acc="GCST90654629",
      n="26,743 cases / 456,520 controls (European 19,589 / 258,943; East Asian 7,154 / 197,577)",
      build="hg19", ref="Enzan 2025"),
 dict(trait="HFrEF (heart failure with reduced ejection fraction; all aetiologies)", role="Outcome", anc="European + East Asian (cross-ancestry)",
      cohort="Enzan cross-ancestry meta-analysis (Biobank Japan + European studies)", acc="GCST90654628",
      n="23,749 cases / 456,520 controls (European 19,495 / 258,943; East Asian 4,254 / 197,577)",
      build="hg19", ref="Enzan 2025"),
 dict(trait="WHRadjBMI (waist-to-hip ratio adjusted for BMI)", role="Exposure", anc="European",
      cohort="GIANT + UK Biobank (Pulit), combined-sex",
      acc="GCST008999 (file analysed: the GIANT–UK Biobank combined-sex release, zenodo.org/records/1251813)",
      n="694,649", build="hg19", ref="Pulit 2019"),
 # EAS exposures / cohorts
 dict(trait="BMI", role=NET_ROLE, anc="East Asian", cohort="Biobank Japan (Akiyama)", acc="GCST004904", n=_n_cell("BMI.eas"), build="hg19", ref="Akiyama 2017"),
 dict(trait="SBP, HbA1c, HDL, LDL, TC, TG, eGFR", role=NET_ROLE + " (SBP: exposure only)", anc="East Asian", cohort="Biobank Japan (Kanai)", acc="NBDC hum0014",
      n=_n_multi([("SBP", "SBP.eas"), ("HbA1c", "HbA1c.eas"), ("HDL", "HDL.eas"),
                  ("LDL", "LDL.eas"), ("TC", "TC.eas"), ("TG", "TG.eas"), ("eGFR", "eGFR.eas")]), build="hg19", ref="Kanai 2018"),
 dict(trait="Type 2 diabetes", role=NET_ROLE, anc="East Asian", cohort="AGEN (Spracklen)", acc="GCST010118", n="77,418 cases / 356,122 controls (433,540 total)", build="hg19", ref="Spracklen 2020"),
 dict(trait="Coronary artery disease", role=NET_ROLE, anc="East Asian", cohort="Biobank Japan (Ishigaki)",
      acc="no accession; Biobank Japan SAIGE release (file BBJ_CAD.txt.gz). The GWAS Catalog entry for this "
          "publication, GCST90013687, is a larger release (29,319 cases / 183,134 controls) and is NOT the file analysed",
      n=f"{_EAS_CAD_N:,} (per-SNP N in the shipped file; case count not carried)", build="hg19", ref="Ishigaki 2020"),
 # (2026-09-28) Build hg19 for the East Asian HF and CKD rows (both had read hg38). The GWAS Catalog records
 # GCST90668009 and GCST90018602 as GRCh37 (genome_assembly GRCh37; GCST90018602_buildGRCh37.tsv.gz), each file
 # analysed is md5-identical to the Catalog-hosted file, and a positional probe against the 1000 Genomes hg19
 # panel and its hg38 liftover matches hg19 positions (HF 63,775 vs 248 hg38-only; CKD 40,826 vs 252).
 # Only the label changes: 05b_extract_hg38_eas.py matches HF on a combined hg19+hg38 position lookup, and
 # 09_zheng_ckd.py and 76_renal_eas_extract.py match CKD on the panel's hg19 positions.
 dict(trait="HF", role="Outcome", anc="East Asian", cohort="Biobank Japan", acc="GCST90668009", n="16,251 cases / 197,577 controls", build="hg19", ref="Enzan 2025"),
 # (2026-09-28) GCST90104545 is the GIGASTROKE East Asian ISCHAEMIC stroke analysis (GWAS Catalog trait
 # 'Ischemic stroke'; 19,032 + 237,242 = 256,274, the constant 05b_extract_hg38_eas.py assigns), and the file
 # analysed is GCST90104545_buildGRCh37 (rs671 at 12:112241766 and rs2107595 at 7:19049388, hg19 positions).
 dict(trait="Ischaemic stroke", role="Outcome", anc="East Asian", cohort="GIGASTROKE EAS stratum", acc="GCST90104545", n="19,032 cases / 237,242 controls", build="hg19", ref="Mishra 2022"),
 dict(trait="CKD", role="Outcome", anc="East Asian", cohort="Biobank Japan (cross-population atlas)", acc="GCST90018602", n="2,117 cases / 174,345 controls", build="hg19", ref="Sakaue 2021"),
 dict(trait=f"BMI, SBP, lipids, HbA1c, T2D, CAD, HF, ischaemic stroke (PheCode {_TPMI_STROKE_CODE}), CKD",
      role=NET_ROLE + (f" ({', '.join(_TPMI_OUT_ONLY)}: outcome only)" if _TPMI_OUT_ONLY else ""),
      anc="East Asian (Taiwan)", cohort="Taiwan Precision Medicine Initiative (TPMI)", acc="controlled access", n=_TPMI_N_CELL, build="hg38", ref="Yang 2025"),
 # C045(b): "~211,000" was the KoGES cohort-profile total from Kim & Han 2017. The release analysed
 # here is the KoGES PheWeb GWAS (phenocode-KoGES_*.tsv.gz), whose N is read back from the clumped
 # instrument files the analysis used.
 # (2026-09-28) The KoGES traits analysed are BMI, waist and DM, each as exposure and outcome of the
 # triangulation (koges_triangulation.csv; asserted below); no KoGES lipid, SBP or HbA1c file is used.
 dict(trait="BMI, waist, DM", role="Exposure / Outcome", anc="East Asian (Korea)",
      cohort="KoGES (population); PheWeb GWAS release analysed", acc="controlled access",
      n=f"{_KOGES_N:,}", build="hg19", ref="Kim 2017"),   # the reference-list key (2026-09-28)
 *([dict(trait="Waist circumference", role="Outcome (no-overlap population comparator)", anc="East Asian (Taiwan)", cohort="Taiwan Biobank (population)", acc="controlled access", n="80,465", build="hg38", ref="Wei 2021")]
   if INCLUDE_TWB else []),
 # UKB-free sensitivity outcomes
 dict(trait="Coronary artery disease", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="CARDIoGRAMplusC4D (1000G)",
      acc="ieu-a-7",
      n=f"60,801 cases / 123,504 controls ({_CARDIO_N[2]:,.0f} total)",
      build="hg19", ref="Nikpay 2015"),
 # C048(c). The three rows below printed the case counts of the FULL (UK-Biobank-inclusive) releases.
 # What the UKB-free files carry is a sample size per SNP, and for HERMES it varies; the case counts
 # are not in these releases at all, so they are not asserted here.
 dict(trait="Heart failure", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="HERMES (no UKB)",
      acc="no accession; HERMES UK-Biobank-free release (file HF_HERMES_noUKB.tsv.gz)",
      n=f"per-SNP N: median {_HERMES_N[1]:,.0f} (range {_HERMES_N[0]:,.0f}–{_HERMES_N[2]:,.0f}); "
        f"case count not carried in the release file",
      build="hg19", ref="Shah 2020"),
 dict(trait="Stroke", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="MEGASTROKE (no UKB)", acc="GCST005838",
      n=f"{float(_MEGA_META['TotalCases']):,.0f} cases / {float(_MEGA_META['TotalControls']):,.0f} controls "
        f"({_MEGA_N[2]:,.0f} total)",
      build="hg19", ref="Malik 2018"),
 dict(trait="eGFR", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="CKDGen 2016", acc="GCST003372",
      n=f"{float(_CKDGEN_META['TotalControls']):,.0f} (continuous trait; source-file total)",
      build="hg19", ref="Pattaro 2016"),
 dict(trait="Type 2 diabetes", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="DIAMANTE (no UKB)",
      acc="no accession; DIAMANTE UK-Biobank-free release (file T2D_Mahajan_noUKB_rsid.txt)",
      n=f"{_MAHAJAN_N[2]:,.0f} total (constant N assigned at extraction, derived as the full meta-analysis minus "
        f"UK Biobank from Mahajan 2018 Supplementary Table 1; the release file carries no sample-size column, "
        f"and no case count)",
      build="hg19", ref="Mahajan 2018"),
 # Round 10: "(independent)" overclaimed - FinnGen has no UK Biobank participants but draws on legacy
 # Finnish collections, so UK-Biobank-free is the defensible description.
 dict(trait="CAD, HF, T2D", role="Sensitivity outcome (no UK Biobank)", anc="European", cohort="FinnGen R12 (endpoints I9_CHD, I9_HEARTFAIL, T2D)",
      acc="no accession; FinnGen R12 public release, r12.finngen.fi",
      n=f"{_FINNGEN_N[2]:,.0f} (R12 data-freeze total; endpoint-specific effective N not used)",
      build="hg19", ref="Kurki 2023"),
]
# Each _n_cell cell must be in the table and must print statistics.median of its instrument Ns, in whole
# persons with a half rounded up, and their range, read back from the printed text; a single-valued file
# prints that one value (2026-09-28).
def _median_printed(got, ns):
    """True when a printed median is the whole number within half a person of the instrument Ns' median,
    a half going up (2026-09-28)."""
    _d = got - statistics.median(ns)
    return float(got).is_integer() and -0.5 < _d <= 0.5
assert _N_CELLS, "S1: no sample-size cell was built from the instrument files"
for _stem, _cell in _N_CELLS:
    assert any(r["n"] == _cell for r in S1_ROWS), f"S1 {_stem}: the sample-size cell {_cell!r} is not in the table"
    _ns = _instr_ns(_stem)
    _m = re.search(r"median ([\d,]+(?:\.\d+)?) \(range ([\d,]+)–([\d,]+)\)", _cell)
    if len(set(_ns)) == 1:
        assert _m is None and _cell.split(" ")[0] == f"{_ns[0]:,}", \
            f"S1 {_stem}: every instrument carries N = {_ns[0]:,}, but the cell prints {_cell!r}"
    else:
        assert _m, f"S1 {_stem}: the cell {_cell!r} does not print a median and range"
        _got = (float(_m.group(1).replace(",", "")), int(_m.group(2).replace(",", "")), int(_m.group(3).replace(",", "")))
        assert _median_printed(_got[0], _ns) and _got[1:] == (min(_ns), max(_ns)), (
            f"S1 {_stem}: the cell prints median {_got[0]} (range {_got[1]}–{_got[2]}), but the instrument Ns "
            f"have median {statistics.median(_ns)} (range {min(_ns)}–{max(_ns)})")
# Each trait in a multi-trait median-and-range cell is parsed back and checked the same way (2026-09-28).
assert _N_MULTI_CELLS, "S1: no multi-trait median-and-range cell was built"
for _stems, _cell in _N_MULTI_CELLS:
    assert any(r["n"] == _cell for r in S1_ROWS), f"S1: the sample-size cell {_cell!r} is not in the table"
    for _lab, _stem in _stems:
        _ns = _instr_ns(_stem)
        _m = re.search(r"(?:: |; )%s ([\d,]+(?:\.\d+)?) \(([\d,]+)–([\d,]+)\)" % re.escape(_lab), _cell)
        assert _m, f"S1 {_stem}: {_lab} is not printed with a median and range in {_cell!r}"
        _got = (float(_m.group(1).replace(",", "")), int(_m.group(2).replace(",", "")), int(_m.group(3).replace(",", "")))
        assert _median_printed(_got[0], _ns) and _got[1:] == (min(_ns), max(_ns)), \
            f"S1 {_stem}: the cell prints {_got}, the instrument Ns give {(statistics.median(_ns), min(_ns), max(_ns))}"
# East Asian roles against the edge tables (2026-09-28): each node of a release labelled with both roles is an
# exposure and an outcome of the Biobank Japan network, SBP (Kanai) is an exposure only, and the Biobank Japan
# HF and stroke releases are outcomes only.
_EAS_ROLE_ROWS = {"Biobank Japan (Akiyama)": ["BMI"], "AGEN (Spracklen)": ["T2D"], "Biobank Japan (Ishigaki)": ["CAD"],
                  "Biobank Japan (Kanai)": ["HbA1c", "HDL", "LDL", "TC", "TG", "eGFR"]}
for _coh, _nodes in _EAS_ROLE_ROWS.items():
    _row = [r for r in S1_ROWS if r["cohort"] == _coh]
    assert len(_row) == 1 and _row[0]["role"].startswith(NET_ROLE), f"S1: the {_coh} row does not carry both roles"
    for _nd in _nodes:
        assert _nd in _EAS_EXP and _nd in _EAS_OUT, f"S1: East Asian {_nd} is not both an exposure and an outcome"
assert "SBP" in _EAS_EXP and "SBP" not in _EAS_OUT, "S1: East Asian SBP is no longer an exposure only"
assert not ({"HF", "Stroke"} & _EAS_EXP) and {"HF", "Stroke"} <= _EAS_OUT, \
    "S1: the Biobank Japan HF or stroke release is now used as an exposure"
# The Kanai row names every Kanai trait the network uses, eGFR included, and prints each trait's constant N
# (2026-09-28).
_kanai = next(r for r in S1_ROWS if r["cohort"] == "Biobank Japan (Kanai)")
for _nd in ["SBP", "HbA1c", "HDL", "LDL", "TC", "TG", "eGFR"]:
    assert _nd in _kanai["trait"].split(", ") and f"{_nd} {_instrument_n(_nd + '.eas.clumped.tsv'):,}" in _kanai["n"], \
        f"S1: the Kanai row does not name {_nd} with its instrument N"
# (2026-09-28) The KoGES row names exactly the KoGES traits the triangulation analysed, each used as exposure
# and as outcome. The East Asian GIGASTROKE row names the accession of the file 05b_extract_hg38_eas.py loads
# for stroke, and its case and control counts sum to the constant N that step assigns to it.
_kg = read_csv("koges_triangulation.csv")
_KG_LAB = {"KoGES_BMI": "BMI", "KoGES_WAIST": "waist", "KoGES_DM": "DM"}
_kgrow = next(r for r in S1_ROWS if r["cohort"].startswith("KoGES (population)"))
assert ({r["exposure"] for r in _kg} == {r["outcome"] for r in _kg} == set(_KG_LAB)
        and set(_kgrow["trait"].split(", ")) == set(_KG_LAB.values()) and _kgrow["role"] == NET_ROLE), \
    "S1: the KoGES row's traits or role differ from the traits the KoGES triangulation analysed"
_m05b = re.search(r'"Stroke":\s*dict\(path="[^"]*?(GCST\d+)[^"]*".*?n_const=(\d+)',
                  io.open(os.path.join(BASE, "scripts", "05b_extract_hg38_eas.py"), encoding="utf-8").read(), re.S)
_gs_eas = [r for r in S1_ROWS if r["anc"] == "East Asian" and r["cohort"] == "GIGASTROKE EAS stratum"]
assert (_m05b and len(_gs_eas) == 1 and _gs_eas[0]["acc"] == _m05b.group(1)
        and sum(int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", _gs_eas[0]["n"])) == int(_m05b.group(2))), \
    "S1: the East Asian GIGASTROKE row does not match the stroke file and constant N of 05b_extract_hg38_eas.py"
# The MEGASTROKE cases+controls in the VCF header must reconcile with the per-SNP N the pipeline
# read, and the GIGASTROKE cell must reconcile with the constant lib_formats assigns to that node:
# a hand-typed count that does not add up is exactly the class this table shipped.
assert float(_MEGA_META["TotalCases"]) + float(_MEGA_META["TotalControls"]) == _MEGA_N[2], (
    "S1: MEGASTROKE VCF cases+controls (%s+%s) != the per-SNP N used (%s)"
    % (_MEGA_META["TotalCases"], _MEGA_META["TotalControls"], _MEGA_N[2]))
# The CARDIoGRAM GWAS-VCF carries no TotalCases/TotalControls (the IEU record types it "Continuous"),
# so the published split is reconciled against the per-SNP N the pipeline read instead.
assert 60801 + 123504 == _CARDIO_N[2], (
    "S1: the CARDIoGRAM case/control split no longer sums to the per-SNP N in the shipped file (%s)"
    % _CARDIO_N[2])
# Extension-node rows (2026-09-28). The counts are parsed back from the printed sample-size cells: the
# ancestry components must add up to the printed totals, the totals must equal the case and total counts
# the extraction step (68_hf_allcause_subtypes_extract.py) records for each accession, and no per-SNP N
# the pipeline read may exceed the sample size the row prints.
def _s1_ints(acc):
    rows = [r for r in S1_ROWS if r["acc"].startswith(acc)]
    assert len(rows) == 1, f"S1: expected one row with accession {acc}, found {len(rows)}"
    return [int(x.replace(",", "")) for x in re.findall(r"\d{1,3}(?:,\d{3})+|\d+", rows[0]["n"])]
_EXTRACT_68 = io.open(os.path.join(BASE, "scripts", "68_hf_allcause_subtypes_extract.py"), encoding="utf-8").read()
for _acc, _sub in (("GCST90654629", "HFpEF"), ("GCST90654628", "HFrEF")):
    _v = _s1_ints(_acc)
    assert len(_v) == 6, f"S1 {_sub}: expected cases, controls and two ancestry pairs in the sample-size cell, got {_v}"
    _cas, _con, _cas_eur, _con_eur, _cas_eas, _con_eas = _v
    assert _cas == _cas_eur + _cas_eas and _con == _con_eur + _con_eas, \
        f"S1 {_sub}: the ancestry components do not sum to the printed case/control totals ({_v})"
    _m68 = re.search(r"%s\s*=\s*%s\s+N=([\d,]+)\s+\(([\d,]+) cases:\s*([\d,]+) EUR\s*\+\s*([\d,]+) EAS\)"
                     % (_acc, _sub), _EXTRACT_68)
    assert _m68, f"S1 {_sub}: cannot read the {_acc} counts from 68_hf_allcause_subtypes_extract.py"
    _n68, _c68, _ce68, _ca68 = (int(x.replace(",", "")) for x in _m68.groups())
    assert (_cas + _con, _cas, _cas_eur, _cas_eas) == (_n68, _c68, _ce68, _ca68), (
        f"S1 {_sub}: printed counts ({_cas + _con} total, {_cas} cases = {_cas_eur} EUR + {_cas_eas} EAS) differ "
        f"from the extraction step's record ({_n68} total, {_c68} cases = {_ce68} EUR + {_ca68} EAS)")
def _max_n(pattern):
    import glob
    m = 0
    for f in glob.glob(os.path.join(BASE, "data", pattern)):
        with io.open(f, encoding="utf-8") as fh:
            h = fh.readline().rstrip("\n").split("\t"); i = h.index("N")
            for ln in fh:
                try:
                    m = max(m, float(ln.rstrip("\n").split("\t")[i]))
                except (ValueError, IndexError):
                    pass
    assert m > 0, f"S1: no per-SNP N read from {pattern}"
    return m
for _acc, _sub in (("GCST90654629", "HFpEF"), ("GCST90654628", "HFrEF")):
    assert _max_n(f"harmonised_hfsub/*__{_sub}.outcome.tsv") <= sum(_s1_ints(_acc)[:2]), \
        f"S1 {_sub}: a harmonised outcome row carries a larger N than the row prints"
for _acc, _node in (("GCST90278456", "CAC"), ("GCST008999", "WHRadjBMI")):
    assert _instr_n_stats(_node)[1] <= _s1_ints(_acc)[0], \
        f"S1 {_node}: an instrument carries a larger N than the row prints"
assert 73652 + 1234808 == _instrument_n("Stroke.clumped.tsv"), (
    "S1: the GIGASTROKE case/control counts (GWAS Catalog GCST90104539) no longer sum to the N the "
    "pipeline assigns to the Stroke node (%s)" % _instrument_n("Stroke.clumped.tsv"))
ws1 = write_sheet(wb, "S1_data_sources",
    "Table S1 | GWAS data sources. Exposure and outcome summary statistics used to construct the European and East "
    "Asian CKM networks and their extension nodes, and the UK-Biobank-free sensitivity analysis. Every source carries either a repository "
    "accession or an explicit statement that no accession exists, with the distribution route named. Sample sizes "
    "for the UK-Biobank-free sensitivity providers are those of the files actually analysed: the per-SNP sample "
    "size where a file carries one, and otherwise the constant stated in the row. They are the UK-Biobank-free "
    "subsets and therefore smaller than the case counts reported for the full releases in the cited papers.",
    S1_COLS, S1_ROWS,
    note=("TPMI, Taiwan Biobank and KoGES" if INCLUDE_TWB else "TPMI and KoGES")
         + " are available under controlled access. Reference keys map to the reference "
         "list in the manuscript References section. Two provenance notes. (i) The European HbA1c exposure file is "
         "GWAS Catalog GCST90014006, a UK Biobank HbA1c GWAS (Mbatchou 2021), not a MAGIC release: the accession, "
         "cohort and sample size in this row are taken from the file the pipeline loads, and the HbA1c exposure "
         "therefore shares UK Biobank participants with the UK-Biobank-containing outcomes. (ii) The East Asian "
         "coronary file is a Biobank Japan SAIGE release whose per-SNP N differs from the GWAS Catalog entry for the "
         "same publication, so no accession is claimed for it.")
ws1.column_dimensions["A"].width = 26; ws1.column_dimensions["D"].width = 30
# accession and sample-size cells hold sentences; wider columns keep their wrapped rows short (2026-09-28)
ws1.column_dimensions["E"].width = 30; ws1.column_dimensions["F"].width = 34; ws1.column_dimensions["H"].width = 22
ws1.column_dimensions["B"].width = 19; ws1.column_dimensions["C"].width = 16

# ---------- S2: full EUR network (with derived I²) ----------
def add_i2(rows):
    for r in rows:
        try:
            Q = float(r.get("Q")); n = float(r.get("nsnp")); df = n - 1
            r["I2"] = round(max(0.0, (Q - df) / Q) * 100) if Q and Q > 0 else None
        except (TypeError, ValueError):
            r["I2"] = None
    return rows


def add_bh_q(rows, pkey="ivw_p", qkey="bh_q"):
    """Attach the Benjamini-Hochberg adjusted P to each row, over this table's own P column."""
    qs, m = bh_q([to_num(r.get(pkey)) if isinstance(to_num(r.get(pkey)), float) else None
                  for r in rows])
    for r, q in zip(rows, qs):
        r[qkey] = q
    return rows, m


_S2_ROWS, _S2_M = add_bh_q(add_i2(read_csv("forward_local_edges.csv")))
assert _S2_M == len(_S2_ROWS) == 132, \
    "S2: the BH family must be the full 132-edge table (got %d P-values over %d rows)" % (_S2_M, len(_S2_ROWS))
_S2_BONF = 0.05 / _S2_M
_S2_N_BONF = sum(1 for r in _S2_ROWS if isinstance(to_num(r.get("ivw_p")), float)
                 and to_num(r["ivw_p"]) < _S2_BONF)
_S2_N_Q05 = sum(1 for r in _S2_ROWS if isinstance(r.get("bh_q"), float) and r["bh_q"] < 0.05)
# A q value is zero exactly where its IVW P underflowed to zero, and is displayed as a bound derived from
# the step-up rather than as P_UNDERFLOW (2026-09-28). The k zero P values each lie below 1e-300 (the
# P_UNDERFLOW bound) and every other P in the table is at least 1e-300, so the zeros hold ranks 1..k and
# each of their q values is at most m·P(k)/k < m × 1e-300 / k. The bound is rounded UP to two
# significant digits so that it stays a bound.
from decimal import Decimal as _Dec, ROUND_CEILING as _CEIL
_S2_P0 = [r for r in _S2_ROWS if to_num(r.get("ivw_p")) == 0.0]
assert all((r["bh_q"] == 0.0) == (r in _S2_P0) for r in _S2_ROWS), \
    "S2: a q value is zero where its IVW P is not, or a zero IVW P has a non-zero q"
assert all(to_num(r.get("ivw_p")) >= 1e-300 for r in _S2_ROWS if isinstance(to_num(r.get("ivw_p")), float)
           and r not in _S2_P0), "S2: a non-zero IVW P lies below 1e-300, so the zero P values need not rank first"
_S2_Q0_NOTE, _S2_DISP = "", _S2_ROWS
if _S2_P0:
    _qb = _Dec(_S2_M) / _Dec(len(_S2_P0)) * _Dec("1e-300")
    _qe = _qb.adjusted()
    _qm = _qb.scaleb(-_qe).quantize(_Dec("0.1"), rounding=_CEIL)
    if _qm >= 10:
        _qm, _qe = _Dec("1.0"), _qe + 1
    _S2_QBOUND = f"<{_qm.normalize()}E{_qe}"
    # Independent check: BH q rises with each P, so recomputing q with every zero P raised to 1e-300 gives
    # the largest q those edges can have; the displayed bound must not be below it.
    _qsur, _ = bh_q([1e-300 if r in _S2_P0 else (to_num(r.get("ivw_p")) if isinstance(to_num(r.get("ivw_p")), float)
                     else None) for r in _S2_ROWS])
    _qmax = max(q for q, r in zip(_qsur, _S2_ROWS) if r in _S2_P0)
    assert float(_S2_QBOUND[1:]) >= _qmax * (1 - 1e-12), \
        f"S2: the q bound {_S2_QBOUND} is below {_qmax:.3e}, the q of the zero-P edges with P raised to 1e-300"
    _S2_DISP = [dict(r, bh_q=_S2_QBOUND) if r in _S2_P0 else r for r in _S2_ROWS]
    _S2_Q0_NOTE = ("Where the IVW P underflowed to zero (%s; k = %d), q is shown as %s: those P values are the k "
                   "smallest in the table and each lies below 1 × 10⁻³⁰⁰, so the step-up gives q ≤ m·P(k)/k "
                   "< %d × 10⁻³⁰⁰/%d. " % (", ".join(f"{r['exposure']}→{r['outcome']}" for r in _S2_P0),
                                            len(_S2_P0), _S2_QBOUND, _S2_M, len(_S2_P0)))
# Round 10: four X->eGFR rows print a weighted median of exactly 0 with P = 1 and the table said nothing.
# The eGFR outcome GWAS reports effects to four decimals, so many ratio estimates are exactly zero and the
# weighted median lands on them. The affected edges are DERIVED from the table, not listed by hand.
_S2_WM0 = [f"{r['exposure']}→{r['outcome']}" for r in _S2_ROWS
           if r["outcome"] == "eGFR" and to_num(r.get("wm_b")) == 0]
assert _S2_WM0, "S2: expected the rounded-eGFR weighted-median zeros; re-check before dropping this note"
_S2_WM0_NOTE = ("For %s the weighted median is exactly 0 (P = 1): the eGFR outcome GWAS reports effects to four "
                "decimals, so many per-variant ratio estimates are exactly zero and the weighted median falls on them; "
                "those weighted-median cells carry no information." % ", ".join(_S2_WM0))
# X->SBP rows (2026-09-28): every column except the two Steiger columns comes from the allele-compatible SBP
# extraction (Table S21), and the Steiger columns from the position-only extraction on which the direction
# calls were made. Each column is asserted against its source: sbp_strict_pleiotropy.csv for the estimates and
# heterogeneity statistics, and steiger_sbp_strict.csv, which recomputes the Steiger test on both extractions,
# for the Steiger columns. The note sentence is built from the number of calls that do not change between them.
_S2_COLS = [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
     ("bh_q","BH FDR (q)","p"),
     ("egger_b","Egger β","b"),("egger_p","Egger P","p"),
     ("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
     ("wm_b","WM β","b"),("wm_p","WM P","p"),
     ("Q","Cochran Q","b"),("Q_p","Q P","p"),("I2","I² (%)","int"),
     ("steiger_correct","Steiger correct","str"),("steiger_p","Steiger P","p")]
_S2_STEIGER_KEYS = {"steiger_correct", "steiger_p"}
# bh_q is computed over this table's IVW P column, and I2 from its Q and nSNP, which is checked below (2026-09-28)
_S2_STRICT_KEYS = [k for k, _, _ in _S2_COLS if k not in _S2_STEIGER_KEYS | {"exposure", "outcome", "bh_q", "I2"}]
_SBPS = read_csv("steiger_sbp_strict.csv")
_SBP_PL = {r["exposure"]: r for r in read_csv("sbp_strict_pleiotropy.csv")}
assert set(_S2_STRICT_KEYS) <= set(next(iter(_SBP_PL.values()))), \
    "S2: an S2 column other than the Steiger columns has no allele-compatible counterpart in sbp_strict_pleiotropy.csv"
_s2_sbp = {(r["exposure"], r["outcome"]): r for r in _S2_ROWS if r["outcome"] == "SBP"}
assert {(r["exposure"], r["outcome"]) for r in _SBPS} == set(_s2_sbp) \
    == {(e, "SBP") for e in _SBP_PL}, \
    "S2: steiger_sbp_strict.csv and sbp_strict_pleiotropy.csv do not cover exactly the X→SBP rows of the network table"
for _r in _SBPS:
    _s = _s2_sbp[(_r["exposure"], _r["outcome"])]
    assert int(float(_s["nsnp"])) == int(float(_r["nsnp_strict"])), \
        f"S2 {_r['exposure']}→SBP: nSNP {_s['nsnp']} is not the allele-compatible count {_r['nsnp_strict']}"
    _pl = _SBP_PL[_r["exposure"]]
    for _k in _S2_STRICT_KEYS:
        _a, _b = float(_s[_k]), float(_pl[_k])
        assert _a == _b or abs(_a - _b) <= 1e-9 * max(abs(_a), abs(_b)), \
            f"S2 {_r['exposure']}→SBP: {_k} is not the allele-compatible value in sbp_strict_pleiotropy.csv"
    _q, _df = float(_pl["Q"]), float(_pl["nsnp"]) - 1
    assert _s["I2"] == round(max(0.0, (_q - _df) / _q) * 100), \
        f"S2 {_r['exposure']}→SBP: I² is not derived from the allele-compatible Q and nSNP"
    assert logical(_s["steiger_correct"]) == logical(_r["correct_positional_floored"]) == logical(_r["shipped_correct"]), \
        f"S2 {_r['exposure']}→SBP: the Steiger call is not the position-only one"
    _sp, _pp = float(_s["steiger_p"]), float(_r["steiger_p_positional_floored"])
    assert (_sp == _pp == 0.0) or abs(_sp - _pp) <= 1e-6 * max(abs(_sp), abs(_pp)), \
        f"S2 {_r['exposure']}→SBP: Steiger P {_sp} is not the position-only P {_pp}"
_S2_SBP_SAME = [r for r in _SBPS if logical(r["correct_positional_floored"]) == logical(r["correct_strict_floored"])
                and logical(r["call_change_floored"]) == "FALSE"]
assert len(_S2_SBP_SAME) == len(_SBPS), \
    "S2: an X→SBP Steiger call changes between the position-only and allele-compatible extractions"
_S2_SBP_NOTE = ("For the %d edges into SBP every column except the Steiger columns uses the allele-compatible SBP "
                "extraction (Table S21); the Steiger columns come from the position-only extraction on which the "
                "direction calls were made, and all %d calls are unchanged on the allele-compatible set. "
                % (len(_SBPS), len(_S2_SBP_SAME)))
write_sheet(wb, "S2_EUR_network",
    "Table S2 | Full European-ancestry bidirectional MR network: all 132 directed exposure–outcome edges. "
    "IVW is the primary estimate; MR-Egger, weighted median, Egger intercept, Cochran Q, the derived "
    "heterogeneity I² = (Q − df)/Q, the Benjamini–Hochberg adjusted P (q) over this table, and Steiger "
    "direction (quantitative-trait approximation; liability scale for the headline edges in Table S11) are reported "
    "for each edge. Effect "
    "sizes: per standard deviation (continuous exposure) or per unit increase in log-odds liability "
     "(binary exposure).",
    _S2_COLS,
    _S2_DISP,
    note="Bonferroni threshold for the network = 0.05/%d = %s. BH FDR (q) is the Benjamini–Hochberg "
         "step-up adjusted P (scipy.stats.false_discovery_control, method='bh') computed over the IVW P "
         "column of this table — family size m = %d, the full edge set, so the family is exactly the table "
         "shown. It is provided as a supplement to the Bonferroni threshold and is used only to label "
         "findings as exploratory: %d edges clear the Bonferroni threshold and %d have q < 0.05, and "
         "network membership and the staging graph use the Bonferroni threshold alone. %sSteiger direction for "
         "the network table uses the quantitative-trait approximation; the liability-scale recomputation for "
         "the edges carrying directional claims is Table S11. %s%s I², heterogeneity index; WM, weighted median."
         % (_S2_M, _sci(_S2_BONF), _S2_M, _S2_N_BONF, _S2_N_Q05, _S2_Q0_NOTE, _S2_SBP_NOTE, _S2_WM0_NOTE))

# ---------- S3: MVMR cascade ----------
# C019. The caption stated a criterion of "F > 12". The Methods threshold is the conventional 10
# (Sanderson 2019); 12.2 is the smallest value OBSERVED across these models, not a rule. The two are
# now separated and the observed minimum is read from the table rather than typed.
_CASC = read_csv("mvmr_cascade.csv")
# A4 F1 (2026-10-24). The model column of S3 and S3b printed the analysis ids (CAD_BMI_T2D, HF_via_CAD, Stroke_full, CAD_full). A reader label is composed from the file's own rows (the outcome and the
# exposures the model holds), as S23 maps its East Asian model ids; gate F50 now refuses the ids in a workbook cell. _CASC itself keeps the ids (the assertions below read them).
_EUR_OUT = {"CAD": "CAD", "HF": "Heart failure", "Stroke": "Stroke"}


def _join_and(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


_EUR_MODEL = {}
for _m0 in dict.fromkeys(r["model"] for r in _CASC):
    _rows0 = [r for r in _CASC if r["model"] == _m0]
    assert len({r["outcome"] for r in _rows0}) == 1 and _rows0[0]["outcome"] in _EUR_OUT, f"S3: model {_m0} has no single known outcome"
    _EUR_MODEL[_m0] = f"{_EUR_OUT[_rows0[0]['outcome']]} on {_join_and([r['exposure'] for r in _rows0])}"
assert len(set(_EUR_MODEL.values())) == len(_EUR_MODEL) == 4, f"S3: the reader labels of the European models are not four distinct strings: {_EUR_MODEL}"
_CASC_F = sorted((float(r["cond_F"]), f"{r['exposure']}->{r['outcome']}")
                 for r in _CASC if to_num(r.get("cond_F")) is not None
                 and isinstance(to_num(r.get("cond_F")), float))
assert _CASC_F, "S3 caption: no conditional F values in mvmr_cascade.csv"
assert _CASC_F[0][0] > 10, (
    "S3 caption claims every cascade model clears conditional F = 10, but the minimum is %.2f (%s)"
    % _CASC_F[0])
# A3.7 (2026-10-24). The conditional F of each exposure under seven settings for the sampling covariance between exposures (results/v48/condF_v48.csv, script 17b), shown as a block below the table.
# The column above is the zero-covariance F that was shipped; the block is tied to it, and the sentence that says every exposure clears 10 under every setting is derived from the block.
_CF = read_csv("v48/condF_v48.csv")
_CF_SET = [("gencov0", "Zero covariance (as in the column above)"), ("est", "Correlation estimated from null variants (primary)"),
           ("naive_all5", "Pearson correlation, variants null for all five traits"), ("inv_unitvar", "Unit-variance correction"),
           ("identity", "Identity correlation matrix"), ("cs-0.3", "Common correlation −0.3"), ("cs+0.3", "Common correlation +0.3")]
assert sorted({r["covariance"] for r in _CF}) == sorted(k for k, _ in _CF_SET), "S3: condF_v48.csv holds a covariance setting the block does not name"
_CF_BY = {}
for _r in _CF:
    _CF_BY.setdefault((_r["model"], _r["outcome"], _r["exposure"]), {})[_r["covariance"]] = _r
assert len(_CF_BY) == len(_CASC) and all(len(_v) == 7 for _v in _CF_BY.values()), "S3: condF_v48.csv does not hold seven settings for each of the S3 rows"
for _r in _CASC:                                   # the block is tied to the table's own column
    _g = _CF_BY[(_r["model"], _r["outcome"], _r["exposure"])]
    assert abs(float(_r["cond_F"]) - float(_g["gencov0"]["cond_F"])) < 1e-9 and abs(float(_g["gencov0"]["shipped_cond_F"]) - float(_g["gencov0"]["cond_F"])) < 1e-9, \
        f"S3: the shipped conditional F of {_r['model']} {_r['exposure']} is not the zero-covariance F of condF_v48.csv"
    assert float(_g["identity"]["cond_F"]) == float(_g["gencov0"]["cond_F"]), "S3: an identity correlation matrix must reproduce zero covariance (17b asserts it)"
_CF_MIN = min(_CF, key=lambda r: float(r["cond_F"]))
assert float(_CF_MIN["cond_F"]) > 10, "S3 caption claims every exposure clears conditional F = 10 under every setting, but the minimum is %s" % _CF_MIN["cond_F"]
_CF_MIN_SET = dict(_CF_SET)[_CF_MIN["covariance"]]
assert _CF_MIN["covariance"] == "cs-0.3" and _CF_MIN["exposure"] == "CAD" and _CF_MIN["outcome"] == "HF", \
    "S3 caption names the smallest conditional F as CAD in the heart-failure model at a common correlation of −0.3; the file's minimum is %s" % _CF_MIN
_CF_ROWS = [[_EUR_MODEL[_r["model"]], _r["outcome"], _r["exposure"]] + [_CF_BY[(_r["model"], _r["outcome"], _r["exposure"])][k]["cond_F"] for k, _ in _CF_SET] for _r in _CASC]
# 2026-10-25 (v4.8 A5.1, author default 1 = decision D9). The 'Direct P' column is the two-sided NORMAL-theory P of the multivariable-IVW direct effect (z = b / se), the convention of its
# b -/+ 1.96 se interval, derived by lib_package.mvmr_ivw_normal_p from the same fit in results/v48/mvmr_robust_v48.csv (whose interval is asserted to be b -/+ 1.96 se, and whose b and se
# must equal this row's). mvmr_cascade.csv keeps its recorded t-based p; the workbook does not print it. The total P of this sheet is univariable IVW, already normal.
_IVW48 = {}
for _r in read_csv("v48/mvmr_robust_v48.csv"):
    if _r["estimator"] == "MVMR-IVW":
        assert (_r["model"], _r["exposure"]) not in _IVW48, f"S3: mvmr_robust_v48.csv has two MVMR-IVW rows for {_r['model']} {_r['exposure']}"
        _IVW48[(_r["model"], _r["exposure"])] = _r


def _d9_p(model, exposure, b, se):
    """Normal-theory P of one multivariable-IVW direct effect: b and se must be the robust file's, the interval must be b -/+ 1.96 se."""
    iv = _IVW48[(model, exposure)]
    assert abs(float(b) - float(iv["b"])) < 1e-9 and abs(float(se) - float(iv["se"])) < 1e-9, f"D9: {model} {exposure} differs between the table source and mvmr_robust_v48.csv"
    p = mvmr_ivw_normal_p(iv["b"], iv["se"], iv["lo"], iv["hi"], what=f"{model} {exposure} MVMR-IVW")
    assert p <= float(iv["p"]) * (1 + 1e-9), f"D9: the normal-theory P of {model} {exposure} exceeds the recorded t-based P, which a t tail cannot do"
    return p


# ---------- S3 blocks: the SBP-source sensitivity analysis (2026-11-12, final presubmission review item 1; user D1, "Block under S3")
# The CAD and stroke models of this sheet refitted with three sources of SNP-SBP associations (scripts 95/96; results/v48/sbp_unadj_*.csv),
# the change in BMI's coefficient between sources, the model-based diagnostic and BMI->SBP under sources A and C. Every number is read
# from the result files; the asserts tie the source-A fits to the main table above and the changes to the fits.
_SBPF = [r for r in read_csv("v48/sbp_unadj_fits.csv") if r["snp_set"] == "B&C (= A&B&C)"]
_SBP_MODELS = ["CAD_full", "Stroke_full"]
_SBP_SRC = {"A": "A, primary European statistics (adjusted for BMI)", "B": "B, UK Biobank (adjusted for BMI; 15 mmHg added if treated)",
            "C": "C, UK Biobank (no BMI adjustment)"}
_SBP_ROWS1 = []
for _m in _SBP_MODELS:
    _exp = [r["exposure"] for r in _CASC if r["model"] == _m]
    assert _exp and _m in _EUR_MODEL, f"S3 SBP block: model {_m} is not in the cascade table"
    for _s in ("A", "B", "C"):
        for _e in _exp:
            _h = [r for r in _SBPF if r["model"] == _m and r["source"] == _s and r["exposure"] == _e]
            assert len(_h) == 1, f"S3 SBP block: {len(_h)} fits for {_m} {_s} {_e}"
            _r = _h[0]
            _c = [r for r in _CASC if r["model"] == _m and r["exposure"] == _e][0]
            assert int(_r["nsnp"]) == int(_c["nsnp"]), f"S3 SBP block: nSNP of {_m} differs from the main table"
            if _s == "A":
                assert abs(float(_r["b"]) - float(_c["direct_b"])) < 1e-9, f"S3 SBP block: source-A {_m} {_e} differs from the main table"
            _SBP_ROWS1.append([_EUR_MODEL[_m], _SBP_SRC[_s], _e, int(_r["nsnp"]), float(_r["b"]), float(_r["lo"]), float(_r["hi"]),
                               float(_r["p"]), float(_r["F_gencov0"]), float(_r["F_est"])])
assert len(_SBP_ROWS1) == len([r for r in _SBPF if r["model"] in _SBP_MODELS]), "S3 SBP block: the fits file holds rows the block does not show"
_low = {(r["model"], r["source"], r["exposure"]) for r in _SBPF if min(float(r["F_gencov0"]), float(r["F_est"])) < 10}
assert _low == {("CAD_full", "C", "SBP")}, f"S3 caption says only SBP in the CAD model with source C has conditional F below 10; the fits say {sorted(_low)}"
_SBPS = read_csv("v48/sbp_unadj_shift.csv")
assert {r["model"] for r in _SBPS} == set(_SBP_MODELS) and len(_SBPS) == 6, "S3 SBP block: the shift file is not 2 models x 3 contrasts"
_SBPB = {int(float(r["B"])) for r in _SBPS}
assert _SBPB == {2000}, f"S3 SBP block: the shift file's bootstrap count is {_SBPB}, the block title says 2,000"
_SBP_ROWS2 = []
for _m in _SBP_MODELS:
    for _r in [r for r in _SBPS if r["model"] == _m]:
        _s1, _s2 = _r["contrast"].split("-")
        for _s, _k in ((_s1, "b_BMI_1"), (_s2, "b_BMI_2")):
            _f = [r for r in _SBPF if r["model"] == _m and r["source"] == _s and r["exposure"] == "BMI"][0]
            assert abs(float(_f["b"]) - float(_r[_k])) < 1e-9, f"S3 SBP block: {_m} {_r['contrast']} {_k} differs from the fits"
        assert abs(float(_r["b_BMI_1"]) - float(_r["b_BMI_2"]) - float(_r["shift"])) < 1e-9
        _SBP_ROWS2.append([_EUR_MODEL[_m], f"{_s1} \u2212 {_s2}", int(_r["nsnp"]), float(_r["b_BMI_1"]), float(_r["b_BMI_2"]),
                           float(_r["shift"]), float(_r["boot_lo"]), float(_r["boot_hi"])])
_SBP_QLAB = {
    "alpha_A (c/a; mmHg per SD of BMI, A's offset scale)": "BMI coefficient divided by the slope on source A (mmHg per SD of BMI, source A's scale)",
    "lambda_hat (a)": "Slope on source A",
    "alpha_B (B in place of A)": "BMI coefficient divided by the slope, with source B in place of source A",
    "lambda_hat_B": "Slope on source B",
    "corrected BMI coefficient (model-based resampling interval; no coverage claimed)": "BMI's source-A coefficient minus the first row times SBP's",
    "prediction: corrected BMI minus b_BMI(C)": "That value minus BMI's source-C coefficient",
    "prediction: b_SBP(C) / (b_SBP(A) / lambda_hat)": "SBP's source-C coefficient divided by (SBP's source-A coefficient / slope on source A)"}
_SBPA = read_csv("v48/sbp_unadj_alpha.csv")
assert {r["quantity"] for r in _SBPA} == set(_SBP_QLAB), f"S3 SBP block: unlabelled diagnostic quantities {sorted({r['quantity'] for r in _SBPA} - set(_SBP_QLAB))}"
_num = lambda v: None if v in ("", "NA") else float(v)
_SBP_ROWS3 = [[("CAD and stroke" if r["model"] == "(both)" else _EUR_MODEL[r["model"]]), _SBP_QLAB[r["quantity"]], _num(r["value"]),
               _num(r["lo"]), _num(r["hi"]), int(r["nsnp"])] for r in _SBPA]
_SBPM = read_csv("v48/sbp_unadj_bmi_sbp.csv")
_SBP_ROWS4 = []
for _src, _lab in (("A (on the SNPs C covers)", _SBP_SRC["A"]), ("C (no BMI adjustment)", _SBP_SRC["C"])):
    for _meth in ("Inverse variance weighted", "MR Egger", "Weighted median"):
        _h = [r for r in _SBPM if r["source"] == _src and r["method"] == _meth]
        assert len(_h) == 1, f"S3 SBP block: {len(_h)} BMI->SBP rows for {_src} {_meth}"
        _r = _h[0]
        _SBP_ROWS4.append([_lab, _meth, int(_r["nsnp"]), float(_r["b"]), float(_r["lo"]), float(_r["hi"]), float(_r["p"])])
_SBP_BLOCKS = [
    ("SBP-source sensitivity (Supplementary Methods 13): the CAD and stroke models refitted with SNP\u2013SBP associations from source A, B or C; "
     "same instruments, on the variants all three sources cover",
     [("Model", "str"), ("SBP source", "str"), ("Exposure", "str"), ("nSNP", "int"), ("\u03b2", "b"), ("95% CI, low", "b"), ("95% CI, high", "b"),
      ("P", "p"), ("Conditional F, no sampling correlation", "b"), ("Conditional F, correlation from null variants", "b")], _SBP_ROWS1),
    ("Change in BMI's coefficient between SBP sources (first source minus second), with the 95%% interval of %s bootstrap resamples of variants"
     % format(_SBPB.pop(), ","),
     [("Model", "str"), ("Sources", "str"), ("nSNP", "int"), ("BMI \u03b2, first source", "b"), ("BMI \u03b2, second source", "b"),
      ("Change", "b"), ("95% interval, low", "b"), ("95% interval, high", "b")], _SBP_ROWS2),
    ("Model-based diagnostic (Supplementary Results 2): source C's SBP associations regressed on source A's and on the BMI associations, "
     "assuming one slope across variants. The intervals describe variation across variant resamples under the assumed model",
     [("Model", "str"), ("Quantity", "str"), ("Value", "b"), ("Resampling interval, low", "b"), ("Resampling interval, high", "b"),
      ("nSNP", "int")], _SBP_ROWS3),
    ("BMI\u2192SBP (mmHg per SD of BMI) with SBP associations from source A and from source C. P values are two-sided normal-theory values (\u03b2/SE); for the same source-A estimates, Supplementary Table S2 gives TwoSampleMR's P, t-based for MR Egger, and a weighted-median P from its own bootstrap standard error",
     [("SBP source", "str"), ("Method", "str"), ("nSNP", "int"), ("\u03b2", "b"), ("95% CI, low", "b"), ("95% CI, high", "b"), ("P", "p")],
     _SBP_ROWS4)]

_CASC_D9 = [dict(_r, direct_p=repr(_d9_p(_r["model"], _r["exposure"], _r["direct_b"], _r["direct_se"]))) for _r in _CASC]
write_sheet(wb, "S3_MVMR_cascade",
    "Table S3 | Multivariable MR: direct and total effects of each upstream exposure. Each disease outcome is "
    "conditioned jointly on its candidate upstream exposures; the direct effect is the MVMR-IVW estimate and the "
    "total effect is the univariable estimate. Conditional instrument strength is judged against the conventional "
    "threshold of 10 (Sanderson et al. 2019); every model in the main table clears it, the smallest observed value being "
    "%.1f (%s) under zero covariance. Conditional F is also given under seven settings for the sampling covariance between exposures (first block below): "
    "zero, as in the column above; the correlation estimated from null variants (primary); two alternative null-variant estimators "
    "(the Pearson correlation on variants null for all five traits, and a unit-variance correction); an identity correlation matrix, "
    "which reproduces zero covariance by construction; and common correlations of −0.3 and +0.3. Every exposure in these models clears 10 under every setting; "
    "the smallest value is %.1f, for %s in the heart-failure model at a common correlation of −0.3. "
    "Direct P values are two-sided normal-theory values of the multivariable IVW estimate (β/SE), the convention of its β ± 1.96 SE interval. "
    "The CAD and stroke models use BMI-adjusted SNP–SBP associations. The subsequent SBP-source sensitivity blocks refit them with SBP associations from two UK Biobank "
    "GWAS, one without BMI adjustment (source C), and give the change in BMI's coefficient; with source C, SBP's conditional F in the CAD "
    "model is below 10 (Supplementary Methods 13; Supplementary Results 2)."
    % (_CASC_F[0][0], _CASC_F[0][1], float(_CF_MIN["cond_F"]), _CF_MIN["exposure"]),
    [("model","Model","str"),("outcome","Outcome","str"),("exposure","Exposure","str"),("nsnp","nSNP","int"),
     ("direct_b","Direct β","b"),("direct_se","Direct SE","se"),("direct_p","Direct P","p"),
     ("total_b","Total β","b"),("total_p","Total P","p"),("cond_F","Conditional F","b")],
    [dict(_r, model=_EUR_MODEL[_r["model"]]) for _r in _CASC_D9],
    blocks=[("Conditional F of each exposure under seven settings for the sampling covariance between exposures",
             [("Model", "str"), ("Outcome", "str"), ("Exposure", "str")] + [(lab, "b") for _, lab in _CF_SET], _CF_ROWS)] + _SBP_BLOCKS,
    note="Key contrasts: BMI remains associated with HF after accounting for the other modelled traits. In the CAD model that includes SBP, BMI's coefficient was estimated with BMI-adjusted SBP associations; with SBP from a source without BMI adjustment the comparison is inconclusive, because SBP's conditional F was below 10 (SBP-source blocks above; Supplementary Results 2). For T2D liability, no conditional association was detected after accounting for BMI and CAD, and the CAD-mediated fraction of its total association is unstable across covariance assumptions and is not summarised by a single proportion (main Figure 2c). The marginal LDL→stroke association is no longer detected. "
         "In the conditional-F block, the sampling covariance is the covariance between the exposures' estimation errors; an identity matrix means no sampling correlation, which gives the same F as zero covariance.")

# ---------- S3b: MVMR robust ----------
# A3.7 (2026-10-24). The Q-minimisation column was v4.7's estimate, made with cor(BX) (the correlation of the variant-exposure ASSOCIATIONS) as the sampling correlation. It is replaced by the
# estimate with the correlation estimated from null variants (results/v48/mvmr_robust_v48.csv, script 17b, pcor 'est'), with its bias-corrected and accelerated (BCa) bootstrap interval and P; the same estimate under
# no correlation and under common correlations of -0.3 and +0.3 follows as a block. IVW and MVMR-Egger are not changed (script 17b asserts they reproduce mvmr_robust.csv; re-asserted here).
_RB = read_csv("mvmr_robust.csv")
_RB48 = read_csv("v48/mvmr_robust_v48.csv")


def _rb48(model, exposure, estimator, pcor):
    hit = [r for r in _RB48 if r["model"] == model and r["exposure"] == exposure and r["estimator"] == estimator and r["pcor"] == pcor]
    assert len(hit) == 1, f"S3b: mvmr_robust_v48.csv has {len(hit)} rows for {model} {exposure} {estimator} {pcor}"
    return hit[0]


_QM = "Q-minimisation (qhet)"          # the estimator's name in the analysis file; it is never printed (F50 refuses 'qhet' in a workbook cell)
_BCA_B = {int(float(r["B"])) for r in _RB48 if r["ci"].startswith("BCa")}
assert len(_BCA_B) == 1, "S3b: the BCa rows disagree on the number of bootstrap replicates"
_BCA_B = _BCA_B.pop()
assert all(float(r["n_nonconv"]) == 0 for r in _RB48 if r["ci"].startswith("BCa")), "S3b: a Q-minimisation bootstrap has non-converged fits, which the caption says there are none of"
# a bootstrap P is twice the smaller tail fraction, so the smallest non-zero value is 2/B; a printed 0 means no replicate fell on the far side of zero
assert min(float(r["p"]) for r in _RB48 if r["ci"].startswith("BCa") and float(r["p"]) > 0) >= 2.0 / _BCA_B - 1e-12, "S3b: a bootstrap P is smaller than 2/B, the resolution of the two-sided percentile P"
_BOOT_P_FLOOR = "<%g" % (2.0 / _BCA_B)


def _boot_p(v):
    return _BOOT_P_FLOOR if float(v) == 0.0 else v


_S3B_ROWS, _S3B_BLOCK = [], []
for _r in _RB:
    _m, _e = _r["model"], _r["exposure"]
    _iv, _eg, _q = _rb48(_m, _e, "MVMR-IVW", "not used"), _rb48(_m, _e, "MVMR-Egger (oriented on first exposure)", "not used"), _rb48(_m, _e, _QM, "est")
    assert abs(float(_r["ivw_b"]) - float(_iv["b"])) < 1e-9 and abs(float(_r["egger_b"]) - float(_eg["b"])) < 1e-9, f"S3b: IVW / Egger of {_m} {_e} differ from mvmr_robust_v48.csv"
    assert abs(float(_r["qhet_b"]) - float(_rb48(_m, _e, _QM, "corBX_shipped")["b"])) < 1e-9, f"S3b: the shipped qhet estimate of {_m} {_e} differs from the corBX_shipped row"
    _S3B_ROWS.append(dict(_r, model=_EUR_MODEL[_m], ivw_p=repr(_d9_p(_m, _e, _r["ivw_b"], _iv["se"])), q_b=_q["b"], q_lo=_q["lo"], q_hi=_q["hi"], q_p=_boot_p(_q["p"])))
    _s = {k: _rb48(_m, _e, _QM, k) for k in ("identity", "cs-0.3", "cs+0.3")}
    _S3B_BLOCK.append([_EUR_MODEL[_m], _r["outcome"], _e] + [_s[k][c] for k in ("identity", "cs-0.3", "cs+0.3") for c in ("b", "lo", "hi")])
# Which direct effects keep a Q-minimisation interval that excludes zero: derived from the file, then the sentence is composed from it
_ex0 = lambda lo, hi: float(lo) > 0 or float(hi) < 0
_S3B_NULLS, _S3B_KEPT = [], 0
for _r in _RB:
    _iv = _rb48(_r["model"], _r["exposure"], "MVMR-IVW", "not used")
    _qs = [_rb48(_r["model"], _r["exposure"], _QM, k) for k in ("est", "identity", "cs-0.3", "cs+0.3")]
    if _ex0(_iv["lo"], _iv["hi"]):
        assert all(_ex0(q["lo"], q["hi"]) for q in _qs), f"S3b caption: {_r['model']} {_r['exposure']} excludes zero under IVW but not under every Q-minimisation setting"
        _S3B_KEPT += 1
    else:
        assert not any(_ex0(q["lo"], q["hi"]) for q in _qs), f"S3b caption: {_r['model']} {_r['exposure']} includes zero under IVW but not under every Q-minimisation setting"
        _S3B_NULLS.append((_r["exposure"], _r["outcome"]))
assert sorted(_S3B_NULLS) == [("LDL", "Stroke"), ("T2D", "HF")] and _S3B_KEPT == len(_RB) - 2, \
    "S3b caption names T2D→heart failure and LDL→stroke as the two null IVW effects; the file gives %s (%d kept)" % (_S3B_NULLS, _S3B_KEPT)
write_sheet(wb, "S3b_MVMR_robust",
    "Table S3b | Multivariable MR robustness: an orientation-based multivariable Egger regression (variants oriented "
    "on the primary exposure, the intercept serving as the directional-pleiotropy test) and Q-minimisation "
    "direct effects for the same models as Table S3. Direct slopes survive across estimators; the multivariable-Egger "
    "intercept is orientation-dependent for the CAD-outcome models (InSIDE bounded, not absent). "
    "Q-minimisation uses the sampling correlation between exposures estimated from null variants (|z| < 1 for each pair, corrected for that truncation), "
    "not the correlation of the variant–exposure associations. Its 95% intervals are bias-corrected and accelerated (BCa) bootstrap intervals over variants "
    "(B = {B:,}; no non-converged fits), repeated in the block below with no correlation and with common correlations of −0.3 and +0.3. "
    "Every direct effect whose IVW interval excludes zero keeps a Q-minimisation interval that excludes zero, and the two null IVW effects "
    "(T2D→heart failure, LDL→stroke) stay null. IVW P values are two-sided normal-theory values (β/SE), the convention of the β ± 1.96 SE interval; "
    "the multivariable-Egger P values are the t-based values of that regression.".format(B=_BCA_B),
    [("model","Model","str"),("outcome","Outcome","str"),("exposure","Exposure","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_p","IVW P","p"),
     ("egger_b","mv-Egger β","b"),("egger_p","mv-Egger P","p"),
     ("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
     ("q_b","Q-minimisation β","b"),("q_lo","Q-minimisation 95% BCa interval, low","b"),("q_hi","Q-minimisation 95% BCa interval, high","b"),
     ("q_p","Q-minimisation bootstrap P","p")],
    _S3B_ROWS,
    blocks=[("Q-minimisation under no sampling correlation and under common sampling correlations of −0.3 and +0.3: estimate and 95% BCa bootstrap interval",
             [("Model", "str"), ("Outcome", "str"), ("Exposure", "str")]
             + [(f"{lab}: {c}", "b") for lab in ("No correlation", "Correlation −0.3", "Correlation +0.3") for c in ("β", "low", "high")], _S3B_BLOCK)],
    note="The bootstrap P is two-sided (twice the smaller tail fraction of the %s bootstrap estimates); %s means no estimate fell on the far side of zero." % (f"{_BCA_B:,}", _BOOT_P_FLOOR))

# ---------- S4: CAUSE ----------
write_sheet(wb, "S4_CAUSE",
    "Table S4 | CAUSE analysis of 10 headline edges, separating correlated pleiotropy from causation. A negative "
    "Δ-ELPD z (sharing-vs-causal) with P < 0.05 favours the causal model; γ is the causal effect (posterior "
    "median, 95% credible interval); q is the proportion of variants showing correlated pleiotropy.",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("n_merged","N variants","int"),
     ("z_sharing_vs_causal","Δ-ELPD z","b"),("p","P","p"),
     ("gamma_med","γ (median)","b"),("gamma_lo","γ low","b"),("gamma_hi","γ high","b"),
     ("eta_med","η (median)","b"),("q_med","q (median)","b"),("verdict","Model comparison","str")],
    read_csv("cause_headline.csv"),
    note="For CAD→HF the causal model is strongly favoured; for CAD→T2D and HF→T2D it is favoured (reciprocal feedback); T2D→HF and HbA1c→T2D return as sharing.")

# ---------- S4b: CAUSE neg control ----------
write_sheet(wb, "S4b_CAUSE_negcontrol",
    "Table S4b | CAUSE correlated-marker negative control on confounded-not-causal lipid pairs. CAUSE misclassifies HDL→CAD as "
    "causal — a documented failure mode for correlated-marker exposures — so every lipid CAUSE result is read "
    "alongside multivariable MR (Table S9).",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("n_merged","N variants","int"),
     ("z_sharing_vs_causal","Δ-ELPD z","b"),("p","P","p"),
     ("gamma_med","γ (median)","b"),("gamma_lo","γ low","b"),("gamma_hi","γ high","b"),
     ("q_med","q (median)","b"),("expected","Expected","str"),("verdict","CAUSE model comparison","str")],
    read_csv("cause_negcontrol_pairs.csv"))

# ---------- S5: staging ledger ----------
# C049. The ledger's analysis vocabulary calls the two reverse-effect verdicts DISCORDANT and
# DISCORDANT_CAVEATED. The manuscript calls the same two things "directionally supported reverse
# association" and "statistically supported but pleiotropy-caveated", and "discordant" invites the
# reading that the staging order was contradicted, which is the opposite of what these verdicts say
# (every reverse effect runs from a stage-4 disease back into a stage-2 trait). The workbook is the
# reader-facing surface, so it is renamed here, once, and applied to BOTH sheets that print a
# verdict. The analysis CSVs keep the original tokens — main Figure 1 maps them to colours and
# legend labels — so scripts/verify_rebuttal_r{2,3,4}.py were updated to assert this vocabulary on
# the workbook and to map the CSV tokens through the same table.
# A4f (2026-10-24, C-18): the workbook prints reader words, not the upper-case analysis tokens: concordant, indeterminate, reverse-supported, reverse-caveated.
VERDICT_RENAME = {"CONCORDANT": "concordant",
                  "INDETERMINATE": "indeterminate",
                  "DISCORDANT": "reverse-supported",
                  "DISCORDANT_CAVEATED": "reverse-caveated",
                  "DISC_CAVEATED": "reverse-caveated"}


def rename_verdicts(rows, keys):
    seen = set()
    for r in rows:
        for k in keys:
            if k in r and r[k] in VERDICT_RENAME:
                r[k] = VERDICT_RENAME[r[k]]
            if k in r and r[k]:
                seen.add(r[k])
    assert not (seen & set(VERDICT_RENAME)), \
        "verdict rename missed a value: %s" % sorted(seen & set(VERDICT_RENAME))   # (every key is upper case, every printed value lower case: a surviving token is a miss)
    return rows


# Round 8b (review). The ledger is a DERIVED output of forward_local_edges.csv, and it shipped
# for seven weeks older than that input - across the round-7 HbA1c provenance correction, which
# flips exactly one Steiger call. Nothing noticed, because no gate compared the two sheets and no
# gate compared their timestamps. Both are asserted now, before the sheet is written.
_LEDGER_SRC = os.path.join(RES, "staging_ledger_native.csv")
_LEDGER_IN = os.path.join(RES, "forward_local_edges.csv")
assert os.path.getmtime(_LEDGER_SRC) >= os.path.getmtime(_LEDGER_IN), (
    "staging_ledger_native.csv is OLDER than forward_local_edges.csv: re-run "
    "scripts/57_ledger_native.py before building the workbook")
_LEDGER = rename_verdicts(read_csv("staging_ledger_native.csv"), ["verdict"])
# Cross-sheet identity: S5's reverse-edge Steiger call is the same fact as S2's, read from the same
# file, so the two sheets must agree edge by edge.
_S2_STEIGER = {(r["exposure"], r["outcome"]): str(r.get("steiger_correct", "")).strip().upper()
               for r in read_csv("forward_local_edges.csv")}
for _r in _LEDGER:
    _rev = _r.get("rev_edge", "")
    if "->" not in _rev and "\u2192" not in _rev:
        continue
    _x, _y = _rev.replace("\u2192", "->").split("->")[:2]
    _s2 = _S2_STEIGER.get((_x.strip(), _y.strip()))
    _s5 = str(_r.get("rev_steiger_correct", "")).strip().upper()
    assert _s2 is None or _s2 == _s5, (
        "S5 and S2 disagree on the Steiger call for %s->%s: S5 says %s, S2 says %s"
        % (_x, _y, _s5, _s2))
_LEDGER_VC = {}
for _r in _LEDGER:
    _LEDGER_VC[_r["verdict"]] = _LEDGER_VC.get(_r["verdict"], 0) + 1
assert set(_LEDGER_VC) <= {"concordant", "indeterminate", "reverse-supported", "reverse-caveated"}, \
    "S5 verdict vocabulary is not the documented one: %s" % sorted(_LEDGER_VC)
write_sheet(wb, "S5_staging_ledger",
    "Table S5 | Assessment of reverse associations across stages, on NATIVE effect-size scales. "
    "Each of 15 AHA stage transitions is tested against its reverse edge by comparing the reverse 95% confidence "
    "interval, in that edge's own units, with a negligibility threshold set for the outcome's scale (log(1.05) = 0.049 "
    "log-odds for binary outcomes; 1 mmHg for SBP; 0.05 SD otherwise). Cross-direction power comparisons are avoided "
    "because forward and reverse estimands are measured on different scales; a power-based minimum detectable "
    "effect and a fixed-bound equivalence statistic are retained in the last two columns for reference only. "
    "The thresholds are clinical judgements, and Table S5b reports the sensitivity of each classification to the choice of thresholds.",
    [("transition","Transition","str"),("stage_X","Stage X","int"),("stage_Y","Stage Y","int"),
     ("b_fwd","Forward β","b"),("p_fwd","Forward P","p"),
     ("rev_edge","Reverse edge","str"),("b_rev","Reverse β","b"),("p_rev","Reverse P","p"),("n_rev","Reverse nSNP","int"),
     ("rev_ci_lo","Rev. CI low","b"),("rev_ci_hi","Rev. CI high","b"),
     ("rev_units","Rev. units","str"),("rev_bound","Negligibility threshold","b"),
     ("rev_steiger_correct","Rev. Steiger","str"),("rev_egger_int_p","Rev. Egger int. P","b"),
     ("evidence_label","Evidence label","str"),("verdict","Classification","str"),("knife_edge","Borderline","str"),
     ("legacy_mde","80% MDE (reference only)","b"),("legacy_tost_p","Fixed-bound TOST P (reference only)","b")],
    _LEDGER,
    note="Classification vocabulary. Concordant: the reverse 95%% confidence interval lies entirely within plus or minus the "
         "negligibility threshold, or the reverse edge is Steiger-wrong-direction, so it is not treated as "
         "directionally supported evidence of a reverse effect (confounding, index-event bias and other "
         "pleiotropic mechanisms remain possible). Indeterminate: the interval spans both zero and the threshold, so a "
         "null and a material reverse effect cannot be separated. Reverse-supported: a directionally "
         "supported reverse association: the reverse edge excludes zero, exceeds the threshold, is "
         "Steiger-correct and carries no directional pleiotropy. Reverse-caveated: statistically supported "
         "but pleiotropy-caveated: as reverse-supported, except that the reverse edge's MR-Egger intercept "
         "is non-zero (P < 0.05), so the estimate is statistically non-null but pleiotropy-caveated; its causal "
          "interpretation and magnitude are uncertain. "
         "Counts here: %d concordant, %d indeterminate, %d reverse-supported (HF→T2D, Stroke→T2D) and %d "
         "reverse-caveated (CAD→SBP index-event; CAD→T2D feedback-with-caveat, consistent with the "
         "pleiotropy-robust re-estimation of the same reverse edges — a different estimator set on the same "
         "data, not an independent replication). All four reverse effects point into a lower-stage trait as "
         "compatible with feedback, index-event bias and/or residual pleiotropy rather than reverse stage "
          "progression. BMI→Stroke is flagged "
         "borderline: its reverse CI limit (+0.0505) sits 0.0005 from the 0.05 SD threshold, so that classification "
         "would flip under trivial re-rounding. The last two columns are retained for reference only and "
         "are not used for any classification."
         % (_LEDGER_VC.get("concordant", 0), _LEDGER_VC.get("indeterminate", 0),
            _LEDGER_VC.get("reverse-supported", 0), _LEDGER_VC.get("reverse-caveated", 0)))

# ---------- S5b: staging-ledger bound sensitivity ----------
# The negligibility bounds in S5 are clinical judgements. This sheet is the answer to "what if you
# had chosen differently": every verdict across a sweep, produced by scripts/58_ledger_bound_sensitivity.py.
_bs = rename_verdicts(read_csv("staging_ledger_bound_sensitivity.csv"),
                      ["very tight", "tight", "PRIMARY", "loose", "very loose"])
write_sheet(wb, "S5b_ledger_bound_sensitivity",
    "Table S5b | Sensitivity of the reverse-association classifications to the choice of thresholds. Each transition's classification under five negligibility-threshold "
    "scenarios, from very tight (odds ratio 1.01 / 0.5 mmHg / 0.02 SD) to very loose (odds ratio 1.20 / 5 mmHg / "
    "0.20 SD); the PRIMARY column is the rule reported in Table S5. In the Stability column, stable means a transition's classification is the same in all five scenarios, and bound-sensitive means it changes. The concordant/indeterminate split is "
    "threshold-dependent, but the main conclusion is not: under every scenario each reverse effect in the "
    "reverse-supported and reverse-caveated family runs from a stage-4 disease into a stage-2 trait — compatible "
    "with feedback, index-event bias and/or residual pleiotropy — and none reverses the staging order.",
    [("transition","Transition","str"),
     ("very tight","Very tight","str"),("tight","Tight","str"),("PRIMARY","PRIMARY","str"),
     ("loose","Loose","str"),("very loose","Very loose","str"),
     ("stability","Stability","str")],
    _bs,
    note="Classification vocabulary is defined in the footnote to Table S5; the same four classifications are used here.")

# ---------- S6: cross-ancestry comparison ----------
write_sheet(wb, "S6_crossanc_edges",
    "Table S6 | Cross-ancestry comparison of every shared edge between European and East Asian (Biobank Japan) "
    "networks: effect sizes, P-values, direction concordance and joint significance.",
    [("edge","Edge","str"),("EUR_b","EUR β","b"),("EUR_p","EUR P","p"),
     ("EAS_b","EAS β","b"),("EAS_p","EAS P","p"),
     ("dir_concordant","Dir. concordant","str"),("both_sig","Both significant","str")],
    read_csv("eur_vs_eas_comparison.csv"))

# ---------- S7: EAS networks ----------
write_sheet(wb, "S7_EAS_BBJ",
    "Table S7 | East Asian MR network, Biobank Japan (BBJ). IVW primary estimate with weighted-median and MR-Egger "
    "sensitivity and Steiger direction.",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
     ("wm_b","WM β","b"),("egger_b","Egger β","b"),("steiger","Steiger correct","str")],
    read_csv("network_eas_edges.csv"))

write_sheet(wb, "S7_EAS_TPMI",
    "Table S7 (cont.) | East Asian MR network, Taiwan Precision Medicine Initiative (TPMI). Full results.",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
     ("egger_b","Egger β","b"),("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
     ("wm_b","WM β","b"),("Q","Cochran Q","b"),("Q_p","Q P","p"),
     ("steiger_correct","Steiger correct","str"),("steiger_p","Steiger P","p")],
    read_csv("network_tpmi_full.csv"))

# ---------- S7b: EAS meta ----------
def merge_meta():
    fx = {(r["exposure"], r["outcome"]): r for r in read_csv("network_eas_meta_fixed.csv")}
    rd = {(r["exposure"], r["outcome"]): r for r in read_csv("network_eas_meta_random.csv")}
    out = []
    for k, r in fx.items():
        rr = rd.get(k, {})
        out.append({"exposure": k[0], "outcome": k[1], "nsnp": r.get("nsnp"),
                    "fx_b": r.get("ivw_b"), "fx_se": r.get("ivw_se"), "fx_p": r.get("ivw_p"),
                    "rd_b": rr.get("ivw_b"), "rd_se": rr.get("ivw_se"), "rd_p": rr.get("ivw_p"),
                    "steiger": r.get("steiger")})
    return out
# C057. The Results now cite Table S7b for the East-Asian meta staging numbers, which live in
# staging_eas_meta_exact.csv (written by 77_eas_meta_staging_exact.py). They are appended as a
# separate block rather than retyped into the legend.
_EASSTAGE = read_csv("staging_eas_meta_exact.csv")
assert _EASSTAGE, "S7b: staging_eas_meta_exact.csv is empty"
_EASSTAGE_COLS = [("Meta model", "str"), ("Edges tested", "int"), ("Bonferroni threshold", "p"),
                  ("Retained edges", "int"), ("Nodes carrying a retained edge", "int"),
                  ("Cross-stage edges", "int"), ("Forward", "int"), ("Backward", "int"),
                  ("Concordance", "b"), ("Orderings ≥ observed", "int")]
_EASSTAGE_ROWS = [[r["variant"], r["edges_meta"], r["bonferroni"], r["retained_edges"], r["nodes"],
                   r["cross"], r["forward"], r["backward"], r["concordance"], r["perm_ge"]]
                  for r in _EASSTAGE]
_EASSTAGE_ROWS2 = [[r["variant"], r["perm_total"], r["exact_p"]] for r in _EASSTAGE]
write_sheet(wb, "S7b_EAS_meta",
    "Table S7b | Inverse-variance meta-analysis of the two East Asian hospital cohorts (BBJ + TPMI), fixed- and "
    "random-effects, and the staging result the meta networks support. Fixed-vs-random divergence is reported "
    "because high-heterogeneity edges are borderline at Bonferroni (e.g. T2D→BMI).",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("fx_b","Fixed β","b"),("fx_se","Fixed SE","se"),("fx_p","Fixed P","p"),
     ("rd_b","Random β","b"),("rd_se","Random SE","se"),("rd_p","Random P","p"),
     ("steiger","Steiger correct","str")],
    merge_meta(),
    blocks=[("Staging result for the two East Asian meta networks (exact enumerated null)",
             _EASSTAGE_COLS, _EASSTAGE_ROWS),
            ("Exact permutation null for the same two networks",
             [("Meta model", "str"), ("Distinct stage orderings enumerated", "int"),
              ("Exact P", "b")], _EASSTAGE_ROWS2)],
    note="Concordance is the fraction of cross-stage retained edges pointing forward in stage order. The null is "
         "ENUMERATED, not sampled: every distinct assignment of stage labels to the nodes that carry a retained "
         "edge is scored, so the exact P is the proportion of those orderings whose concordance is at least the "
         "observed one. The two meta networks retain different edge sets, hence different node counts and "
         "different enumeration sizes.")

# ---------- S8: triangulation ----------
# C044. The footnote and Supplementary Methods 9 both promise weighted median, weighted mode,
# penalised weighted median, radial IVW and leave-one-locus-out for the population KoGES edge, plus a
# no-overlap Taiwan Biobank waist comparator. The sheet shipped IVW/WM/Egger only. The KoGES values
# below are parsed from the analysis outputs that produced them. The Taiwan Biobank comparator values
# reach triangulation_summary.txt as literals written by 31_triangulation_summary.py, not from a saved
# analysis output, and are read and shipped only when INCLUDE_TWB is set (2026-09-28).
_H4 = io.open(os.path.join(RES, "h4_leandiabetes.txt"), encoding="utf-8").read()

_m = re.search(r"Population KoGES DM->BMI:\s*(\d+)\s+harmonised instruments", _H4)
assert _m, "S8: cannot read the KoGES DM->BMI instrument count from h4_leandiabetes.txt"
_KOGES_NSNP = int(_m.group(1))

def _h4_est(label):
    m = re.search(r"^\s*" + re.escape(label) + r"\s+b=([-+\d.eE]+)\s+se=([-+\d.eE]+)\s+p=([-+\d.eE]+)",
                  _H4, re.M)
    assert m, f"S8: estimator '{label}' not found in h4_leandiabetes.txt"
    return m.group(1), m.group(2), m.group(3)

_m = re.search(r"^Effect \(Mod\.2nd\)\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+[-+\d.eE]+\s+([-+\d.eE]+)",
               _H4, re.M)
assert _m, "S8: radial-IVW (Mod.2nd) line not found in h4_leandiabetes.txt"
_RADIAL = _m.groups()

if INCLUDE_TWB:
    _TRI = io.open(os.path.join(RES, "triangulation_summary.txt"), encoding="utf-8").read()
    _m = re.search(r"KoGES-DM->TWB-Waist\s+\S+\s+\S+\s+(\d+)\s+([-+\d.]+)\s+([\d.eE+-]+)\s+"
                   r"([-+\d.]+)\s+([\d.eE+-]+)", _TRI)
    assert _m, "S8: the KoGES-DM -> Taiwan-Biobank-waist comparator row is not in triangulation_summary.txt"
    _TWB = _m.groups()          # nsnp, ivw_b, ivw_p, wm_b, wm_p

_S8_EST_COLS = [("Estimator", "str"), ("Edge", "str"), ("nSNP", "int"),
                ("Estimate (β)", "b"), ("SE", "se"), ("P", "p"), ("Note", "str")]
_KEDGE = "KoGES DM→BMI"                    # A4f (C-18): reader words, not the analysis ids KoGES_DM / KoGES_BMI
_S8_EST_ROWS = []
for _lbl, _disp in [("Inverse variance weighted", "Inverse-variance weighted (primary)"),
                    ("MR Egger", "MR-Egger"),
                    ("Weighted median", "Weighted median"),
                    ("Weighted mode", "Weighted mode"),
                    ("Penalised weighted median", "Penalised weighted median")]:
    _b, _se, _p = _h4_est(_lbl)
    _S8_EST_ROWS.append([_disp, _KEDGE, _KOGES_NSNP, _b, _se, _p, ""])
_S8_EST_ROWS.append(["Radial IVW (modified 2nd-order weights)", _KEDGE, _KOGES_NSNP,
                     _RADIAL[0], _RADIAL[1], _RADIAL[2], "7 radial Q-outliers flagged"])
# h4_leandiabetes.txt prints P to four decimals, so two estimators come back as "0.0000". Printing a
# P of exactly zero in a published table is false. The weighted-median P exists at full precision in
# the canonical triangulation table, so read it from there; the penalised weighted median has no
# full-precision source anywhere in results/, so it is reported as a bound rather than invented.
_KTRI = next(r for r in read_csv("koges_triangulation.csv")
             if r["exposure"] == "KoGES_DM" and r["outcome"] == "KoGES_BMI")
for _row in _S8_EST_ROWS:
    if _row[0] == "Weighted median" and _row[1] == _KEDGE:
        assert abs(float(_row[3]) - float(_KTRI["wm_b"])) < 5e-4, \
            "S8: the weighted-median estimate disagrees between h4_leandiabetes.txt and koges_triangulation.csv"
        # Round 10: this row printed the SE of one bootstrap run (the seeded h4 run) beside the P of another
        # (the unseeded 29_koges_mr.R run), so |b|/SE implied P = 3.9e-9 against a printed 1.9e-8. A first
        # fix took all three cells from h4, which left ONE estimate with two P values on one sheet (the main
        # row above and this block). Every cell now comes from the run the main row and Supplementary
        # Figure S6b use: b and P from koges_triangulation.csv, SE implied by them (two-sided normal, as
        # TwoSampleMR computes P), and labelled as implied.
        from statistics import NormalDist
        _row[3], _row[5] = _KTRI["wm_b"], _KTRI["wm_p"]
        _row[4] = f"{abs(float(_KTRI['wm_b'])) / NormalDist().inv_cdf(1 - float(_KTRI['wm_p']) / 2):.4f}"
        _row[6] = "same bootstrap run as the main row; SE implied by β and P"
    elif float(_row[5]) == 0.0:
        _row[5] = "< 0.0001"
        _row[6] = (_row[6] + "; " if _row[6] else "") + "P below the precision of the deposited output"
if INCLUDE_TWB:
    _S8_EST_ROWS.append(["Inverse-variance weighted", "KoGES DM→Taiwan Biobank waist", _TWB[0], _TWB[1], "", _TWB[2],
                         "Taiwan Biobank population comparator; no sample overlap with KoGES"])
    _S8_EST_ROWS.append(["Weighted median", "KoGES DM→Taiwan Biobank waist", _TWB[0], _TWB[3], "", _TWB[4],
                         "Taiwan Biobank population comparator; MC4R instrument absent"])

_LOO = re.findall(r"^\s*drop (rs\d+)\s+b=([-+\d.eE]+)\s+p=([-+\d.eE]+)", _H4, re.M)
assert len(_LOO) == _KOGES_NSNP, \
    "S8: %d leave-one-out rows for %d instruments" % (len(_LOO), _KOGES_NSNP)
_m = re.search(r"LOO range \[([-+\d.]+),\s*([-+\d.]+)\]", _H4)
assert _m, "S8: the leave-one-out range line is not in h4_leandiabetes.txt"
_LOO_RANGE = _m.groups()
_S8_LOO_COLS = [("Instrument dropped", "str"), ("Edge", "str"), ("nSNP", "int"),
                ("IVW β", "b"), ("P", "p")]
_S8_LOO_ROWS = [[s, _KEDGE, _KOGES_NSNP - 1, b, p] for s, b, p in _LOO]

# A4f (C-18): the exposure and outcome cells of the main S8 table read 'KoGES DM', 'KoGES BMI', 'KoGES waist' (the analysis CSV keeps its ids; it is read by figures and by the checks above).
_KG_READER = {"KoGES_DM": "KoGES DM", "KoGES_BMI": "KoGES BMI", "KoGES_WAIST": "KoGES waist"}
_S8_ROWS_MAIN = [dict(r, exposure=_KG_READER[r["exposure"]], outcome=_KG_READER[r["outcome"]]) for r in read_csv("koges_triangulation.csv")]
assert len(_S8_ROWS_MAIN) == len(read_csv("koges_triangulation.csv")) and not any("_" in r["exposure"] + r["outcome"] for r in _S8_ROWS_MAIN), "S8: an analysis id survived in the main table"
write_sheet(wb, "S8_triangulation",
    "Table S8 | Population-vs-hospital triangulation of the diabetes→adiposity (T2D→BMI) edge. Within the "
    "population-based KoGES cohort, DM→BMI/waist (population) is compared with the hospital BBJ/TPMI estimates; "
    "the forward BMI→DM positive control is intact.",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
     ("wm_b","WM β","b"),("wm_p","WM P","p"),
     ("egger_b","Egger β","b"),("egger_int","Egger int.","bsci"),("egger_int_p","Egger int. P","p"),
     ("Q_p","Q P","p"),("meanF","Mean F","b"),("steiger","Steiger correct","str")],
    _S8_ROWS_MAIN,
    blocks=[(("Robust-estimator suite for the population KoGES DM→BMI edge, and the no-overlap "
              "Taiwan Biobank waist comparator (Supplementary Methods 9)") if INCLUDE_TWB else
             "Robust-estimator suite for the population KoGES DM→BMI edge (Supplementary Methods 9)",
             _S8_EST_COLS, _S8_EST_ROWS),
            ("Leave-one-locus-out: IVW re-estimated dropping each KoGES DM instrument in turn",
             _S8_LOO_COLS, _S8_LOO_ROWS)],
    note="In the population-based KoGES cohort the DM→BMI IVW estimate (−0.043) is close to the hospital TPMI edge (−0.046) "
         "but imprecise (IVW-random null); the pleiotropy-robust estimators in the robust-estimator block agree in sign but not in "
         "significance, and no directional pleiotropy was detected by the Egger-intercept test. The population cohort therefore "
         "neither confirmed nor excluded hospital ascertainment, and a causal effect of diabetes on BMI is not established. "
         "The conservative two-cohort Hartung–Knapp meta-analysis is non-significant "
         "(95%% CI [−0.40, +0.26], P = 0.22; k = 2, I² = 0.76). Leave-one-locus-out does not flip the sign: the "
         "IVW estimate ranges over [%s, %s] across the nine single-instrument drops, and the two adiposity loci "
         "(MC4R rs6567160, 12q24 rs2074356) are the drops that move it most negative. %s"
         "The forward BMI→DM positive control is intact."
         % (_LOO_RANGE[0], _LOO_RANGE[1],
            "Estimator standard errors are not reported for the Taiwan Biobank comparator because the "
            "deposited summary does not carry them. " if INCLUDE_TWB else ""))

# ---------- S9: ApoB MVMR ----------
# A4f (2026-10-24, C-18): the Model column printed the analysis ids (ApoB_CAD, LDL_HDL_TG_630, ...). A reader label is composed from the rows of the model (its outcome and the exposures it holds), as the
# S3 labels are, and the full-instrument-density fit says so. Six models, six distinct labels.
_S9_ROWS = read_csv("mvmr_apob.csv") + read_csv("mvmr_lipid_fulldensity.csv")
_S9_MODEL = {}
for _m9 in dict.fromkeys(r["model"] for r in _S9_ROWS):
    _r9 = [r for r in _S9_ROWS if r["model"] == _m9]
    assert len({r["outcome"] for r in _r9}) == 1 and _r9[0]["outcome"] == "CAD", f"S9: model {_m9} has no single CAD outcome"
    _S9_MODEL[_m9] = f"CAD on {_join_and([r['exposure'] for r in _r9])}" + (", full instrument density" if _m9.endswith("_630") else "")
assert len(set(_S9_MODEL.values())) == len(_S9_MODEL) == 6, f"S9: the reader labels of the models are not six distinct strings: {_S9_MODEL}"
# 2026-10-25 (v4.8 A5.1, D9): the direct P of these multivariable-IVW fits is the normal-theory P of b / se too, because the interval Supplementary Figure S7 draws for them is b -/+ 1.96 se
# (figures/fig6.R; asserted below) and the Results print the same P: one convention for the estimator in every surface. Extending D9's named list (S3, S3b, S12b) to this sheet keeps the
# workbook equal to the Results sentence that quotes it. The files' own t-based direct_p is not printed.
_FIG6 = io.open(os.path.join(BASE, "figures", "fig6.R"), encoding="utf-8").read()
assert all(s in _FIG6 for s in ("ax$lo<-ax$b-1.96*ax$se", "hd$lo<-hd$b-1.96*hd$se", "fd$lo<-fd$b-1.96*fd$se")), "S9: Supplementary Figure S7 no longer draws b -/+ 1.96 se for the multivariable fits, so the D9 normal-theory P no longer matches its interval"
for _r9 in _S9_ROWS:
    _b9, _s9 = float(_r9["direct_b"]), float(_r9["direct_se"])
    _p9 = mvmr_ivw_normal_p(_b9, _s9, _b9 - 1.96 * _s9, _b9 + 1.96 * _s9, what=f"S9 {_r9['model']} {_r9['exposure']} MVMR-IVW")
    assert _p9 <= float(_r9["direct_p"]) * (1 + 1e-9), f"S9: the normal-theory P of {_r9['model']} {_r9['exposure']} exceeds the recorded t-based P"
    _r9["direct_p"] = repr(_p9)
    _r9["model"] = _S9_MODEL[_r9["model"]]
write_sheet(wb, "S9_ApoB_MVMR",
    "Table S9 | Atherogenic-axis multivariable MR. ApoB retains a direct CAD effect representing the atherogenic "
    "lipoprotein axis; ApoB and LDL are too collinear to separate (conditional F collapses when co-modelled), so the "
    "claim is axis-level. The full-instrument-density models are included in the same sheet: the HDL→CAD direct "
    "effect attenuates by about half at full density but a residual survives, which is why HDL non-causality is "
    "not declared from MVMR alone. Direct P values are two-sided normal-theory values of the multivariable IVW estimate (β/SE).",
    [("model","Model","str"),("outcome","Outcome","str"),("exposure","Exposure","str"),("nsnp","nSNP","int"),
     ("direct_b","Direct β","b"),("direct_se","Direct SE","se"),("direct_p","Direct P","p"),
     ("total_b","Total β","b"),("total_p","Total P","p"),("cond_F","Conditional F","b")],
    _S9_ROWS)

# ---------- S10: standardisation ----------
# C046. "Comparable" was computed from the EXPOSURE units alone, so 16 edges whose OUTCOME is HbA1c
# or eGFR were flagged comparable here while Table S15 and the Methods declare those two traits
# readable on sign only. The rule now requires BOTH sides (scripts/14_standardise.py) and the column
# says which quantity it is about.
_STD = read_csv("edges_standardised.csv")
_STD_BAD = [r["edge"] for r in _STD
            if str(r.get("comparable")) == "True" and (r["exposure"] in ("HbA1c", "eGFR")
                                                       or r["outcome"] in ("HbA1c", "eGFR"))]
assert not _STD_BAD, (
    "S10: %d edges are still flagged magnitude-comparable although HbA1c/eGFR is on one side "
    "(Table S15 calls those sign-only). Re-run 14_standardise.py. Offenders: %s"
    % (len(_STD_BAD), _STD_BAD[:8]))
write_sheet(wb, "S10_standardised",
    "Table S10 | Cross-ancestry scale standardisation. Effect sizes on native and per-SD scales; only SBP required "
    "rescaling (EUR per-mmHg → per-SD, SD = 19.3 mmHg), computed from the full-precision IVW estimate rather than "
    "the rounded native value shown. Magnitudes are comparable only where BOTH the exposure and the outcome are on "
    "a common scale in the two ancestries: HbA1c and eGFR are read on sign concordance alone (Table S15), so every "
    "edge with either trait on either side is flagged not magnitude-comparable rather than rescaled. In the "
    "units columns, \"per-log-OR\" is shorthand for per unit increase in log-odds liability of a binary trait.",
    [("edge","Edge","str"),("exp_units_eur","EUR units","str"),("exp_units_eas","EAS units","str"),
     ("out_units","Outcome units","str"),("EUR_b","EUR β (native)","b"),("EAS_b","EAS β (native)","b"),
     ("EUR_b_perSD","EUR β (per-SD)","b"),("EAS_b_perSD","EAS β (per-SD)","b"),
     ("comparable","Magnitude-comparable (exposure and outcome)","str"),("scale_note","Note","str")],
    _STD,
    note="A 'FALSE' in the magnitude-comparable column does not mean the edge is uninformative: direction "
         "concordance is still read for every edge (Table S6). It means only that the two effect sizes are on "
         "different scales, so their ratio or difference carries no interpretation.")

# ---------- S11: Steiger + PRESSO ----------
write_sheet(wb, "S11_Steiger",
    "Table S11 | Liability-scale Steiger directionality (get_r_from_lor) for headline edges. HF→CAD is "
    "decisively wrong-direction (variance explained in CAD exceeds that in HF liability).",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
     ("manual_r2x","r² exposure","b"),("manual_r2y","r² outcome","b"),
     ("manual_correct","Correct direction","str"),("steiger_p","Steiger P","p"),
     ("exp_binary","Exp. binary","str"),("out_binary","Out. binary","str")],
    read_csv("steiger_lor.csv"))

# Round 8b (review). The caption and the footnote each named a distortion-significant SET by
# hand, and nothing compared either to the sheet - which is how the caption said "only HF->CAD" one
# sentence after nominating the distortion test as the criterion, while the footnote said five. The
# set and the largest edge are derived here and asserted, so neither sentence can drift again.
_PRESSO = read_csv("mrpresso_all_edges.csv")
_PR_FULL = [r for r in _PRESSO if r["tier"] == "full"]


def _dist_sig(r):
    d = str(r["distortion_p"]).strip()
    return d.startswith("<") or (d not in ("", "NA") and float(d) < 0.05)


_PR_SIG = ["%s\u2192%s" % (r["exposure"], r["outcome"]) for r in _PR_FULL if _dist_sig(r)]
_PR_WORST = max(_PR_FULL, key=lambda r: abs(float(r["raw_b"]) - float(r["corrected_b"])))
assert sorted(_PR_SIG) == sorted(["HF\u2192CAD", "HF\u2192Stroke", "T2D\u2192HbA1c", "T2D\u2192HDL", "T2D\u2192SBP"]), \
    "S11b names five distortion-significant edges; the sheet now holds %s" % _PR_SIG
assert "%s\u2192%s" % (_PR_WORST["exposure"], _PR_WORST["outcome"]) == "HF\u2192CAD", \
    "S11b calls HF\u2192CAD the largest distortion; it is now %s\u2192%s" % (_PR_WORST["exposure"], _PR_WORST["outcome"])
assert len(_PR_FULL) == 10, "S11b says ten edges got the full battery; the sheet has %d" % len(_PR_FULL)
# Every S11b row must be on the SAME instrument set as the same edge in S2. Four X->SBP rows were
# not: this script predated the strict-SBP promotion and harmonised against the superseded
# position-only extraction, so S11b and S2 disagreed on nSNP and beta for one edge in fifteen.
_S2_NB = {(r["exposure"], r["outcome"]): (int(r["nsnp"]), float(r["ivw_b"]))
          for r in read_csv("forward_local_edges.csv")}
for _r in _PRESSO:
    _k = (_r["exposure"], _r["outcome"])
    assert _k in _S2_NB, "S11b holds %s->%s, which is not a Bonferroni-significant edge" % _k
    _n2, _b2 = _S2_NB[_k]
    assert int(_r["nsnp_harmonised"]) == _n2 and abs(float(_r["raw_b"]) - _b2) < 1e-9, \
        "S11b and S2 disagree on %s->%s: n %s vs %s, beta %s vs %s" % (
            _k[0], _k[1], _r["nsnp_harmonised"], _n2, _r["raw_b"], _b2)

write_sheet(wb, "S11b_PRESSO",
    "Table S11b | MR-PRESSO across all Bonferroni-significant edges (tiered: full global, outlier-corrected and "
    "distortion tests for edges with at most 130 harmonised instruments; global test alone above that, since the "
    "outlier and distortion tests scale with resampling count times squared instrument count). The global test was "
    "significant for every edge, indicating residual heterogeneity consistent with horizontal pleiotropy. The distortion "
    "test assesses whether removing detected outliers changes the estimate; among the ten fully tested edges it was "
    "significant for five (HF→CAD, HF→Stroke, T2D→HbA1c, T2D→HDL, T2D→SBP); the largest distortion, and "
    "the only one among the headline edges, is HF→CAD (raw 0.807 → corrected 0.509; 13 outliers; "
    "distortion P < 0.001).",
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("tier","Tier","str"),
     ("nsnp_harmonised","nSNP harmonised","int"),
     ("raw_b","Raw β","b"),("raw_p","Raw P","p"),
     ("corrected_b","Corrected β","b"),("corrected_p","Corrected P","p"),
     ("n_outliers","N outliers","int"),("global_p","Global P","str"),("distortion_p","Distortion P","str")],
    read_csv("mrpresso_all_edges.csv"),
    note="Tier column records which edges received the full set of tests. Five edges are distortion-significant: HF→CAD, HF→Stroke, T2D→HbA1c, T2D→HDL and T2D→SBP; HF→CAD is the reverse edge the manuscript already flags.")

# ---------- S12: UKB-free sensitivity ----------
# The staging numbers in this legend are PARSED from the analysis output, never typed: the sheet
# shipped 1.000 / 1e-3 for six days after the network was completed, because they were literals.
_noukb_txt = io.open(os.path.join(RES, "sensitivity_noukb_summary.txt"), encoding="utf-8").read()
# The staging P is now an EXACT enumerated tail printed in scientific notation. The old pattern
# required `0.dddd`, so it silently stopped matching the moment the summary switched format — a
# caption regex that cannot match is a caption that ships whatever it last hardcoded. Both groups
# are asserted below instead.
_m = re.search(r"^UKB-free MAIN.*?([01]\.\d{3})\s+(\d\.\d{2}e-\d{2})", _noukb_txt, re.M)
_f = re.search(r"^UKB-free FINNGEN.*?([01]\.\d{3})\s+(\d\.\d{2}e-\d{2})", _noukb_txt, re.M)
_h = re.search(r"^\s*-\s*(\d+) headline FORWARD edges retain", _noukb_txt, re.M)
assert _m and _f and _h, (
    "S12 caption: a source pattern did not match sensitivity_noukb_summary.txt. Refusing to build a "
    "caption from stale literals — regenerate the summary (scripts/35_sensitivity_summary.py) or fix "
    "the pattern. matched: main=%s finngen=%s headline=%s" % (bool(_m), bool(_f), bool(_h)))
assert _m and _f and _h, "could not parse the UKB-free staging summary — refusing to hand-type S12"
# Round 10 (internal review section 3): the headline multivariable heart-failure model and its mediation,
# refitted against both UK-Biobank-free heart-failure outcomes (scripts 80/80b/80c, pre-specified before
# the run). Every cell is READ from the two result files; the primary rows come from the same code.
_MVNU = {(r["fit"], r["exposure"]): r for r in read_csv("mvmr_hf_noukb.csv")}
_MDNU = {(r["source"], r["spec"], r["exposure"]): r for r in read_csv("mediation_noukb.csv")}
# Midpoint audit (round 10): the block now carries everything the plan promised to report - the direct
# effect's CI, the MVMR-Egger intercept and the model Q - and the covariance-sweep range. T2D mediated
# fractions are printed as INTERVALS ONLY: the Results and the Figure 2 legend state that no single T2D
# fraction is reported, and the first version of this block printed point values beside them.
_S12B_COLS = [("Heart-failure outcome GWAS", "str"), ("Exposure", "str"), ("nSNP", "int"),
              ("Direct β (MVMR-IVW)", "b"), ("SE", "se"), ("P", "p"), ("95% CI (direct)", "str"),
              ("MVMR-Egger β", "b"), ("MVMR-Egger P", "p"), ("MVMR-Egger intercept P", "p"),
              ("Conditional F", "b"), ("Model Q (P)", "str"), ("Total β (univariable, same outcome)", "b"),
              ("Mediated via CAD, product, % (95% CI)", "str"), ("Across assumed covariances, product (%)", "str"),
              ("Mediated, difference, % (95% CI)", "str"),
              ("Product with a UK-Biobank-free CAD path, % (95% CI)", "str")]
# percentages are printed as the manuscript prints them (whole per cent, from the 2-decimal source value),
# so the sheet cannot show 21 where the text says 20
_pc = lambda v: f"{float(v):.0f}"
_ci = lambda lo, hi, nd=2: f"{float(lo):.{nd}f} to {float(hi):.{nd}f}"


def _med(row, point_key, lo_key, hi_key, show_point):
    """'point (lo to hi)', or '— (lo to hi)' where the paper declines to report a point value."""
    if not row:
        return ""
    return f"{_pc(row[point_key]) if show_point else '—'} ({_pc(row[lo_key])} to {_pc(row[hi_key])})"


_S12B_ROWS = []
for _fit, _src, _lab in (("primary_on_HERMESnoUKB", "Primary", "Primary (HERMES 2025, includes UK Biobank)"),
                         ("HERMESnoUKB", "HERMESnoUKB", "HERMES 2020 without UK Biobank"),
                         ("FinnGen", "FinnGen", "FinnGen R12 (no UK Biobank)"),
                         ("primary_on_FinnGen", None, "Primary, on the 283 instruments FinnGen covers")):
    for _e in ("BMI", "T2D", "CAD"):
        _v = _MVNU[(_fit, _e)]
        _p = _MDNU.get((_src, "primary", _e)) if _src else None
        _s = _MDNU.get((_src, "secondary", _e)) if _src else None
        _pt = _e == "BMI"
        _lo = float(_v["direct_b"]) - 1.959964 * float(_v["direct_se"])
        _hi = float(_v["direct_b"]) + 1.959964 * float(_v["direct_se"])
        # 2026-10-25 (v4.8 A5.1, D9): the direct P is the normal-theory P of b / se, the convention of the interval printed beside it (b -/+ 1.959964 se, asserted by the helper)
        _dp = mvmr_ivw_normal_p(_v["direct_b"], _v["direct_se"], _lo, _hi, z975=1.959964, what=f"S12 {_fit} {_e} MVMR-IVW")
        _S12B_ROWS.append([_lab, _e, _v["nsnp"], _v["direct_b"], _v["direct_se"], repr(_dp), _ci(_lo, _hi),
                           _v["egger_b"], _v["egger_p"], _v["egger_intercept_p"], _v["cond_F"],
                           f"{float(_v['Q']):.1f} ({float(_v['Q_p']):.2g})",
                           _p["total_b"] if _p else "",
                           _med(_p, "pm_product", "pm_product_lo", "pm_product_hi", _pt),
                           f"{_pc(_p['pm_product_sweep_lo'])} to {_pc(_p['pm_product_sweep_hi'])}" if _p else "",
                           _med(_p, "pm_diff", "pm_diff_lo", "pm_diff_hi", _pt),
                           _med(_s, "pm_product", "pm_product_lo", "pm_product_hi", _pt)])
assert len(_S12B_COLS) <= 17, "the S12 refit block must fit the sheet's 17 columns"
# the primary refit must reproduce the shipped model exactly, or the comparison is not like-for-like
for _e in ("BMI", "T2D", "CAD"):
    assert abs(float(_MVNU[("primary_on_HERMESnoUKB", _e)]["direct_b"])
               - float(next(r for r in _CASC if r["model"] == "HF_via_CAD" and r["exposure"] == _e)["direct_b"])) < 1e-9, \
        f"S12: the primary refit of {_e} does not reproduce mvmr_cascade.csv"
# S12 note: the feedback-edge P values are READ from the two edge tables. The note used to say "HF→T2D is
# the one fragile edge", which the sheet's own rows contradict (HF→T2D reaches the bar in FinnGen, and it
# is below the bar already in the primary).
_S12_PRIM = {(r["exposure"], r["outcome"]): r for r in read_csv("forward_local_edges.csv")}
_S12_NU = {(r["exposure"], r["outcome"], r["provider"]): r for r in read_csv("sensitivity_noukb_edges.csv")}
# Final audit (round 10, m-1): both UK-Biobank-free T2D direct intervals contain the whole T2D total
# association, which the primary interval excludes. The caption states it; assert it is still true.
for _src, _inside in (("Primary", False), ("HERMESnoUKB", True), ("FinnGen", True)):
    _r = _MDNU[(_src, "primary", "T2D")]
    assert (float(_r["direct_lo"]) <= float(_r["total_b"]) <= float(_r["direct_hi"])) == _inside, (
        f"S12: the {_src} T2D direct interval no longer {'contains' if _inside else 'excludes'} the T2D total")
_fbp = lambda e, o, prov=None: _sci((_S12_NU[(e, o, prov)] if prov else _S12_PRIM[(e, o)])["ivw_p"])
# Each clause of the feedback-edge sentence in the S12 note is asserted against the files: whether each
# P value clears or misses the network Bonferroni threshold is read from the results, not typed (2026-09-28).
_fbv = lambda e, o, prov=None: float((_S12_NU[(e, o, prov)] if prov else _S12_PRIM[(e, o)])["ivw_p"])
assert _fbv("CAD", "T2D") < _S2_BONF < _fbv("CAD", "T2D", "Mahajan"), \
    "S12 note: CAD→T2D no longer clears the threshold in the primary and misses it against Mahajan-noUKB"
assert _fbv("HF", "T2D") > _S2_BONF and _fbv("HF", "T2D", "Mahajan") > _S2_BONF, \
    "S12 note: HF→T2D no longer misses the threshold in both the primary and the Mahajan-noUKB analysis"
assert _fbv("CAD", "T2D", "FinnGen") < _S2_BONF and _fbv("HF", "T2D", "FinnGen") < _S2_BONF, \
    "S12 note: CAD→T2D and HF→T2D no longer both clear the threshold in FinnGen"
write_sheet(wb, "S12_UKBfree_sensitivity",
    "Table S12 | UK-Biobank-free outcome-side sensitivity analysis. Headline European edges re-estimated against "
    "UK-Biobank-free outcome GWAS (CARDIoGRAM CAD, HERMES-noUKB HF, Mahajan-noUKB T2D, MEGASTROKE, CKDGen) and "
    "FinnGen R12, which contains no UK Biobank participants. All %s headline forward edges retain sign and "
    "Bonferroni significance at 0.05/132 (Supplementary Figure S5); the staging order rebuilt on these outcomes "
    "stays beyond the label-permutation null "
    "(concordance %s, exact P = %s main; "
    "%s, exact P = %s FinnGen). Four Stroke-as-exposure directions have no UK-Biobank-free counterpart and retain their "
    "primary estimates. Swapping the outcome removes UK Biobank overlap from each re-estimated pair; edges into the "
    "risk-factor nodes, which have no UK-Biobank-free counterpart, and cohorts other than UK Biobank shared by an "
    "exposure and an outcome GWAS are not addressed. The block below refits the headline multivariable "
    "heart-failure model and its mediation against both UK-Biobank-free heart-failure outcomes."
    % (_h.group(1), _m.group(1), _sci(_m.group(2)), _f.group(1), _sci(_f.group(2))),
    [("exposure","Exposure","str"),("outcome","Outcome","str"),("provider","Outcome GWAS","str"),("nsnp","nSNP","int"),
     ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
     ("egger_b","Egger β","b"),("egger_p","Egger P","p"),
     ("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
     ("wm_b","WM β","b"),("wm_p","WM P","p"),
     ("Q","Cochran Q","b"),("Q_p","Q P","p"),
     ("steiger_correct","Steiger correct","str"),("steiger_p","Steiger P","p")],
    read_csv("sensitivity_noukb_edges.csv"),
    blocks=[("Headline multivariable heart-failure model (HF ~ BMI + T2D + CAD) refitted against UK-Biobank-free "
             "heart-failure outcomes on the primary model's own instruments, with the BMI/T2D→CAD→HF mediation. "
             "Stability criteria, recorded before this post-hoc refit was run but after the univariable "
             "UK-Biobank-free estimates were known (Methods): a positive BMI association after accounting "
             "for CAD and T2D whose 95% CI excludes zero; no detectable T2D association after accounting for BMI and CAD (95% CI "
             "includes zero); a product-method point estimate below half for the BMI association mediated through "
             "CAD. Mediation: a = exposure→CAD (primary), b = CAD→HF | BMI, T2D (refit), total = exposure→HF "
             "against the same outcome, Monte-Carlo 95% CI; the covariance column gives the range of the "
             "product-method interval over the correlations assumed in the covariance sensitivity analysis; the last "
             "column takes a from the UK-Biobank-free CAD source of the same family (CARDIoGRAM, FinnGen). For T2D "
             "the mediated fractions are given as intervals only (—), as in the Results. HERMES without UK Biobank "
             "is the 2020 release (Shah 2020), so it differs from the primary (Henry 2025) in release and size as "
             "well as in UK Biobank content; FinnGen's heart-failure endpoint is also defined differently, and its "
             "estimates are smaller than the primary for most edges. Both UK-Biobank-free T2D direct intervals "
             "include the whole T2D total association, which the primary interval excludes, so the T2D "
             "criterion is met by a wide interval. The direct P is the two-sided normal-theory P of the multivariable IVW estimate (β/SE), the convention of its "
             "β ± 1.96 SE interval; the multivariable-Egger P is the t-based value of that regression.", _S12B_COLS, _S12B_ROWS)],
    note="The reverse-feedback edges into T2D weaken against Mahajan-noUKB: CAD→T2D loses network Bonferroni "
         "significance (P = %s; primary %s), and HF→T2D, which already misses the threshold in the "
         "primary analysis (P = %s), misses it against Mahajan-noUKB as well (P = %s). Both reach P < %s in FinnGen "
         "(P = %s and %s). Steiger for "
         "FinnGen/MEGASTROKE/CKDGen/Mahajan uses a constant N (affects Steiger direction only, not β/P)."
         % (_fbp("CAD", "T2D", "Mahajan"), _fbp("CAD", "T2D"), _fbp("HF", "T2D"), _fbp("HF", "T2D", "Mahajan"),
            _sci(_S2_BONF), _fbp("CAD", "T2D", "FinnGen"), _fbp("HF", "T2D", "FinnGen")))

# ============================================================================================
# New nodes and analyses added in the peer-review round (132-edge rewrite). Each is a faithful
# render of a committed results/ file (S13/S16-S19) or of the analysis text (S14/S15).
# ============================================================================================
# 16-column network schema shared by the full network, CKD and CAC nodes:
NET16_COLS = [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
    ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
    ("egger_b","Egger β","b"),("egger_p","Egger P","p"),
    ("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
    ("wm_b","WM β","b"),("wm_p","WM P","p"),
    ("Q","Cochran Q","b"),("Q_p","Q P","p"),("steiger_correct","Steiger correct","str"),("steiger_p","Steiger P","p")]
# 12-column schema (no wm_p / no Steiger) for the subtype, WHRadjBMI and cross-cohort tables:
NET12_COLS = [("exposure","Exposure","str"),("outcome","Outcome","str"),("nsnp","nSNP","int"),
    ("ivw_b","IVW β","b"),("ivw_se","IVW SE","se"),("ivw_p","IVW P","p"),
    ("egger_b","Egger β","b"),("egger_intercept","Egger int.","bsci"),("egger_intercept_p","Egger int. P","p"),
    ("wm_b","WM β","b"),("Q","Cochran Q","b"),("Q_p","Q P","p")]

# ---------- S13: binary CKD node ----------
# C017. The caption put HF→CKD in the same "robust" tier as BMI→CKD and SBP→CKD. Its IVW P does not
# clear the network Bonferroni threshold (0.05/132), so it is demoted to nominal and the P is read
# from the sheet's own source file rather than described.
_CKDN = read_csv("network_ckd.csv")
_HFCKD = next(r for r in _CKDN if r["exposure"] == "HF" and r["outcome"] == "CKD")
_BMICKD = next(r for r in _CKDN if r["exposure"] == "BMI" and r["outcome"] == "CKD")
_SBPCKD = next(r for r in _CKDN if r["exposure"] == "SBP" and r["outcome"] == "CKD")
_CKD_NS = sorted(int(r["nsnp"]) for r in _CKDN if r["exposure"] == "CKD")
_CKD_N_LO, _CKD_N_HI = _CKD_NS[0], _CKD_NS[-1]
assert float(_HFCKD["ivw_p"]) > _S2_BONF, \
    "S13 caption calls HF→CKD nominal, but its IVW P now clears the network Bonferroni threshold"
# Round 8b (review): the tier sentence used to assert only the HF demotion - a backward-looking
# gate aimed at a defect a previous round had already fixed - so it never noticed that the ROBUST
# tier claimed a weighted-median threshold BMI misses by 71x. Each clause is now asserted.
assert float(_BMICKD["ivw_p"]) < _S2_BONF and float(_SBPCKD["ivw_p"]) < _S2_BONF, \
    "S13 calls BMI and SBP robust on IVW, but one no longer clears the network Bonferroni threshold"
assert float(_SBPCKD["wm_p"]) < _S2_BONF, "S13 says SBP's weighted median clears the threshold"
assert _S2_BONF < float(_BMICKD["wm_p"]) < 0.05, \
    "S13 calls BMI's weighted median nominal; it is now either significant or null"
assert len(_CKD_NS) == 3, f"expected 3 CKD-as-exposure edges, found {len(_CKD_NS)}"
write_sheet(wb, "S13_CKD_node",
    "Table S13 | Binary chronic-kidney-disease (CKD) node (Wuttke 2019, GCST008065), defined in the source as eGFR below "
    "60 mL/min/1.73 m² and distinct from the quantitative eGFR node. Risk-factor→CKD edges fall in graded tiers: robust (BMI, SBP: "
    "IVW significant past the network Bonferroni threshold with a concordant weighted median and no directional pleiotropy "
    "detected by the Egger-intercept test — SBP’s weighted median also clears that threshold, BMI’s is nominal at P = %s); nominal "
    "(HF: IVW P = %s, above the network Bonferroni threshold of %s, with a concordant weighted median but only "
    "%s instruments); and pleiotropy-suspect (HDL, TG: weighted median null, significant Egger intercept). "
    "CKD→cardiovascular edges are null but underpowered (24 clumped instruments, %s–%s after harmonisation)."
    % ("%.3f" % float(_BMICKD["wm_p"]), "%.3f" % float(_HFCKD["ivw_p"]), _sci(_S2_BONF),
       _HFCKD["nsnp"], _CKD_N_LO, _CKD_N_HI),
    NET16_COLS, _CKDN,
    # Round 5. The fourth surface of the stale main-figure class: old main Figure 5 became
    # Supplementary Figure S6 in the 2026-07-25 migration, whose rewrite touched .md sources only.
    # This is a Python string inside a workbook note — a surface no rewrite and, until Gate F21 was
    # extended to panels and cells, no gate had ever opened.
    # Round 7b: that comparison moved from Supplementary Figure S6a to main Figure 4e.
    note="Distinct from the quantitative eGFR node. Its SBP and BMI rows are also the European arm of the cross-ancestry SBP→CKD / BMI→CKD comparison in Supplementary Table S13b, where SBP is converted from per mmHg to per standard deviation (19.3 mmHg).")

# ---------- S13b: the cross-ancestry kidney comparison (v4.8 A3.4: the old main Figure 4e, now a table) ----------
# SBP -> CKD and BMI -> CKD in Europeans (CKDGen) and in three East Asian designs, per SD, with the six ancestry-interaction tests that main Figure 4e's legend and the
# Results quoted. Read from the files that hold each estimate (network_ckd.csv, renal_eas_primary.csv, network_tpmi_full.csv, network_crosscohort_bbj_tpmi.csv) and
# asserted against renal_interaction.csv, which carries the per-SD values the tests were computed from.
import re as _re13b
_SD13b = float(_re13b.search(r"^SD_SBP\s*=\s*([\d.]+)", io.open(os.path.join(BASE, "scripts", "14_standardise.py"), encoding="utf-8").read(), flags=_re13b.M).group(1))
_RI13b = read_csv("renal_interaction.csv")
_SRC13b = {"EAS_BBJ": ("renal_eas_primary.csv", "East Asians (Biobank Japan)"), "EAS_TPMI": ("network_tpmi_full.csv", "East Asians (TPMI)"),
           "EAS_ZERO": ("network_crosscohort_bbj_tpmi.csv", "East Asians (zero-overlap BBJ → TPMI)")}
_S13B_ROWS = []
for _e in ("SBP", "BMI"):
    _eu = next(r for r in _CKDN if r["exposure"] == _e and r["outcome"] == "CKD")
    _k = _SD13b if _e == "SBP" else 1.0
    _ri = [r for r in _RI13b if r["exposure"] == _e and r["outcome"] == "CKD"]
    assert len(_ri) == 3, f"renal_interaction.csv: {len(_ri)} comparators for {_e}, expected 3"
    assert abs(float(_eu["ivw_b"]) * _k - float(_ri[0]["eur_b"])) < 5e-7 and abs(float(_eu["ivw_se"]) * _k - float(_ri[0]["eur_se"])) < 5e-6, \
        f"S13b: European {_e}→CKD (x {_k}) differs from renal_interaction.csv"
    _S13B_ROWS.append(dict(exposure=_e, outcome="CKD", design="Europeans (CKDGen)", nsnp=_eu["nsnp"], b=float(_eu["ivw_b"]) * _k, se=float(_eu["ivw_se"]) * _k, p=_eu["ivw_p"], z=None, pint=None))
    for _c in ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO"):
        _fn, _lab = _SRC13b[_c]
        _row = next(r for r in read_csv(_fn) if r["exposure"] == _e and r["outcome"] == "CKD")
        _ir = next(r for r in _ri if r["comparator"] == _c)
        assert abs(float(_row["ivw_b"]) - float(_ir["eas_b"])) < 5e-7 and abs(float(_row["ivw_se"]) - float(_ir["eas_se"])) < 5e-6, f"S13b: {_c} {_e}→CKD differs from renal_interaction.csv"
        _S13B_ROWS.append(dict(exposure=_e, outcome="CKD", design=_lab, nsnp=_row["nsnp"], b=_row["ivw_b"], se=_row["ivw_se"], p=_row["ivw_p"], z=_ir["z"], pint=_ir["p"]))
assert len(_S13B_ROWS) == 8
# A3.7 (2026-10-24). Table 1 row 6 states how the zero-overlap SBP -> CKD estimate compares with three earlier East Asian estimates (Zheng 2022 Biobank Japan, Clarke 2023 China Kadoorie Biobank, Zheng 2022
# J-Kidney-Biobank/ToMMo). Two of them appear in Figure 4c; the ToMMo estimate appeared in no display item. All four rows are read from renal_prior_comparison_v48.csv (script 88); the ToMMo estimate
# appears to be on a risk-difference scale (a linear mixed model on a binary outcome), so it is shown as published and converted to log-odds.
_RP13 = read_csv_at(os.path.join(RES, "v48", "renal_prior_comparison_v48.csv"))


def _rp13(**sel):
    hit = [r for r in _RP13 if all(r[k] == v for k, v in sel.items())]
    assert len(hit) == 1, f"S13b: renal_prior_comparison_v48.csv has {len(hit)} rows for {sel}"
    return hit[0]


_OURS13 = _rp13(key="ours_EAS_ZERO")
assert abs(float(_OURS13["b"]) - float(next(r for r in _S13B_ROWS if r["exposure"] == "SBP" and "zero-overlap" in r["design"])["b"])) < 5e-7, "S13b: renal_prior_comparison_v48.csv and the zero-overlap SBP row disagree"
_S11_UNITS = _rp13(key="zheng_S11")["units"]
assert "appears to be on the risk-difference scale" in _S11_UNITS and _rp13(key="zheng_S11")["cohort"] == "J-Kidney-Biobank/ToMMo", "S13b: the ToMMo estimate's scale caveat is no longer recorded"
_DIV13 = re.search(r"linear-model beta / ([0-9.]+)", _rp13(key="zheng_S11_logodds")["units"]).group(1)
_Z13 = {"bbj": _rp13(key="eas_vs_S10A", comparison="ours zero-overlap minus Zheng S10A [S11 as published]"),
        "ckb": _rp13(key="eas_vs_clarke", comparison="ours zero-overlap minus Clarke 2023 per SD of 21.3 mmHg"),
        "tommo": _rp13(key="eas_vs_S11", comparison="ours zero-overlap minus Zheng S11 [S11 as published]"),
        "tommo_c": _rp13(key="eas_vs_S11", comparison="ours zero-overlap minus Zheng S11 [S11 converted to log-odds (pooled divisor)]")}
_DIVZ = [float(r["z"]) for r in _RP13 if r["key"] == "eas_vs_S11_divisor"]
assert len(_DIVZ) == 3, "S13b: expected three conversion divisors for the ToMMo estimate"
assert float(_Z13["tommo"]["z"]) > 1.96 and min(_DIVZ) > 1.96 and float(_Z13["tommo_c"]["z"]) > 1.96, "S13b: the note says this study's estimate is larger than the ToMMo estimate under either reading, but a z is below 1.96"
for _k, _r in _Z13.items():                                                       # the z in the file is the difference over its standard error
    assert abs(float(_r["b"]) / float(_r["se"]) - float(_r["z"])) < 5e-4, f"S13b: z of {_k} is not b / se"
_S13B_PRIOR = [
    ["Zheng 2022, Biobank Japan", "Log-odds per SD of SBP; outcome model not stated", _rp13(key="zheng_S10A")["b"], _rp13(key="zheng_S10A")["se"], _Z13["bbj"]],
    ["Clarke 2023, China Kadoorie Biobank", "Log hazard ratio per SD of SBP (SD 21.3 mmHg), converted post hoc", _rp13(key="clarke_2023")["b"], _rp13(key="clarke_2023")["se"], _Z13["ckb"]],
    ["Zheng 2022, J-Kidney-Biobank/ToMMo, as published", "Linear mixed model on the binary outcome; appears to be on the risk-difference scale", _rp13(key="zheng_S11")["b"], _rp13(key="zheng_S11")["se"], _Z13["tommo"]],
    ["Zheng 2022, J-Kidney-Biobank/ToMMo, converted", f"Log-odds per SD of SBP (linear-model estimate divided by {_DIV13})", _rp13(key="zheng_S11_logodds")["b"], _rp13(key="zheng_S11_logodds")["se"], _Z13["tommo_c"]],
]
_S13B_PRIOR_ROWS = [[a, b, c, d, r["b"], r["se"], r["z"]] for a, b, c, d, r in _S13B_PRIOR]
write_sheet(wb, "S13b_kidney_crossancestry",
    "Table S13b | Cross-ancestry kidney comparison: genetically predicted SBP and BMI against chronic kidney disease (CKD) in Europeans (CKDGen, Wuttke 2019) "
    "and in three East Asian designs (Biobank Japan; TPMI; and the zero-overlap design with Biobank Japan instruments and TPMI outcomes), as log-odds per standard deviation of the exposure, "
    "with the interaction test of each East Asian estimate against the European one. The European SBP estimate is converted from per mmHg to per standard deviation at %s mmHg." % ("%g" % _SD13b),
    [("exposure", "Exposure", "str"), ("outcome", "Outcome", "str"), ("design", "Design", "str"), ("nsnp", "nSNP", "int"),
     ("b", "IVW β per SD", "b"), ("se", "IVW SE", "se"), ("p", "IVW P", "p"), ("z", "Interaction z (Europeans minus East Asians)", "b"), ("pint", "Interaction P", "p")],
    _S13B_ROWS,
    blocks=[("Earlier East Asian estimates of genetically predicted SBP against kidney outcomes, and the difference between each and the zero-overlap estimate of this study (this study minus the earlier estimate; the standard error of the difference combines the two)",
             [("Earlier estimate", "str"), ("Scale", "str"), ("β", "b"), ("SE", "se"), ("Difference, β", "b"), ("Difference, SE", "se"), ("Difference, z", "b")], _S13B_PRIOR_ROWS)],
    note="The East Asian outcomes differ: Biobank Japan (Sakaue 2021) and TPMI (hospital-coded, PheCode 585.3) against estimated glomerular filtration rate below 60 mL/min/1.73 m² in Europeans. "
         "The Biobank Japan and TPMI designs draw exposure and outcome from overlapping samples; the zero-overlap design shares no participants. Interaction tests are on the common per-SD scale. "
         "The J-Kidney-Biobank/ToMMo estimate is shown as published and converted to log-odds; this study's estimate is larger under either reading "
         "(z = %.2f as published; %.2f to %.2f after conversion, across the three divisors tried)." % (float(_Z13["tommo"]["z"]), min(_DIVZ), max(_DIVZ)))

# ---------- S14: sample-overlap structure ----------
S14_COLS = [("item","GWAS / design","str"),("role","Role","str"),("anc","Ancestry","str"),
            ("overlap","UK Biobank / overlap","str"),("note","Note","str")]
S14_ROWS = [
 # Round 10: the notes said "exposure-side UKB overlap remains after the outcome-side sensitivity". When the
 # OUTCOME is swapped to a UK-Biobank-free GWAS, a UKB-containing exposure GWAS creates no exposure-outcome
 # overlap in that pair; what remains is overlap in edges that were NOT re-estimated (into the risk-factor
 # nodes, all of whose GWAS include UKB) and through non-UKB cohorts shared by two consortia.
 dict(item="BMI (Yengo 2018)", role=NET_ROLE, anc="EUR", overlap="Yes (GIANT+UKB)", note="UKB overlap is removed from every pair whose outcome Table S12 replaces; it remains in edges into the risk-factor nodes, which were not re-estimated."),
 dict(item="SBP (Evangelou 2018)", role=NET_ROLE, anc="EUR", overlap="Yes (UKB+ICBP)", note="As for BMI."),
 dict(item="Lipids (GLGC 2021)", role=NET_ROLE, anc="EUR", overlap="Yes (meta includes UK Biobank)", note="As for BMI."),
 dict(item="HbA1c (Mbatchou 2021, UK Biobank, GCST90014006)", role=NET_ROLE, anc="EUR", overlap="Yes (UK Biobank GWAS)", note="As for BMI: the European HbA1c exposure is a UK Biobank GWAS, so edges into UK-Biobank-containing outcomes that Table S12 does not replace carry overlap."),
 dict(item="ApoB (Barton 2021, UK Biobank)", role="Exposure (MVMR)", anc="EUR", overlap="Yes (UK Biobank GWAS)", note="Used only in the multivariable CAD models (Table S9), whose CAD outcome includes UK Biobank; not refitted against a UK-Biobank-free CAD outcome."),
 dict(item="T2D (Xue 2018, GCST006867)", role=NET_ROLE, anc="EUR", overlap="Yes (DIAGRAM+UKB)", note="Both roles include UKB."),
 dict(item="CAD (Aragam 2022)", role=NET_ROLE, anc="EUR", overlap="Yes", note="UKB-free provider = CARDIoGRAM (Nikpay 2015) + FinnGen R12 (S12)."),
 dict(item="HF (HERMES/Henry 2025)", role=NET_ROLE, anc="EUR", overlap="Yes", note="UKB-free provider = HERMES-noUKB (Shah 2020) + FinnGen (S12); the headline multivariable HF model and its mediation are refitted against both (S12)."),
 dict(item="Stroke (GIGASTROKE)", role=NET_ROLE, anc="EUR", overlap="Yes", note="UKB-free provider = MEGASTROKE (S12)."),
 dict(item="eGFR (Stanzick 2021)", role=NET_ROLE, anc="EUR", overlap="Yes (~36% UKB)", note="UKB-free eGFR = Pattaro 2016 (S1)."),
 dict(item="CKD (Wuttke 2019)", role="Exposure / Outcome", anc="EUR", overlap="Mostly non-UKB", note="Closest to non-overlapping of the EUR outcomes."),
 dict(item="BBJ exposure → BBJ outcome", role="Design", anc="EAS", overlap="Within-cohort overlap (proportion not quantified)", note="Within-cohort MR; flagged as overlapping-sample."),
 dict(item="TPMI exposure → TPMI outcome", role="Design", anc="EAS", overlap="Within-cohort overlap (proportion not quantified)", note="Within-cohort MR."),
 dict(item="KoGES DM → KoGES BMI", role="Design", anc="EAS", overlap="Within-cohort overlap (proportion not quantified)", note="Triangulation edge with overlapping exposure and outcome samples."),
 dict(item="BBJ exposure → TPMI outcome", role="Design", anc="EAS", overlap="None (zero-overlap two-sample)", note="Japanese instruments vs Taiwanese outcomes; no shared participants (Table S19)."),
]
# S1 and S14 must give each European GWAS the same role (m-12).
_S14_TO_S1 = {"BMI (Yengo 2018)": "BMI", "SBP (Evangelou 2018)": "SBP", "Lipids (GLGC 2021)": "HDL, LDL, TC, TG",
              "HbA1c (Mbatchou 2021, UK Biobank, GCST90014006)": "HbA1c", "ApoB (Barton 2021, UK Biobank)": "ApoB",
              "T2D (Xue 2018, GCST006867)": "Type 2 diabetes", "CAD (Aragam 2022)": "Coronary artery disease",
              "HF (HERMES/Henry 2025)": "Heart failure", "Stroke (GIGASTROKE)": "Stroke",
              "eGFR (Stanzick 2021)": "eGFR", "CKD (Wuttke 2019)": "Chronic kidney disease"}
_s1_eur = {r["trait"]: r["role"] for r in S1_ROWS if r["anc"] == "European" and not r["role"].startswith("Sensitivity")}
for _r in S14_ROWS:
    if _r["anc"] == "EUR":
        assert _r["item"] in _S14_TO_S1, f"S14 row {_r['item']!r} has no S1 counterpart in the role map"
        assert _r["role"] == _s1_eur[_S14_TO_S1[_r["item"]]], (
            f"S14 gives {_r['item']} the role {_r['role']!r}, S1 {_s1_eur[_S14_TO_S1[_r['item']]]!r}")
write_sheet(wb, "S14_overlap",
    "Table S14 | Sample-overlap structure. Two-sample MR assumes little exposure–outcome sample overlap; overlap "
    "biases estimates toward the confounded observational association. In Europeans overlap arises mainly through "
    "shared UK Biobank participants; the UK-Biobank-free sensitivity analysis (Table S12) removes it from every pair "
    "whose outcome it replaces, including the headline multivariable heart-failure model. Overlap remains in edges "
    "into the risk-factor nodes and in the four Stroke-as-exposure directions, which have no UK-Biobank-free "
    "counterpart, and through any cohort other than UK "
    "Biobank shared by an exposure and an outcome GWAS; all three are described in the Methods. In East Asians the "
    "within-cohort networks draw exposure and outcome from overlapping samples; the zero-overlap BBJ→TPMI design (Table S19) provides the clean check. "
    # the extension nodes other than CKD are not rows here; the sentence gives the overlap statements that exist for them
    # and says what was not assessed (2026-09-28; A5.3 step 3e, V20 F1: CKD has a row above, and S13 uses it as an exposure)
    "Of the extension nodes, only CKD has a row here: Table S18 notes that WHRadjBMI shares UK Biobank "
    "with the CAD, HF and T2D outcomes, and Table S17 that the subtype outcomes' East Asian component overlaps "
    "the Biobank Japan HF outcome; exposure–outcome overlap for the heart-failure-subtype and "
    "coronary-artery-calcium edges was not assessed.",
    S14_COLS, S14_ROWS)

# ---------- S15: cross-ancestry scale dictionary ----------
S15_COLS = [("trait","Trait","str"),("eur","EUR source / scale","str"),("eas","EAS source / scale","str"),
            ("cmp","Comparable?","str")]
S15_ROWS = [
 dict(trait="BMI", eur="Yengo 2018, per-SD", eas="BBJ Akiyama 2017, rank-inverse-normal (≈per-SD)", cmp="Yes"),
 dict(trait="SBP", eur="Evangelou 2018, per-mmHg", eas="BBJ Kanai 2018, rank-inverse-normal (≈per-SD)", cmp="Only after conversion (EUR ×19.3 mmHg → per-SD)"),
 dict(trait="LDL / HDL / TC / TG", eur="GLGC 2021, per-SD", eas="BBJ Kanai 2018, rank-inverse-normal (≈per-SD)", cmp="Yes"),
 dict(trait="HbA1c", eur="Mbatchou 2021 (UK Biobank, GCST90014006)", eas="BBJ Kanai 2018, rank-inverse-normal", cmp="No — sign only (the two releases are not on a declared common scale)"),
 dict(trait="eGFR", eur="Stanzick 2021, log(eGFR) per-SD", eas="BBJ Kanai 2018, rank-inverse-normal", cmp="No — sign only"),
 dict(trait="T2D (as exposure)", eur="Xue 2018, log-odds ratio", eas="AGEN Spracklen 2020, log-odds ratio", cmp="Yes"),
 dict(trait="CAD / HF / Stroke / CKD (outcomes)", eur="observed-scale log-odds ratio", eas="observed-scale log-odds ratio", cmp="Yes"),
]
ws15 = write_sheet(wb, "S15_scale_dictionary",
    "Table S15 | Cross-ancestry scale dictionary. Per-trait exposure scale on each ancestry side and whether raw "
    "magnitudes are directly comparable. Magnitude or ratio comparisons are made only for the 'comparable' rows on a "
    "common scale; SBP is compared only after converting the European per-mmHg estimate to per-SD (SD = 19.3 mmHg); "
    "HbA1c and eGFR are read on sign concordance only, never magnitude.",
    S15_COLS, S15_ROWS)
for col, w in {"A": 30, "B": 34, "C": 40, "D": 34}.items(): ws15.column_dimensions[col].width = w
ws14 = wb["S14_overlap"]
for col, w in {"A": 30, "B": 16, "C": 8, "D": 26, "E": 46}.items(): ws14.column_dimensions[col].width = w

# ---------- S16: CAC stage-3 node ----------
# The three staging numbers are READ from the panel's own source file. This caption shipped
# "P = 1 × 10⁻⁴" — the pre-enumeration value — while Results and Figure 1g both printed 1.2 × 10⁻⁴.
_cac = read_csv_at(os.path.join(BASE, "figures", "data", "fig1_cac_staging.csv"))
_cac_base = next(r for r in _cac if r["network"].startswith("no stage 3"))
_cac_full = next(r for r in _cac if "CAC" in r["network"] and "thin" not in r["network"])
_cac_thin = next(r for r in _cac if "thin" in r["network"])
assert _cac_full["p"], "S16 caption: CAC staging P missing from fig1_cac_staging.csv"
write_sheet(wb, "S16_CAC_node",
    "Table S16 | Coronary-artery-calcium (CAC) node (Kavousi 2023, GCST90278456; European stratum, 26,909), the "
    "guideline-named subclinical stage-3 marker. Stage-1/2→CAC edges are robust (hundreds of instruments); the "
    "stage-3→4 bridge (CAC→CAD) rests on only 5–6 instruments and is pleiotropy-prone. Adding this all-forward tier "
    "raises the staging concordance from %s to %s (exact permutation P = %s); the informative result is that "
    "no backward CAC edge appeared among the directions tested — nine CAC-to-risk-factor directions were "
    "not estimated, so a backward edge could not have been detected." % (
        _cac_base["concordance"], _cac_full["concordance"], _sci(_cac_full["p"])),
    NET16_COLS, read_csv("network_cac.csv"),
    note="The 9p21 lead rs4977575 is dropped as an ambiguous palindrome, leaving CAC→CAD on 5 instruments; dropping this thin edge leaves concordance %s." % _cac_thin["concordance"])

# ---------- S17: non-ischaemic HF subtypes ----------
# C043. Methods and Supplementary Methods 2 both cite Table S17 for the FORMAL between-subtype
# heterogeneity test (difference, Q, and P across five assumed correlations). The sheet held only
# the per-edge IVW/Egger/WM rows; the test itself sat unrendered in hf_subtype_heterogeneity.csv.
_HET = read_csv("hf_subtype_heterogeneity.csv")
assert _HET, "S17: hf_subtype_heterogeneity.csv is empty"
_RHOS = [k for k in _HET[0] if k.startswith("p_rho_")]
assert _RHOS == ["p_rho_0.00", "p_rho_0.05", "p_rho_0.10", "p_rho_0.25", "p_rho_0.50"], \
    "S17: the rho grid in hf_subtype_heterogeneity.csv changed: %s" % _RHOS
# A3.7 (2026-10-24). The second P column was computed at the Lin-Sullivan correlation implied by the shared controls, rho = 0.0523 (hf_subtype_heterogeneity.txt), and was labelled 0.05. The label
# is read from the text file and proved here: the two-sample P recomputed at that rho from the CSV's own estimates reproduces the column for every exposure, and at exactly 0.05 it would not.
_LS_TXT = io.open(os.path.join(RES, "hf_subtype_heterogeneity.txt"), encoding="utf-8").read()
_m_ls = re.search(r"Lin-Sullivan induced correlation from shared controls: rho = ([0-9.]+)", _LS_TXT)
assert _m_ls, "S17: hf_subtype_heterogeneity.txt no longer states the Lin-Sullivan rho"
_RHO_LS = float(_m_ls.group(1))
assert 0.05 < _RHO_LS < 0.06, "S17: the Lin-Sullivan rho is no longer close to the 0.05 grid point"


def _p_at_rho(r, rho):
    from statistics import NormalDist
    se1, se2 = float(r["se_hfpef"]), float(r["se_hfref"])
    z = (float(r["b_hfpef"]) - float(r["b_hfref"])) / math.sqrt(se1 ** 2 + se2 ** 2 - 2 * rho * se1 * se2)
    return 2 * NormalDist().cdf(-abs(z))


assert max(abs(_p_at_rho(r, _RHO_LS) / float(r["p_rho_0.05"]) - 1) for r in _HET) < 1e-3, "S17: the second P column is not the P at the Lin-Sullivan rho"
assert max(abs(_p_at_rho(r, 0.05) / float(r["p_rho_0.05"]) - 1) for r in _HET) > 1e-2, "S17: the second P column cannot be told from the P at exactly 0.05, so the 0.052 label is not discriminating"
_RHO_LAB = {"p_rho_0.05": "%.3f" % _RHO_LS}
_HET_COLS = ([("Exposure", "str"), ("HFpEF β", "b"), ("HFpEF SE", "se"),
              ("HFrEF β", "b"), ("HFrEF SE", "se"), ("Difference (HFpEF − HFrEF)", "b")]
             + [("P, ρ = %s" % _RHO_LAB.get(k, k.split("_")[-1]), "p") for k in _RHOS]
             + [("Cochran Q", "b")])
# The East Asian share of the two subtype outcomes: by participants (in the note of each row) and by effective sample size (the value Table 1 row 4 prints).
_ANC17 = {r["subtype"]: r for r in read_csv_at(os.path.join(RES, "v48", "subtype_cad_share.csv")) if r["section"] == "ancestry" and r["quantity"] == "eas_share_pct"}
assert set(_ANC17) == {"HFpEF", "HFrEF"}, "S17: subtype_cad_share.csv no longer holds the two ancestry rows"
_PF17 = {k: re.search(r"participant fraction ([\d.]+)%", v["note"]).group(1) for k, v in _ANC17.items()}
assert len({round(float(x)) for x in _PF17.values()}) == 1, "S17: the two subtype outcomes no longer share one participant fraction"
_PF17 = round(float(_PF17["HFpEF"]))
_EP17, _ER17 = (round(float(_ANC17[k]["point"])) for k in ("HFpEF", "HFrEF"))
# A4f (2026-10-24, author decision D8): the note states the actual estimator disagreement for T2D->HFrEF, read from the one row of results/network_hfsubtypes_allcause.csv
# (exposure T2D, outcome HFrEF; columns ivw_b, wm_b, egger_b at three decimals), and asserts the order it describes. The file has no weighted-median or Egger SE column, so none is printed.
_T2DR = [r for r in read_csv_at(os.path.join(BASE, "results", "network_hfsubtypes_allcause.csv")) if r["exposure"] == "T2D" and r["outcome"] == "HFrEF"]
assert len(_T2DR) == 1, f"S17: expected one T2D->HFrEF row in network_hfsubtypes_allcause.csv, found {len(_T2DR)}"
_ivw17, _wm17, _eg17 = (float(_T2DR[0][k]) for k in ("ivw_b", "wm_b", "egger_b"))
assert 0 < _eg17 < _wm17 < _ivw17 and float(_T2DR[0]["ivw_p"]) < 0.05, "S17: T2D->HFrEF no longer shows IVW > weighted median > MR-Egger > 0 with IVW P < 0.05; the note's wording needs re-reading"
_T2DH = tuple("%.3f" % x for x in (_ivw17, _wm17, _eg17))
_HET_ROWS = [[r["exposure"], r["b_hfpef"], r["se_hfpef"], r["b_hfref"], r["se_hfref"], r["diff"]]
             + [r[k] for k in _RHOS] + [r["Q"]] for r in _HET]
write_sheet(wb, "S17_HF_subtypes",
    "Table S17 | All-aetiology heart-failure subtypes (Enzan 2025, PMID 41184235; HFpEF GCST90654629, HFrEF "
    "GCST90654628). We used all-aetiology HF subtype outcomes to retain cases with ischaemic disease "
    "when estimating CAD's contribution. With ischaemic cases retained, CAD reaches both subtypes "
    "(HFpEF P = 6e-13; HFrEF P = 6e-42), BMI reaches both, and T2D reaches HFrEF but not HFpEF (P = 0.55). "
    "Between-subtype differences are TESTED, not inferred from significance patterns: CAD differs strongly (HFrEF > HFpEF, "
    "P = 2.2e-09, surviving Bonferroni over 8 exposures), T2D only nominally (P = 7.5e-03), and BMI shows no detected "
    "difference (P = 0.74) — an absence of evidence, not equivalence. These outcomes are cross-ancestry (European and East Asian), so "
    "predominantly European instruments act on a sample that is about %d%% East Asian by participants (%d%% and %d%% by effective sample size for HFpEF and HFrEF). "
    "Subtype edges are therefore not read as absolute magnitudes but compared by the between-subtype tests below, "
    "and the East Asian component overlaps the Biobank Japan heart-failure outcome used elsewhere." % (_PF17, _EP17, _ER17),
    NET12_COLS, read_csv_at(os.path.join(BASE, "results", "network_hfsubtypes_allcause.csv")),
    blocks=[("Formal between-subtype heterogeneity test (HFpEF versus HFrEF), per exposure: the "
             "difference in effects, Cochran's Q, and the two-sample P across five assumed "
             "correlations between the two subtype estimates", _HET_COLS, _HET_ROWS)],
    note="T2D\u2192HFrEF: the estimators disagree on size (IVW %s, weighted median %s, MR-Egger %s, log-odds per unit of T2D liability), "
         "so the IVW value is not a firm magnitude. The heterogeneity block above is the test the Methods and "
         "Supplementary Methods 2 cite this table for. The two subtype outcomes share one control set (cases are "
         "disjoint), which induces a positive correlation between their estimates; because a positive correlation "
         "SHRINKS the variance of the difference, the ρ = 0 column is the conservative test and ρ = %s is the "
         "value implied by the shared controls under the Lin–Sullivan formula. The ρ grid is 0, %s, 0.10, 0.25 "
         "and 0.50; Q and its P are computed at ρ = 0. A difference significant at ρ = 0 therefore holds a "
         "fortiori, and a non-significant difference does not establish equivalence. Bonferroni over the %d "
         "exposures tested is 0.05/%d = %s." % (_T2DH[0], _T2DH[1], _T2DH[2], _RHO_LAB["p_rho_0.05"], _RHO_LAB["p_rho_0.05"], len(_HET), len(_HET), _sci(0.05 / len(_HET))))

# ---------- S18: WHRadjBMI (adiposity distribution) ----------
# C047. The sheet carried WHRadjBMI->niHF / niHFpEF / niHFrEF rows. Those non-ischaemic heart-failure
# subtype outcomes are defined nowhere in the package and were RETIRED as circular in an earlier
# review round (excluding ischaemic cases conditions directly on CAD) — Table S17 uses the
# all-aetiology subtypes for exactly that reason. Dropped here and from the source CSV. The filter is
# applied at the generator so a regenerated CSV cannot reintroduce them silently.
RETIRED_HF_OUTCOMES = {"niHF", "niHFpEF", "niHFrEF"}
_WHR_ALL = read_csv("network_whradjbmi.csv")
_WHR = [r for r in _WHR_ALL if r["outcome"] not in RETIRED_HF_OUTCOMES]
assert _WHR, "S18: every WHRadjBMI row was filtered out"
# 2026-10-26 (v4.8 A5.1rf, M2): unadjusted WHR, the post hoc re-run the Results and Supplementary Results 8 cite (+0.265, 338 instruments; CANONICAL_FACTS v48.Q10 pins the same file).
# Read from results/v48/whr_unadj/network_whr_unadj_v48.csv; the file reaches Source_Data through lib_package (TABLE_ONLY_SOURCE_FILES and the results/v48/whr_unadj search folder).
# The sentences of the caption and note below that describe the rows are asserted against the rows, so a regenerated file that disagrees stops the build.
_WHRU = read_csv_at(os.path.join(RES, "v48", "whr_unadj", "network_whr_unadj_v48.csv"))
assert [r["outcome"] for r in _WHRU] == ["CAD", "HF", "T2D", "HFpEF", "HFrEF"] and {r["exposure"] for r in _WHRU} == {"WHR_unadj"}, \
    "S18: network_whr_unadj_v48.csv no longer holds the five unadjusted-WHR rows"
assert all(float(r["ivw_p"]) < 0.05 and float(r["ivw_b"]) > 0 for r in _WHRU), \
    "S18: the caption says unadjusted WHR was associated with heart failure, both subtypes, CAD and T2D, but a row of network_whr_unadj_v48.csv is not (P < 0.05, positive)"
_WHRU_HF = next(r for r in _WHRU if r["outcome"] == "HF")
assert float(_WHRU_HF["wm_b"]) < float(_WHRU_HF["ivw_b"]) and float(_WHRU_HF["egger_intercept_p"]) < 0.05, \
    "S18: the note says that for unadjusted WHR->HF the weighted median was smaller than the IVW estimate and the MR-Egger intercept nominally non-zero; the file disagrees"
_WHRADJ_P = {r["outcome"]: float(r["ivw_p"]) for r in _WHR}
assert _WHRADJ_P["CAD"] < 0.05 and _WHRADJ_P["T2D"] < 0.05 and _WHRADJ_P["HF"] > 0.05, \
    "S18: the caption says WHRadjBMI was associated with CAD and T2D but not with heart failure; network_whradjbmi.csv disagrees"
_WHRU_TITLE = ("Unadjusted WHR (Pulit 2019, GIANT and UK Biobank, European, combined-sex; post hoc) against CAD, HF, T2D and the "
               "all-aetiology HFpEF and HFrEF outcomes (Enzan 2025): univariable two-sample MR with instruments at P < %s clumped at "
               "r² < 0.001 within 10,000 kb against the 1000 Genomes European panel; IVW (multiplicative random effects), weighted median "
               "and MR-Egger" % _sci(5e-8))
_WHRU_COLS = [("Exposure", "str"), ("Outcome", "str"), ("nSNP", "int"), ("IVW β", "b"), ("IVW SE", "se"), ("IVW P", "p"),
              ("Egger β", "b"), ("Egger int. P", "p"), ("WM β", "b")]
# the analysis id 'WHR_unadj' is not printed (same rule as S8's _KG_READER): the exposure cell reads 'WHR (unadjusted)'
_WHRU_ROWS = [["WHR (unadjusted)", r["outcome"], r["nsnp"], r["ivw_b"], r["ivw_se"], r["ivw_p"], r["egger_b"], r["egger_intercept_p"], r["wm_b"]]
              for r in _WHRU]
write_sheet(wb, "S18_WHRadjBMI",
    "Table S18 | Waist-to-hip ratio (WHR) adjusted for BMI (WHRadjBMI; Pulit 2019, 694,649 European, combined-sex) and "
    "unadjusted WHR from the same source (block below). WHRadjBMI was associated with CAD and T2D but not with heart failure. "
    "Unadjusted WHR, which retains the overall-mass component that BMI adjustment removes, was associated with heart failure, "
    "both heart-failure subtypes, CAD and T2D: the heart-failure signal of central fat distribution tracked the overall-mass "
    "component, and because unadjusted WHR shares that component with BMI, this triangulates rather than separates mass and "
    "distribution. Steiger filtering was not applied to these edges.",
    NET12_COLS, _WHR,
    blocks=[(_WHRU_TITLE, _WHRU_COLS, _WHRU_ROWS)],
    note="WHRadjBMI is BMI-adjusted: conditioning on a heritable covariate can induce collider bias, which could distort its null HF association. "
         "Both WHR measures share UK Biobank with the CAD, HF and T2D outcomes, so direction is firmer than magnitude; for unadjusted WHR→HF the "
         "weighted median was also smaller than the IVW estimate and the MR-Egger intercept was nominally non-zero.")

# ---------- S19: zero-overlap cross-cohort ----------
_XC19 = read_csv("network_crosscohort_bbj_tpmi.csv")
_cc = [r for r in _XC19 if r["exposure"] == "CAD" and r["outcome"] == "CAD"]
assert len(_cc) == 1, f"expected exactly one CAD->CAD positive-control row, found {len(_cc)}"
_XC_CADCAD, _XC_CADCAD_P = float(_cc[0]["ivw_b"]), float(_cc[0]["ivw_p"])
write_sheet(wb, "S19_crosscohort",
    "Table S19 | Zero-overlap cross-cohort East Asian MR: Biobank Japan instruments against Taiwan (TPMI) outcomes, "
    "sharing no participants (a clean two-sample design addressing within-cohort overlap). The forward "
    "directions BMI→CAD/HF, LDL/TC→CAD, HbA1c→T2D and SBP→stroke are retained with no overlap, while "
    "SBP→CAD and SBP→HF are not; BMI→T2D does not either (null cross-cohort "
    "and within-BBJ, significant only within TPMI), a discrepancy compatible with overlap and/or "
    "cohort differences rather than attributable to either alone.",
    NET12_COLS, _XC19,
    # Round 4 (T2-8): the CAD->CAD row can be misread as a causal self-edge. It is the design's
    # positive control - Biobank Japan coronary instruments carried into the INDEPENDENT Taiwan
    # coronary outcome - so it is labelled as instrument validation, with the estimate READ from the
    # row rather than typed, so the sentence cannot drift from the table above it.
    note="Liftover hg19→hg38; allele-compatibility checked at extraction. SBP→CAD/HF attenuate to null "
         "cross-cohort (SBP→stroke survives) at standard errors no larger than the within-cohort "
         "estimates, so power does not explain the attenuation; within-cohort inflation and "
         f"outcome-definition differences remain open. The CAD→CAD row is not a causal self-edge: it applies the Biobank Japan coronary "
         f"instruments to the independent Taiwan coronary outcome and is reported as instrument / "
         f"positive-control validation of the cross-cohort design (β = {_XC_CADCAD:+.3f}, "
         f"P = {_sci(_XC_CADCAD_P)}).")   # plain P: a workbook cell shows markdown asterisks literally (2026-09-28)

# ---------- S20: Steiger direction margins (round-3 item A8) ----------
# The review noted that no complete margin table was evident in the workbook, only the default gate
# and selected liability-scale analyses. The margin is the informative quantity -- a prevalence sweep
# is near-vacuous because prevalence enters get_r_from_lor only through the allele-frequency
# conversion -- so the full per-edge table is surfaced here rather than left in results/.
STEIGER_MARGIN_COLS = [
    ("exposure", "Exposure", "str"), ("outcome", "Outcome", "str"),
    ("cross", "Cross-stage", "str"), ("direction", "Direction", "str"),
    ("r2_exp", "r² exposure", "b"), ("r2_out", "r² outcome", "b"),
    ("margin", "Margin (liability scale for binary traits)", "b"),
    ("margin_lo", "Margin, minimum over prevalence grid", "b"),
    ("margin_hi", "Margin, maximum over prevalence grid", "b"),
    ("margin_gate", "Margin of the quantitative call (as used for the graph)", "b"),
    ("fragile2", "Fragile (either margin < 1.5)", "str"),
]
_S20_COL = {k: get_column_letter(i) for i, (k, _, _) in enumerate(STEIGER_MARGIN_COLS, 1)}
FRAGILE = 1.5
_marg = read_csv("steiger_margin.csv")
assert all(r["fragile"] == ("TRUE" if float(r["margin"]) < FRAGILE else "FALSE") for r in _marg), \
    "S20: steiger_margin.csv's fragile flag is not margin < 1.5"
# The margin of each gating call (2026-09-28). The direction calls that admitted the staging-graph edges were
# made by the quantitative-trait approximation on both sides (06_mr.R); steiger_network_exact.csv reproduces
# every one of them and carries its margin (margin_floored). Its X->SBP rows are the position-only SBP
# extraction on which those calls were made, which steiger_sbp_strict.csv recomputes alongside the
# allele-compatible set that carries the IVW estimates.
_gate = {(r["exposure"], r["outcome"]): r for r in read_csv("steiger_network_exact.csv")
         if logical(r["in_staging_graph"]) == "TRUE"}
assert set(_gate) == {(r["exposure"], r["outcome"]) for r in _marg}, \
    "S20: the gate rows in the staging graph are not the edges of steiger_margin.csv"
assert all(logical(g["reproduces"]) == "TRUE" and logical(g["correct_floored"]) == "TRUE"
           and float(g["margin_floored"]) > 1 for g in _gate.values()), \
    "S20: a gate row does not reproduce the shipped call, or its call is not a correct direction"
_sbps20 = {(r["exposure"], r["outcome"]): r for r in read_csv("steiger_sbp_strict.csv")}
for _k, _g in _gate.items():
    if _k[1] == "SBP":
        assert abs(float(_g["margin_floored"]) / float(_sbps20[_k]["margin_positional_floored"]) - 1) < 1e-9, \
            f"S20 {_k}: the gate margin is not the position-only margin in steiger_sbp_strict.csv"
# The liability-scale columns of the X->SBP rows are the position-only extraction too: r² and margin equal the
# position-only liability values, and the prevalence-grid minimum and maximum bracket that margin and exclude
# the allele-compatible one wherever the two extractions differ (2026-09-28).
_s20_sbp = [r for r in _marg if r["outcome"] == "SBP"]
assert {(r["exposure"], r["outcome"]) for r in _s20_sbp} == {k for k in _gate if k[1] == "SBP"}, \
    "S20: the X→SBP rows of the table are not the X→SBP gate rows"
for _r in _s20_sbp:
    _p = _sbps20[(_r["exposure"], _r["outcome"])]
    for _k, _pk in (("r2_exp", "liab_r2_exp_positional_floored"), ("r2_out", "liab_r2_out_positional_floored")):
        assert abs(float(_r[_k]) / float(_p[_pk]) - 1) < 1e-9, \
            f"S20 {_r['exposure']}→SBP: {_k} is not the position-only liability-scale value"
    _lp, _ls = float(_p["liab_margin_positional_floored"]), float(_p["liab_margin_strict_floored"])
    assert abs(float(_r["margin"]) - _lp) < 5e-5, \
        f"S20 {_r['exposure']}→SBP: the liability-scale margin is not the position-only value"
    assert float(_r["margin_lo"]) - 5e-5 <= _lp <= float(_r["margin_hi"]) + 5e-5 \
        and (abs(_ls - _lp) < 5e-5 or not float(_r["margin_lo"]) - 5e-5 <= _ls <= float(_r["margin_hi"]) + 5e-5), \
        f"S20 {_r['exposure']}→SBP: the prevalence-grid range does not belong to the position-only extraction"
for _r in _marg:
    _g = float(_gate[(_r["exposure"], _r["outcome"])]["margin_floored"])
    _r["margin_gate"] = _g
    _r["fragile2"] = "TRUE" if min(float(_r["margin"]), _g) < FRAGILE else "FALSE"
_mvals = sorted((float(r["margin"]), f"{r['exposure']}→{r['outcome']}") for r in _marg)
_gvals = sorted((r["margin_gate"], f"{r['exposure']}→{r['outcome']}") for r in _marg)
assert _mvals[0][1] == _gvals[0][1] and f"{_mvals[0][0]:.2f}" == f"{_gvals[0][0]:.2f}", \
    "S20: the smallest margin is no longer the same edge and value on both computations"
# The continuous-to-continuous edges, and the claim that prevalence cannot move their margin, are
# derived from the table rather than typed (2026-09-28).
_BIN_NODES = {"CAD", "HF", "T2D", "Stroke", "CKD"}
_mcont = [r for r in _marg if r["exposure"] not in _BIN_NODES and r["outcome"] not in _BIN_NODES]
assert _mcont and all(r["margin_lo"] == r["margin"] == r["margin_hi"] for r in _mcont), \
    "S20: a continuous-to-continuous edge has a prevalence-dependent margin"
_cont_agree = max(abs(r["margin_gate"] / float(r["margin"]) - 1) for r in _mcont)
assert _cont_agree < 1e-3, "S20: the two computations differ by 0.1% or more on an edge without a binary trait"
# The 40-fold prevalence statement is read from the per-side sweep output (prevalence 0.01 against 0.40),
# which must cover exactly the edges with a binary exposure or outcome. Even if the exposure and outcome
# sides moved by the largest change in opposite directions, the smallest such margin must stay above 1
# (2026-09-28).
_p40 = read_csv("steiger_prevalence_40x.csv")
assert _p40 and all(abs(abs(float(r["r2_prev_040"]) / float(r["r2_prev_001"]) - 1) - abs(float(r["rel_change"])))
                    < 1e-9 for r in _p40), \
    "S20: rel_change in steiger_prevalence_40x.csv is not the prevalence-0.01 to 0.40 change in summed r²"
_mbin =[r for r in _marg if r["exposure"] in _BIN_NODES or r["outcome"] in _BIN_NODES]
assert {(r["exposure"], r["outcome"]) for r in _p40} == {(r["exposure"], r["outcome"]) for r in _mbin}, \
    "S20: the 40-fold prevalence sweep does not cover exactly the edges with a binary exposure or outcome"
assert len(_mbin) + len(_mcont) == len(_marg), "S20: an edge is neither binary-endpoint nor continuous"
_p40_rc = sorted(abs(float(r["rel_change"])) for r in _p40)
_p40_max = _p40_rc[-1]
# (2026-09-28) "at most X%" is an upper bound, so the maximum is rounded UP to the printed decimal (0.046112
# prints as 4.7%, not 4.6%), the rule 61b_steiger_margin.py applies to the same figure.
_p40_max_up = math.ceil(round(1000 * _p40_max, 6)) / 10
assert _p40_max_up >= round(100 * _p40_max, 6) > round(_p40_max_up - 0.1, 6), \
    "S20: the printed 40-fold bound is not the maximum rounded up"
_p40_med = (_p40_rc[len(_p40_rc) // 2] + _p40_rc[(len(_p40_rc) - 1) // 2]) / 2
_mbin_min = min((float(r["margin"]), f"{r['exposure']}→{r['outcome']}") for r in _mbin)
assert _mbin_min[0] * (1 - _p40_max) / (1 + _p40_max) > 1, \
    "S20: the largest 40-fold prevalence change could reverse the smallest binary-endpoint margin"
# Cross-stage edges below the fragility threshold on the quantitative call: exactly one, a backward X->SBP
# edge, whose call is unchanged on the allele-compatible SBP set (read from steiger_sbp_strict.csv) (2026-09-28).
_xfrag = [r for r in _marg if logical(r["cross"]) == "TRUE" and r["margin_gate"] < FRAGILE]
assert len(_xfrag) == 1 and _xfrag[0]["direction"] == "backward" and _xfrag[0]["outcome"] == "SBP", \
    "S20: the cross-stage edges below 1.5 on the quantitative call are no longer one backward X→SBP edge"
_xf = _xfrag[0]
_xf_s = _sbps20[(_xf["exposure"], _xf["outcome"])]
assert (logical(_xf_s["correct_positional_floored"]) == logical(_xf_s["correct_strict_floored"])
        == logical(_xf_s["shipped_correct"]) == "TRUE" and logical(_xf_s["call_change_floored"]) == "FALSE"), \
    f"S20: the {_xf['exposure']}→SBP call changes on the allele-compatible set"
assert not [r for r in _marg if logical(r["cross"]) == "TRUE" and float(r["margin"]) < FRAGILE], \
    "S20: a cross-stage edge is below 1.5 on the liability scale"
# Without the P floor (2026-09-28): the quantitative call is recomputed in steiger_network_exact.csv
# (margin_exact) and the liability-scale margin in steiger_margin_exact.csv, whose floored margins reproduce
# column G. No call in the table may change on either, and on the quantitative call the edge below 1.5 across
# stages must stay the same single edge; its floor-free margin is printed in the caption.
_mex = {(r["exposure"], r["outcome"]): r for r in read_csv("steiger_margin_exact.csv") if r["set"] == "staging"}
assert set(_mex) == {(r["exposure"], r["outcome"]) for r in _marg} and all(
    abs(float(_mex[(r["exposure"], r["outcome"])]["margin_floored"]) - float(r["margin"])) < 5e-5 for r in _marg), \
    "S20: steiger_margin_exact.csv does not reproduce the liability-scale margins of the table"
assert all(logical(m["correct_exact"]) == "TRUE" and logical(m["flip"]) == "FALSE" for m in _mex.values()), \
    "S20: a liability-scale call changes without the P floor"
assert all(logical(g["correct_exact"]) == "TRUE" and float(g["margin_exact"]) > 1 for g in _gate.values()), \
    "S20: a quantitative call changes without the P floor"
_xfrag_ex = [r for r in _marg if logical(r["cross"]) == "TRUE"
             and float(_gate[(r["exposure"], r["outcome"])]["margin_exact"]) < FRAGILE]
assert _xfrag_ex == [_xf], \
    "S20: without the P floor the cross-stage edges below 1.5 on the quantitative call are not the same single edge"
_xf_ex = float(_gate[(_xf["exposure"], _xf["outcome"])]["margin_exact"])
_nfrag = sum(r["fragile2"] == "TRUE" for r in _marg)
_NUMWORD = dict(enumerate("zero one two three four five six seven eight nine".split()))
assert _mvals[-1][1] == _gvals[-1][1], "S20: the largest margin is no longer the same edge on both computations"
write_sheet(wb, "S20_Steiger_margins",
    "Table S20 | Steiger direction margins for every edge in the staging graph. The margin is "
    "r²exposure / r²outcome; Steiger calls the direction correct when it exceeds 1, so the margin, not a "
    "range of prevalences, is what shows whether a direction call is fragile. The direction calls that admitted "
    "these edges were made with the quantitative-trait approximation on both sides; column "
    f"{_S20_COL['margin_gate']} gives the margin of each call as used for the graph. Columns {_S20_COL['r2_exp']}–"
    f"{_S20_COL['margin']} recompute the margin with binary traits on the liability scale at the base "
    f"prevalence, and columns {_S20_COL['margin_lo']}–{_S20_COL['margin_hi']} give its minimum and maximum over "
    "the prevalence grid; the two computations agree to within 0.1% on edges without a binary trait. The "
    f"smallest margin anywhere in the graph is {_mvals[0][1]} at {_mvals[0][0]:.2f}× on both computations, and the "
    f"largest is {_mvals[-1][1]}, at {_mvals[-1][0]:.0f}× on the liability scale and {_gvals[-1][0]:.0f}× on the "
    f"quantitative call. The {_NUMWORD.get(len(_s20_sbp), str(len(_s20_sbp)))} edges into SBP use the "
    "position-only SBP extraction on which their calls were made (Table S21 gives the allele-compatible "
    f"estimates). On the quantitative call the backward cross-stage edge {_xf['exposure']}→SBP "
    f"is the only cross-stage edge below {FRAGILE}×, at {_xf['margin_gate']:.2f}×; its call is unchanged on the "
    f"allele-compatible set, where the margin is {float(_xf_s['margin_strict_floored']):.2f}×. On the liability scale the smallest margin on an edge with a "
    f"binary exposure or outcome is {_mbin_min[1]} at {_mbin_min[0]:.2f}×, and a 40-fold prevalence range (0.01 "
    f"against 0.40) moves a binary trait's summed r² by at most {_p40_max_up:.1f}% (median "
    f"{100 * _p40_med:.1f}% over {len(_p40)} binary sides), so those margins are not conditional on the assumed "
    f"prevalence. The fragile flag marks the {_NUMWORD.get(_nfrag, str(_nfrag))} edges with either margin "
    f"(column {_S20_COL['margin_gate']} or {_S20_COL['margin']}) below {FRAGILE}. Margins computed from variant P "
    "values use TwoSampleMR's floor of 10⁻²⁰⁰ on those P values (binary traits on the liability scale do not "
    "use P). Without the floor no call in the table changes on either computation, and on the quantitative "
    f"call {_xf['exposure']}→SBP remains the only cross-stage edge below {FRAGILE}×, at {_xf_ex:.2f}×; the "
    "floor-free liability-scale margins are summarised in Supplementary Methods 11.",
    STEIGER_MARGIN_COLS, _marg,
    note=f"The minimum and maximum over the prevalence grid are the smallest and largest liability-scale margins "
         f"across the prevalences assumed for each binary trait (a two-dimensional grid where both traits are "
         f"binary); the {len(_mcont)} continuous-to-continuous edges are computed without a prevalence "
         "parameter, so minimum = margin = maximum and they are prevalence-invariant. This analysis is "
         "one-sided: it covers edges the quantitative Steiger criterion already admitted and cannot recover an edge "
         "the criterion wrongly rejected.")

# ---------- S21: strict allele-compatible X->SBP promoted to primary (round-3 blocker 2) ----------
SBP_STRICT_COLS = [
    ("exposure", "Exposure", "str"), ("outcome", "Outcome", "str"),
    ("base_nsnp", "nSNP, position-only", "int"), ("base_b", "β, position-only", "b"),
    ("base_p", "P, position-only", "p"),
    ("strict_nsnp", "nSNP, strict (PRIMARY)", "int"), ("strict_b", "β, strict (PRIMARY)", "b"),
    ("strict_se", "SE, strict", "se"), ("strict_p", "P, strict (PRIMARY)", "p"),
    ("sign_same", "Sign unchanged", "str"), ("both_bonf", "Bonferroni status unchanged", "str"),
]
write_sheet(wb, "S21_SBP_strict_primary",
    "Table S21 | Disease- and trait-to-SBP edges re-estimated on strict allele-compatible instruments, "
    "which are the primary analysis. The SBP outcome statistics are keyed by position with no rsID, "
    "so extraction matched on position alone and allele compatibility was enforced only at "
    "harmonisation; harmonisation cannot repair a row selected wrongly at extraction. The strict set "
    "keeps only allele-matched and strand-flip variants, dropping every strand-ambiguous one. Point "
    "estimates differ between the two extractions — CAD→SBP is +1.48 on the strict set against +1.82 on "
    "the position-only set — and exactly one edge differs in significance status: HDL→SBP sits below the "
    "network Bonferroni threshold on the strict set, giving 58 Bonferroni-significant edges and a "
    "54-edge Steiger-directed graph. HDL→SBP is intra-stage, "
    "so cross-stage concordance is unchanged at 0.926 (25/27).",
    SBP_STRICT_COLS, read_csv("sbp_strict_mr.csv"),
    note="Position-only estimates are retained as a transparency sensitivity comparator, not as an alternative "
         "primary analysis. At the genome-wide-strict bar CAD→SBP does not clear 5e-8 (P = 1.11e-07), so that "
         "robustness variant reads 1.000 (19/19) — higher than the primary only because the "
         "discordant edge falls below a threshold.")

# ---------- S22: degree-preserving null mixing diagnostics (round-3 blocker 3) ----------
MIXING_COLS = [
    ("swaps_per_edge", "Successful swaps per edge", "int"), ("seed", "Seed", "int"),
    ("p", "Null P", "b"), ("accept_pct", "Acceptance (%)", "b"),
    ("turnover_pct", "Edge turnover (%)", "b"), ("orig_kept_pct", "Original edges kept (%)", "b"),
    ("mean_successful_swaps", "Mean successful swaps", "b"),
    ("target_swaps", "Target swaps", "int"), ("replicates_capped", "Replicates hitting the cap", "int"),
]
write_sheet(wb, "S22_degree_null_mixing",
    "Table S22 | Mixing diagnostics for the degree-preserving rewiring null, the analysis that bounds "
    "the staging conclusion. Chain length is measured in SUCCESSFUL double-edge swaps per edge — "
    "invalid proposals are retried rather than skipped, so the realised chain is the reported one — "
    "and the null P is reported at 10×, 25×, 50× and 100× across three independent seeds, alongside "
    "acceptance rate and edge turnover, so that the conclusion rests on a measured chain.",
    MIXING_COLS, read_csv("degree_null_mixing.csv"),
    note="Turnover is the fraction of the observed graph's edges no longer present after rewiring; it "
         "shows the chain leaves the neighbourhood of the observed graph rather than resampling it.")

# ---------- S23: the prespecified East Asian multivariable fits (v4.8 A3.7, 2026-10-24) ----------
# Appended after S22 so that no existing table number moves. Table 1 row 2 cites this table for the six sensitivity fits, MVMR-Egger and Q-minimisation that no figure shows
# (Figure 4a shows the three East Asian odds ratios). Every value is read from results/v48/mvmr_eas_hf.csv (script 82b) and mvmr_eas_hf_mediation.csv (script 82c); the words are reader labels
# for the analysis file's identifiers (the prespecification's own labels S1-S6 are not printed: they would collide with Supplementary Tables S1-S6, and F50 refuses them in a workbook cell).
_EAS23 = read_csv("v48/mvmr_eas_hf.csv")
_EAS23_MED = read_csv("v48/mvmr_eas_hf_mediation.csv")
_EAS_MODEL = {"primary": "Primary", "S1_bmi_cad": "Biobank Japan exposures only", "S2_enzan_primary": "Primary, Biobank Japan heart-failure outcome",
              "S2_enzan_S1": "Biobank Japan exposures only, Biobank Japan heart-failure outcome", "S4_noT2Dsig_bmi": "T2D-associated BMI instruments removed",
              "S5_pool5": "SBP and LDL instruments added", "S6_strict_clump": "Stricter clumping"}
_EAS_OUT = {"TPMI HF (PheCode 428)": "TPMI heart failure (PheCode 428)", "Enzan 2025 BBJ HF": "Biobank Japan heart failure (Enzan 2025)"}
_EAS_EST = {"MVMR-IVW": "MVMR-IVW", "MVMR-Egger (oriented on BMI)": "MVMR-Egger (oriented on BMI)", "MVMR-Egger intercept": "MVMR-Egger intercept", "Q-minimisation (qhet)": "Q-minimisation"}
_EAS_COR = {"not used": "not applicable", "est": "estimated from null variants", "unitvar": "unit-variance correction", "literal": "Pearson, variants null for all exposures",
            "identity": "none", "cs-0.3": "common −0.3", "cs+0.3": "common +0.3"}
_EAS_CI = {"normal, multiplicative random effects, phi = max(1, residual variance)": "normal, multiplicative random effects", "normal, same floor": "normal, multiplicative random effects",
           "point only": "point estimate only", "BCa bootstrap over SNPs": "BCa bootstrap over variants", "percentile bootstrap over SNPs": "percentile bootstrap over variants"}
_EAS_F = [("gencov0", "Zero covariance"), ("est", "Estimated from null variants"), ("unitvar", "Unit-variance correction"), ("literal", "Pearson, variants null for all exposures"),
          ("cs-0.3", "Common correlation −0.3"), ("cs0", "Common correlation 0"), ("cs+0.3", "Common correlation +0.3")]
for _col, _map in (("model", _EAS_MODEL), ("outcome", _EAS_OUT), ("estimator", _EAS_EST), ("ci_type", _EAS_CI)):
    assert {r[_col] for r in _EAS23} <= set(_map), f"S{EAS_MVMR_TABLE}: mvmr_eas_hf.csv holds a {_col} the reader labels do not name: {sorted({r[_col] for r in _EAS23} - set(_map))}"
assert {r["pcor"].replace(" [bootstrap]", "") for r in _EAS23} <= set(_EAS_COR), f"S{EAS_MVMR_TABLE}: mvmr_eas_hf.csv holds a sampling-correlation setting the reader labels do not name"
_B23 = {int(float(r["B"])) for r in _EAS23 if r["ci_type"].startswith(("BCa", "percentile"))}
assert _B23 == {2000}, f"S{EAS_MVMR_TABLE}: the bootstrap rows disagree on B: {_B23}"
_B23 = _B23.pop()
assert all(float(r["n_nonconv"]) == 0 for r in _EAS23 if r["ci_type"].startswith("BCa")), f"S{EAS_MVMR_TABLE}: a Q-minimisation bootstrap has non-converged fits, which the caption says there are none of"
assert min(float(r["p"]) for r in _EAS23 if r["ci_type"].endswith("bootstrap over SNPs") and float(r["p"]) > 0) >= 2.0 / _B23 - 1e-12, f"S{EAS_MVMR_TABLE}: a bootstrap P is smaller than 2/B"
_FLOOR23 = "<%g" % (2.0 / _B23)
_prim = [r for r in _EAS23 if r["model"] == "primary"]
_NSNP23 = {r["nsnp"] for r in _prim}
assert len(_NSNP23) == 1, f"S{EAS_MVMR_TABLE}: the primary model's variant count is not one number"
_NSNP23 = int(float(_NSNP23.pop()))
_s6 = [r for r in _EAS23 if r["model"] == "S6_strict_clump" and r["exposure"] == "CAD" and r["estimator"] == "MVMR-IVW"]
assert len(_s6) == 1 and float(_s6[0]["condF_est"]) < 10, f"S{EAS_MVMR_TABLE}: the caption says CAD is weakly instrumented under the stricter clumping (conditional F below 10)"
_F6_CAD = float(_s6[0]["condF_est"])
_bmi_iv = [r for r in _EAS23 if r["exposure"] == "BMI" and r["lo"] not in ("", "NA")]
assert all(float(r["lo"]) > 0 for r in _bmi_iv), f"S{EAS_MVMR_TABLE}: a BMI interval does not exclude zero, but the note says all do"
_N_BMI_IV = len(_bmi_iv)
_ALL_MODEL_EXPO = {(r["model"], r["exposure"]): r for r in _EAS23 if r["exposure"] != "(intercept)"}
assert {m for m, _ in _ALL_MODEL_EXPO} == set(_EAS_MODEL) and all({e for m2, e in _ALL_MODEL_EXPO if m2 == m} >= {"BMI", "CAD"} for m in _EAS_MODEL), f"S{EAS_MVMR_TABLE}: a model lacks its BMI or CAD rows (the two Biobank-Japan-only models have no T2D)"
for _r in _ALL_MODEL_EXPO.values():
    assert float(_r["condF_gencov0"]) == float(_r["condF_cs0"]), f"S{EAS_MVMR_TABLE}: zero covariance and a common correlation of 0 must give the same conditional F by construction"
_MED23 = [r for r in _EAS23_MED if r["row"] == "zero correlation"]
assert len(_MED23) == 1 and _MED23[0]["estimable"] == "False", f"S{EAS_MVMR_TABLE}: the East Asian CAD share is no longer recorded as not estimable"
_MED23 = _MED23[0]
assert float(_MED23["a"]) - 1.959964 * float(_MED23["se_a"]) < 0 < float(_MED23["a"]) + 1.959964 * float(_MED23["se_a"]), f"S{EAS_MVMR_TABLE}: the BMI to CAD interval excludes zero, so the share rule is met and the caption is wrong"
assert float(_MED23["b"]) - 1.959964 * float(_MED23["se_b"]) > 0, f"S{EAS_MVMR_TABLE}: the CAD to heart-failure interval no longer excludes zero"


def _p23(r):
    if r["p"] in ("", "NA"):
        return None
    return _FLOOR23 if (r["ci_type"].endswith("bootstrap over SNPs") and float(r["p"]) == 0.0) else r["p"]


_S23_ROWS = [dict(model=_EAS_MODEL[r["model"]], outcome=_EAS_OUT[r["outcome"]], exposure=("Intercept" if r["exposure"] == "(intercept)" else r["exposure"]), nsnp=r["nsnp"],
                  estimator=_EAS_EST[r["estimator"]], cor=_EAS_COR[r["pcor"].replace(" [bootstrap]", "")], ci=_EAS_CI[r["ci_type"]],
                  b=r["b"], se=r["se"], lo=r["lo"], hi=r["hi"], p=_p23(r)) for r in _EAS23]
_S23_FROWS = [[_EAS_MODEL[m], e] + [r["condF_" + k] for k, _ in _EAS_F] for (m, e), r in _ALL_MODEL_EXPO.items()]
_MM = lambda x, nd=1: ("%.*f" % (nd, x)).replace("-", "−")
_S23_NOTE = (
    "Estimates are log-odds of heart failure per SD of BMI and per unit of log-odds liability to CAD or T2D (OR = exp β). IVW and MVMR-Egger standard errors use multiplicative random effects, "
    "φ = max(1, residual variance). MVMR-Egger orients variants on BMI, and its intercept tests directional pleiotropy. Q-minimisation uses the sampling correlation between exposures estimated from null variants "
    "(|z| < 1 for each pair, corrected for that truncation). For the primary model, its 95% intervals are bias-corrected and accelerated (BCa) bootstrap intervals over variants "
    f"(B = {_B23:,}, no non-converged fits), repeated with no correlation and with common correlations of −0.3 and +0.3, and MVMR-Egger also has a percentile bootstrap interval. "
    "The other models give Q-minimisation point estimates. A bootstrap P is two-sided (twice the smaller tail fraction); "
    f"{_FLOOR23} means no bootstrap estimate fell on the far side of zero. Conditional F is shown under seven covariance settings, two of which (zero covariance and a common correlation of 0) coincide by construction. "
    f"All {_N_BMI_IV} BMI intervals exclude zero. The product-method CAD share is not interpreted: the prespecified rule requires both the BMI→CAD and the CAD→heart-failure intervals to exclude zero, "
    f"and the BMI→CAD interval does not. For completeness, the share is {_MM(float(_MED23['prod_point']))}% ({_MM(float(_MED23['prod_lo']))} to {_MM(float(_MED23['prod_hi']))}%).")
write_sheet(wb, _S23_SHEET,
    f"Table S{EAS_MVMR_TABLE} | Prespecified East Asian multivariable MR of heart failure on BMI, conditional on CAD and T2D liability, with sensitivity models. "
    "The analysis plan, criteria and interpretation rules were fixed before the model's conditional estimates were computed, after the univariable East Asian estimates and the conditional instrument strengths under candidate clumping rules were known; the estimator of the sampling correlation between exposures "
    "was chosen afterwards, and every correlation setting is reported. "
    f"Primary model: Biobank Japan BMI and CAD instruments and AGEN T2D instruments, clumped jointly (r² < 0.01 within 10 Mb on a 1000 Genomes East Asian panel; {_NSNP23} variants), "
    "against hospital-coded heart failure in TPMI (PheCode 428). TPMI shares no participants with Biobank Japan; AGEN includes two small Taiwanese studies, so the T2D coefficient may share a few participants with the outcome. "
    "Each sensitivity model changes one thing. "
    "Biobank Japan exposures only: T2D and its AGEN instruments are dropped, so no participant is shared with the outcome. "
    "Biobank Japan heart-failure outcome (two models): the primary and the Biobank-Japan-only models refitted against Biobank Japan heart failure (Enzan 2025), which shares participants with the exposures. "
    "T2D-associated BMI instruments removed: BMI instruments genome-wide significant for AGEN T2D are deleted, which addresses diabetes-linked variants in a hospital-based BMI GWAS. "
    "Biobank Japan SBP and LDL instruments added to the instrument pool, as in the European five-trait specification; the model exposures stay BMI, CAD and T2D. "
    f"Stricter clumping: r² < 0.001 within 10 Mb, as in the European analysis; CAD is weakly instrumented here (conditional F {_F6_CAD:.1f}).",
    [("model", "Model", "str"), ("outcome", "Heart-failure outcome", "str"), ("exposure", "Exposure", "str"), ("nsnp", "nSNP", "int"),
     ("estimator", "Estimator", "str"), ("cor", "Sampling correlation between exposures", "str"), ("ci", "Interval", "str"),
     ("b", "β", "b"), ("se", "SE", "se"), ("lo", "95% interval, low", "b"), ("hi", "95% interval, high", "b"), ("p", "P", "p")],
    _S23_ROWS,
    blocks=[("Conditional F of each exposure under seven settings for the sampling covariance between exposures",
             [("Model", "str"), ("Exposure", "str")] + [(lab, "b") for _, lab in _EAS_F], _S23_FROWS)],
    note=_S23_NOTE)
_S23_WS = wb[_S23_SHEET]
for _col, _w in (("B", 34), ("C", 26), ("F", 22), ("G", 24), ("H", 12)):
    _S23_WS.column_dimensions[_col].width = max(_S23_WS.column_dimensions[_col].width or 0, _w)

# ---------- metadata (global rule 8) ----------
wb.properties.creator = "Bertrand Chin-Ming Tan"
wb.properties.lastModifiedBy = "Bertrand Chin-Ming Tan"
# Journal-facing file properties: the Additional-file label and the article title (2026-09-28).
wb.properties.title = "Additional file 3: Supplementary Tables"
wb.properties.subject = CANON_TITLE
# Derive the range from the sheets actually written; the hardcoded "S2–S11" understated a
# workbook that holds S1–S12.
_ids = sorted({int(m.group(1)) for s in wb.sheetnames
               for m in [_re.match(r"S(\d+)", s)] if m})
# The description used to paraphrase the title as a literal, and duly went stale when the title
# changed on 2026-07-25 -- still advertising the retired "cross-ancestry MR map of selected CKM
# traits" in the workbook's file properties, where no gate reads it. Reuse CANON_TITLE, which is
# already derived from FRONT_MATTER.md for the Contents sheet, rather than deriving it twice.
wb.properties.description = (
    f"Supplementary Tables S{_ids[0]}–S{_ids[-1]} ({len(wb.sheetnames)} worksheets) for: "
    f"{CANON_TITLE}")

# C103. The Contents sheet is the workbook's index; a hand-maintained index drifts from the book it
# indexes and nothing noticed. Refuse to save a workbook whose data sheets and Contents rows disagree.
_DATA_SHEETS = [s for s in wb.sheetnames if s != "Contents"]
# A3.7: the East Asian multivariable table is APPENDED, so no existing table number moved and the ids stay 1..N (gate F37 [range basis]).
_S_IDS = [int(re.match(r"S(\d+)", n).group(1)) for n in _DATA_SHEETS if re.match(r"S(\d+)", n)]
assert EAS_MVMR_TABLE == max(i for i in _S_IDS if i != EAS_MVMR_TABLE) + 1 and sorted(set(_S_IDS)) == list(range(1, len(set(_S_IDS)) + 1)) and _DATA_SHEETS[-1] == _S23_SHEET,     "lib_package.EAS_MVMR_TABLE is not the next table number after the existing sheets, or the East Asian sheet is not the last sheet"
_TOC_SHEETS = [t[0] for t in TOC]
assert len(_TOC_SHEETS) == len(set(_TOC_SHEETS)), "Contents lists a sheet twice"
_missing = [s for s in _DATA_SHEETS if s not in _TOC_SHEETS]
_extra = [s for s in _TOC_SHEETS if s not in _DATA_SHEETS]
assert not _missing and not _extra, (
    "Contents does not index the workbook: %d data sheets, %d Contents rows; missing %s; stale %s"
    % (len(_DATA_SHEETS), len(_TOC_SHEETS), _missing, _extra))

# The S14 sentence on the extension nodes cites the overlap statements of S17 and S18 and says exposure-outcome
# overlap was not assessed for the subtype and CAC edges; each part is checked against the sheets as written:
# S18 states the WHRadjBMI overlap, S17's only overlap statement is the East Asian outcome one, and S16 has
# none (2026-09-28).
def _sheet_text(name):
    return " ".join(str(c.value) for row in wb[name].iter_rows() for c in row if isinstance(c.value, str))
# A3.7: the S17 caption now spells the outcome 'heart-failure' (the Methods' own wording) instead of 'HF'.
assert "overlaps the Biobank Japan heart-failure outcome" in _sheet_text("S17_HF_subtypes") \
    and _sheet_text("S17_HF_subtypes").lower().count("overlap") == 1, \
    "S14 cites S17's one overlap statement (the East Asian outcome component), which S17 no longer states alone"
# 2026-10-26 (A5.1rf, M2): the S18 note now covers both WHR measures ("Both WHR measures share UK Biobank ..."), so the phrase is the plural-subject form.
assert "share UK Biobank with the CAD, HF and T2D outcomes" in _sheet_text("S18_WHRadjBMI"), \
    "S14 cites S18 for the WHRadjBMI overlap, which S18 no longer states"
assert "overlap" not in _sheet_text("S16_CAC_node").lower(), \
    "S14 says CAC exposure-outcome overlap was not assessed, but S16 now describes overlap"

# Row heights from each sheet's final column widths (2026-09-28).
for _ws in wb.worksheets:
    refit_heights(_ws, contents=(_ws.title == "Contents"))

path = os.path.join(OUT, "Supplementary_Tables.xlsx")
wb.save(path)

# Global rule 8. wb.properties covers dc:creator / cp:lastModifiedBy, but openpyxl also writes
# docProps/app.xml advertising its own name and version, which is third-party tool provenance in a
# shipped file. Rewrite that one part in place; everything else in the package is byte-identical.
# The part names no generating application or version (both elements are optional), so it neither
# carries the tool's provenance nor claims a different program wrote the file (2026-09-28).
import zipfile, shutil, tempfile
_APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop><LinksUpToDate>false</LinksUpToDate>'
        '<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged></Properties>')
_tmp = tempfile.mktemp(suffix=".xlsx")
with zipfile.ZipFile(path) as _zin, zipfile.ZipFile(_tmp, "w", zipfile.ZIP_DEFLATED) as _zout:
    for _it in _zin.infolist():
        _data = _APP.encode("utf-8") if _it.filename == "docProps/app.xml" else _zin.read(_it.filename)
        _zout.writestr(_it, _data)
shutil.move(_tmp, path)
assert wb.properties.creator == wb.properties.lastModifiedBy == "Bertrand Chin-Ming Tan"
with zipfile.ZipFile(path) as _zchk:
    assert not re.search(r"<(Application|AppVersion|Template)\b", _zchk.read("docProps/app.xml").decode("utf-8")), \
        "the workbook's extended properties still name a generating application"

print("wrote", path, "with", len(wb.sheetnames), "sheets:", wb.sheetnames)
print("Contents indexes all %d data sheets; BH FDR family m=%d; S18 dropped %d retired niHF rows"
      % (len(_DATA_SHEETS), _S2_M, len(_WHR_ALL) - len(_WHR)))
