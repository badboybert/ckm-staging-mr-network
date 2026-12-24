# -*- coding: utf-8 -*-
"""Manuscript-level gates for the eBioMedicine package (P3a, 2026-12-23). Every gate has a UNIQUE id (EB-<n>), printed on pass
and fail; uniqueness is asserted. Package-level gates (copy map, folder inventory, appendix PDF, README md5, privacy) are P3b's.

    python -s gate_ebiom.py            # all gates over independent_build/figures + the built manuscript docx
Overrides for the mutation harness (gate_ebiom_mutations.py): CKM_QA_FIG (figures dir, also read by lib_vancouver),
CKM_EBIOM_DOCX (the docx), CKM_EBIOM_ONLY (comma list of ids to run; default all).
Result line: 'EBIOM GATES: <n> PASS, <m> FAIL'.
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

import csv, hashlib, io, os, re, subprocess, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
IB = os.path.dirname(HERE)
P4 = os.path.dirname(IB)
E = os.path.join(P4, "working_notes")
FIG = os.environ.get("CKM_QA_FIG") or os.path.join(IB, "figures")
DOCX = os.environ.get("CKM_EBIOM_DOCX") or os.path.join(IB, "manuscript", "CKM_Paper4_eBioMedicine_manuscript.docx")
ONLY = set(x for x in os.environ.get("CKM_EBIOM_ONLY", "").split(",") if x)
import lib_house_style as HS
import lib_vancouver as VAN
import lib_package as LP
import lib_retired as LR
import docx

RES, IDS = [], set()


def gate(gid, ok, msg):
    assert gid not in IDS, f"duplicate gate id {gid}"
    IDS.add(gid)
    if ONLY and gid not in ONLY:
        return
    RES.append((gid, bool(ok)))
    print(("  ok   " if ok else "  FAIL ") + f"{gid} {msg}")


def rd(name):
    return open(os.path.join(FIG, name), encoding="utf-8").read()


def nc(t):
    return re.sub(r"<!--.*?-->", "", t, flags=re.S)


TITLE_A = ("Pathways linking body mass index to heart failure beyond coronary disease in European and East Asian populations: "
           "a multivariable Mendelian randomisation study")
ORDER = ["Abstract", "Research in context", "Introduction", "Methods", "Results", "Discussion", "Contributors",
         "Declaration of interests", "Acknowledgements", "Data sharing statement", "AI declaration", "References",
         "Figure legends", "Tables"]

D = docx.Document(DOCX)
P = D.paragraphs
H1 = [(i, p.text) for i, p in enumerate(P) if p.style.name == "Heading 1"]
idx = {t: i for i, t in H1}


def span(a, b):
    return P[idx[a] + 1: idx[b]] if a in idx and b in idx else []


def ptext(p, sup=True):
    """Paragraph text from RUNS; a superscript run is kept apart (a citation never joins a number) or dropped."""
    out = []
    for r in p.runs:
        if r.font.superscript:
            if sup:
                out.append("⁣" + r.text + "⁣")
        else:
            out.append(r.text)
    return "".join(out)


print(f"gate_ebiom: figures={FIG} | docx={os.path.basename(DOCX)} ({len(P)} paragraphs, {len(D.tables)} tables)")

# ---------------- EB-1 section order (rule: Section order p6; rule 8 AI declaration at the end)
gate("EB-1", [t for _, t in H1] == ORDER, f"Heading-1 order = the eBioMedicine order ({[t for _, t in H1]})")

# ---------------- EB-2 abstract: five headings, <= 250 words INCLUDING Funding (rule: abstract not exceeding 250 words)
ab = [p.text for p in span("Abstract", "Research in context") if p.text.strip()]
heads = [re.match(r"(\w+)", a).group(1) for a in ab]
words = sum(len(a.split()) for a in ab if not a.startswith("Keywords"))
gate("EB-2", heads[:5] == ["Background", "Methods", "Findings", "Interpretation", "Funding"] and words <= 250,
     f"abstract headings {heads[:5]}, {words} words incl. headings and Funding (limit 250)")
# ---------------- EB-3 keywords 4-6, ONE source
kwl = [a for a in ab if a.startswith("Keywords")]
kws = [k.strip() for k in kwl[0].split(":", 1)[1].split(";")] if kwl else []
ab_md = " ".join(nc(rd("ABSTRACT.md")).split())
src_kw = [k.strip() for k in re.search(r"\*\*Keywords\*\* (.+)$", ab_md).group(1).split(";")]
gate("EB-3", 4 <= len(kws) <= 6 and kws == src_kw and "## Keywords" not in rd("FRONT_MATTER.md"),
     f"{len(kws)} keywords, equal to ABSTRACT.md's line; FRONT_MATTER has no Keywords field")
# ---------------- EB-4 Research in context: three headings, no references
ric = span("Research in context", "Introduction")
ric_heads = [p.text for p in ric if p.runs and p.runs[0].bold and p.text == p.runs[0].text]
ric_txt = " ".join(p.text for p in ric)
ric_md = nc(rd("RESEARCH_IN_CONTEXT.md"))
ric_md_noq = re.sub(r'\("mendelian.*?\)\s*AND.*?\(mediation OR multivariable\)', "", " ".join(ric_md.split()))  # quoted PubMed query exempt
gate("EB-4", ric_heads == ["Evidence before this study", "Added value of this study", "Implications of all the available evidence"]
     and not any(r.font.superscript for p in ric for r in p.runs) and not re.search(r"\[\d", ric_txt)
     and not VAN.CITE_RE.search(re.sub(r"\b(19|20)\d\d\b(?! *[;)])", "", ric_md_noq).replace("22 December 2026", "")),
     f"Research in context headings {ric_heads}; no superscript, bracket or author-date citation")
# ---------------- EB-5 Methods ends with Ethics, Statistics, Role of the funding source (rules p6, 9)
mh2 = [p.text for p in span("Methods", "Results") if p.style.name == "Heading 2"]
gate("EB-5", mh2[-3:] == ["Ethics", "Statistics", "Role of the funding source"], f"last Methods subheadings {mh2[-3:]}")
# ---------------- EB-6 Results subheadings < 100 characters
rh2 = [p.text for p in span("Results", "Discussion") if p.style.name == "Heading 2"]
gate("EB-6", rh2 and max(len(h) for h in rh2) < 100, f"{len(rh2)} Results subheadings, longest {max(len(h) for h in rh2) if rh2 else 0} characters")
# ---------------- EB-7 Discussion has no subheadings; the Conclusions fold is its last paragraph; no Conclusions section
disc = span("Discussion", "Contributors")
last = [p.text for p in disc if p.text.strip()][-1] if disc else ""
gate("EB-7", not any(p.style.name.startswith("Heading") for p in disc) and last.startswith("In summary,")
     and "Future studies should test" not in " ".join(p.text for p in disc) and "Conclusions" not in [t for _, t in H1],
     "Discussion has no subheadings, ends with the folded summary paragraph, no separate Conclusions")

# ---------------- body scope for the transform gates: everything after the title page except the reference list
body_paras = [p for p in P[idx["Abstract"]:idx["References"]]] + [p for p in P[idx["Figure legends"]:]]
cells = [c.paragraphs for t in D.tables for row in t.rows for c in row.cells]
body_paras += [p for cps in cells for p in cps]
# ---------------- EB-8 no surviving ASCII decimal in the docx body except the excluded classes (scope stated)
left = []
for p in body_paras:   # the transform must be a FIXED POINT of the built text: anything it would still convert is a survivor
    t_ = ptext(p)
    if HS.house_style(t_)[0] != t_:
        left += [w for w in re.split(r"\s+", t_) if HS.house_style(w)[0] != w] or [t_[:40]]
gate("EB-8", not left, f"no ASCII decimal survives in {len(body_paras)} body/table/legend paragraphs (scope: .docx body, "
     f"reference list excluded); survivors {left[:6]}")
# ---------------- EB-9 superscript citations: cited set exactly 1..N, never zero; no bracketed number survives (audit M3)
N = len(span("References", "Figure legends"))
cited, brackets = set(), []
for p in P[idx["Abstract"]:idx["References"]] + P[idx["Figure legends"]:]:
    for r in p.runs:
        if r.font.superscript and re.fullmatch(r"[\d,–]+", r.text):
            for part in r.text.split(","):
                a, _, b = part.partition("–")
                cited |= set(range(int(a), int(b or a) + 1))
    brackets += re.findall(r"\[\d+(?:,\d+)*\]", p.text)
gate("EB-9", cited and cited == set(range(1, N + 1)) and not brackets,
     f"{len(cited)} distinct superscript citations = 1..{N} reference entries; bracketed numbers left {brackets[:3]}")
# ---------------- EB-10 md -> docx twin through the INDEPENDENT inverse (audit M4): every number of each md section is in its
# docx section in order, once U+00B7 -> '.', p re-derivations undone by log lookup and superscript runs dropped; counts +-2%.
log = list(csv.reader(open(os.path.join(os.path.dirname(DOCX), "HOUSE_STYLE_LOG.tsv"), encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))[1:]
rederived = {(r[0], r[2]): r[1] for r in log if r[3] == "p-rederived"}
NUM = re.compile(r"(?<![\w.])[−-]?\d+(?:\.\d+)?")
bad10 = []
for sec, a, b in (("INTRODUCTION.md", "Introduction", "Methods"), ("METHODS.md", "Methods", "Results"),
                  ("RESULTS.md", "Results", "Discussion"), ("DISCUSSION.md", "Discussion", "Contributors"),
                  ("RESEARCH_IN_CONTEXT.md", "Research in context", "Introduction")):
    md = VAN.to_vancouver(nc(rd(sec))) if sec in VAN.REWRITE else nc(rd(sec))
    md = re.sub(r"\[\d+(?:,\d+)*\]", " ", md)
    md = re.sub(r"^#+ .*$", "", md, flags=re.M)
    md = md.replace("**", "").replace("*", "")
    dx = "\n".join(ptext(p, sup=False) for p in span(a, b)).replace(HS.MID, ".")
    for (w, new), old in rederived.items():
        if w == sec:
            dx = dx.replace(new, old)
    nm, nd = NUM.findall(md), NUM.findall(dx)
    if nm != nd or not nm:
        import difflib
        dd = [x for x in difflib.ndiff(nm, nd) if x[:1] in "+-"][:6]
        bad10.append(f"{sec}: md {len(nm)} numbers, docx {len(nd)}; first differences {dd}")
    elif abs(len(nd) - len(nm)) > 0.02 * len(nm):
        bad10.append(f"{sec}: count outside +-2%")
gate("EB-10", not bad10, "md/docx number sequences identical through the inverse (5 sections)" + ("; " + " | ".join(bad10) if bad10 else ""))
# ---------------- EB-11 AI declaration verbatim (author decision M11) + the Methods pointer
ship = open(os.path.join(IB, "_pre_p3", "independent_build", "figures", "METHODS.md"), encoding="utf-8").read().splitlines()[85]
fm = rd("FRONT_MATTER.md")
meth = rd("METHODS.md")
aid = [p for p in span("AI declaration", "References") if p.text.strip()]
gate("EB-11", ship.startswith("**Use of large language models.**") and fm.count(ship) == 1 and ship not in meth
     and meth.count("AI-assisted analysis and figure scripting are described in the AI declaration.") == 1
     and len(aid) == 1 and aid[0].text == ship.replace("**", ""),
     "AI paragraph byte-identical to shipped METHODS.md:86 in FRONT_MATTER and the docx; Methods carries only the pointer")
# ---------------- EB-12 Figure 4 label (IR1 A2, reversing M7/M8): the PDF prints Lumbers 2020 (preprint), no Katsoulis; plausible text layer
import fitz
f4 = fitz.open(os.path.join(FIG, "Figure4.pdf"))
t4 = "".join(pg.get_text() for pg in f4)
gate("EB-12", "Lumbers 2020 (preprint)" in t4 and "Katsoulis" not in t4 and 1000 <= len(t4) / len(f4) <= 6000
     and f4.metadata.get("author") == "Bertrand Chin-Ming Tan",
     f"Figure4.pdf: label re-keyed, {len(t4)} chars/page (band 1000-6000), Author set")
# ---------------- EB-13 prior-work claims P1-P7 (lib_prior_work, keyed to Lumbers since IR1) hold on the promoted sources
import lib_prior_work as LPW
src = LPW.load_sources(FIG)
arows = LPW.fig4a_rows(FIG)
miss = []
for cid, f, label, want in [c[:4] for c in LPW.claims(src, arows)]:
    if want is None or LPW.norm(want) not in LPW.norm(nc(rd(f))):
        miss.append(cid)
_k13 = re.findall(r"Katsoulis (?:et al|2020)", " ".join(nc(rd(f)) for f in ("RESULTS.md", "DISCUSSION.md", "FIGURE_LEGENDS.md", "INTRODUCTION.md")))
gate("EB-13", not miss and not _k13,   # IR1 A2: the preprint is cited as Lumbers et al. 2020 (Lumbers RT first); a Katsoulis citation fails
     f"prior-work claims P1-P7 found as derived from fig4_comparators.csv; missing {miss}; Katsoulis citations {len(_k13)}")
# ---------------- EB-14 workbook: one constant, identity check with only the allowed deltas (M9/M10)
r14 = subprocess.run([sys.executable, "-s", os.path.join(HERE, "build_supp_tables_mech.py"), "--check-only", os.environ.get("CKM_EBIOM_WB") or LP.SUPP_TABLES_SRC],
                     capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
stale = []
for f in ("derive_facts.py", "gate_package.py", "build_submission_v1.py", "qa_manuscript.py", "lib_retired.py", "build_submission_package.py"):
    if re.search(r'MAN,\s*"Supplementary_Tables\.xlsx"', open(os.path.join(HERE, f), encoding="utf-8").read()):
        stale.append(f)
gate("EB-14", r14.returncode == 0 and LR.RET_XLSX == LP.SUPP_TABLES_NAME and not stale,
     f"workbook identity_check {'PASS' if r14.returncode == 0 else 'FAIL ' + r14.stderr.strip()[-200:]}; one constant; stale refs {stale}")
# ---------------- EB-15 Title A identical on every P3a surface (S8)
import openpyxl
WB = os.environ.get("CKM_EBIOM_WB") or LP.SUPP_TABLES_SRC
wb = openpyxl.load_workbook(WB, read_only=True)
fmt = " ".join(re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", fm, flags=re.S).group(1).split())
gate("EB-15", fmt == TITLE_A and P[0].text == TITLE_A and D.core_properties.title == TITLE_A
     and wb["Contents"]["A1"].value == TITLE_A + " — Supplementary Tables" and wb.properties.subject == TITLE_A + " — Supplementary Tables",
     "Title A on FRONT_MATTER, docx page 1, docx core title, workbook Contents!A1 and subject")
# ---------------- EB-16 promotion: figures/ equals the working copies (or their documented transform)
if not os.environ.get("CKM_QA_FIG"):
    r16 = subprocess.run([sys.executable, "-s", os.path.join(E, "promote_p3.py"), "--check"], capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    gate("EB-16", r16.returncode == 0, r16.stdout.strip()[-120:] or r16.stderr.strip()[-200:])
else:
    gate("EB-16", True, "skipped on a mutation copy (promotion compares the real figures/)")
# ---------------- EB-17 numbers vs source: the draft checks (abstract, main sections, S24-S26 content)
r17 = []
for s, tok in (("check_abstract_numbers.py", "PASS"), ("check_draft_numbers.py", " 0 failed"), ("check_supp_tables_p2.py", None)):
    r = subprocess.run([sys.executable, "-s", os.path.join(E, s)], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    if r.returncode != 0 or (tok and tok not in r.stdout):
        r17.append(f"{s}: rc={r.returncode} {out[-100:]}")
gate("EB-17", not r17, "check_abstract_numbers, check_draft_numbers and check_supp_tables_p2 pass" + ("; " + "; ".join(r17) if r17 else ""))
# ---------------- EB-18 reference list: Vancouver, at most six authors then et al; the web reference carries its URL
refs = [p.text for p in span("References", "Figure legends")]
over = [r[:60] for r in refs if len(re.split(r",\s(?=[A-Z][A-Za-z'\-]+ [A-Z]{1,3}[,.])", r.split(". ", 1)[1].split(". ", 1)[0])) > 7 and "et al" not in r]
nea = [r for r in refs if "Neale Lab. UK Biobank GWAS results" in r]
gate("EB-18", refs and all(re.match(rf"{i}\. ", r) for i, r in enumerate(refs, 1)) and not over and len(nea) == 1
     and "http://www.nealelab.is/uk-biobank" in nea[0] and "doi.org/—" not in " ".join(refs),
     f"{len(refs)} entries numbered 1..N; entries over six authors without et al: {over[:2]}; Neale web reference with URL")
# ---------------- EB-19 Neale: cited in Methods and listed in S1 row 33
ws1 = openpyxl.load_workbook(WB)["S1_data_sources"]
_n19 = next((r for r in range(34, ws1.max_row + 1) if str(ws1.cell(r, 1).value or "").startswith("TPMI and KoGES")), None)   # P3b IR1: five more S1 rows
gate("EB-19", "(Neale 2018)" in meth and ws1["H33"].value == "Neale 2018" and _n19 == ws1.max_row,
     f"Neale cited in Methods; Supplementary Table S1 row 33 carries it; the note is the last row ({_n19})")
# ---------------- EB-20 house-style self-test (excluded classes survive, converted classes convert)
r20 = subprocess.run([sys.executable, "-s", os.environ.get("CKM_HOUSE_LIB", os.path.join(HERE, "lib_house_style.py")), "--self-test"], capture_output=True, text=True, encoding="utf-8")   # round 4: CKM_HOUSE_LIB names a mutated copy
gate("EB-20", r20.returncode == 0 and "PASS" in r20.stdout, r20.stdout.strip())
# ---------------- EB-21 staleness: the docx is newer than every source and builder it is made from
srcs = [os.path.join(FIG, f) for f in ("ABSTRACT.md", "RESEARCH_IN_CONTEXT.md", "INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md",
                                       "FRONT_MATTER.md", "FIGURE_LEGENDS.md", "TABLES.md", "REFERENCES_MASTER.md")]
srcs += [os.path.join(HERE, f) for f in ("build_manuscript_docx.py", "lib_house_style.py", "lib_vancouver.py", "lib_docx.py")]
newer = [os.path.basename(s) for s in srcs if os.path.getmtime(s) > os.path.getmtime(DOCX)]
gate("EB-21", not newer, f"docx newer than its {len(srcs)} sources and builders; newer: {newer}")
# ---------------- EB-22 the shipped v4.11 package is untouched (M1): every file in its MANIFEST_checksums matches
pk = os.environ.get("CKM_EBIOM_V411") or os.path.join(P4, "submission package v4.11")
man = open(os.path.join(pk, "MANIFEST_checksums.txt"), encoding="utf-8").read()
rows22 = re.findall(r"^([0-9a-f]{32})\s+(?:\d+\s+)?\*?(.+?)\s*$", man, flags=re.M)
bad22 = [f for h, f in rows22 if not os.path.exists(os.path.join(pk, f)) or hashlib.md5(open(os.path.join(pk, f), "rb").read()).hexdigest() != h]
walk = sum(len(fs) for _, _, fs in os.walk(pk))
gate("EB-22", rows22 and not bad22, f"submission package v4.11: {len(rows22)} manifest rows verified of {walk} files on disk; mismatches {bad22[:3]}")
# ---------------- EB-23 tables fit the A4 text width
from docx.oxml.ns import qn
# Round 2: Table 1 sits in its own A4 LANDSCAPE section (author decision 2026-12-23), so each table is measured against the
# text width of the LAST section (the Tables section), and that section must be A4 landscape; the body section stays A4 portrait.
sec = D.sections[0]; tsec = D.sections[-1]
tw = (tsec.page_width - tsec.left_margin - tsec.right_margin) / 635
wid = [sum(int(g.get(qn("w:w"))) for g in t._tbl.tblGrid.findall(qn("w:gridCol"))) for t in D.tables]
a4p = abs(sec.page_width - 7560310) < 2000 and abs(sec.page_height - 10692130) < 2000
a4l = len(D.sections) == 2 and abs(tsec.page_width - 10692130) < 2000 and abs(tsec.page_height - 7560310) < 2000
gate("EB-23", a4p and a4l and all(w <= tw + 2 for w in wid), f"body A4 portrait {a4p}; Tables section A4 landscape {a4l} ({len(D.sections)} sections); {len(wid)} table(s) at {wid} twips <= landscape text width {tw:.0f}")
# ---------------- EB-24 metadata (global rule 8)
cp = D.core_properties
gate("EB-24", cp.author == cp.last_modified_by == "Bertrand Chin-Ming Tan" and not cp.comments, "docx author/last-modified Bertrand Chin-Ming Tan, no generator comment")

# ---------------- EB-25..EB-28 Word's own reading (p3_word_readback.py: Word COM, a different reader from python-docx)
import json
RB = os.environ.get("CKM_EBIOM_READBACK") or os.path.join(E, "P3A_WORD_READBACK.json")
rb = json.load(open(RB, encoding="utf-8")) if os.path.exists(RB) else None
fresh_rb = rb is not None and (os.environ.get("CKM_EBIOM_READBACK") or os.path.getmtime(RB) > os.path.getmtime(DOCX))
gate("EB-25", fresh_rb and rb["probe"] and rb["abstract_words_word"] <= 250,
     f"abstract by Word's own word count: {rb and rb['abstract_words_word']} (limit 250, Funding included); read-back fresh {fresh_rb}")
gate("EB-26", fresh_rb and rb["discussion_pages_double"]["pages_spanned"] <= 5,
     f"Discussion spans {rb and rb['discussion_pages_double']['pages_spanned']} A4 pages at the built double spacing "
     f"({rb and rb['discussion_pages_single']['pages_spanned']} at single spacing; limit 5)")
gate("EB-27", fresh_rb and rb["table1_pages"][0] == rb["table1_pages"][1], f"Table 1 on one A4 page: pages {rb and rb['table1_pages']}")
ART = {("replace", "P value", "P-value"), ("replace", "k conditional", "k-conditional")}   # markdown *P*-value stripped to 'P -value'
bad28 = {k: [d for d in v["diffs"] if tuple(d) not in ART and not (k == "Figure legends" and d[0] == "delete" and d[1].startswith("Four main figures"))]
         for k, v in (rb or {}).get("sections", {}).items()}
bad28 = {k: v for k, v in bad28.items() if v}
# Round 3 (VERIFY_P3A Major 7): EB-28 also compares NUMBERS (non-superscript text, '·' read as '.') and CITATIONS (Word's
# superscript ranges, by Find on the font attribute) with the converted markdown. Allowed: the p values the builder re-derived
# (HOUSE_STYLE_LOG 'p-rederived', old -> new) and the numbers of the dropped italic build note of FIGURE_LEGENDS.
_red = {(r[1], r[2]) for r in csv.reader(open(os.path.join(IB, "manuscript", "HOUSE_STYLE_LOG.tsv"), encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE) if len(r) > 3 and r[3] == "p-rederived"}
_note = re.search(r"^[_*]Four main figures.*?[_*]\s*$", nc(rd("FIGURE_LEGENDS.md")), flags=re.M | re.S)
_note_nums = " ".join(re.findall(r"\d+(?:\.\d+)*", _note.group(0)))[:60] if _note else None
bad28n = {}
for k, v in (rb or {}).get("sections", {}).items():
    if "num_diffs" not in v or "cite_diffs" not in v:
        bad28n[k] = "read-back predates the number/citation comparison"; continue
    nd = [x for x in v["num_diffs"] if not (x[0] == "replace" and (x[1], x[2]) in _red)
          and not (k == "Figure legends" and x[0] == "delete" and x[1] == _note_nums)]
    if nd or v["cite_diffs"]:
        bad28n[k] = {"numbers": nd[:3], "citations": v["cite_diffs"][:3]}
_ncite = sum(v.get("word_cites", 0) for v in (rb or {}).get("sections", {}).values())
gate("EB-28", fresh_rb and len((rb or {}).get("sections", {})) == 9 and not bad28 and not bad28n and _ncite > 100,
     f"Word read-back equals the markdown word for word in both directions, 9 sections (allowed: {len(ART)} markup-stripping artefacts, the dropped "
     f"italic build note in FIGURE_LEGENDS); other differences {bad28}; numbers and {_ncite} citation groups through Word: "
     f"{bad28n or 'equal'} (allowed: re-derived p {sorted(_red)}, the build note's numbers)")

# ================= Round 3 gates (VERIFY_P3A Majors 1-4, 6) =================
from docx.text.paragraph import Paragraph as _Para
_SEC_MD = [("Abstract", "ABSTRACT.md"), ("Research in context", "RESEARCH_IN_CONTEXT.md"), ("Introduction", "INTRODUCTION.md"),
           ("Methods", "METHODS.md"), ("Results", "RESULTS.md"), ("Discussion", "DISCUSSION.md"), ("Figure legends", "FIGURE_LEGENDS.md"),
           ("Tables", "TABLES.md")]
_BACKS = ["Contributors", "Declaration of interests", "Acknowledgements", "Data sharing statement", "AI declaration"]
_NEXT = {h: ORDER[ORDER.index(h) + 1] if ORDER.index(h) + 1 < len(ORDER) else None for h in ORDER}


def _sec_paras(head):
    """Body paragraphs of one Heading-1 section in document order, table-cell paragraphs included (Tables)."""
    k = idx[head]; nxt = _NEXT[head]
    out = [p for p in P[k + 1: idx[nxt]]] if nxt else [p for p in P[k + 1:]]
    if head == "Tables":
        out += [cp for t in D.tables for row in t.rows for c in row.cells for cp in c.paragraphs]
    return [p for p in out if p.style.name not in ("Heading 1",)]


def _sup_runs(p):
    """-> [(preceding char, superscript text)] with adjacent superscript runs merged."""
    res, buf, before, txt = [], "", "", ""
    for r in p.runs:
        if r.font.superscript and r.text:
            if not buf:
                before = txt[-1:] if txt else ""
            buf += r.text
        else:
            if buf:
                res.append((before, buf)); buf = ""
            txt += r.text
            continue
        txt += r.text
    if buf:
        res.append((before, buf))
    return res


def _expand(s):
    out = []
    for part in s.split(","):
        a, _, b = part.strip().partition("–")
        out += list(range(int(a), int(b or a) + 1))
    return out


_cite_sec = [h for h, _ in _SEC_MD] + ["BACK"]
_docx_seq, _adj = {}, []
for head in _cite_sec:
    paras = [q for b in _BACKS for q in _sec_paras(b)] if head == "BACK" else _sec_paras(head)
    seq = []
    for p in paras:
        for before, s in _sup_runs(p):
            if not re.fullmatch(r"\d+(?:[,–]\d+)*", s):
                continue
            seq.append(_expand(s))
            if before and (before.isdigit() or before == "·"):
                _adj.append(f"{head}: '…{p.text[max(0, p.text.find(s) - 25):p.text.find(s)]}' ^{s}")
    _docx_seq[head] = seq
# ---------------- EB-29 no superscript citation directly after a numeral or a midline point (reads as an exponent)
gate("EB-29", not _adj and sum(len(v) for v in _docx_seq.values()) > 50,
     f"{sum(len(v) for v in _docx_seq.values())} superscript citation runs read; directly after a digit or '·': {_adj[:4]}")

# ---------------- EB-30 every superscript resolves to the reference its source token named
_master, _order, _amap = VAN.numbering()
_num2key = {n: k for k, n in _amap.items()}
_reflist = [p.text for p in P[idx["References"] + 1: idx["Figure legends"]] if p.text.strip()]
_bad_ref = []
for n, key in sorted(_num2key.items()):
    sur, yr = key.rsplit(" ", 1)[0], key.rsplit(" ", 1)[1][:4]
    ent = _reflist[n - 1] if n - 1 < len(_reflist) else ""
    first = re.sub(r"^\d+\.\s*", "", ent)
    s0 = VAN.norm(sur.split()[0])
    if not (VAN.norm(first).startswith(s0) and yr in ent):
        _bad_ref.append(f"[{n}] key {key!r} vs entry {ent[:50]!r}")
_exp_seq, _seq_bad = {}, []
for head in _cite_sec:
    if head == "BACK":
        src = VAN.convert_declarations(VAN.declarations_text(nc(rd("FRONT_MATTER.md"))))
    else:
        name = dict(_SEC_MD)[head]
        src = VAN.to_vancouver(nc(rd(name))) if name in VAN.REWRITE else nc(rd(name))
    src = "\n".join(l for l in src.splitlines() if not re.match(r"^\s*\*[^*].*\*\s*$", l))   # whole-line italic notes are not built
    _exp_seq[head] = [sorted(set(int(x) for x in g.split(","))) for g in re.findall(r"\[(\d+(?:,\d+)*)\]", src)]
    if _exp_seq[head] != _docx_seq[head]:
        sm = [(i, a, b) for i, (a, b) in enumerate(zip(_exp_seq[head], _docx_seq[head])) if a != b]
        _seq_bad.append(f"{head}: {len(_exp_seq[head])} expected vs {len(_docx_seq[head])} in docx; first differences {sm[:3]}")
gate("EB-30", not _bad_ref and not _seq_bad and len(_reflist) == len(_num2key),
     f"{sum(len(v) for v in _exp_seq.values())} citation groups: each docx superscript equals the number its source token was mapped to, "
     f"in order, per section; each number's reference-list entry carries the mapped key's first author and year "
     f"({len(_reflist)} entries) -- sequence {_seq_bad[:2]}; entries {_bad_ref[:3]}")

# ---------------- EB-31 no author-date token survives anywhere in the main text (every section, back matter, legends, tables)
_body = {head: " ".join(p.text for p in ([q for b in _BACKS for q in _sec_paras(b)] if head == "BACK" else _sec_paras(head)))
         for head in _cite_sec}
_left = []
for key in _master:
    sur, yr = key.rsplit(" ", 1)[0], key.rsplit(" ", 1)[1][:4]
    rx = re.compile(r"\b" + re.escape(sur.split()[0]) + r"\b(?:\s+et\s+al\.|\s+and\s+[A-ZÀ-ɏ][\w\-]+)?,?\s+\(?" + yr + r"\b")
    for head, txt in _body.items():
        for m in rx.finditer(txt):
            _left.append(f"{head}: {m.group(0)}")
_unconv = [f"{h}: {u}" for h, name in _SEC_MD if name in VAN.REWRITE for u in VAN.unconverted(VAN.to_vancouver(nc(rd(name))))]
gate("EB-31", not _left and not _unconv,
     f"author-date tokens of the {len(_master)} master references in the built text of {len(_body)} sections: {_left[:4]}; "
     f"VAN.unconverted over every converted source: {_unconv[:3]}")

# ---------------- EB-32 identifier classes keep their ASCII point in the built text (over-conversion; VERIFY_P3A Major 3)
_alltxt = " ".join(_body.values()) + " " + " ".join(p.text for p in P[:idx["Abstract"]])
_over = re.findall(r"\b(?:PheCodes?|BY|ICD-10|ICD-9|ICD|R|PLINK|Python|version|release)\s+\d+·\d+|\bv\d+·\d+|\brs\d+·|zenodo·|10·5281|\b[A-TV-Z]\d{2}·\d", _alltxt)
_kept = [s for s in ("PheCode 585.3", "PheCode 433.21", "CC BY 4.0", "PLINK 1.9", "R 4.4.1", "Python 3.12") if s in _alltxt]
gate("EB-32", not _over and len(_kept) == 6,
     f"identifier classes ({len(HS.IDENT_PREFIX) + len(HS.SOFTWARE)} prefix words, versions, rsIDs, URLs/DOIs, ICD codes) midlined in the docx: "
     f"{_over[:4]}; known ASCII instances present: {len(_kept)} of 6 {_kept}")

# ---------------- EB-33 STROBE-MR checklist matches the eBioMedicine structure and the manuscript's numbers
_st = nc(rd("STROBE_MR_CHECKLIST.md"))
_stale = [w for w in ("Conclusions", "Declarations", "Additional file", "Multiplicity and the claim hierarchy", "v1.2.7", "Research insights")
          if w in _st]
_mh = set(re.findall(r"^## (.+?)\s*$", rd("METHODS.md"), flags=re.M))
_named = set(re.findall(r'Methods "([^"]+)"', _st))
_srcs = " ".join(" ".join(nc(rd(f)).split()) for f in ("ABSTRACT.md", "INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md",
                 "FIGURE_LEGENDS.md", "TABLES.md", "SUPPL_METHODS.md", "SUPPL_RESULTS.md", "SUPPL_FIGURES.md", "FRONT_MATTER.md"))
_pv = re.findall(r"\*P\*\s*[=<]\s*[0-9.]+(?:\s*×\s*10[⁻−]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?", " ".join(_st.split()))
_pmiss = [v for v in _pv if v not in _srcs]
gate("EB-33", not _stale and _named <= _mh and _pv and not _pmiss,
     f"STROBE-MR: stale names {_stale}; Methods headings named {len(_named)}, missing from METHODS.md {sorted(_named - _mh)}; "
     f"{len(_pv)} quoted P values, absent from the manuscript sources: {_pmiss[:4]}")

# ---------------- EB-34 / EB-35 (IR1 A3): the Contributors data-access sentence ships once; its author placeholder is REPORTED
# (EB-34 fails until the authors replace "[AUTHOR: names]"; the build never fills it in silently)
_dt = "\n".join(p.text for p in D.paragraphs)
_ph = re.findall(r"\[AUTHOR:[^\]]*\]", _dt)
_das = "directly accessed and verified the underlying summary statistics and derived results. All authors had full access to all the data in the study and accepted responsibility to submit for publication."
_fm35 = " ".join(nc(rd("FRONT_MATTER.md")).split()).count(_das)
gate("EB-35", _dt.count(_das) == 1 and _fm35 == 1, f"Contributors data-access sentence: docx {_dt.count(_das)}, FRONT_MATTER {_fm35} (need 1 and 1)")
gate("EB-34", not _ph, f"author placeholders still in the docx: {_ph} (fill before upload; listed in AUTHOR_TODO.md)")

ids = [g for g, _ in RES]
assert len(ids) == len(set(ids))
nf = sum(1 for _, ok in RES if not ok)
print(f"EBIOM GATES: {len(RES) - nf} PASS, {nf} FAIL")
sys.exit(1 if nf else 0)
