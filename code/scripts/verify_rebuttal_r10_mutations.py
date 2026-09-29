# -*- coding: utf-8 -*-
"""Mutation ladder for verify_rebuttal_r10.py: does each check FAIL when the defect it names is present?

A check that has only ever been seen green proves nothing. Each rung copies the package, the result files
and the letter into a scratch folder, injects ONE defect there, runs verify_rebuttal_r10.py against the copies
(CKM_R10_PKG / CKM_R10_RES / CKM_R10_LETTER), and requires the check the rung NAMES to go red. Checks whose
label embeds a derived value are matched on the label's fixed prefix. The unmutated copy is run first as the
control and must be fully green; a mutation whose target is missing or not unique REFUSES rather than
reporting a miss. The real tree is never written.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r10_mutations.py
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

import csv, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
import docx                                                                      # noqa: E402
import openpyxl                                                                  # noqa: E402

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
VER = os.path.join(SCR, "verify_rebuttal_r10.py")
_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
R_PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
R_PKG45 = os.path.join(ROOT, "submission package v4.5")
R_PKG46 = os.path.join(ROOT, "submission package v4.6")    # 28 September 2026: the register and item 10 read it
R_RES = os.path.join(BASE, "results")
R_LET = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R10.md")

WORK = tempfile.mkdtemp(prefix="r10mut_")
PKG, RES, LET = os.path.join(WORK, "pkg"), os.path.join(WORK, "results"), os.path.join(WORK, "letter.md")
PKG45 = os.path.join(WORK, "pkg45")
PKG46 = os.path.join(WORK, "pkg46")
shutil.copytree(R_PKG, PKG)                  # copy2: mtimes preserved, so the staleness checks see the real order
shutil.copytree(R_RES, RES)
shutil.copytree(R_PKG45, PKG45)              # the frozen baseline, so its integrity check can be mutated too
# 28 September 2026: the verifier's historical checks (the v4.5 -> v4.6 register, item 10's count) read the frozen
# v4.6 package, so the register rungs mutate this copy of it rather than the live package
shutil.copytree(R_PKG46, PKG46)
shutil.copy2(R_LET, LET)
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "CKM_R10_PKG": PKG, "CKM_R10_RES": RES, "CKM_R10_LETTER": LET,
       "CKM_R10_PKG45": PKG45, "CKM_R10_PKG46": PKG46, "CKM_R10_IN_LADDER": "1"}


class Refuse(Exception):
    pass


def run():
    r = subprocess.run([sys.executable, VER], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    out = (r.stdout or "") + (r.stderr or "")
    failed = re.findall(r"^\s+\u2717 FAIL\s+(.*?)\s*(?:\[.*)?$", out, flags=re.M)
    m = re.search(r"RESULT: (\d+) verified, (\d+) FAILED", out)
    return failed, m, out


def swap_text(path, old, new):
    t = io.open(path, encoding="utf-8").read()
    if t.count(old) != 1:
        raise Refuse(f"target occurs {t.count(old)}x in {os.path.basename(path)}: {old[:50]!r}")
    io.open(path, "w", encoding="utf-8", newline="").write(t.replace(old, new))


def swap_docx(path, old, new):
    d = docx.Document(path)
    hits = [p for p in d.paragraphs if old in p.text]
    if len(hits) != 1:
        raise Refuse(f"docx target occurs in {len(hits)} paragraphs: {old[:50]!r}")
    p = hits[0]
    full = p.text.replace(old, new)
    for i, r in enumerate(p.runs):
        r.text = full if i == 0 else ""
    d.save(path)


def csv_edit(path, pred, col, val):
    with io.open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    hit = [r for r in rows if pred(r)]
    if len(hit) != 1:
        raise Refuse(f"{len(hit)} rows match in {os.path.basename(path)}")
    hit[0][col] = val
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)


def csv_drop(path, pred):
    with io.open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    keep = [r for r in rows if not pred(r)]
    if len(keep) == len(rows):
        raise Refuse(f"no rows to drop in {os.path.basename(path)}")
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(keep)


P = lambda rel: os.path.join(PKG, *rel.split("/"))
P46 = lambda rel: os.path.join(PKG46, *rel.split("/"))          # 28 September 2026: the frozen v4.6 copy


def xl_set(sheet, find, col, val):
    """Set one cell of the shipped workbook: the row whose cells contain every value in `find`."""
    path = P("04_supplementary/Supplementary_Tables.xlsx")
    wb = openpyxl.load_workbook(path)
    ws = wb[sheet]
    rows = [r for r in ws.iter_rows() if all(any(c.value == f for c in r) for f in find)]
    if len(rows) != 1:
        raise Refuse(f"{len(rows)} {sheet} rows match {find}")
    rows[0][col].value = val
    wb.save(path)


def xl_sub(sheet, old, new):
    path = P("04_supplementary/Supplementary_Tables.xlsx")
    wb = openpyxl.load_workbook(path)
    hits = [c for r in wb[sheet].iter_rows() for c in r if isinstance(c.value, str) and old in c.value]
    if len(hits) != 1:
        raise Refuse(f"{len(hits)} {sheet} cells contain {old!r}")
    hits[0].value = hits[0].value.replace(old, new)
    wb.save(path)


def drop_para(rel, start):
    """Delete the one paragraph of a v4.6 .md that starts with `start` (28 September 2026: the register's package)."""
    path = P46(rel)
    t = io.open(path, encoding="utf-8").read()
    paras = re.split(r"(\n\s*\n)", t)
    hit = [i for i, x in enumerate(paras) if x.lstrip().startswith(start)]
    if len(hit) != 1:
        raise Refuse(f"{len(hit)} paragraphs of {rel} start with {start!r}")
    del paras[hit[0]:hit[0] + 2]
    io.open(path, "w", encoding="utf-8", newline="").write("".join(paras))
S = "\u00a7"
RUNGS = [
    (S + "3 refit numbers vs source, Results .md AND manuscript .docx: not-mediated shares",
     "the result file's HERMES-noUKB mediated share moves (22.54 -> 29.00); the prose does not",
     lambda: csv_edit(os.path.join(RES, "mediation_noukb.csv"),
                      lambda r: r["source"] == "HERMESnoUKB" and r["spec"] == "primary" and r["exposure"] == "BMI", "pm_product", "29.00")),
    (S + "3 refit numbers vs source, Results .md AND manuscript .docx: not-mediated shares",
     "the Results .md drifts from its .docx twin (77% -> 76%)",
     lambda: swap_text(P("01_manuscript/RESULTS.md"), "77% and 84% of the BMI", "76% and 84% of the BMI")),
    (S + "3 refit numbers vs source, Results .md AND manuscript .docx: instrument counts",
     "the manuscript .docx alone carries a wrong FinnGen instrument count",
     lambda: swap_docx(P("01_manuscript/CKM_Paper4_manuscript.docx"), "(285; 283 in FinnGen)", "(285; 284 in FinnGen)")),
    (S + "3 refit numbers vs source, Table 1 .md AND .docx",
     "Table 1's refit cell drifts in the .md",
     lambda: swap_text(P("01_manuscript/TABLES.md"), "+0.41 and +0.42 against", "+0.40 and +0.42 against")),
    (S + "3 all three stability criteria hold in both sources",
     "the FinnGen BMI direct effect loses its CI above zero",
     lambda: csv_edit(os.path.join(RES, "mvmr_hf_noukb.csv"), lambda r: r["fit"] == "FinnGen" and r["exposure"] == "BMI",
                      "direct_b", "0.05")),
    (S + "8 retired: 'biological directions'",
     "the retired Figure 4 title comes back",
     lambda: swap_text(P("01_manuscript/FIGURE_LEGENDS.md"), "shared directional MR signals, uncertain topology.",
                       "shared biological directions, uncertain topology.")),
    (S + "2 item 1: S5 draws exactly HEADLINE minus the eGFR edges",
     "TG->T2D dropped from the S5 panel data",
     lambda: csv_drop(P("05_source_data/suppfig5_source.csv"), lambda r: r["edge"] == "TG -> T2D")),
    (S + "1 items = written + adapted + differently + not adopted",
     "the letter's 'applied as written' tally drifts",
     lambda: swap_text(LET, "| Applied as written | 11 |", "| Applied as written | 12 |")),
    (S + "7 every '> ' quotation",
     "a quotation that occurs in no shipped file",
     lambda: swap_text(LET, "## 8. Checks that had to change", "> A sentence that ships nowhere.\n\n## 8. Checks that had to change")),
    (S + "A every changed manuscript paragraph and table row (v4.5 -> v4.6) carries a register anchor",
     "an unregistered change to the v4.6 Introduction",
     lambda: _intro_word()),
    (S + "4 STROBE 12b states the mixing values derived from S22's source",
     "STROBE 12b reverts to the stale mixing range",
     lambda: swap_text(P("02_cover_declarations/STROBE_MR_CHECKLIST.md"), "(0.252\u20130.283)", "(0.245\u20130.295)")),
    (S + "5 the letter's CAUSE seed spread is the result file's",
     "one seeded refit's z moves in the result file",
     lambda: csv_edit(os.path.join(RES, "cause_cadhf_seed_spread.csv"), lambda r: r["seed"] == "7", "z", "-8.40")),
    (S + "2 item 8: README's open items are AUTHOR_TODO's unchecked items",
     "an open to-do item the README does not list",
     lambda: swap_text(P("_author_todo/AUTHOR_TODO.md"), "## Done, and no longer author decisions",
                       "- [ ] **Extra item.** Something open.\n\n## Done, and no longer author decisions")),
    (S + "2 item 5: Figure 4a key names the label-permutation null",
     "the v4.5 Figure 4 PDF ships again",
     lambda: shutil.copy2(os.path.join(R_PKG45, "03_main_figures", "Figure4.pdf"), P("03_main_figures/Figure4.pdf"))),
    (S + "4 no same-line or cross-line text collision in any of the",
     "the v4.5 Supplementary Figure S5 PDF (fused tick labels) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG45, "04_supplementary", "SupplFig5.pdf"), P("04_supplementary/SupplFig5.pdf"))),
    (S + "2 item 10: the shipped abstract is the Word count section 9 states",
     "one word added to the abstract Conclusions",
     lambda: swap_text(P("01_manuscript/ABSTRACT.md"), "graph-level portability is uncertain.",
                       "graph-level portability is still uncertain.")),
    (S + "2 item 11: 'What is new?' is the three bullets",
     "a Research Insights highlight over 100 characters",
     lambda: swap_text(P("01_manuscript/RESEARCH_INSIGHTS.md"), "not a degree-preserving null.",
                       "not a degree-preserving null of the network topology.")),
    (S + "6 findings and standing are the saved run's",
     "the letter's audit tally drifts",
     lambda: swap_text(LET, "78 standing", "79 standing")),
    # ---- final audit ----
    (S + "4 the S8 weighted-median block row carries the main row's P and",
     "the S8 block row's weighted-median P is another run's (the midpoint defect)",
     lambda: xl_set("S8_triangulation", ["Weighted median", "KoGES_DM\u2192KoGES_BMI"], 5, 3.89e-09)),
    (S + "3 every S12 refit cell checked equals the result files",
     "one S12 refit cell drifts from the result file",
     lambda: xl_set("S12_UKBfree_sensitivity", ["HERMES 2020 without UK Biobank", "BMI"], 3, 0.5)),
    (S + "A every changed manuscript paragraph and table row (v4.5 -> v4.6) carries a register anchor",
     "an unregistered edit to an unchanged v4.6 STROBE row (one table row, not the whole table)",
     lambda: swap_text(P46("02_cover_declarations/STROBE_MR_CHECKLIST.md"), "| **1. Title and abstract** |",
                       "| **1. Title and abstract (revised)** |")),
    (S + "A no paragraph or table row was deleted without the register naming it",
     "an unchanged v4.6 Introduction paragraph deleted",
     lambda: drop_para("01_manuscript/INTRODUCTION.md", "Three related uncertainties remain.")),
    (S + "6 no arrow without a left operand on any text surface",
     "a bare '\u2192BMI' returns to the Discussion",
     lambda: swap_text(P("01_manuscript/DISCUSSION.md"), "The T2D\u2192BMI lean-diabetes edge", "The \u2192BMI lean-diabetes edge")),
    (S + "4 no same-line or cross-line text collision in any of the",
     "the v4.5 Figure 3 PDF (0.27 into Egger; the f tag on its axis title) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG45, "03_main_figures", "Figure3.pdf"), P("03_main_figures/Figure3.pdf"))),
    (S + "6 N_MAHAJAN is the no-UK-Biobank total",
     "S1 prints the old full-meta-analysis effective N",
     lambda: xl_sub("S1_data_sources", "455,313 total", "231,436 total")),
    (S + "6 the one Steiger call the correction changes",
     "HF->T2D against Mahajan reverts to direction-incorrect",
     lambda: csv_edit(os.path.join(RES, "sensitivity_noukb_edges.csv"),
                      lambda r: r["exposure"] == "HF" and r["outcome"] == "T2D" and r["provider"] == "Mahajan",
                      "steiger_correct", "FALSE")),
    (S + "3 the deviation note's draw count is script 65's",
     "the deviation note gives the planned draw count as the one used",
     lambda: swap_text(os.path.join(RES, "mvmr_hf_noukb_DEVIATIONS.txt"), "so it ran with 200,000 draws",
                       "so it ran with 100,000 draws")),
    (S + "3 the T2D-interval limit is true (CSV)",
     "the HERMES-noUKB T2D total moves outside its direct interval",
     lambda: csv_edit(os.path.join(RES, "mediation_noukb.csv"),
                      lambda r: r["source"] == "HERMESnoUKB" and r["spec"] == "primary" and r["exposure"] == "T2D",
                      "total_b", "0.2")),
    (S + "3 'FinnGen smaller for",
     "the Results goes back to counting FinnGen's 13",
     lambda: swap_text(P("01_manuscript/RESULTS.md"), "for 10 of the 11 headline forward edges it covers",
                       "for 12 of the 13 edges it covers")),
    (S + "6 the final audit's agents, lenses, findings, standing",
     "the letter's final-audit tally drifts",
     lambda: swap_text(LET, "They returned 55 findings, 54 standing", "They returned 55 findings, 55 standing")),
    (S + "6 every midpoint-table row cites a finding ID the saved critic made",
     "a midpoint row cites an ID the critic never made",
     lambda: swap_text(LET, "| M14 An r7 mutation rung", "| M99 An r7 mutation rung")),
    (S + "6 STROBE item 8 no longer claims its analyses were planned before the results",
     "STROBE item 8 reverts to 'planned and named before the results'",
     lambda: swap_text(P("02_cover_declarations/STROBE_MR_CHECKLIST.md"),
                       "Methods and Supplementary Methods name each analysis; those that bound or extend the primary "
                       "network were added after the primary analyses (item 9b; Supplementary Methods 3):",
                       "Methods, planned and named before the results:")),
    (S + "8 the frozen v4.5 package matches its own manifest",
     "one file of the frozen v4.5 package is edited",
     lambda: io.open(os.path.join(PKG45, "01_manuscript", "CONCLUSIONS.md"), "a", encoding="utf-8").write(" ")),
    # ---- author-requested revisions, 25 September ----
    (S + "6 'pre-specified' in any spelling or case",
     "'Pre-specified', capitalised, returns to the Methods negative-control sentence",
     lambda: swap_text(P("01_manuscript/METHODS.md"), "designated as a **correlated-marker negative control**",
                       "designated as a **Pre-specified correlated-marker negative control**")),
    (S + "6 Figure 1d labels the label-permutation mean",
     "the v4.5 Figure 1 PDF ('chance (0.5)') ships again",
     lambda: shutil.copy2(os.path.join(R_PKG45, "03_main_figures", "Figure1.pdf"), P("03_main_figures/Figure1.pdf"))),
    (S + "6 the S7 legend says what S7c's dashed line marks",
     "the S7 legend clause is dropped from the Supplementary Information .md",
     lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                       " The dashed line marks F = 10, the conventional weak-instrument threshold.", "")),
    (S + "6 no text below 6 pt in any of the 12 figure PDFs",
     "the v4.5 Figure 2 PDF (node labels at 5.2 pt) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG45, "03_main_figures", "Figure2.pdf"), P("03_main_figures/Figure2.pdf"))),
]


def _intro_word():
    p = P46("01_manuscript/INTRODUCTION.md")          # 28 September 2026: the register diffs v4.5 against v4.6
    t = io.open(p, encoding="utf-8").read()
    m = re.search(r"\n\n([A-Z][^\n]{40,}?)\. ", t)
    if not m:
        raise Refuse("no Introduction sentence to mutate")
    s = m.group(1)
    if t.count(s) != 1:
        raise Refuse("Introduction sentence not unique")
    io.open(p, "w", encoding="utf-8", newline="").write(t.replace(s, s + ", clearly", 1))


def snapshot():
    snap = os.path.join(WORK, "_snap")
    if os.path.exists(snap):
        shutil.rmtree(snap)
    os.makedirs(snap)
    shutil.copytree(PKG, os.path.join(snap, "pkg"))
    shutil.copytree(RES, os.path.join(snap, "results"))
    shutil.copytree(PKG45, os.path.join(snap, "pkg45"))
    shutil.copytree(PKG46, os.path.join(snap, "pkg46"))
    shutil.copy2(LET, os.path.join(snap, "letter.md"))
    return snap


def restore(snap):
    for d, s in ((PKG, "pkg"), (RES, "results"), (PKG45, "pkg45"), (PKG46, "pkg46")):
        shutil.rmtree(d)
        shutil.copytree(os.path.join(snap, s), d)
    shutil.copy2(os.path.join(snap, "letter.md"), LET)


print(f"verify_rebuttal_r10_mutations \u2014 {len(RUNGS)} rungs; scratch {WORK}")
failed, m, out = run()
if failed or not m:
    print("CONTROL NOT GREEN \u2014 the ladder cannot run:")
    print("\n".join(out.split("\n")[-25:]))
    sys.exit(2)
print(f"CONTROL (unmutated copies): {m.group(1)} verified, 0 FAILED\n")
SNAP = snapshot()
trip, miss, refused = 0, [], []
for i, (label, defect, apply) in enumerate(RUNGS, 1):
    try:
        apply()
    except Refuse as e:
        refused.append((label, str(e)))
        print(f"[{i:2d}/{len(RUNGS)}] \u2717 REFUSED  {label}\n          {e}")
        restore(SNAP)
        continue
    failed, m, out = run()
    ok = any(f.startswith(label) for f in failed)
    if ok:
        trip += 1
    else:
        miss.append(label)
    print(f"[{i:2d}/{len(RUNGS)}] {'  TRIPPED' if ok else '\u2717 MISSED '}  {label}\n          defect: {defect}"
          + ("" if ok else f"\n          red instead: {failed[:3]}"))
    restore(SNAP)
shutil.rmtree(WORK, ignore_errors=True)
print(f"\nLADDER: {trip}/{len(RUNGS)} rungs tripped the check they name; {len(miss)} missed; {len(refused)} refused")
print("LADDER-JSON: " + json.dumps({"rungs": len(RUNGS), "tripped": trip, "misses": miss, "refused": [r[0] for r in refused],
                                    "orphans": [], "control_green": True,
                                    "script_md5": hashlib.md5(open(os.path.abspath(__file__), "rb").read()).hexdigest()}))
sys.exit(0 if trip == len(RUNGS) else 1)
