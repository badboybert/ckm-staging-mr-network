# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R10.md.

R10 answers the round-10 "final submission, integrity, figure, table and positioning review" of package
v4.5 with package v4.6. Inherited rules (r7, r8, r9b):

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Counts in the letter are PARSED from the letter and
    re-derived from the package, results/, the review .docx, or the saved midpoint-audit output.
  * ABSENCE IS PAIRED WITH PRESENCE. Every retired phrase must be absent from v4.6 AND present in v4.5, so a
    reader that sees nothing cannot pass it; every reader proves it recovers a known string first.
  * CROSS-REPRESENTATION. The refit's numbers are asserted in the .md AND the .docx; every "> " quotation
    must occur verbatim in a shipped .md.
  * THE LETTER'S ARITHMETIC MUST CLOSE, and the change register must name every changed paragraph.

New this round, because the midpoint audit proved their absence (the refit's prose numbers could be edited
in the result files with all eleven gates green):
  * NUMBERS-VS-SOURCE for every number the manuscript prints about the UK-Biobank-free refit.
  * STALENESS: the generated table/workbook must post-date their generators and the refit's outputs.
  * A CHANGE REGISTER: a paragraph-level v4.5 -> v4.6 diff that fails on any change the letter does not name.

Env overrides (for the mutation ladder, verify_rebuttal_r10_mutations.py): CKM_R10_PKG, CKM_R10_LETTER,
CKM_R10_RES, CKM_R10_PKG45, CKM_R10_PKG46, CKM_R10_REPO.

28 September 2026: round 11 cut v4.7 and deliberately changed text this letter describes as it stood in v4.6.
The checks that describe round 10's own edit (item 10's verbatim count, the v4.5 -> v4.6 change register, the
retired wording a re-pointed check refuses) read the frozen v4.6 package, whose integrity is asserted against
its own manifest; every other check still reads the live package.
Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r10.py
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

import csv, glob, io, json, math, os, re, subprocess, sys, zipfile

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
_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
PKG = os.environ.get("CKM_R10_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
PKG45 = os.environ.get("CKM_R10_PKG45") or os.path.join(ROOT, "submission package v4.5")
# 28 September 2026: the package this letter's changes produced, frozen (see the docstring)
PKG46 = os.environ.get("CKM_R10_PKG46") or os.path.join(ROOT, "submission package v4.6")
LETTER = os.environ.get("CKM_R10_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R10.md")
RES = os.environ.get("CKM_R10_RES") or os.path.join(BASE, "results")
REPO = os.environ.get("CKM_R10_REPO") or os.path.join(ROOT, "repo")    # 28 September 2026: overridable, so the
                                                                         # re-pointed seed count can be mutated on a copy
_rv = glob.glob(os.path.join(ROOT, "CKM_Paper4_round9_final_submission_positioning_review_v4.5_*.docx"))
assert len(_rv) == 1, f"expected exactly one round-10 review document, found {_rv}"
REVIEW = _rv[0]
MID = os.path.join(BASE, "r10_triage", "midpoint", "midpoint.json")
FIN = os.path.join(BASE, "r10_triage", "final", "final.json")          # the final audit, saved
LAD = os.path.join(BASE, "r10_triage", "ladders.json")                 # the two ladders' LADDER-JSON lines
for _p in (PKG, PKG45, PKG46, LETTER, RES, MID, FIN):
    assert os.path.exists(_p), f"missing {_p}"

OK, BAD = [], []


def check(label, cond, detail=""):
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  \u2717 FAIL "), label, "" if cond else f" [{detail}]")


def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


LET_RAW = io.open(LETTER, encoding="utf-8").read()
LET = re.sub(r"<!--.*?-->", "", LET_RAW, flags=re.S)
LETN = norm(LET)


def lint(pat):
    return re.search(pat, LETN)


def num(pat):
    m = lint(pat)
    return int(m.group(1).replace(",", "")) if m else None


def section(n):
    m = re.search(rf"^## {n}\. .*?(?=^## \d+\. |^## Appendix|\Z)", LET, flags=re.M | re.S)
    return m.group(0) if m else ""


def docx_text(p):
    d = docx.Document(p)
    return "\n".join([q.text for q in d.paragraphs] +
                     [c.text for t in d.tables for r in t.rows for c in r.cells])


def xlsx_text(p):
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = "\n".join(str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                    for v in row if isinstance(v, str))
    wb.close()
    return out


def surfaces(pkg):
    s = {}
    for p in sorted(glob.glob(os.path.join(pkg, "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        k = os.path.relpath(p, pkg).replace("\\", "/")
        ext = os.path.splitext(p)[1].lower()
        if ext == ".md":
            s[k] = io.open(p, encoding="utf-8").read()
        elif ext == ".docx":
            s[k] = docx_text(p)
        elif ext == ".xlsx":
            s[k] = xlsx_text(p)
        elif ext == ".pdf":
            s[k] = pdf_text(p)
    return s


def res_rows(name):
    with io.open(os.path.join(RES, name), encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


SURF, SURF45 = surfaces(PKG), surfaces(PKG45)
# 28 September 2026: only the frozen v4.6 package's .md files are read (the historical checks need no other surface)
MD46 = {os.path.relpath(p, PKG46).replace("\\", "/"): io.open(p, encoding="utf-8").read()
        for p in sorted(glob.glob(os.path.join(PKG46, "**", "*.md"), recursive=True))}
TEXTS = {k: v for k, v in SURF.items() if not k.startswith("05_source_data")}
MD = lambda rel: SURF.get(rel, "")
print(f"verify_rebuttal_r10 \u2014 {os.path.basename(LETTER)} against submission package {PKG_VERSION} "
      f"({len(SURF)} surfaces; v4.5 {len(SURF45)})\n")

# ================================== 0. the readers see what they read =============================
check("\u00a70 docx reader: the manuscript .docx carries the Table 1 row-1 label",
      "Adiposity retains a CAD-independent association with heart failure" in MD("01_manuscript/CKM_Paper4_manuscript.docx"))
check("\u00a70 xlsx reader: the workbook carries the S12 caption",
      "UK-Biobank-free outcome-side sensitivity analysis" in MD("04_supplementary/Supplementary_Tables.xlsx"))
# Layout pass (2026-09-24): the panel-c key is now plain Tj; the probe is a string drawn only in a TJ array,
# and that status is re-derived from the content stream (scripts/pdfops.py) rather than assumed.
sys.path.insert(0, SCR)
import pdfops                                                                   # noqa: E402
check("\u00a70 pdf reader: Figure 4 carries its panel-f annotation, drawn only inside a TJ array",
      {"36/52", "EUR-significant"} <= pdfops.tj_only(os.path.join(PKG, "03_main_figures", "Figure4.pdf"))
      and "36/52 EUR-significant edges concordant" in norm(MD("03_main_figures/Figure4.pdf")))
check("\u00a70 the v4.5 readers work too (the pairing record)",
      "Most forward risk-factor" in SURF45.get("01_manuscript/TABLES.md", "")
      and "beyond chance" in SURF45.get("03_main_figures/Figure4.pdf", ""))
# 28 September 2026: the frozen v4.6 reader proves it recovers a string round 10 shipped and round 11 retired
check("§0 the v4.6 reader works too (the historical checks read it)",
      "Three stability criteria were written down before the refit was run" in norm(MD46.get("01_manuscript/METHODS.md", "")))

# ================================== 1. the letter's arithmetic ====================================
_items = num(r"\| Review items \| (\d+) \|")
_w = num(r"\| Applied as written \| (\d+) \|")
_a = num(r"\| Applied as adapted \| (\d+) \|")
_d = num(r"\| Done differently \| (\d+) \|")
_n = num(r"\| Not adopted \(optional\) \| (\d+) \|")
check("\u00a71 the summary table carries every tally", None not in (_items, _w, _a, _d, _n),
      f"{(_items, _w, _a, _d, _n)}")
check("\u00a71 items = written + adapted + differently + not adopted",
      None not in (_items, _w, _a, _d, _n) and _items == _w + _a + _d + _n)
_rows2 = re.findall(r"^\| (\d+) \| [^|]+ \| ([^|]+?) \| [^|]* \|$", section(2), flags=re.M)
check("\u00a72 the item table has one row per review item, numbered 1..N",
      [int(r[0]) for r in _rows2] == list(range(1, (_items or 0) + 1)), f"{len(_rows2)} rows")
_disp = [r[1].strip() for r in _rows2]
for _lab, _v in (("Applied as written", _w), ("Applied as adapted", _a),
                 ("Done differently", _d), ("Not adopted", _n)):
    check(f"\u00a72 '{_lab}' rows = the summary tally ({_v})", sum(1 for x in _disp if x == _lab) == _v,
          f"{sum(1 for x in _disp if x == _lab)}")
_def = num(r"Defects the review did not name, found in triage \| (\d+) \|")
_rows4 = [l for l in section(4).split("\n") if l.startswith("| ") and not l.startswith("| Defect") and "---" not in l]
check("\u00a74 the triage-defect table has the summary's row count", _def == len(_rows4), f"{len(_rows4)} vs {_def}")
_intro = num(r"Defects this round's own edits introduced, found by the midpoint audit \| (\d+),")
_final = num(r"Defects found by the final audit, after the midpoint fixes \| (\d+),")


def _table(sec, head):
    """Rows of the table in `sec` whose header row starts with `head`."""
    m = re.search(r"^\| " + re.escape(head) + r".*?\n\|[-| ]+\|\n((?:\|.*\|\n?)+)", sec, flags=re.M)
    return [l for l in (m.group(1).split("\n") if m else []) if l.startswith("| ")]


_rows6 = _table(section(6), "Introduced this round")
_rowsF = _table(section(6), "Found by the final audit")
check("\u00a76 the midpoint introduced-defect table has the summary's row count", _intro == len(_rows6),
      f"{len(_rows6)} vs {_intro}")
check("\u00a76 the final-audit table has the summary's row count", _final == len(_rowsF) and _final > 0,
      f"{len(_rowsF)} vs {_final}")
_nf = sum(len(fs) for _, _, fs in os.walk(PKG))
_pk = re.search(r"\*\*Package this response describes:\*\* \*\*submission package (v[\d.]+)\*\* \((\d+) files\)", LET)
check("\u00a71 the letter names the package the build cuts, with its file count",
      _pk is not None and _pk.group(1) == PKG_VERSION and int(_pk.group(2)) == _nf,
      f"{_pk and _pk.groups()} vs {PKG_VERSION}/{_nf}")
_rvtxt = "\n".join(p.text for p in docx.Document(REVIEW).paragraphs)
_rvtxt += "\n" + "\n".join(c.text for t in docx.Document(REVIEW).tables for r in t.rows for c in r.cells)
check("\u00a71 the review reviewed the package the letter says it did (v4.5)",
      "Submission package v4.5" in _rvtxt and "**Package reviewed:** submission package v4.5" in LET)

# ================================== 2. item 1: the 13 headline forward edges ======================
_s35 = io.open(os.path.join(SCR, "35_sensitivity_summary.py"), encoding="utf-8").read()


def _pairs(block):
    body = re.search(block + r"\s*=\s*\[([^\]]*)\]", _s35).group(1)
    return re.findall(r'\("([A-Za-z0-9]+)",\s*"([A-Za-z0-9]+)"\)', body)


HEAD, FEED = _pairs("HEADLINE"), _pairs("FEEDBACK")
_fwd = [e for e in HEAD if e not in FEED]
_prim = {(r["exposure"], r["outcome"]): r for r in res_rows("forward_local_edges.csv")}
_BONF = 0.05 / len(_prim)
_nu = {(r["exposure"], r["outcome"], r["provider"]): r for r in res_rows("sensitivity_noukb_edges.csv")}
_MAIN = {"CAD": "CARDIoGRAM", "HF": "HERMES", "T2D": "Mahajan", "Stroke": "MEGASTROKE", "eGFR": "CKDGen"}
_hold = [e for e in _fwd if (e[0], e[1], _MAIN[e[1]]) in _nu
         and float(_prim[e]["ivw_p"]) < _BONF and float(_nu[(e[0], e[1], _MAIN[e[1]])]["ivw_p"]) < _BONF
         and (float(_prim[e]["ivw_b"]) > 0) == (float(_nu[(e[0], e[1], _MAIN[e[1]])]["ivw_b"]) > 0)]
check("\u00a72 item 1: 13 headline forward edges hold (re-derived from HEADLINE/FEEDBACK and the edge tables)",
      len(_hold) == 13 and ("TG", "T2D") in _hold, f"{len(_hold)}")
check("\u00a72 item 1: the Results still says 13 (the reviewer's 12 was not applied)",
      "All 13 headline forward edges kept their sign and Bonferroni significance" in norm(MD("01_manuscript/RESULTS.md")))
_s5 = list(csv.DictReader(io.open(os.path.join(PKG, "05_source_data", "suppfig5_source.csv"), encoding="utf-8")))
_s5e = {r["edge"] for r in _s5}
_want = {f"{e} -> {o}" for e, o in HEAD if o != "eGFR"}
check("\u00a72 item 1: S5 draws exactly HEADLINE minus the eGFR edges (15 panels, TG->T2D included)",
      _s5e == _want and len(_want) == 15, f"{sorted(_s5e ^ _want)}")
check("\u00a72 item 1: the S5 PDF shows TG\u2192T2D", re.search(r"TG\s*\u2192\s*T2D", MD("04_supplementary/SupplFig5.pdf")) is not None)


def sci1(p):
    m, e = f"{float(p):.1e}".split("e")
    return f"{m} \u00d7 10\u207b" + "".join("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"[int(c)] for c in str(abs(int(e))))


_tg = sci1(_nu[("TG", "T2D", "Mahajan")]["ivw_p"]), sci1(_nu[("TG", "T2D", "FinnGen")]["ivw_p"])
check("\u00a72 item 1: the TG\u2192T2D P values the letter quotes are the edge table's",
      f"P = {_tg[0]} against Mahajan-noUKB and {_tg[1]} in FinnGen" in LETN, f"{_tg}")
_four = [e for e, r in _prim.items() if e[1] == "HF" and e not in HEAD and float(r["ivw_p"]) < _BONF
         and any((e[0], "HF", pv) in _nu and float(_nu[(e[0], "HF", pv)]["ivw_p"]) >= _BONF for pv in ("HERMES", "FinnGen"))
         and e[0] not in ("Stroke",)]
check("\u00a72 item 2: four forward HF edges lose significance in >=1 source and none is a headline edge",
      len(_four) == 4 and "none of them among the 13 headline edges" in norm(MD("01_manuscript/DISCUSSION.md")),
      f"{_four}")

# ================================== 2. items 3-8, 12-20: the text as shipped ======================
_R, _D, _M = norm(MD("01_manuscript/RESULTS.md")), norm(MD("01_manuscript/DISCUSSION.md")), norm(MD("01_manuscript/METHODS.md"))
_L, _T, _RI = norm(MD("01_manuscript/FIGURE_LEGENDS.md")), norm(MD("01_manuscript/TABLES.md")), MD("01_manuscript/RESEARCH_INSIGHTS.md")
_SI, _CL, _ST = norm(MD("04_supplementary/SUPPLEMENTARY_INFORMATION.md")), norm(MD("02_cover_declarations/COVER_LETTER.md")), norm(MD("02_cover_declarations/STROBE_MR_CHECKLIST.md"))
_DOC = norm(MD("01_manuscript/CKM_Paper4_manuscript.docx"))
check("\u00a72 item 3: the Results heading names the null and keeps 'portability'",
      "Cross-ancestry portability is suggestive rather than established, and the staging order exceeds its exact "
      "label-permutation null only in Europeans (Figure 4)" in _R)
check("\u00a72 item 4: Figure 4 title, in the legend .md and the manuscript .docx",
      "Figure 4 | Cross-ancestry portability: shared directional MR signals, uncertain topology." in _L
      and "Cross-ancestry portability: shared directional MR signals, uncertain topology" in _DOC)
_f4 = MD("03_main_figures/Figure4.pdf")
check("\u00a72 item 5: Figure 4a key names the label-permutation null; 'beyond chance' is gone",
      "exceeds label-permutation null" in _f4 and "not significant" in _f4 and "beyond chance" not in _f4)
check("\u00a72 item 6: Figure 4d scoped to the displayed edges",
      "in which all displayed edges but TG\u2192CAD are nominally significant" in _L)
check("\u00a72 item 7: S1 title, in the SI .md and .docx",
      "The complete 132-edge bidirectional MR network among the 12 CKM traits" in _SI
      and "132-edge bidirectional MR network" in norm(MD("04_supplementary/SUPPLEMENTARY_INFORMATION.docx")))
_todo = MD("_author_todo/AUTHOR_TODO.md")
_req = _todo.split("## Required", 1)[1].split("\n## ", 1)[0]
_open = re.findall(r"^- \[ \] \*\*(.+?)\.\*\*", _req, flags=re.M)
_readme = norm(MD("README_SUBMISSION.md"))
check("\u00a72 item 8: README's open items are AUTHOR_TODO's unchecked items, and nothing else",
      _open and f"its open items are: {'; '.join(t.lower() for t in _open)}." in _readme
      and _req.count("- [ ]") == len(_open), f"{_open}")
check("\u00a72 item 8: the deposit-release item names what is pending, not a stale 'commit and push'",
      "Deposit release" in _open and "Commit and push the deposit repository after this build" not in _todo)
check("\u00a72 item 12: the degree-matched caution appears once in the package, not in the abstract or title",
      sum(norm(v).count("degree-matched null") for k, v in SURF.items() if k.endswith(".md")) == 1
      and "degree-matched null" not in norm(MD("01_manuscript/ABSTRACT.md")))
check("\u00a72 item 14: Methods separates the Python and R pins", "Python package versions are pinned" in _M)
check("\u00a72 items 15-16: Table 1 labels in TABLES.md and the manuscript .docx",
      all(x in _T and x in _DOC for x in ("Adiposity retains a CAD-independent association with heart failure",
                                          "Evidence strongly favours CAD\u2192HF")))
check("\u00a72 item 17: the cover-letter novelty sentence as adopted",
      "what is new is quantification of the non-coronary component and its comparison with diabetes liability in the same model" in _CL)
check("\u00a72 item 18: the Discussion opening as adapted (keeps MR)",
      "The dominant pattern in the cardiovascular\u2013kidney\u2013metabolic (CKM) Mendelian randomization (MR) network was adiposity-centred." in _D)
_cas = ["LDL->CAD", "TC->CAD", "TG->CAD", "BMI->CAD", "BMI->HF"]
_tb = {r["edge"]: r for r in res_rows("tpmi_bbj_eur_comparison.csv")}
_xc = {f"{r['exposure']}->{r['outcome']}": r for r in res_rows("network_crosscohort_bbj_tpmi.csv")}
_sg = lambda x: float(x) > 0
_same = all(_sg(_tb[e]["BBJ_b"]) == _sg(_tb[e]["EUR_b"]) == _sg(_tb[e]["TPMI_b"]) == _sg(_xc[e]["ivw_b"]) for e in _cas)
_nom = [sum(1 for e in _cas if float(_tb[e][c]) < 0.05) for c in ("BBJ_p", "TPMI_p")] + \
       [sum(1 for e in _cas if float(_xc[e]["ivw_p"]) < 0.05)]
check("\u00a72 item 19: all five Figure 4d edges carry the European sign in every design, four of five nominal in each",
      _same and _nom == [4, 4, 4]
      and "All five cascade edges in Figure 4d carry the European sign in every East Asian design, and four of five are nominally significant in each" in _R,
      f"same={_same} nominal={_nom}")
check("\u00a72 item 20: 'Selected' in Table 1 and the Abstract",
      "Selected forward risk-factor\u2192disease directions are concordant in East Asians" in _T
      and "Selected forward directions were concordant in two East Asian cohorts" in norm(MD("01_manuscript/ABSTRACT.md")))
_both = [e for e, r in _tb.items() if r["BBJ_p"] and r["TPMI_p"] and r["EUR_b"]
         and float(r["BBJ_p"]) < 0.05 and float(r["TPMI_p"]) < 0.05
         and _sg(r["BBJ_b"]) == _sg(r["EUR_b"]) == _sg(r["TPMI_b"])]
check("\u00a74 the '7 edges hold nominally in both East Asian cohorts' the letter gives is the comparison file's",
      f"{len(_both)} edges hold nominally with the European sign in both East Asian cohorts" in LETN, f"{len(_both)}")

# ================================== 2. item 10-11: abstract and Research Insights ================
_WORDS = lambda s: len([t for t in re.split(r"[\s\u2013\u2014]+", s.strip()) if t])
_absrc = MD("01_manuscript/ABSTRACT.md")
_full = re.search(r"\*\*Background\.\*\*.*?(?=\n\s*\n##|\Z)", _absrc, flags=re.S).group(0)
_body = re.sub(r"\*\*(Background|Methods|Results|Conclusions)\.\*\*", "", _full).replace("**", "")
_shipped_words = _WORDS(_body) + 4             # Word counts the four heading words as words
_rv_repl = re.search(r"Replacement text\s+(The AHA order is descriptively concordant but does not exceed.*?across ancestries\.)",
                     _rvtxt, flags=re.S)
_ship_concl = re.search(r"\*\*Conclusions\.\*\*\s*(.*?)\s*$", _full, flags=re.S).group(1)
# Item 10's "352 verbatim" is a round-10 fact, counted on the abstract as round 10 shipped it; the author's later
# 3-word-longer Results opener (2026-09-25) is reverted before counting so the history stays checkable.
# 28 September 2026: round 11 rewrote the live Results opener again (CAD, HF and stroke named, a semicolon) and
# the Background ("untested" -> "unresolved"), so the revert no longer matched the live abstract and the count
# read 355. The count is now made on the frozen v4.6 abstract, the one round 10 shipped, and the revert must hit.
_abs46 = MD46.get("01_manuscript/ABSTRACT.md", "")
_full46 = re.search(r"\*\*Background\.\*\*.*?(?=\n\s*\n##|\Z)", _abs46, flags=re.S).group(0)
_body46 = re.sub(r"\*\*(Background|Methods|Results|Conclusions)\.\*\*", "", _full46).replace("**", "")
_concl46 = re.search(r"\*\*Conclusions\.\*\*\s*(.*?)\s*$", _full46, flags=re.S).group(1)
_OPEN_NOW = "Adiposity retained conditional associations with all three clinical outcomes:"
_OPEN_R10 = "Adiposity was the network's organising feature:"
_r10_words = _WORDS(_body46.replace(_OPEN_NOW, _OPEN_R10)) + 4
_rv_words = _r10_words - _WORDS(_concl46) + (_WORDS(_rv_repl.group(1)) if _rv_repl else 0)
# 2026-09-25: the author adopted a 3-word-longer Results opener, so the shipped count is no longer the round-10 346;
# item 10's row keeps its history ("tightened to 346") and the section-9 Word row states the current count.
_ws9 = num(r"Microsoft Word \| abstract (\d+) words")
check("\u00a72 item 10: the shipped abstract is the Word count section 9 states, within 350 (346 at round 10)",
      "tightened to 346" in LETN and _shipped_words == _ws9 and _shipped_words <= 350, f"{_shipped_words} vs \u00a79 {_ws9}")
check("\u00a72 item 10: the review's text verbatim would be the letter's 352, over 350 (on the v4.6 abstract)",
      _rv_repl is not None and _OPEN_NOW in _body46 and _rv_words == 352
      and "352 Microsoft Word words against a 350 limit" in LETN, f"{_rv_words}")
check("\u00a72 item 10: the abstract ends on the biological clause",
      _ship_concl.rstrip().endswith("the blood-pressure\u2013kidney association appears shared across ancestries."))
_ri_new = _RI.split("**What is new?**")[1].split("|")[1]
_bul = [b.strip() for b in _ri_new.split("\u2022") if b.strip().rstrip("<br>").strip()]
_bul = [re.sub(r"<br>$", "", b).strip() for b in _bul]
check("\u00a72 item 11: 'What is new?' is the three bullets the letter describes, each <= 100 characters",
      len(_bul) == 3 and all(len(b) <= 100 for b in _bul) and _bul[0].startswith("Full 132-edge European network")
      and "no CAD-independent type 2 diabetes" in _bul[2], f"{_bul}")
check("\u00a72 item 11: the HERMES credit is kept in 'What is currently known'", "(HERMES, 2020)" in _RI)

# ================================== 3. the UK-Biobank-free refit: numbers vs source ===============
_mv = {(r["fit"], r["exposure"]): r for r in res_rows("mvmr_hf_noukb.csv")}
_md = {(r["source"], r["spec"], r["exposure"]): r for r in res_rows("mediation_noukb.csv")}
_ci = lambda r: (float(r["direct_b"]) - 1.959964 * float(r["direct_se"]), float(r["direct_b"]) + 1.959964 * float(r["direct_se"]))
_hb, _fb = _mv[("HERMESnoUKB", "BMI")], _mv[("FinnGen", "BMI")]
_ht, _ft = _mv[("HERMESnoUKB", "T2D")], _mv[("FinnGen", "T2D")]
_s = lambda x, nd=2: f"{x:.{nd}f}".replace("-", "\u2212")
_nm = lambda k: round(100 - float(_md[k]["pm_product"]))
_exp = {
    "BMI, HERMES without UK Biobank": f"+{float(_hb['direct_b']):.2f}, 95% CI {_ci(_hb)[0]:.2f}\u2013{_ci(_hb)[1]:.2f}, without UK Biobank",
    "BMI, FinnGen": f"+{float(_fb['direct_b']):.2f}, {_ci(_fb)[0]:.2f}\u2013{_ci(_fb)[1]:.2f}, in FinnGen",
    "T2D estimates and CIs": f"+{float(_ht['direct_b']):.2f}, 95% CI {_s(_ci(_ht)[0])} to {_s(_ci(_ht)[1])}, and "
                             f"+{float(_ft['direct_b']):.2f}, {_s(_ci(_ft)[0])} to {_s(_ci(_ft)[1])}",
    "T2D P values": f"P = {float(_ht['direct_p']):.2f} and {float(_ft['direct_p']):.2f}",
    "not-mediated shares": f"{_nm(('HERMESnoUKB', 'primary', 'BMI'))}% and {_nm(('FinnGen', 'primary', 'BMI'))}% of the BMI association did not run through CAD",
    "primary share": f"({_nm(('Primary', 'primary', 'BMI'))}% in the primary)",
    "UKB-free a-path shares": f"or {_nm(('HERMESnoUKB', 'secondary', 'BMI'))}% and {_nm(('FinnGen', 'secondary', 'BMI'))}% with the BMI\u2192CAD path also taken",
    "instrument counts": f"(285; {_fb['nsnp']} in FinnGen)",
    "CAD->HF coefficients": f"+{float(_mv[('FinnGen', 'CAD')]['direct_b']):.2f} against +{float(_mv[('primary_on_HERMESnoUKB', 'CAD')]['direct_b']):.2f}",
}
for _lab, _txt in _exp.items():
    check(f"\u00a73 refit numbers vs source, Results .md AND manuscript .docx: {_lab} ({_txt})",
          norm(_txt) in _R and norm(_txt) in _DOC)
_dm = f"({round(float(_md[('HERMESnoUKB', 'primary', 'BMI')]['pm_product']))}% and {round(float(_md[('FinnGen', 'primary', 'BMI')]['pm_product']))}% mediated)"
check(f"\u00a73 refit numbers vs source, Discussion .md AND .docx: {_dm}", _dm in _D and _dm in _DOC)
_t1 = sorted(float(_mv[(f, "BMI")]["direct_b"]) for f in ("HERMESnoUKB", "FinnGen"))
_t1s = f"+{_t1[0]:.2f} and +{_t1[1]:.2f} against UK-Biobank-free heart-failure outcomes"
check(f"\u00a73 refit numbers vs source, Table 1 .md AND .docx: {_t1s}", _t1s in _T and _t1s in _DOC)
# FinnGen smaller than the primary, counted over the HEADLINE FORWARD edges FinnGen covers (final audit m-2:
# "12 of the 13 edges it covers" sat beside "All 13 headline forward edges", a different 13)
_fg = {}
for r in _s5:
    _fg.setdefault(r["edge"], {})[r["source"]] = float(r["b"])
_fwd_s5 = {f"{e} -> {o}" for e, o in _fwd if o != "eGFR"}
_cov = [e for e, v in _fg.items() if "FinnGen R12 (no UKB)" in v and e in _fwd_s5]
_low = [e for e in _cov if _fg[e]["FinnGen R12 (no UKB)"] < _fg[e]["Primary (incl. UKB)"]]
check(f"\u00a73 'FinnGen smaller for {len(_low)} of the {len(_cov)} headline forward edges it covers' in Results and the letter",
      f"smaller than the primary for {len(_low)} of the {len(_cov)} headline forward edges it covers" in _R
      and f"for {len(_low)} of the {len(_cov)} headline forward edges it covers" in LETN
      and "of the 13 edges it covers" not in _R, f"{len(_low)}/{len(_cov)}")
# limit (iii): both UK-Biobank-free T2D intervals contain the whole T2D total; the primary's does not
_in = {s: float(_md[(s, "primary", "T2D")]["direct_lo"]) <= float(_md[(s, "primary", "T2D")]["total_b"])
       <= float(_md[(s, "primary", "T2D")]["direct_hi"]) for s in ("Primary", "HERMESnoUKB", "FinnGen")}
_tot = f"(+{float(_md[('HERMESnoUKB', 'primary', 'T2D')]['total_b']):.2f} and +{float(_md[('FinnGen', 'primary', 'T2D')]['total_b']):.2f})"
check(f"\u00a73 the T2D-interval limit is true (CSV) and stated in Results .md/.docx {_tot} and the S12 caption",
      _in == {"Primary": False, "HERMESnoUKB": True, "FinnGen": True}
      and f"unlike the primary interval, both include the whole T2D total association {_tot}" in _R
      and f"both include the whole T2D total association {_tot}" in _DOC
      and "include the whole T2D total association, which the primary interval excludes" in MD("04_supplementary/Supplementary_Tables.xlsx"),
      f"{_in}")
# the three pre-specified criteria, re-evaluated from the result files
_crit = {}
for f in ("HERMESnoUKB", "FinnGen"):
    b, t = _mv[(f, "BMI")], _mv[(f, "T2D")]
    _crit[f] = (_ci(b)[0] > 0, _ci(t)[0] < 0 < _ci(t)[1], float(_md[(f, "primary", "BMI")]["pm_product"]) < 50)
check("\u00a73 all three stability criteria hold in both sources (re-evaluated from the CSVs)",
      all(all(v) for v in _crit.values()) and "met all three in both UK-Biobank-free heart-failure sources" in LETN, f"{_crit}")
_pre = os.path.join(RES, "mvmr_hf_noukb_PRESPEC.txt")
_pre_t = io.open(_pre, encoding="utf-8").read()
check("\u00a73 the pre-specification predates the refit outputs (build-tree mtimes)",
      all(os.path.getmtime(_pre) < os.path.getmtime(os.path.join(RES, x)) for x in ("mvmr_hf_noukb.csv", "mediation_noukb.csv")))
# 28 September 2026: round 11 (review, Methods row; triage C5-4) reworded the Methods sentence so that it does not
# read as pre-registration: "Three stability criteria were written down before the refit was run" became "Before
# fitting this post-hoc refit, we recorded three stability criteria and deposited them with the code". The check
# asserts the successor in the .md and the .docx, refuses the retired sentence in both, and requires the retired
# sentence in the frozen v4.6 Methods, so the refusal is not vacuous.
_CRIT_NOW = "Before fitting this post-hoc refit, we recorded three stability criteria and deposited them with the code"
_CRIT_R10 = "Three stability criteria were written down before the refit was run"
check("\u00a73 the plan states the three criteria the Methods describe",
      all(x in _pre_t for x in ("S1  BMI -> HF | T2D, CAD is positive with a 95% CI excluding zero",
                                "S2  No CAD-independent T2D -> HF effect is detected",
                                "S3  BMI -> HF stays predominantly non-coronary"))
      and _CRIT_NOW in _M and _CRIT_NOW in _DOC and _CRIT_R10 not in _M and _CRIT_R10 not in _DOC
      and _CRIT_R10 in norm(MD46.get("01_manuscript/METHODS.md", "")))
_s12 = MD("04_supplementary/Supplementary_Tables.xlsx")
check("\u00a73 the S12 refit block ships (HERMES 2020 row, model Q, T2D shares as intervals only)",
      "HERMES 2020 without UK Biobank" in _s12 and "Model Q (P)" in _s12 and "\u2014 (" in _s12)
# final audit m-18: the refit block's CELLS, not just its strings, against the two result files
_wbx = openpyxl.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), data_only=True)
_ws12 = _wbx["S12_UKBfree_sensitivity"]
_hdr = next(r for r in _ws12.iter_rows(values_only=True) if r and r[0] == "Heart-failure outcome GWAS")
_ci_ = {h: i for i, h in enumerate(_hdr) if h}
_blk = {(r[0], r[1]): r for r in _ws12.iter_rows(values_only=True)
        if r and r[0] in ("Primary (HERMES 2025, includes UK Biobank)", "HERMES 2020 without UK Biobank",
                          "FinnGen R12 (no UK Biobank)", "Primary, on the 283 instruments FinnGen covers")}
_FITS = {"Primary (HERMES 2025, includes UK Biobank)": ("primary_on_HERMESnoUKB", "Primary"),
         "HERMES 2020 without UK Biobank": ("HERMESnoUKB", "HERMESnoUKB"),
         "FinnGen R12 (no UK Biobank)": ("FinnGen", "FinnGen"),
         "Primary, on the 283 instruments FinnGen covers": ("primary_on_FinnGen", None)}
_bad12 = []
for (_lab, _e), _row in _blk.items():
    _fit, _src = _FITS[_lab]
    _v = _mv[(_fit, _e)]
    for _col, _key in (("Direct \u03b2 (MVMR-IVW)", "direct_b"), ("SE", "direct_se"), ("P", "direct_p"),
                       ("MVMR-Egger intercept P", "egger_intercept_p"), ("Conditional F", "cond_F")):
        if abs(float(_row[_ci_[_col]]) - float(_v[_key])) > 1e-9 * max(1.0, abs(float(_v[_key]))):
            _bad12.append(f"{_lab}/{_e}/{_col}")
    _lo, _hi = _ci(_v)
    if _row[_ci_["95% CI (direct)"]] != f"{_lo:.2f} to {_hi:.2f}":
        _bad12.append(f"{_lab}/{_e}/CI")
    if _src and _e in ("BMI", "T2D"):
        _m = _md[(_src, "primary", _e)]
        _cell = _row[_ci_["Mediated via CAD, product, % (95% CI)"]]
        _want = (f"{float(_m['pm_product']):.0f}" if _e == "BMI" else "\u2014") + \
                f" ({float(_m['pm_product_lo']):.0f} to {float(_m['pm_product_hi']):.0f})"
        if _cell != _want:
            _bad12.append(f"{_lab}/{_e}/mediated ({_cell!r} vs {_want!r})")
check(f"\u00a73 every S12 refit cell checked equals the result files ({len(_blk)} rows)",
      len(_blk) == 12 and not _bad12, f"{len(_blk)} rows; {_bad12[:4]}")
# the letter's section-3 table
_l3 = section(3)
check("\u00a73 the letter's table: instruments 285 / 285 / 283 and shares 80% / 77% / 84%",
      f"| Instruments | 285 | 285 | {_fb['nsnp']} |" in _l3
      and f"| BMI association not through CAD | {_nm(('Primary', 'primary', 'BMI'))}% | {_nm(('HERMESnoUKB', 'primary', 'BMI'))}% | {_nm(('FinnGen', 'primary', 'BMI'))}% |" in _l3)

# ================================== 4/5. the defects, and the seeding statement ===================
# final audit: the count covered code/scripts only; code/figures/suppfig3.R bootstraps it too
_unseeded = sorted(os.path.relpath(p, REPO).replace("\\", "/")
                   for p in glob.glob(os.path.join(REPO, "code", "**", "*.R"), recursive=True)
                   if "mr_weighted_median" in io.open(p, encoding="utf-8").read()
                   and "set.seed" not in io.open(p, encoding="utf-8").read())
_NW = {10: "ten", 11: "eleven", 12: "twelve"}
# 28 September 2026: the letter's "eleven" describes release v1.2.3, the deposit the v4.5 package cited and the
# triage checked. Round 11 withdrew the Taiwan Biobank comparator and, with it, code/scripts/30b_twb_edge_mr.R,
# one of the eleven, so the live folder now holds ten. The historical count is read from the v1.2.3 tag (git,
# read-only); the live folder must hold exactly those scripts less the withdrawn one, which must be gone, and the
# letter's dated note must give the live count.
_genv = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def _git(*a):
    r = subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_genv)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)} failed: {r.stderr.strip()[:200]}")
    return r.stdout


_TAG = "v1.2.3"
_unseeded_tag = []
for _f in (x for x in _git("ls-tree", "-r", "--name-only", _TAG, "code").split("\n") if x.endswith(".R")):
    _src = _git("show", f"{_TAG}:{_f}")
    if "mr_weighted_median" in _src and "set.seed" not in _src:
        _unseeded_tag.append(_f)
# the withdrawn scripts are the build's own definition (lib_package.TWB_ONLY_SCRIPTS under INCLUDE_TWB = False)
import lib_package as _LP                                                        # noqa: E402
_WITHDRAWN = {f"code/scripts/{s}" for s in _LP.TWB_ONLY_SCRIPTS if s.endswith(".R")}
check(f"\u00a74 the deposited R scripts that bootstrap the weighted median without a seed number {len(_unseeded_tag)} in release {_TAG}",
      len(_unseeded_tag) > 5 and f"{_NW.get(len(_unseeded_tag))} deposited R scripts bootstrap the weighted median without one" in LETN,
      f"{_unseeded_tag}")
check(f"\u00a74 the deposit folder holds those scripts less the one round 11 withdrew ({len(_unseeded)}), as the letter's dated note says",
      not _LP.INCLUDE_TWB and len(_WITHDRAWN) == 1
      and _WITHDRAWN <= set(_unseeded_tag) and set(_unseeded) == set(_unseeded_tag) - _WITHDRAWN
      and not any(os.path.exists(os.path.join(REPO, *w.split("/"))) for w in _WITHDRAWN)
      and f"{_NW.get(len(_unseeded))} in the deposit since round 11 withdrew the Taiwan Biobank script" in LETN,
      f"now {_unseeded}")
_presso = [os.path.basename(p) for p in glob.glob(os.path.join(REPO, "code", "scripts", "*.R"))
           if "mr_presso(" in io.open(p, encoding="utf-8").read()
           and not re.search(r"set\.seed|seed\s*=", io.open(p, encoding="utf-8").read())]
check("\u00a75 every deposited MR-PRESSO run is seeded (the 'other procedures are seeded' claim)", not _presso, f"{_presso}")
_seed = res_rows("cause_cadhf_seed_spread.csv")
_z = [float(r["z"]) for r in _seed if r["source"] == "refit"]
_zs = float(next(r["z"] for r in _seed if r["source"].startswith("shipped")))
check("\u00a75 the letter's CAUSE seed spread is the result file's",
      len(_z) == 5 and f"z from {min(_z):.2f} to {max(_z):.2f} against the {_zs:.2f} reported".replace("-", "\u2212") in LETN,
      f"{min(_z):.2f}..{max(_z):.2f} vs {_zs:.2f}")
check("\u00a75 the Methods' CAUSE seed spread is the result file's (one decimal)",
      f"z from {min(_z):.1f} to {max(_z):.1f} across five seeds, against {_zs:.1f} reported".replace("-", "\u2212") in _M)
_mix = res_rows("degree_null_mixing.csv")
_mr = f"({min(float(r['p']) for r in _mix):.3f}\u2013{max(float(r['p']) for r in _mix):.3f}), the {sum(float(r['accept_pct']) for r in _mix) / len(_mix):.1f}% acceptance rate"
check(f"\u00a74 STROBE 12b states the mixing values derived from S22's source {_mr}", _mr in _ST)
check("\u00a74 STROBE 4a names Mbatchou and no longer carries the garbled '/Chen'",
      "Yengo, Evangelou, Mbatchou, GLGC/Graham" in _ST and "/Chen" not in _ST)
# in the table's own row order, as the builder lists them
_wm0 = [f"{r['exposure']}\u2192eGFR" for r in res_rows("forward_local_edges.csv")
        if r["outcome"] == "eGFR" and float(r["wm_b"]) == 0]
check("\u00a74 the S2 note names exactly the eGFR edges whose weighted median is exactly 0",
      f"For {', '.join(_wm0)} the weighted median is exactly 0" in _s12, f"{_wm0}")
_kt = next(r for r in res_rows("koges_triangulation.csv") if r["exposure"] == "KoGES_DM" and r["outcome"] == "KoGES_BMI")
# final audit m-19: the check named the main row's P but read only a note string; _kt was never used
_ws8 = _wbx["S8_triangulation"]
_h3 = next(r for r in _ws8.iter_rows(values_only=True) if r and r[0] == "KoGES_DM" and r[1] == "KoGES_BMI")
_wm8 = next(r for r in _ws8.iter_rows(values_only=True) if r and r[0] == "Weighted median" and r[1] == "KoGES_DM\u2192KoGES_BMI")
check("\u00a74 the S8 weighted-median block row carries the main row's P and \u03b2, from one run (cells vs CSV)",
      float(_wm8[5]) == float(_h3[7]) == float(_kt["wm_p"]) and float(_wm8[3]) == float(_h3[6]) == float(_kt["wm_b"])
      and "same bootstrap run as the main row; SE implied by \u03b2 and P" in _s12,
      f"block P {_wm8[5]} main {_h3[7]} csv {_kt['wm_p']}")
check("\u00a74 the provenance helpers are deposited",
      all(os.path.isfile(os.path.join(REPO, "code", "scripts", "provenance", f))
          for f in ("_cause_debug.R", "_fix_loo.R", "_seed_cadhf.R", "README.md")))
check("\u00a74 the Stroke-as-exposure directions are named in Methods, Results, Discussion, STROBE 10d/15 and S14",
      all("four Stroke-as-exposure directions" in x for x in (_M, _R, _D))
      and _ST.count("Stroke-as-exposure") >= 2 and "Stroke-as-exposure directions" in _s12)
check("\u00a74 the Figure 2a legend no longer describes a 'CAD-independent association with CAD'",
      "retains conditional associations with both CAD and HF" in _L)
_f4r = io.open(os.path.join(FIG, "fig4.R"), encoding="utf-8").read()
_tnull = [float(r["concordance"]) for r in csv.DictReader(io.open(os.path.join(FIG, "suppfig_data", "suppfig6_null_TPMI.csv"),
                                                                  encoding="utf-8"))]
check("\u00a74 Figure 4b's axis now spans the TPMI null (lower limit below its minimum)",
      "coord_cartesian(xlim=c(-0.02, 1.04))" in _f4r and min(_tnull) >= -0.02, f"null min {min(_tnull)}")


# final audit m-20: this check ran a FORKED copy of the gate's scan and could not see label-over-label
# collisions. It now imports the gate's own module (scripts/overprint.py), which carries both scans.
sys.path.insert(0, SCR)
import overprint as _ovp                                                      # noqa: E402
_pdfs = sorted(glob.glob(os.path.join(PKG, "0[34]_*", "*.pdf")))
_ov = {os.path.basename(p): _ovp.scan(p) for p in _pdfs}
check(f"\u00a74 no same-line or cross-line text collision in any of the {len(_pdfs)} shipped figure PDFs",
      len(_pdfs) == 12 and not any(a or b for a, b in _ov.values()),
      f"{ {k: v for k, v in _ov.items() if v[0] or v[1]} }")
check("\u00a74 positive control: the same-line scan flags the v4.5 SupplFig5 tick collision",
      bool(_ovp.scan(os.path.join(PKG45, "04_supplementary", "SupplFig5.pdf"))[0]))
check("\u00a74 positive control: the cross-line scan flags the v4.5 Figure 3 collisions (0.27/Egger, the f tag)",
      len(_ovp.scan(os.path.join(PKG45, "03_main_figures", "Figure3.pdf"))[1]) >= 3)
_gp = io.open(os.path.join(SCR, "gate_package.py"), encoding="utf-8").read()
check("\u00a78 the package gate runs the same module (F27b same-line, F27c cross-line)",
      "import overprint as _ovp" in _gp and "_ovp.scan(_p)" in _gp)

# ================================== 4b. what the final audit changed in the manuscript =============
_SM = norm(MD("04_supplementary/SUPPLEMENTARY_INFORMATION.md"))
check("\u00a76 STROBE item 8 no longer claims its analyses were planned before the results, and names the refit last",
      "planned and named before the results" not in _ST and "One analysis was added after the primary results" not in _ST
      and "those that bound or extend the primary network were added after the primary analyses (item 9b; Supplementary Methods 3)" in _ST
      and "The last of these added, after the primary results, was the UK-Biobank-free refit" in _ST)
# 28 September 2026: round 11 (triage C5-4: the preamble called the criteria an analysis plan, and "deposited",
# though no released deposit before v1.2.4 holds them) reworded the preamble and 9b. The preamble no longer
# excepts the criteria from "no protocol or analysis plan was deposited"; both now say the criteria were recorded
# before the refit, after the univariable estimates were known. The successor is asserted; the two retired
# clauses must be absent now and present in the frozen v4.6 checklist, so the refusal is not vacuous.
_ST46 = norm(MD46.get("02_cover_declarations/STROBE_MR_CHECKLIST.md", ""))
_PRE_R10 = "no protocol or analysis plan was deposited beyond the three stability criteria of the post-hoc UK-Biobank-free refit (item 8)"
_9B_R10 = "The three stability criteria of the post-hoc UK-Biobank-free refit were written down before that refit was run"
check("\u00a76 the STROBE preamble and 9b say when the refit's criteria were recorded, and no longer except them as deposited",
      "no protocol or analysis plan was registered, so the primary, secondary and exploratory claim hierarchy" in _ST
      and "the three stability criteria of the post-hoc UK-Biobank-free refit were recorded before that refit was run, "
          "after the univariable UK-Biobank-free estimates were known (item 8)" in _ST
      and "no protocol or analysis plan was deposited, so" not in _ST   # midpoint audit (2026-09-28): "registered"
      and "The three stability criteria of the post-hoc UK-Biobank-free refit were recorded before that refit was run, "
          "after the univariable UK-Biobank-free estimates were known" in _ST
      and "were not independently time-stamped (item 8)" in _ST
      and _PRE_R10 not in _ST and _9B_R10 not in _ST and _PRE_R10 in _ST46 and _9B_R10 in _ST46)
_tag_files = _git("ls-tree", "-r", "--name-only", _TAG).split("\n")
check(f"§6 the letter's round-11 note: release {_TAG} does not hold the criteria file, which the deposit folder does",
      len(_tag_files) > 100 and not any(f.endswith("mvmr_hf_noukb_PRESPEC.txt") for f in _tag_files)
      and os.path.isfile(os.path.join(REPO, "code", "results", "mvmr_hf_noukb_PRESPEC.txt"))
      and "the preamble no longer excepts them as deposited, because release v1.2.3 does not hold them" in LETN)
check("\u00a76 the Methods say the refit is post hoc, and Supplementary Methods 3 lists the bounding analyses",
      "The refit was added after the primary results, and its criteria were set after the univariable UK-Biobank-free estimates were known." in _M
      # final check (2026-09-25): "the last of them added" named a refit the list does not contain
      and "the last analysis added was the UK-Biobank-free refit of the headline heart-failure model" in _SM)
check("\u00a76 'removes UK Biobank overlap' in the Discussion and STROBE 10d (the exposure GWAS still contain it)",
      "removes UK Biobank overlap from every pair whose outcome it replaces" in _D
      and "removes UK Biobank overlap from every pair whose outcome it replaces" in _ST
      and "removes UK Biobank from every pair" not in _D + _ST)
_arrow = sorted(k for k, v in TEXTS.items() if not k.endswith(".pdf")
                and re.search(r"(?:^|[\s(\[])\u2192(?=[^\s\u2192])", v, flags=re.M))
check("\u00a76 no arrow without a left operand on any text surface (was '\u2192BMI' in seven places)", not _arrow, f"{_arrow}")
check("\u00a76 the Methods no longer describe an S1 of instrument counts or a 'synthesis panel' of three grades",
      "estimability matrix reporting instrument counts" not in _M and "synthesis panel prints" not in _M
      and "per-pair instrument counts are given in Supplementary Table S2" in _M)
# m-13: the UK-Biobank-free T2D constant is the full meta-analysis minus UK Biobank (Mahajan 2018, Supp. Table 1)
_x35 = io.open(os.path.join(SCR, "35_sensitivity_noukb_extract.py"), encoding="utf-8").read()
_nm_c = int(re.search(r"^N_MAHAJAN = (\d+)", _x35, flags=re.M).group(1))
check("\u00a76 N_MAHAJAN is the no-UK-Biobank total (74,124 + 824,006 \u2212 19,119 \u2212 423,698) and S1 prints it",
      _nm_c == 74124 + 824006 - 19119 - 423698 and f"{_nm_c:,} total" in MD("04_supplementary/Supplementary_Tables.xlsx"),
      f"{_nm_c}")
_hf = _nu[("HF", "T2D", "Mahajan")]
check("\u00a76 the one Steiger call the correction changes: HF\u2192T2D against Mahajan is now direction-correct, and "
      "not Bonferroni-significant (so in no staging network)",
      _hf["steiger_correct"] == "TRUE" and float(_hf["ivw_p"]) >= _BONF)
_sumtxt = io.open(os.path.join(RES, "sensitivity_noukb_summary.txt"), encoding="utf-8").read()
check("\u00a76 the rebuilt staging concordances the manuscript prints are unchanged (0.960, 0.913)",
      "0.960" in _sumtxt and "0.913" in _sumtxt and "0.960 against the UK-Biobank-free set and 0.913 against FinnGen" in _R)
_dev = io.open(os.path.join(RES, "mvmr_hf_noukb_DEVIATIONS.txt"), encoding="utf-8").read()
_m65 = io.open(os.path.join(SCR, "65_mediation_covariance_sensitivity.py"), encoding="utf-8").read()
# the draw count USED is read from script 65 and must be the one the note says the run used; "200,000 draws"
# also occurs in the note's description of script 65, so a bare substring test passed a wrong claim (R10 ladder)
_nd65 = int(re.search(r"^NDRAW = ([\d_]+)", _m65, flags=re.M).group(1).replace("_", ""))
_sd65 = int(re.search(r"^SEED = (\d+)", _m65, flags=re.M).group(1))
check("\u00a73 the deviation note's draw count is script 65's, which 80c reuses, and the plan is left as written",
      "M65.mc(" in io.open(os.path.join(SCR, "80c_mediation_noukb.py"), encoding="utf-8").read()
      and f"so it ran with {_nd65:,} draws and seed {_sd65}" in _dev
      and "100,000 draws, seed 12345 (as scripts 49/65)" in _pre_t
      and "mvmr_hf_noukb_DEVIATIONS.txt" in LETN
      and os.path.isfile(os.path.join(REPO, "code", "results", "mvmr_hf_noukb_DEVIATIONS.txt")))

# ================================== 6. the midpoint audit =========================================
_mj = json.load(io.open(MID, encoding="utf-8"))
_nlens = len(_mj["lenses"])
_nfind = sum(len(L["audit"]["findings"]) for L in _mj["lenses"])
_nstand = sum(1 for L in _mj["lenses"] for v in (L["refute"] or {}).get("verdicts", []) if v["stands"])
_cr = _mj["critic"]
_nC = len(set(re.findall(r"\*\*(C\d+)\.", _cr)))
_nM = len(set(re.findall(r"\*\*(M\d+)\.", _cr)))
_WN = {14: "fourteen", 6: "six"}
check("\u00a76 the audit's agent and lens counts are the saved run's",
      f"{_WN.get(2 * _nlens + 2)} agents audited the v4.6 changes over {_WN.get(_nlens)} lenses" in LETN,
      f"{2 * _nlens + 2} agents, {_nlens} lenses")
check("\u00a76 findings and standing are the saved run's",
      f"They returned {_nfind} findings, {_nstand} standing" in LETN, f"{_nfind}/{_nstand}")
check("\u00a76 the critic's BLOCKER/MAJOR/MINOR split is the saved run's (C1 blocker, C2.. major, M.. minor)",
      _nC == 8 and "one BLOCKER, seven MAJOR and twenty-two MINOR" in LETN and _nM == 22, f"C={_nC} M={_nM}")
# every row of the midpoint table names a finding the saved critic actually made
_ids6 = [re.match(r"\| ((?:C|M)\d+)\b", l) for l in _rows6]
_known = set(re.findall(r"\*\*((?:C|M)\d+)\.", _cr))
check("\u00a76 every midpoint-table row cites a finding ID the saved critic made",
      all(_ids6) and {m.group(1) for m in _ids6} <= _known, f"{[l[:12] for l, m in zip(_rows6, _ids6) if not m]}")
# the final audit, from its saved output
_fj = json.load(io.open(FIN, encoding="utf-8"))
_fl = len(_fj["lenses"])
_ff = sum(len(L["audit"]["findings"]) for L in _fj["lenses"])
_fs = sum(1 for L in _fj["lenses"] if L.get("refute") for v in L["refute"]["verdicts"] if v["stands"])
_fM = len(set(re.findall(r"\*\*(M-\d+)\.", _fj["critic"])))
_fm = len(set(re.findall(r"\*\*(m-\d+)\.", _fj["critic"])))
_WN2 = {3: "three", 4: "four", 9: "nine", 23: "twenty-three"}
check("\u00a76 the final audit's agents, lenses, findings, standing and MAJOR/MINOR split are the saved run's",
      f"{_WN2.get(2 * _fl + 1)} agents audited the result over {_WN2.get(_fl)} lenses" in LETN
      and f"They returned {_ff} findings, {_fs} standing" in LETN
      and f"{_WN2.get(_fM)} MAJOR and {_WN2.get(_fm)} MINOR" in LETN,
      f"{2 * _fl + 1} agents, {_fl} lenses, {_ff}/{_fs}, M={_fM} m={_fm}")

# ================================== 7. quotations =================================================
_quotes = [q.strip() for q in re.findall(r"^>\s?(.+)$", LET, flags=re.M)]
_allmd = norm("\n".join(v for k, v in SURF.items() if k.endswith(".md")))
_miss = [q[:60] for q in _quotes if norm(q) not in _allmd]
check(f"\u00a77 every '> ' quotation ({len(_quotes)}) occurs verbatim in a shipped .md", _quotes and not _miss, f"{_miss}")

# ================================== 8. retired wording: absent now, present before ===============
RETIRED = ["beyond chance", "clears chance", "biological directions", "bidirectional causal network",
           "every random seed", "0.245\u20130.295", "8.9% acceptance", "fully independent", "one fragile edge",
           "size of that split", "Most forward", "replicate individually", "Four further edges replicated",
           "organising feature of the cardiovascular", "acts on heart failure", "Coronary disease acts on",
           "FinnGen (independent)", "exposure-side overlap",
           # final audit
           "planned and named before the results", " \u2192BMI", "estimability matrix reporting instrument counts",
           "synthesis panel prints", "not shipped; see the source-data manifest",
           # author-requested revisions, 25 September: nothing time-stamps the ledger's or the negative
           # control's timing; Figure 1d's null mean; the S7c note that sat on the '58' label
           "pre-specified", "chance (0.5)", "F = 10 (weak-instrument threshold)",
           # author decisions later on 25 September: the abstract opener, and notes that left the panels
           "network's organising feature", "1,980 labellings)", "comparable-scale edges only"]
for _ph in RETIRED:
    _now = sorted(k for k, v in TEXTS.items() if _ph in v)
    _then = sorted(k for k, v in SURF45.items() if not k.startswith("05_source_data") and _ph in v)
    check(f"\u00a78 retired: '{_ph}' is on no shipped surface, and was on one in v4.5", not _now and bool(_then),
          f"now={_now[:3]} then={len(_then)}")

# ================================== 6. author-requested revisions (25 September) =================
_ps = sorted(k for k, v in TEXTS.items() if re.search(r"pre[-\u2010\u2011 ]?specified", v, flags=re.I))
check("\u00a76 'pre-specified' in any spelling or case is on no shipped text surface", not _ps, f"{_ps[:3]}")
check("\u00a76 Figure 1d labels the label-permutation mean 'null mean (0.5)'",
      "null mean (0.5)" in norm(MD("03_main_figures/Figure1.pdf")))
_s7 = "The dashed line marks F = 10, the conventional weak-instrument threshold."
check("\u00a76 the S7 legend says what S7c's dashed line marks (.md and .docx), and the figure labels it 'F = 10'",
      all(_s7 in norm(MD(f"04_supplementary/SUPPLEMENTARY_INFORMATION.{x}")) for x in ("md", "docx"))
      and "F = 10" in MD("04_supplementary/SupplFig7.pdf"))
import overprint as _ovp                                                        # noqa: E402
_small, _nscr, _nfig = [], 0, 0
for _p in sorted(glob.glob(os.path.join(PKG, "0[34]_*", "*.pdf"))):
    _d = fitz.open(_p)
    _b, _s = _ovp.below_floor(_d[0])
    _d.close()
    _nfig += 1
    _nscr += len(_s)
    _small += [f"{os.path.basename(_p)}: {x}" for x in _b]
check("\u00a76 no text below 6 pt in any of the 12 figure PDFs (plotmath exponents and subscripts exempt)",
      _nfig == 12 and not _small and _nscr > 0, f"figures={_nfig} scripts={_nscr} small={_small[:3]}")

# ================================== 8. staleness of the generated tables ==========================
_mt = os.path.getmtime
_xl = os.path.join(BASE, "manuscript", "Supplementary_Tables.xlsx")
for _out, _ins in ((os.path.join(FIG, "TABLES.md"), ["build_tables.py", "mvmr_hf_noukb.csv"]),
                   (_xl, ["build_supp_tables.py", "mvmr_hf_noukb.csv", "mediation_noukb.csv",
                          "sensitivity_noukb_edges.csv", "koges_triangulation.csv"]),
                   (os.path.join(FIG, "RESEARCH_INSIGHTS.md"), ["build_research_insights.py"]),
                   (os.path.join(RES, "mediation_noukb.csv"), ["80c_mediation_noukb.py", "mvmr_hf_noukb.csv"]),
                   (os.path.join(RES, "mvmr_hf_noukb.csv"), ["80b_mvmr_hf_noukb.R"])):
    _paths = [os.path.join(SCR, x) if x.endswith((".py", ".R")) else os.path.join(RES, x) for x in _ins]
    _stale = [os.path.basename(p) for p in _paths if _mt(p) > _mt(_out) + 1]
    check(f"\u00a78 {os.path.basename(_out)} post-dates what it is generated from", not _stale, f"older than {_stale}")
_md5 = lambda p: __import__("hashlib").md5(open(p, "rb").read()).hexdigest()
check("\u00a78 the shipped workbook is the built one", _md5(_xl) == _md5(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx")))

# ================================== 9. the ladders, measured ======================================
_lad = json.load(io.open(LAD, encoding="utf-8")) if os.path.exists(LAD) else {}
_IN_LADDER = bool(os.environ.get("CKM_R10_IN_LADDER"))       # the ladder cannot check the result it is producing
if _IN_LADDER:
    print("  --   \u00a79 ladder rows not checked: this run is a rung of the R10 ladder itself")
check("\u00a79 the two ladders' LADDER-JSON lines are saved (r10_triage/ladders.json)",
      _IN_LADDER or set(_lad) >= {"r7", "r10"}, f"{sorted(_lad)}")
for _nm_l, _key in (() if _IN_LADDER else (("R7", "r7"), ("R10", "r10"))):
    _j = _lad.get(_key, {"tripped": -1, "rungs": 0, "misses": ["absent"], "control_green": False})
    check(f"\u00a79 the letter's {_nm_l} ladder row is the saved LADDER-JSON (all rungs trip, none missed or refused)",
          f"| {_nm_l} mutation ladder | {_j['tripped']} / {_j['rungs']} rungs trip the check they name; 0 missed |" in LET
          and _j["tripped"] == _j["rungs"] and not _j["misses"] and not _j.get("orphans") and _j["control_green"],
          f"{_j['tripped']}/{_j['rungs']} misses={len(_j['misses'])}")
# Re-pointed (2026-09-28): round 11 edited the r7 mutation script after round 10's ladder ran, so round 10's
# record (r10_triage/ladders.json) can no longer name the current script, and this check could not pass again. That
# record still backs this letter's own ladder rows, checked above. Whether the R7 ladder ran against the current
# script is now read from round 11's record, whose R7 entry the ladder printed itself. A missing record is a
# failure, not a skip: it is written once the R7 and R11 ladders have run.
LAD11 = os.path.join(BASE, "r11_triage", "ladders.json")
_lad11 = json.load(io.open(LAD11, encoding="utf-8")) if os.path.isfile(LAD11) else None
_r7mut_md5 = __import__("hashlib").md5(open(os.path.join(SCR, "verify_rebuttal_r7_mutations.py"), "rb").read()).hexdigest()
check("\u00a79 the latest saved R7 ladder (round 11's record, r11_triage/ladders.json) ran against the current r7 "
      "mutation script (not an older copy)",
      _IN_LADDER or (_lad11 is not None and (_lad11.get("r7") or {}).get("script_md5") == _r7mut_md5),
      f"MISSING {os.path.relpath(LAD11, BASE).replace(os.sep, '/')}: run the R7 and R11 ladders and save their LADDER-JSON lines"
      if _lad11 is None else f"saved r7 script_md5={(_lad11.get('r7') or {}).get('script_md5')} current={_r7mut_md5}")

# m-23: the frozen v4.5 baseline that r7, r9b and this verifier read is intact
_man45 = io.open(os.path.join(PKG45, "MANIFEST_checksums.txt"), encoding="utf-8").read()
_mrows = [(m.group(3), m.group(1), int(m.group(2))) for m in
          re.finditer(r"^([0-9a-f]{32})\s+(\d+)\s+(\S.*?)\s*$", _man45, flags=re.M)]
_md5f = lambda p: __import__("hashlib").md5(open(p, "rb").read()).hexdigest()
_bad45 = [f for f, h, n in _mrows if not os.path.isfile(os.path.join(PKG45, f))
          or os.path.getsize(os.path.join(PKG45, f)) != n or _md5f(os.path.join(PKG45, f)) != h]
check(f"\u00a78 the frozen v4.5 package matches its own manifest ({len(_mrows)} rows)", len(_mrows) > 90 and not _bad45,
      f"{len(_mrows)} rows; mismatched {_bad45[:3]}")
# 28 September 2026: the historical checks read v4.6, so it must be the v4.6 that was cut (same test as v4.5)
_man46 = io.open(os.path.join(PKG46, "MANIFEST_checksums.txt"), encoding="utf-8").read()
_mrows46 = [(m.group(3), m.group(1), int(m.group(2))) for m in
            re.finditer(r"^([0-9a-f]{32})\s+(\d+)\s+(\S.*?)\s*$", _man46, flags=re.M)]
_bad46 = [f for f, h, n in _mrows46 if not os.path.isfile(os.path.join(PKG46, f))
          or os.path.getsize(os.path.join(PKG46, f)) != n or _md5f(os.path.join(PKG46, f)) != h]
check(f"\u00a78 the frozen v4.6 package matches its own manifest ({len(_mrows46)} rows)",
      "submission package v4.6" in _man46 and len(_mrows46) > 90 and not _bad46,
      f"{len(_mrows46)} rows; mismatched {_bad46[:3]}")

# ================================== 9. the suite and the letters ==================================
_va = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
# 28 September 2026: a dated verification table states the suite as it stood THEN. Round 11's verifier joined SUITE
# afterwards, so it is filtered out of this count, as r8 and r9b already do. _LATER only filters.
_LATER = {"verify_rebuttal_r11.py"}
_n_suite = len([s for s in re.findall(r'\("([A-Za-z0-9_]+\.py)"', re.search(r"^SUITE = \[(.*?)^\]", _va, re.S | re.M).group(1))
                if s not in _LATER])
check("\u00a79 this verifier is in the suite, and the letter's suite size is verify_all's",
      "verify_rebuttal_r10.py" in _va and "`verify_all.py` (13 scripts) | 13 / 13 green" in LETN and _n_suite == 13,
      f"suite={_n_suite}")
for _l in ("R2", "R3", "R7", "R8"):
    _t = io.open(os.path.join(BASE, f"RESPONSE_TO_INTERNAL_REVIEW_{_l}.md"), encoding="utf-8").read()
    check(f"\u00a78 {_l} carries its dated round-10 note(s)", "Round 10 note" in _t or "[round 10" in _t or "Round 10 (24 September 2026)" in _t)

# 28 September 2026: the dated notes this letter gained when round 11 superseded what it says are claims too
_open11 = "Adiposity retained conditional associations with coronary artery disease (CAD), heart failure (HF) and stroke;"
check("\u00a78 the letter's round-11 note on the Abstract quotes the live opener and the live count",
      _open11 in norm(_absrc) and _open11 in LETN and _OPEN_NOW not in _absrc
      and f"the Abstract stays at {_shipped_words} words by this verifier's count" in LETN, f"{_shipped_words}")
_rel = {x: MD(x) for x in ("01_manuscript/METHODS.md", "02_cover_declarations/COVER_LETTER.md",
                           "02_cover_declarations/DECLARATIONS.md", "02_cover_declarations/STROBE_MR_CHECKLIST.md")}
check("\u00a78 the letter's round-11 note on the deposit: the four statements name release v1.2.4, and the release is open",
      all("release v1.2.4" in v and "v1.2.3" not in v for v in _rel.values())
      and "round 11 names release v1.2.4 in the Methods, cover letter, Declarations and STROBE" in LETN
      and "Deposit release" in _open, f"{[k for k, v in _rel.items() if 'release v1.2.4' not in v or 'v1.2.3' in v]}")
# the cohort is matched by the build's own pattern (lib_package.TWB_ANY_RX: the name, or TWB as a label), over every
# journal-facing surface: the text readers' surfaces, the source-data CSVs, and the CSVs inside Source_Data.zip
_twb_now = sorted(k for k, v in SURF.items() if re.match(r"0[1-5]_", k) and _LP.TWB_ANY_RX.search(v))
_twb_now += sorted(os.path.relpath(p, PKG).replace("\\", "/") for p in glob.glob(os.path.join(PKG, "05_source_data", "*.csv"))
                   if _LP.TWB_ANY_RX.search(io.open(p, encoding="utf-8", errors="replace").read()))
_zips = glob.glob(os.path.join(PKG, "0[1-5]_*", "*.zip"))
for _zp in _zips:
    with zipfile.ZipFile(_zp) as _z:
        _twb_now += [f"{os.path.basename(_zp)}:{n}" for n in _z.namelist() if n.endswith((".csv", ".md", ".txt"))
                     and _LP.TWB_ANY_RX.search(_z.read(n).decode("utf-8", "replace"))]
_twb45 = sorted(k for k, v in SURF45.items() if re.match(r"0[1-5]_", k) and _LP.TWB_ANY_RX.search(v))
_twb_rd = [s for s in re.split(r"(?<=[.;])\s+", norm(MD("README_SUBMISSION.md"))) if _LP.TWB_ANY_RX.search(s)]
check("\u00a78 the letter's round-11 note on the Taiwan Biobank comparator: on no journal-facing file now, on some in v4.5, "
      "and the README names it only as not reported",
      not _LP.INCLUDE_TWB and len(_zips) == 1 and not _twb_now and bool(_twb45) and all("not report" in s for s in _twb_rd)
      and "round 11 removed the Taiwan Biobank comparator from S8 and every journal-facing file" in LETN,
      f"now={_twb_now[:3]} v4.5={len(_twb45)} readme={_twb_rd[:1]}")

# ================================== Appendix. the change register =================================
_reg = {}
_appm = re.search(r"^## Appendix\. Change register.*", LET, flags=re.M | re.S)
check("§A the letter carries a change register", _appm is not None)
for _line in (_appm.group(0).split("\n") if _appm else []):
    _m = re.match(r"^- `([A-Z_]+\.md)`: (.*)$", _line)
    if _m:
        _reg[_m.group(1)] = re.findall(r"\u00ab(.+?)\u00bb", _m.group(2)) + (["<build date>"] if "the build date" in _m.group(2) else [])


def _paras(t):
    """Units of change: paragraphs, except that every pipe-table ROW is a unit of its own (final audit M-3: a
    whole table was one paragraph, so one anchor anywhere in Table 1 or the STROBE checklist excused any row)."""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    out = []
    for p in re.split(r"\n\s*\n", t):
        if not p.strip():
            continue
        lines = [l for l in p.split("\n") if l.strip()]
        if lines and all(l.lstrip().startswith("|") for l in lines):
            out += [re.sub(r"\s+", " ", l).strip() for l in lines if not re.fullmatch(r"\s*\|[-:| ]+\|\s*", l)]
        else:
            out.append(re.sub(r"\s+", " ", p).strip())
    return out


import difflib                                                                # noqa: E402


def _changed_spans(old, new):
    """Character spans of norm(new) that differ from norm(old), at word level."""
    a, b = norm(old).split(" "), norm(new).split(" ")
    starts, pos = [], 0
    for w in b:
        starts.append(pos)
        pos += len(w) + 1
    spans = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("replace", "insert") and j2 > j1:
            spans.append((starts[j1], starts[j2 - 1] + len(b[j2 - 1])))
        elif op == "delete" and j1 < len(b):
            spans.append((starts[j1], starts[j1] + len(b[j1])))
    return spans


# 28 September 2026: the register describes round 10's edit, v4.5 -> v4.6. Diffed against the live package it
# also saw round 11's deliberate changes (v4.6 -> v4.7: references renumbered, the Taiwan Biobank comparator
# removed, the reworded Abstract, Methods and STROBE), which this letter does not describe. It now diffs the frozen
# v4.6 package, whose integrity is asserted against its own manifest above.
_unnamed, _deleted, _changed_files = [], [], set()
for _k in sorted(k for k in MD46 if re.match(r"0[1-4]_", k)):
    _o, _n = _paras(SURF45.get(_k, "")), _paras(MD46[_k])
    _f = _k.split("/")[-1]
    _anchors = _reg.get(_f, [])
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, _o, _n, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        _changed_files.add(_f)
        if op == "delete":
            _deleted += [f"{_f}: {x[:60]}" for x in _o[i1:i2]]
            continue
        for j in range(j1, j2):
            _p = _n[j]
            if "<build date>" in _anchors and re.fullmatch(r"[A-Z][a-z]+ \d{1,2}, \d{4}", _p):
                continue
            # the most similar old unit in the block is this unit's predecessor; an insert has none
            _prev = max(_o[i1:i2], key=lambda x: difflib.SequenceMatcher(None, x, _p).ratio(), default=None)
            _spans = _changed_spans(_prev, _p) if _prev is not None else [(0, len(norm(_p)))]
            _np = norm(_p)
            _hit = any(s <= m.start() < e or m.start() <= s < m.end()
                       for a in _anchors if a != "<build date>"
                       for m in re.finditer(re.escape(a), _np) for s, e in _spans)
            if not _hit:
                _unnamed.append(f"{_f}: {_p[:70]}")
check("\u00a7A every changed manuscript paragraph and table row (v4.5 -> v4.6) carries a register anchor inside its changed words",
      not _unnamed, f"{len(_unnamed)}: {_unnamed[:4]}")
check("\u00a7A no paragraph or table row was deleted without the register naming it",
      all(any(a in d for a in _reg.get(d.split(":")[0], [])) for d in _deleted), f"{_deleted[:3]}")
check("\u00a7A the register names no file that did not change", set(_reg) <= _changed_files, f"{set(_reg) - _changed_files}")

print(f"\nRESULT: {len(OK)} verified, {len(BAD)} FAILED")
if BAD:
    print("FAILED CHECKS:")
    for b in BAD:
        print("  -", b)
print("\nNOT MACHINE-CHECKED HERE (stated so that silence is not read as verification):")
print("  - Word page counts and the Word abstract count: verify_rebuttal_r7.py measures them in Microsoft Word")
print("  - the R7 and R10 mutation ladders are run standalone; this verifier checks the letter against their saved")
print("    LADDER-JSON (r10_triage/ladders.json; the R7 script's currency from r11_triage/ladders.json), which is")
print("    copied from each run's last line, not re-derived here")
print("  - editorial judgements: that an adaptation's wording is the better one")
sys.exit(1 if BAD else 0)
