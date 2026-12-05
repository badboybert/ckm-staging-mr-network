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

# F43. EVERY FILE OF THE PACKAGE OPENS WITH ITS READER (v4.8 A1e; carried over from the sealed round-11 check X5).
#      2026-10-21. A stray Office lock file ('~$x.docx'), a truncated workbook or a corrupt PDF used to RAISE inside
#      the first gate that touched it, ending the run with a traceback that names no check. It is now a named failure,
#      and it runs FIRST: every later gate reads these files, so an unreadable file ends the run here, by name.
#      Readers: text files strictly as UTF-8; .docx python-docx + its zip; .xlsx openpyxl; .pdf PyMuPDF (at least one page);
#      .zip every member's CRC; .png Pillow; .lock as JSON. An extension with no reader here is itself a failure (a file
#      type nobody can open is not "clean").
def _f43_open(p):
    e = os.path.splitext(p)[1].lower()
    if os.path.basename(p).startswith("~$"):
        raise ValueError("an Office lock file (~$...) is in the package")
    if e in (".md", ".txt", ".csv", ".tsv"):
        with open(p, encoding="utf-8") as fh:
            fh.read()
    elif e in (".json", ".lock"):
        with open(p, encoding="utf-8") as fh:
            json.load(fh)
    elif e == ".docx":
        import zipfile
        from docx import Document as _D43
        _D43(p)
        with zipfile.ZipFile(p) as z:
            if z.testzip() is not None:
                raise ValueError("a zip member of the .docx fails its CRC")
    elif e == ".xlsx":
        import openpyxl as _ox43
        _wb43 = _ox43.load_workbook(p, read_only=True, data_only=True)
        if not _wb43.sheetnames:
            raise ValueError("a workbook with no sheets")
        _wb43.close()
    elif e == ".pdf":
        import fitz as _fz43
        _d43 = _fz43.open(p)
        try:
            if _d43.page_count < 1:
                raise ValueError("a PDF with no pages")
            _d43[0].get_text()
        finally:
            _d43.close()
    elif e == ".zip":
        import zipfile
        with zipfile.ZipFile(p) as z:
            if z.testzip() is not None:
                raise ValueError("a zip member fails its CRC")
            if not z.namelist():
                raise ValueError("an empty zip")
    elif e == ".png":
        from PIL import Image as _I43
        with _I43.open(p) as im:
            im.verify()
    else:
        raise ValueError(f"no reader is defined for the extension {e!r}")

_f43_bad = []
for _p43 in ALL:
    try:
        _f43_open(_p43)
    except Exception as _e43:                                                  # noqa: BLE001 - named, never silent
        _f43_bad.append(f"{os.path.relpath(_p43, PKG).replace(chr(92), '/')}: {type(_e43).__name__}: {str(_e43)[:90]}")
if _f43_bad:
    print(f"\n===== GATE FAILED - {len(_f43_bad)} problem(s) =====")
    for _m43 in _f43_bad:
        print(f"  x GATE F [F43 file does not open] {_m43}")
    print("  (the run stops here: every later gate reads these files)")
    sys.exit(1)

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
# 2026-10-21 (v4.8 A3.0f, V2 major 1): the origin is found with the BUILDER'S folder list and resolver (lib_package.source_search_dirs,
# resolve_source_files). This loop used to look in results/, figures/suppfig_data and figures/data only and took the first hit, so the first
# renderer to name a results/v48 output built a package that this gate refused (rung VB1), and a name in two folders was compared with
# whichever came first. _SD_BASE is the build tree the origins are read from (BASE; a mutation rung points it at a mirror).
import lib_package as _lp1b
_SD_BASE = BASE
sd_dir = os.path.join(PKG, "05_source_data")
for f in os.listdir(sd_dir):
    if f == "SOURCE_DATA_MANIFEST.md":
        continue
    _res1b, _un1b, _ref1b = _lp1b.resolve_source_files([f], _lp1b.source_search_dirs(_SD_BASE), _SD_BASE)
    if _ref1b:
        fail(f"GATE B [source-data origin refused] 05_source_data/{f}: {_ref1b[0]}")
    elif _un1b:
        fail(f"GATE B [source-data file has no origin in the analysis tree] {f}")
    elif md5(os.path.join(sd_dir, f)) != md5(os.path.join(_SD_BASE, *_res1b[f].split("/"))):
        fail(f"GATE B [source-data copy differs] 05_source_data/{f} (origin {_res1b[f]})")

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
    # B2c (2026-10-25, v4.8 A5.1; the V10 residue of A4f). B2 above asks only whether the title occurs SOMEWHERE in each carrier. The manuscript .docx also prints the title inside
    # reference 56 (the deposit record), so a drifted title line still passed. Here the title must be the FIRST non-empty paragraph of the manuscript .docx, and the title paragraph of
    # TITLE_PAGE.docx (the first non-empty paragraph that is not a heading: the page opens on the heading 'Title page'), and it must be the core-property title of the four .docx that
    # carry it and the subject of the workbook. Whitespace is collapsed on both sides. A carrier that cannot be read is a failure, never a pass.
    from docx import Document as _Doc

    def _first_para(_p, _body_only=False):
        _d = _Doc(_p)
        for _para in _d.paragraphs:
            if _para.text.strip() and not (_body_only and _para.style.name.lower().startswith("heading")):
                return " ".join(_para.text.split())
        return None

    for _sub, _f, _body in (("01_manuscript", "CKM_Paper4_manuscript.docx", False), ("02_cover_declarations", "TITLE_PAGE.docx", True)):
        _fp = _first_para(os.path.join(PKG, _sub, _f), _body)
        if _fp is None:
            fail(f"GATE B [title paragraph unreadable] {_sub}/{_f} has no non-empty paragraph")
        elif _fp != TITLE:
            fail(f"GATE B [title paragraph differs] {_sub}/{_f}: the title paragraph is {_fp[:90]!r}, not the front-matter title")
    for _sub, _f in (("01_manuscript", "CKM_Paper4_manuscript.docx"), ("02_cover_declarations", "COVER_LETTER.docx"),
                     ("02_cover_declarations", "DECLARATIONS.docx"), ("02_cover_declarations", "TITLE_PAGE.docx")):
        _ct = " ".join(str(_Doc(os.path.join(PKG, _sub, _f)).core_properties.title or "").split())
        if _ct != TITLE:
            fail(f"GATE B [core title differs] {_sub}/{_f}: core-property title is {_ct[:90]!r}, not the front-matter title")
    import openpyxl as _oxb
    _wbb = _oxb.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True)
    _subj = " ".join(str(_wbb.properties.subject or "").split())
    _wbb.close()
    if _subj != TITLE:
        fail(f"GATE B [workbook subject differs] Supplementary_Tables.xlsx subject is {_subj[:90]!r}, not the front-matter title")

# B2d (2026-10-25, v4.8 A5.1r, B12; the A5.1 verifier's residue): NO TRACKED CHANGE IN ANY SHIPPED .docx. B2c reads paragraph text, and python-docx's paragraph.text omits the runs inside a tracked
# insertion (<w:ins>) while Word DISPLAYS them: a title line edited with Track Changes on passed B2c while Word showed a different title (the verifier built the mutant by raw-XML edit). Here every .docx of
# folders 01-05 is opened as a zip and every word/*.xml part is scanned for <w:ins> and <w:del> elements (not <w:instrText> or <w:delText>: the pattern needs a word boundary); one is a failure. Blind-reader
# guards: all six shipped .docx must be found, and each must hold word/document.xml.
import zipfile as _zfb2d, glob as _globb2d
_b2d = sorted(_globb2d.glob(os.path.join(PKG, "0[1-5]_*", "**", "*.docx"), recursive=True))
if len(_b2d) < 6:
    fail(f"GATE B [tracked changes] UNCHECKED: only {len(_b2d)} .docx found in folders 01-05 (expected 6), so the scan may be blind")
for _pd in _b2d:
    _rel = os.path.relpath(_pd, PKG).replace("\\", "/")
    try:
        with _zfb2d.ZipFile(_pd) as _zb:
            _parts = [m_ for m_ in _zb.namelist() if m_.startswith("word/") and m_.endswith(".xml")]
            if "word/document.xml" not in _parts:
                fail(f"GATE B [tracked changes] UNCHECKED: {_rel} has no word/document.xml")
            for _m in _parts:
                _x = _zb.read(_m).decode("utf-8", "replace")
                _ni, _nd = len(re.findall(r"<w:ins\b", _x)), len(re.findall(r"<w:del\b", _x))
                if _ni or _nd:
                    fail(f"GATE B [tracked changes] {_rel}: {_m} holds {_ni} w:ins and {_nd} w:del element(s); a shipped .docx must hold no tracked change (Word would display text the title and text checks do not read)")
    except (OSError, _zfb2d.BadZipFile) as _eb:
        fail(f"GATE B [tracked changes] UNCHECKED: {_rel} cannot be opened as a zip ({_eb})")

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
    (r"\| Abstract \| ([\d,]+) words full / ([\d,]+) words cap variant \(whitespace count, standalone operators excluded\) \|",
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
# 2026-10-23 (v4.8 A3.4): this loop read 'label permutation (*P* = ' and, since the Figure 1 legend was rewritten (v4.8 A3.1), matched NOTHING - it passed over a legend it never
# opened (the A3.3 verifier's finding). It now reads the two current wordings, each through the non-breaking spaces the legends carry, and FAILS when a pattern finds no match:
#   Figure 1 legend (FIGURE_LEGENDS.md): 'Label-permutation *P* = 1.0 x 10^-3, 2.5 x 10^-4 and 1.5 x 10^-3' - the FIRST value is the primary mapping's exact European P, the canon;
#   Supplementary Figure S10a (the SI .md): 'only in Europeans (0.926, *P* = 1.0 x 10^-3' - the same statistic, moved from the old Figure 4a.
_NBS = "[ \u00a0]"
_si_md_c = rd(os.path.join(PKG, "04_supplementary", "SUPPLEMENTARY_INFORMATION.md"))
_PNUM = r"(\d[\d.]*(?:" + _NBS + "\u00d7" + _NBS + r"10[\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207b]+)?)"
for _src_name, _src_txt, _pat in (
        ("FIGURE_LEGENDS (Figure 1)", _legends, r"Label-permutation \*P\*" + _NBS + "=" + _NBS + _PNUM),
        ("Supplementary Figure S10a", _si_md_c, r"only in Europeans \(0\.926, \*P\*" + _NBS + "=" + _NBS + _PNUM)):
    _hits = list(re.finditer(_pat, _src_txt))
    if not _hits:
        fail(f"GATE C [legend/panel disagree] {_src_name}: no 'label-permutation P' value was found by the legend-vs-canon check (a check that matches nothing is not a pass)")
    for _m in _hits[:1]:
        try:
            _v = _as_float(_m.group(1))
        except (ValueError, AttributeError):
            fail(f"GATE C [legend/panel disagree] {_src_name}: the quoted label-permutation P {_m.group(1)!r} cannot be read")
            continue
        if abs(_v - _round_sig(_canon_p, _sig_digits(_m.group(1)))) > 1e-12:
            fail(f"GATE C [legend/panel disagree] {_src_name} quotes label-permutation P = {_m.group(1)} "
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
    # 2026-10-22 (v4.8 A3.3): the prose sources carry U+00A0 inside "P = ..." and "x 10^-n" (and, since A3.3, so does Supplementary Methods) so Word cannot
    # split them across lines; the patterns above are written with ordinary spaces, so an NBSP-spelled retired value was invisible to this gate. Read the two as one.
    t = t.replace(" ", " ")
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
                "FIGURE_LEGENDS.md", "TABLES.md"])        # A3.7: Table 1 is main text; it is where the East Asian multivariable table (S23) and S13b are cited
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
        _cids = re.findall(r"S\d+[a-z]?", m.group(1))
        seen |= set(_cids)
        if kind.startswith("Fig"):
            # A3.1f (2026-10-22): a panel callout calls its figure ("Supplementary Figure S9b" calls S9). Tables keep the letter: S4b is a sheet of its own.
            seen |= {re.match(r"S\d+", _i).group(0) for _i in _cids}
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
# 2026-10-21 (v4.8 A3.0): the figures print negatives with a true minus (U+2212). The retired values above are written with
# the ASCII hyphen-minus ("4.5e-04"), so the text is read through the one mapping (lib_package.minus_to_hyphen) or this
# absence check goes blind on exactly the labels the typography change touched. Proved by tools/mutate_a30.py group M.
from lib_package import minus_to_hyphen as _m2h
try:
    import pypdf
    _pdfs = sorted(glob.glob(os.path.join(PKG, "03_main_figures", "*.pdf")) +
                   glob.glob(os.path.join(PKG, "04_supplementary", "*.pdf")))
    if not _pdfs:
        fail("GATE E [figure text layer] no figure PDFs found to scan")
    for _p in _pdfs:
        _txt = _m2h(pypdf.PdfReader(_p).pages[0].extract_text() or "")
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
from pdftext import pdf_text, PdfTextError

# 2026-10-21 (v4.8 A3.0): every check below that reads a signed number from a figure compares it with a value written by
# Python's f-string (F13 slope, F22 direct effect), i.e. with the ASCII hyphen-minus, while the panels now draw U+2212.
# One mapping here (character count unchanged, so F42's band and agreement ratio are unaffected) keeps all of them, and
# every absence pattern over _SURF, reading the text as the gates have always written their patterns.
# 2026-10-21 (v4.8 A3.0g, VF rung d1): a figure whose text layer the shared reader cannot recover (a rasterised page) raised PdfTextError here
# and stopped the whole gate with a traceback and no id. Now it is a named failure, F48, per figure (the file opens, so F43 is silent; F48 is
# the next free id after F47); the figure is left out of _PDFS, so every check that reads figure text skips it, the scope checks (F42, F47,
# 'only N figure PDFs opened') add their own lines, and every other gate still runs and reports.
_PDFS = {}
_PDF_UNREADABLE = {}
for _p48 in ALL:
    if not _p48.lower().endswith(".pdf"):
        continue
    try:
        _PDFS[rel(_p48)] = _m2h(pdf_text(_p48))
    except PdfTextError as _e48:
        _PDF_UNREADABLE[rel(_p48)] = str(_e48)
        # 2026-10-21 (v4.8 A3.1, A3.0g residue): the reader's own message opens with the figure's absolute path in quotes, so a 140-character cut kept the
        # path and dropped the explanation (or, in a deep folder, cut the path itself). The path is named once, by rel(), and the reader's quoted path is
        # replaced before the cut, so the truncated part is the reader's explanation.
        _why48 = re.sub(r"'[^']*\.pdf'", "this file", str(_e48))[:140]
        fail(f"GATE F [F48 figure PDF text unreadable] {rel(_p48)}: the shared reader recovered no usable text layer "
             f"({_why48}); every check of this figure's text is UNCHECKED")
# 2026-10-21 (v4.8 A3.1): the floor was a typed 12 (the figure PDFs of v4.8 A3.0). Supplementary Figures S8 and S9 make 14, and with a floor of 12 one unreadable figure
# (13 opened) passed this scope check. The floor is now DERIVED: every main figure, every supplementary figure and the graphical abstract (the other scope checks that
# said "12" use the same number).
_N_FIGPDF = F["main_figures"] + F["supp_figures"] + 1
if len(_PDFS) < _N_FIGPDF:
    fail(f"GATE F [scope] only {len(_PDFS)} figure PDFs opened; expected at least {_N_FIGPDF}")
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
#     2026-10-25 (v4.8 A5.1, author default 5): since decision D6 the row states a CALIBRATION claim (most of the excess stage concordance was reproduced by networks
#     preserving each trait's connections), not a staging finding. It still may never sit in the top tier, for a different reason: the claim is post hoc and its limits
#     are specific (the k = 3 floor of the degree-preserving null, the ten specifications, the named coverage gaps), so the row must state them.
_tab1 = _TXT.get("01_manuscript/TABLES.md", "")
_tab1_docx = _TXT.get("01_manuscript/CKM_Paper4_manuscript.docx", "")
if not _tab1:
    fail("GATE F [evidence tiers] 01_manuscript/TABLES.md is missing from the package")
else:
    _rows = [ln for ln in _tab1.split("\n") if ln.startswith("| **")]
    # 2026-10-23 (v4.8 A3.6, decision D16): Table 1 is the graded synthesis of five to seven CLAIMS that follow the paper's argument; the v4.7 floor of eight
    # rows (a list of every result) is retired, and a ceiling of seven stops the list growing back. The other rungs of F3 are unchanged: exactly one
    # staging row, never in the top tier, carrying the degree-preserving bound. Mutants: tools/mutate_a30.py group Q.
    # 2026-10-24 (v4.8 A4f, decision D6): the row is told as a calibration finding ("most of the excess stage concordance was reproduced by networks ..."), so it is found by 'excess stage concordance'
    # (the v4.8 A3.6 wording 'AHA stage ordering' is gone from the claim cell).
    if not 5 <= len(_rows) <= 7:
        fail(f"GATE F [evidence tiers] Table 1 has {len(_rows)} graded rows; decision D16 allows five to seven")
    _staging = [ln for ln in _rows if "excess stage concordance" in ln]
    if len(_staging) != 1:
        fail(f"GATE F [evidence tiers] Table 1 has {len(_staging)} staging rows; expected exactly 1")
    else:
        if _staging[0].startswith("| **Higher confidence**"):
            fail("GATE F [evidence tiers] Table 1 puts the staging calibration claim in the top tier; it is post hoc, with the k = 3 floor and named coverage gaps, "
                 "so it ships as Supportive")
        _stg_flat = _staging[0].replace(" ", " ")
        if "degree-preserving rewiring null" not in _stg_flat:
            fail("GATE F [evidence tiers] the Table 1 staging row must state the degree-preserving rewiring null that its calibration claim rests on")
        for _lim, _tok in (("the k = 3 floor", "*k* = 3"), ("the ten specifications", "ten specifications"), ("the named coverage gaps", "No atrial fibrillation")):
            if _tok not in _stg_flat:
                fail(f"GATE F [evidence tiers] the Table 1 staging row must state the limits of the calibration claim; it does not carry {_lim}")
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

    # 2026-10-27 (v4.8 A5.2, B14a): the A5.2 Discussion has ONE limitations paragraph and a closing paragraph after it, so STROBE item 15 now says "the limitations paragraph, which precedes the closing paragraph"
    # (the word 'closing' belongs to the NEXT paragraph, not to the limitations). The pattern accepts that form with a marker count of 1, and the locative half is checked, not just the count: the
    # marked paragraph must be the second-to-last paragraph of the shipped Discussion, immediately before the closing one.
    _claim = re.search(r"Discussion, the (closing limitations paragraph|"
                       r"(?:two|three|four) closing limitations paragraphs|"
                       r"limitations paragraph, which precedes the closing paragraph)",
                       _TXT.get("02_cover_declarations/STROBE_MR_CHECKLIST.md", ""))
    if not _claim:
        fail("GATE F [describing doc] STROBE item 15 no longer says where the limitations live")
    else:
        _words = {"closing limitations paragraph": 1, "two closing limitations paragraphs": 2,
                  "three closing limitations paragraphs": 3, "four closing limitations paragraphs": 4,
                  "limitations paragraph, which precedes the closing paragraph": 1}
        _said = _words.get(_claim.group(1))
        if _said != _n:
            fail(f"GATE F [describing doc] STROBE item 15 locates the limitations in "
                 f"{_said} paragraph(s); the shipped Discussion has {_n}")
        if _claim.group(1).endswith("precedes the closing paragraph"):
            _dparas = [_q for _q in re.split(r"\n\s*\n", _dsrc) if _q.strip() and not _q.strip().startswith("#") and not (_q.strip().startswith("<!--") and _q.strip().endswith("-->"))]
            _lim_ix = [_i for _i, _q in enumerate(_dparas) if "<!-- LIMITATIONS -->" in _q]
            if _lim_ix != [len(_dparas) - 2]:
                fail(f"GATE F [describing doc] STROBE item 15 says the limitations paragraph precedes the closing paragraph; "
                     f"in figures/DISCUSSION.md the marked paragraph is paragraph {[_i + 1 for _i in _lim_ix]} of {len(_dparas)} (it must be {len(_dparas) - 1})")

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
    # 2026-10-21 (v4.8 A1d) F35b: the AUTHOR_TODO deposit item and the README sentence must follow DEPOSIT.json
    # (released or not; which package the release archives). v4.7 shipped the unreleased instructions for a
    # release that was already published, because the item was typed against a stale DEPOSIT.json.
    # Liveness: both surfaces must have been read, or the check would pass over nothing.
    for _k in ("_author_todo/AUTHOR_TODO.md", "README_SUBMISSION.md"):
        if not _TXT.get(_k):
            fail(f"GATE F [deposit status] {_k} was not read; the deposit-status rule cannot run")
    for _msg in _lp.check_deposit_status(_TXT.get("_author_todo/AUTHOR_TODO.md", ""),
                                         _TXT.get("README_SUBMISSION.md", ""), _dep):
        fail(_msg)
    # 2026-10-21 (v4.8 A1e) F35c: README_SUBMISSION's account of what the cited release holds is compared with the
    # release's own git tree, so a numbered script the release lacks cannot be described as deposited. Read-only
    # `git ls-tree`; an unreadable tree is a failure, never an empty list.
    # 2026-10-21 (v4.8 A2f) F35d: every numbered script name in scripts/ must carry a step id the readers below can parse.
    # Before this, 82k2_/82kn_/82k3_ raised AttributeError in scripts_not_in_release and the gate stopped at this line.
    for _msg in _lp.check_script_names(os.path.join(BASE, "scripts"),
                                       () if _lp.INCLUDE_TWB else _lp.TWB_ONLY_SCRIPTS):
        fail(_msg)
    # 2026-10-21 (v4.8 A2f) F35e: every analysis script of step 82 or later (and the named v4.8 scripts of earlier steps) calls
    # lib_spec, so the sha256 of its spec note is logged and a rewritten or unrecorded-amended spec stops the run.
    for _msg in _lp.check_spec_calls(os.path.join(BASE, "scripts")):
        fail(_msg)
    # 2026-10-21 (v4.8 A3.0) F35f: a step id may be shared only by the files of a registered family (lib_package.SHARED_STEP_ID_FAMILIES).
    # F35d checks that an id parses; before this nothing checked that it is unique, which is how 85-88 were taken twice (renamed by hand in A2f).
    for _msg in _lp.check_step_id_collisions(os.path.join(BASE, "scripts")):
        fail(_msg)
    try:
        _cov_missing, _cov_held = _lp.release_missing_scripts(
            os.path.join(ROOT, "repo"), _dep["version"], os.path.join(BASE, "scripts"),
            () if _lp.INCLUDE_TWB else _lp.TWB_ONLY_SCRIPTS)
    except Exception as _e:                                                   # noqa: BLE001 - reported as a gate failure
        fail(f"GATE F [deposit coverage] cannot read release {_dep['version']}'s tree: {_e}")
    else:
        for _msg in _lp.check_release_coverage(_TXT.get("README_SUBMISSION.md", ""), _dep, _cov_missing):
            fail(_msg)

# F8. Supplementary Methods must reach BOTH shipped twins, and must not be duplicated in the main
#     Methods. The move was deferred for exactly this reason: SUPPLEMENTARY_INFORMATION.md is written
#     from source while the .docx is assembled block by block, so text can land in one and not the
#     other. Counts are DERIVED from the source, never typed.
_sm_src = rd(os.path.join(FIG, "SUPPL_METHODS.md"))
_n_src = len(re.findall(r"^## Supplementary Methods ", _sm_src, flags=re.M))
if _n_src < 15:
    fail(f"GATE F [F8 suppl methods] source has only {_n_src} sections")
else:
    for _surf in ("04_supplementary/SUPPLEMENTARY_INFORMATION.md",
                  "04_supplementary/SUPPLEMENTARY_INFORMATION.docx"):
        _n = len(re.findall(r"Supplementary Methods \d+ \|", _TXT.get(_surf, "")))
        if _n != _n_src:
            fail(f"GATE F [F8 suppl methods] {_surf} carries {_n} sections; source has {_n_src} — "
                 f"the two shipped twins disagree")
    # 2026-10-21 (v4.8 A3.0f, V2's VC2): the counts above cannot see a paragraph that vanished from one twin. Every paragraph of every section,
    # as plain text and in order, must be the same in the source (as shipped), the .md and the .docx (lib_package.check_section_twins; the
    # normalisation it applies is the builder's own and is listed there).
    import lib_callouts as _LC8
    import lib_package as _lp8
    _si_md8 = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
    _si_dx8 = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.docx", "")
    if len(_si_md8) < 1000 or len(_si_dx8) < 1000:
        fail(f"GATE F [F8 suppl methods] the supplement twins were read as {len(_si_md8)} and {len(_si_dx8)} characters; paragraphs UNCHECKED")
    else:
        for _msg in _lp8.check_section_twins("GATE F [F8 suppl methods]", "Methods", _LC8.shipped_md(_sm_src), _si_md8, _si_dx8):
            fail(_msg)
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
    # A3.1f (2026-10-22): the floor was a fixed 200 characters, which a small one-panel figure (Supplementary Figure S8: 129 characters, 99 non-space) cannot reach
    # without text added only to clear it. The floor is now CALIBRATED TO THE FIGURE: the shared reader must recover at least 85% of the non-space glyphs that
    # PyMuPDF's text trace says are DRAWN on the page (a second reader on a second API path, as in F42), and the page must draw at least _MIN_DRAWN11 glyphs
    # (a figure with fewer than 50 has no tick labels, titles or annotations: an empty or rasterised copy draws none). The ceiling stays absolute.
    import fitz as _fz11
    _d11 = _fz11.open(os.path.join(PKG, *k.split("/")))
    _drawn11 = sum(1 for _pg11 in _d11 for _sp11 in _pg11.get_texttrace() if _sp11.get("type") != 3
                   for _u11, _g11, _o11, _bb11 in _sp11["chars"] if _u11 > 0 and chr(_u11).strip())
    _d11.close()
    _got11 = sum(1 for _c11 in t if not _c11.isspace())
    _MIN_DRAWN11 = 50
    if _drawn11 < _MIN_DRAWN11 or _got11 < 0.85 * _drawn11 or len(t) > 6000:
        fail(f"GATE F [F11 scope] {k} yielded {_got11} non-space characters against {_drawn11} drawn on the page (need at least {_MIN_DRAWN11} drawn, "
             f"85% of them read back, and under 6,000 characters in all, here {len(t)}); this reader is either blind or flooded, so no absence or "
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

# F13. The fitted global offset must be PRINTED where it is drawn, and it must be the number the fit produced.
#      This is a PRESENCE check on purpose: F11 above is pure absence, and an absence-only gate over
#      a PDF cannot tell a clean panel from an unreadable one.
#      2026-10-23 (v4.8 A3.4): the scatter moved from main Figure 4c to Supplementary Figure S10c and its slope is the v4.8 refit of the Biobank Japan within-cohort family
#      (results/v48/interaction_global_scale_v48.csv, 0.435; the v4.7 file said 0.436). The slope is read from the v48 file; it must reach SupplFig10.pdf and SupplFig6.pdf
#      (S6e draws the same line) and each of the S6 and S10 LEGENDS (the old check searched the whole SI text, so one legend satisfied it for both).
_gs_rows = list(csv.DictReader(open(os.path.join(RES, "v48", "interaction_global_scale_v48.csv"),
                                    encoding="utf-8")))
_slopes = {r["global_slope"] for r in _gs_rows}
if len(_slopes) != 1:
    fail(f"GATE F [global offset] interaction_global_scale_v48.csv carries {len(_slopes)} distinct slopes")
else:
    _slope_s = f"{float(_slopes.pop()):.3f}"
    _phi_s = f"{float(json.load(open(os.path.join(RES, 'v48', 'interaction_global_scale_v48.json'), encoding='utf-8'))['current']['phi']):.1f}"
    for _pk in ("04_supplementary/SupplFig10.pdf", "04_supplementary/SupplFig6.pdf"):
        _ft = _PDFS.get(_pk)
        if _ft is None:
            fail(f"GATE F [scope] {_pk} was not opened; the global-offset presence check cannot run")
        elif _slope_s not in _ft:
            fail(f"GATE F [global offset] {_pk} does not print the fitted slope {_slope_s}; the "
                 f"panel's solid line is unlabelled or the label was typed rather than derived")
    _si13 = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
    for _lg in ("S6", "S10"):
        _m13 = re.search(r"\*\*Supplementary Figure " + _lg + r" \|.*?(?=\n\n\*\*Supplementary Figure S\d+ \||\Z)", _si13, flags=re.S)
        if not _m13:
            fail(f"GATE F [global offset] the Supplementary Figure {_lg} legend was not found in the SI text; the check cannot run")
        elif _slope_s not in _m13.group(0):
            fail(f"GATE F [global offset] the Supplementary Figure {_lg} legend must report {_slope_s}, the "
                 f"same fit the scatter draws")
        # 2026-10-23 (v4.8 A3.4f): S6 and S10 frame the slope the same way ('an average the family fits poorly (dispersion 5.7)'); the dispersion is READ from the
        # v48 fit (interaction_global_scale_v48.json, 'current'.phi), so each legend must print it as the file gives it, to one decimal.
        elif f"dispersion {_phi_s}" not in _m13.group(0) or "fits poorly" not in _m13.group(0):
            fail(f"GATE F [global offset] the Supplementary Figure {_lg} legend must call the global slope an average the family fits poorly and give "
                 f"its dispersion {_phi_s} (read from interaction_global_scale_v48.json)")
        # 2026-10-23 (v4.8 A3.6): the S6 lead sentence said the sign differences were 'compatible with one global EUR-to-EAS scaling' while its own panel e and S10 say one global scaling fits the
        # family poorly: a legend that contradicts its figure. No legend may call the family compatible with a single global scaling.
        if _m13 and re.search(r"compatible with (?:one|a single|one single) global", _m13.group(0)):
            fail(f"GATE F [global offset] the Supplementary Figure {_lg} legend calls the family compatible with one global scaling; its panel and S10 say a single global scaling fits it poorly")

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
        # 2026-10-25 (v4.8 A5.1r, B12): a legend ends at the next markdown heading as well as at the next legend. The LAST supplementary legend (S10) used to run to the end of the text, which was the
        # empty-ish '## Supplementary Tables' note; with the Supplementary References installed after it (F46) the segment swallowed all ten entries and S10 'was' 537 words. The cut can only SHORTEN a
        # segment at a heading, which no legend contains, so a legend that really is over the cap is still reported (rung W: a 60-word-longer S10 legend fails, the old code fails the real package).
        _h = re.search(r"\n#{1,6} ", txt[s:e])
        if _h:
            e = s + _h.start()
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
    # 2026-10-27 (v4.8 A5.2, B14a): RE-SCOPED. The A5.2 Abstract and Discussion state the degree-preserving result through the author-decided D6 sentence, which prints no P, so they are no longer
    # targets. The P is printed on three manuscript surfaces (read from the files on this date): Results, the Figure 1 legend and Table 1 (TABLES.md). The Supplementary Information is NOT a target: it prints
    # other degree-preserving P values (0.076, a different stage mapping) that this pattern would read as the headline one. The pattern now reads the form the surfaces actually use ('degree-preserving
    # *P* = 0.27', 'degree-preserving rewiring null gave *P* = 0.27'); the old one required a parenthesis before P and matched none of them. A surface in the REQUIRED list that prints no such P FAILS, so the
    # gate cannot pass vacuously.
    _ceil_required = ("01_manuscript/RESULTS.md", "01_manuscript/FIGURE_LEGENDS.md", "01_manuscript/TABLES.md")
    for _surf in ("01_manuscript/ABSTRACT.md", "01_manuscript/RESULTS.md", "01_manuscript/DISCUSSION.md", "01_manuscript/FIGURE_LEGENDS.md",
                  "01_manuscript/TABLES.md"):
        _t = _TXT.get(_surf, "")
        _ps = re.findall(r"degree-preserving[^.]{0,120}?\*?P\*?\s*(?:=|of)\s*([\d.]+)", _t)
        if _surf in _ceil_required and not _ps:
            fail(f"GATE F [ceiling statistic] {_surf} prints no degree-preserving P; the gate has nothing to compare there (re-scope it if the surface no longer prints it)")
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
                     r"Medical Cent(?:er|re)|Medical Megabank Organi[sz]ation|Center for Bioenergetics|harmonise_data|"
                     r"Implementation of GEneralized mixed model", re.I)   # 2026-11-23 (fix1123d): SAIGE's official name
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
    # 2026-10-21 (v4.8 A3.0, D21): the supplement now ends with its own reference list (figures/SUPPL_REFERENCES.md), whose titles are
    # quoted verbatim, so the sweep stops at its heading exactly as it stops at the manuscript's. No list: no heading, nothing is cut.
    if k.startswith("04_supplementary/SUPPLEMENTARY_INFORMATION."):
        _cut = re.search(r"^(?:## )?Supplementary References\s*$", t, flags=re.M)
        if _cut:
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
#      v4.8 (A3.7, 2026-10-23): the graphical abstract is the new picture (conditional odds ratios, the CAD share, the staging bounds), installed at the author's request instead of A5.
#      F22 is lib_package.check_ga_v48, called with the manuscript BODY (Table 1, the figure legends, Results): F22a truth against the pinned CANONICAL_FACTS "v48" block (a stray or
#      one-unit-off number fails), F22a-pos each required string inside its own panel and below its heading (V8: a Europe/East Asia swap passed presence), F22b-body every printed
#      number stands in the body at the same precision, F22c the title is FRONT_MATTER's before its colon, F22d no text below 7 pt. The twin rung R6 below is unchanged.
#      A5 BLOCKER (recorded 2026-10-23, A3.7) CLOSED 2026-10-27 (v4.8 A5.2, B14a): the A5.2 Abstract states OR 1.51 and OR 1.72, so the call below passes abstract_agreement=True (check_ga_v48's F22b, built and
#      mutation-tested in group Q): the Abstract states what the picture prints. The rung of tools/mutate_a30.py group R that recorded this blocker (R.2k) flips with it (owner B14b).
_ga_pdf22 = os.path.join(PKG, "03_main_figures", "GraphicalAbstract.pdf")
if not os.path.exists(_ga_pdf22):
    fail("GATE F [graphical abstract] 03_main_figures/GraphicalAbstract.pdf is missing")
else:
    _body22 = "\n".join(_TXT.get("01_manuscript/" + _n22, "") for _n22 in _lp.GA_BODY_FILES)
    for _msg in _lp.check_ga_v48(_ga_pdf22, _TXT.get("01_manuscript/ABSTRACT.md", ""), rd(os.path.join(FIG, "FRONT_MATTER.md")), BASE,
                                 body_text=_body22, abstract_agreement=True):
        fail(_msg)
    # F22e (2026-10-27, v4.8 A5.2, B14b): the picture prints every string ga_strings.csv gives. F22a-d read NUMBERS, positions, the title and sizes; none compared a WORD string with the file the renderer
    #      reads, so a picture rendered before the file changed (a stale PDF: here, b6 "CAD share not estimable" against "CAD-mediated proportion unresolved") passed every F22 check. The text layer is
    #      the shared reader's (lib_package.ga_text, which check_ga_v48 has already shown to be neither blind nor flooded); a row count floor stops an emptied csv from passing vacuously.
    _ga_csv22 = os.path.join(PKG, "05_source_data", "ga_strings.csv")
    if not os.path.exists(_ga_csv22):
        fail("GATE F [F22e graphical abstract] 05_source_data/ga_strings.csv is missing, so the printed strings cannot be compared with the file the renderer reads")
    else:
        _t22e, _n22e = _lp._ga_norm(_lp.ga_text(_ga_pdf22)), 0
        for _r22e in csv.DictReader(io.open(_ga_csv22, encoding="utf-8", newline="")):
            _n22e += 1
            if _lp._ga_norm(_r22e["text"]) not in _t22e:
                fail(f"GATE F [F22e graphical abstract] ga_strings.csv row {_r22e['id']!r} ({_r22e['text'][:50]!r}) is not printed in GraphicalAbstract.pdf: the picture was rendered from older strings")
        if _n22e < 20:
            fail(f"GATE F [F22e graphical abstract] ga_strings.csv has {_n22e} rows (the picture is drawn from 26): too few to be a comparison")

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
             f"apart); the PNG raster may be a stale render diverging from the PDF's printed values")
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
# 2026-11-21: the affirmation is matched with or without 'full' (the authors' wording of 21 November 2026 says 'take responsibility').
elif not re.search(r"\btake (full )?responsibility\b", _meth, re.I):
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
    if _n_files33 != len(_PDF_PATHS) or _n_files33 < _N_FIGPDF:
        fail(f"GATE F [glyph coverage] checked {_n_files33} of {len(_PDF_PATHS)} figure PDFs (expected >= {_N_FIGPDF})")

# F33c. EVERY GLYPH A FIGURE DRAWS MUST REACH THE PAGE, READ FROM THE SAME TEXT TRACE AS F33b.
#      2026-10-20 (v4.8 A1c, refute_feasibility FZ-15). F33 above compares the (...) literals of the content
#      stream with the page text, and F33b's own comment records that it cannot see text written in
#      Identity-H hex (arrows, U+2212, superscripts). The v4.8 typography change prints every negative number
#      with a true minus (U+2212), which moves every negative label out of F33's scan: it would then pass by
#      not seeing them, and F33 exists because Figure 3e printed "attenuates -0" for a label that ran past its
#      panel clip. This check reads the drawn glyphs from get_texttrace (the text F33b already reads, whatever
#      its encoding) and requires each one to appear in the page's visible text (rawdict, which drops clipped
#      glyphs) at the same origin. Glyphs beyond the page edge belong to F33b ([off-page text]) and are not
#      counted here, so the two checks never report the same defect. Positive controls: tools/mutate_a1c.py
#      (a U+2212 label clipped by its panel, invisible to F33 and caught here).
if _fitz33 is not None:
    _n_files33c = 0
    for _fp in sorted(_PDF_PATHS):
        _doc = _fitz33.open(_fp)
        _pg = _doc[0]
        _W, _H = _pg.rect.width, _pg.rect.height
        _vis33c = {}
        for _b in _pg.get_text("rawdict")["blocks"]:
            for _ln in _b.get("lines", []):
                for _s in _ln["spans"]:
                    for _ch in _s["chars"]:
                        _vis33c.setdefault(_ch["c"], []).append(_ch["origin"])
        _n33c, _lost33c = 0, []
        for _sp in _pg.get_texttrace():
            if _sp.get("type") == 3:                      # invisible text
                continue
            _span_txt, _lost_here = "", ""
            for _u, _gid, _o, _bb in _sp["chars"]:
                _c = chr(_u) if _u > 0 else ""
                _span_txt += _c
                if not _c.strip():
                    continue
                _x0, _y0, _x1, _y1 = _bb
                if _x1 > _x0 and (_x0 < -0.5 or _y0 < -0.5 or _x1 > _W + 0.5 or _y1 > _H + 0.5):
                    continue                              # off the page: F33b's finding
                _n33c += 1
                if not any(abs(_o[0] - _v[0]) < 0.6 and abs(_o[1] - _v[1]) < 0.6 for _v in _vis33c.get(_c, ())):
                    _lost_here += _c
            if _lost_here:
                _lost33c.append((_span_txt.strip(), _lost_here))
        _doc.close()
        _nm = os.path.basename(_fp)
        if _n33c < 20:                                    # liveness: a blind trace passes everything
            fail(f"GATE F [clipped glyphs] {_nm}: the text trace recovered {_n33c} glyphs -- UNCHECKED, not clean")
            continue
        _n_files33c += 1
        for _full, _lost in _lost33c:
            fail(f"GATE F [clipped glyphs] {_nm} draws {_full[:60]!r} but {len(_lost)} glyph(s) "
                 f"({_lost[:12]!r}) do not reach the page")
    if _n_files33c != len(_PDF_PATHS) or _n_files33c < _N_FIGPDF:
        fail(f"GATE F [clipped glyphs] checked {_n_files33c} of {len(_PDF_PATHS)} figure PDFs (expected >= {_N_FIGPDF})")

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
    #       documented exception is the 6.4-pt ledger rows (Figure 1c until v4.8; Supplementary Figure S9a from 2026-10-21, v4.8 A3.1).
    _setup = rd(os.path.join(BASE, "figures", "fig_setup.R"))
    _pub = _setup[_setup.index("theme_ckm_pub <- function"):_setup.index("theme_ckm <- theme_ckm_pub")]
    for _el in ("axis.text", "legend.text", "legend.title"):
        _m = re.search(r"\b" + re.escape(_el) + r"\s*=\s*element_text\(size\s*=\s*([^,)]+)", _pub)
        if not _m or _m.group(1).strip() != "8":
            fail(f"GATE F [typography rule] fig_setup.R theme_ckm_pub sets {_el} to "
                 f"{_m.group(1).strip() if _m else 'nothing'}, not 8 pt")
    _ALLOWED = {"8", "FS-2", "FS - 2"}
    # 2026-10-21 (v4.8 A3.1): the ledger moved from main Figure 1 (panel c) to Supplementary Figure S9 (panel a), so its 6.4-pt row labels are now set in
    # suppfig9.R. The old entry for fig1.R is removed, not kept: fig1.R no longer sets that size, and an allowance for a file that does not need it would excuse a regression.
    _EXCEPT = {("suppfig9.R", "axis.text.y", "6.4")}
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
                     f"(the rule is 8 pt; the only exception is Supplementary Figure S9a's 6.4-pt ledger rows)")
    if _n_over == 0:
        fail("GATE F [typography rule] found no size override in any figure script - the scan is blind")
    # F27f (2026-09-25, the author's annotation rule): every in-panel text layer is ANNOT = 7 pt. Asserted twice, from
    #       the SOURCE (scripts/figsrc.py parses every text layer and its size=; a layer that is not ANNOT must be a
    #       documented exception) and from the RENDERS (every text size on a figure page is on the house scale 7 / 8 /
    #       10 / 12 pt, bar exponents and subscripts, which F27d governs; the 6.4-pt ledger rows (now Supplementary Figure S9a); S1's asterisks).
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
                    if _nm.startswith("SupplFig9") and abs(_z - 6.4) < 0.06:      # the ledger rows moved here from Figure 1 (2026-10-21, v4.8 A3.1)
                        continue
                    # 2026-10-21 (v4.8 A3.1): the exponent of a markdown tick label ("P < 10<sup>-5</sup>" on Figure 1d's y axis) prints at 0.8 x the 8-pt tick size,
                    # 6.4 pt. Exponents are exempt from F27d's floor (and the 7-pt ones, 5.6 pt, fall under this scan's own 5.95-pt floor), but the 6.4-pt ones were
                    # silently covered only by the old Figure-1 ledger allowance, which moved. The allowance is narrow: 6.4 pt AND a bare (signed) integer.
                    if abs(_z - 6.4) < 0.06 and re.fullmatch(r"[−-]?\d{1,3}", _t):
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
# 2026-11-21: each tool is matched with its maker in either form ('Anthropic Claude' or 'Claude (Anthropic)').
_AI_TOOLS = [("Claude", "Anthropic"), ("ChatGPT", "OpenAI")]
_meth_ai = _TXT.get("01_manuscript/METHODS.md", "")
for _tool, _maker in _AI_TOOLS:
    if not re.search(rf"\b{_maker} {_tool}\b|\b{_tool} \({_maker}\)", _meth_ai):
        fail(f"GATE F [AI disclosure] the Methods disclosure does not name {_tool} ({_maker})")

# F36. EVERY FIGURE AND PANEL CALLOUT NAMES A PANEL THAT EXISTS, AND EVERY PANEL IS CALLED (v4.8 A1c, FZ-18).
#      2026-10-20. Before this, the callouts were checked by two single-digit regexes (qa_manuscript.py) and
#      by F21, which checks only that a main-figure NUMBER exists. Nothing checked a panel letter on a
#      supplementary figure, nothing read an S8+ figure, and nothing asked whether a panel is called at all.
#      v4.8 moves Figure 1g into a supplementary figure and adds a figure past S7, so this runs before it.
#      The parser, the legend reader and the verdict logic are scripts/lib_callouts.py (shared with
#      qa_manuscript.py). Scope, stated: VALIDITY is checked on every .md/.docx/.xlsx/.pdf text surface in
#      the five upload folders (the figure PDFs and the source-data manifest included); a panel counts as
#      CALLED only by prose surfaces (manuscript, cover/declarations/STROBE, supplementary .md/.docx and the
#      workbook), because an inventory row in the source-data manifest is not a call.
import lib_callouts as _LC
_leg_main = _TXT.get("01_manuscript/FIGURE_LEGENDS.md", "")
_leg_supp = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
_mp36 = _LC.legend_panels(_leg_main, _LC.MAIN)
_sp36 = _LC.legend_panels(_leg_supp, _LC.SUPP)
if sorted(_mp36) != list(range(1, F["main_figures"] + 1)):
    fail(f"GATE F [callout scope] the main legends define figures {sorted(_mp36)}, but derive_facts counts "
         f"{F['main_figures']} main figures")
if sorted(_sp36) != list(range(1, F["supp_figures"] + 1)):
    fail(f"GATE F [callout scope] the supplementary legends define figures {sorted(_sp36)}, but derive_facts "
         f"counts {F['supp_figures']}")
for _n, _k in sorted(F["panels_per_figure"].items(), key=lambda kv: int(kv[0])):
    if len(_mp36.get(int(_n), ())) != _k:
        fail(f"GATE F [callout scope] Figure {_n}: the legend reader finds {len(_mp36.get(int(_n), ()))} panels, "
             f"derive_facts counts {_k}")
for _kind, _dxf, _tbl, _lab in ((_LC.MAIN, "01_manuscript/CKM_Paper4_manuscript.docx", _mp36, "main"),
                                (_LC.SUPP, "04_supplementary/SUPPLEMENTARY_INFORMATION.docx", _sp36, "supplementary")):
    _tw = _LC.legend_panels(_TXT.get(_dxf, ""), _kind, plain=True)
    if _tw != _tbl:
        fail(f"GATE F [callout LEGEND-TWIN] the {_lab} legends define {({k: sorted(v) for k, v in _tbl.items()})} in "
             f"the .md but {({k: sorted(v) for k, v in _tw.items()})} in {_dxf}")
_CO_VALID = {k: t for k, t in _SURF.items()
             if k.split("/")[0] in UPLOAD_DIRS and k.lower().endswith((".md", ".docx", ".xlsx", ".pdf"))}
_CO_CALLERS = {k for k in _CO_VALID
               if k.split("/")[0] in ("01_manuscript", "02_cover_declarations", "04_supplementary")
               and not k.lower().endswith(".pdf")}
_n_co = sum(len(_LC.parse_callouts(_CO_VALID[k])) for k in _CO_CALLERS)
_n_co_p = sum(1 for k in _CO_CALLERS for c in _LC.parse_callouts(_CO_VALID[k]) if c["panels"])
# floors are about half of what the shipped v4.7 package yields (23 prose surfaces, 197 callouts, 83 naming a panel)
if len(_CO_CALLERS) < 12 or _n_co < 100 or _n_co_p < 40:
    fail(f"GATE F [callout scope] the callout parser read {len(_CO_CALLERS)} prose surfaces and recovered "
         f"{_n_co} callouts ({_n_co_p} naming a panel); the shipped v4.7 package yields 23, 197 and 83 -- "
         f"UNCHECKED, not clean")
for _cid, _cmsg in _LC.check_callouts(_CO_VALID, _mp36, _sp36, called_from=_CO_CALLERS):
    fail(f"GATE F [callout {_cid}] {_cmsg}")

# F37. THE TYPED "S1-SN" / "METHODS 1-N" RANGES EQUAL THE SHIPPED COUNTS (v4.8 A1c, FZ-14).
#      2026-10-20. D1 fails only a figure pointer BEYOND the shipped count, so "Supplementary Figures S1-S7"
#      kept passing once an S8 shipped, and nothing read the Methods or Tables ranges at all. The ranges in
#      FRONT_MATTER.md / DECLARATIONS ("Supplementary Methods 1-20", "Supplementary Figures S1-S7",
#      "Supplementary Tables S1-S22") are typed. Each range that starts at 1 describes the whole set and must
#      END at the shipped count, which is counted here from the shipped files (SI headings, SI legend
#      headers, workbook sheet ids) and checked against derive_facts and the source. Scope: every text
#      surface in the package plus FRONT_MATTER.md (the typed source). A range that deliberately names a
#      subset starting at 1 must be reworded: none ships today.
_si_md37 = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", "")
_meth_ids = [int(x) for x in re.findall(r"^## Supplementary Methods (\d+) \|", _si_md37, flags=re.M)]
_src_meth = len(re.findall(r"^## Supplementary Methods ", rd(os.path.join(FIG, "SUPPL_METHODS.md")), flags=re.M))
import openpyxl as _ox37
_wb37 = _ox37.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True)
_tab_ids = sorted({int(m.group(1)) for s in _wb37.sheetnames for m in [re.match(r"S(\d+)", s)] if m})
_wb37.close()
_fig_files = sorted(int(m.group(1)) for f in os.listdir(os.path.join(PKG, "04_supplementary"))
                    for m in [re.match(r"SupplFig(\d+)\.pdf$", f)] if m)
# 2026-10-26 (v4.8 A5.1rf, M3): the Supplementary Results are a counted kind too ("Supplementary Results 1-10" is typed in FRONT_MATTER.md, the Declarations and STROBE row 13b).
_res_ids = [int(x) for x in re.findall(r"^## Supplementary Results (\d+) \|", _si_md37, flags=re.M)]
_src_res = len(re.findall(r"^## Supplementary Results ", rd(os.path.join(FIG, "SUPPL_RESULTS.md")), flags=re.M))
_COUNT37 = {"Methods": len(_meth_ids), "Results": len(_res_ids), "Figures": len(_sp36), "Tables": len(_tab_ids)}
if _meth_ids != list(range(1, len(_meth_ids) + 1)) or _tab_ids != list(range(1, len(_tab_ids) + 1)) \
        or _fig_files != list(range(1, len(_fig_files) + 1)) or _res_ids != list(range(1, len(_res_ids) + 1)):
    fail(f"GATE F [range basis] the shipped numbering is not 1..N: methods {_meth_ids[:3]}..{_meth_ids[-2:]}, results {_res_ids[:3]}..{_res_ids[-2:]}, "
         f"figure files {_fig_files}, table ids {_tab_ids[:3]}..{_tab_ids[-2:]}")
for _what, _have, _want in (("Supplementary Methods", _COUNT37["Methods"], _src_meth),
                            ("Supplementary Results", _COUNT37["Results"], _src_res),
                            ("Supplementary Figures (legends)", _COUNT37["Figures"], F["supp_figures"]),
                            ("Supplementary Figures (files)", len(_fig_files), F["supp_figures"]),
                            ("Supplementary Tables", _COUNT37["Tables"], F["supp_tables"])):
    if _have != _want:
        fail(f"GATE F [range basis] the package ships {_have} {_what}, but the source / derive_facts count {_want}")
_RNG37 = re.compile(r"(?:Supplementary\s+(?P<k1>Methods|Results|Figures|Tables)\s+S?1|(?P<k2>Figures|Tables)\s+S1)"
                    r"\s*[–−-]\s*S?(?P<hi>\d+)\b")
_ranges37 = {}
_RNG_SRC = {k: t for k, t in _TXT.items() if not k.lower().endswith((".csv", ".zip"))}
_RNG_SRC["source:figures/FRONT_MATTER.md"] = rd(os.path.join(FIG, "FRONT_MATTER.md"))
for _k, _t in sorted(_RNG_SRC.items()):
    for _m in _RNG37.finditer(_t.replace(" ", " ")):
        _kind = _m.group("k1") or _m.group("k2")
        _ranges37.setdefault(_kind, []).append(_k)
        if int(_m.group("hi")) != _COUNT37[_kind]:
            fail(f"GATE F [range equality] {_k}: '{' '.join(_m.group(0).split())}' but the package ships "
                 f"{_COUNT37[_kind]} Supplementary {_kind}")
for _kind in _COUNT37:
    if len(_ranges37.get(_kind, ())) < 3:
        fail(f"GATE F [range equality] found only {len(_ranges37.get(_kind, ()))} typed Supplementary {_kind} "
             f"range(s) across the package; shipped v4.7 carries Methods 3, Figures 5, Tables 7 (plus the "
             f"FRONT_MATTER source) -- UNCHECKED, not clean")

# F37b. EVERY ADDITIONAL FILE 2 DESCRIPTION NAMES EVERY TOP-LEVEL BLOCK OF THE SUPPLEMENTARY INFORMATION (v4.8 A5.1rf, M3, 2026-10-26).
#      A5.1r moved the Supplementary Results and Supplementary References into the Supplementary Information document, and the
#      description of Additional file 2 (FRONT_MATTER.md, the Declarations, the Methods sentence, the README tree) still said "Supplementary
#      Methods 1-20 and the legends for Supplementary Figures": a reader of the declaration would not know the document held the Results.
#      The blocks are DERIVED from the shipped SUPPLEMENTARY_INFORMATION.md headings ('## Supplementary <Kind> ...') plus its figure legends
#      ('**Supplementary Figure S<n> |'), never typed here. A heading whose own body says it is "provided as Additional file N" for N other
#      than 2 (the Supplementary Tables note, which points to the workbook) is not part of Additional file 2 and is skipped, by that rule.
#      A DESCRIPTION is a sentence (a table row, a README tree line) that mentions "Additional file 2" or SUPPLEMENTARY_INFORMATION.docx, in
#      any shipped .md or .docx (table rows read as one unit, cells joined by ' | ') and in FRONT_MATTER.md (the typed source). A line that
#      carries a backticked file name is a file-name map (README 'Additional file 2 | `04_supplementary/...`'), not a description. Each
#      description must name every block ('Supplementary <Kind>', singular or plural for the figures, any case). At least 6 descriptions must
#      be found (the shipped package yields 7: FRONT_MATTER.md, the Declarations .md and .docx, the manuscript .docx twice, the Methods .md and the README tree line): fewer is UNCHECKED, not clean.
_AF2_KINDS = {}
for _m37 in re.finditer(r"^#{1,2} Supplementary ([A-Z][a-z]+)\b[^\n]*\n(.*?)(?=^#{1,2} |\Z)", _si_md37, flags=re.M | re.S):
    _AF2_KINDS.setdefault(_m37.group(1), []).append(_m37.group(2))
if re.search(r"^\*\*Supplementary Figure S\d+ \|", _si_md37, flags=re.M):
    _AF2_KINDS.setdefault("Figure", [])
_AF2_ELSEWHERE = {k for k, bs in _AF2_KINDS.items()
                  if any(re.search(r"provided as Additional file (\d+)", b) and re.search(r"provided as Additional file (\d+)", b).group(1) != "2" for b in bs)}
_AF2_NEED = sorted(set(_AF2_KINDS) - _AF2_ELSEWHERE)
if len(_AF2_NEED) < 4:
    fail(f"GATE F [F37b additional file 2 description] only {len(_AF2_NEED)} top-level block(s) {_AF2_NEED} were read from SUPPLEMENTARY_INFORMATION.md "
         f"(the shipped package yields Methods, Results, References and Figure); UNCHECKED")
_AF2_MENTION = re.compile(r"Additional file 2\b|SUPPLEMENTARY_INFORMATION\.docx")
_AF2_SENT = re.compile(r"(?<=[A-Za-z0-9\)])\.\s+(?=[A-Z])")


def _af2_units(key, text):
    """(where, unit) for every line of a text file."""
    return [(f"{key}:{i}", l) for i, l in enumerate(text.split("\n"), 1)]


def _af2_docx_units(key, path):
    """(where, unit) for every paragraph and every table row (cells joined by ' | ') of a .docx."""
    from docx import Document as _D37
    d = _D37(path)
    out = [(f"{key}:p{i}", p.text) for i, p in enumerate(d.paragraphs, 1)]
    for ti, tb in enumerate(d.tables, 1):
        for ri, row in enumerate(tb.rows, 1):
            cells = []
            for c in row.cells:
                if not cells or cells[-1] != c.text:
                    cells.append(c.text)
            out.append((f"{key}:table{ti}row{ri}", " | ".join(cells)))
    return out


_AF2_UNITS = []
for _k, _t in sorted(_TXT.items()):
    if _k.lower().endswith(".md"):
        _AF2_UNITS += _af2_units(_k, _t)
    elif _k.lower().endswith(".docx"):
        _AF2_UNITS += _af2_docx_units(_k, os.path.join(PKG, *_k.split("/")))
_AF2_UNITS += _af2_units("source:figures/FRONT_MATTER.md", rd(os.path.join(FIG, "FRONT_MATTER.md")))
_AF2_DESCS = []
for _w, _u in _AF2_UNITS:
    _u = _u.replace("\u00a0", " ")
    if not _AF2_MENTION.search(_u) or re.search(r"`[^`]*\.(?:docx|xlsx|zip|csv)`", _u):
        continue
    for _s in _AF2_SENT.split(_u):
        if _AF2_MENTION.search(_s):
            _AF2_DESCS.append((_w, _s))
if len(_AF2_DESCS) < 6:
    fail(f"GATE F [F37b additional file 2 description] found only {len(_AF2_DESCS)} description(s) of Additional file 2 across the package and FRONT_MATTER.md "
         f"(the shipped package yields 7); the reader is blind: UNCHECKED, not clean")
for _w, _s in _AF2_DESCS:
    for _kind in _AF2_NEED:
        _pat = r"supplementary\s+figures?\b" if _kind == "Figure" else rf"supplementary\s+{_kind.lower()}\b"
        if not re.search(_pat, _s, flags=re.I):
            fail(f"GATE F [F37b additional file 2 description] {_w}: the description of Additional file 2 does not name the Supplementary {_kind} "
                 f"block that SUPPLEMENTARY_INFORMATION.md holds: '{' '.join(_s.split())[:200]}'")

# ======================================================================================================
# F44. THE v4.8 HEADLINE QUANTITIES ARE READ AT FULL PRECISION FROM THEIR SOURCES, AND THE SOURCES HAVE NOT MOVED (v4.8 A3.0, 2026-10-21).
#      Before this, no v4.8 file under results/v48 or data/ was opened by any check, so "green" said nothing about the v4.8 analyses, and
#      Source_Data looked a name up in results/ first and let the first folder win. Three parts:
#      (a) scripts/lib_v48_facts.py re-reads the ten quantities Q1-Q10 from their source files (standard-library csv, explicit unique row
#          selectors, full-precision copy only) and the result must equal manifest/V48_FACT_PINS.json (md5 of every source file and a digest of
#          the values) and the 'v48' block derive_facts.py just wrote to CANONICAL_FACTS.json. A value edited in a source, a rounded copy read as
#          the source, or a source rewritten by a re-run all fail here until the quantity is re-read and re-pinned on purpose
#          (python scripts/derive_facts.py --pin-v48). The block alone could not do this: every gate run rewrites it first.
#      (b) the Source_Data SET: the names the renderers read plus the table-only list (lib_package.scripts_reading, wanted_source_files, the
#          builder's own reader), the names SOURCE_DATA_MANIFEST.md lists, the files of 05_source_data and the entries of Source_Data.zip are
#          the same set, and each wanted name resolves in exactly one search folder and is not superseded (lib_package.check_source_data_set).
#          2026-10-21 (v4.8 A3.0f): this was a test that the builder's SOURCE TEXT held two strings, which a builder that ignored its own
#          refusals still satisfied (V2's VB3); it is now a test of the OUTCOME.
#      (c) the graphical abstract's .csv inputs reach 05_source_data (build_submission_v1.scripts_reading does not read graphical_abstract.R;
#          the three names are covered because other renderers also name them -- asserted here, not assumed).
import lib_v48_facts as _V48
_pins_p = os.path.join(BASE, _V48.PINS_REL)
if not os.path.exists(_pins_p):
    fail(f"GATE F [F44 v48 facts] {_V48.PINS_REL} is missing; run python scripts/derive_facts.py --pin-v48 after reading the quantities")
else:
    for _msg in _V48.check(BASE, F.get("v48"), json.load(open(_pins_p, encoding="utf-8"))["pins"]):
        fail(_msg)
for _msg in _lp.check_source_data_set(_SD_BASE, PKG):
    fail(_msg)
_ga_names = sorted(set(re.findall(r"[\"']([A-Za-z0-9_\-]+\.csv)[\"']", rd(os.path.join(FIG, "graphical_abstract.R")))))
if not _ga_names:
    fail("GATE F [F44 v48 facts] graphical_abstract.R names no .csv input; the coverage check read nothing")
for _n in _ga_names:
    if not os.path.exists(os.path.join(PKG, "05_source_data", _n)):
        fail(f"GATE F [F44 v48 facts] graphical_abstract.R reads {_n}, which is not in 05_source_data (scripts_reading does not read that renderer)")

# F45. SUPPLEMENTARY RESULTS REACH BOTH TWINS WHOLE, AND THEIR ABBREVIATIONS ARE DEFINED IN THE SUPPLEMENT (v4.8 A3.0, decision D21).
# F46. THE SUPPLEMENT'S OWN REFERENCE LIST IS CITED AS [S1]... IN FIRST-CITATION ORDER, HAS A PMID OR DOI PER ENTRY, AND RESOLVES.
#      figures/SUPPL_RESULTS.md and SUPPL_REFERENCES.md are rendered by build_submission_v1 into SUPPLEMENTARY_INFORMATION.md and .docx from one
#      string each. Counts, the last sentence of every section (read back from the .docx), the cited/listed/numbered relations and the
#      abbreviation rule are lib_package.check_supp_results / check_supp_references; the registry check is refcheck.py --check, run whenever the
#      list is not empty. SCOPE, stated: on the real tree both files hold ZERO entries, so every check except the 'no empty heading' pair is
#      vacuous until content arrives; the mutation ladder (tools/mutate_a30.py groups C and D) proves each on a copy with a real
#      Supplementary Methods section pasted in as a Supplementary Results section.
_SUPP_RES_SRC = os.path.join(FIG, "SUPPL_RESULTS.md")
_SUPP_REF_SRC = os.path.join(FIG, "SUPPL_REFERENCES.md")
_REFCHECK_CMD = None
for _f in (_SUPP_RES_SRC, _SUPP_REF_SRC):
    if not os.path.exists(_f):
        fail(f"GATE F [F45 supplementary results] {os.path.basename(_f)} is missing")
_si_md45, _si_dx45 = _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.md", ""), _TXT.get("04_supplementary/SUPPLEMENTARY_INFORMATION.docx", "")
if len(_si_md45) < 1000 or len(_si_dx45) < 1000:
    fail(f"GATE F [F45 supplementary results] the supplement twins were read as {len(_si_md45)} and {len(_si_dx45)} characters; UNCHECKED")
elif os.path.exists(_SUPP_RES_SRC) and os.path.exists(_SUPP_REF_SRC):
    for _msg in _lp.check_supp_results(_LC.shipped_md(rd(_SUPP_RES_SRC)), _si_md45, _si_dx45):
        fail(_msg)
    # 2026-10-21 (v4.8 A3.0f, V2's VC2): the check above reads back only each section's LAST sentence; this one compares EVERY paragraph, in order.
    for _msg in _lp.check_section_twins("GATE F [F45 supplementary results]", "Results", _LC.shipped_md(rd(_SUPP_RES_SRC)), _si_md45, _si_dx45):
        fail(_msg)
    _refs_src46 = _LC.shipped_md(rd(_SUPP_REF_SRC))
    for _msg in _lp.check_supp_references(_refs_src46, _si_md45, _si_dx45):
        fail(_msg)
    if _lp.parse_supp_references(_refs_src46)[0]:
        for _msg in _lp.run_refcheck(_SUPP_REF_SRC, _REFCHECK_CMD):
            fail(_msg)

# ======================================================================================================
# F38-F42. GENERIC INVARIANTS CARRIED OVER FROM THE SEALED ROUND-11 CHECK SCRIPT (v4.8 A1e, 2026-10-21).
# That script was sealed as history with the other R1-R11 checks. Most of it answered the letter (which counts changed,
# and to what). These five did not: each states a property of the package or the build tree that stays true
# or false whatever any letter says, and nothing else in the live suite asserted it. Re-derived here from the artifact,
# not copied: no letter, no earlier package for the counts; the only earlier artifacts read are released git tags (F39)
# and the frozen v4.6 package as the PRESENCE control for F41. Ids are F38-F42 (F43 runs first, above).
#   F38  Steiger case/control counts are single-sourced (scripts/lib_steiger_counts.R) and typed nowhere else
#   F39  no script carries a count that a released tag typed and the count file has since corrected
#   F40  Supplementary Table S11's cells equal results/steiger_lor.csv
#   F41  no Taiwan Biobank comparator on any journal-facing surface (every reader class, with a presence control)
#   F42  every figure PDF's text layer has a plausible characters-per-page band (neither blind nor flooded)
# The two environment variables exist for the mutation tests only (tools/mutate_a1e.py): an extra folder of scripts to
# scan, and a replacement count file. Their defaults are the real tree.
# ======================================================================================================
import glob as _glob38
import lib_package as _lp38

_ST_REPO = os.path.join(ROOT, "repo")
_ST_LIB = os.path.join(BASE, "scripts", "lib_steiger_counts.R")
_ST_COUNTS = os.environ.get("CKM_GATE_COUNTS") or _ST_LIB
_ST_EXTRA = os.environ.get("CKM_GATE_EXTRA_SCRIPTS") or ""
_st_roots = [os.path.join(BASE, "scripts"), FIG, os.path.join(_ST_REPO, "code", "scripts"),
             os.path.join(_ST_REPO, "code", "figures")] + ([_ST_EXTRA] if _ST_EXTRA else [])
_st_files = sorted({p for r_ in _st_roots for p in _glob38.glob(os.path.join(r_, "**", "*"), recursive=True)
                    if p.endswith((".R", ".py", ".r")) and not os.path.basename(p).startswith("verify_rebuttal")})
_st_src = {p: open(p, encoding="utf-8", errors="replace").read() for p in _st_files}
_st_lib_txt = rd(_ST_COUNTS)
# The count file is exempt by PATH (the build copy and its deposited copy), never by name: a planted script that is
# called lib_steiger_counts.R in another folder is scanned like any other.
_ST_COUNT_FILES = {os.path.abspath(_ST_LIB), os.path.abspath(os.path.join(_ST_REPO, "code", "scripts", "lib_steiger_counts.R")),
                   os.path.abspath(_ST_COUNTS)}
# 2026-10-21 (v4.8 A2 E-code, O2 of the A1e check): a file NAMED lib_steiger_counts.R is on the Steiger path wherever it sits, as
# the sealed round-11 check (B2f) put it. Membership by content alone left a planted namesake whose only text is a retired
# count in a comment (probe EF39c) green, because it neither calls get_r_from_lor nor names the count file.
_st_steiger = [p for p, t in _st_src.items() if "get_r_from_lor(" in t or "lib_steiger_counts.R" in t
               or os.path.basename(p) == "lib_steiger_counts.R"]

# F38. Every script that calls get_r_from_lor sources the one count file, and no other script assigns a numeric count.
_st_unsourced = [os.path.basename(p) for p in _st_steiger if "get_r_from_lor(" in _st_src[p]
                 and os.path.abspath(p) not in _ST_COUNT_FILES and "lib_steiger_counts.R" not in _st_src[p]]
# R assigns with '=', '<-', '<<-', '->' and assign(); Python also with a dict key.
_ST_ASSIGN_RX = re.compile(r"\bn(?:case|control)\b\s*(?:<<?-|(?<![=!<>])=(?!=)|:=)\s*[-+]?\d"
                           r"|\d[\d_,.eE]*\s*->>?\s*[\w$.\[\]\"']*\bn(?:case|control)\b"
                           r"|assign\(\s*[\"']n(?:case|control)[\"']\s*,\s*[-+]?\d"
                           r"|[\"']n(?:case|control)[\"']\s*:\s*[-+]?\d")
_st_assigned = sorted(os.path.relpath(p, ROOT) for p, t in _st_src.items()
                      if os.path.abspath(p) not in _ST_COUNT_FILES and _ST_ASSIGN_RX.search(t))
_st_named = ("10a_steiger.R", "61_steiger_prevalence_sweep.R", "61d_steiger_exact_r2.R")
_st_named_ok = [n for n in _st_named
                if "lib_steiger_counts.R" in _st_src.get(os.path.join(BASE, "scripts", n), "")]
if len(_st_files) <= 200:
    fail(f"GATE F [F38 steiger counts single-sourced] only {len(_st_files)} scripts scanned; expected 200+ "
         f"(build scripts, figures and the staged deposit) -- UNCHECKED, not clean")
if _st_named_ok != list(_st_named):
    fail(f"GATE F [F38 steiger counts single-sourced] {sorted(set(_st_named) - set(_st_named_ok))} no longer source "
         f"lib_steiger_counts.R (the scan's liveness: these three are the Steiger scripts)")
if _st_unsourced:
    fail(f"GATE F [F38 steiger counts single-sourced] script(s) call get_r_from_lor without sourcing the one count "
         f"file: {_st_unsourced[:4]}")
if _st_assigned:
    fail(f"GATE F [F38 steiger counts single-sourced] script(s) assign a numeric ncase/ncontrol outside the count "
         f"file: {_st_assigned[:4]}")

# F39. No script carries a count that a RELEASED tag typed and the count file has since corrected. The retired values are
#      read from every release tag's 10a_steiger.R (the script that typed them before the count file existed) and compared
#      with the count file's own pairs, so the set is derived and stable after later releases.
def _st_git(*a):
    r_ = subprocess.run(["git", "--no-optional-locks", "-C", _ST_REPO, *a], capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if r_.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)} failed: {(r_.stderr or '').strip()[:160]}")
    return r_.stdout
_ST_PAIR_RX = re.compile(r"^\s*(\w+)\s*=\s*list\(\s*ncase\s*=\s*(\d+)\s*,\s*ncontrol\s*=\s*(\d+)", re.M)
# The CURRENT pairs always come from the real count file, never from the replacement the mutation tests may hand in
# (a count file reverted to a retired value would otherwise make that value "current" and hide itself).
_st_cur = {m.group(1): (int(m.group(2)), int(m.group(3))) for m in _ST_PAIR_RX.finditer(rd(_ST_LIB))}
try:
    _st_ever = {}
    for _tag in _st_git("tag", "-l", "v*").split():
        try:
            _old_src = _st_git("show", f"{_tag}:code/scripts/10a_steiger.R")
        except RuntimeError:
            continue                                     # this release did not carry the script
        for _m in _ST_PAIR_RX.finditer(_old_src):
            _st_ever.setdefault(_m.group(1), set()).add((int(_m.group(2)), int(_m.group(3))))
    _st_now = {v for pair in _st_cur.values() for v in pair}
    _st_retired = sorted({v for t_, pairs in _st_ever.items() if t_ in _st_cur for pr in pairs for v in pr
                          if v not in _st_now})
except RuntimeError as _e:
    fail(f"GATE F [F39 no retired steiger count] cannot read the release tags: {_e}")
    _st_retired = []
_st_big = [v for v in _st_retired if v >= 1_000_000]      # retired control counts: Steiger inputs and nothing else
def _st_numrx(v):
    g = f"{v:,}"
    return rf"(?<![\d.,_])(?:{v}|{re.escape(g)}|{g.replace(',', '_')})(?![\d])"
_st_scan = {**_st_src, os.path.abspath(_ST_COUNTS): _st_lib_txt}      # the count file itself is on the Steiger path
_st_spath = {os.path.abspath(p) for p in _st_steiger} | {os.path.abspath(_ST_COUNTS)}
_st_carry = sorted({f"{os.path.relpath(p, ROOT) if p.startswith(ROOT) else os.path.basename(p)}: {v:,}"
                    for p, t in _st_scan.items() for v in _st_retired
                    if (os.path.abspath(p) in _st_spath or v in _st_big) and re.search(_st_numrx(v), t)})
if len(_st_retired) < 3 or len(_st_cur) < 4:
    fail(f"GATE F [F39 no retired steiger count] derived only {len(_st_retired)} retired count(s) against "
         f"{len(_st_cur)} current pair(s); expected 3+ and 4+ -- the scan has nothing to look for")
if _st_carry:
    fail(f"GATE F [F39 no retired steiger count] a count that a released tag typed and the count file corrected is "
         f"still in: {_st_carry[:4]}")

# F40. Supplementary Table S11's cells are steiger_lor.csv's rows. (The shipped 05_source_data copy of the CSV is held to
#      the result file by Gate B's source-data copy check.)
_st_lor = list(csv.DictReader(open(os.path.join(RES, "steiger_lor.csv"), encoding="utf-8")))
import openpyxl as _ox40
_wb40 = _ox40.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), data_only=True)
_ws40 = list(_wb40["S11_Steiger"].iter_rows(values_only=True)) if "S11_Steiger" in _wb40.sheetnames else []
_wb40.close()
_h40 = next((i for i, r_ in enumerate(_ws40) if r_ and r_[0] == "Exposure"), None)
_c40 = []
for _r40 in _ws40[(_h40 or 0) + 1:]:
    if not (_r40 and _r40[0]):
        break                                            # the note below the table is not a row
    _c40.append(_r40)
_bool = lambda x: str(x).strip().upper() == "TRUE"
_bad40 = []
for _r, _c in zip(_st_lor, _c40):
    _pcell = "<1E-300" if float(_r["steiger_p"]) == 0 else float(_r["steiger_p"])
    try:
        _differs = ((_c[0], _c[1], int(_c[2])) != (_r["exposure"], _r["outcome"], int(_r["nsnp"]))
                    or abs(float(_c[3]) - float(_r["snp_r2_exp"])) > 1e-12
                    or abs(float(_c[4]) - float(_r["snp_r2_out"])) > 1e-12
                    or _bool(_c[5]) != _bool(_r["correct_dir"])
                    or (_c[6] != _pcell if isinstance(_pcell, str) else abs(float(_c[6]) / _pcell - 1) > 1e-9))
    except (TypeError, ValueError):
        _differs = True                                  # a non-numeric cell where a number belongs is a difference
    if _differs:
        _bad40.append(f"{_r['exposure']}->{_r['outcome']}")
if _h40 is None or not _st_lor or len(_c40) != len(_st_lor) or _bad40:
    fail(f"GATE F [F40 S11 equals steiger_lor.csv] S11_Steiger has {len(_c40)} table row(s) "
         f"(header found: {_h40 is not None}) against {len(_st_lor)} in steiger_lor.csv; differing: {_bad40[:3]}")

# F41. No Taiwan Biobank comparator on any journal-facing surface of folders 01-05 while INCLUDE_TWB is False: markdown,
#      csv, the XML parts of .docx/.xlsx (headers, footnotes and properties included), PDF text layers, zip members.
#      ABSENCE IS PAIRED WITH PRESENCE: the frozen v4.6 package (which carried the comparator) must show the string to
#      EVERY reader class, or a reader that sees nothing would pass this.
import html as _html41
import zipfile as _zf41
_TWB_GAP = "[\\s_\\-\u00ad\u2010\u2011\u200b\u2060]*"
_TWB_WIDE = re.compile(rf"Taiwan{_TWB_GAP}Bio{_TWB_GAP}bank", re.I)
# 2026-10-21 (v4.8 A2 E-code, O3 of the A1e check): the sealed round-11 check (B3a) also matched the REFERENCE the build dropped
# with the comparator (Wei 2021, the Taiwan Biobank resource paper): its PMID, its DOI, "Wei CY", "Wei et al" and the map key
# "Wei 2021". F41 read the cohort name only, so an uncited mention by PMID, DOI or author name stayed green (probe EF41d).
# The lens is DERIVED, as r11 derived it: the one reference-map key of the frozen v4.6 package that the package under test
# no longer carries, with its PMID and DOI read from the v4.6 entry. It raises (UNCHECKED, not clean) unless exactly one
# reference was dropped and that reference is the PMID pinned below.
_WEI41_PMID = "33574314"
def _wei_lens(pkg46, pkg):
    rel = os.path.join("01_manuscript", "REFERENCES_NUMBERED.md")
    t46, tn = (open(os.path.join(d_, rel), encoding="utf-8").read() for d_ in (pkg46, pkg))
    entries = lambda x: re.findall(r"^(\d+)\. (.+)$", x.split("## References", 1)[-1].split("\n---", 1)[0], flags=re.M)
    kmap = lambda x: {k.strip(): int(n) for k, n in re.findall(r"^(.+?) -> \[(\d+)\]\s*$", x, flags=re.M)}
    m46, mn = kmap(t46), kmap(tn)
    gone = sorted(set(m46) - set(mn))
    # 2026-10-25 (v4.8 A5.1r, B12): a work the main text stopped citing leaves the MAIN list and moves to the Supplementary References (Swerdlow 2015 and White 2016, whose one sentence moved to Supplementary
    # Results 10). Such a work is not 'lost': its v4.6 PMID is printed in the shipped supplement's reference list. The lens still demands exactly ONE reference dropped from v4.6 that is not accounted for
    # that way (the Taiwan Biobank resource paper); a reference dropped without a trace, or two of them, still raises (UNCHECKED), and so does a package whose supplement lists no moved work for a drop.
    ent46_ = {int(n): e for n, e in entries(t46)}
    si_ = os.path.join(pkg, "04_supplementary", "SUPPLEMENTARY_INFORMATION.md")
    si_txt = open(si_, encoding="utf-8").read() if os.path.exists(si_) else ""
    sup_ = si_txt.split("## Supplementary References", 1)[1] if "## Supplementary References" in si_txt else ""
    _pm = lambda k: (re.search(r"PMID: (\d+)", ent46_.get(m46[k], "")) or [None, None])[1]
    moved = [k for k in gone if _pm(k) and _pm(k) != _WEI41_PMID and f"PMID: {_pm(k)}" in sup_]
    # 2026-10-27 (v4.8 A5.2, B14a): two further works left the main list because the A5.2 Discussion and Introduction no longer cite them and the supplement has no use for them: Munafo 2018 (collider scope)
    # and Yin 2026 (a Cardiovascular Diabetology CKM paper). They are exempt by NAME AND PMID (the v4.6 entry must carry the pinned PMID), so any other reference dropped without a trace, or a second work
    # standing in for the Taiwan Biobank resource paper, still raises (UNCHECKED). SHRINK-ONLY: delete an entry if the work is cited again.
    _a52_retired = {"Munafo 2018": "29040562", "Yin 2026": "42106791"}
    retired_ = [k for k in gone if k in _a52_retired and _pm(k) == _a52_retired[k]]
    gone = [k for k in gone if k not in moved and k not in retired_]
    if len(gone) != 1:
        raise RuntimeError(f"expected exactly one reference dropped from v4.6 that is not listed in the Supplementary References, found {gone} (listed there: {moved}; retired by A5.2: {retired_})")
    entry = ent46_.get(m46[gone[0]], "")
    pm, do = re.search(r"PMID: (\d+)", entry), re.search(r"https://doi\.org/(\S+?)\.?$", entry)
    if not (pm and do) or pm.group(1) != _WEI41_PMID:
        raise RuntimeError(f"the dropped reference {gone[0]!r} is not PMID {_WEI41_PMID} (entry: {entry[:80]!r})")
    au = entry.split(",")[0]
    return re.compile("|".join(re.escape(x) for x in (pm.group(1), do.group(1), au, f"{au.split()[0]} et al", gone[0])))
_WEI41 = re.compile("(?!)")
def _twb_any(t):
    return (_lp38.TWB_ANY_RX.search(t) or _TWB_WIDE.search(re.sub(r"[\s\u200b\u2060]+", " ", t))
            or _WEI41.search(re.sub(r"[\s\u200b\u2060]+", " ", t)))
def _ooxml_text(p):
    out = []
    with _zf41.ZipFile(p) as z:
        for n_ in z.namelist():
            if n_.endswith((".xml", ".rels")):
                out.append(_html41.unescape(re.sub(r"<[^>]+>", "", z.read(n_).decode("utf-8", "replace"))))
    return "\n".join(out)
_RAW_UNREADABLE = []
def _raw_surfaces(pkg):
    """(reader class, key, text) for every file of folders 01-05, zip members included. An unreadable file is raised, except a figure PDF with
    no text layer (2026-10-21, v4.8 A3.0g): F48 names it, this scan reads it as empty and F41 reports it UNCHECKED, so the gate goes on."""
    out_ = []
    for p in sorted(_glob38.glob(os.path.join(pkg, "0[1-5]_*", "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        k = os.path.relpath(p, pkg).replace("\\", "/")
        e = os.path.splitext(p)[1].lower()
        if e in (".md", ".csv", ".txt", ".json"):
            out_.append(("text", k, open(p, encoding="utf-8", errors="replace").read()))
        elif e in (".docx", ".xlsx"):
            out_.append((e[1:], k, _ooxml_text(p)))
        elif e == ".pdf":
            try:
                out_.append(("pdf", k, pdf_text(p)))
            except PdfTextError:
                out_.append(("pdf", k, ""))
                _RAW_UNREADABLE.append(p)
        elif e == ".zip":
            with _zf41.ZipFile(p) as z:
                for n_ in z.namelist():
                    out_.append(("zip", f"{k}:{n_}", z.read(n_).decode("utf-8", "replace")))
    return out_
if not _lp38.INCLUDE_TWB:
    _PKG46 = os.environ.get("CKM_GATE_PKG46") or os.path.join(ROOT, "submission package v4.6")   # env: mutation tests only
    _wei_err = None
    try:
        _WEI41 = _wei_lens(_PKG46, PKG)
    except (OSError, RuntimeError) as _e41:
        _wei_err = str(_e41)
    _raw_now = _raw_surfaces(PKG)
    for _p41 in sorted(_RAW_UNREADABLE):
        if os.path.abspath(_p41).startswith(os.path.abspath(PKG)):
            fail(f"GATE F [F41 no Taiwan Biobank comparator] UNCHECKED: {os.path.relpath(_p41, PKG)} has no text layer, so the comparator scan read it as empty (see F48)")
    _twb_now = sorted(f"{c_}:{k}" for c_, k, t in _raw_now if _twb_any(t))
    _twb_ctl = set()
    if os.path.isdir(_PKG46):
        _twb_ctl = {c_ for c_, k, t in _raw_surfaces(_PKG46) if _twb_any(t)}
    if len(_raw_now) <= 100 or not {"text", "docx", "xlsx", "pdf", "zip"} <= _twb_ctl:
        fail(f"GATE F [F41 no Taiwan Biobank comparator] UNCHECKED: {len(_raw_now)} surfaces read (need 100+); the "
             f"frozen v4.6 package shows the comparator to reader classes {sorted(_twb_ctl)} (need text, docx, xlsx, pdf, zip)")
    if _wei_err:
        fail(f"GATE F [F41 no Taiwan Biobank comparator] UNCHECKED: the Wei 2021 reference lens could not be derived: {_wei_err}")
    elif not {"text", "docx"} <= {c_ for c_, k, t in _raw_surfaces(_PKG46) if _WEI41.search(re.sub(r"[\s\u200b\u2060]+", " ", t))}:
        fail("GATE F [F41 no Taiwan Biobank comparator] UNCHECKED: the Wei 2021 lens does not see the dropped reference "
             "in the frozen v4.6 package's markdown and docx (a lens that sees nothing passes everything)")
    if _twb_now:
        fail(f"GATE F [F41 no Taiwan Biobank comparator] the comparator is on a journal-facing surface although "
             f"INCLUDE_TWB is False: {_twb_now[:4]}")

# F42. Every figure PDF's text layer reads at a plausible characters-per-page, by the SHARED reader (pdftext): neither
#      blind (a figure whose labels are outlines or missing passes every absence check) nor flooded (font tables read as
#      text pass every presence probe). Measured 2026-10-21 over the 12 package PDFs: 389-1,249 characters per page, and
#      PyMuPDF's own count agrees to the character. The band is that range widened about 4x each way, below F11's 6,000.
#      A band alone cannot see an invisible text layer (render mode 3) that sits inside it, so the shared reader's count of
#      non-space characters is also compared with the DRAWN glyphs of PyMuPDF's text trace (a second API path, the one
#      F33b/F33c read): they agree to the character today (ratio 1.000 on all 12) and must stay within 0.85-1.15.
_BAND42 = (100, 6000)
_cpp42 = {}
for _k42, _t42 in _PDFS.items():
    import fitz as _fz42
    _d42 = _fz42.open(os.path.join(PKG, *_k42.split("/")))
    _n42 = max(_d42.page_count, 1)
    _d42.close()
    _cpp42[_k42] = len(_t42) / _n42
_out42 = {k: round(v) for k, v in _cpp42.items() if not _BAND42[0] <= v <= _BAND42[1]}
if len(_cpp42) < _N_FIGPDF or _out42:
    fail(f"GATE F [F42 figure PDF text band] {len(_cpp42)} figure PDFs read (need {_N_FIGPDF}+); characters per page outside "
         f"{_BAND42[0]}-{_BAND42[1]}: {_out42}")
_agree42 = {}
for _k42 in _PDFS:
    _d42 = _fz42.open(os.path.join(PKG, *_k42.split("/")))
    _drawn42 = sum(1 for _pg42 in _d42 for _sp42 in _pg42.get_texttrace() if _sp42.get("type") != 3
                   for _u42, _g42, _o42, _bb42 in _sp42["chars"] if _u42 > 0 and chr(_u42).strip())
    _d42.close()
    _agree42[_k42] = sum(1 for _c42 in _PDFS[_k42] if not _c42.isspace()) / max(_drawn42, 1)
_bad_agree42 = {k: round(v, 2) for k, v in _agree42.items() if not 0.85 <= v <= 1.15}
if _bad_agree42:
    fail(f"GATE F [F42 figure PDF text band] the shared reader and PyMuPDF's drawn-glyph trace disagree on "
         f"non-space characters (reader / trace, need 0.85-1.15): {_bad_agree42}")

# F47. NO NUMBER IN ANY FIGURE IS PRINTED AS NEGATIVE WITH A HYPHEN OR OTHER DASH (v4.8 A3.0f, 2026-10-21; proposed by I1, V2's VM1).
#      The figures draw every negative with the true minus U+2212 (fig_setup.R fmt_minus / fmt_axis). Nothing asserted it: an ASCII "-0.31"
#      inserted into Figure 4 tripped only incidental checks (Gate B's md5, F33b's font test), none naming the sign. lib_package.check_figure_minus
#      reads every figure PDF through the shared reader (page.get_text, which joins the sign and the digits that are drawn as two runs in two
#      font subsets), scans for a dash in a sign position, and refuses to report clean when the reader is blind or flooded: a characters-per-page
#      band, a length ratio against a SECOND reader (pdfminer.six) and the recovery of the words that reader sees (calibration in lib_package).
#      It does not count today's U+2212. The text is read RAW here, not through _m2h (which would turn every true minus into a hyphen).
for _msg in _lp.check_figure_minus(sorted(os.path.join(PKG, *_k47.split("/")) for _k47 in _PDFS), pdf_text, min_files=_N_FIGPDF):
    fail(_msg)

# F49. NO TEXT IS CUT BY A CLIP PATH OR HIDDEN BY ARTWORK DRAWN OVER IT (v4.8 A3.4f, 2026-10-23). Supplementary Figure S10b printed 'obs=0.727' with its last digit cut at the
#      facet's edge; the text layer held the whole string, so every text gate passed and so did the PNG twin's reader (rasterised from the same PDF). lib_package.check_text_clipped
#      compares every visible text span of every figure PDF as drawn with a text-only, clip-free copy of the same PDF and fails when a glyph loses CLIP_GLYPH_FRAC (1.2% since A3.7; 5% in A3.6, which passed a real 3.2% collision of Figure 1a; 10% until the Figure 1c legend cut it) of its ink.
#      Calibration, tolerance and reader guards are in the comment above lib_package.CLIP_DPI. One implementation: tools/mutate_a30.py group O runs this function on copies.
for _msg in _lp.check_text_clipped(sorted(os.path.join(PKG, *_k49.split("/")) for _k49 in _PDFS), min_files=_N_FIGPDF):
    fail(_msg)

# F50. NO INTERNAL WORKFLOW LABEL IN A SHIPPED DATA FILE (v4.8 A3.4f, 2026-10-23). fig4_comparators.csv carried 'read by X1', 'B6 re-read' and 'gate F41' into Source_Data and the deposit;
#      the workbook's Contents row and the S13b caption said 'formerly a panel of the former main Figure 4'. lib_package.check_internal_labels reads every 05_source_data CSV and every
#      string cell of the workbook (one item per sheet) against INTERNAL_LABEL_PATTERNS and fails on any label, and on a scope too short to mean anything.
_items50 = {}
for _f50 in sorted(glob.glob(os.path.join(PKG, "05_source_data", "*.csv"))):
    with open(_f50, encoding="utf-8", errors="replace") as _fh50:
        _items50["05_source_data/" + os.path.basename(_f50)] = _fh50.read()
import openpyxl as _ox50
_wb50 = _ox50.load_workbook(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), read_only=True)
for _ws50 in _wb50:
    _items50["Supplementary_Tables.xlsx/" + _ws50.title] = "\n".join(v for _row50 in _ws50.iter_rows(values_only=True) for v in _row50 if isinstance(v, str))
_wb50.close()
for _msg in _lp.check_internal_labels(_items50):
    fail(_msg)

# F51. THE RETIRED READING RULE 'DIRECTION, NOT MAGNITUDE' SURVIVES NOWHERE (v4.8 A3.7, 2026-10-24). Author decision (A3.2): the heart-failure subtype edges are compared by the between-subtype
#      tests, not 'read on direction, not magnitude'. The Results and Discussion were fixed in A3.2 (rung K.5), but the S17 caption of the workbook kept the sentence until A3.7, because no gate
#      read the workbook for it. lib_package.retired_direction_rule reads every string cell of every workbook sheet (the items F50 built), every text surface of the package, and every manuscript
#      source in figures/ (backups and subfolders excluded) for 'direction, not magnitude', 'direction rather than magnitude' and 'read as directions rather than magnitudes', and fails on a scope
#      that holds no workbook sheet.
_items51 = {k: v for k, v in _items50.items() if k.startswith("Supplementary_Tables.xlsx/")}
for _k51, _t51 in _TXT.items():
    _items51["package:" + _k51] = _t51
for _f51 in sorted(glob.glob(os.path.join(FIG, "*.md"))):
    if ".bak" not in os.path.basename(_f51):
        _items51["source:figures/" + os.path.basename(_f51)] = rd(_f51)
for _msg in _lp.retired_direction_rule(_items51):
    fail(_msg)

# F52. THE WORKBOOK PRINTS THE NORMAL-THEORY P BESIDE EVERY MULTIVARIABLE-IVW ESTIMATE (v4.8 A5.1, 2026-10-25; author default 1 = decision D9). A4f changed one P (BMI -> HF) and left the other
#      multivariable-IVW P values t-based, so the estimator printed two conventions; V10 found it. S3, S3b, S9 and the S12 refit block now print the normal-theory P of beta / SE, the convention of the
#      beta +/- 1.96 SE interval beside it, and this gate recomputes it from each table's own beta and SE (S3b: the SE from results/v48/mvmr_robust_v48.csv). The source files keep their recorded
#      t-based p. Bootstrap, permutation and Monte-Carlo P values are not in these tables' IVW columns and are not touched.
import csv as _csv52
with open(os.path.join(RES, "v48", "mvmr_robust_v48.csv"), encoding="utf-8", newline="") as _fh52:
    _rob52 = list(_csv52.DictReader(_fh52))
for _msg in _lp.check_mvmr_normal_p(os.path.join(PKG, "04_supplementary", "Supplementary_Tables.xlsx"), _rob52):
    fail(_msg)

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
