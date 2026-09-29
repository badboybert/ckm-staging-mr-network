# -*- coding: utf-8 -*-
"""Pre-submission gate for the CKM Paper 4 frozen package. Hard-fails.

Three FORWARD-LOOKING gates. They assert what should be TRUE rather than sweeping for past
mistakes, because a regression sweep cannot catch a number that is simply wrong:

  Gate A  no internal provenance or unresolved placeholders in any shipped file
  Gate B  cross-file identity — every copy is md5-identical to its source, and facts that appear
          in more than one file are mechanically diffed
  Gate C  numbers against source — every count quoted anywhere in the package is recomputed from
          the section files, legends, workbook and reference builder

SCOPE IS THE GATE. The package is enumerated first; every file must be claimed by at least one
gate, and unclaimed files are a FAILURE. A gate that silently sweeps a subset manufactures false
confidence, which is worse than no gate.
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

import os, time, re, sys, csv, io, json, glob, zlib, hashlib, subprocess, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_vancouver as VAN

BASE = P4_BASE
ROOT = P4_ROOT
FIG = os.path.join(BASE, "figures")
MAN = os.path.join(BASE, "manuscript")
RES = os.path.join(BASE, "results")
# Must match PKG_VERSION in build_submission_v1.py. Pointing this at a version you did not just cut
# reports that OTHER package's staleness as if it were the new one -- which is exactly what happened
# when v2 was first cut while this still read "v1".
_bsv = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_submission_v1.py"),
            encoding="utf-8").read()
_mv = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M)
assert _mv, "could not read PKG_VERSION from build_submission_v1.py"
PKG_VERSION = _mv.group(1)   # DERIVED, never typed: a gate pointed at a stale package is worse than none
PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
# A mutation ladder must run this gate against a COPY of the package, never the real one, so the
# target is overridable for that purpose only (the default is always the shipped package).
PKG = os.environ.get("CKM_PKG_OVERRIDE", PKG)

FAILS, NOTES = [], []
def fail(m): FAILS.append(m)
def note(m): NOTES.append(m)

def rd(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""

def md5(p, chunk=1 << 20):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()

# ---------------- text extraction, so .docx and .xlsx are not blind spots -------------
def docx_text(p):
    from docx import Document
    d = Document(p)
    parts = [para.text for para in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                parts.append(c.text)
    return "\n".join(parts)

def xlsx_text(p):
    import openpyxl
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    parts = list(wb.sheetnames)
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for v in row:
                if isinstance(v, str):
                    parts.append(v)
    wb.close()
    return "\n".join(parts)

def text_of(p):
    e = os.path.splitext(p)[1].lower()
    if e in (".md", ".txt", ".csv", ".tsv", ".json"):
        return open(p, encoding="utf-8", errors="replace").read()
    if e == ".docx":
        return docx_text(p)
    if e == ".xlsx":
        return xlsx_text(p)
    return None                     # binary (png/pdf) — no text surface

# ================= 0. ENUMERATE THE ARTIFACT FIRST =================
ALL = []
for root, _, files in os.walk(PKG):
    for f in files:
        ALL.append(os.path.join(root, f))
ALL.sort()
if not ALL:
    print("GATE ABORT: package not found at", PKG); sys.exit(1)
rel = lambda p: os.path.relpath(p, PKG).replace("\\", "/")
claimed = set()

# facts, recomputed now (never read from a stored copy)
subprocess.run([sys.executable, os.path.join(BASE, "scripts", "derive_facts.py")],
               capture_output=True, text=True, check=True)
F = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
VAN_MASTER, VAN_ORDER, VAN_AMAP = VAN.numbering()

# ================= GATE A — no internal provenance =================
# Split by audience: everything is checked, but the journal-facing folders are held to the
# stricter vocabulary. _author_todo and README are ours and may legitimately discuss next steps.
# Case matters. The working-tree markers are ALL-CAPS tokens ("REMAINING =", "TODO:"); the same
# letters in ordinary prose ("the remaining ambiguity", "Remaining author items") are legitimate
# English and must not fire. Each pattern therefore carries its own flags.
IC = re.I | re.M
CS = re.M
STRICT_ALL = [
    (r"wf_[0-9a-f]{6,}", "workflow ID", IC),
    (r"\badversarial\w*", "verification jargon", IC),
    (r"\bverifier\b", "verification jargon", IC),
    (r"(?:PASS|SOUND|CONFIRMED)_WITH_(?:FIXES|CAVEATS)", "verifier verdict", CS),
    (r"[A-Za-z]:[\\/]Users[\\/]", "local absolute path", IC),
    (r"\bMILESTONE \d", "working-tree milestone marker", CS),
]
STRICT_UPLOAD = [
    (r"\bTODO\b", "todo marker", CS),
    (r"\bREMAINING\b", "status marker", CS),
    (r"\[confirm\]|\[REF\]|\[citation to confirm\]", "unresolved citation", IC),
    (r"^_?DRAFT\b", "draft marker", CS),
    (r"\bBioRender\b", "production note", IC),
]
UPLOAD_DIRS = ("01_manuscript", "02_cover_declarations", "03_main_figures",
               "04_supplementary", "05_source_data")
INTERNAL = ("_author_todo", "README_SUBMISSION.md", "MANIFEST_checksums.txt")

placeholders = []
binary_files = 0
for p in ALL:
    r = rel(p)
    t = text_of(p)
    claimed.add(r)
    if t is None:
        binary_files += 1
        continue
    is_upload = r.split("/")[0] in UPLOAD_DIRS
    pats = STRICT_ALL + (STRICT_UPLOAD if is_upload else [])
    for pat, why, flags in pats:
        for m in re.finditer(pat, t, flags=flags):
            frag = " ".join(t[max(0, m.start() - 45):m.start() + 55].split())
            fail(f"GATE A [{why}] {r}: ...{frag}...")
    for m in re.finditer(r"\[AUTHOR-SUPPLIED[^\]]*\]|\[GitHub URL[^\]]*\]|\[AUTHOR-SUPPLIED\]", t):
        placeholders.append((r, " ".join(m.group(0).split())[:70]))
    # Round-7 C002: "[Author list to be supplied]" used to be listed here as an intentional,
    # tracked placeholder. It was not tracked anywhere, and it shipped on page 1 of the manuscript
    # through six review rounds. A missing author list is a FAILURE, not a note.
    if "to be supplied" in t or re.search(r"\[Author list[^\]]*\]", t):
        fail(f"GATE A [author list placeholder] {r}: the journal-facing text still carries an "
             f"unresolved author placeholder")

# ================= GATE B — cross-file identity =================
# B1: every copied file must be md5-identical to the file it came from.
COPY_MAP = {}
for i in range(1, F["main_figures"] + 1):
    for e in ("png", "pdf"):
        COPY_MAP[f"03_main_figures/Figure{i}.{e}"] = os.path.join(FIG, f"Figure{i}.{e}")
for i in range(1, F["supp_figures"] + 1):
    for e in ("png", "pdf"):
        COPY_MAP[f"04_supplementary/SupplFig{i}.{e}"] = os.path.join(FIG, f"SupplFig{i}.{e}")
COPY_MAP["04_supplementary/Supplementary_Tables.xlsx"] = os.path.join(MAN, "Supplementary_Tables.xlsx")
COPY_MAP["01_manuscript/CKM_Paper4_manuscript.docx"] = os.path.join(MAN, "CKM_Paper4_manuscript.docx")

for r, src in COPY_MAP.items():
    dst = os.path.join(PKG, r.replace("/", os.sep))
    if not os.path.exists(dst):
        fail(f"GATE B [missing copy] {r}"); continue
    if not os.path.exists(src):
        fail(f"GATE B [missing source] {src}"); continue
    if md5(dst) != md5(src):
        fail(f"GATE B [copy differs from source] {r}")

# B1b: source-data copies must match their origin
sd_dir = os.path.join(PKG, "05_source_data")
for f in os.listdir(sd_dir):
    if f == "SOURCE_DATA_MANIFEST.md":
        continue
    for d_ in (RES, os.path.join(FIG, "suppfig_data"), os.path.join(FIG, "data")):
        cand = os.path.join(d_, f)
        if os.path.exists(cand):
            if md5(os.path.join(sd_dir, f)) != md5(cand):
                fail(f"GATE B [source-data copy differs] 05_source_data/{f}")
            break
    else:
        fail(f"GATE B [source-data file has no origin in the analysis tree] {f}")

# B2: the title must be byte-identical everywhere it appears.
front = rd(os.path.join(FIG, "FRONT_MATTER.md"))
mt = re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", front, flags=re.S)
TITLE = " ".join(mt.group(1).split()) if mt else None
if not TITLE:
    fail("GATE B [no title in FRONT_MATTER.md]")
else:
    tp = rd(os.path.join(PKG, "02_cover_declarations", "TITLE_PAGE.md"))
    if TITLE not in " ".join(tp.split()):
        fail("GATE B [title differs] TITLE_PAGE.md does not carry the front-matter title")
    man_txt = " ".join(docx_text(os.path.join(PKG, "01_manuscript",
                                              "CKM_Paper4_manuscript.docx")).split())
    if TITLE not in man_txt:
        fail("GATE B [title differs] manuscript .docx does not carry the front-matter title")
    rm = " ".join(rd(os.path.join(PKG, "README_SUBMISSION.md")).split())
    if TITLE not in rm:
        fail("GATE B [title differs] README_SUBMISSION.md does not carry the front-matter title")
    # B2b: the title is ALSO hand-typed in the abstract and the cover letter (both shipped, both
    # read by the editor). Those two surfaces were outside every gate until 2026-07-25, which is
    # exactly the hand-duplicated-fact hole that let a retired title survive a rename before.
    for _sub, _f in (("01_manuscript", "ABSTRACT.md"),
                     ("02_cover_declarations", "COVER_LETTER.md"),
                     ("02_cover_declarations", "COVER_LETTER.docx")):
        _p = os.path.join(PKG, _sub, _f)
        _t = docx_text(_p) if _f.endswith(".docx") else rd(_p)
        if TITLE not in " ".join(_t.split()):
            fail(f"GATE B [title differs] {_sub}/{_f} does not carry the front-matter title")

# B3: shipped section .md must equal the cleaned source (no drift, no leftover provenance)
def clean_md(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))
    return re.sub(r"\n{3,}", "\n\n", t).strip() + "\n"

# The shipped .md is the cleaned source AFTER the build-time author-date -> Vancouver transform.
# The gate applies the same transform from the same module rather than trusting the builder, so a
# change in either one shows up here as drift instead of shipping silently.
for f in ["INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md", "CONCLUSIONS.md",
          "ABBREVIATIONS.md", "ABSTRACT.md", "FIGURE_LEGENDS.md"]:
    shipped = rd(os.path.join(PKG, "01_manuscript", f))
    src = rd(os.path.join(FIG, f))
    # ABSTRACT.md is the one section the builder TRUNCATES: only the FULL abstract ships, because
    # the source also holds a stricter-cap variant whose wording predates the round-3 recalibrations.
    # This gate must apply the same truncation, or it either fails on every build or - worse - is
    # weakened to a substring test that would stop noticing real drift.
    if f == "ABSTRACT.md":
        _cut = src.split("## CAP variant")
        if len(_cut) != 2:
            fail("GATE B [abstract] source ABSTRACT.md must contain exactly one '## CAP variant'")
        src = _cut[0].rstrip().rstrip("-").rstrip() + "\n"
    if f in VAN.REWRITE:
        src = VAN.to_vancouver(src, VAN_AMAP, VAN_MASTER)
    expect = clean_md(src)
    if shipped != expect:
        fail(f"GATE B [section drift] 01_manuscript/{f} is not the cleaned, Vancouver-converted source")

# B3b: no shipped text surface may still carry an author-date citation, and the in-text numbers must
# be exactly 1..N with no gaps. A gap means a reference is listed but never cited, which is the
# defect Vancouver conversions produce most often.
# The shipped Declarations are scanned as well (2026-09-28): the Zenodo deposit is cited only there,
# numbered after every body reference, so without them its number reads as missing, and a raw
# author-date citation left in them would ship unseen. A missing Declarations file is a failure.
_b3b_files = sorted(glob.glob(os.path.join(PKG, "01_manuscript", "*.md")))
_b3b_decl = os.path.join(PKG, "02_cover_declarations", "DECLARATIONS.md")
if not os.path.exists(_b3b_decl):
    fail("GATE B [Vancouver numbering] 02_cover_declarations/DECLARATIONS.md is missing; "
         "the citations it carries cannot be checked")
_b3b_files.append(_b3b_decl)
_cited = set()
for _f in _b3b_files:
    # REFERENCES_NUMBERED.md is the BIBLIOGRAPHY plus its author-date -> number map. Author names
    # and years are its content, not unconverted citations, so scanning it for author-date tokens
    # reports the file doing its job as a defect.
    if os.path.basename(_f) == "REFERENCES_NUMBERED.md":
        continue
    _t = rd(_f)
    _left = VAN.unconverted(_t, VAN_MASTER, VAN_AMAP)
    if _left:
        fail(f"GATE B [author-date survives Vancouver conversion] "
             f"{rel(_f)}: {_left[:3]}")
    for _m in re.finditer(r"\[(\d+(?:,\d+)*)\]", _t):
        _cited |= {int(x) for x in _m.group(1).split(",")}
_expected = set(range(1, len(VAN_ORDER) + 1))
if _cited and _cited != _expected:
    fail(f"GATE B [Vancouver numbering] cited numbers are not 1..{len(VAN_ORDER)} "
         f"(missing {sorted(_expected - _cited)}, extra {sorted(_cited - _expected)})")

# B4: checksum manifest must be self-consistent and complete
mf = rd(os.path.join(PKG, "MANIFEST_checksums.txt"))
listed = {}
for line in mf.split("\n"):
    m = re.match(r"^([0-9a-f]{32})\s+(\d+)\s+(.+)$", line.strip())
    if m:
        listed[m.group(3)] = (m.group(1), int(m.group(2)))
for p in ALL:
    r = rel(p)
    if r == "MANIFEST_checksums.txt":
        continue
    if r not in listed:
        fail(f"GATE B [not in manifest] {r}")
    else:
        h, sz = listed[r]
        if md5(p) != h:
            fail(f"GATE B [manifest md5 mismatch] {r}")
        if os.path.getsize(p) != sz:
            fail(f"GATE B [manifest size mismatch] {r}")
for r in listed:
    if not os.path.exists(os.path.join(PKG, r.replace("/", os.sep))):
        fail(f"GATE B [manifest lists a missing file] {r}")

# ================= GATE C — numbers against source =================
w = F["word_counts"]
EXPECT = {
    "abstract full": F["abstract_full_words"],
    "abstract cap": F["abstract_cap_words"],
    "introduction": w["INTRODUCTION"],
    "methods": w["METHODS"],
    "results": w["RESULTS"],
    "discussion": w["DISCUSSION"],
    "conclusions": w["CONCLUSIONS"],
    "main text": F["main_text_words"],
    "panels": F["total_panels"],
    "main figures": F["main_figures"],
    "supp figures": F["supp_figures"],
    "supp tables": F["supp_tables"],
    "worksheets": F["supp_table_sheets"],
    # Round 8b (review): "S1-S22 in 29 worksheets" counted the Contents index as a table. The
    # README now states both numbers, and both are checked - the old form compared one number
    # against one fact and so could not catch the ambiguity it carried.
    "table worksheets": F["supp_table_sheets"] - 1,
    "references": F["references_cited"],
}

def num(s):
    return int(str(s).replace(",", ""))

# Round 5 (M7) moved the derived metrics OFF the journal-facing title page — a reviewer should not
# be shown internal word counts, an unshipped "short variant" or a pointer to an editable source
# file. The numbers must still be derived and still be checked, so this block now reads the README,
# which is internal by Gate A's audience split and already carried the same table. The gate was not
# stale in INTENT, only in SCOPE: it was asserting the right facts against the wrong surface. The
# title page is separately asserted to be free of them, below.
tp_txt = rd(os.path.join(PKG, "README_SUBMISSION.md"))
checks = [
    (r"\| Abstract \| ([\d,]+) words full / ([\d,]+) words cap variant \|",
     ("abstract full", "abstract cap")),
    (r"\| Introduction \| ([\d,]+) words \|", ("introduction",)),
    (r"\| Methods \| ([\d,]+) words \|", ("methods",)),
    (r"\| Results \| ([\d,]+) words \|", ("results",)),
    (r"\| Discussion \| ([\d,]+) words \|", ("discussion",)),
    (r"\| Conclusions \| ([\d,]+) words \|", ("conclusions",)),
    (r"\| Main text total \| ([\d,]+) words \|", ("main text",)),
    (r"\| Main figures \| (\d+) figures, (\d+) panels \|", ("main figures", "panels")),
    (r"\| Supplementary tables \| S1–S(\d+) across (\d+) table worksheets "
     r"\((\d+) sheets including the contents index\) \|",
     ("supp tables", "table worksheets", "worksheets")),
    (r"\| Supplementary figures \| (\d+) \|", ("supp figures",)),
    (r"\| References \| (\d+) cited", ("references",)),
]
for pat, keys in checks:
    m = re.search(pat, tp_txt)
    if not m:
        fail(f"GATE C [title page missing a metric] /{pat}/")
        continue
    for i, k in enumerate(keys):
        got = num(m.group(i + 1))
        if got != EXPECT[k]:
            fail(f"GATE C [title page] {k}: says {got}, source says {EXPECT[k]}")

readme = rd(os.path.join(PKG, "README_SUBMISSION.md"))
for pat, k in [
    (r"\|\s*Introduction\s*\|\s*([\d,]+) words", "introduction"),
    (r"\|\s*Methods\s*\|\s*([\d,]+) words", "methods"),
    (r"\|\s*Results\s*\|\s*([\d,]+) words", "results"),
    (r"\|\s*Discussion\s*\|\s*([\d,]+) words", "discussion"),
    (r"\|\s*Conclusions\s*\|\s*([\d,]+) words", "conclusions"),
    (r"\|\s*Main text total\s*\|\s*([\d,]+) words", "main text"),
    (r"\|\s*Main figures\s*\|\s*(\d+) figures", "main figures"),
    (r"\|\s*Main figures\s*\|\s*\d+ figures,\s*(\d+) panels", "panels"),
    (r"\|\s*Supplementary figures\s*\|\s*(\d+)", "supp figures"),
    (r"\|\s*References\s*\|\s*(\d+) cited", "references"),
]:
    m = re.search(pat, readme)
    if not m:
        fail(f"GATE C [README missing a metric] /{pat}/")
    elif num(m.group(1)) != EXPECT[k]:
        fail(f"GATE C [README] {k}: says {num(m.group(1))}, source says {EXPECT[k]}")

# C2: references must be internally consistent (0 uncited / 0 unmatched), and the docx must
# actually render that many.
if F["references_uncited"] != 0:
    fail(f"GATE C [references] {F['references_uncited']} uncited")
if F["references_unmatched"] != 0:
    fail(f"GATE C [references] {F['references_unmatched']} unmatched")

# C3: display items on disk must match the counts claimed
n_fig_files = len(glob.glob(os.path.join(PKG, "03_main_figures", "Figure*.png")))
n_pdf_files = len(glob.glob(os.path.join(PKG, "03_main_figures", "Figure*.pdf")))
if n_fig_files != F["main_figures"] or n_pdf_files != F["main_figures"]:
    fail(f"GATE C [main figures] {n_fig_files} png / {n_pdf_files} pdf vs {F['main_figures']} claimed")
n_sf_png = len(glob.glob(os.path.join(PKG, "04_supplementary", "SupplFig*.png")))
n_sf_pdf = len(glob.glob(os.path.join(PKG, "04_supplementary", "SupplFig*.pdf")))
if n_sf_png != F["supp_figures"] or n_sf_pdf != F["supp_figures"]:
    fail(f"GATE C [supp figures] {n_sf_png} png / {n_sf_pdf} pdf vs {F['supp_figures']} claimed")

# C3b: the network size, Bonferroni threshold and significant-edge count are quoted in the Methods,
# the Results and the Supplementary Figure S1 legend. Recompute all three from the edge table.
n_edges = F["network_edges_total"]
n_sig = F["edges_passing_bonferroni"]
methods_txt = rd(os.path.join(PKG, "01_manuscript", "METHODS.md"))
m = re.search(r"0\.05\s*/\s*(\d+)\s*=\s*([\d.]+)\s*×\s*10⁻⁴", methods_txt)
if not m:
    fail("GATE C [Methods does not state the Bonferroni threshold in the expected form]")
else:
    if int(m.group(1)) != n_edges:
        fail(f"GATE C [Bonferroni denominator] Methods says 0.05/{m.group(1)}, "
             f"edge table has {n_edges} edges")
    stated = float(m.group(2)) * 1e-4
    if abs(stated - F["bonferroni_threshold"]) > 0.06e-4:
        fail(f"GATE C [Bonferroni threshold] Methods says {stated:.2e}, "
             f"recomputed {F['bonferroni_threshold']:.2e}")
sf_txt = rd(os.path.join(FIG, "SUPPL_FIGURES.md"))
m = re.search(r"(\d+) of (\d+) edges are Bonferroni-significant", sf_txt)
if m:
    if int(m.group(1)) != n_sig or int(m.group(2)) != n_edges:
        fail(f"GATE C [significant-edge count] legend says {m.group(1)} of {m.group(2)}, "
             f"recomputed {n_sig} of {n_edges}")

# C4: every source path cited in a legend must resolve to a shipped file
have = set(os.listdir(sd_dir))
legend_txt = rd(os.path.join(FIG, "FIGURE_LEGENDS.md")) + rd(os.path.join(FIG, "SUPPL_FIGURES.md"))
for m in re.finditer(r"`([^`]+\.(?:csv|tsv))`", legend_txt):
    path = m.group(1)
    b = os.path.basename(path)
    if "<" in path or "*" in path:          # a documented pipeline-input template, not one file
        continue
    if b not in have:
        fail(f"GATE C [legend cites unshipped source data] {path}")

# C5: docx author metadata (global rule 8)
from docx import Document
for p in glob.glob(os.path.join(PKG, "**", "*.docx"), recursive=True):
    a = Document(p).core_properties.author
    if a != "Bertrand Chin-Ming Tan":
        fail(f"GATE C [docx creator] {rel(p)}: author is {a!r}")

# C6: every shipped .docx must actually CONTAIN something. A 36 KB .docx with zero paragraphs
# looks fine on disk and in a checksum manifest; DECLARATIONS.docx shipped empty because a
# DOTALL regex in the builder swallowed its source text. Assert content, not just existence.
for p in glob.glob(os.path.join(PKG, "**", "*.docx"), recursive=True):
    d = Document(p)
    paras = [x.text for x in d.paragraphs if x.text.strip()]
    ncells = sum(1 for t in d.tables for row in t.rows for c in row.cells if c.text.strip())
    if len(paras) + ncells < 5:
        fail(f"GATE C [empty deliverable] {rel(p)}: {len(paras)} paragraphs, {ncells} table cells")

# C7: no raw markdown may survive into a rendered .docx. Inline spans that wrap across lines
# (the two-line bold title) render as literal asterisks unless the builder joins them first.
for p in glob.glob(os.path.join(PKG, "**", "*.docx"), recursive=True):
    t = docx_text(p)
    # The underscore pattern is boundary-anchored so filenames (Supplementary_Tables.xlsx,
    # forward_local_edges.csv) are not mistaken for unrendered emphasis.
    for pat, why in [(r"\*\*", "literal bold markers"),
                     (r"(?<![\w`])_[^_`\n]+_(?![\w])", "literal italic markers"),
                     (r"<!--", "unstripped HTML comment"),
                     (r"\]\(http", "unrendered markdown link")]:
        if re.search(pat, t):
            m = re.search(pat, t)
            frag = " ".join(t[max(0, m.start() - 40):m.start() + 60].split())
            fail(f"GATE C [{why}] {rel(p)}: ...{frag}...")

# C-extra: a legend must not quote a different value for a statistic than the panel prints.
# Figure 1 reports the label-permutation P in panels a, b, d, f and g and in its legend; the battery
# script and the main staging engine are two Monte-Carlo runs of the SAME test, and the legend went
# on quoting the battery's last digit after the panel was aligned to the canonical value.
_legends = rd(os.path.join(PKG, "01_manuscript", "FIGURE_LEGENDS.md"))
_canon_p = float(open(os.path.join(FIG, "data", "fig1_staging_stat.csv"), encoding="utf-8")
                 .read().split("perm_p,")[1].splitlines()[0])
def _as_float(s):
    s = s.replace("×", "x").replace("−", "-")
    for a, b in zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-"):
        s = s.replace(a, b)
    m = re.match(r"([\d.]+)\s*x\s*10(-?\d+)", s.replace(" ", " ").strip())
    return float(m.group(1)) * 10 ** int(m.group(2)) if m else float(s)
def _sig_digits(s):
    """Significant digits in the quoted mantissa, so the canonical value can be compared at the
    legend's OWN precision. The store now holds full precision (3/1980 = 0.001515...), so an exact
    equality test would reject the correct 2-s.f. rendering '1.5 × 10⁻³' while a loose tolerance
    would accept a genuinely wrong one. Rounding the canon to the quoted precision does neither."""
    d = re.sub(r"[^\d]", "", re.split(r"\s*[x×]\s*10", s.replace("−", "-"))[0].lstrip("0.").lstrip("0"))
    return max(1, len(d.rstrip("0")) or 1)
def _round_sig(x, n):
    return 0.0 if x == 0 else round(x, -int(math.floor(math.log10(abs(x)))) + (n - 1))
for _m in re.finditer(r"label permutation \(\*P\* = ([^\s—)]+(?:\s*×\s*10[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)?)", _legends):
    try:
        _v = _as_float(_m.group(1))
    except (ValueError, AttributeError):
        continue
    if abs(_v - _round_sig(_canon_p, _sig_digits(_m.group(1)))) > 1e-12:
        fail(f"GATE C [legend/panel disagree] FIGURE_LEGENDS quotes label-permutation P = {_m.group(1)} "
             f"but the panels print {_canon_p:.4g}")

# ================= GATE D — defect classes found by the 2026-07-18 audit =================
# Each of these shipped in v1's first cut. They are asserted here so the class cannot return.

# D0: SUPERSEDED NUMBERS ANYWHERE IN THE PACKAGE.
# Added 2026-07-23. Gate C checks the main sections; it does NOT read the cover letter, the STROBE
# checklist or the supplementary-information document. The v2 cut shipped the retired staging P in
# COVER_LETTER.md and the retired 111-edge Bonferroni in STROBE_MR_CHECKLIST.md, and every existing
# gate passed. A gate's SCOPE is the gate: this one walks EVERY shipped text file.
SUPERSEDED_PKG = {
    "111-edge Bonferroni":      r"0\.05/111|4\.5 × 10⁻⁴",
    "111 as current network":   r"111[- ]edge|111 directed|the 111\b",
    "superseded staging P":     r"0\.926[^.]{0,80}1\.8 × 10⁻³|0\.926[^.]{0,80}1\.2 × 10⁻³|permutation[^.]{0,40}1\.[28] × 10⁻³",
    "50-edge graph (now 54)":   r"\b50-edge\b",
    "retired Kendall tau":      r"Kendall|τ = 0\.49",
    "abandoned exclusive T2D":  r"only via CAD|reaches heart failure only",
    "pre-registered":           r"[Pp]re-registered",
}
for p in ALL:
    t = text_of(p)
    if t is None:
        continue
    for label, pat in SUPERSEDED_PKG.items():
        m = re.search(pat, t)
        if m:
            frag = " ".join(t[max(0, m.start()-50):m.start()+60].split())
            fail(f"GATE D [superseded: {label}] {rel(p)}: ...{frag}...")

# D1: no pointer to a supplementary figure beyond the number actually shipped (S6 was retired).
n_sf = F["supp_figures"]
for p in ALL:
    t = text_of(p)
    if t is None:
        continue
    for m in re.finditer(r"Supplementary Figures? S(\d+)(?:\s*[–-]\s*S(\d+))?", t):
        hi = int(m.group(2) or m.group(1))
        if hi > n_sf:
            fail(f"GATE D [pointer to unshipped Supplementary Figure S{hi}] {rel(p)}: "
                 f"{' '.join(m.group(0).split())} (package ships S1–S{n_sf})")

# D2: a document may not name a companion .md file that is not in the package.
for p in ALL:
    r = rel(p)
    if r.split("/")[0] not in UPLOAD_DIRS:
        continue
    t = text_of(p)
    if t is None:
        continue
    for m in re.finditer(r"\b([A-Z][A-Z0-9_]{3,})\.md\b", t):
        name = m.group(0)
        if not any(os.path.basename(x) == name for x in ALL):
            fail(f"GATE D [names a file absent from the package] {r}: {name}")

# D3: bare causal assertions breach calibration invariant 1, including inside rendered figures.
for p in ALL:
    t = text_of(p)
    if t is None:
        continue
    for m in re.finditer(r"\b(?:is|are|was|were)\s+causal\b", t, flags=re.I):
        frag = " ".join(t[max(0, m.start() - 60):m.start() + 60].split())
        fail(f"GATE D [bare causal assertion] {rel(p)}: ...{frag}...")

# D4: no document may ship python-docx's template creation stamp.
for p in glob.glob(os.path.join(PKG, "**", "*.docx"), recursive=True):
    c = Document(p).core_properties.created
    if c is not None and c.year == 2013:
        fail(f"GATE D [python-docx template timestamp] {rel(p)}: created={c.isoformat()}")

# D5: the canonical title must also hold inside the workbook, which Gate B's .docx/.md sweep missed.
if TITLE:
    import openpyxl as _ox
    _wb = _ox.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"),
                            read_only=True)
    _a1 = str(_wb["Contents"]["A1"].value or "")
    if TITLE not in " ".join(_a1.split()):
        fail(f"GATE D [workbook title differs] Contents!A1 = {_a1[:90]!r}")
    _desc = str(_wb.properties.description or "")
    _ids = sorted({int(m.group(1)) for s in _wb.sheetnames
                   for m in [re.match(r"S(\d+)", s)] if m})
    if _ids and f"S{_ids[0]}–S{_ids[-1]}" not in _desc:
        fail(f"GATE D [workbook description range] says {_desc[:70]!r}, "
             f"sheets span S{_ids[0]}–S{_ids[-1]}")
    _wb.close()

# D6: every supplementary table and figure should be cited somewhere in the main text. Reported as
# a NOTE, not a failure: where each callout belongs is an editorial decision, not a mechanical one.
body = "".join(rd(os.path.join(PKG, "01_manuscript", f)) for f in
               ["ABSTRACT.md", "INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md",
                "FIGURE_LEGENDS.md"])
tab_ids = sorted({m.group(1) for s in
                  __import__("openpyxl").load_workbook(
                      os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"),
                      read_only=True).sheetnames
                  for m in [re.match(r"(S\d+b?)", s)] if m})
# Callouts appear in plural and list form ("Supplementary Tables S4 and S4b"), so collect every
# identifier that follows a "Supplementary Table(s)/Figure(s)" lead-in rather than requiring the
# singular. Matching only "Table S4" reported four cited tables as uncited.
def cited_ids(kind):
    seen = set()
    for m in re.finditer(rf"Supplementary\s+{kind}s?\.?\s+((?:S\d+[a-z]?(?:\s*(?:,|and|–|-)\s*)?)+)",
                         body, flags=re.I):
        seen |= set(re.findall(r"S\d+[a-z]?", m.group(1)))
    return seen

cited_t, cited_f = cited_ids("Table"), cited_ids("Fig(?:ure)?")
uncited_t = [t_ for t_ in tab_ids if t_ not in cited_t]
uncited_f = [f"S{i}" for i in range(1, n_sf + 1) if f"S{i}" not in cited_f]
if uncited_t:
    note(f"supplementary tables with no main-text callout: {', '.join(uncited_t)}")
if uncited_f:
    note(f"supplementary figures with no main-text callout: {', '.join(uncited_f)}")

# ================= GATE E — claims and rendered numbers =================
# Gate D0 tests a fixed list of strings found by an earlier audit: it is a REGRESSION gate and cannot
# see a claim that is simply no longer true. Gate E adds the two checks that would have caught this
# round's blockers — a claim scan with a stated scope over every shipped text file, and a scan of the
# figures' PDF TEXT LAYER, where a superseded threshold had been rendered into the axis of a
# supplementary figure while every text gate passed.

# E1: claim scan (revision history / retracted claims / superseded numbers) over the whole package.
_scan = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scan_claims.py")
if os.path.exists(_scan):
    # encoding must be forced: the default console codec (cp950 here) raised inside subprocess's
    # reader thread on the scan's UTF-8 output, so this gate appeared to pass without running.
    _r = subprocess.run([sys.executable, _scan, PKG], capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if "CLAIM SCAN" not in (_r.stdout or ""):
        fail("GATE E [claim scan] produced no verdict line — treat as NOT RUN. stderr: "
             + (_r.stderr or "")[:300])
    if _r.returncode != 0:
        for _ln in (_r.stdout or "").splitlines():
            if _ln.strip().startswith("["):
                fail("GATE E [claim scan] " + _ln.strip())
        if not any(l.strip().startswith("[") for l in (_r.stdout or "").splitlines()):
            fail("GATE E [claim scan] scan_claims.py exited %d without reportable hits — "
                 "treat as NOT RUN. stderr: %s" % (_r.returncode, (_r.stderr or "")[:300]))
else:
    fail("GATE E [claim scan] scripts/scan_claims.py is missing — the claim scan cannot run")

# E2: the figures' text layer. A number drawn INTO a panel is invisible to every .md/.docx check.
_FIG_BAD = {
    "superseded Bonferroni": r"0\.05/111|4\.5e-0?4",
    "111 as the current network": r"111[- ]edge",
    "retired staging P": r"(?<![\d.])0\.0018(?![\d])|1\.8e-0?3",
    "retired portability statistic": r"Kendall|44/65",
    "pre-registered": r"[Pp]re-registered",
    # Added 2026-07-24. Figure 6 shipped the pre-enumeration staging P and this list could not see it:
    # every entry above came from an earlier audit, so the list only ever caught yesterday's mistake.
    "pre-enumeration staging P": r"(?<![\d.])0\.0012(?![\d])|1\.2e-0?3",
    "pre-enumeration CAC staging P": r"(?<![\d.])0\.0001(?![\d])",
    # A retired METHOD DESCRIPTION is as wrong as a retired number, and nothing was checking for one.
    # The staging null is an exhaustive enumeration; no figure legitimately prints "10,000" (verified
    # across all 11 shipped figures before this rule was added).
    "Monte-Carlo null description": r"10,?000\s*(shuffle|iteration|draw|permutation|replicate)",
}
try:
    import pypdf
    _pdfs = sorted(glob.glob(os.path.join(PKG, "03_main_figures", "*.pdf")) +
                   glob.glob(os.path.join(PKG, "04_supplementary", "*.pdf")))
    if not _pdfs:
        fail("GATE E [figure text layer] no figure PDFs found to scan")
    for _p in _pdfs:
        _txt = pypdf.PdfReader(_p).pages[0].extract_text() or ""
        for _label, _pat in _FIG_BAD.items():
            _m = re.search(_pat, _txt)
            if _m:
                _frag = " ".join(_txt[max(0, _m.start() - 45):_m.end() + 45].split())
                fail(f"GATE E [rendered into a figure: {_label}] {rel(_p)}: ...{_frag}...")
except ImportError:
    fail("GATE E [figure text layer] pypdf is not installed — the figure scan cannot run")

# ================= SCOPE ASSERTION =================
unclaimed = [rel(p) for p in ALL if rel(p) not in claimed]
if unclaimed:
    fail(f"SCOPE [files no gate opened] {unclaimed}")

# ================= REPORT =================
print(f"Package : {PKG}")
print(f"Scope   : {len(ALL)} files enumerated, {len(claimed)} opened by Gate A "
      f"({binary_files} binary — no text surface), {len(COPY_MAP)} md5-compared to source")
print(f"Facts   : intro {w['INTRODUCTION']:,} / methods {w['METHODS']:,} / results {w['RESULTS']:,} / "
      f"discussion {w['DISCUSSION']:,} = {F['main_text_words']:,} words; "
      f"{F['main_figures']} figs / {F['total_panels']} panels; {F['supp_figures']} supp figs; "
      f"S1–S{F['supp_tables']} in {F['supp_table_sheets']} sheets; {F['references_cited']} refs")

if placeholders:
    print(f"\nAuthor-supplied placeholders ({len(placeholders)}) — intentional, tracked in AUTHOR_TODO.md:")
    seen = set()
    for r, frag in placeholders:
        if (r, frag) in seen:
            continue
        seen.add((r, frag))
        print(f"  - {r}: {frag}")

# The target journal is now fixed (Cardiovascular Diabetology), so its abstract limit is a HARD gate,
# not an author decision. CVD Research articles: "The Abstract should not exceed 350 words", structured
# Background / Methods / Results / Conclusions. Two counts are asserted because journals differ on
# whether standalone math operators count: the project convention (operators excluded) and the
# worst-case whitespace count (operators included). Both must clear 350.
CVD_ABSTRACT_LIMIT = 350
_ab_src = rd(os.path.join(FIG, "ABSTRACT.md"))
_ab_src = re.sub(r"<!--.*?-->", "", _ab_src, flags=re.S)
_m_full = re.search(r"##\s*FULL abstract[^\n]*\n(.*?)\n---", _ab_src, flags=re.S)
if not _m_full:
    fail("GATE C [abstract] FULL abstract block not found in ABSTRACT.md")
else:
    _body = re.sub(r"^#.*$", "", _m_full.group(1), flags=re.M).replace("**", "").replace("---", " ")
    # Round 10: split on en and em dashes as well. Microsoft Word, whose count the journal applies,
    # counts "blood-pressure–kidney" as two words; a whitespace split gave 341 where Word gives 346, so
    # this "worst case" was not the worst case and a 352-word abstract would have passed it.
    _worst = len(re.split(r"[\s–—]+", _body.strip()))
    if F["abstract_full_words"] > CVD_ABSTRACT_LIMIT:
        fail(f"GATE C [abstract over journal limit] {F['abstract_full_words']} words "
             f"> {CVD_ABSTRACT_LIMIT} (project convention)")
    if _worst > CVD_ABSTRACT_LIMIT:
        fail(f"GATE C [abstract over journal limit] {_worst} words > {CVD_ABSTRACT_LIMIT} "
             f"(worst-case count, math operators included)")
    _heads = re.findall(r"\*\*(\w+)\.\*\*", _m_full.group(1))
    if _heads != ["Background", "Methods", "Results", "Conclusions"]:
        fail(f"GATE C [abstract structure] CVD requires Background/Methods/Results/Conclusions, got {_heads}")
if F["abstract_cap_words"] > 250:
    note(f"abstract cap variant is {F['abstract_cap_words']} words, above a strict 250-word limit "
         f"(kept in the build source for a journal stricter than Cardiovascular Diabetology; "
         f"asserted below as NOT shipped)")

# ================= GATE F — the rendered panels must not contradict the text =================
# Added 2026-07-26. Every check below exists because the artifact ALREADY FAILED it while every
# earlier gate passed, and in each case only the prose half of a fix had landed. Gates A-E read
# .md/.docx/.xlsx; the figure PDFs were a blind spot, so a panel could assert what the text denied.
# These assert TRUTH about the shipped artifact, not the absence of a past mistake.

# The PDF reader is the SHARED one (~/.claude/lib/pdftext.py, on the Python path via a .pth), not a
# local copy. This file used to carry its own scanner, and on 2026-07-27 `pdftext.py --audit` found
# FIVE such copies across this project. Measuring them against the shared reader showed the local
# scanner was not blind but NOISY: it returned ~70,000 characters for a one-page cairo_pdf figure
# against ~1,000 from PyMuPDF, the extra 69,000 being CMap and font-encoding junk (CIDInit,
# beginbfchar, Adobe-Identity-UCS, glyph names). Every real panel string was recovered by BOTH, so
# no absence check was ever wrong — but a PRESENCE probe over 70,000 characters of junk is the
# inverted control CLAUDE.md warns about: the noisier the extractor, the likelier a probe passes by
# chance. Import raises loudly if the shared library is missing; a checker that cannot read must
# never report clean.
sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text

_PDFS = {rel(p): pdf_text(p) for p in ALL if p.lower().endswith(".pdf")}
if len(_PDFS) < 12:
    fail(f"GATE F [scope] only {len(_PDFS)} figure PDFs opened; expected at least 12")
_TXT = {rel(p): (text_of(p) or "") for p in ALL if text_of(p) is not None}
_SURF = dict(_TXT); _SURF.update(_PDFS)

# F1. The retired T2D mediated range. The covariance sweep replaced 68-79% with an envelope, and no
#     surface may quote the old pair. The PDF text layer encodes the en-dash as a literal \226, so a
#     "68.79%" regex could not match it - that is exactly how it survived in SupplFig7 undetected.
for k, t in _SURF.items():
    if re.search(r"68.{0,6}79\s*%", t):
        fail(f"GATE F [retired mediated range 68-79%] {k}")
# F2. Unqualified "DIRECT" as a panel label. MVMR identifies a component conditional on the modelled
#     exposures; the prose says "not mediated through CAD" and the panels must say the same thing.
for k, t in _PDFS.items():
    if re.search(r"%\s*DIRECT", t):
        fail(f"GATE F [unqualified '% DIRECT' panel label] {k}")
# F3. The graded evidence synthesis. Round-7 Q7 promoted it from a text panel inside Supplementary
#     Figure S7 to main-text Table 1 (scripts/build_tables.py), because a six-line summary of the
#     paper's whole evidence base does not belong in a supplementary lipid figure - and the panel and
#     the Results paragraph that restated it had drifted into disagreeing about the East Asian
#     staging order. The requirement is unchanged and now checked where the claim lives: staging is
#     bounded by a non-significant degree-preserving null, so it may never sit in the top tier.
_tab1 = _TXT.get("01_manuscript/TABLES.md", "")
_tab1_docx = _TXT.get("01_manuscript/CKM_Paper4_manuscript.docx", "")
if not _tab1:
    fail("GATE F [evidence tiers] 01_manuscript/TABLES.md is missing from the package")
else:
    _rows = [ln for ln in _tab1.split("\n") if ln.startswith("| **")]
    if len(_rows) < 8:
        fail(f"GATE F [evidence tiers] Table 1 has only {len(_rows)} graded rows")
    _staging = [ln for ln in _rows if "AHA stage ordering" in ln]
    if len(_staging) != 1:
        fail(f"GATE F [evidence tiers] Table 1 has {len(_staging)} staging rows; expected exactly 1")
    else:
        if _staging[0].startswith("| **Higher confidence**"):
            fail("GATE F [evidence tiers] Table 1 puts the AHA staging claim in the top tier, which "
                 "the degree-preserving null does not support")
        if "degree-preserving rewiring null" not in _staging[0]:
            fail("GATE F [evidence tiers] the Table 1 staging row must state the degree-preserving bound")
    # the generator must keep asserting its own tier vocabulary, or the table can be re-graded silently
    _bt = rd(os.path.join(BASE, "scripts", "build_tables.py"))
    if "TIERS = [" not in _bt or "assert all(t[0] in TIERS" not in _bt:
        fail("GATE F [evidence tiers] build_tables.py has lost its tier-vocabulary assertion")
    # and the table must actually reach the shipped manuscript, not only its .md twin
    if "Graded synthesis of the study" not in _tab1_docx:
        fail("GATE F [evidence tiers] Table 1 is not rendered into the shipped manuscript .docx")
# F4. Panel labels that assert more than the test behind them supports.
for _pat, _why in [(r"resolved in Fig", "Figure 3 grades these edges, it does not resolve them"),
                   (r"T2D reaches HFrEF,\s*not HFpEF",
                    "asserts a subtype difference the formal test supports only nominally")]:
    for k, t in _SURF.items():
        if re.search(_pat, t):
            fail(f"GATE F [over-claiming label: {_why}] {k}")
# F5. One abstract ships, not two. The CAP variant's wording predates the round-3 recalibrations.
_ab_shipped = _TXT.get("01_manuscript/ABSTRACT.md", "")
if "CAP variant" in _ab_shipped or _ab_shipped.count("**Background.**") != 1:
    fail("GATE F [two abstracts] shipped ABSTRACT.md must carry exactly one structured abstract")
# F9. A bare "negative control". HDL->CAD is a CONFOUNDED correlated marker, not a null control, and
#     round 2 replaced the label in the prose, on Figure 3 and in the workbook. It survived on
#     SupplFig2 until 2026-07-26 because the project's PDF reader saw only `(...) Tj` operators and
#     that legend is drawn with `[...] TJ` arrays. The check is only worth having now that the
#     extractor reads both — which is the point: a gate is only as wide as what it can see.
for k, t in _SURF.items():
    for m in re.finditer(r"negative[\s-]control", t, re.I):
        _ctx = t[max(0, m.start() - 40):m.start()]
        if not re.search(r"correlated.marker\s*$", _ctx, re.I):
            fail(f"GATE F [bare 'negative control'] {k}: ...{' '.join(_ctx.split())[-45:]}"
                 f"{t[m.start():m.end()]}...")

# F7. The size of the Steiger-directed graph, DERIVED from the file that draws it. This gate exists
#     because "54-edge directed causal graph" shipped in v4 Results AND in the STROBE checklist long
#     after the strict-SBP promotion took the graph to 53. Every gate passed, because no check ever
#     asked the source file how many edges it contains. A number in prose is a claim about a file.
_edges_csv = os.path.join(PKG, "05_source_data", "fig1_edges.csv")
if not os.path.exists(_edges_csv):
    fail("GATE F [graph size] 05_source_data/fig1_edges.csv missing; cannot derive the graph size")
else:
    import csv as _csv
    with open(_edges_csv, encoding="utf-8") as _fh:
        _n_graph = sum(1 for _ in _csv.DictReader(_fh))
    # Search FORWARD for the phrase, then take the NEAREST preceding "<n>-edge". A forward regex
    # from the number is wrong and was caught in testing: "the 132-edge network, the 53-edge
    # Bonferroni-significant Steiger-directed causal graph" made the gate read 132 as the graph size
    # and fail a sentence that is correct. Verify the verifier.
    _seen = False
    for k, t in _SURF.items():
        for m in re.finditer(r"(?:Steiger-directed|directed causal graph)", t):
            _pre = t[max(0, m.start() - 80): m.start()]
            _nums = re.findall(r"(\d+)[- ]edge", _pre)
            if not _nums:
                continue
            _seen = True
            if int(_nums[-1]) != _n_graph:
                fail(f"GATE F [graph size] {k} says a {_nums[-1]}-edge Steiger-directed graph; "
                     f"fig1_edges.csv contains {_n_graph}")
    if not _seen:
        fail(f"GATE F [graph size] no surface states the size of the Steiger-directed graph "
             f"({_n_graph} edges) — the claim was removed rather than corrected")
    # The same count is also stated in PROSE form -- "58 met the Bonferroni threshold and 54 of
    # those were also Steiger-direction-correct". The "<n>-edge" pattern above does not match that
    # phrasing, so the STROBE checklist shipped "53 of those ... forming the 54-edge graph", self-
    # contradictory, through the whole HbA1c correction. Complete file coverage cannot rescue a
    # pattern nobody wrote: scope has two axes, and this is the second one.
    _PROSE = re.compile(r"(\d+)\s+of\s+(?:those|which|them)\s+(?:were|are|was|is)\s+also\s+"
                        r"Steiger[- ]direct", re.I)
    _prose_seen = 0
    for k, t in _SURF.items():
        for m in _PROSE.finditer(t):
            _prose_seen += 1
            if int(m.group(1)) != _n_graph:
                fail(f"GATE F [graph size] {k} says {m.group(1)} of the Bonferroni-significant "
                     f"edges are Steiger-direction-correct; fig1_edges.csv contains {_n_graph}")
    if not _prose_seen:
        fail("GATE F [graph size] no surface states how many Bonferroni-significant edges are "
             f"Steiger-direction-correct ({_n_graph}) -- STROBE-MR item 10a requires the count")

    # and the Bonferroni count, derived the same way from derive_facts rather than typed
    _n_bonf = F["edges_passing_bonferroni"]
    if str(_n_bonf) not in _TXT.get("01_manuscript/RESULTS.md", ""):
        fail(f"GATE F [Bonferroni count] RESULTS must state the derived count {_n_bonf}")

# F30. NUMBERS-VS-SOURCE for the mediated proportions, and cross-surface identity for the range.
#      Table 1 shipped "37-142%" against "38-142%" everywhere else, because build_tables.py read
#      fig2_mediation.csv's ALREADY-ROUNDED pm_lo (37) and re-emitted it, while the full-precision
#      sweep says 37.61 -- which rounds to 38. Same defect class as the +0.41/+0.42 graphical
#      abstract: read from the canonical source, never from a lossier copy. A gate that only
#      compared the surfaces to each other would have been satisfied by all four printing 37.
_sweep_csv = os.path.join(BASE, "results", "mediation_covariance_sensitivity.csv")
if not os.path.exists(_sweep_csv):
    fail("GATE F [mediation range] results/mediation_covariance_sensitivity.csv missing; "
         "cannot check the mediated proportion against its source")
else:
    import csv as _csv2
    with open(_sweep_csv, encoding="utf-8") as _fh:
        _sw = [r for r in _csv2.DictReader(_fh)
               if all(float(r[k]) == 0 for k in ("rho_ab", "rho_total_direct", "rho_a_total"))]
    _want = {}
    for _r in _sw:
        _want[_r["exposure"]] = (f'{float(_r["pm_product_lo"]):.0f}'
                                 f'–{float(_r["pm_product_hi"]):.0f}%')
    _t2d = _want.get("T2D")
    if not _t2d:
        fail("GATE F [mediation range] no T2D independence row in the covariance sweep")
    else:
        # every surface that states a T2D mediated range must state THIS one
        _rng = re.compile(r"(\d{2})[–-](\d{2,3})%")
        _seen_any = False
        for k, txt in _SURF.items():
            for m in _rng.finditer(txt):
                if not m.group(0).endswith("142%"):
                    continue
                _seen_any = True
                if m.group(0) != _t2d:
                    fail(f"GATE F [mediation range] {k} states {m.group(0)}; the full-precision "
                         f"sweep at independence gives {_t2d}")
        if not _seen_any:
            fail(f"GATE F [mediation range] no surface states the T2D mediated proportion "
                 f"({_t2d}) -- the claim was removed rather than corrected")

# F31. A DESCRIBING DOCUMENT MUST NOT BE OLDER THAN WHAT IT DESCRIBES, and its locative claims
#      must be true. STROBE item 15 does not merely list the limitations, it says WHERE they are:
#      "the closing limitations paragraph". Round 8 split that paragraph into three; nothing was
#      deleted, so the item's CONTENT stayed true while its LOCATION went false, and the checklist
#      shipped to the editor describing a structure the manuscript no longer had. Every gate passed,
#      because nothing compared the checklist against the section it describes.
_desc_src = os.path.join(BASE, "figures", "STROBE_MR_CHECKLIST.md")
_described = [os.path.join(BASE, "figures", f)
              for f in ("DISCUSSION.md", "RESULTS.md", "METHODS.md", "CONCLUSIONS.md")]
if not os.path.exists(_desc_src):
    fail("GATE F [describing doc] figures/STROBE_MR_CHECKLIST.md missing")
else:
    _dt = os.path.getmtime(_desc_src)
    # Round 9: mtime alone is not evidence of an edit. A sync client on this machine moves mtimes on
    # byte-identical files, and this gate fired on a Results section that compared EQUAL to the
    # shipped copy. The cure a reader reaches for is `touch`, which disables the gate for good. So a
    # content hash is recorded when the gate passes, and "newer" must also mean "different".
    _stale_state_p = os.path.join(BASE, "manifest", "DESCRIBED_CONTENT.json")
    try:
        _stale_state = json.load(io.open(_stale_state_p, encoding="utf-8"))
    except Exception:
        _stale_state = {}
    _desc_md5 = hashlib.md5(io.open(_desc_src, "rb").read()).hexdigest()
    _seen = _stale_state.get(_desc_md5, {})

    def _changed_since_checklist(_path):
        """Newer by mtime AND different from what the checklist was last checked against."""
        _k = os.path.basename(_path)
        _now = hashlib.md5(io.open(_path, "rb").read()).hexdigest()
        _was = _seen.get(_k)
        return _now != _was if _was is not None else True

    for _p in _described:
        if os.path.exists(_p) and os.path.getmtime(_p) > _dt + 1 and _changed_since_checklist(_p):
            fail(f"GATE F [describing doc] STROBE_MR_CHECKLIST.md is OLDER than "
                 f"{os.path.basename(_p)} it describes "
                 f"({time.strftime('%H:%M', time.localtime(_dt))} vs "
                 f"{time.strftime('%H:%M', time.localtime(os.path.getmtime(_p)))}) — regenerate it")

    # The locative half: how many paragraphs of the SHIPPED Discussion are limitations paragraphs,
    # and does the checklist say that number? Counting is by the paragraph's own opening, which is
    # how a reader identifies one.
    # Count the limitations paragraphs from an explicit SOURCE MARKER, not from their opening
    # words. v1 of this gate matched openings, and the first rebalance that renamed one made it
    # report 1 where there were 2 -- red for the right reason, with a number that would have sent
    # someone to "fix" the prose. The marker is an HTML comment and is stripped before shipping.
    with open(os.path.join(BASE, "figures", "DISCUSSION.md"), encoding="utf-8") as _fh:
        _dsrc = _fh.read()
    _n = _dsrc.count("<!-- LIMITATIONS -->")
    if _n == 0:
        fail("GATE F [describing doc] no <!-- LIMITATIONS --> marker in figures/DISCUSSION.md; "
             "the limitations paragraphs must be marked so the checklist count can be checked")
    if "LIMITATIONS" in _TXT.get("01_manuscript/DISCUSSION.md", ""):
        fail("GATE F [describing doc] the LIMITATIONS marker reached the shipped Discussion")
    # Record what this checklist has now been checked against, so a later mtime touch on an
    # unchanged file cannot re-fire the gate. Written only from a clean describing-doc pass.
    if not [f for f in FAILS if "describing doc" in f]:
        _stale_state[_desc_md5] = {os.path.basename(_p): hashlib.md5(io.open(_p, "rb").read()).hexdigest()
                                   for _p in _described if os.path.exists(_p)}
        try:
            io.open(_stale_state_p, "w", encoding="utf-8", newline="").write(
                json.dumps(_stale_state, indent=1, sort_keys=True))
        except OSError:
            pass

    _claim = re.search(r"Discussion, the (closing limitations paragraph|"
                       r"(?:two|three|four) closing limitations paragraphs)",
                       _TXT.get("02_cover_declarations/STROBE_MR_CHECKLIST.md", ""))
    if not _claim:
        fail("GATE F [describing doc] STROBE item 15 no longer says where the limitations live")
    else:
        _words = {"closing limitations paragraph": 1, "two closing limitations paragraphs": 2,
                  "three closing limitations paragraphs": 3, "four closing limitations paragraphs": 4}
        _said = _words.get(_claim.group(1))
        if _said != _n:
            fail(f"GATE F [describing doc] STROBE item 15 locates the limitations in "
                 f"{_said} paragraph(s); the shipped Discussion has {_n}")

# F32. The shipped ancestry-interaction table must agree with the canonical renal source.
#      fig5_interaction.csv's renal rows predate the round-7 re-estimation and shipped 0.4315 /
#      0.0709 against the manuscript's 0.55 / 0.15 -- in 05_source_data AND inside Source_Data.zip.
#      Nothing caught it because every existing check compared a file against ITSELF or against the
#      prose; none compared two deposit files that describe the same quantity.
_f5 = os.path.join(PKG, "05_source_data", "fig5_interaction.csv")
_rc = os.path.join(PKG, "05_source_data", "renal_contrast.csv")
if not (os.path.exists(_f5) and os.path.exists(_rc)):
    fail("GATE F [interaction vs renal] fig5_interaction.csv or renal_contrast.csv missing "
         "from 05_source_data")
else:
    import csv as _csv3
    with open(_rc, encoding="utf-8") as _fh:
        _rcrows = list(_csv3.DictReader(_fh))
    with open(_f5, encoding="utf-8") as _fh:
        _f5all = list(_csv3.DictReader(_fh))
    # Round 8: three comparators per kidney edge, so the key is (edge, comparator source).
    # ORDER MATTERS: "TPMI" is a substring of the zero-overlap label too ("zero-overlap (BBJ
    # instruments, TPMI outcome)"), so the most specific pattern is tested first and the first match
    # wins. Matching loosely here silently compared the wrong arms.
    _SRC_LABEL = [("EAS_ZERO", "zero-overlap"), ("EAS_TPMI", "within-cohort"), ("EAS_BBJ", "Biobank Japan")]
    _f5rows = {}
    for _r in _f5all:
        _cmp = (_r.get("comparator") or "").strip().lower()
        for _s, _lab in _SRC_LABEL:
            if _lab.lower() in _cmp:
                _f5rows[(_r["edge"], _s)] = _r
                break
    _arms_seen = {_s for (_e, _s) in _f5rows}
    if len(_arms_seen) < 3:
        fail("GATE F [interaction vs renal] fig5_interaction.csv resolves only "
             f"{sorted(_arms_seen)} - the gate cannot tell which East Asian arm each row tests, so "
             "it would check a subset while reporting clean")

    def _arm(_exp, _src):
        _r = [x for x in _rcrows if x["exposure"] == _exp and x["source"] == _src]
        return (float(_r[0]["b_perSD"]), float(_r[0]["se_perSD"])) if len(_r) == 1 else None

    _canon = {}
    for _exp in ("SBP", "BMI"):
        _key = f"{_exp}\u2192CKD"
        _e = _arm(_exp, "EUR")
        for _s in ("EAS_BBJ", "EAS_TPMI", "EAS_ZERO"):
            _a = _arm(_exp, _s)
            if (_key, _s) not in _f5rows or not _e or not _a:
                fail(f"GATE F [interaction vs renal] cannot reconcile {_key} vs {_s}: "
                     f"row present={(_key, _s) in _f5rows}, EUR={bool(_e)}, EAS={bool(_a)}")
                continue
            _z = (_e[0] - _a[0]) / math.sqrt(_e[1] ** 2 + _a[1] ** 2)
            _p = math.erfc(abs(_z) / math.sqrt(2))
            _canon[(_exp, _s)] = _p
            _shipped = float(_f5rows[(_key, _s)]["p_int"])
            if abs(_shipped - _p) > 1e-3:
                fail(f"GATE F [interaction vs renal] fig5_interaction.csv gives {_key} vs {_s} p_int="
                     f"{_shipped:.4f}; renal_contrast.csv supports {_p:.4f} — the interaction table is "
                     f"stale against the canonical renal source")
        # the prose must quote a value some comparator actually supports, at the precision printed
        for _k, _txt in _TXT.items():
            if not _k.startswith("01_manuscript/"):
                continue
            for _m in re.finditer(re.escape(_key) + r"[^.]{0,80}?\*?P\*?\s*=\s*([0-9.]+)", _txt):
                _v = float(_m.group(1))
                _dec = len(_m.group(1).split(".")[1]) if "." in _m.group(1) else 0
                _tol = 0.5 * 10 ** (-_dec) + 1e-9
                if not any(abs(_v - _pc) <= _tol for _pc in _canon.values()):
                    fail(f"GATE F [interaction vs renal] {_k} states {_key} P = {_m.group(1)}; no "
                         f"comparator in renal_contrast.csv supports it "
                         f"({', '.join(f'{_s}={_pc:.4f}' for (_x, _s), _pc in _canon.items() if _x == _exp)})")

# F35. DEPOSIT IDENTIFIERS come from one file and cite the CONCEPT DOI. The author pasted the VERSION
#      DOI (10.5281/zenodo.22813027) when v1.2.0 was archived -- the same mix-up Paper B had. The
#      concept DOI resolves to the latest version and is what a manuscript should cite; the version
#      DOI pins one release alone. Both are in manifest/DEPOSIT.json, re-derived from the Zenodo API.
#      Extended 2026-09-28: the concept DOI resolves to whatever was released last, so the statements
#      also name the release they describe. Every journal-facing surface that cites the concept DOI
#      must name "release <cited_version>" from DEPOSIT.json, no other release label may appear, the
#      code-availability surfaces must all cite the DOI, and cited_version must not be older than the
#      released version (after release the two are equal). Any other release-shaped label (a released
#      deposit version anywhere on a journal-facing surface, or any "vX.Y.Z" in words about the deposit)
#      fails, and so does a link to a Zenodo VERSION record (DEPOSIT.json released_version_records).
#      The rule lives in scripts/lib_package.py so it can be tested on synthetic inputs; whether the
#      release actually exists is checked online by `verify_repo.py --release`.
import lib_package as _lp
_dep_p = os.path.join(BASE, "manifest", "DEPOSIT.json")
if not os.path.exists(_dep_p):
    fail("GATE F [deposit ids] manifest/DEPOSIT.json missing")
else:
    with open(_dep_p, encoding="utf-8") as _fh:
        _dep = json.load(_fh)
    for _msg in _lp.check_deposit_ids(_SURF, _dep):
        fail(_msg)

# F8. Supplementary Methods must reach BOTH shipped twins, and must not be duplicated in the main
#     Methods. The move was deferred for exactly this reason: SUPPLEMENTARY_INFORMATION.md is written
#     from source while the .docx is assembled block by block, so text can land in one and not the
#     other. Counts are DERIVED from the source, never typed.
_sm_src = rd(os.path.join(FIG, "SUPPL_METHODS.md"))
_n_src = len(re.findall(r"^## Supplementary Methods ", _sm_src, flags=re.M))
if _n_src < 15:
    fail(f"GATE F [suppl methods] source has only {_n_src} sections")
else:
    for _surf in ("04_supplementary/SUPPLEMENTARY_INFORMATION.md",
                  "04_supplementary/SUPPLEMENTARY_INFORMATION.docx"):
        _n = len(re.findall(r"Supplementary Methods \d+ \|", _TXT.get(_surf, "")))
        if _n != _n_src:
            fail(f"GATE F [suppl methods] {_surf} carries {_n} sections; source has {_n_src} — "
                 f"the two shipped twins disagree")
    # nothing moved may still stand in the main Methods: assert on the first clause of each block
    _meth_txt = _TXT.get("01_manuscript/METHODS.md", "")
    for _m in re.finditer(r"^## Supplementary Methods [^\n]*\n\n(.{40,110}?)[,.;]", _sm_src,
                          flags=re.M | re.S):
        _frag = re.sub(r"\s+", " ", _m.group(1)).strip()
        if _frag and _frag in re.sub(r"\s+", " ", _meth_txt):
            fail(f"GATE F [suppl methods duplicated in Methods] '{_frag[:60]}...'")
    # and every Supplementary Methods number the Methods points at must exist
    for _n in sorted({int(x) for x in re.findall(r"Supplementary Methods (\d+)", _meth_txt)}):
        if not re.search(rf"^## Supplementary Methods {_n} \|", _sm_src, flags=re.M):
            fail(f"GATE F [dangling pointer] Methods cites Supplementary Methods {_n}, which does not exist")

# F10. Round-4 Tier 1: staging places traits in earlier clinical STAGES; it does not establish that
#      they are causally upstream. The phrase was corrected once in RESEARCH_INSIGHTS.md and came
#      back on the next build, because that file is GENERATED by build_research_insights.py and the
#      edit had been made to the artifact rather than to its generator. This gate catches that class.
for k, t in _SURF.items():
    if re.search(r"causally upstream", t, re.I):
        fail(f"GATE F [staging overclaim] {k}: 'causally upstream' — staging places traits in earlier "
             f"clinical stages; it does not prove causality")

# ---- F11-F15: round-4 Tier 2. Each is a CLASS the reviewer found one instance of; every one of the
#      five turned out to have instances the review did not name, in files the fix list did not list.
#      Reader-facing = what the journal receives. README_SUBMISSION.md, _author_todo/ and the
#      checksum/source-data manifests are ours; they may name build paths.
_READER = {k: t for k, t in _SURF.items()
           if k.startswith(("01_manuscript/", "02_cover_declarations/", "04_supplementary/",
                            "03_main_figures/"))}
if len(_READER) < 30:
    fail(f"GATE F [scope] only {len(_READER)} reader-facing surfaces opened for F11-F15; expected 30+")

# F11. Internal typography on a shipped panel. Round 4 asked for "beta_iv" and the ASCII arrows on
#      four SUPPLEMENTARY figures; the PDF text layers showed the same class on MAIN Figures 1 and 4,
#      which the review had not opened. Edge keys stay ASCII in the CSVs and are typeset via
#      fig_setup.R::disp_edge at plot time, so this asserts the DISPLAY, not the data.
#      NB: the arrow glyph itself is not recoverable from these subsetted fonts, so this is an
#      absence check with no presence twin - hence the char-count floor below, which is the only
#      thing standing between "clean" and "the reader went blind".
for k, t in _PDFS.items():
    # A blind reader passes every absence check, and a FLOODED one passes every presence probe, so
    # the plausible band is asserted at BOTH ends. Measured on the shipped set with the shared
    # reader: 389-1,336 characters for a one-page composite figure. The floor catches an unreadable
    # panel; the ceiling catches the noise mode that made the retired local scanner return ~70,000.
    if not 200 <= len(t) <= 6000:
        fail(f"GATE F [scope] {k} yielded {len(t)} characters, outside the plausible 200-6,000 band "
             f"for a one-page figure; this reader is either blind or flooded, so no absence or "
             f"presence claim over it can be trusted")
    for _m in re.finditer(r"\b[a-z]+_[a-z]+\b", t):
        fail(f"GATE F [variable name on a panel] {k}: '{_m.group(0)}'")
# The ASCII arrow is banned on EVERY reader-facing surface, not only the panels: 259 cells of the
# Supplementary Tables workbook (Additional file 3, which reviewers read as tables) carried it while
# the review had named only four supplementary figures. The machine-readable copies keep the ASCII
# key and ship separately as Additional file 5, so 05_source_data is deliberately outside _READER.
for k, t in _READER.items():
    for _m in re.finditer(r"[A-Za-z0-9]+->[A-Za-z0-9]+", t):
        fail(f"GATE F [ASCII arrow in reader-facing text] {k}: '{_m.group(0)}' — typeset it")
# PRESENCE TWIN. The rule above is an absence check, and the shared reader decodes U+2192, so the
# panels that carry edge labels must be shown to actually carry the TYPESET arrow. Without this, a
# renderer that dropped its edge labels entirely would report cleaner than one that kept them.
for _k in ("03_main_figures/Figure1.pdf", "03_main_figures/Figure4.pdf",
           "04_supplementary/SupplFig2.pdf", "04_supplementary/SupplFig3.pdf",
           "04_supplementary/SupplFig4.pdf", "04_supplementary/SupplFig5.pdf"):
    _t = _PDFS.get(_k)
    if _t is None:
        fail(f"GATE F [scope] {_k} was not opened; the arrow presence twin cannot run")
    elif "→" not in _t:
        fail(f"GATE F [typeset arrow missing] {_k} carries no '→'; its edge labels are gone, not fixed")

# F12. Revision-history language. A first submission must not narrate its own build history. The
#      review named one clause in METHODS; two more were shipping, one of them in a supplementary
#      figure legend, one row away from the sentence that had been fixed.
for k, t in _READER.items():
    for _m in re.finditer(r"(?:an?|the)\s+(?:earlier|previous|prior)\s+(?:build|draft|version)"
                          r"|\bearlier build\b", t, re.I):
        fail(f"GATE F [revision-history language] {k}: '{_m.group(0)}'")

# F13. Figure 4c must PRINT the fitted global offset, and it must be the number the fit produced.
#      This is a PRESENCE check on purpose: F11 above is pure absence, and an absence-only gate over
#      a PDF cannot tell a clean panel from an unreadable one.
_gs_rows = list(csv.DictReader(open(os.path.join(RES, "interaction_global_scale.csv"),
                                    encoding="utf-8")))
_slopes = {r["global_slope"] for r in _gs_rows}
if len(_slopes) != 1:
    fail(f"GATE F [global offset] interaction_global_scale.csv carries {len(_slopes)} distinct slopes")
else:
    _slope_s = f"{float(_slopes.pop()):.3f}"
    _f4 = _PDFS.get("03_main_figures/Figure4.pdf", "")
    if _slope_s not in _f4:
        fail(f"GATE F [global offset] Figure4.pdf does not print the fitted slope {_slope_s}; the "
             f"panel's solid line is unlabelled or the label was typed rather than derived")
    _s6leg = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
    if _slope_s not in _s6leg:
        fail(f"GATE F [global offset] the Supplementary Figure S6 legend must report {_slope_s}, the "
             f"same fit Figure 4c draws")

# F14. Every figure legend, main and supplementary, within the journal's limits: title <= 15 words and
#      legend <= 300 words, counted SEPARATELY (BMC/Springer states them separately). The main legends were
#      trimmed in v4.3 and S6 was left at 419 words. Round 10 (final audit, m-21): the count was title plus
#      legend by whitespace, which Microsoft Word does not reproduce - Word also splits on en and em dashes,
#      and gave 301 for Figure 4 and S6 against this gate's 300 while the gate said 300. Both parts are now
#      counted the way GATE C counts the abstract.
_wc = lambda s: len([w for w in re.split(r"[\s\u2013\u2014]+", s.replace("**", "").replace("*", "")) if w])
def _legend_words(txt, pat):
    """{name: (title words, legend words)}; the title is the bold run after 'Figure N |'."""
    out, hits = {}, [(m.start(), m.group(1)) for m in re.finditer(pat, txt)]
    for i, (s, name) in enumerate(hits):
        e = hits[i + 1][0] if i + 1 < len(hits) else len(txt)
        seg = txt[s:e]
        m = re.match(r"\*\*[^|]*\|\s*(.*?)\*\*(.*)", seg, flags=re.S)
        out[name] = (_wc(m.group(1)), _wc(m.group(2))) if m else (0, _wc(seg))
        if not m:
            fail(f"GATE F [legend length] {name}: no bold title found, so title and legend cannot be separated")
    return out
_LEGEND_CAP, _TITLE_CAP = 300, 15
_sfw = _legend_words(_TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", ""),
                     r"\*\*(Supplementary Figure S\d+) \|")
if len(_sfw) < 7:
    fail(f"GATE F [scope] only {len(_sfw)} supplementary legends found; expected 7")
_mfw = _legend_words(_TXT.get("01_manuscript/FIGURE_LEGENDS.md", ""), r"\*\*(Figure \d+) \|")
if len(_mfw) < 4:
    fail(f"GATE F [scope] only {len(_mfw)} main legends found; expected 4")
for _n, (_tw, _w) in sorted({**_mfw, **_sfw}.items()):
    if _w > _LEGEND_CAP:
        fail(f"GATE F [legend length] {_n} legend is {_w} words, over the {_LEGEND_CAP}-word limit")
    if _tw > _TITLE_CAP or _tw == 0:
        fail(f"GATE F [legend length] {_n} title is {_tw} words (limit {_TITLE_CAP})")

# F14b. AN ARROW WITH NO LEFT OPERAND (round 10, final audit m-4). "The →BMI lean-diabetes edge" had shipped
#       in every package from v1: the Discussion, the STROBE checklist (twice), the S6 legend note, and the S8
#       title and Contents row. A directed edge needs both ends. An arrow that abuts its right operand with
#       nothing but a space, a bracket or a line start before it is flagged; spaced arrows ("x → y") pass.
#       Scope: the authored text surfaces. Figure PDFs are excluded: Figure 2's panel label "adiposity →HF"
#       has its left operand, and a pattern cannot tell a missing operand from a spacing choice in a label.
for _k, _t in sorted((k, v) for k, v in _READER.items() if k.endswith((".md", ".docx", ".xlsx"))):
    for _m in re.finditer(r"(?:^|[\s(\[])\u2192(?=[^\s\u2192])", _t, flags=re.M):
        fail(f"GATE F [arrow with no left operand] {_k}: '{_t[max(0, _m.start() - 20):_m.end() + 12]}'")

# F15. Build-tree paths in reader-facing text. The criterion is REACHABILITY: no surface the journal
#      receives may name a location the reader cannot open. `05_source_data/forward_local_edges.csv`
#      is the package's own internal layout (the reader is given "Additional file 5"), and
#      `results/` is our build tree. A BARE filename is allowed — those name artifacts in the
#      deposited repository that Code availability points at — so the pattern requires a directory
#      component. Written this way the gate also caught the Supplementary Tables Contents column,
#      which was headed "Source (results/)" and which no review round had opened.
for k, t in _READER.items():
    for _m in re.finditer(r"0[1-5]_[a-z_]+/[\w./-]*|(?<![\w-])(?:scripts|figures|results|panels)/[\w./-]+"
                          r"|independent_build|suppfig_data/", t):
        fail(f"GATE F [build-tree path in reader-facing text] {k}: '{_m.group(0)}'")

# F16. Raw markdown syntax reaching a shipped .docx. The Additional-files table shipped in the
#      submitted manuscript as seven literal paragraphs, separator row included, because the
#      Declarations loop in build_manuscript_docx.py had no table branch while the packager's
#      renderer did. Nothing had ever looked at the .docx as a READER sees it.
for _r in sorted(k for k in _READER if k.endswith(".docx")):
    _t = _TXT.get(_r, "")
    for _ln in _t.split("\n"):
        _s = _ln.strip()
        if _s.startswith("|") or "|---" in _s:
            fail(f"GATE F [raw markdown in a .docx] {_r}: '{_s[:60]}' — render it as a Word table")
    for _m in re.finditer(r"(?<!\*)\*\*[^*\n]{1,60}\*\*(?!\*)", _t):
        fail(f"GATE F [raw markdown in a .docx] {_r}: literal bold markers '{_m.group(0)[:40]}'")

# F17. THE CEILING STATISTIC: the degree-preserving edge-rewiring null bounds the paper's headline
#      staging claim, and Figure 1f printed P = 0.31 from a two-day-stale CSV while the Abstract,
#      Results, Discussion and the figure's own legend all said 0.27 — the value the analysis
#      produced. Four review rounds and every gate passed over it, because every check was an
#      ABSENCE check over prose and none compared a number on a PANEL to its source. Assert the
#      chain: canonical output == prose == what the figure prints.
_cn_txt = rd(os.path.join(RES, "staging_constrained_nulls.txt"))
_m_can = re.search(r"C\. Degree-preserving edge-rewiring null[^\n]*?P = ([\d.]+)", _cn_txt)
if not _m_can:
    fail("GATE F [ceiling statistic] cannot read the degree-preserving null P from "
         "staging_constrained_nulls.txt — the gate has no source to check against")
else:
    _p_can = float(_m_can.group(1))
    _shown = f"{_p_can:.2f}"                      # the panel and the prose both print 2 dp
    for _surf in ("01_manuscript/ABSTRACT.md", "01_manuscript/RESULTS.md",
                  "01_manuscript/DISCUSSION.md", "01_manuscript/FIGURE_LEGENDS.md"):
        _t = _TXT.get(_surf, "")
        _ps = re.findall(r"degree-preserving[^.]{0,120}?\(\*?P\*? = ([\d.]+)\)", _t)
        for _p in _ps:
            if abs(float(_p) - _p_can) > 5e-3:
                fail(f"GATE F [ceiling statistic] {_surf} states degree-preserving P = {_p}, but "
                     f"staging_constrained_nulls.txt gives {_p_can}")
    _f1 = _PDFS.get("03_main_figures/Figure1.pdf", "")
    if not re.search(rf"P\s*=\s*{re.escape(_shown)}\b", _f1):
        fail(f"GATE F [ceiling statistic] Figure1.pdf does not print P = {_shown} for the "
             f"degree-preserving null; the panel and the prose disagree")

# F18. Truncated Supplementary Methods. The 20-section move relocated blocks verbatim, and because
#      SUPPL_METHODS.md is not in lib_vancouver.REWRITE a citation could not travel with them — so
#      two sentences were cut at their citation and left dangling. Section 5 ended at "A
#      degree-preserving", which is the DEFINITION of the null the Abstract, Results, Discussion and
#      Figure 1f all rest on; section 13 ended at "the conventional threshold of 10". Both shipped in
#      the .md and the .docx. Assert every section ends in a terminal stop.
_si = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
_sm_secs = re.findall(r"^## (Supplementary Methods \d+)[^\n]*\n\n([^\n]+)", _si, flags=re.M)
if len(_sm_secs) < 20:
    fail(f"GATE F [scope] only {len(_sm_secs)} Supplementary Methods sections read for the "
         f"truncation check; expected at least 20")
for _name, _body in _sm_secs:
    if _body.rstrip()[-1:] not in ".!?":
        fail(f"GATE F [truncated section] {_name} ends mid-sentence: "
             f"'...{_body.rstrip()[-55:]}'")

# F19. DIALECT CONSISTENCY. Never checked on this paper until 2026-07-27, because both local prose
#      scanners were forks of one another and neither carried the spelling lens the shared
#      ~/.claude/lib/prosecheck.py has. The manuscript is British (231 tokens vs 32); the minority
#      forms turned out to be proper nouns, CRediT terms and verbatim reference titles — all correct
#      — except "labeling/labelings", which sat beside "labelled" x4 in the same package.
#      Only TRUE variant pairs are listed, so "size", "arise", "imprecise" and the plural "analyses"
#      cannot pollute the count, and REFERENCES_NUMBERED.md is excluded because a citation title is
#      quoted verbatim and must never be re-spelled.
_DIALECT = [("harmonis", "harmoniz"), ("normalis", "normaliz"), ("summaris", "summariz"),
            ("prioritis", "prioritiz"), ("formalis", "formaliz"), ("generalis", "generaliz"),
            ("standardis", "standardiz"), ("recognis", "recogniz"), ("organis", "organiz"),
            ("minimis", "minimiz"), ("maximis", "maximiz"), ("categoris", "categoriz"),
            ("analys", "analyz"), ("behaviour", "behavior"), ("colour", "color"),
            ("favour", "favor"), ("modelling", "modeling"), ("modelled", "modeled"),
            ("labelling", "labeling"), ("labelled", "labeled"), ("signalling", "signaling"),
            ("centred", "centered"), ("grey", "gray"), ("haemoglobin", "hemoglobin")]
_SUF = r"(?:e|es|ed|ing|ation|ations|s)?"
# The ae/oe families, added 2026-07-27 after an adversarial pass found ischaemic x1 against
# ischemic x5 — in the .docx the two spellings sat in the SAME sentence stem in adjacent sections.
# The earlier sweep missed it for one reason: ischaem/ischem was not in the list. Complete FILE
# coverage and a passing mutation test cannot rescue a PATTERN nobody wrote.
# These stems take adjectival/nominal endings the verb suffix group above does not allow
# ("ischaemic", "aetiology", "paediatric"), so they carry their own.
_DIALECT_AE = [("ischaem", "ischem"), ("aetiolog", "etiolog"), ("haemodynam", "hemodynam"),
               ("oedema", "edema"), ("oestrog", "estrog"), ("paediatr", "pediatr"),
               ("foetal", "fetal"), ("anaemi", "anemi"), ("haemostas", "hemostas")]
_SUF_AE = r"(?:ic|ics|ical|ically|y|ies|en|ens|a|as|is|ous|ed|es|s)?"
# R6 (2026-08-20): the metabolic terms glycaemia / dysglycaemia / dyslipidaemia were harmonised to
# British to match the manuscript's register (haemoglobin / ischaemic / favoured / aetiology); the
# earlier "deliberately American" stance is retired. Enforced by the substring guard below, because
# the \b-anchored variant-pair machinery cannot reach the "dys-" prefix or the adjectival "-ic".
# fixed field terms and proper nouns that are NOT dialect choices
_DIA_OK = re.compile(r"Mendelian[- ]randomi[sz]ation|GWAS Catalog|Conceptualization|"
                     r"Medical Cent(?:er|re)|Center for Bioenergetics|harmonise_data", re.I)
_br = _am = 0
_am_hits = []
for k, t in _READER.items():
    if "REFERENCES" in k:
        continue
    # The manuscript .docx CONTAINS the rendered reference list, so sweeping it whole re-imports
    # every citation title. Cut at the References heading: titles are quoted verbatim and a gate
    # that asked them to change dialect would be asking for a corrupted citation.
    if k.endswith("CKM_Paper4_manuscript.docx"):
        _cut = re.search(r"^References\s*$", t, flags=re.M)
        if not _cut:
            fail("GATE F [scope] manuscript .docx has no 'References' heading; the dialect sweep "
                 "cannot exclude the reference titles and would report false positives")
            continue
        t = t[:_cut.start()]
    for _tbl, _suf in ((_DIALECT, _SUF), (_DIALECT_AE, _SUF_AE)):
        for _b, _a in _tbl:
            for _m in re.finditer(rf"\b{_b}{_suf}\b", t, re.I):
                if not _DIA_OK.search(t[max(0, _m.start() - 30):_m.end() + 30]):
                    _br += 1
            for _m in re.finditer(rf"\b{_a}{_suf}\b", t, re.I):
                if not _DIA_OK.search(t[max(0, _m.start() - 30):_m.end() + 30]):
                    _am += 1; _am_hits.append((k, _m.group(0)))
if _br + _am < 50:
    fail(f"GATE F [scope] dialect sweep saw only {_br + _am} variant tokens; the manuscript has "
         f"hundreds, so this sweep is not reading the package")
elif _br and _am:
    fail(f"GATE F [mixed dialect] {_br} British vs {_am} American variant tokens; the minority set "
         f"is {sorted({h for _, h in _am_hits})[:8]}")

# R6 metabolic-dialect regression guard (substring; see comment above). The \b-anchored machinery
# cannot reach "dysglycaemia" (mid-word) or the "-ic" ending, so assert the American forms directly.
for _k, _t in _READER.items():
    if "REFERENCES" in _k:
        continue
    if _k.endswith("CKM_Paper4_manuscript.docx"):
        # docx_text appends ALL table cells AFTER all paragraphs, so cutting the merged text at
        # "References" also drops the table cells — that is how a stale "dysglycemia" in the Research
        # Insights box (a table cell) escaped this gate in one R6 build. Read paragraphs and cells
        # separately: cut the paragraph stream at References (reference titles live there and
        # legitimately spell "glycemic traits"); scan the table cells uncut (no reference titles there).
        _doc = Document(os.path.join(PKG, _k.replace("/", os.sep)))
        _para = "\n".join(p.text for p in _doc.paragraphs)
        _cp = re.search(r"^References\s*$", _para, flags=re.M)
        if _cp:
            _para = _para[:_cp.start()]
        _t = _para + "\n" + "\n".join(c.text for tb in _doc.tables for r in tb.rows for c in r.cells)
    _mh = sorted({m.group(0) for m in re.finditer(r"(?:dys)?glycemi[a-z]*|lipidemi[a-z]*", _t, re.I)})
    if _mh:
        fail(f"GATE F [dialect] American metabolic spelling {_mh[:4]} in {_k}; R6 harmonised these "
             f"to British (glycaemia / dysglycaemia / dyslipidaemia)")

# F20. CROSS-REPRESENTATION. An artifact has representations, and a gate over one says nothing about
#      the others. Every .md/.docx twin must carry the same numbers, the same figure/table callouts
#      and the same citations — that is the boundary Paper A's reference-numbering blocker lived on,
#      and it is the boundary on which SUPPLEMENTARY_INFORMATION's twins were found to disagree
#      (the .docx told the reader where the tables were and the .md did not). Uses the SHARED
#      prosecheck.guard, not a local copy.
sys.path.insert(0, SHARED_LIB)
try:
    import prosecheck as _PC
except Exception as _e:                      # a missing checker must be loud, never silently skipped
    fail(f"GATE F [cross-representation] shared prosecheck unavailable ({_e}); the twin check "
         f"cannot run and must not be reported as clean")
    _PC = None
if _PC is not None:
    import io as _io, tempfile as _tf
    _twins = [(k, k[:-5] + ".md") for k in _SURF if k.endswith(".docx") and k[:-5] + ".md" in _TXT]
    if len(_twins) < 5:
        fail(f"GATE F [scope] only {len(_twins)} .md/.docx twin pairs found; expected at least 5")
    for _dx, _md in sorted(_twins):
        _a = os.path.join(_tf.gettempdir(), "gate_" + os.path.basename(_md))
        _b = os.path.join(_tf.gettempdir(), "gate_" + os.path.basename(_dx) + ".txt")
        _io.open(_a, "w", encoding="utf-8").write(_TXT[_md])
        _io.open(_b, "w", encoding="utf-8").write(_SURF[_dx])
        _sink = _io.StringIO()
        if not _PC.guard(_a, _b, out=_sink):
            _detail = " | ".join(l.strip() for l in _sink.getvalue().split("\n")
                                 if "DROPPED" in l or "ADDED" in l)
            fail(f"GATE F [cross-representation] {_md} and its .docx twin disagree: {_detail[:220]}")

# F21. DANGLING MAIN-FIGURE CALLOUT. The STROBE checklist cited "Figures 2d–e, 3, 6b–d" while the
#      package ships four main figures: migrate_fig56_to_supp.py maps main 5/6 to Supplementary
#      S6/S7, but its XREF regex requires the digit to follow "Figure(s)" directly, and here the
#      "Figures" prefix had already been consumed by "2d–e" in the same comma list. Its survivor
#      check used the SAME regex, so it could not see what the regex could not match. Assert the
#      truth instead: every main-figure number a reader-facing surface cites must exist.
_n_main = F["main_figures"]
for k, t in _READER.items():
    # PANELS ARE IN SCOPE. This rule previously skipped .pdf, and that is exactly how Supplementary
    # Figure S2 shipped an on-panel "(attenuates in MVMR, Fig 6)" through five rounds: the migration
    # that renamed main Figure 6 rewrote .md sources only, and the gate that catches dangling
    # main-figure callouts declined to read the one surface the stale reference was on.
    for _m in re.finditer(r"\bFigs?\.?\s+((?:\d+[a-h]?(?:\s*[,–-]\s*[a-h])?(?:\s*(?:,|and)\s*)?)+)"
                          r"|\bFigures?\s+((?:\d+[a-h]?(?:\s*[,–-]\s*[a-h])?(?:\s*(?:,|and)\s*)?)+)", t):
        for _n in re.findall(r"\b(\d+)", _m.group(1) or _m.group(2) or ""):
            if int(_n) > _n_main:
                fail(f"GATE F [dangling figure callout] {k} cites main Figure {_n}, but the package "
                     f"ships {_n_main} main figures: '{' '.join(_m.group(0).split())[:60]}'")

# F23. The journal-facing TITLE PAGE carries no internal production metrics and no pointer to an
#      editable source file. It was shipping a word-count inventory, a "287 words (short variant)"
#      naming an abstract the package does not ship, and "see ABSTRACT.md".
_tp = _TXT.get("02_cover_declarations/TITLE_PAGE.md", "")
if not _tp:
    fail("GATE F [scope] TITLE_PAGE.md was not read; the title-page rule cannot run")
for _bad in ("Manuscript metrics", "short variant", "ABSTRACT.md", "Main text total",
             "Main display items"):
    if _bad in _tp:
        fail(f"GATE F [title page] carries internal production detail: '{_bad}'")

# F24. Each declared Additional file must be ONE physical upload, sequentially named. The inventory
#      declared "Additional file 4 | PDF" for seven SupplFig PDFs and "Additional file 5 | CSV" for
#      forty-seven CSVs — many files described as one, which the journal's instructions do not allow.
#      Extended 2026-09-28: the Format column states the file EXTENSION (".docx"), which must equal the
#      physical file's; the package keeps its descriptive names and each Additional file is uploaded as
#      "Additional file N.<ext>". One map (scripts/lib_package.py UPLOAD_NAMES) is the expectation here
#      and the source of the README upload table, so the inventory, the map, the README and the
#      physical files are asserted to agree. Because the map feeds both the README and this check, the
#      file it sends as Additional file N is also identified from its own CONTENT (its first heading,
#      the workbook's Contents title and sheet span, the source-data manifest's heading) and must match
#      the title the inventory declares for N; two .docx files share an extension, so a swapped map
#      would otherwise pass.
import lib_package as _lp
for _msg in _lp.check_additional_files(_TXT.get("02_cover_declarations/DECLARATIONS.md", ""),
                                       _TXT.get("README_SUBMISSION.md", ""), PKG, _READER.values()):
    fail(_msg)

# F22. THE GRAPHICAL ABSTRACT MUST AGREE WITH THE MANUSCRIPT. It printed the BMI→HF direct effect as
#      +0.41 while the Abstract, Results, Discussion and Figure 2 all printed +0.42, through every
#      review round. Cause: it read data/fig2_mediation.csv, which prep_newpanels.py writes at the
#      3 decimals results/formal_mediation.txt prints, and 0.415 as a double is 0.41499999999999998,
#      so "%+.2f" rounded down. "Read not typed" was true and still not enough — the value came from
#      a lossier COPY of the same quantity. Assert the printed label against the canonical source.
_ga = _PDFS.get("03_main_figures/GraphicalAbstract.pdf", "")
_mvc = [r for r in csv.DictReader(open(os.path.join(RES, "mvmr_cascade.csv"), encoding="utf-8"))
        if r.get("model") == "HF_via_CAD" and r.get("exposure") == "BMI" and r.get("outcome") == "HF"]
if len(_mvc) != 1:
    fail(f"GATE F [graphical abstract] expected exactly one BMI→HF row in mvmr_cascade.csv, "
         f"found {len(_mvc)}")
else:
    _want = f"{float(_mvc[0]['direct_b']):+.2f}"
    if _want not in _ga:
        fail(f"GATE F [graphical abstract] does not print the BMI→HF direct effect {_want} that "
             f"mvmr_cascade.csv gives; it is showing a differently-rounded copy")
    if _want not in _TXT.get("01_manuscript/ABSTRACT.md", ""):
        fail(f"GATE F [graphical abstract] the Abstract does not state {_want}, so the figure and "
             f"the manuscript cannot both be right")

# R6 (2026-08-20): F22 above reads only the PDF TEXT LAYER. The defect it is named for lived in the PNG
# RASTER — the journal-facing format — which a SEPARATE, stale render had left printing +0.41 while the
# PDF printed +0.42. No OCR is available here to read the raster's text, so assert the two twins were
# CO-GENERATED: graphical_abstract.R writes the PNG and PDF from one ggplot object in a single run,
# seconds apart, and the package copies both with copy2 (mtime preserved). A stale separately-written
# PNG diverges in mtime. Also assert the PNG is a valid 920x300 raster.
import struct as _struct
_ga_png = os.path.join(PKG, "03_main_figures", "GraphicalAbstract.png")
_ga_pdf_p = os.path.join(PKG, "03_main_figures", "GraphicalAbstract.pdf")
if os.path.exists(_ga_png) and os.path.exists(_ga_pdf_p):
    with open(_ga_png, "rb") as _fh:
        _hdr = _fh.read(24)
    if _hdr[:8] != b"\x89PNG\r\n\x1a\n":
        fail("GATE F [graphical abstract] GraphicalAbstract.png is not a valid PNG raster")
    else:
        _wpx, _hpx = _struct.unpack(">II", _hdr[16:24])
        if (_wpx, _hpx) != (920, 300):
            fail(f"GATE F [graphical abstract] the PNG raster is {_wpx}x{_hpx}, not the CVD 920x300")
    _dt = abs(os.path.getmtime(_ga_png) - os.path.getmtime(_ga_pdf_p))
    if _dt > 120:
        fail(f"GATE F [graphical abstract] the PNG and PDF twins were not co-generated ({_dt:.0f}s "
             f"apart); the PNG raster may be a stale render diverging from the +{_want} PDF")
else:
    fail("GATE F [graphical abstract] the GraphicalAbstract PNG/PDF twins are not both present")

# F25. REVISION-HISTORY / REVIEWER-RESPONSE LANGUAGE (R6, 2026-08-20). The round-6 review found the
# Results and Discussion still narrating internal corrections. A first submission must read as a
# description of the current analysis, so these literal phrases are banned on every shipped surface.
_HISTORY = ["correcting a recurring hazard", "recurring hazard in CKM MR", "survived the crossing",
            "we therefore reframe", "we now re-read", "coronary-proxy value had overstated",
            "fixed in advance from the staging", "hold deliberately hedged", "resembled a web"]
for k, t in _READER.items():
    for _h in _HISTORY:
        if _h in t:
            fail(f"GATE F [revision-history language] '{_h}' in {k}; a first submission must describe "
                 f"the current analysis, not narrate corrections")

# F6. Cardiovascular Diabetology requires LLM use to be documented in Methods. Assert the section is
#     present and names both the assistance and the author's responsibility - not merely the word.
_meth = _TXT.get("01_manuscript/METHODS.md", "")
if not re.search(r"large language model", _meth, re.I):
    fail("GATE F [LLM disclosure] METHODS must document any LLM use (journal requirement)")
elif not re.search(r"full responsibility", _meth, re.I):
    fail("GATE F [LLM disclosure] the disclosure must affirm author responsibility")
# F26. FIGURE GEOMETRY (round-7 C033). Cardiovascular Diabetology prints figures at a maximum of
#      170 mm wide and 225 mm tall INCLUDING the legend. Every main and supplementary figure shipped
#      at 183 mm wide and up to 262 mm tall for six rounds because no checker asserted the house
#      rule - the journal would have scaled them down, dropping 5 pt annotations to under 4 pt.
#      Measured on the SHIPPED PDF, which is the file the typesetter uses.
MAX_W_MM, MAX_H_MM = 170.0, 225.0
_PDF_PATHS = [p for p in ALL if p.lower().endswith(".pdf")]

# F33. EVERY LITERAL A FIGURE DRAWS MUST BE VISIBLE ON THE PAGE.
#      Figure 3 drew "attenuates -0.31->-0.16" and the page showed "attenuates -0": the label ran
#      past the panel clip and lost three characters mid-number. A content-stream check sees the
#      full string and passes, which is why every figure gate here passed for three rounds. Only a
#      clip-aware reader catches it, so this gate compares the two.
try:
    import fitz as _fitz33
except Exception:
    fail("GATE F [clipped text] PyMuPDF unavailable; cannot check figures for clipped labels")
    _fitz33 = None
if _fitz33 is not None:
    _LIT33 = re.compile(rb"\((?:[^()\\]|\\.)*\)", re.S)
    for _fp in sorted(_PDF_PATHS):
        try:
            _doc = _fitz33.open(_fp)
        except Exception as _e:
            fail(f"GATE F [clipped text] cannot open {os.path.basename(_fp)}: {_e}")
            continue
        _vis = "\n".join(_pg.get_text() for _pg in _doc)
        # liveness: a reader that recovers nothing would pass every comparison below
        if len(_vis.strip()) < 20:
            fail(f"GATE F [clipped text] {os.path.basename(_fp)}: the page reader recovered "
                 f"{len(_vis.strip())} characters — treat as UNCHECKED, not clean")
            _doc.close()
            continue
        _raw = b""
        for _x in range(1, _doc.xref_length()):
            try:
                _s = _doc.xref_stream(_x)
            except Exception:
                continue
            if _s and (b"Tj" in _s or b"TJ" in _s):
                _raw += _s
        for _m in _LIT33.finditer(_raw):
            # Resolve PDF escapes on BYTES, then decode cp1252 (WinAnsi) -- non-ASCII glyphs are
            # written as OCTAL escapes (\327 multiplication sign, \226 en dash, \267 middle dot),
            # and comparing the raw literal makes every label containing one look truncated at it.
            _b = _m.group(0)[1:-1]
            _b = re.sub(rb"\\([0-7]{1,3})", lambda _o: bytes([int(_o.group(1), 8) & 0xFF]), _b)
            _b = _b.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
            _clean = _b.decode("cp1252", errors="replace")
            # only alphanumeric-bearing strings of real length: font names and operators are noise
            if len(_clean) < 6 or not re.search(r"[A-Za-z]", _clean) or not re.search(r"\d", _clean):
                continue
            if _clean in _vis:
                continue
            _keep = ""
            for _i in range(len(_clean), 0, -1):
                if _clean[:_i] in _vis:
                    _keep = _clean[:_i]
                    break
            if _keep and len(_keep) < len(_clean):
                fail(f"GATE F [clipped text] {os.path.basename(_fp)} draws {_clean!r} but the page "
                     f"shows only {_keep!r} — {len(_clean) - len(_keep)} character(s) clipped")
        _doc.close()

# F33b. EVERY GLYPH A FIGURE DRAWS MUST EXIST IN ITS FONT AND LIE ON THE PAGE (round 7b).
#      F33 above reads only (...) literals that contain a digit, so it never saw text written in
#      Identity-H hex (arrows, U+2212, superscripts) or digit-free labels. Two defects shipped past it:
#      (1) Figures 1 and 4 printed every P exponent as a missing-glyph box in the PDF, because the
#      superscript minus U+207B is not in Arial -- the PNG twin fell back to another font and looked
#      right; (2) Supplementary Figures S5 and S6 drew tick and title characters beyond the page edge.
#      Subset glyph ids do not reveal a .notdef substitution (cairo renumbers it), so each character is
#      checked against the INSTALLED font file the PDF names. Symbol-font spans (plotmath Greek) use the
#      font's private encoding and are counted but not checked; the raster check covers them.
if _fitz33 is not None:
    _FDIR33 = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    _FMAP33 = {"ArialMT": "arial.ttf", "Arial-BoldMT": "arialbd.ttf", "Arial-ItalicMT": "ariali.ttf",
               "Arial-BoldItalicMT": "arialbi.ttf"}
    _FCACHE33 = {}
    _n_files33 = 0
    for _fp in sorted(_PDF_PATHS):
        _doc = _fitz33.open(_fp)
        _pg = _doc[0]
        _W, _H = _pg.rect.width, _pg.rect.height
        _n33, _miss33, _off33, _sym33, _unmapped33 = 0, set(), [], 0, set()
        for _sp in _pg.get_texttrace():
            if _sp.get("type") == 3:                      # invisible text
                continue
            _base = re.sub(r"^[A-Z]{6}\+", "", _sp["font"])
            for _u, _gid, _o, _bb in _sp["chars"]:
                _n33 += 1
                _c = chr(_u) if _u > 0 else ""
                if _c.strip():
                    if _base.startswith("Symbol"):
                        _sym33 += 1
                    elif _base not in _FMAP33:
                        _unmapped33.add(_base)
                    else:
                        if _base not in _FCACHE33:
                            _ff = os.path.join(_FDIR33, _FMAP33[_base])
                            _FCACHE33[_base] = _fitz33.Font(fontfile=_ff) if os.path.exists(_ff) else None
                        if _FCACHE33[_base] is None:
                            _unmapped33.add(_base)
                        elif not _FCACHE33[_base].has_glyph(_u):
                            _miss33.add(f"{_c} (U+{_u:04X}, {_base})")
                _x0, _y0, _x1, _y1 = _bb
                if _x1 > _x0 and (_x0 < -0.5 or _y0 < -0.5 or _x1 > _W + 0.5 or _y1 > _H + 0.5):
                    _off33.append(_c)
        _doc.close()
        _nm = os.path.basename(_fp)
        if _n33 < 20:                                     # liveness: a blind trace passes everything
            fail(f"GATE F [glyph coverage] {_nm}: the text trace recovered {_n33} glyphs -- UNCHECKED, not clean")
            continue
        _n_files33 += 1
        if _unmapped33:
            fail(f"GATE F [glyph coverage] {_nm}: no reference font file for {sorted(_unmapped33)} -- "
                 f"those glyphs are UNCHECKED; map the font or change the figure font")
        if _miss33:
            fail(f"GATE F [glyph coverage] {_nm} draws {len(_miss33)} character(s) its font does not "
                 f"contain, printed as a missing-glyph box: {sorted(_miss33)[:4]}")
        if _off33:
            fail(f"GATE F [off-page text] {_nm} draws {len(_off33)} character(s) beyond the page edge: "
                 f"{''.join(_off33)[:40]!r}")
    if _n_files33 != len(_PDF_PATHS) or _n_files33 < 12:
        fail(f"GATE F [glyph coverage] checked {_n_files33} of {len(_PDF_PATHS)} figure PDFs (expected >= 12)")

# F34. THE FRAGILITY ANALYSIS MUST COVER THE GRAPH ITS CAPTION CLAIMS, and the prose minimum must be
#      that file's minimum. S20 said "every edge in the staging graph" over 34 of 54, and "smallest
#      margin anywhere is 1.92x" when the true minimum over all 54 is 1.06x -- the 20 excluded edges
#      were the continuous-to-continuous pairs most likely to be fragile.
_marg_csv = os.path.join(BASE, "results", "steiger_margin.csv")
_edge_csv = os.path.join(BASE, "figures", "data", "fig1_edges.csv")
if not (os.path.exists(_marg_csv) and os.path.exists(_edge_csv)):
    fail("GATE F [margin scope] steiger_margin.csv or fig1_edges.csv missing")
else:
    import csv as _csv34
    with open(_marg_csv, encoding="utf-8") as _fh:
        _mrows = list(_csv34.DictReader(_fh))
    with open(_edge_csv, encoding="utf-8") as _fh:
        _erows = list(_csv34.DictReader(_fh))
    _mk = {(r["exposure"], r["outcome"]) for r in _mrows}
    _ek = {(r["exp"], r["out"]) for r in _erows}
    if _mk != _ek:
        fail(f"GATE F [margin scope] the margin table covers {len(_mk)} of the staging graph's "
             f"{len(_ek)} edges; missing {sorted(_ek - _mk)[:6]}")
    _mmin = min(float(r["margin"]) for r in _mrows)
    _mstr = f"{_mmin:.2f}"
    for _k in ("01_manuscript/METHODS.md", "02_cover_declarations/STROBE_MR_CHECKLIST.md"):
        _txt = _TXT.get(_k, "")
        for _m in re.finditer(r"smallest (?:margin[^.]{0,40}|value[^.]{0,20})(?:is|being)\s*"
                              r"([0-9.]+)\u00d7", _txt):
            if _m.group(1) != _mstr:
                fail(f"GATE F [margin scope] {_k} states a smallest margin of {_m.group(1)}\u00d7; "
                     f"steiger_margin.csv gives {_mstr}\u00d7")

try:
    import fitz as _fitz
    _geom_checked = 0
    for _p in _PDF_PATHS:
        _d = _fitz.open(_p)
        _r = _d[0].rect
        _w, _h = _r.width / 72 * 25.4, _r.height / 72 * 25.4
        _d.close()
        _geom_checked += 1
        if os.path.basename(_p).startswith("GraphicalAbstract"):
            continue                      # the graphical abstract has its own 920 x 300 px rule (F22)
        if _w > MAX_W_MM + 0.5 or _h > MAX_H_MM + 0.5:
            fail(f"GATE F [figure geometry] {rel(_p)} is {_w:.1f} x {_h:.1f} mm, outside the "
                 f"journal's {MAX_W_MM:.0f} x {MAX_H_MM:.0f} mm envelope")
    if _geom_checked != len(_PDF_PATHS):
        fail(f"GATE F [figure geometry] measured {_geom_checked} of {len(_PDF_PATHS)} figure PDFs")

    # F27. NO OVERLAPPING TEXT ON A FIGURE PAGE (round-7 C029). Figure 3 shipped with panel a's
    #      x-axis title printed over panel b's, and a legend key struck through by another legend,
    #      in BOTH the raster and the vector copy - invisible to every text-layer check, because the
    #      characters were all present. Overlap is a geometric property, so measure it.
    for _p in _PDF_PATHS:
        _d = _fitz.open(_p)
        _d0 = _d[0]
        # A word-level bbox is tight; a SPAN bbox can cover a whole column of stacked tick labels and
        # produce false positives, so this works on words. Single characters and math operators are
        # exempt: a plotmath expression such as beta[EAS] == 0.436 %*% beta[EUR] typesets its
        # subscript and operators deliberately tight, and flagging those would make the gate cry wolf.
        _OPS = {"=", "×", "+", "−", "-", "(", ")", ",", "·"}
        _words = [(_fitz.Rect(_w[:4]), _w[4].strip()) for _w in _d0.get_text("words") if _w[4].strip()]
        _bad = []
        for _i in range(len(_words)):
            _r1, _t1 = _words[_i]
            if len(_t1) < 2 or _t1 in _OPS:
                continue
            for _j in range(_i + 1, len(_words)):
                _r2, _t2 = _words[_j]
                if len(_t2) < 2 or _t2 in _OPS or _t1 == _t2:
                    continue
                _inter = _r1 & _r2
                if _inter.is_empty:
                    continue
                if _inter.get_area() > 0.30 * min(_r1.get_area(), _r2.get_area()):
                    _bad.append(f"{_t1[:28]!r} over {_t2[:28]!r}")
        _d.close()
        if _bad:
            fail(f"GATE F [overlapping text] {rel(_p)}: {len(_bad)} overprinted word pair(s), "
                 f"first: {_bad[0]}")

    # F27b. CHARACTER-LEVEL OVERPRINT (round 10). F27 compares WORD boxes, and when two tick labels of
    #       adjacent facets touch, the PDF fuses them into ONE word ("0.040.0" in the v4.5 SupplFig5), so
    #       F27 could not see the collision it exists for. Every horizontal text line is now walked
    #       character by character: a character that starts more than 1 pt inside the previous one, on
    #       the same baseline, is an overprint. Rotated text is exempt; kerning never reaches 1 pt.
    #       Calibrated on the 12 shipped figure PDFs (0 hits) and on the v4.5 SupplFig5 (1 hit, 3.33 pt).
    # F27c (round 10, final audit m-20): the same-line walk cannot see one LABEL printed over another on a
    #       different text line (Figure 3 carried '0.27' into 'Egger' through every round). The cross-line
    #       pass compares ink boxes (baseline to cap height) of characters on different lines. Both scans live
    #       in scripts/overprint.py, which verify_rebuttal_r10.py imports too, so the gate and the letter's
    #       check are one implementation.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import overprint as _ovp
    for _p in _PDF_PATHS:
        _same, _cross = _ovp.scan(_p)
        if _same:
            fail(f"GATE F [overprinted characters] {rel(_p)}: {len(_same)} pair(s), first: {_same[0]}")
        if _cross:
            fail(f"GATE F [label over label] {rel(_p)}: {len(_cross)} character pair(s), first: {_cross[0]}")
    # F27d (2026-09-25, author-requested typography rule): no figure text below 6 pt. v4.5 shipped Figure 4's
    #       annotations at 5.2-5.7 pt and no check asserted a floor. Plotmath exponents and subscripts are
    #       exempt (overprint.below_floor); its self-test uses the v4.5 Figure 4 as the positive control.
    for _p in _PDF_PATHS:
        _d = _fitz.open(_p)
        _small, _ = _ovp.below_floor(_d[0])
        _d.close()
        if _small:
            fail(f"GATE F [text below 6 pt] {rel(_p)}: {len(_small)} run(s), first: {_small[0]}")
    # F27e (2026-09-25, final check): the rest of the typography rule - ticks and legend text 8 pt - cannot be
    #       read off a PDF (a tick label is not marked as one), so it is asserted where it is set: the shared
    #       theme's defaults, and every size override of axis or legend text in the figure scripts. The one
    #       documented exception is Figure 1c's 6.4-pt ledger rows.
    _setup = rd(os.path.join(BASE, "figures", "fig_setup.R"))
    _pub = _setup[_setup.index("theme_ckm_pub <- function"):_setup.index("theme_ckm <- theme_ckm_pub")]
    for _el in ("axis.text", "legend.text", "legend.title"):
        _m = re.search(r"\b" + re.escape(_el) + r"\s*=\s*element_text\(size\s*=\s*([^,)]+)", _pub)
        if not _m or _m.group(1).strip() != "8":
            fail(f"GATE F [typography rule] fig_setup.R theme_ckm_pub sets {_el} to "
                 f"{_m.group(1).strip() if _m else 'nothing'}, not 8 pt")
    _ALLOWED = {"8", "FS-2", "FS - 2"}
    _EXCEPT = {("fig1.R", "axis.text.y", "6.4")}
    _n_over = 0
    for _rs in sorted(glob.glob(os.path.join(BASE, "figures", "fig*.R")) + glob.glob(os.path.join(BASE, "figures", "suppfig*.R"))):
        if os.path.basename(_rs) == "fig_setup.R":
            continue
        _code = "\n".join(l.split("#")[0] for l in rd(_rs).splitlines())   # comments do not set sizes
        for _m in re.finditer(r"\b(axis\.text(?:\.[xy](?:\.\w+)?)?|legend\.text|legend\.title)\s*=\s*"
                              r"element_text\(([^()]*(?:\([^()]*\)[^()]*)*)\)", _code):
            _sz = re.search(r"\bsize\s*=\s*([^,]+?)\s*(?:,|$)", _m.group(2))
            if not _sz:
                continue
            _n_over += 1
            _v = _sz.group(1).strip()
            if _v not in _ALLOWED and (os.path.basename(_rs), _m.group(1), _v) not in _EXCEPT:
                fail(f"GATE F [typography rule] {os.path.basename(_rs)} sets {_m.group(1)} to {_v} pt "
                     f"(the rule is 8 pt; the only exception is Figure 1c's 6.4-pt ledger rows)")
    if _n_over == 0:
        fail("GATE F [typography rule] found no size override in any figure script - the scan is blind")
    # F27f (2026-09-25, the author's annotation rule): every in-panel text layer is ANNOT = 7 pt. Asserted twice, from
    #       the SOURCE (scripts/figsrc.py parses every text layer and its size=; a layer that is not ANNOT must be a
    #       documented exception) and from the RENDERS (every text size on a figure page is on the house scale 7 / 8 /
    #       10 / 12 pt, bar exponents and subscripts, which F27d governs; Figure 1c's 6.4-pt ledger rows; S1's asterisks).
    #       Positive controls: the pre-rule scripts give 64 source violations; the pre-rule Figure 4 prints 6-pt notes.
    import figsrc as _fs
    _layers = [_r for _rs in sorted(glob.glob(os.path.join(BASE, "figures", "fig*.R"))
                                    + glob.glob(os.path.join(BASE, "figures", "suppfig*.R")))
               if os.path.basename(_rs) != "fig_setup.R" for _r in _fs.text_layers(_rs)]
    if len(_layers) < 40:
        fail(f"GATE F [annotation rule] the parser found only {len(_layers)} text layers in the figure scripts - blind")
    for _r in _fs.violations(_layers):
        fail(f"GATE F [annotation rule] {_r['script']}:{_r['line']} {_r['call']} has size={_r['size']}, not ANNOT "
             f"({_r['label'][:50]})")
    _SCALE = (7.0, 8.0, 10.0, 12.0)
    for _p in _PDF_PATHS:
        _nm = os.path.basename(_p)
        if _nm.startswith("GraphicalAbstract"):
            continue
        _d = _fitz.open(_p)
        _off = []
        for _b in _d[0].get_text("dict")["blocks"]:
            for _ln in _b.get("lines", []):
                for _s in _ln["spans"]:
                    _t, _z = _s["text"].strip(), _s["size"]
                    if not _t or _z < 5.95 or any(abs(_z - _k) < 0.06 for _k in _SCALE):
                        continue
                    if _nm.startswith("Figure1") and abs(_z - 6.4) < 0.06:
                        continue
                    if _nm.startswith("SupplFig1") and set(_t) == {"*"}:
                        continue
                    _off.append(f"{_t[:24]!r} {_z:.2f} pt")
        _d.close()
        if _off:
            fail(f"GATE F [annotation rule] {rel(_p)}: {len(_off)} text run(s) off the 7/8/10/12-pt scale, first: {_off[0]}")
except ImportError:
    fail("GATE F [figure geometry] PyMuPDF is not installed - the geometry and overlap gates "
         "cannot run")

# F28. THE MANUSCRIPT CARRIES ITS OWN AUTHOR LIST (round-7 C002). The title page had the four
#      authors all along; the manuscript, which is the file the editorial office reads first, had a
#      bracketed placeholder. Assert the two agree, from the artifact, not from the builder.
_man_txt = _TXT.get("01_manuscript/CKM_Paper4_manuscript.docx", "")
_tp_txt = _TXT.get("02_cover_declarations/TITLE_PAGE.docx", "")
if _man_txt and _tp_txt:
    _fm = rd(os.path.join(FIG, "FRONT_MATTER.md"))
    _ma = re.search(r"##\s*Authors\s*\n(.+?)\n\s*\n", _fm, flags=re.S)
    if not _ma:
        fail("GATE F [author list] FRONT_MATTER.md has no Authors block to check against")
    else:
        # strip the ^1,2^ affiliation markers BEFORE splitting, or the commas INSIDE them split a
        # name in half ("Son Tung Nguyen^1" / "2^") and the gate compares nonsense.
        _names = [x.strip() for x in re.sub(r"\^[^^]*\^", "", _ma.group(1)).split(",") if x.strip()]
        for _n in [x for x in _names if x]:
            if _n not in _man_txt:
                fail(f"GATE F [author list] '{_n}' is on the title page but not in the manuscript")
            if _n not in _tp_txt:
                fail(f"GATE F [author list] '{_n}' is in FRONT_MATTER but not on the title page")

# F29. THE AI-USE DISCLOSURE NAMES EVERY TOOL (round-7 C001, PI decision Q1 2026-09-16). A
#      disclosure that names one tool while another contributed text is a research-integrity
#      defect, so the tools the authors declared are asserted by name.
_AI_TOOLS = ["Anthropic Claude", "OpenAI ChatGPT"]
_meth_ai = _TXT.get("01_manuscript/METHODS.md", "")
for _tool in _AI_TOOLS:
    if _tool not in _meth_ai:
        fail(f"GATE F [AI disclosure] the Methods disclosure does not name {_tool}")

if NOTES:
    print("\nLength notes (author decision, not gate failures):")
    for n_ in NOTES:
        print("  !", n_)

if FAILS:
    print(f"\n===== GATE FAILED — {len(FAILS)} problem(s) =====")
    for f_ in FAILS:
        print("  x", f_)
    sys.exit(1)
print(f"\n===== GATE PASSED — Gates A, B, C, D, E, F clean over all {len(ALL)} files "
      f"({len(_PDFS)} of them figure PDFs opened by Gate F) =====")
