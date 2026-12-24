"""Append Supplementary Tables S24-S26 (pathway extension, mech1221) to the RELEASED workbook, as a NEW file.

v1.3 deposit script (P2 of the eBioMedicine package, 2026-12-23). It never runs or imports build_supp_tables.py (importing
that module runs it and overwrites the released workbook); the header/caption/note style is copied from the released
S23 sheet's own cells. Every S1-S23 sheet and Contents rows 1-33 are asserted unchanged against the released file
(identity_check), so the append cannot alter a released table.

    python -s build_supp_tables_mech.py [--in SRC.xlsx] [--ref RELEASED.xlsx] [--out OUT.xlsx]
    python -s build_supp_tables_mech.py --check-only OUT.xlsx [--ref RELEASED.xlsx]

Defaults: --in and --ref = manuscript/Supplementary_Tables.xlsx (the released v1.2.7 / v4.11 workbook, md5 asserted equal to
the copy inside CKM_Paper4_submission_package_v4.11.zip when that zip is present); --out =
manuscript/Supplementary_Tables_mech.xlsx (a new name, so the released file is never overwritten; the package step must
repoint its copy maps to it).

Sources (mech1221 only; nothing else is read): A_EAS_shares_sanderson.csv (never A_EAS_shares.csv, the pre-Block-E file),
A_EAS_gates_sanderson.csv, A_EUR_shares.csv, A_EUR_gates.csv, QMIN_refit.csv (Q-minimisation values come ONLY from here),
B_gate.csv, S_supp_checks.csv (reported columns only; run1_presso_* and presso64_* never printed), and
mech1221_DEVIATIONS.txt (labels D2, I3).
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

import copy, csv, hashlib, os, re, shutil, sys, tempfile, zipfile
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

IB = Path(__file__).resolve().parents[1]
M = IB / "results/v48/mech1221"
DEV = (IB / "results/v48/mech1221_DEVIATIONS.txt").read_text(encoding="utf-8")
RELEASED = IB / "manuscript/Supplementary_Tables.xlsx"
ZIP = IB.parent / "CKM_Paper4_submission_package_v4.11.zip"
AUTHOR = "Bertrand Chin-Ming Tan"
N_RELEASED_DATA = 31          # S1_data_sources ... S23_EAS_conditional_HF
NEW = [("S24_pathway_shares", "S24"), ("S25_LV_remodelling_gate", "S25"), ("S26_robustness_checks", "S26")]
# P3a (2026-12-23, audit M9): the ONLY permitted deltas against the released S1-S23 sheets and properties:
#   (i) ONE new S1 row (the Neale UK Biobank SBP release, author decision: web reference + S1 row) inserted as row 33, the
#       blank row moving 33 -> 34 and the note 34 -> 35 (S1 compared with that one-row offset);
#  (ii) Contents!A1, properties.subject and properties.title set to the Title A strings ("Additional file 3" removed);
# (iii) P3b (2026-12-23): in S1 cell F21 (the same address before and after the row-33 insert), and
#       nowhere else, "per-SNP N in the shipped file" reads "per-SNP N in the distributed file". No other S1-S23 cell may differ.
S1_WORD_CELL, S1_WORD_OLD, S1_WORD_NEW = "F21", "per-SNP N in the shipped file", "per-SNP N in the distributed file"
S1D = "S1_data_sources"
_FM = (IB / "figures/FRONT_MATTER.md").read_text(encoding="utf-8")
TITLE_A = " ".join(re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", _FM, flags=re.S).group(1).split())
assert TITLE_A.startswith("Pathways linking body mass index"), TITLE_A
_SM = " ".join((IB / "figures/SUPPL_METHODS.md").read_text(encoding="utf-8").split())
_nn = re.search(r"Neale Lab round 2, field 4080, http://www\.nealelab\.is/uk-biobank; ([\d,]+) participants", _SM)
assert _nn, "Supplementary Methods no longer give the Neale sample size"
NEALE_ROW = ["Systolic blood pressure (no BMI adjustment)", "Sensitivity exposure (SBP source; pathway models)", "European",
             "UK Biobank (Neale Lab round 2, field 4080)", "no accession; Neale Lab release http://www.nealelab.is/uk-biobank",
             _nn.group(1), "hg19", "Neale 2018"]
# Revision phase 2 (2026-12-24):
# (iv) S1: five more source rows after the Neale row (European AF, East Asian AF, the three cardiac-imaging GWAS), every value
#      read from the loader that opens the file or from the Supplementary Methods, never typed; the note gains one sentence;
#  (v) S11b: one labelled extra row, HF→T2D (Figure 3c), from the headline MR-PRESSO run, outside the 58 Bonferroni-significant
#      edges (their count is unchanged), and one note sentence;
# (vi) cell text edits, each exact and asserted: S3b and S23 notes (Q-minimisation estimator sentence, its bound derived from the
#      tau diagnostics), the S3c caption (difference method), S10 units (HbA1c and eGFR, European), S15 eGFR scale, S14 and S19
#      T2D footnotes (AGEN instruments; overlap with TPMI not excluded).
_IB_ = IB


def _src_rx(path, rx, n=1):
    m = re.search(rx, open(path, encoding="utf-8").read())
    assert m, f"{path}: {rx!r} not found"
    return m.groups() if n > 1 else m.group(1)


_ncas, _nctl = (int(x) for x in _src_rx(_IB_ / "scripts/92m_a_mech_eur_extract.py", r"NIELSEN_CASES, NIELSEN_CONTROLS = (\d+), (\d+)", 2))
_niel_file = _src_rx(_IB_ / "scripts/92m_a_mech_eur_extract.py", r'AF_PATH = .*?"data/ext_1221/nielsen2018_af/([^"]+)"')
_bbj = re.search(r"\(NBDC (NHA\d+), distributed as (hum0014\.v\d+), (\S+?);\s*([\d,]+) cases and ([\d,]+) controls\)", _SM)
assert _bbj, "Supplementary Methods 23 no longer give the Biobank Japan AF release, file and counts"
_pir_n = re.search(r"Pirruccello et al\. \[S\d+\] \(([\d,]+) participants; (GCST\d+) and (GCST\d+)\)", _SM)
assert _pir_n, "Supplementary Methods no longer give the Pirruccello sample size and accessions"
_pir = dict(re.findall(r'"(LVESV|LVEDV|LVEF)":\s*\("[^"]+", "[^"]+", "(GCST\d+)"', open(_IB_ / "scripts/91a_partB_extract.py", encoding="utf-8").read()))
assert set(_pir) == {"LVESV", "LVEDV", "LVEF"} and (_pir["LVESV"], _pir["LVEDV"]) == _pir_n.groups()[1:], (_pir, _pir_n.groups())
_c, _k = int(_bbj.group(4).replace(",", "")), int(_bbj.group(5).replace(",", ""))
S1_NEW_ROWS = [
    NEALE_ROW,
    ["Atrial fibrillation", "Mediator (pathway models)", "European", "Nielsen et al. AF meta-analysis (includes UK Biobank)",
     f"no accession; Willer lab release (file {_niel_file})", f"{_ncas:,} cases / {_nctl:,} controls ({_ncas + _nctl:,} total)", "hg19", "Nielsen 2018"],
    ["Atrial fibrillation or atrial flutter", "Mediator (pathway models)", "East Asian", "Biobank Japan (Miyazawa)",
     f"no accession; NBDC {_bbj.group(1)}, distributed as {_bbj.group(2)} (file {_bbj.group(3)})", f"{_c:,} cases / {_k:,} controls ({_c + _k:,} total)",
     "hg19", "Miyazawa 2023"],
    ["Left-ventricular end-systolic volume (LVESV)", "Remodelling-gate exposure (pathway models)", "European", "UK Biobank cardiac MRI (Pirruccello)",
     _pir["LVESV"], _pir_n.group(1), "hg19", "Pirruccello 2020"],
    ["Left-ventricular end-diastolic volume (LVEDV)", "Remodelling-gate exposure (pathway models)", "European", "UK Biobank cardiac MRI (Pirruccello)",
     _pir["LVEDV"], _pir_n.group(1), "hg19", "Pirruccello 2020"],
    ["Left-ventricular ejection fraction (LVEF)", "Correlate only (remodelling gate)", "European", "UK Biobank cardiac MRI (Pirruccello)",
     _pir["LVEF"], _pir_n.group(1), "hg19", "Pirruccello 2020"],
]
S1_NOTE_ADD = " Miyazawa 2023, the Biobank Japan AF GWAS, is listed in the Supplementary References."
_hd = [r for r in csv.DictReader(open(_IB_ / "results/mrpresso_headline.csv", encoding="utf-8")) if (r["exposure"], r["outcome"]) == ("HF", "T2D")]
assert len(_hd) == 1, "mrpresso_headline.csv: HF→T2D not found once"
_hd = _hd[0]
S11B_ROW = ["HF", "T2D", "full (additional comparison; not among the 58 Bonferroni-significant edges)", int(_hd["nsnp"]),
            float(_hd["raw_b"]), float(_hd["raw_p"]), float(_hd["corrected_b"]), float(_hd["corrected_p"]), int(_hd["n_outliers"]),
            _hd["global_p"], float(_hd["distortion_p"])]
S11B_NOTE_ADD = (" The last row, HF→T2D (Figure 3c), is an additional comparison from the headline MR-PRESSO run; it lies outside the 58 "
                 "Bonferroni-significant edges and is not counted among them.")
INS = {S1D: (33, S1_NEW_ROWS), "S11b_PRESSO": (61, [S11B_ROW])}
INS_STYLE = {S1D: 32, "S11b_PRESSO": 3}   # a full row of the same kind (S11b row 60 is a global-only row with empty number cells)


def _qmin_sentence(path, col_a, col_b, models):
    rr = list(csv.DictReader(open(path, encoding="utf-8")))
    d = max(abs(float(r[col_a]) - float(r[col_b])) for r in rr)
    flips = sum((float(r[col_a]) > 0) != (float(r[col_b]) > 0) for r in rr)
    assert flips == 0, f"{path}: {flips} sign flips; the sentence would be false"
    return (f" Q-minimisation uses the MVMR 0.4.8 estimator; for {models} it lies within {d:.2g} of a fit with τ ≥ 0 solved "
            f"exactly, with no change of sign.")


_QS3B = _qmin_sentence(_IB_ / "results/v48/qhet_tau_diagnostic_v48.csv", "b_pkg", "b_tau_solved", "these three- and four-exposure models")
assert _QS3B.split(" of a fit")[0].split("within ")[1] in (_IB_ / "figures/FIGURE_LEGENDS.md").read_text(encoding="utf-8"), \
    "the S3b bound differs from the Figure 2f legend's"
_QS23 = _qmin_sentence(_IB_ / "results/v48/mvmr_eas_hf_qhet_diag.csv", "b_pkg", "b_tau_solved", "these models")
# (sheet, cell in the NEW workbook, old substring or None for an append, new text)
EDITS = [
    (S1D, S1_WORD_CELL, S1_WORD_OLD, S1_WORD_NEW),
    (S1D, "A40", None, S1_NOTE_ADD),
    ("S11b_PRESSO", "A63", None, S11B_NOTE_ADD),
    ("S3b_MVMR_robust", "A1", None, _QS3B),
    ("S23_EAS_conditional_HF", "A200", None, _QS23),
    ("S3c_HF_instrument_pool", "A1", "which is CAD's share only when CAD and T2D are the only other exposures",
     "which is CAD's share only when CAD is the only other exposure"),
    ("S15_scale_dictionary", "B7", "Stanzick 2021, log(eGFR) per-SD", "Stanzick 2021, per unit of ln(eGFR)"),
    ("S14_overlap", "E17", None, " The T2D rows of this design use AGEN instruments (Spracklen 2020), whose overlap with TPMI is not excluded."),
    ("S19_crosscohort", "A49", None, " The T2D rows use AGEN instruments (Spracklen 2020), not Biobank Japan, and their overlap with TPMI is not excluded."),
] + [("S10_standardised", f"B{r}", "per-unit (MAGIC)", "per source unit (UK Biobank, GCST90014006; ≈per SD)") for r in range(33, 43)] \
  + [("S10_standardised", f"B{r}", "per-SD (log)", "per ln(eGFR) unit") for r in range(94, 104)]


def insert_rows(ws, at, rows_, style_row):
    """Insert len(rows_) rows at `at`: every cell, merged range and row height at or below `at` moves down; the new rows take the
    style of the row above."""
    n = len(rows_)
    merged = [m for m in list(ws.merged_cells.ranges) if m.min_row >= at]
    for m in merged:
        ws.unmerge_cells(str(m))
    for r_ in range(ws.max_row, at - 1, -1):
        for j in range(1, ws.max_column + 1):
            a_, b_ = ws.cell(r_, j), ws.cell(r_ + n, j)
            b_.value = a_.value; b_._style = copy.copy(a_._style)
            a_.value = None
        ws.row_dimensions[r_ + n].height = ws.row_dimensions[r_].height
        ws.row_dimensions[r_].height = None
    for m in merged:
        ws.merge_cells(start_row=m.min_row + n, start_column=m.min_col, end_row=m.max_row + n, end_column=m.max_col)
    for i, row in enumerate(rows_):
        for j, v in enumerate(row, 1):
            c = ws.cell(at + i, j); c.value = v; c._style = copy.copy(ws.cell(style_row, j)._style)


def apply_edits(wb_):
    for sh_, cell, old, new_ in EDITS:
        c = wb_[sh_][cell]
        assert isinstance(c.value, str), f"{sh_}!{cell} is not text: {c.value!r}"
        if old is None:
            assert new_ not in c.value, f"{sh_}!{cell}: append already present"
            c.value = c.value + new_
        else:
            hits = [x.coordinate for r_ in wb_[sh_].iter_rows() for x in r_ if isinstance(x.value, str) and old in x.value]
            assert cell in hits and c.value.count(old) == 1, f"{sh_}!{cell}: {old!r} not found once (hits {hits[:4]})"
            c.value = c.value.replace(old, new_)
    for sh_, old in (("S10_standardised", "per-unit (MAGIC)"), ("S10_standardised", "per-SD (log)"), (S1D, S1_WORD_OLD)):
        left = [x.coordinate for r_ in wb_[sh_].iter_rows() for x in r_ if isinstance(x.value, str) and old in x.value]
        assert not left, f"{sh_}: {old!r} left at {left}"


CONTENTS_A1 = f"{TITLE_A} — Supplementary Tables"
PROPS = {"subject": CONTENTS_A1, "title": "Supplementary Tables"}


def arg(flag, default=None):
    a = sys.argv
    return a[a.index(flag) + 1] if flag in a else default


def rows(f):
    return list(csv.DictReader(open(M / f, encoding="utf-8")))


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------ identity check (callable on any planted copy)
def _fp(ws):
    cells = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value is None and not c.has_style:
                continue
            f = c.font
            cells[c.coordinate] = (c.value, c.number_format, bool(f.b), bool(f.i), f.sz)
    return (cells, sorted(str(r) for r in ws.merged_cells.ranges),
            {k: v.width for k, v in ws.column_dimensions.items()},
            {k: v.height for k, v in ws.row_dimensions.items() if v.height is not None})


# Round 2 (audit S6 / mi9, 2026-12-23): internal deviation codes (H1, H6, H11 of mech1221_DEVIATIONS.txt) are kept out of the
# reader-facing S24-S26 labels. Exact substrings, applied in order; any H-code left over refuses the build.
H_RELABEL = ((" (DEVIATIONS H1)", ""), (" (H1)", ""), (" (H11)", ""), ("(departure from H6 position key)", "(departure from the planned position key)"),
             # P3b 2026-12-23: two more internal labels in S26 read from S_supp_checks.csv
             ("not in the prespec", "not in the prespecified plan"), (" (about 64%, F18)", " (about 64%)"),
             # round 4: workflow wording in S24/S26 labels, rewritten in reader terms
             ("6-exposure pre-fallback matrix (SBP dropped from the model, B1): NOT a pathway estimate, no known-answer anchor",
              "six-exposure model fitted before SBP was removed for too few own instruments: a diagnostic, not a pathway estimate"),
             (" (Spracklen 2020 meta-analysis; BBJ listed among its biobanks per a summary of the paper's Methods, not confirmed verbatim)",
              " (the Spracklen 2020 meta-analysis may include BBJ participants)"),
             ("NOT b_m (the MVMR coefficient)", "not the multivariable coefficient that enters the share"),
             ("(n > 130; shipped tiering)", "(n > 130; tiering of the earlier release)"),
             ("primary, shipped total T", "primary, all-instrument total T"), ("primary, shipped European T", "primary, three-exposure-model T"))
READER_TERMS = r"\bH\d+\b|\bF\d+\b|\bprespec\b|\bDEVIATIONS\b|shipped|pre-fallback|known-answer|not confirmed verbatim|\bNOT b_m\b|\bB\d\b"


def reader_label(v):
    for a, b in H_RELABEL:
        v = v.replace(a, b)
    assert not re.search(READER_TERMS, v), f"internal code left in a reader-facing label: {v[:120]!r}"
    return v


def identity_check(ref_path, new_path):
    """AssertionError naming sheet!cell (or the property) on the first difference outside the permitted appends."""
    ref, new = openpyxl.load_workbook(ref_path), openpyxl.load_workbook(new_path)
    rs = ref.sheetnames
    assert len(rs) == N_RELEASED_DATA + 1 and rs[0] == "Contents" and rs[-1] == "S23_EAS_conditional_HF", f"reference is not the released workbook: {rs}"
    assert new.sheetnames[:len(rs)] == rs, f"sheet order changed: {new.sheetnames[:len(rs)]}"
    assert new.sheetnames[len(rs):] == [n for n, _ in NEW], f"appended sheets are {new.sheetnames[len(rs):]}"
    for name in rs[1:]:
        a, b = _fp(ref[name]), _fp(new[name])
        if name in INS:   # allowed deltas (i), (iv), (v): the reference shifted by the inserted rows, then the new rows themselves
            at, rows_ = INS[name]; n = len(rows_)
            sh = lambda k: re.sub(r"\d+", lambda m: str(int(m.group()) + (n if int(m.group()) >= at else 0)), k)
            a = ({sh(k): v for k, v in a[0].items()}, sorted(sh(r) for r in a[1]), a[2], {(k + n if k >= at else k): v for k, v in a[3].items()})
            for i, row in enumerate(rows_):
                got = [new[name].cell(at + i, j).value for j in range(1, len(row) + 1)]
                assert got == row, f"{name}: row {at + i} is not the specified row: {got}"
            inn = lambda k: at <= int(re.sub(r"[A-Z]+", "", k)) < at + n
            b = ({k: v for k, v in b[0].items() if not inn(k)}, b[1], b[2], {k: v for k, v in b[3].items() if not at <= k < at + n})
            assert new[name].max_row == ref[name].max_row + n, f"{name}: not exactly {n} rows added"
        for sh_, cell, old, new_ in EDITS:   # allowed deltas (iii) and (vi): exactly this cell, exactly this wording
            if sh_ != name:
                continue
            va, vb = a[0][cell], b[0][cell]
            want = va[0] + new_ if old is None else va[0].replace(old, new_)
            assert isinstance(va[0], str) and (old is None or va[0].count(old) == 1), f"{name}!{cell}: reference cell is not the specified one"
            assert vb == (want,) + va[1:], f"{name}!{cell} is not the specified delta: {vb[0][:80]!r}"
            b[0][cell] = va
        for k in sorted(set(a[0]) | set(b[0])):
            assert a[0].get(k) == b[0].get(k), f"{name}!{k} changed: {a[0].get(k)!r} -> {b[0].get(k)!r}"
        assert a[1] == b[1], f"{name}: merged ranges changed"
        assert a[2] == b[2], f"{name}: column widths changed"
        assert a[3] == b[3], f"{name}: row heights changed"
    ta, tb = _fp(ref["Contents"]), _fp(new["Contents"])
    for k, v in ta[0].items():
        if k == "A1":   # allowed delta (ii)
            assert tb[0][k][0] == CONTENTS_A1 and tb[0][k][1:] == v[1:], f"Contents!A1 is {tb[0][k][0]!r}"
            continue
        assert tb[0].get(k) == v, f"Contents!{k} changed: {v!r} -> {tb[0].get(k)!r}"
    extra = {k for k in tb[0] if k not in ta[0]}
    assert all(int(re.sub(r"[A-Z]+", "", k)) in (34, 35, 36) and k[0] in "ABC" for k in extra), f"Contents: unexpected new cells {sorted(extra)}"
    assert [new["Contents"].cell(r, 1).value for r in (34, 35, 36)] == [i for _, i in NEW], "Contents rows 34-36 do not index S24-S26"
    for p in ("creator", "lastModifiedBy"):
        assert getattr(new.properties, p) == getattr(ref.properties, p), f"property {p} changed"
    for p, v in PROPS.items():   # allowed delta (ii)
        assert getattr(new.properties, p) == v and "Additional file" not in v, f"property {p} is {getattr(new.properties, p)!r}"
    assert new.properties.creator == new.properties.lastModifiedBy == AUTHOR
    want = re.sub(r"S1–S23 \(31 worksheets\)", f"S1–S26 ({N_RELEASED_DATA + 3} worksheets)", ref.properties.description)
    assert want != ref.properties.description and new.properties.description == want, "description range not updated as specified"
    with zipfile.ZipFile(new_path) as z:
        assert not re.search(r"<(Application|AppVersion|Template)\b", z.read("docProps/app.xml").decode("utf-8")), "app.xml names an application"
    for name, _ in NEW:   # S9: no path of any kind in a reader-facing cell of the new sheets
        for row in new[name].iter_rows(values_only=True):
            for v in row:
                assert not (isinstance(v, str) and re.search(r"[A-Za-z]:[\\/]|/Users/|\\\\|\bdata/|\.tsv\b|\.csv\b", v)), f"{name}: path in cell {v[:60]!r}"
    return True


if "--check-only" in sys.argv:
    identity_check(arg("--ref", RELEASED), arg("--check-only"))
    print("identity_check PASS:", arg("--check-only"))
    sys.exit(0)

SRC, REF = Path(arg("--in", RELEASED)), Path(arg("--ref", RELEASED))
OUT = Path(arg("--out", IB / "manuscript/Supplementary_Tables_mech.xlsx"))
assert OUT.resolve() != RELEASED.resolve(), "refusing to overwrite the released workbook"
if ZIP.exists() and REF.resolve() == RELEASED.resolve():
    with zipfile.ZipFile(ZIP) as z:
        mem = [n for n in z.namelist() if n.endswith("04_supplementary/Supplementary_Tables.xlsx")]
        assert len(mem) == 1 and hashlib.md5(z.read(mem[0])).hexdigest() == md5(RELEASED), "released workbook differs from the v4.11 zip copy: STOP"

# ------------------------------------------------------------------ data, with the design rules asserted
f = float
eas = rows("A_EAS_shares_sanderson.csv")
eur = rows("A_EUR_shares.csv")
geas = rows("A_EAS_gates_sanderson.csv")
geur = rows("A_EUR_gates.csv")
Q = rows("QMIN_refit.csv")
B = rows("B_gate.csv")
S = rows("S_supp_checks.csv")
J = "JOINT (1 - d/T)"
assert {r["mediator"] for r in eas} >= {"CAD", "T2D", "eGFR", "AF", J}
for q in Q:  # M2: every printed sign agreement equals sign_agrees_ivw, and that equals the sign comparison
    agree = (f(q["b_ivw"]) > 0) == (f(q["b_qmin_converged"]) > 0)
    assert str(agree) == q["sign_agrees_ivw"], q
assert all(q["sign_agrees_ivw"] == "True" for q in Q), "a converged Q-min sign disagrees with IVW: the Results sentence is false"
d2 = re.search(r"D2 The joint share \(([\d.]+)%.*?is labelled INCONCLUSIVE", DEV)
ej = [r for r in eas if r["variant"] == "primary" and r["mediator"] == J][0]
assert d2 and f"{f(ej['share_pct']):.1f}" == d2.group(1), "DEVIATIONS D2 no longer describes the East Asian joint share"
I3 = re.search(r"I3 Disclosure \(moderate\): (\d+) complete-case.*?moves the shares by up to ([\d.]+) points \((.*?)\)\.", DEV, flags=re.S)
qlen = {(q["ancestry"], q["variant"]): q["L"] for q in Q}

assert {r["variant"] for r in eas} == {"primary", "AF Steiger-filtered", [v for v in {r["variant"] for r in eas} if v.startswith("primary, shipped")][0]}
assert re.search(r"19 of 19 have r2\(AF\) > r2\(HF\)", DEV), "C2 no longer says Steiger removed no East Asian AF instrument"
# MJ1/MJ2 (fix round): every count comes from its own source row, never a fallback; F of each variant's OWN model is printed
# beside the gate F that sets the label, and the two are asserted against the gate files.
gE = {(g["model"], g["exposure"]): g for g in geur}
gA = {g["exposure"]: g for g in geas}
L_EAS = qlen[("EAS", "primary")]
assert L_EAS == re.search(r"Final model HF ~ BMI \+ CAD \+ T2D \+ eGFR \+ AF, (\d+) SNPs", " ".join(DEV.split())).group(1)


def eur_base(v):
    """-> (gate model whose variant set this is, L column of that gate row) for an A_EUR_shares variant."""
    b = "primary" if v.startswith("primary, shipped") else v
    for suf, col in (("_noUKB", "L_noUKB"), ("_FinnGen", "L_FinnGen")):
        if b.endswith(suf):
            return b[: -len(suf)], col
    return b, "L"


Lvar = {}
for r in eur:
    if r["L"]:
        Lvar.setdefault(r["variant"], set()).add(r["L"])
for v, s in Lvar.items():
    assert len(s) == 1, (v, s)
    base, col = eur_base(v)
    assert s == {gE[(base, "BMI")][col]}, f"S24: {v} L {s} differs from A_EUR_gates {base} {col}"
assert set(Lvar) == {r["variant"] for r in eur}, "a European variant has no row carrying L"
OWN_GATE = {"primary", "neale", "r2_0.001"}           # variants with their own computed gate


def _ff(x):
    return None if x in ("", None, "NA") else float(x)


def ir1_fails(r, F):
    """The interpretation criteria of the Methods, re-derived from the row: conditional F of at least 10, and the 95% CIs of a and b
    excluding zero. Returns the failed criteria in words."""
    out = []
    if F is None or F < 10:
        out.append("conditional F below 10")
    if _ff(r["a_lo"]) <= 0 <= _ff(r["a_hi"]):
        out.append(f"BMI→{r['mediator']} interval includes zero")
    if _ff(r["b_lo"]) <= 0 <= _ff(r["b_hi"]):
        out.append(f"conditional {r['mediator']}→HF interval includes zero")
    return out


def ir1_labels(anc, r, lab):
    """IR1 (2026-12-24; author decision C18, review items A7/P6/P12): 'Original criterion' applies the rule as first specified (East
    Asian: the software formula Q/L; European: the gate's Sanderson F, the only one computed); 'Interpretation' applies the adopted
    rule and names every failed criterion instead of 'not estimable'. The file's label must agree with the re-derivation."""
    if not (lab == "interpretable" or lab.startswith("not estimable")):
        return lab, None
    Fi = _ff(r["F_min_sanderson"]); Fo = _ff(r["F_min"]) if anc == "East Asian" else Fi
    fo, fi = ir1_fails(r, Fo), ir1_fails(r, Fi)
    assert (not fi) == (lab == "interpretable"), (anc, r["variant"], r["mediator"], lab, fi)
    sw = " (software formula Q/L)" if anc == "East Asian" else ""
    orig = "met" if not fo else "not met: " + "; ".join(x + (sw if x.startswith("conditional F") else "") for x in fo)
    if not fi:
        interp = "interpretable" if not fo else (f"interpretable, borderline: F {Fi:.2f} under the corrected Sanderson formula, "
                                                 f"{Fo:.3f} under the software formula")
    elif anc == "European":
        interp = "descriptive (" + "; ".join("did not meet the instrument-strength rule" if x.startswith("conditional F") else x for x in fi) + ")"
    else:
        interp = "did not meet the interpretation criteria (" + "; ".join(fi) + ")"
    return orig, interp
share_rows = []
for anc, src in (("East Asian", eas), ("European", eur)):
    for r in src:
        lab = r["label_sanderson"] if anc == "East Asian" else r["label"]
        rep = lab
        lab, _rep = ir1_labels(anc, r, lab)   # IR1 C18/A7: both criteria named, the failed criterion stated
        if _rep:
            rep = _rep
        if anc == "East Asian" and r["mediator"] == J and r["variant"] == "primary":
            rep = (f"inconclusive (it compares d over the model's {L_EAS} variants with T over BMI's "
                   f"{gA['BMI']['n_own']} own instruments)")
        med = r["mediator"]
        if anc == "East Asian":
            L = L_EAS
            Fown = gA[med]["F_min_sanderson"] if med in gA else None
            if med in gA:  # every East Asian variant uses the primary 224-row model: its share-file F IS that gate's F
                assert abs(f(r["F_min_sanderson"]) - f(gA[med]["F_min_sanderson"])) < 1e-9 and abs(f(r["F_min"]) - f(gA[med]["F_min_pkg"])) < 1e-9, (r["variant"], med)
        else:
            L = Lvar[r["variant"]].copy().pop()
            base, _ = eur_base(r["variant"])
            Fown = gE[(r["variant"], med)]["F_min_sanderson"] if r["variant"] in OWN_GATE and (r["variant"], med) in gE else None
            if (base, med) in gE and r["F_min_sanderson"]:
                gate = "primary" if r["variant"] == "r2_0.001" else base
                assert abs(f(r["F_min_sanderson"]) - f(gE[(gate, med)]["F_min_sanderson"])) < 1e-9, \
                    f"S24: {r['variant']} {med} share-file F is not the {gate} gate's F"
        share_rows.append({
            "anc": anc, "variant": r["variant"], "med": "joint (1 − d/T)" if med == J else med, "L": L,
            "T": r["T"], "a": r["a"] or None, "a_lo": r["a_lo"] or None, "a_hi": r["a_hi"] or None,
            "b": r["b"] or None, "b_lo": r["b_lo"] or None, "b_hi": r["b_hi"] or None,
            "share": r["share_pct"], "env_lo": r["share_lo_env"], "env_hi": r["share_hi_env"],
            "z_lo": r["share_lo_zero"], "z_hi": r["share_hi_zero"],
            "F_s": r["F_min_sanderson"] or None, "F_own": Fown, "F_p": (r["F_min"] or None) if anc == "East Asian" else None,
            "lab": lab, "rep": rep})
OPT = {"gencov0": "gencov 0", "est": "estimated", "cs_minus": "ρ− (−1/(K − 1) + 0.01)", "cs_plus": "ρ +0.3"}
gate_rows = []
for g in geas:
    opt = [lab for k, lab in OPT.items() if abs(f(g[f"F_{k}_sanderson"]) - f(g["F_min_sanderson"])) < 1e-12]
    assert len(opt) == 1, (g["exposure"], opt)
    gate_rows.append({"anc": "East Asian", "model": "primary", **{k: g[k] for k in ("exposure", "n_own", "F_min_pkg", "F_min_sanderson")}, "L": L_EAS, "opt": opt[0]})
gate_rows += [{"anc": "European", "model": g["model"], **{k: g[k] for k in ("exposure", "n_own", "F_min_pkg", "F_min_sanderson")},
               "L": g["L"], "opt": g["F_min_option"]} for g in geur]
r2own = {e: gE[("r2_0.001", e)]["n_own"] for e in ("AF", "CAD")}
assert int(r2own["AF"]) < 15 and int(r2own["CAD"]) < 15 and re.search(r"I5 The r2 0\.001 sensitivity fails G1 \(AF own (\d+), CAD own (\d+)\)", DEV).groups() == (r2own["AF"], r2own["CAD"])
qrows = [{"anc": {"EAS": "East Asian", "EUR": "European"}[q["ancestry"]], **q, "agree": "yes" if q["sign_agrees_ivw"] == "True" else "no"} for q in Q]

# S25: every row of B_gate.csv; assert the Results claim "below 10 under every clumping and processing choice"
for b in B:
    if b["trait"] in ("LVESV", "LVEDV"):
        Fs = [f(b[k]) for k in b if k.startswith("F_") and k.endswith(("_pkg", "_sanderson")) and not k.startswith(("F_BMI", "F_CAD")) and b[k]]
        Fs.append(f(b["gw_F_min_sanderson"]))
        assert max(Fs) < 10, ("S25", b["trait"], b["clump_rule"], max(Fs))

# S26: reported columns only (M3)
assert not any("both near zero" in r["agreement_vs_IVW"] for r in S), "a reverted L4 label is back"
r26 = []
for arm in dict.fromkeys(r["arm_id"] for r in S):
    A = [r for r in S if r["arm_id"] == arm]
    for r in A:
        if r["method"].startswith("MR-PRESSO"):
            continue  # run-1 method rows are never printed (L2, L3)
        r26.append({"arm": arm, "pop": r["population"], "type": r["arm_type"], "x": r["exposure"], "y": r["outcome"],
                    "n": r["n_variants"], "m": r["method"], "beta": r["beta"], "se": r["se"], "lo": r["lo"], "hi": r["hi"], "p": r["p"],
                    "agr": r["agreement_vs_IVW"] or ("reference" if r["method"].startswith("IVW") else ""),
                    "eip": r["egger_intercept_p"] or None, "wm": (f"seed {r['wm_seed']}, {r['wm_nboot']} bootstraps" if r["wm_seed"] else ""),
                    "units": r["units"], "ovl": r["sample_overlap"], "label": r["label"]})
    pc = [r for r in A if r["method"].startswith("MR-PRESSO outlier")]
    if pc:
        r = pc[0]
        stable = r["presso10k_stability"] == "stable"
        rep = r["presso_outlier_test_report"]
        assert stable == ("stable" in rep and "unstable" not in rep), (arm, rep)
        r26.append({"arm": arm, "pop": r["population"], "type": r["arm_type"], "x": r["exposure"], "y": r["outcome"],
                    "n": r["n_variants"], "m": "MR-PRESSO outlier-corrected (10,000 draws, seed 42)",
                    "beta": r["presso10k_corrected_b"] if stable else ("Monte-Carlo unstable" if rep.endswith("Monte-Carlo unstable") else rep),
                    "se": r["presso10k_corrected_se"] if stable else None, "lo": None, "hi": None,
                    "p": r["presso10k_corrected_p"] if stable else None,
                    "agr": (r["presso10k_corrected_agreement_vs_IVW"] if stable else ""),
                    "eip": None, "wm": (f"global P {r['presso10k_global_p_str']}; {r['presso10k_n_outliers']} outlier(s)" if stable else ""),
                    "units": r["units"], "ovl": r["sample_overlap"], "label": r["label"]})
assert sum(1 for r in r26 if r["m"].startswith("MR-PRESSO") and r["beta"] == "Monte-Carlo unstable") == 1

# ------------------------------------------------------------------ writing, in the released S23 style
wb = openpyxl.load_workbook(SRC)
s23 = wb["S23_EAS_conditional_HF"]
CAP, HDR, DAT = s23["A1"], s23["A2"], s23["A3"]
NOTE = s23.cell([r for r in s23.merged_cells.ranges if r.min_row > 3][-1].min_row, 1)
sty = lambda src, dst: [setattr(dst, a, copy.copy(getattr(src, a))) for a in ("font", "fill", "border", "alignment")]
FMT = {"b": "0.0000", "pct": "0.0", "F": "0.00", "F3": "0.000", "p": "0.00E+00", "int": "0", "s": None}


def num(v):
    if v in (None, ""):
        return None
    try:
        return int(v) if re.fullmatch(r"-?\d+", str(v)) else float(v)
    except ValueError:
        return v


def table(ws, r0, title, cols, data, ncol):
    ws.merge_cells(start_row=r0, start_column=1, end_row=r0, end_column=ncol)
    c = ws.cell(r0, 1, title); sty(CAP, c)
    ws.row_dimensions[r0].height = max(30.0, 15.75 * (len(title) // 150 + 1))
    for j, (_, h, _) in enumerate(cols, 1):
        sty(HDR, ws.cell(r0 + 1, j, h))
    ws.row_dimensions[r0 + 1].height = 14.25 * max(2, max(len(h) for _, h, _ in cols) // 12 + 1)
    for i, d in enumerate(data, r0 + 2):
        for j, (k, _, kind) in enumerate(cols, 1):
            v = num(d.get(k)) if kind != "s" else d.get(k)
            if isinstance(v, str):
                v = re.sub(r"(?<=[A-Za-z0-9])->(?=[A-Za-z0-9])", "→", v)
                v = reader_label(v)
            c = ws.cell(i, j, v); sty(DAT, c)
            if isinstance(v, (int, float)) and FMT[kind]:
                c.number_format = FMT[kind] if not isinstance(v, int) or kind == "int" else "0"
                c.alignment = Alignment(horizontal="right", vertical="top")
            else:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    return r0 + 2 + len(data)


def note(ws, r, text, ncol):
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
    c = ws.cell(r, 1, text); sty(NOTE, c)
    ws.row_dimensions[r].height = 12.0 * (len(text) // (ncol * 15) + 2)


def finish(ws, ncol):
    for j in range(1, ncol + 1):
        ws.column_dimensions[get_column_letter(j)].width = 13.5
    ws.column_dimensions["A"].width = 16
    ws.freeze_panes = "A3"


# S24
ws = wb.create_sheet(NEW[0][0])
C24 = [("anc", "Ancestry", "s"), ("variant", "Model variant", "s"), ("med", "Mediator", "s"), ("L", "Variants (L)", "int"),
       ("T", "T: BMI→HF total (log-odds per SD)", "b"), ("a", "a: BMI→mediator", "b"), ("a_lo", "a, 95% CI low (normal, floored SE)", "b"),
       ("a_hi", "a, 95% CI high (normal, floored SE)", "b"), ("b", "b: mediator→HF, conditional", "b"),
       ("b_lo", "b, 95% CI low (normal, floored SE)", "b"), ("b_hi", "b, 95% CI high (normal, floored SE)", "b"),
       ("share", "Share (%)", "pct"), ("env_lo", "Share, envelope low (%; primary interval)", "pct"),
       ("env_hi", "Share, envelope high (%; primary interval)", "pct"), ("z_lo", "Share, zero-correlation Monte-Carlo low (%)", "pct"),
       ("z_hi", "Share, zero-correlation Monte-Carlo high (%)", "pct"),
       ("F_s", "Conditional F of the gate that sets the label (primary model's gate for the noUKB, FinnGen, all-instrument-T and r2_0.001 variants), Sanderson Q/(L−K+1), minimum over the covariance set", "F"),
       ("F_own", "Conditional F of this variant's own model, Sanderson, minimum (only where that model's gate was computed)", "F"),
       ("F_p", "Conditional F, package Q/L, minimum over the covariance set (East Asian only; 3 decimals)", "F3"),
       ("lab", "Original criterion", "s"), ("rep", "Interpretation", "s")]
n24 = len(C24)
r = table(ws, 1, "Table S24 | Pathway shares of BMI's total association with heart failure: every model variant and mediator, East Asian and European pathway models, with conditional instrument strength and the converged Q-minimisation sign check", C24, share_rows, n24)
CG = [("anc", "Ancestry", "s"), ("model", "Model", "s"), ("exposure", "Exposure", "s"), ("n_own", "Own instruments", "int"), ("L", "Variants (L)", "int"),
      ("F_min_pkg", "Conditional F, package Q/L, minimum (3 decimals)", "F3"), ("F_min_sanderson", "Conditional F, Sanderson Q/(L−K+1), minimum", "F"),
      ("opt", "Covariance option at the minimum", "s")]
r = table(ws, r + 1, "Conditional F by exposure (minimum over the covariance set; the gate uses the Sanderson value)", CG, gate_rows, n24)
# IR1b M1: the sweep's size and valid-pattern count are READ from the grid code that the share scripts import (65_mediation_...)
import importlib.util as _ilu
_s65 = _ilu.spec_from_file_location("m65", str(IB / "scripts" / "65_mediation_covariance_sensitivity.py"))
_M65 = _ilu.module_from_spec(_s65); _s65.loader.exec_module(_M65)
_NG = len(_M65.RHOS) ** 2 * len(_M65.RHO_AT); _NV = _M65.N_VALID
assert 0 < _NV < _NG, (_NV, _NG)
# IR1b m7: a key for every covariance code printed in S24 (asserted complete below)
COVKEY = {"est": "est, the sampling correlation between exposures estimated from null variants (East Asian)",
          "est_mle_t1": "est_mle_t1, the same correlation estimated by maximum likelihood with the truncation correction (European)",
          "cs0": "cs0 and rho_0, zero correlation", "rho_0": None,
          "ρ +0.3": "ρ +0.3, a common correlation of +0.3",
          "rho_minus": "rho_minus and ρ− (−1/(K − 1) + 0.01), the most negative common correlation that keeps the matrix valid, −1/(K − 1) + 0.01",
          "ρ− (−1/(K − 1) + 0.01)": None}
CQ = [("anc", "Ancestry", "s"), ("variant", "Model variant", "s"), ("cov", "Covariance", "s"), ("exposure", "Exposure", "s"),
      ("b_ivw", "Multivariable IVW", "b"), ("b_qmin_converged", "Q-minimisation, converged refit", "b"), ("agree", "Same sign as IVW", "s")]
r = table(ws, r + 1, "Q-minimisation estimates refitted to convergence (sign check only; the package values are not reported)", CQ, qrows, n24)
note(ws, r + 1, (
    "A share is a·b/T for a mediator and 1 − d/T for the joint share, in per cent, where T is the univariable BMI→HF estimate over BMI's own "
    "instruments in the model's variant set, a the BMI→mediator estimate over the same variants and b the mediator's multivariable coefficient. "
    "Three interval types appear: the share envelope (the range of the 95% Monte-Carlo intervals over the zero-correlation interval and the "
    f"{_NV} valid patterns of the {_NG}-point correlation sweep, the other {_NG - _NV} not being positive definite; 200,000 draws, seed 12345), which is the reported interval; the zero-correlation Monte-Carlo interval; and "
    "normal 95% CIs for a and b with standard errors floored at φ = max(1, residual variance). Conditional F is printed by the Sanderson "
    "formula Q/(L − K + 1) (Sanderson et al. 2021), which every pathway gate uses, and, for the East Asian models, by the software formula Q/L "
    "that the specification first named; European software-formula values are in the conditional F block. Labels follow the result files, with internal codes replaced by plain descriptions; model-variant names (for example "
    "r2_0.001) are printed as in the deposited files. The East Asian joint share is reported as inconclusive (it compares d over the model's variants with T over "
    "BMI's own instruments); the file's own joint-row label flags that the mediator shares' sum differs from the joint share by more than 10 points. "
    "Variants: 'primary, all-instrument total T' uses BMI's total association over all Biobank Japan BMI instruments; noUKB and FinnGen use HERMES 2020 "
    "without UK Biobank and FinnGen R12 heart failure; neale uses unadjusted UK Biobank SBP; r2_0.001 is the clumping sensitivity at r² 0.001, which fails the "
    f"instrument-count rule (AF {r2own['AF']} and CAD {r2own['CAD']} own instruments, fewer than 15) and is descriptive only; its share labels and the "
    "gate-F column come from the primary model's gate, and its own conditional F is in the next column and in the conditional F block. "
    f"Restoring the {I3.group(1)} European variants whose eGFR effect was printed as zero moves the shares by up to {I3.group(2)} points "
    f"({I3.group(3)}); these values are from the logged protocol deviation (Supplementary Methods 23), not from a result file. "
    "Q-minimisation values are the converged refit; the package's own values for the European primary model were not converged and are not printed. "
    "Covariance codes: " + "; ".join(v for v in COVKEY.values() if v) + ". "
    "European eGFR is ln(eGFR) and East Asian eGFR is per SD of a rank-inverse-normal-transformed trait, so their coefficients are not compared."), n24)
_cv, _col = set(), None   # IR1b m7: every covariance code printed in S24 has a key entry
for _row in ws.iter_rows(min_row=1, max_row=ws.max_row, values_only=True):
    _v = list(_row)
    if "Covariance option at the minimum" in _v or "Covariance" in _v:
        _col = _v.index("Covariance option at the minimum" if "Covariance option at the minimum" in _v else "Covariance"); continue
    if _col is not None and _v[_col] not in (None, ""):
        _cv.add(_v[_col])
assert len(_cv) >= 5 and _cv <= set(COVKEY), ("covariance codes without a key", _cv - set(COVKEY))
finish(ws, n24)

# S25
ws = wb.create_sheet(NEW[1][0])
k25 = list(B[0].keys())
disp = {"trait": "Trait", "role": "Role", "clump_rule": "Clump rule", "joint_r2": "Joint clump r²", "decisive": "Decisive for the gate",
        "own_T": "Own trait instruments", "own_BMI": "Own BMI instruments", "own_CAD": "Own CAD instruments", "L": "Variants (L)", "K": "Exposures (K)",
        "F_min_pkg": "Conditional F, package Q/L, minimum", "F_min_sanderson": "Conditional F, Sanderson Q/(L−K+1), minimum",
        "F_min_option": "Covariance option at the minimum", "pass_own_ge10": "≥ 10 own instruments", "pass_Fmin_ge10": "Conditional F ≥ 10",
        "gate": "Gate", "F_BMI_min_sanderson": "BMI conditional F (Sanderson), minimum", "F_CAD_min_sanderson": "CAD conditional F (Sanderson), minimum",
        "weak_own_list": "Weak own instruments, trait list ((β/SE)² < 29.72)", "own_list_n": "Trait own list", "weak_own_final": "Weak own instruments in the final rows",
        "own_T_excl_weak": "Own trait instruments excluding weak", "gw_n_removed": "Gene-window rows removed", "gw_L": "Variants after gene-window removal",
        "gw_own_T": "Own trait instruments after gene-window removal", "gw_F_min_sanderson": "Conditional F (Sanderson) after gene-window removal, minimum"}
cov = lambda k: k.replace("F_", "Conditional F, ").replace("gencov0", "gencov 0").replace("est_mle_t1", "estimated (mle_t1)").replace(
    "est_rangecorr_infl", "estimated (rangecorr_infl)").replace("rho_m0.3", "ρ −0.3").replace("rho_0", "ρ 0").replace("rho_p0.3", "ρ +0.3").replace(
    "_pkg", ", package Q/L").replace("_sanderson", ", Sanderson Q/(L−K+1)")
C25 = [(k, disp.get(k) or cov(k), "F" if k.startswith(("F_", "gw_F")) else ("int" if k in ("own_T", "own_BMI", "own_CAD", "L", "K", "weak_own_list", "own_list_n", "weak_own_final", "own_T_excl_weak", "gw_n_removed", "gw_L", "gw_own_T") else ("b" if k == "joint_r2" else "s"))) for k in k25]
r = table(ws, 1, "Table S25 | Left-ventricular remodelling gate: conditional instrument strength of end-systolic (LVESV) and end-diastolic (LVEDV) volume, with ejection fraction (LVEF) as a correlate, in models with BMI and CAD, under every clumping rule and covariance option", C25, B, len(C25))
note(ws, r + 1, (
    "Instruments for the volumes are from UK Biobank cardiac magnetic resonance (Pirruccello et al. 2020), BMI and CAD as in the primary European model. "
    "The gate, assessed before any heart-failure estimate was read, required at least 10 own trait instruments and a conditional F of at least 10, "
    "as the minimum over the covariance set under the primary joint clump (r² 0.01); r² 0.001 is a sensitivity and is never decisive. Conditional F "
    "is printed by the Sanderson formula Q/(L − K + 1) and by the software formula Q/L. LVEF is a correlate only and has no gate decision. Because "
    "both volumes failed, neither was fitted against heart failure. The gene-window columns remove own-trait rows within 500 kb of the eight "
    "cardiomyopathy genes (Supplementary Methods 25) without re-clumping and are descriptive."), len(C25))
finish(ws, len(C25))

# S26
ws = wb.create_sheet(NEW[2][0])
C26 = [("arm", "Arm", "s"), ("pop", "Ancestry", "s"), ("type", "Path", "s"), ("x", "Exposure", "s"), ("y", "Outcome", "s"), ("n", "Instruments", "int"),
       ("m", "Method", "s"), ("beta", "Estimate", "b"), ("se", "SE", "b"), ("lo", "95% CI low", "b"), ("hi", "95% CI high", "b"), ("p", "P", "p"),
       ("agr", "Agreement with IVW (prespecified rule)", "s"), ("eip", "MR-Egger intercept P", "p"), ("wm", "Resampling settings / MR-PRESSO global test", "s"),
       ("units", "Units", "s"), ("ovl", "Sample overlap", "s"), ("label", "Label", "s")]
r = table(ws, 1, "Table S26 | Robustness of each path of each pathway route: IVW, weighted-median, MR-Egger and MR-PRESSO estimates, the bidirectional BMI–AF and BMI–SBP analyses and the post hoc HF→AF analysis", C26, r26, len(C26))
note(ws, r + 1, (
    "IVW uses multiplicative random effects with φ floored at 1. Weighted-median intervals rest on 1,000 bootstraps under seed 12345. MR-PRESSO "
    "was run with 10,000 draws under seed 42 (outlier and distortion tests only with at most 130 instruments and a global P below 0.05); a "
    "corrected estimate is printed only where the 10,000-draw outlier set equals the stable set from 100,000 draws, otherwise 'Monte-Carlo unstable'. "
    "Superseded MR-PRESSO runs at 1,000 draws and the first exploratory run are not reported. Agreement labels follow the prespecified rule. "
    "The HF→AF analysis was not prespecified and is not evidence that heart failure causes AF (Supplementary Results 12)."), len(C26))
finish(ws, len(C26))

# Contents rows 34-36, description, save, app.xml
toc = wb["Contents"]
src_name = {"S24": "A_EAS_shares_sanderson.csv / A_EAS_gates_sanderson.csv / A_EUR_shares.csv / A_EUR_gates.csv / QMIN_refit.csv",
            "S25": "B_gate.csv", "S26": "S_supp_checks.csv"}
ttl = {"S24": "Pathway shares of BMI's association with heart failure (East Asian and European), with conditional F and the Q-minimisation sign check",
       "S25": "Left-ventricular remodelling gate (LVESV, LVEDV; LVEF as correlate)",
       "S26": "Robustness checks for each pathway path, bidirectional BMI–AF and BMI–SBP, post hoc HF→AF"}
assert toc.max_row == 33
for i, (_, lab) in enumerate(NEW, 34):
    for j, v in enumerate((lab, ttl[lab], src_name[lab]), 1):
        c = toc.cell(i, j, v); sty(toc.cell(33, j), c)
# S9: Contents column C carries bare file names, as the released rows do; the new sheets' cells carry none (asserted in identity_check).
# P3a allowed deltas (audit M9), asserted by identity_check below
s1 = wb[S1D]
assert s1.max_row == 34 and all(s1.cell(33, j).value is None for j in range(1, 9)) and str(s1["A34"].value).startswith("TPMI and KoGES")
assert {str(r) for r in s1.merged_cells.ranges} == {"A1:H1", "A34:H34"}
_s11b = wb["S11b_PRESSO"]
assert _s11b.max_row == 62 and all(_s11b.cell(61, j).value is None for j in range(1, 12)) and str(_s11b["A62"].value).startswith("Tier column")
for _sh, (_at, _rows) in INS.items():   # allowed deltas (i), (iv), (v)
    insert_rows(wb[_sh], _at, _rows, INS_STYLE[_sh])
assert str(s1["A40"].value).startswith("TPMI and KoGES") and str(_s11b["A63"].value).startswith("Tier column")
apply_edits(wb)   # allowed deltas (iii), (vi)
toc["A1"].value = CONTENTS_A1
for p_, v_ in PROPS.items():
    setattr(wb.properties, p_, v_)
desc = wb.properties.description
wb.properties.description = re.sub(r"S1–S23 \(31 worksheets\)", f"S1–S26 ({N_RELEASED_DATA + 3} worksheets)", desc)
assert wb.properties.creator == wb.properties.lastModifiedBy == AUTHOR
OUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUT)
_APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop><LinksUpToDate>false</LinksUpToDate>'
        '<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged></Properties>')
fd, tmp = tempfile.mkstemp(suffix=".xlsx"); os.close(fd)
with zipfile.ZipFile(OUT) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for it in zin.infolist():
        zout.writestr(it, _APP.encode("utf-8") if it.filename == "docProps/app.xml" else zin.read(it.filename))
shutil.move(tmp, OUT)
identity_check(REF, OUT)
print("wrote", OUT.name, "md5", md5(OUT), "| S24", len(share_rows), "share rows,", len(gate_rows), "F rows,", len(qrows), "Q-min rows | S25", len(B), "| S26", len(r26))
