# -*- coding: utf-8 -*-
"""Shared constants and checks for the submission package and the public deposit (2026-09-28).

One home for facts that more than one script needs, so that the copies cannot drift apart:

  UPLOAD_NAMES      package file -> the name it is uploaded under as an Additional file. The README
                    upload table, the author to-do list and gate F24's expectation map all read it.
  INCLUDE_TWB       whether the Taiwan Biobank waist comparator (analysis steps 30 and 30b) belongs to
                    the deposit and the package README. False = this version does not include it.
  twb_switch_mismatches()    every other INCLUDE_TWB literal in the build tree agrees with this one.
  PER_VARIANT_CONFIRMED, per_variant_controlled()
                    the per-variant files from controlled-access cohorts that may be deposited, and the
                    one test of what such a file is; build_repo.py and verify_repo.py both use them.
  check_additional_files()   gate F24: the Declarations inventory, the upload map, the README upload
                    table and the physical files agree, and each physical file's own heading matches
                    the title the inventory gives it.
  check_deposit_ids()        gate F35: every surface cites the Zenodo concept DOI and nothing else, and
                    every journal-facing surface that cites it names the release that
                    manifest/DEPOSIT.json says the manuscript cites.

The two check functions return failure strings rather than exiting, so gate_package.py reports them
with everything else and a test can call them on synthetic inputs.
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

import os
import re

# ------------------------------------------------------------------ Additional files
# The package keeps its descriptive file names; these are the names the files are given at upload.
UPLOAD_NAMES = {
    "02_cover_declarations/STROBE_MR_CHECKLIST.docx": "Additional file 1.docx",
    "04_supplementary/SUPPLEMENTARY_INFORMATION.docx": "Additional file 2.docx",
    "04_supplementary/Supplementary_Tables.xlsx": "Additional file 3.xlsx",
    "04_supplementary/Source_Data.zip": "Additional file 4.zip",
}


def _upload_number(name):
    m = re.fullmatch(r"Additional file (\d+)\.[A-Za-z0-9]+", name)
    if not m:
        raise ValueError(f"upload name {name!r} is not of the form 'Additional file N.ext'")
    return int(m.group(1))


# number -> package path, DERIVED from UPLOAD_NAMES so the two cannot disagree
ADDITIONAL_FILES = {_upload_number(v): k for k, v in UPLOAD_NAMES.items()}
assert sorted(ADDITIONAL_FILES) == list(range(1, len(UPLOAD_NAMES) + 1)), \
    f"upload names are not numbered 1..N: {sorted(ADDITIONAL_FILES)}"
for _path, _name in UPLOAD_NAMES.items():
    assert os.path.splitext(_path)[1].lower() == os.path.splitext(_name)[1].lower(), \
        f"{_path} would be uploaded as {_name}: the extensions differ"


def additional_file_number(path):
    """Additional-file number of a package path (e.g. 3 for the workbook)."""
    return _upload_number(UPLOAD_NAMES[path])


def upload_row(path):
    """The README upload-table row for one Additional file. Built here and nowhere else, so the
    README generator and gate F24 compare the same string."""
    return f"| Additional file {additional_file_number(path)} | `{path}` | `{UPLOAD_NAMES[path]}` |"


_INV_RX = re.compile(r"^\|\s*Additional file (\d+)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$",
                     re.M)


def parse_inventory(decl_text):
    """Rows of the Declarations 'Additional files' table: [{n, fmt, title, desc}]."""
    return [dict(n=int(m.group(1)), fmt=m.group(2), title=m.group(3), desc=m.group(4))
            for m in _INV_RX.finditer(decl_text or "")]


def _words(s):
    """Casefolded word set with every dash variant (U+2010-U+2015, U+2212) folded to '-'."""
    s = re.sub(r"[‐-―−]", "-", s or "").casefold()
    return set(re.findall(r"[\w-]+", s))


def physical_heading(path):
    """What the physical file says it is, read from its CONTENT and never from UPLOAD_NAMES (2026-09-28):
      .docx  the first Heading-1 paragraph;
      .xlsx  cell A1 of the 'Contents' sheet plus the span of its S-numbered sheets ('S1–S22');
      .zip   the first '# ' heading of the one markdown file at the archive root.
    Raises when the file has no such heading, so an unreadable file cannot pass as a match."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        import zipfile
        from xml.etree import ElementTree as ET
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(path) as z:
            body = ET.fromstring(z.read("word/document.xml"))
            styles = ET.fromstring(z.read("word/styles.xml"))
        h1 = {s.get(w + "styleId") for s in styles.iter(w + "style")
              if (s.find(w + "name") is not None and s.find(w + "name").get(w + "val", "").lower() == "heading 1")}
        for p in body.iter(w + "p"):
            ps = p.find(f"{w}pPr/{w}pStyle")
            if ps is not None and ps.get(w + "val") in h1:
                txt = "".join(t.text or "" for t in p.iter(w + "t")).strip()
                if txt:
                    return txt
        raise ValueError(f"{os.path.basename(path)}: no Heading-1 paragraph")
    if ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            a1 = next(wb["Contents"].iter_rows(min_row=1, max_row=1, max_col=1, values_only=True))[0]
            nums = sorted({int(m.group(1)) for n in wb.sheetnames for m in [re.match(r"S(\d+)[a-z]?_", n)] if m})
        finally:
            wb.close()
        if not isinstance(a1, str) or not nums:
            raise ValueError(f"{os.path.basename(path)}: no Contents title or no S-numbered sheet")
        return f"{a1} S{nums[0]}–S{nums[-1]}"
    if ext == ".zip":
        import zipfile
        with zipfile.ZipFile(path) as z:
            mds = [n for n in z.namelist() if n.lower().endswith(".md") and "/" not in n]
            if len(mds) != 1:
                raise ValueError(f"{os.path.basename(path)}: {len(mds)} markdown files at the root, expected 1")
            m = re.search(r"^#\s+(.+)$", z.read(mds[0]).decode("utf-8"), flags=re.M)
        if not m:
            raise ValueError(f"{os.path.basename(path)}: {mds[0]} has no '# ' heading")
        return m.group(1).strip()
    raise ValueError(f"{os.path.basename(path)}: no identity reader for {ext}")


def check_additional_files(decl_text, readme_text, pkg_dir, reader_texts):
    """Gate F24. Each declared Additional file is ONE physical upload, numbered from 1, declared in
    extension form ('.docx') that matches the physical file, uploaded under 'Additional file N.ext',
    and listed with that upload name in the README upload table. The file the map sends as
    Additional file N must BE the file the inventory declares as N: every word of the inventory title
    must appear in the heading read from the physical file's content (two .docx files share an
    extension, so the extension alone cannot tell a swapped map). The text may cite only declared
    Additional files."""
    fails = []
    rows = parse_inventory(decl_text)
    if len(rows) < 3:
        return [f"GATE F [scope] only {len(rows)} Additional-file rows parsed from DECLARATIONS.md"]
    nums = [r["n"] for r in rows]
    if nums != list(range(1, len(nums) + 1)):
        fails.append(f"GATE F [additional files] not numbered sequentially from 1: {nums}")
    if nums != sorted(ADDITIONAL_FILES):
        fails.append(f"GATE F [additional files] the inventory declares {nums} but the upload map "
                     f"holds {sorted(ADDITIONAL_FILES)}")
    readme_flat = readme_text or ""
    for r in rows:
        path = ADDITIONAL_FILES.get(r["n"])
        if path is None:
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared but has no "
                         f"known physical upload")
            continue
        _phys = os.path.join(pkg_dir, *path.split("/"))
        if not os.path.exists(_phys):
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared but {path} "
                         f"is not in the package")
        else:
            try:
                _head = physical_heading(_phys)
            except Exception as exc:                                  # noqa: BLE001 -- reported, not hidden
                fails.append(f"GATE F [additional files] Additional file {r['n']}: could not read the "
                             f"identity of {path} ({exc})")
            else:
                _miss = sorted(_words(r["title"]) - _words(_head))
                if not _words(r["title"]) or _miss:
                    fails.append(f"GATE F [additional files] the upload map sends {path} as Additional "
                                 f"file {r['n']}, but its heading {_head!r} does not match the declared "
                                 f"title {r['title']!r} (missing {_miss})")
        ext = os.path.splitext(path)[1].lower()
        if not r["fmt"].startswith("."):
            fails.append(f"GATE F [additional files] Additional file {r['n']} gives its format as "
                         f"{r['fmt']!r}; the inventory states the file extension, e.g. '{ext}'")
        elif r["fmt"].lower() != ext:
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared {r['fmt']} but "
                         f"the physical upload is {ext}")
        if UPLOAD_NAMES[path] != f"Additional file {r['n']}{ext}":
            fails.append(f"GATE F [additional files] {path} is uploaded as {UPLOAD_NAMES[path]}, which "
                         f"is not 'Additional file {r['n']}{ext}'")
        if upload_row(path) not in readme_flat:
            fails.append(f"GATE F [additional files] README_SUBMISSION.md does not map {path} to "
                         f"{UPLOAD_NAMES[path]} in its upload table")
    cited = {int(x) for t in reader_texts for x in re.findall(r"Additional files? (\d+)", t)}
    if cited - set(nums):
        fails.append(f"GATE F [additional files] the text cites Additional file(s) "
                     f"{sorted(cited - set(nums))} which the inventory does not declare")
    return fails


# ------------------------------------------------------------------ deposit identifiers
def semver(s):
    """'v1.2.4' -> (1, 2, 4); None if the string is not a release tag of that form."""
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", (s or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


# The journal-facing folders. README_SUBMISSION.md and _author_todo/ are internal and legitimately
# name the previous release when they describe what is still to be done.
JOURNAL_FACING = ("01_manuscript/", "02_cover_declarations/", "03_main_figures/", "04_supplementary/",
                  "05_source_data/")
# The reference list cites the deposit as a bibliographic entry (concept DOI, no version); the text
# that cites that entry carries the release label.
BIBLIOGRAPHY = ("01_manuscript/REFERENCES_NUMBERED.md",)
# The surfaces that state code availability. Each must cite the concept DOI (and therefore, by the
# rule below, name the cited release).
DOI_SURFACES = ("01_manuscript/METHODS.md", "01_manuscript/CKM_Paper4_manuscript.docx",
                "02_cover_declarations/DECLARATIONS.md", "02_cover_declarations/DECLARATIONS.docx",
                "02_cover_declarations/STROBE_MR_CHECKLIST.md", "02_cover_declarations/STROBE_MR_CHECKLIST.docx",
                "02_cover_declarations/COVER_LETTER.md", "02_cover_declarations/COVER_LETTER.docx")
# Any release-shaped label ("v1.2.3", however introduced), and the words that mark a label as naming the
# deposit rather than a software version (2026-09-28).
_VTOKEN_RX = re.compile(r"(?<![\w.])[vV](\d+\.\d+\.\d+)(?![\w.]*\d)")
_DEPOSIT_CONTEXT_RX = re.compile(r"zenodo|release|deposit|archiv|github|repositor|\btag\b|\bdoi\b", re.I)
# A link to a Zenodo record page, in any of the forms Zenodo serves.
_ZREC_RX = re.compile(r"zenodo\.org/(?:records?|deposit|uploads)/(\d+)", re.I)


def check_deposit_ids(surfaces, dep):
    """Gate F35 over {package-relative path: text}. dep is manifest/DEPOSIT.json."""
    fails = []
    concept, vdoi, repo = dep["concept_doi"], dep["version_doi"], dep["repository_url"]
    cited, released = dep.get("cited_version"), dep.get("version")
    s_cited, s_rel = semver(cited), semver(released)
    # The VERSION records under the concept record (re-derived from the Zenodo API into DEPOSIT.json).
    # A link to any of them pins one release, exactly as a version DOI does.
    vrec = dict(dep.get("released_version_records") or {})
    if not vrec:
        fails.append("GATE F [deposit ids] manifest/DEPOSIT.json has no released_version_records; links "
                     "to a Zenodo version record cannot be checked")
    else:
        if vrec.get(released) != vdoi.rsplit(".", 1)[-1]:
            fails.append(f"GATE F [deposit ids] released_version_records[{released!r}] is "
                         f"{vrec.get(released)!r}, but version_doi {vdoi} is record {vdoi.rsplit('.', 1)[-1]}")
        if any(semver(v) is None for v in vrec) or max(vrec, key=lambda v: semver(v) or (0,)) != released:
            fails.append(f"GATE F [deposit ids] released_version_records {sorted(vrec)} do not end at the "
                         f"latest released version {released}")
    version_ids = set(vrec.values()) | {vdoi.rsplit(".", 1)[-1]}
    known_versions = set(vrec) | ({released} if released else set())
    if s_cited is None:
        fails.append(f"GATE F [deposit ids] manifest/DEPOSIT.json cited_version {cited!r} is not a "
                     f"release tag of the form vX.Y.Z")
    if s_rel is None:
        fails.append(f"GATE F [deposit ids] manifest/DEPOSIT.json version {released!r} is not a "
                     f"release tag of the form vX.Y.Z")
    if s_cited and s_rel and s_cited < s_rel:
        fails.append(f"GATE F [deposit ids] cited_version {cited} is older than the latest released "
                     f"version {released}; the statements would name an older archive")
    seen_doi = 0
    for k, txt in surfaces.items():
        flat = " ".join((txt or "").split())
        if "prior to publication" in flat:
            fails.append(f"GATE F [deposit ids] {k} still ships the interim 'prior to publication' "
                         f"placeholder")
        if vdoi in flat:
            fails.append(f"GATE F [deposit ids] {k} cites the VERSION DOI {vdoi}; cite the concept DOI "
                         f"{concept}")
        for m in re.finditer(r"10\.5281/zenodo\.(\d+)", flat):
            seen_doi += 1
            if m.group(0) != concept:
                fails.append(f"GATE F [deposit ids] {k} cites {m.group(0)}, which is not this deposit's "
                             f"concept DOI {concept}")
        for m in re.finditer(r"https?://github\.com/[\w.-]+/[\w.-]+", flat):
            if m.group(0).rstrip(".") != repo:
                fails.append(f"GATE F [deposit ids] {k} links {m.group(0)}; the deposit is {repo}")
        for m in _ZREC_RX.finditer(flat):
            if m.group(1) in version_ids:
                fails.append(f"GATE F [deposit ids] {k} links the Zenodo VERSION record {m.group(1)}; cite "
                             f"the concept DOI {concept}")
        if not k.startswith(JOURNAL_FACING):
            continue
        # Every release-shaped label on a journal-facing surface: a released deposit version other than
        # the cited one fails wherever it stands; any other label fails when the words around it are
        # about the deposit (so "R package v0.9.0" in a Methods sentence is not mistaken for it).
        for m in _VTOKEN_RX.finditer(flat):
            tok = "v" + m.group(1)
            if tok == cited:
                continue
            ctx = flat[max(0, m.start() - 80):m.end() + 40]
            if tok in known_versions or _DEPOSIT_CONTEXT_RX.search(ctx):
                lab = "release " + tok if re.search(r"release\s*$", flat[max(0, m.start() - 12):m.start()], re.I) else tok
                fails.append(f"GATE F [deposit ids] {k} names {lab} ('... {' '.join(ctx.split())} ...'); "
                             f"manifest/DEPOSIT.json cited_version is {cited}")
        if (concept in flat and k not in BIBLIOGRAPHY and cited
                and not re.search(rf"\brelease\s+{re.escape(cited)}\b", flat, re.I)):
            fails.append(f"GATE F [deposit ids] {k} cites the concept DOI but does not name release "
                         f"{cited}")
    for k in DOI_SURFACES:
        if k not in surfaces:
            fails.append(f"GATE F [deposit ids] {k} was not read; the code-availability rule cannot run")
        elif concept not in " ".join((surfaces[k] or "").split()):
            fails.append(f"GATE F [deposit ids] {k} does not cite the concept DOI {concept}")
    if seen_doi == 0:
        fails.append("GATE F [deposit ids] no shipped surface cites the Zenodo DOI; the "
                     "code-availability statement was removed rather than filled")
    return fails


# ------------------------------------------------------------------ controlled-access per-variant data
# A per-variant file derived from a controlled-access cohort (TPMI, Taiwan Biobank, KoGES, Biobank Japan)
# is deposited only when listed here: file name -> who confirmed that the cohort's terms allow
# redistribution, when, and on what basis. build_repo.py refuses any other; verify_repo.py fails on any
# other (2026-09-28). Both find such files with per_variant_controlled() below, so they apply the same
# list with the same detection.
PER_VARIANT_CONFIRMED = {
    "koges_dm_bmi_persnp_wald.csv":
        "the same nine per-SNP Wald ratios and SEs, at 3 dp, as the v4.6 source data, already public in "
        "deposit v1.2.3; deposit confirmed by the corresponding author (2026-09-28)",
}
CONTROLLED_COHORT_RX = re.compile(r"tpmi|taiwan|koges|biobank[ _]japan", re.I)
PER_VARIANT_COL_RX = re.compile(r"^(snp|rsid|variant|marker)$", re.I)


def per_variant_controlled(path):
    """True when a .csv/.tsv file has a per-variant column in its header (SNP, rsid, variant, marker) and
    names a controlled-access cohort in its file name or anywhere in its body (2026-09-28). The file name
    counts because koges_dm_bmi_persnp_wald.csv holds only rsIDs and ratios. Other file types: False."""
    import csv
    import io
    if not path.lower().endswith((".csv", ".tsv")):
        return False
    with io.open(path, encoding="utf-8", errors="replace", newline="") as fh:
        text = fh.read()
    hdr = next(csv.reader(io.StringIO(text)), [])
    return (any(PER_VARIANT_COL_RX.match(h.strip()) for h in hdr)
            and bool(CONTROLLED_COHORT_RX.search(os.path.basename(path)) or CONTROLLED_COHORT_RX.search(text)))


# ------------------------------------------------------------------ Taiwan Biobank comparator
# False leaves the Taiwan Biobank waist comparator out of this version: out of the deposit and the package
# README (see build_repo.py and build_submission_v1.py for exactly what it controls). True restores it.
# The figure, workbook and summary builders import INCLUDE_TWB from here; twb_switch_mismatches() makes
# every builder refuse if any of them defines a value that disagrees with this one.
INCLUDE_TWB = False
TWB_ONLY_SCRIPTS = ("30_koges_dm_to_twb_waist.py", "30b_twb_edge_mr.R")
# The comparator's edge label as it appears in derived data (text summary, panel CSV, workbook).
TWB_EDGE_RX = re.compile(r"KoGES[-_ ]?DM\s*(?:->|→)\s*TWB[-_ ]?Waist", re.I)
# Any mention of the cohort in derived data: its abbreviation as a label, or its name.
# (2026-09-28) The name allows any run of whitespace (line breaks and non-breaking spaces included),
# underscores, hyphens and dashes (ASCII, soft, U+2010/U+2011, en, em), zero-width characters, a byte-order
# mark or Markdown emphasis ('*') between the two words: the pattern allowed one space, '_' or '-', so a
# hard-wrapped "Taiwan\nBiobank" or an NBSP hid a mention.
TWB_ANY_RX = re.compile(r"(?<![A-Za-z])TWB(?![a-z])"
                        r"|Taiwan[\s_*\-\u00ad\u2010\u2011\u2013\u2014\u200b-\u200d\u2060\ufeff]*Biobank", re.I)
_TWB_DEF_RX = re.compile(r"^[ \t]*INCLUDE_TWB[ \t]*(?:=|<-)[ \t]*(\S+)", re.M)


def twb_switch_mismatches(base):
    """Every INCLUDE_TWB definition in the build tree's scripts/ and figures/ (other than this file) must
    be this module's value, as a literal or imported from here. Found by scanning, not from a list, so a
    new site is covered too. Returns problem strings; empty means the switch is consistent."""
    import glob
    want, probs, sites = INCLUDE_TWB, [], 0
    for p in sorted(glob.glob(os.path.join(base, "scripts", "*.py")) + glob.glob(os.path.join(base, "scripts", "*.R"))
                    + glob.glob(os.path.join(base, "figures", "*.py")) + glob.glob(os.path.join(base, "figures", "*.R"))):
        if os.path.basename(p) == "lib_package.py" or os.path.basename(p).startswith("_"):
            continue
        with open(p, encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        for m in _TWB_DEF_RX.finditer(src):
            sites += 1
            rhs = m.group(1).rstrip(";")
            rel = os.path.relpath(p, base).replace("\\", "/")
            if rhs.endswith(".INCLUDE_TWB") or rhs.endswith("$INCLUDE_TWB"):
                continue                                         # read from this module
            val = {"True": True, "TRUE": True, "False": False, "FALSE": False}.get(rhs)
            if val is None:
                probs.append(f"{rel}: INCLUDE_TWB is set from {rhs!r}, which is neither a literal nor "
                             f"lib_package.INCLUDE_TWB")
            elif val != want:
                probs.append(f"{rel}: INCLUDE_TWB = {rhs}, but lib_package.INCLUDE_TWB = {want}")
    return probs
