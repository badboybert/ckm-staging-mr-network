# -*- coding: utf-8 -*-
"""Cut the CKM Paper 4 FROZEN submission package v1.

Differs from the working-tree builder (build_submission_package.py) in four ways that matter:

  1. TWO-FOLDER SEPARATION. Writes to "paper 4/submission package v1/", outside independent_build,
     so the upload set is never the working tree.
  2. NOTHING IS HAND-TYPED. Every count in the title page, README and manifest comes from
     derive_facts.py. The AUTO:METRICS block in FRONT_MATTER.md is filled here, not maintained by hand.
  3. DELIVERABLES CARRY NO INTERNAL PROVENANCE. Shipped .md are stripped of HTML comments and
     whole-line italic meta notes (the same rule the docx renderer applies), so workflow IDs and
     verification notes cannot reach a reviewer.
  4. IT REFUSES TO SHIP STALE OR INCOMPLETE CONTENT. Generated artifacts must postdate their inputs,
     and the source-data set is derived from what the figure scripts actually read.

Author/creator metadata = Bertrand Chin-Ming Tan (global rule 8).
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

import os, re, sys, csv, json, glob, shutil, hashlib, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_vancouver as VAN
import lib_docx
import lib_package as LP
from datetime import date, datetime, timezone
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

BASE = P4_BASE
ROOT = P4_ROOT
FIG = os.path.join(BASE, "figures")
MAN = os.path.join(BASE, "manuscript")
RES = os.path.join(BASE, "results")
# Package version. The script name is historical (it cut v1); the version it CUTS is set here.
# v1 = the 111-edge pre-peer-review package, now SUPERSEDED and deliberately left untouched on disk
# as a historical record. v2 = the 132-edge rewrite. Because PKG is derived from this constant, the
# clear-and-rebuild block below can only ever empty the directory of the version being cut.
# 2026-10-21 (v4.8 A1d): PKG_VERSION v4.7 -> v4.8. The v4.7 folder stays on disk, frozen (sealed by history/v4.7_seal, H5-H7),
# as the previous record; PREV_PKG names it so no AUTHOR_TODO line has to hard-code a package name.
# 2026-11-11 (release v1.2.6): PKG_VERSION v4.8 -> v4.9, at the author's request, for the SBP-source sensitivity
# analysis and an added co-author. The v4.8 folder is the shipped record again (re-extracted from its upload zip)
# and is sealed by history/v4.8_seal (verify_all.py H10-H12).
# 2026-11-21: PKG_VERSION v4.9 -> v4.10, a revision of v4.9; the v4.9 folder and its zip stay on disk unchanged.
# 2026-12-15 (review1215, release v1.2.7): PKG_VERSION v4.10 -> v4.11.
# 2026-12-23 (eBioMedicine package, release v1.3): PKG_VERSION v4.11 -> v5.0; the v4.11 folder and zip stay unchanged.
PKG_VERSION = "v5.0"   # eBioMedicine submission
PREV_PKG = "v4.9"
# 2026-10-21 (v4.8 A1d): the CKM Collection's submission deadline, read from the live collection page
# (https://link.springer.com/collections/gjhehbfaah). On 2026-10-21 it showed 23 February 2027; on 2026-11-23 it showed 21 May 2027,
# the value below. v4.7 typed 23 November 2026, a date the page no longer shows. One typed value, used in AUTHOR_TODO only.
COLLECTION_DEADLINE = "21 May 2027"
PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
# Deposit identifiers and the release the statements name: ONE source, manifest/DEPOSIT.json.
DEP = json.load(open(os.path.join(BASE, "manifest", "DEPOSIT.json"), encoding="utf-8"))
CITED_RELEASE = DEP["cited_version"]

PROBLEMS = []
def require(cond, msg):
    if not cond:
        PROBLEMS.append(msg)

# The Taiwan Biobank switch lives in lib_package; the figure, workbook and summary builders import it,
# and any local definition must agree (2026-09-28).
for _m in LP.twb_switch_mismatches(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
    require(False, f"Taiwan Biobank switch disagrees with lib_package.INCLUDE_TWB: {_m}")

def rd(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""

def md5(p, chunk=1 << 20):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()

# ============================ 0. canonical facts ============================
subprocess.run([sys.executable, os.path.join(BASE, "scripts", "derive_facts.py")],
               capture_output=True, text=True, check=True)
F = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
VAN_MASTER, VAN_ORDER, VAN_AMAP = VAN.numbering()

# ============================ 1. staleness gate =============================
# copy2 preserves mtime, so mtime tells us nothing about COPIES; it is still the right signal for
# GENERATED artifacts, which must not predate the sources they were generated from.
SECTION_MD = ["INTRODUCTION", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSIONS", "ABBREVIATIONS",
              "ABSTRACT", "FIGURE_LEGENDS", "FRONT_MATTER", "REFERENCES_MASTER",
              # round 7c: both are rendered into the docx, so the docx must not predate them
              "RESEARCH_INSIGHTS", "TABLES"]
docx_path = os.path.join(MAN, "CKM_Paper4_manuscript.docx")
newest_src, newest_name = 0, ""
for n in SECTION_MD:
    p = os.path.join(FIG, f"{n}.md")
    if os.path.exists(p) and os.path.getmtime(p) > newest_src:
        newest_src, newest_name = os.path.getmtime(p), f"{n}.md"
require(os.path.exists(docx_path), "manuscript docx missing")
if os.path.exists(docx_path):
    require(os.path.getmtime(docx_path) >= newest_src,
            f"STALE: CKM_Paper4_manuscript.docx predates {newest_name} — "
            f"re-run build_manuscript_docx.py before packaging")

# 2026-10-29 (v4.8 A5.3, B16): the Abstract count the README and AUTHOR_TODO state is the one the journal applies, Microsoft Word's: whitespace AND en / em dashes split words (326 for the A5.3 Abstract against 317 by the
# package's own count: whitespace-separated, standalone operators excluded). It is computed from the BUILT .docx by the reader verify_word uses as its second reader (docxcheck.abstract_independent_words, which raises on a missing label rather than returning a short
# count); verify_word W4d then requires Word's own count (W4a) to equal the number printed here.
import docxcheck as _DC
ABS_WORD_RULE = _DC.abstract_independent_words(docx_path)[1] if os.path.exists(docx_path) else 0
require(ABS_WORD_RULE > 0, "the Abstract count by Word's rule could not be read from the manuscript .docx")

xlsx_path = __import__("lib_package").SUPP_TABLES_SRC   # P3a (audit M10): one constant
require(os.path.exists(xlsx_path), "Supplementary_Tables.xlsx missing")

# ---- 1b. FIGURES vs the data they are drawn from -------------------------------------------
# The gate above covered exactly one generated artifact. Every FIGURE is generated too, and on
# 2026-07-24 Figure 6 shipped a retired staging P because it was rendered at 10:47 from a CSV that
# was rewritten at 13:09 — no gate compared the two. A rendered panel is a claim; if its input moved
# after it was drawn, the claim is unverified. Each fig*.R is parsed for the data files it reads and
# every render must post-date all of them.
_fig_stale = []
# Final check (2026-09-25): fig_setup.R was skipped outright, although every renderer sources it and it holds
# the house theme (tick, legend and title sizes) and the PNG/PDF writer, so a theme edit left every render
# stale with nothing to notice; and graphical_abstract.R was never matched by the glob at all.
_SETUP = os.path.join(FIG, "fig_setup.R")
for _rs in sorted(glob.glob(os.path.join(FIG, "fig*.R")) + glob.glob(os.path.join(FIG, "suppfig*.R"))
                  + [os.path.join(FIG, "graphical_abstract.R")]):
    _base = os.path.splitext(os.path.basename(_rs))[0]
    if _base == "fig_setup":
        continue
    _src = rd(_rs)
    # 2026-07-26: output names are DERIVED from each script's own save_fig() call. The old rule
    # inferred them from the FILENAME (fig<N>.R -> Figure<N>), which silently stopped matching when
    # the v3.2 split made fig5.R render SupplFig6 and fig6.R render SupplFig7: `Figure5.pdf` and
    # `Figure6.pdf` no longer exist, so `_outs` came out empty and BOTH renderers were skipped by
    # this gate entirely — including the synthesis panel that changed twice today.
    _names = re.findall(r'save_fig\([^,]+,\s*"([^"]+)"', _src)
    _names += re.findall(r'file\.path\(FIG,\s*"([A-Za-z0-9_]+)\.(?:pdf|png)"\)', _src)   # ggsave-style writers (the GA)
    _outs = [os.path.join(FIG, f"{n}.{e}") for n in sorted(set(_names)) for e in ("pdf", "png")]
    _outs = [o for o in _outs if os.path.exists(o)]
    if not _outs:
        continue                      # script with no shipped render (e.g. a retired supp figure)
    _omt = min(os.path.getmtime(o) for o in _outs)
    # A render must post-date the CODE that draws it, not only the data it reads. Editing a label in
    # a .R and forgetting to re-render ships the old label with no trace in the copy.
    if os.path.getmtime(_rs) > _omt + 1:
        _fig_stale.append(f"{os.path.basename(_outs[0])} predates its renderer {os.path.basename(_rs)}")
    if "fig_setup.R" in _src and os.path.getmtime(_SETUP) > _omt + 1:
        _fig_stale.append(f"{os.path.basename(_outs[0])} predates fig_setup.R, which {os.path.basename(_rs)} sources")
    for _f in sorted(set(re.findall(r"[\"']([A-Za-z0-9_./-]+\.(?:csv|txt|tsv))[\"']", _src))):
        for _cand in (os.path.join(FIG, "data", os.path.basename(_f)),
                      os.path.join(FIG, "suppfig_data", os.path.basename(_f)),
                      os.path.join(BASE, "results", os.path.basename(_f))):
            if os.path.exists(_cand):
                if os.path.getmtime(_cand) > _omt + 1:      # 1 s slack for same-batch writes
                    _fig_stale.append(f"{os.path.basename(_outs[0])} predates {os.path.basename(_f)}")
                break
require(not _fig_stale,
        "STALE FIGURE(S) — a render is older than data it reads; re-run the figure script(s):\n    "
        + "\n    ".join(_fig_stale))

# ---- 1c. NO TWO RENDERERS MAY CLAIM THE SAME OUTPUT ---------------------------------------------
# Round 5. The retirement test above is "the file it writes is not on disk" — which silently stopped
# working when fig5.R took over the name SupplFig6 from suppfig6.R. Both scripts then claimed one
# output, the retired one looked live, and running it would have overwritten the shipped figure with
# retired content while every gate stayed green. Whichever ran last would have won. Deriving the
# output name from save_fig() was the right idea and was still not sufficient: the collision is the
# defect, so assert it directly.
_claims = {}
for _rs in sorted(glob.glob(os.path.join(FIG, "fig*.R")) + glob.glob(os.path.join(FIG, "suppfig*.R"))):
    if os.path.basename(_rs).startswith("_"):
        continue
    for _n in re.findall(r'save_fig\([^,]+,\s*"([^"]+)"', rd(_rs)):
        _claims.setdefault(_n, []).append(os.path.basename(_rs))
_dupes = {k: v for k, v in _claims.items() if len(v) > 1}
require(not _dupes,
        f"TWO RENDERERS CLAIM THE SAME OUTPUT — the last one run would silently win: {_dupes}")

# ============================ 2. shipping-clean markdown ====================
def clean_md(t):
    """Strip internal provenance so it cannot reach a reviewer: HTML comments and whole-line
    italic meta notes. Mirrors build_manuscript_docx.add_body, so the shipped .md and the .docx
    are rendered from the same content."""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))
    return re.sub(r"\n{3,}", "\n\n", t).strip() + "\n"

# ---- fill the AUTO:METRICS block in the front matter (derived, never hand-typed) ----
def metrics_block():
    w = F["word_counts"]
    return "\n".join([
        f"- Abstract: {F['abstract_full_words']} words (shipped, against the Cardiovascular "
        f"Diabetology 350-word limit) / {F['abstract_cap_words']} words (short variant) — see ABSTRACT.md",
        f"- Introduction: {w['INTRODUCTION']:,} words",
        f"- Methods: {w['METHODS']:,} words",
        f"- Results: {w['RESULTS']:,} words",
        f"- Discussion: {w['DISCUSSION']:,} words",
        f"- Conclusions: {w['CONCLUSIONS']:,} words",
        f"- Main text total: {F['main_text_words']:,} words",
        f"- Main display items: {F['main_figures']} figures ({F['total_panels']} panels)",
        f"- Supplementary: {F['supp_tables']} tables (S1–S{F['supp_tables']}) in "
        f"{F['supp_table_sheets']} worksheets; {F['supp_figures']} supplementary figures",
        f"- References: {F['references_cited']}",
    ])

front_raw = rd(os.path.join(FIG, "FRONT_MATTER.md"))
require("[AUTO]" in front_raw or "AUTO:METRICS" in front_raw,
        "FRONT_MATTER.md has no AUTO:METRICS block — metrics would be hand-typed")

def fill_metrics(text):
    """Replace the metrics bullet list line-wise. Deliberately NOT a DOTALL regex: `(?:- .*\\n?)+`
    under re.S matches across newlines and eats the rest of the file, which silently emptied the
    Declarations section and shipped a 0-paragraph DECLARATIONS.docx."""
    lines = text.split("\n")
    try:
        i = next(k for k, l in enumerate(lines) if l.startswith("## Manuscript metrics"))
    except StopIteration:
        return text, False
    j = i + 1
    if j < len(lines) and lines[j].lstrip().startswith("<!--"):      # skip the guard comment
        while j < len(lines) and "-->" not in lines[j]:
            j += 1
        j += 1
    start = j
    while j < len(lines) and lines[j].startswith("- "):              # the bullet list only
        j += 1
    if j == start:
        return text, False
    return "\n".join(lines[:start] + metrics_block().split("\n") + lines[j:]), True

front_filled, ok_metrics = fill_metrics(front_raw)
require(ok_metrics, "AUTO:METRICS block not found or empty in FRONT_MATTER.md")
require("[AUTO]" not in front_filled, "AUTO:METRICS substitution failed — [AUTO] placeholders remain")
require("# Declarations" in front_filled,
        "metrics substitution destroyed the Declarations section")

# ---- title, taken from ONE source and asserted against the docx builder ----
mt = re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", front_raw, flags=re.S)
require(bool(mt), "could not read the title from FRONT_MATTER.md")
TITLE = " ".join(mt.group(1).split()) if mt else ""
builder_src = rd(os.path.join(BASE, "scripts", "build_manuscript_docx.py"))
mb = re.search(r'title = \("(.+?)"\s*\n\s*"(.+?)"\)', builder_src, flags=re.S)
if mb:
    docx_title = " ".join((mb.group(1) + mb.group(2)).split())
    require(docx_title == TITLE,
            f"TITLE MISMATCH between FRONT_MATTER.md and build_manuscript_docx.py:\n"
            f"    front matter: {TITLE}\n    docx builder: {docx_title}")

# ============================ 3. folder tree ================================
SUB = ["01_manuscript", "02_cover_declarations", "03_main_figures",
       "04_supplementary", "05_source_data", "_author_todo"]
# A frozen cut is rebuilt whole, never patched in place. Clear the CONTENTS rather than the
# directory itself: on Windows an open Explorer window or a shell sitting in the folder holds a
# handle on the directory node, and rmtree(PKG) then dies at the final rmdir having already
# deleted everything inside it.
# Never clear a released package folder (v4.x and earlier are frozen).
assert not re.fullmatch(r"v[0-4](\.\d+)*", PKG_VERSION), f"refusing to rebuild frozen package {PKG_VERSION}"
if os.path.isdir(PKG):
    for entry in os.listdir(PKG):
        p = os.path.join(PKG, entry)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
for s in SUB:
    os.makedirs(os.path.join(PKG, s), exist_ok=True)

# ---------- docx helpers ----------
# Underscore italics need word boundaries, or filenames (forward_local_edges.csv,
# Supplementary_Tables.xlsx) would be parsed as emphasis and lose their underscores.
INLINE = re.compile(r"\*\*(.+?)\*\*|\*(.+?)\*|(?<![\w`])_([^_`\n]+)_(?![\w])|\^([^\^\n]+)\^")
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
            p.add_run(m.group(3)).italic = True
        else:
            # ^...^ -> superscript run (affiliation markers on the title page; R6 M7)
            p.add_run(m.group(4)).font.superscript = True
        pos = m.end()
    if pos < len(text):
        p.add_run(text[pos:])

def render_table(doc, rows):
    # ONE implementation, shared with build_manuscript_docx.py (scripts/lib_docx.py). This renderer
    # worked; the manuscript builder had no table branch at all and shipped raw pipe syntax.
    lib_docx.render_md_table(doc, rows, add_inline)

def render_md(doc, md):
    """Render markdown, joining hard-wrapped continuation lines into one paragraph.

    Rendering line-by-line breaks inline spans that wrap: the title is written as
    `**Adiposity ...\\nMendelian-randomization ...**`, and each half alone has an unmatched `**`,
    so the asterisks shipped as literal text on the title page.

    2026-10-21 (v4.8 A3.0f): the grouping of lines into blocks (tables, headings, rules, bullets, wrapped paragraphs, address blocks) is
    lib_package.md_blocks, moved there unchanged so gate_package compares the two supplement twins paragraph by paragraph through the same rule
    (F45, F8). This function only turns each block into Word content.
    """
    for kind, payload in LP.md_blocks(clean_md(md)):
        if kind == "table":
            render_table(doc, payload)
        elif kind == "h2":
            doc.add_heading(payload, 2)
        elif kind == "h1":
            doc.add_heading(payload, 1)
        elif kind == "address":
            # Round-7 C108: joining is right for prose and wrong for ADDRESS blocks. A block whose lines
            # are an addressee, a signature or a correspondence address is emitted with real line breaks,
            # so the cover letter stops reading "Bertrand Chin-Ming Tan, PhD on behalf of all authors
            # Department of ... Taoyuan City 33302, Taiwan Email: ..." as one run-on line.
            p = doc.add_paragraph()
            for _k, _ln in enumerate(payload):
                if _k:
                    p.add_run().add_break()
                add_inline(p, _ln)
        else:
            p = doc.add_paragraph(); add_inline(p, payload)

def new_doc(compact=False):
    d = Document(); n = d.styles["Normal"]
    n.font.name = "Calibri"; n.font.size = Pt(10.5)
    n.paragraph_format.space_after = Pt(6)
    if compact:
        # Round 7b: the review found the title page and the cover letter each spilling a few lines
        # onto a second page. python-docx's template has 1.25-inch side margins; these two documents
        # are meant to be read as one page each.
        # Measured by rendering in Word: 0.9/0.8-inch margins at 10.5 pt still left the letter's
        # closing block (~12 lines) on page 2.
        for s in d.sections:
            s.left_margin = s.right_margin = Inches(0.75)
            s.top_margin = s.bottom_margin = Inches(0.6)
        n.font.size = Pt(10)
        n.paragraph_format.space_after = Pt(3)
        # Word's Heading 1 carries 24 pt before; on a one-page document that is two lines of body.
        d.styles["Heading 1"].paragraph_format.space_before = Pt(0)
    return d

def finalize(d, path, title):
    cp = d.core_properties
    cp.author = "Bertrand Chin-Ming Tan"
    cp.last_modified_by = "Bertrand Chin-Ming Tan"
    cp.title = title
    # dc:description carries the generator default ("generated by python-docx") unless cleared; the
    # other free-text fields are cleared with it so no template text survives (2026-09-28).
    cp.comments = ""
    cp.subject = ""
    cp.keywords = ""
    cp.category = ""
    # python-docx ships a template whose created/modified stamps are 2013-12-23T23:15:00Z. Left
    # alone, every document in the package advertises that date and a generator default.
    # (2026-09-28) The stamp is written with a "Z" (UTC) suffix, so it is taken in UTC: local time under that
    # suffix read eight hours late in Taiwan, which can fall on the day after the cover letter's date.
    cp.created = cp.modified = datetime.now(timezone.utc)
    d.save(path)
    lib_docx.scrub_generator_props(path)                 # template app.xml and thumbnail (2026-09-28)
    # The document title is what a file browser and the journal portal display: it must be the
    # article title or the Additional-file label, never the internal project label (2026-09-28).
    _cp = Document(path).core_properties
    require(_cp.title == title and "CKM Paper" not in _cp.title and _cp.author == "Bertrand Chin-Ming Tan"
            and not _cp.comments, f"{os.path.basename(path)}: document properties not set as intended "
                                  f"(title {_cp.title!r}, author {_cp.author!r}, description {_cp.comments!r})")

# ============================ 4. 01_manuscript ==============================
shutil.copy2(docx_path, os.path.join(PKG, "01_manuscript", "CKM_Paper4_manuscript.docx"))
for f in ["INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md",
          # Cardiovascular Diabetology requires both of these as their own sections.
          "CONCLUSIONS.md", "ABBREVIATIONS.md",
          # Cardiovascular Diabetology asks for this table below the abstract, uploaded as a table.
          "RESEARCH_INSIGHTS.md",
          "ABSTRACT.md", "FIGURE_LEGENDS.md",
          # Round-7 Q7: Table 1 (graded evidence synthesis), generated by scripts/build_tables.py.
          "TABLES.md",
          # The manuscript's References preamble names this file, so it must travel with the
          # manuscript: a reviewer told a numbered list "accompanies this manuscript" must find it.
          "REFERENCES_NUMBERED.md"]:
    _src = rd(os.path.join(FIG, f))
    # 2026-07-26: ABSTRACT.md used to ship BOTH abstracts. The .docx carries only the FULL one, but
    # the shipped .md also carried the 286-word CAP variant, whose wording predates the round-3
    # recalibrations ("corroborating the order ... rather than proving it", "~80% direct") — so the
    # package contained two abstracts making differently-calibrated claims about the same result,
    # and an editor opening the .md would read the retired one. One journal is chosen; only its
    # abstract ships. The variant stays in the SOURCE for a future stricter-cap submission.
    if f == "ABSTRACT.md":
        _cut = _src.split("## CAP variant")
        require(len(_cut) == 2, "ABSTRACT.md: expected exactly one '## CAP variant' header")
        _src = _cut[0].rstrip().rstrip("-").rstrip() + "\n"
        require("Background." in _src and _src.count("**Background.**") == 1,
                "ABSTRACT.md: shipped copy must contain exactly one structured abstract")
    # Same build-time author-date -> Vancouver transform the .docx builder applies, from the same
    # module, so the shipped .md and the shipped .docx cannot cite differently.
    if f in VAN.REWRITE:
        _out = VAN.to_vancouver(_src, VAN_AMAP, VAN_MASTER)
        _left = VAN.unconverted(_out, VAN_MASTER, VAN_AMAP)
        require(not _left, f"{f}: citations left unconverted -> {_left[:5]}")
        _bd = VAN.bracket_delta(_src, _out)
        require(_bd["("] == _bd[")"] and _bd["["] == _bd["]"],
                f"{f}: Vancouver rewrite unbalanced brackets {_bd}")
        _src = _out
    open(os.path.join(PKG, "01_manuscript", f), "w", encoding="utf-8").write(clean_md(_src))

# ============================ 5. 02_cover_declarations ======================
cd = os.path.join(PKG, "02_cover_declarations")
# Document titles (2026-09-28): the article title for the manuscript-side documents, and
# "Additional file N: <title>" for the Additional files, with N from the upload map and the title from
# the Declarations inventory, so neither is typed here.
_INV = {r["n"]: r for r in LP.parse_inventory(front_filled.split("# Declarations", 1)[-1])}
require(sorted(_INV) == sorted(LP.ADDITIONAL_FILES),
        f"the Declarations inventory declares Additional files {sorted(_INV)}; the upload map holds "
        f"{sorted(LP.ADDITIONAL_FILES)}")
def af_title(path):
    n = LP.additional_file_number(path)
    return f"Additional file {n}: {_INV[n]['title']}" if n in _INV else f"Additional file {n}"
for src, out, title in [("COVER_LETTER.md", "COVER_LETTER", TITLE),
                        ("STROBE_MR_CHECKLIST.md", "STROBE_MR_CHECKLIST",
                         af_title("02_cover_declarations/STROBE_MR_CHECKLIST.docx"))]:
    txt = rd(os.path.join(FIG, src))
    if out == "COVER_LETTER":
        # Round 8b (review): the date was a literal in the source, so a rebuild left the letter
        # dated four days before the package. It is stamped from the same date the README carries.
        txt, _n = re.subn(r"^[A-Z][a-z]+ \d{1,2}, \d{4}$", date.today().strftime("%B %-d, %Y")
                          if os.name != "nt" else date.today().strftime("%B %#d, %Y"),
                          txt, count=1, flags=re.M)
        require(_n == 1, "COVER_LETTER.md has no date line to stamp")
    d = new_doc(compact=(out == "COVER_LETTER")); render_md(d, txt)
    if out == "STROBE_MR_CHECKLIST":
        # A multi-page Additional file carries page numbers, from the manuscript's footer code (2026-09-28).
        # The one-page cover letter gets no footer.
        lib_docx.add_page_number_footer(d.sections[0])
    finalize(d, os.path.join(cd, out + ".docx"), title)
    open(os.path.join(cd, out + ".md"), "w", encoding="utf-8").write(clean_md(txt))

title_md = front_filled.split("# Declarations")[0]
# Round 5 (M7). The journal-facing title page carries the title, running head, authors,
# affiliations, corresponding author and keywords — nothing else. It was also shipping a
# "Manuscript metrics" block with internal word counts, a "287 words (short variant)" that names an
# abstract the package does NOT ship, and a pointer to an editable source file ("see ABSTRACT.md").
# The AUTO:METRICS machinery stays: it is how those counts remain derived rather than typed, and the
# README (an internal file by Gate A's audience split) already reproduces the whole table from the
# same source. Only the journal-facing surface loses it.
_m_metrics = re.search(r"\n##\s*Manuscript metrics.*?(?=\n##\s|\Z)", title_md, flags=re.S)
require(bool(_m_metrics), "FRONT_MATTER.md has no '## Manuscript metrics' section to strip from the "
                          "title page — the heading was renamed and this removal has silently stopped")
if _m_metrics:
    title_md = title_md[:_m_metrics.start()] + title_md[_m_metrics.end():]
require("see ABSTRACT.md" not in title_md and "short variant" not in title_md,
        "the title page still points at an editable source file or names an unshipped abstract variant")
decl_md = "# Declarations" + front_filled.split("# Declarations")[1] if "# Declarations" in front_filled else ""
# 2026-09-28: the Declarations cite the Zenodo deposit. They are converted to Vancouver by the function
# build_manuscript_docx.py uses for the manuscript's Declarations, numbered after the Conclusions, and
# the conversion refuses if any author-date citation survives. Both twins are rendered from this string.
try:
    decl_md = VAN.convert_declarations(decl_md, VAN_AMAP, VAN_MASTER)
except ValueError as _e:
    require(False, str(_e))
require(not (VAN.unconverted(clean_md(decl_md), VAN_MASTER, VAN_AMAP) + VAN.unresolved(clean_md(decl_md), VAN_MASTER)),
        "DECLARATIONS: an author-date citation survives the Vancouver conversion")
d = new_doc(compact=True); render_md(d, title_md); finalize(d, os.path.join(cd, "TITLE_PAGE.docx"), TITLE)
d = new_doc(); render_md(d, decl_md); finalize(d, os.path.join(cd, "DECLARATIONS.docx"), TITLE)
open(os.path.join(cd, "TITLE_PAGE.md"), "w", encoding="utf-8").write(clean_md(title_md))
open(os.path.join(cd, "DECLARATIONS.md"), "w", encoding="utf-8").write(clean_md(decl_md))
# Read both Declarations twins back: no raw author-date citation may survive in either representation.
_dd = Document(os.path.join(cd, "DECLARATIONS.docx"))
_dd_txt = "\n".join([p.text for p in _dd.paragraphs]
                    + [c.text for t in _dd.tables for r in t.rows for c in r.cells])
# What the title page carries that the manuscript .docx does not, DERIVED for the README upload row and
# the to-do item (2026-09-28): every author's ORCID and degrees from the title page's "Author details"
# section, against the ORCIDs the manuscript .docx prints.
_ORCID_RX = r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]"
_ad = re.search(r"^##\s*Author details[^\n]*\n(.*?)(?=^##\s|\Z)", title_md, flags=re.S | re.M)
require(bool(_ad), "the title page has no 'Author details' section to derive the upload-row wording from")
_authors = re.findall(r"^(?P<name>[^,\n\u2014]+?)(?:,\s*(?P<deg>[^\n\u2014]+?))?\s+\u2014\s+ORCID\s+(" + _ORCID_RX + ")",
                      _ad.group(1) if _ad else "", flags=re.M)
_n_auth = len(_authors)
_n_deg = sum(1 for _a in _authors if _a[1].strip())
_tp_orcids = {_a[2] for _a in _authors}
_ms_doc = Document(docx_path)
_ms_orcids = set(re.findall(_ORCID_RX, "\n".join(p.text for p in _ms_doc.paragraphs))) & _tp_orcids
require(_n_auth >= 2 and len(_tp_orcids) == _n_auth,
        f"title page 'Author details': {_n_auth} authors parsed, {len(_tp_orcids)} distinct ORCIDs")
_tp_gives = ("every author's degrees and ORCID" if _n_deg == _n_auth else
             f"every author's ORCID and the degrees of {_n_deg} of the {_n_auth} authors")
# 2026-11-14 (found in review): there are two corresponding authors since the authorship change, so the author whose ORCID the
# manuscript prints is named rather than called "the corresponding author".
_ms_gives = ("none of them" if not _ms_orcids else
             f"only {[_a[0].strip() for _a in _authors if _a[2] in _ms_orcids][0]}'s" if len(_ms_orcids) == 1 else
             "all of them" if _ms_orcids == _tp_orcids else f"{len(_ms_orcids)} of the {_n_auth} ORCIDs")
_TP_ROW = (f"as is; it gives {_tp_gives}, and the manuscript .docx gives {_ms_gives} "
           f"(or enter them in the portal author fields instead)")
for _nm, _t in (("DECLARATIONS.md", rd(os.path.join(cd, "DECLARATIONS.md"))), ("DECLARATIONS.docx", _dd_txt)):
    require(len(_t) > 1500, f"{_nm}: read back only {len(_t)} characters")
    # unconverted(): a resolvable citation the rewrite missed; unresolved(): one with no reference entry.
    _left_dd = VAN.unconverted(_t, VAN_MASTER, VAN_AMAP) + VAN.unresolved(_t, VAN_MASTER)
    require(not _left_dd, f"{_nm}: author-date citation survives -> {_left_dd[:3]}")

# ---- authorship metadata on the figure PDFs (global rule 8; round 7c) -----------------------------
# cairo_pdf records no author. Stamp it in the BUILD TREE, so each package copy stays byte-identical to
# its source (Gate B), with an incremental save, and restore the file times, so the render-staleness
# gates and the graphical-abstract twin check (both read mtimes) are unaffected. Idempotent.
import fitz as _fitz8
_AUTH = "Bertrand Chin-Ming Tan"
for _pdf in sorted(glob.glob(os.path.join(FIG, "Figure[0-9].pdf")) + glob.glob(os.path.join(FIG, "SupplFig[0-9]*.pdf"))
                   + [os.path.join(FIG, "GraphicalAbstract.pdf")]):
    _d = _fitz8.open(_pdf)
    _m = _d.metadata or {}
    if _m.get("author") != _AUTH:
        _st = os.stat(_pdf)
        _d.set_metadata({"title": _m.get("title") or os.path.splitext(os.path.basename(_pdf))[0],
                         "author": _AUTH, "creator": f"{_AUTH} (R, ggplot2)",
                         "producer": _m.get("producer", ""), "creationDate": _m.get("creationDate", ""),
                         "modDate": _m.get("modDate", "")})
        _d.saveIncr()
        _d.close()
        os.utime(_pdf, (_st.st_atime, _st.st_mtime))
    else:
        _d.close()
    _chk = _fitz8.open(_pdf); require(_chk.metadata.get("author") == _AUTH, f"{os.path.basename(_pdf)}: author not stamped"); _chk.close()

# ============================ 6. 03_main_figures ============================
mf = os.path.join(PKG, "03_main_figures")
n_main = F["main_figures"]
for i in range(1, n_main + 1):
    for ext in ("png", "pdf"):
        src = os.path.join(FIG, f"Figure{i}.{ext}")
        require(os.path.exists(src), f"missing main figure file Figure{i}.{ext}")
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(mf, f"Figure{i}.{ext}"))
# Graphical abstract: "strongly recommended" by Cardiovascular Diabetology, ~920x300 px, uploaded
# under "figures". Its caption is baked into the image, as the journal requires.
for ext in ("png", "pdf"):
    _ga = os.path.join(FIG, f"GraphicalAbstract.{ext}")
    require(os.path.exists(_ga), f"missing GraphicalAbstract.{ext} — run figures/graphical_abstract.R")
    if os.path.exists(_ga):
        shutil.copy2(_ga, os.path.join(mf, f"GraphicalAbstract.{ext}"))

# ============================ 7. 04_supplementary ===========================
sup = os.path.join(PKG, "04_supplementary")
n_supp = F["supp_figures"]
si = new_doc(); si.add_heading("Supplementary Information", 1)

# ---- Supplementary Methods (added 2026-07-26, v4.2) -------------------------------------------
# The C1 length trim finished by MOVING mechanics out of the main Methods. That is only safe if the
# two shipped twins agree: SUPPLEMENTARY_INFORMATION.md is written wholesale from source, while the
# .docx used to pull ONLY "**Supplementary Figure Sn |" blocks by regex — so text appended to the
# source would have reached the .md and silently NOT the .docx. Both are rendered here from the same
# string, and gate_package asserts the section count matches across source, .md and .docx.
methtext = clean_md(rd(os.path.join(FIG, "SUPPL_METHODS.md")))
require(bool(methtext.strip()), "SUPPL_METHODS.md is empty or missing")
_n_meth = len(re.findall(r"^## Supplementary Methods ", methtext, flags=re.M))
require(_n_meth >= 15, f"only {_n_meth} Supplementary Methods sections found; expected the full set")
si.add_heading("Supplementary Methods", 2)
render_md(si, re.sub(r"^#\s+Supplementary Methods\s*$", "", methtext, flags=re.M))

# ---- Supplementary Results (added 2026-10-21, v4.8 A3.0; decision D21) ----------------------------------------------
# Rendered here from ONE string into both twins, after Supplementary Methods and before the figure legends, like the Methods above.
# A file with no section emits nothing: no empty heading in either twin. gate_package F45 asserts the section count across source,
# .md and .docx, the last sentence of every section read back from the .docx, and that every abbreviation is defined in the supplement.
_res_src = os.path.join(FIG, "SUPPL_RESULTS.md")
require(os.path.exists(_res_src), "figures/SUPPL_RESULTS.md is missing")
restext = clean_md(rd(_res_src))
_n_res = len(re.findall(r"^## Supplementary Results ", restext, flags=re.M))
if _n_res:
    si.add_heading("Supplementary Results", 2)
    render_md(si, re.sub(r"^#\s+Supplementary Results\s*$", "", restext, flags=re.M))

si.add_heading("Supplementary Figures", 2)
# The source file's own H1 is "# Paper 4 — Supplementary Figure Legends", which the .docx replaces
# with the heading above while the .md kept it — so the twins differed by the "4" in "Paper 4".
# Strip it from the .md too; the heading is emitted once, here, for both representations.
legtext = clean_md(rd(os.path.join(FIG, "SUPPL_FIGURES.md")))
legtext = re.sub(r"^#\s+Paper \d+\s+—\s+Supplementary Figure Legends\s*$", "",
                 legtext, flags=re.M).strip() + "\n"
embedded = 0
for i in range(1, n_supp + 1):
    img = os.path.join(FIG, f"SupplFig{i}.png")
    if os.path.exists(img):
        _shp = si.add_picture(img, width=Inches(6.5))
        # 2026-11-25: every figure prints at the full 6.5-inch width. The height cap of 2026-11-23 (panel1123 D2) is removed: it printed
        # S6 at 59% of that width (smallest text 3.2 pt) and S9 at 88%. Where an image and its legend are taller than the page (S6, S9),
        # Word puts the legend at the top of the next page; so that no legend sits above the next figure's image (the S9 legend once sat
        # above the S10 image), every figure after the first starts a new page. The image itself must fit the page.
        _sec = si.sections[-1]
        require(_shp.height <= _sec.page_height - _sec.top_margin - _sec.bottom_margin,
                f"Supplementary Figure S{i} is taller than the page at 6.5 inches wide")
        if embedded:
            si.paragraphs[-1].paragraph_format.page_break_before = True
        si.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        # Round 8 (figure addendum): bind the image to the legend that follows it. They are separate
        # paragraphs, so Word was free to break between them - S6 and S7 split, and the last page
        # held only the tail of the S7 legend.
        si.paragraphs[-1].paragraph_format.keep_with_next = True
        # ... and give the drawing alt text. Round 8 first wrote a pointer ("see the legend below"),
        # which is not the "concise descriptive alt text" the figure addendum asked for. It is now
        # DERIVED from this figure's own legend title, so it describes the figure and cannot drift.
        _lt = re.search(rf"\*\*Supplementary Figure S{i} \|\s*([^*]+?)\*\*", legtext)
        require(bool(_lt), f"no legend title to build alt text for Supplementary Figure S{i}")
        _alt = f"Supplementary Figure S{i}: " + " ".join(_lt.group(1).split()).rstrip(".") + "."
        _inl = si.paragraphs[-1].runs[0]._r.findall(
            ".//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr")
        for _d in _inl:
            _d.set("descr", _alt)
            _d.set("title", f"Supplementary Figure S{i}")
        embedded += 1
    m = re.search(rf"\*\*Supplementary Figure S{i} \|.*?(?=\n\n|\*\*Supplementary Figure|\Z)",
                  legtext, flags=re.S)
    require(bool(m), f"no legend found for Supplementary Figure S{i}")
    if m:
        # 2026-10-22 (v4.8 A3.3): collapse ASCII whitespace only. " ".join(x.split()) also folded U+00A0 into a space, which let Word break "P = 6.2 x 10^-42"
        # across two lines in the S4 legend although the source carried non-breaking spaces (verify_word W8b).
        p = si.add_paragraph(); add_inline(p, re.sub(r"[ \t\r\n]+", " ", m.group(0)).strip())
        p.paragraph_format.keep_together = True      # a legend does not split across pages by itself
        for r_ in p.runs:
            r_.font.size = Pt(9)
require(embedded == n_supp, f"embedded {embedded} supplementary figures, expected {n_supp}")
# The two shipped twins of Additional file 2 must be the SAME document. This paragraph reached the
# .docx and not the .md, so a numbers-multiset guard across the representation boundary showed
# 245 -> 247 and the .md never told the reader where the tables were. Built once, emitted twice.
# 2026-09-28: the note names the workbook by its Additional-file label, not its package file name, which
# the portal replaces at upload. The label comes from the upload map; the table count from the facts.
_tables_note = (f"Supplementary Tables S1–S{F['supp_tables']} are provided as Additional file "
                f"{LP.additional_file_number('04_supplementary/Supplementary_Tables.xlsx')}, an Excel "
                f"workbook whose contents sheet lists every table.")
si.add_heading("Supplementary Tables", 2)
si.add_paragraph(_tables_note)
# 2026-10-21 (v4.8 A3.0, D21): the supplement's own reference list, last. Entry N is printed as [SN] (plain text, not Word list
# numbering, which once printed 7.-53. against in-text [1]-[47]). An empty list emits no heading. gate_package F46 checks it.
_refs_src = os.path.join(FIG, "SUPPL_REFERENCES.md")
require(os.path.exists(_refs_src), "figures/SUPPL_REFERENCES.md is missing")
_supp_refs, _supp_ref_problems = LP.parse_supp_references(clean_md(rd(_refs_src)))
require(not _supp_ref_problems, f"SUPPL_REFERENCES.md: {_supp_ref_problems}")
if _supp_refs:
    si.add_heading("Supplementary References", 2)
    for _n, _body in _supp_refs:
        add_inline(si.add_paragraph(), f"[S{_n}] {_body}")
lib_docx.add_page_number_footer(si.sections[0])          # page numbers, as the manuscript (2026-09-28)
finalize(si, os.path.join(sup, "SUPPLEMENTARY_INFORMATION.docx"),
         af_title("04_supplementary/SUPPLEMENTARY_INFORMATION.docx"))
open(os.path.join(sup, "SUPPLEMENTARY_INFORMATION.md"), "w", encoding="utf-8").write(
    methtext.rstrip() + (("\n\n" + restext.rstrip()) if _n_res else "") + "\n\n" + legtext.rstrip()
    + "\n\n## Supplementary Tables\n\n" + _tables_note
    + (("\n\n## Supplementary References\n\n" + "\n\n".join(f"[S{_n}] {_b}" for _n, _b in _supp_refs)) if _supp_refs else "")
    + "\n")

for i in range(1, n_supp + 1):
    for ext in ("png", "pdf"):
        src = os.path.join(FIG, f"SupplFig{i}.{ext}")
        require(os.path.exists(src), f"missing supplementary figure file SupplFig{i}.{ext}")
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(sup, f"SupplFig{i}.{ext}"))
shutil.copy2(xlsx_path, os.path.join(sup, "Supplementary_Tables.xlsx"))

# ============================ 8. 05_source_data =============================
# The set is DERIVED from what the figure scripts actually read, so a new panel cannot silently
# ship without its data. Extra files backing supplementary TABLES are listed explicitly.
# 2026-10-21 (v4.8 A3.0f): the renderer reader (LP.scripts_reading), the table-only list, the search folders (LP.SOURCE_DATA_FOLDERS, which includes
# results/v48) and the resolver are all lib_package's, so Gate B1b and gate F44 read exactly what this build reads. A name found in two folders
# is REFUSED (LP.resolve_source_files), where the first folder used to win silently; a superseded v48 output never resolves.
READS, RENDER_OUT = LP.scripts_reading(FIG)
TABLE_ONLY = LP.TABLE_ONLY_SOURCE_FILES
SEARCH_DIRS = LP.source_search_dirs(BASE)

wanted = LP.wanted_source_files(READS)
sd = os.path.join(PKG, "05_source_data")
resolved, unresolved, refused = LP.resolve_source_files(wanted, SEARCH_DIRS, BASE)
for f, rel in resolved.items():
    shutil.copy2(os.path.join(BASE, rel), os.path.join(sd, f))
require(not unresolved, f"source-data files cited by figure scripts but not found on disk: {unresolved}")
for _m in refused:
    require(False, _m)

# ---- source-data manifest: figure -> file map, derived ----
# 2026-09-28: this file ships inside Additional file 4, so it is written for the journal's reader: no
# package folder names, no build-script names, no analysis-tree directories, and every row is labelled
# by the display item it backs (the preparation scripts used to appear under their own file names).
_AF4 = LP.additional_file_number("04_supplementary/Source_Data.zip")
_AF3 = LP.additional_file_number("04_supplementary/Supplementary_Tables.xlsx")
lines = ["# Source data manifest", "",
         f"Every source-data file shipped with the manuscript as Additional file {_AF4}, with the display",
         "item it backs. The map is derived from the files each figure is drawn from, so it cannot fall",
         "out of step with the figures.", "",
         "| Display item | Source-data file(s) |", "|---|---|"]
# 2026-10-21 (v4.8 A3.1): the calibration preparation script also names fig1_staging_stat.csv (an input it asserts against), which four other renderers read, so the
# derived label would have read "Figures 1 and 4; Supplementary Figures S7, S8 and S9". It prepares the data of Figure 1c and 1d only.
NAMED = {"prep_fig1.py": "Figure 1 (panel data preparation)",
         "prep_fig1_calibration.py": "Figure 1c and 1d (panel data preparation)",
         "suppfig6_staging_null.py": "Supplementary Figure S10b (staging permutation nulls)"}
def label(script):
    """Label a renderer by the file it WRITES, not by its own name. fig5.R and fig6.R render
    SupplFig6 and SupplFig7 since the 2026-07-25 main/supplementary split, so keying off the script
    name would have labelled two supplementary figures 'Figure 5' and 'Figure 6' in the manifest."""
    if script in NAMED:
        return NAMED[script]
    out = RENDER_OUT.get(script)
    if out:
        m = re.match(r"(SupplFig|Figure)(\d+)$", out)
        if m:
            return (f"Supplementary Figure S{m.group(2)}" if m.group(1) == "SupplFig"
                    else f"Figure {m.group(2)}")
    m = re.match(r"(supp)?fig(\d+)\.R", script)
    if m:
        return f"Supplementary Figure S{m.group(2)}" if m.group(1) else f"Figure {m.group(2)}"
    # A preparation script renders nothing; it is labelled by the display items whose renderer reads a
    # panel-data file it names (2026-09-28). Deriving the label keeps script names out of the manifest.
    return _prep_label(script)

def _and(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]

def _prep_label(script):
    panel = {f for f in READS.get(script, []) if resolved.get(f, "").startswith(("figures/data/",
                                                                                "figures/suppfig_data/"))}
    items = {label(r) for r in READS if RENDER_OUT.get(r) and set(READS[r]) & panel}
    main = sorted(int(re.match(r"Figure (\d+)$", i).group(1)) for i in items if re.match(r"Figure \d+$", i))
    supp = sorted(int(re.match(r"Supplementary Figure S(\d+)$", i).group(1))
                  for i in items if re.match(r"Supplementary Figure S\d+$", i))
    parts = []
    if main:
        parts.append(("Figure " if len(main) == 1 else "Figures ") + _and([str(n) for n in main]))
    if supp:
        parts.append(("Supplementary Figure " if len(supp) == 1 else "Supplementary Figures ")
                     + _and([f"S{n}" for n in supp]))
    require(bool(parts), f"source-data manifest: no display item reads the panel data {script} prepares")
    return ("; ".join(parts) or "Figure panels") + " (panel data preparation)"

for s in sorted((x for x in READS if READS[x]), key=lambda x: (label(x).startswith("Supplementary"), label(x), x)):
    files = ", ".join(f"`{f}`" for f in READS[s])
    lines.append(f"| {label(s)} | {files} |")
lines.append(f"| Supplementary Tables S1–S{F['supp_tables']} (Additional file {_AF3}) | " +
             ", ".join(f"`{f}`" for f in TABLE_ONLY) + " (plus the figure files above) |")
lines += ["",
          "## Not shipped as files",
          "Per-edge pipeline intermediates (the clumped instrument list for each exposure and the harmonised",
          "exposure–outcome file for each edge) are inputs to the harmonisation step described in the Methods",
          "and in the Supplementary Figure S3/S4 legends. They are not shipped, because they are per-trait",
          "extracts of third-party GWAS summary statistics. The analysis code in the repository named in the",
          "Declarations reproduces them from the source summary statistics listed in Supplementary Table S1,",
          "which are not redistributed.", ""]
# Final audit (round 10, m-11): the mediation files carry the T2D point fraction as computed, which the
# Results and the Figure 2 legend decline to report. Say so where the files are listed.
require("fig2_mediation.csv" in resolved, "fig2_mediation.csv is no longer shipped; update the reading note")
lines += ["## Reading note",
          "`fig2_mediation.csv`" + (" and `mediation_covariance_sensitivity.csv`"
                                  if "mediation_covariance_sensitivity.csv" in resolved else "") +
          " carry the T2D mediated fraction as a point value because the computation produces one. The",
          "paper reports the T2D fraction as an interval only, because it is too dependent on the unidentified",
          "instrument covariance to reduce to a point value (Results; Figure 2 legend).", ""]
# 2026-11-23 (panel1123 D3): the multivariable IVW P values in these files are the fitted regression's (t distribution); the text prints
# two-sided normal-theory values (Methods). Both example values are read from the shipped files here, never typed.
_PT = ["fig2_mediation.csv", "mediation_noukb.csv", "mvmr_cascade.csv", "mvmr_robust.csv", "mvmr_robust_v48.csv", "mvmr_hf_noukb.csv",
       "mvmr_apob.csv", "mvmr_lipid_fulldensity.csv"]   # 2026-11-23 (fix1123c m3): the last two were missing
require(all(_f in resolved for _f in _PT), f"a file the P-value reading note names is not shipped: {[_f for _f in _PT if _f not in resolved]}")
# 2026-11-23 (fix1123c m3): the list is CHECKED, not trusted. Every shipped CSV whose multivariable IVW P (direct_p beside
# direct_b/direct_se, or the MVMR-IVW rows of b/se/p) exceeds the two-sided normal-theory P of its estimate and SE (log10 > 0.02)
# must be named; the two named files without an SE column (fig2_mediation.csv, mvmr_robust.csv) carry mvmr_cascade.csv's values.
import math as _math
_pt_scan, _pt_found = 0, set()
for _fn in sorted(resolved):
    if not _fn.endswith(".csv") or not os.path.exists(os.path.join(sd, _fn)):
        continue
    _pt_scan += 1
    _rows = list(csv.DictReader(open(os.path.join(sd, _fn), encoding="utf-8")))
    _cols = set(_rows[0]) if _rows else set()
    if {"direct_b", "direct_se", "direct_p"} <= _cols:
        _trip = [(_r["direct_b"], _r["direct_se"], _r["direct_p"]) for _r in _rows]
    elif {"estimator", "b", "se", "p"} <= _cols:
        _trip = [(_r["b"], _r["se"], _r["p"]) for _r in _rows if _r["estimator"] == "MVMR-IVW"]
    else:
        continue
    for _b, _s, _p in _trip:
        try:
            _bv, _sv, _pv = float(_b), float(_s), float(_p)
        except ValueError:
            continue
        _pnv = _math.erfc(abs(_bv / _sv) / _math.sqrt(2)) if _sv > 0 else 0.0
        if _pv > 0 and _pnv > 0 and _math.log10(_pv) - _math.log10(_pnv) > 0.02:
            _pt_found.add(_fn)
            break
require(_pt_scan >= 50, f"the P-convention scan read only {_pt_scan} source-data CSVs")
require(_pt_found == set(_PT) - {"fig2_mediation.csv", "mvmr_robust.csv"},
        f"the P-value reading note's file list disagrees with the shipped CSVs: unnamed {sorted(_pt_found - set(_PT))}, "
        f"named but conventional {sorted(set(_PT) - _pt_found - {'fig2_mediation.csv', 'mvmr_robust.csv'})}")
def _sci(x):
    _m, _e = f"{x:.1e}".split("e")
    _sup = str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
    return f"{_m} \u00d7 10{str(int(_e)).translate(_sup)}"
_f2 = {_r["exposure"]: _r for _r in csv.DictReader(open(os.path.join(sd, "fig2_mediation.csv"), encoding="utf-8"))}
_casc = [_r for _r in csv.DictReader(open(os.path.join(sd, "mvmr_cascade.csv"), encoding="utf-8"))
         if _r["exposure"] == "BMI" and _r["outcome"] == "HF" and f"{float(_r['direct_p']):.3g}" == f"{float(_f2['BMI']['direct_p']):.3g}"]
require(len(_casc) == 1, "the BMI direct-effect fit of fig2_mediation.csv is not one row of mvmr_cascade.csv")
if len(_casc) == 1:
    import math as _math
    _z = float(_casc[0]["direct_b"]) / float(_casc[0]["direct_se"])
    _pn = _math.erfc(abs(_z) / _math.sqrt(2))
    lines += ["In " + ", ".join(f"`{_f}`" for _f in _PT[:-1]) + f" and `{_PT[-1]}`, the multivariable IVW *P* values are those of the fitted",
              "regression (t distribution). The paper prints two-sided normal-theory *P* values computed from each estimate and its",
              "standard error (Methods), so the two can differ, most for very small values: for BMI's direct effect on heart failure",
              f"the text prints {_sci(_pn)} and the files carry {_sci(float(_f2['BMI']['direct_p']))}.", ""]
# 2026-11-23 (panel1123 D7): the superseded edge-level staging bootstrap still ships beside the node bootstrap the paper reports.
if "fig1_bootstrap.csv" in resolved and "fig1_bootstrap_v48.csv" in resolved:
    _bo = {_r["stat"]: _r["value"] for _r in csv.DictReader(open(os.path.join(sd, "fig1_bootstrap.csv"), encoding="utf-8"))}
    _bn = {_r["stat"]: _r["value"] for _r in csv.DictReader(open(os.path.join(sd, "fig1_bootstrap_v48.csv"), encoding="utf-8"))}
    lines += [f"`fig1_bootstrap.csv` holds an earlier bootstrap of the staging concordance that resampled edges ({_bo['ci_lo']}\u2013{_bo['ci_hi']}),",
              f"which the paper no longer reports; the interval it reports resamples nodes and is in `fig1_bootstrap_v48.csv`",
              f"({_bn['ci_lo']}\u2013{_bn['ci_hi']}).", ""]
_sdm_txt = "\n".join(lines)
# Reader-facing: the manifest may name its CSVs, and nothing of the build tree.
_sdm_bad = re.findall(r"05_source_data|scripts/|figures/|results/|data/|[\w-]+\.(?:py|R|sh)\b|CKM Paper|"
                      r"Origin in the analysis tree", _sdm_txt)
require(not _sdm_bad, f"SOURCE_DATA_MANIFEST.md carries build-tree language: {sorted(set(_sdm_bad))[:6]}")
open(os.path.join(sd, "SOURCE_DATA_MANIFEST.md"), "w", encoding="utf-8").write(_sdm_txt)

# ---- Additional file 4: ONE physical upload ------------------------------------------------------
# Round 5 (M5). The journal requires each Additional file to be a single, sequentially named upload.
# The inventory declared "Additional file 4 | PDF" for seven SupplFig PDFs and "Additional file 5 |
# CSV" for forty-seven CSVs — many files described as one. The PDFs are no longer a separate
# additional file at all, because Additional file 2 already EMBEDS every supplementary figure; the
# source data is bundled here into the one ZIP the inventory now declares. The loose CSVs stay in
# 05_source_data/ for the deposit and for anyone reading the package directly.
import zipfile
_afz = os.path.join(PKG, "04_supplementary", "Source_Data.zip")
with zipfile.ZipFile(_afz, "w", zipfile.ZIP_DEFLATED) as _z:
    for _f in sorted(os.listdir(sd)):
        _z.write(os.path.join(sd, _f), _f)
_n_zip = len(zipfile.ZipFile(_afz).namelist())
require(_n_zip == len(os.listdir(sd)),
        f"Source_Data.zip holds {_n_zip} entries but 05_source_data has {len(os.listdir(sd))}")
require(_n_zip > 40, f"Source_Data.zip holds only {_n_zip} entries — the source-data set is missing")

# ============================ 9. _author_todo ===============================
over_full = F["abstract_full_words"] > 350
over_cap = F["abstract_cap_words"] > 250
# 2026-09-28: the deposit item is DERIVED from manifest/DEPOSIT.json (the release the statements name,
# the latest released version and the package it archives), and states the step that creates the
# Zenodo version (publishing a GitHub Release, not pushing a tag) and the online check that closes it.
# (2026-09-28) It also lists what must precede the commit: rebuild the deposit, stage it, then run the offline
# verify_repo.py. The offline check runs AFTER `git add -A` because two of its checks read the git index (every
# deposit file tracked; index equal to the folder) and fail on a rebuilt but unstaged deposit. The --release
# check compares the tag with the local commit only, so without these steps a stale commit would pass it.
_released = LP.semver(DEP["version"]) is not None and LP.semver(DEP["version"]) >= LP.semver(CITED_RELEASE)
_unreleased_clause = ("" if DEP["version_archives_package"] == PREV_PKG
                      else f"; package {PREV_PKG} was not released")
if not _released:
    _deposit_item = (
        f"- [ ] **Deposit release.** Release {DEP['version']} archives the code of package "
        # 2026-10-21 (v4.8 A1d): was the typed "package v4.6 was not released". The clause is derived from PREV_PKG and is
        # omitted when the archived package IS the previous one (no unreleased package then lies between the two).
        # 2026-12-13 (v126/nhan1213, release v1.2.7): the Methods no longer name the release (the author removed that sentence, second Methods map).
        f"{DEP['version_archives_package']}{_unreleased_clause}. The Declarations,\n"
        f"      STROBE-MR item 19 and the cover letter name release {CITED_RELEASE} under concept DOI "
        f"{DEP['concept_doi']}.\n"
        f"      After the final revision, and before committing: from `paper 4/independent_build/` run\n"
        f"      `python scripts/build_repo.py`; then, from `paper 4/`, run `git -C repo add -A`; then run\n"
        f"      `python scripts/verify_repo.py` from `paper 4/independent_build/`, which must report 0 FAILED,\n"
        f"      including its check that no build-tree source is newer than its deposited copy and its check\n"
        f"      that the git index holds what the deposit folder holds (the first fails if the rebuild is\n"
        f"      skipped, the second if the `git add` is). Only then commit `paper 4/repo`, tag exactly\n"
        f"      {CITED_RELEASE}, push, and publish a GitHub Release for that tag; publishing the Release is what\n"
        f"      creates the Zenodo version. Then run\n"
        f"      `python scripts/verify_repo.py --release`, which confirms that the latest Zenodo version under the\n"
        f"      concept DOI is {CITED_RELEASE}, that it points at the {CITED_RELEASE} tree, and that the tag holds\n"
        f"      the committed deposit, the refit scripts and their plan, and every file the workbook's contents\n"
        f"      sheet names. Tagging any other name needs a rebuild of this package, because the release label\n"
        f"      is printed in the statements.")
else:
    _deposit_item = (
        f"- [ ] **Deposit release.** Release {CITED_RELEASE} is recorded in manifest/DEPOSIT.json as the latest\n"
        f"      version under concept DOI {DEP['concept_doi']}"
        # 2026-10-21 (v4.8 A1d): say which package the published release archives when it is not this one.
        + (f" (it archives the code of\n      package {DEP['version_archives_package']}, not of {PKG_VERSION})"
           if DEP["version_archives_package"] != PKG_VERSION else "")
        + f". Run `python scripts/verify_repo.py --release`\n"
        f"      once more before submitting, and tick this item when it passes.")
# (2026-09-28) A per-variant file from a controlled-access cohort is deposited only on the authors' confirmation
# (lib_package.PER_VARIANT_CONFIRMED). The confirmation is recorded in the Done list below, where the authors see
# it; any other listed file refuses the build until its own dated line is added. The count is read from the file.
_PV_FILE = "koges_dm_bmi_persnp_wald.csv"
require(set(LP.PER_VARIANT_CONFIRMED) == {_PV_FILE},
        f"lib_package.PER_VARIANT_CONFIRMED lists {sorted(LP.PER_VARIANT_CONFIRMED)}; AUTHOR_TODO records the "
        f"confirmation for {_PV_FILE} only, so add a dated Done line for any other file")
with open(os.path.join(RES, _PV_FILE), encoding="utf-8") as _fh:
    _pv_rows = list(csv.DictReader(_fh))
_pv_dp = max((len(v.split(".")[1]) if "." in v else 0) for r in _pv_rows for k, v in r.items() if k != "SNP")
require(len(_pv_rows) == len({r["SNP"] for r in _pv_rows}) and _pv_dp <= 3,
        f"{_PV_FILE}: {len(_pv_rows)} rows, up to {_pv_dp} decimals; the Done line says one row per SNP, at 3 dp")
# (2026-09-28) The Done line also says these values are unchanged from the v4.6 source data and already public in
# the latest released deposit. Both are read here: Figure S6c (fig5_source.csv panel c) in the frozen v4.6 package,
# and the same file at the released tag of paper 4/repo (read with `git show`, which changes nothing).
_pv_set = {(r["SNP"], float(r["wald"]), float(r["wald_se"])) for r in _pv_rows}
def _s6c(text):
    return {(r["row"], float(r["b"]), float(r["se"])) for r in csv.DictReader(text.splitlines()) if r["panel"] == "c"}
with open(os.path.join(ROOT, "submission package v4.6", "05_source_data", "fig5_source.csv"), encoding="utf-8") as _fh:
    _pv_v46 = _s6c(_fh.read())
_pv_git = subprocess.run(["git", "-C", os.path.join(ROOT, "repo"), "show",
                          f"{DEP['version']}:source_data/fig5_source.csv"],
                         capture_output=True, encoding="utf-8")
require(_pv_git.returncode == 0,
        f"cannot read source_data/fig5_source.csv at release {DEP['version']}: {_pv_git.stderr.strip()[:200]}")
_pv_rel = _s6c(_pv_git.stdout)
require(_pv_set == _pv_v46 and _pv_set == _pv_rel,
        f"{_PV_FILE} differs from Figure S6c: {sorted(_pv_set ^ _pv_v46)[:4]} vs v4.6, "
        f"{sorted(_pv_set ^ _pv_rel)[:4]} vs {DEP['version']}; the Done line says the values are already public")
_PV_N = ("one two three four five six seven eight nine".split()[len(_pv_rows) - 1]
         if 1 <= len(_pv_rows) <= 9 else str(len(_pv_rows)))
# (2026-09-28) Two author confirmations recorded in the Done list. The co-authors' degrees are read from the
# title page's "Author details"; the Done line's account of the ethics statement is checked against the
# Declarations the package ships.
_DEG_ADDED = ("Son Tung Nguyen", "Trang Huyen Nguyen")
_deg_of = {_a[0].strip(): _a[1].strip() for _a in _authors}
require(all(_deg_of.get(_nm) for _nm in _DEG_ADDED),
        f"title page 'Author details': no degree for {[_nm for _nm in _DEG_ADDED if not _deg_of.get(_nm)]}")
_deg_done = " and ".join(f"{_deg_of.get(_nm, '?')} ({_nm})" for _nm in _DEG_ADDED)
require("so no new ethics approval or participant consent was required" in " ".join(decl_md.split()),
        "DECLARATIONS: the ethics statement no longer says no new approval or consent was required, as the "
        "AUTHOR_TODO Done line records")
_upload_list = "; ".join(f"`{os.path.basename(p)}` as `{n}`" for p, n in
                         sorted(LP.UPLOAD_NAMES.items(), key=lambda kv: LP.additional_file_number(kv[0])))
# 2026-11-11 (release v1.2.6; the item deferred at v1.2.5): the co-authors' written confirmations. The co-authors are
# derived from the title page's "Author details": every author except the one whose ORCID the manuscript prints, which is
# the corresponding author's alone. A confirmation is listed only when the corresponding author reports it (dated).
# 2026-11-14: Wang's first confirmation predated the authorship change of that day; the corresponding author reported the same
# day that Wang has reconfirmed the changed version, so the record gives both dates.
# 2026-11-20: open items added for the portal competing-interests field and the co-authors' review of the graphical abstract;
# S.F.'s affiliations were settled the same day (3 and 9); the confirmations must cover the text of 2026-11-20.
# 2026-12-04 (fix1204): the corresponding author reported every co-author's confirmation.
_CONFIRMED = (("Son Tung Nguyen", "reported 2026-12-04"), ("Nhan Nguyen", "reported 2026-12-04"),
              ("Trang Huyen Nguyen", "reported 2026-12-04"), ("Ko-Ting Chen", "reported 2026-12-04"),
              ("Chao-Yung Wang", "2026-11-11; reconfirmed 2026-11-14 after the change of author order, affiliation numbers and "
                                 "corresponding authors; reported again 2026-12-04"),
              ("Segun Fatumo", "reported 2026-12-04"))
_co = [_a[0].strip() for _a in _authors if _a[2] not in _ms_orcids]
require(len(_ms_orcids) == 1 and len(_co) == _n_auth - 1 >= 2,
        f"AUTHOR_TODO: cannot tell the corresponding author from the co-authors (manuscript ORCIDs {sorted(_ms_orcids)}, "
        f"{len(_co)} co-authors of {_n_auth})")
require(all(_nm in _co for _nm, _d in _CONFIRMED), f"AUTHOR_TODO: a recorded confirmation names a non-co-author: {_CONFIRMED}")
# 2026-12-05 (fix1204): the request to send the December changes leads the item, so the item cannot be read as done.
_confirm_item = (
    "- [ ] **Co-authors' written confirmations.** Open: send the text changes of 2026-12-04 and 2026-12-05 (sections\n"
    f"      listed below) to all {len(_co)} co-authors and record each one's written approval of them here. Before upload, also\n"
    "      hold each co-author's written confirmation\n"
    "      of authorship and author order, degree, affiliations, contribution role, competing interests\n"
    "      (including any concurrent employment), funding and approval of the submitted text, including the\n"
    "      large-language-model disclosure, which was revised on 2026-11-12 and again on 2026-11-21. The co-authors\n"
    f"      are {', '.join(_co[:-1])} and {_co[-1]}. Reported to date by the corresponding author:\n"
    f"      {'; '.join(f'{_nm} ({_d})' for _nm, _d in _CONFIRMED)}. Record each further confirmation here.\n"
    "      The text, the competing interests, N.N.'s contribution roles and S.F.'s address and affiliations changed on 2026-11-20,\n"
    "      the text again on 2026-11-21 and 2026-11-22, the Funding statement (S.F.'s UKRI/MRC grant) on 2026-11-22, and the\n"
    "      text again on 2026-11-23, 2026-11-24 and 2026-11-26. The text changed again on 2026-12-04 and 2026-12-05, after the\n"
    "      confirmations reported on 2026-12-04 (Methods, Discussion, Figure 1 legend, STROBE-MR items 9b and 15, Research\n"
    "      Insights). Every confirmation, including those above, must cover the version to be\n"
    "      submitted and confirm together the author order, the equal first authorship, both corresponding authors and each\n"
    "      author's contribution roles.")
todo = f"""# Author to-do before submission — CKM Paper 4

Everything below needs an action, information or a decision that only the authors can supply.

## Required
{_deposit_item}
- [ ] **Portal upload.** Upload only the files `README_SUBMISSION.md` lists under "What goes to the
      journal", and give the {len(LP.UPLOAD_NAMES)} Additional files the names the manuscript declares:
      {_upload_list}. Decide whether to upload `TITLE_PAGE.docx` or to enter the authors' degrees
      and ORCIDs in the portal author fields: the title page gives {_tp_gives}, and the manuscript
      .docx gives {_ms_gives}. Check that the portal lists exactly {len(LP.UPLOAD_NAMES)} additional
      files, in that order.
- [ ] **Portal competing-interests field.** Enter the "Competing interests" statement of DECLARATIONS.docx
      in the portal field word for word.
- [ ] **Journal collection.** Submit to the collection "Cardiovascular-Kidney-Metabolic (CKM)
      Syndrome: Risk Stratification, Prognostic Implications and Therapeutic Innovation" (submission
      deadline {COLLECTION_DEADLINE}). The cover letter names it; select it in Snapp if the submission form
      asks.
- [ ] **Graphical abstract.** Show `03_main_figures/GraphicalAbstract.png` to N.N. and S.F. before upload,
      and rebuild it only if they ask. Then upload it in the figures slot; the journal
      accepts JPEG, PNG or SVG for the graphical abstract, not PDF.
- [ ] **Portal PDF check.** Inspect the portal-generated PDF at 100% zoom: the Abstract, Table 1,
      Figures 2 and 4, Supplementary Figure S6, the Declarations and every link.
{_confirm_item}
- [ ] **Author approval.** All authors approve the exact portal-generated PDF, and no file from {PREV_PKG}
      or an earlier package is selected in the portal.
- [ ] **Reviewer suggestions.** Enter any suggested or excluded reviewers in the Snapp reviewer fields,
      not in the cover letter: the letter fills exactly one page, so an added line pushes its signature
      onto a second. If the letter itself must change, edit `figures/COVER_LETTER.md` and rebuild, so
      that COVER_LETTER.docx and COVER_LETTER.md stay the same text.
- [ ] **Reference re-check.** On the upload day, re-check every entry of the reference list against
      PubMed or Crossref (title, first author, year, journal, volume, pages), and check that the
      portal's bibliographic export matches the manuscript's numbered list. Lu et al. 2026
      (online 2026-10-27) still had no volume, article number or PMID on 2026-11-12: add them if assigned.
- [ ] **Submission date.** The cover letter is dated with the day the package was assembled
      ({date.today().isoformat()}). If the upload day is not the build day, rebuild on the upload day,
      which also writes a new manifest and a new archive.

## Done, and no longer author decisions
- [x] TPMI and KoGES data-access wording CONFIRMED by the authors (2026-09-23), unchanged as
      written: the statistics are available from the respective consortia under their data-access
      policies, and TPMI is cited via its cohort-descriptor paper (Yang HC et al., Nature
      2025;648:117-127). DECLARATIONS.docx and Supplementary Table S1.
- [x] Large-language-model disclosure CONFIRMED by the authors (2026-09-23) as then written; it was
      revised on 2026-11-12 and again on 2026-11-21 and is to be reconfirmed under "Co-authors' written
      confirmations":
      Methods, "Software and reproducibility", naming both tools and the three roles the assistance
      took, and stating that the authors specified the analyses, verified the outputs, approved the
      final manuscript and figures, and take responsibility for the work. Cardiovascular Diabetology
      requires the statement in Methods.
- [x] KoGES per-variant deposit CONFIRMED by the corresponding author (2026-09-28): the {_PV_N} per-SNP
      Wald ratios and their SEs at 3 dp, unchanged from the v4.6 source data and already public in
      deposit {DEP['version']}, may be deposited as `results/{_PV_FILE}` and shipped in
      the source data (Additional file {_AF4}).
- [x] Ethics statement CONFIRMED by the corresponding author (2026-09-28): no ethics committee was
      involved; the ethics statement says no new approval or consent was required.
- [x] Co-author degrees supplied by the corresponding author (2026-09-28): {_deg_done},
      in place of the 2026-08-14 decision to omit them.
- [x] Target journal chosen: **Cardiovascular Diabetology**. Citations are converted to numbered
      Vancouver at build time by `scripts/lib_vancouver.py` ({F['references_cited']} references, ordered by
      first appearance); the shipped .docx and .md carry the numbers, and the gate re-derives them.
- [x] Abstract is {ABS_WORD_RULE} words by Microsoft Word's counting rule (whitespace and en or em dashes split
      words), which is the count the journal applies; the package's own count (whitespace-separated, standalone operators excluded) is {F['abstract_full_words']}.
      The package's own Word-count check opens the shipped .docx in Word, measures it
      against the 350-word limit{'' if not over_full else ' — STILL OVER, FIX BEFORE SUBMITTING'}
      (verify_word W4a) and requires Word's count to equal the number stated here (W4d),
      structured Background / Methods / Results / Conclusions as the journal requires. A shorter
      {F['abstract_cap_words']}-word variant is kept in the build source for a journal with a
      stricter cap; it is deliberately NOT shipped, so the package contains one abstract only.
- [x] Main text is {F['main_text_words']:,} words (Introduction {F['word_counts']['INTRODUCTION']:,},
      Methods {F['word_counts']['METHODS']:,}, Results {F['word_counts']['RESULTS']:,},
      Discussion {F['word_counts']['DISCUSSION']:,}, Conclusions {F['word_counts']['CONCLUSIONS']:,}).
      Cardiovascular Diabetology sets no main-text limit for Research articles, so no trim is needed.
- [x] Graphical abstract (920 x 300 px, caption baked in) and the Research Insights table are built
      and included; the graphical abstract still goes to the co-authors before upload (Required, above).

- [x] Conceptual-panel redraw (Figure 1b staged DAG, Figure 2a cartoon) NOT pursued: the art style
      is left as it is unless the editor asks (figures/BIORENDER_SPEC.md is kept if one does).
"""
open(os.path.join(PKG, "_author_todo", "AUTHOR_TODO.md"), "w", encoding="utf-8").write(todo)
# Round 10: README_SUBMISSION listed items as outstanding that this list had already marked done - two
# hand-maintained copies of one fact. The README now reads the open items from the list above.
_req = todo.split("## Required", 1)[1].split("\n## ", 1)[0]
TODO_OPEN = re.findall(r"^- \[ \] \*\*(.+?)\.\*\*", _req, re.M)
require(TODO_OPEN and len(TODO_OPEN) == _req.count("- [ ]"),
        "AUTHOR_TODO: every open Required item must start with a bold label the README can read")

# ---- R environment lockfile (round-2 item B-2 #22) ----
_lock = os.path.join(BASE, "manifest", "renv.lock")
require(os.path.exists(_lock), "manifest/renv.lock missing — run scripts/build_renv_lock.R")
if os.path.exists(_lock):
    shutil.copy2(_lock, os.path.join(PKG, "renv.lock"))

# ============================ 10. README ====================================
# renv.lock facts are READ from the lockfile, so the README cannot claim an R version or a package
# count the deposit does not actually record.
_lockj = json.load(open(os.path.join(PKG, "renv.lock"), encoding="utf-8"))
r_ver = _lockj["R"]["Version"]
n_pkgs = len(_lockj["Packages"])
w = F["word_counts"]
# Counts quoted in the README are DERIVED here, never typed: the previous cut claimed a "23-item"
# checklist that has 22 rows and a code deposit of "scripts 01-35" that runs to 58.
_strobe = rd(os.path.join(FIG, "STROBE_MR_CHECKLIST.md"))
n_strobe_rows = len([ln for ln in _strobe.splitlines()
                     if ln.startswith("| **") and "| STROBE-MR item |" not in ln])
_nums = sorted({int(re.match(r"^(\d+)", f).group(1))
                for f in os.listdir(os.path.join(BASE, "scripts")) if re.match(r"^\d", f)})
script_lo, script_hi = "%02d" % _nums[0], "%02d" % _nums[-1]

_fig_rows = []
for _rs in sorted(glob.glob(os.path.join(FIG, "fig*.R")) + glob.glob(os.path.join(FIG, "suppfig*.R"))
                  + glob.glob(os.path.join(FIG, "graphical_abstract.R"))):
    if os.path.basename(_rs).startswith("_"):
        continue                                   # retired, kept for provenance only
    _nm = re.findall(r'save_fig\([^,]+,\s*"([^"]+)"', rd(_rs))
    if _nm:
        _fig_rows.append(f"| `figures/{os.path.basename(_rs)}` | "
                         + ", ".join(_nm) + " |")
# graphical_abstract.R writes through ragg/cairo directly rather than save_fig, so the parse above
# cannot see it. Named explicitly instead of loosening the regex, which would start matching prose.
_fig_rows.append("| `figures/graphical_abstract.R` | GraphicalAbstract |")
require(len(_fig_rows) == F["main_figures"] + F["supp_figures"] + 1,
        f"the README figure mapping resolved {len(_fig_rows)} renderers for "
        f"{F['main_figures']} main + {F['supp_figures']} supplementary + 1 graphical abstract — "
        f"a renderer is missing, retired or double-claimed")
fig_map = "| Script | Renders |\n|---|---|\n" + "\n".join(_fig_rows)
abs_w = F["abstract_full_words"]
# References with a PubMed record vs those resolved elsewhere. A3.6 (2026-10-23): the label of each entry without a PMID is DERIVED from its own DOI's registrant prefix, not typed for all
# of them (A3.4f's Lumbers 2020 is a medRxiv preprint, resolved through Crossref, and was printed as 'software/data deposit through DataCite'). A prefix not in the table stops the build.
# 2026-10-27 (v4.8 A5.2, B14a): '10.64898' added for Sharma and Levin 2026 (a medRxiv preprint posted 2026-07-10). Checked against the registry that day: api.crossref.org/prefixes/10.64898 names the member
# openRxiv (the organisation that now registers the bioRxiv/medRxiv DOIs), and the work's Crossref record is type posted-content, institution medRxiv, subtype preprint.
_NOPM_KIND = {"10.1101": ("preprint", "Crossref"),                    # Cold Spring Harbor Laboratory: bioRxiv / medRxiv
              "10.64898": ("preprint", "Crossref"),                   # openRxiv: bioRxiv / medRxiv from 2026
              "10.1186": ("online-first article", "Crossref"),        # BioMed Central; 2026-11-12: Lu 2026 (Cardiovasc Diabetol, online 2026-10-27, no PubMed record yet)
              "10.5281": ("software/data deposit", "DataCite")}       # Zenodo
_n_pm = sum(1 for k in VAN_ORDER if VAN.has_pmid(VAN_MASTER[k]))
_nopm = {}
for _k in VAN_ORDER:
    if VAN.has_pmid(VAN_MASTER[_k]):
        continue
    _pref = (VAN_MASTER[_k].get("doi") or "").split("/")[0]
    require(_pref in _NOPM_KIND, f"the reference {_k} has no PMID and its DOI prefix {_pref!r} is not in the README's registry table {sorted(_NOPM_KIND)}")
    if _pref in _NOPM_KIND:
        _nopm[_NOPM_KIND[_pref]] = _nopm.get(_NOPM_KIND[_pref], 0) + 1
require(_n_pm + sum(_nopm.values()) == len(VAN_ORDER) == F["references_cited"],
        f"the README's reference parts ({_n_pm} PubMed + {sum(_nopm.values())} others) do not sum to the {F['references_cited']} references cited")
_refs_line = (f"{F['references_cited']} references resolved against their registries ({_n_pm} in PubMed"
              + "".join(f", {n} {kind}{'s' if n > 1 else ''} through {agency}" for (kind, agency), n in sorted(_nopm.items()))
              + ")")
require(len(VAN_ORDER) == F["references_cited"],
        f"the reference builder numbers {len(VAN_ORDER)} references, the canonical facts {F['references_cited']}")

# ---- the upload set (2026-09-28) -----------------------------------------------------------------
# What is uploaded, and under which name, is DERIVED: the Additional files come from the upload map that
# gate F24 also reads, and every listed file must exist in this package.
_UPLOAD = ([("Manuscript", "01_manuscript/CKM_Paper4_manuscript.docx", "as is"),
            ("Cover letter", "02_cover_declarations/COVER_LETTER.docx", "as is"),
            ("Title page", "02_cover_declarations/TITLE_PAGE.docx",
             _TP_ROW)]
           + [(f"Figure {i}", f"03_main_figures/Figure{i}.pdf", "as is (PDF)") for i in range(1, n_main + 1)]
           + [("Graphical abstract", "03_main_figures/GraphicalAbstract.png",
               "in the figures slot (PNG; the journal accepts JPEG, PNG or SVG here, not PDF)")])
for _p, _n in sorted(LP.UPLOAD_NAMES.items(), key=lambda kv: LP.additional_file_number(kv[0])):
    _UPLOAD.append((f"Additional file {LP.additional_file_number(_p)}", _p, f"`{_n}`"))
for _it, _p, _how in _UPLOAD:
    require(os.path.exists(os.path.join(PKG, *_p.split("/"))), f"README upload set names {_p}, which is not in the package")
_upload_tbl = "\n".join(["| Portal item | Package file | Upload as |", "|---|---|---|"]
                        + [LP.upload_row(_p) if _it.startswith("Additional file") else f"| {_it} | `{_p}` | {_how} |"
                           for _it, _p, _how in _UPLOAD])
_twb_note = ("" if LP.INCLUDE_TWB else
             " and analysis steps " + " and ".join(re.match(r"(\d+[a-z]?)_", s).group(1)
                                                   for s in LP.TWB_ONLY_SCRIPTS)
             + " (the Taiwan Biobank waist comparator, which this version does not report)")
# (2026-09-28) The deposit builder is not in the release: it excludes itself, because its table of local
# absolute paths is what it rewrites. The README says so rather than implying every build script is deposited.
require(os.path.isfile(os.path.join(BASE, "scripts", "build_repo.py")), "scripts/build_repo.py is missing")
_excl_note = ", except the deposit builder (`scripts/build_repo.py`)" + _twb_note
# 2026-10-21 (v4.8 A1e): what the CITED release actually holds is read from its git tree, not typed. v4.8's README said
# the release "holds all of those as published" while v1.2.4 stops at step 81 (the G0 steps 82a-82w and 17b/17n are newer).
# Until cited_version moves to a release that holds them, the sentence names what it lacks. Only when the cited release
# IS the published one: an unreleased cited version is described as "once it is published".
try:
    _not_in_release, _held_n = LP.release_missing_scripts(
        os.path.join(ROOT, "repo"), DEP["version"], os.path.join(BASE, "scripts"),
        () if LP.INCLUDE_TWB else LP.TWB_ONLY_SCRIPTS)
except Exception as _e:                                                       # noqa: BLE001 - becomes a build problem
    require(False, f"README: cannot derive what release {DEP['version']} holds: {_e}")
    _not_in_release = []
if _released:
    _excl_note += LP.scripts_not_in_release(_not_in_release)
# 2026-12-13 (v126/nhan1213, release v1.2.7): the Methods no longer name the release (the author removed that sentence, second Methods map).
_deposit_line = (f"The Declarations, STROBE-MR item 19 and the cover letter name release {CITED_RELEASE} "
                 f"under concept DOI {DEP['concept_doi']}; "
                 + ("publishing that release is the open deposit item above." if not _released
                    else "that release is published."))

readme = f"""# Submission package {PKG_VERSION} — CKM Paper 4

**Title:** {TITLE}
**Corresponding authors:** Bertrand Chin-Ming Tan, PhD (btan@mail.cgu.edu.tw), ORCID 0000-0002-2218-7115; Segun Fatumo, PhD (s.fatumo@qmul.ac.uk), ORCID 0000-0003-4525-3362.
**Target journal (primary):** Cardiovascular Diabetology; thematic alternatives JAHA and
Circulation: Genomic and Precision Medicine.
**Assembled:** {date.today().isoformat()} by `independent_build/scripts/build_submission_v1.py`.
All files are COPIES — the working tree under `paper 4/independent_build/` is untouched.

## Contents
```
submission package {PKG_VERSION}/
├── 01_manuscript/
│   ├── CKM_Paper4_manuscript.docx      main manuscript, numbered Vancouver citations
│   └── *.md                            editable sections (Introduction, Methods, Results,
│                                       Discussion, Conclusions, List of abbreviations,
│                                       Research Insights, Abstract, Figure legends)
├── 02_cover_declarations/
│   ├── COVER_LETTER.docx / .md
│   ├── TITLE_PAGE.docx / .md           title, authors, degrees and ORCIDs, affiliations, keywords
│   ├── DECLARATIONS.docx / .md
│   └── STROBE_MR_CHECKLIST.docx / .md  {n_strobe_rows}-row map (Skrivankova 2021, PMID 34698778)
├── 03_main_figures/                    Figure1–Figure{n_main} + GraphicalAbstract, PNG + vector PDF
├── 04_supplementary/
│   ├── SUPPLEMENTARY_INFORMATION.docx  Supplementary Methods 1–{_n_meth}, Supplementary Results 1–{_n_res}, Supplementary References and the legends for Supplementary Figures S1–S{n_supp}, with the figures embedded
│   ├── SupplFig1–SupplFig{n_supp}             PNG + vector PDF
│   └── Supplementary_Tables.xlsx       S1–S{F['supp_tables']} across {F['supp_table_sheets'] - 1} table worksheets
├── 05_source_data/                     per-figure source values + SOURCE_DATA_MANIFEST.md
├── _author_todo/AUTHOR_TODO.md         the only outstanding work
├── renv.lock                           R environment the analysis ran in (R {r_ver}, {n_pkgs} packages)
├── README_SUBMISSION.md
└── MANIFEST_checksums.txt              md5 + size for every file
```

## The manuscript in numbers
Every figure below is derived from the source files by `scripts/derive_facts.py` at build time and
asserted by `scripts/gate_package.py`; none is hand-maintained.

| | |
|---|---|
| Abstract | {F['abstract_full_words']} words full / {F['abstract_cap_words']} words cap variant (whitespace count, standalone operators excluded) |
| Introduction | {w['INTRODUCTION']:,} words |
| Methods | {w['METHODS']:,} words |
| Results | {w['RESULTS']:,} words |
| Discussion | {w['DISCUSSION']:,} words |
| Conclusions | {w['CONCLUSIONS']:,} words |
| Main text total | {F['main_text_words']:,} words |
| Main figures | {n_main} figures, {F['total_panels']} panels |
| Supplementary figures | {n_supp} |
| Supplementary tables | S1–S{F['supp_tables']} across {F['supp_table_sheets'] - 1} table worksheets ({F['supp_table_sheets']} sheets including the contents index) |
| References | {F['references_cited']} cited, {F['references_uncited']} uncited, {F['references_unmatched']} unmatched |
| Bidirectional MR network | {F['network_edges_total']} directed edges tested; {F['edges_passing_bonferroni']} pass Bonferroni (0.05/{F['network_edges_total']} = {F['bonferroni_threshold']:.1e}) |

## Readiness
Present and gate-checked: the manuscript and all sections, {n_main} main figures ({F['total_panels']} panels),
{n_supp} supplementary figures, Supplementary Tables S1–S{F['supp_tables']}, {_refs_line}
with no uncited or unmatched entries, the STROBE-MR checklist, the cover letter, and
per-figure source data. The gates below check provenance, cross-file identity, counts against source
and claims against the current analysis; they are not a substitute for scientific review.

The journal is chosen (Cardiovascular Diabetology), references are built in numbered Vancouver
order by first appearance, and the abstract is {ABS_WORD_RULE} words by Microsoft Word's counting rule
(whitespace and en or em dashes split words), which is the count the journal applies; the package's own
count (whitespace-separated, standalone operators excluded) is {abs_w}. verify_word measures Word's own count of the shipped .docx against the journal's
350-word limit (check W4a) and requires it to equal the number stated here (check W4d).
`_author_todo/AUTHOR_TODO.md` is the authoritative list of outstanding work; its open items are:
{'; '.join(t[:1].lower() + t[1:] for t in TODO_OPEN)}. {_deposit_line}

## What goes to the journal
Upload these files, and only these. The package keeps its descriptive file names; the
{len(LP.UPLOAD_NAMES)} Additional files are uploaded under the names the manuscript's Additional-files
table declares.

{_upload_tbl}

Everything else in the numbered folders is an archive copy and is not uploaded: the .md mirrors of
every document, `05_source_data/` (the same files as Additional file {_AF4}), the standalone
SupplFig1–SupplFig{n_supp} files (embedded in Additional file
{LP.additional_file_number('04_supplementary/SUPPLEMENTARY_INFORMATION.docx')}), `DECLARATIONS.docx`
(its text is inside the manuscript .docx), the PNG copies of Figures 1–{n_main} and the PDF copy of the
graphical abstract. `_author_todo/AUTHOR_TODO.md`, this README, `MANIFEST_checksums.txt` and
`renv.lock` are internal build records: they travel with the archive so the package is
self-describing, and they are not uploaded to the portal.

## How this package is verified
`scripts/gate_package.py` runs its gate families (A-F) over **every file in this package**, not a subset:

- **Gate A — no internal provenance.** No workflow IDs, verification notes, draft markers, local
  paths or unresolved placeholders in any shipped file, including inside .docx and .xlsx text.
- **Gate B — cross-file identity.** Every copied file is md5-compared against its source, and the
  title is compared across the front matter and the manuscript builder.
- **Gate C — numbers against source.** Every count quoted in this README, the title page and the
  supplementary information is recomputed from the section files, legends, workbook and reference
  builder, and must match exactly.
- **Gate D — claims against the current analysis.** Every shipped text file, including the cover
  letter, the STROBE checklist and the workbook, is scanned for superseded numbers, retracted
  wording and revision-history language, and every figure PDF is scanned in its text layer for the
  same. `scripts/scan_claims.py` runs that scan standalone.
- **Gate E — claims against the rendered numbers.** Statements the manuscript makes about its own
  figures and tables are re-derived from the result files they came from, so a number cannot drift
  between the analysis and the sentence that quotes it.
- **Gate F — the rendered panels must not contradict the text.** The largest family: every figure's
  PDF text layer, glyph coverage and page geometry, the dialect and cross-representation twins of
  every document, the deposit identifiers and the LLM-use declaration.

## Reproducing the package
From `paper 4/independent_build/`, in order:
`build_abbreviations.py` → `build_research_insights.py` → `derive_facts.py` →
`build_numbered_refs.py` → `qa_manuscript.py` → `build_manuscript_docx.py` →
`build_supp_tables.py` → `build_submission_v1.py` → `gate_package.py`.
Figures are rendered by the scripts below — the mapping is derived from each script's own
`save_fig()` call, because the script names do not all match the display-item numbers (fig5.R
renders Supplementary Figure S6 and fig6.R renders S7):

{fig_map}

The R environment is recorded in `renv.lock` (`Rscript scripts/build_renv_lock.R`).
Analysis code that produced `results/` is in `independent_build/scripts/` (numbered {script_lo}–{script_hi},
plus the build, gate and figure scripts). Release {CITED_RELEASE}, named in the Declarations, holds all of those
{"once it is published" if not _released else "as published"}{_excl_note}. It also holds the working helpers that
produced a shipped result (code/scripts/provenance); other underscore-prefixed working scripts are not deposited.
"""
# 2026-09-28: two statements this file used to hard-code are now derived or dropped: "author-supplied
# only" (the open items include portal actions) and a deposit claim that did not name the release.
require("author-supplied only" not in readme and f"release {CITED_RELEASE}" in readme,
        "README: the deposit statement must name the cited release and must not call the open items author-supplied only")
require(re.search(rf"release {re.escape(CITED_RELEASE)}\b", todo, re.I) and "complete and verified" not in todo,
        "AUTHOR_TODO: the deposit item must name the cited release, with no blanket completeness claim")
open(os.path.join(PKG, "README_SUBMISSION.md"), "w", encoding="utf-8").write(readme)

# ============================ 11. checksums =================================
rows = []
for root, _, files in os.walk(PKG):
    for f in sorted(files):
        if f == "MANIFEST_checksums.txt":
            continue
        p = os.path.join(root, f)
        rows.append((os.path.relpath(p, PKG).replace("\\", "/"), md5(p), os.path.getsize(p)))
rows.sort()
with open(os.path.join(PKG, "MANIFEST_checksums.txt"), "w", encoding="utf-8") as fh:
    fh.write(f"# CKM Paper 4 — submission package {PKG_VERSION} — {len(rows)} files\n")
    fh.write(f"# md5  size(bytes)  path   (generated {date.today().isoformat()})\n")
    for rel, h, sz in rows:
        fh.write(f"{h}  {sz:>10}  {rel}\n")

# ============================ 12. verdict ===================================
print(f"package: {PKG}")
print(f"files:   {len(rows) + 1} across {len(SUB)} folders")
print(f"figures: {n_main} main ({F['total_panels']} panels), {n_supp} supplementary")
print(f"source data: {len(resolved)} files")
if PROBLEMS:
    print(f"\nBUILD REFUSED — {len(PROBLEMS)} problem(s):")
    for p_ in PROBLEMS:
        print("  x", p_)
    sys.exit(1)
print("\nbuild assertions: all passed")
