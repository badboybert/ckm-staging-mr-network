# -*- coding: utf-8 -*-
"""Mutation-test ladder for verify_rebuttal_r7.py.

For each rung, inject ONE defect -- the one a named check exists to catch -- into a THROW-AWAY COPY of
the package, the archive, the letter, the deposit clone or (for inputs the verifier cannot redirect) a
mirror of the build tree, run verify_rebuttal_r7.py on the copy, and assert that THE CHECK THE RUNG
NAMES goes red. "Something failed" is not a trip: the label must match exactly, section prefix and text.

Disciplines (inherited from the r5/r6 ladders, plus the ones this round needed):
  * EVERY MUTATION TARGET IS ASSERTED UNIQUE (or its declared count) BEFORE it is replaced. A target
    that is gone, or ambiguous, makes the rung REFUSE loudly -- a stale test must never read as a
    broken gate (a MISS) or as a working one.
  * EVERY LABEL IS VALIDATED against the verifier's own output before any rung runs; a rung naming a
    check the verifier no longer prints is REFUSED, never silently "missed".
  * CONTROL RUNGS: the unmutated copy is run first (fast mode, full mode, mirror). The control must be
    green. If the real artifact is already red on some check, that is reported as a CONTROL FAILURE
    (a real defect), every rung naming that check is UNTESTABLE, and the ladder exits non-zero.
  * A crash of the verifier is not a trip (fail-closed is not the named check firing).
  * NOTHING OUTSIDE THE SCRATCH COPY IS WRITTEN: every write is guarded to lie under the temp folder,
    every touched file is restored from the real source after its rung and re-verified by md5, and the
    whole copy is compared with the real sources at the end.

Modes:
  fast    CKM_R7_SKIP_RERUN=1 (Word and the sandbox re-runs are skipped); CKM_R7_PKG/LETTER/REPO -> copies
  slow    the full verifier (Microsoft Word on copies of the .docx, sandbox re-runs), same overrides
  mirror  a copy of the verifier whose ROOT literal alone is rewritten to a mirror of the build tree
          (scripts/, results/, manifest/, figures/, the R6 letter, the review and the previous package),
          for checks whose inputs have no environment override; SKIP_RERUN=1. A mirror control asserts
          the unmutated mirror reproduces the fast control exactly.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r7_mutations.py [--fast] [--dry] [--only <text>]
      --fast  skip the slow (Word / sandbox) rungs        --dry  apply and restore every mutation only
      --only  run only rungs whose label contains <text>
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

import io, os, re, sys, json, glob, stat, shutil, zipfile, hashlib, tempfile, subprocess, time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                # noqa: E402
import docx                                                                 # noqa: E402
import fitz                                                                 # noqa: E402

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
VERIFIER = os.path.join(SCR, "verify_rebuttal_r7.py")
ARGV = sys.argv[1:]
FAST_ONLY, DRY = "--fast" in ARGV, "--dry" in ARGV
ONLY = ARGV[ARGV.index("--only") + 1] if "--only" in ARGV else None
T0 = time.time()


class Refuse(Exception):
    """A mutation that cannot be expressed on the current artifact (target gone / not unique)."""


def rtext(p):
    with io.open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def md5f(p):
    with open(p, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


# ---- identities, derived exactly as the verifier derives them (never typed) ----------------------
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', rtext(os.path.join(SCR, "build_submission_v1.py")),
                        flags=re.M).group(1)
R_PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
R_ZIP = os.path.join(ROOT, f"CKM_Paper4_submission_package_{PKG_VERSION}.zip")
R_LETTER = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R7.md")
R_REPO = os.path.join(ROOT, "repo")
_rv = glob.glob(os.path.join(ROOT, "CKM_Paper4_round7_biological_clinical_presubmission_review_*.docx"))
assert len(_rv) == 1, f"expected exactly one round-7 biological/clinical review, found {_rv}"
R_REVIEW = _rv[0]
_rd = docx.Document(R_REVIEW)
REV_TXT = "\n".join([p.text for p in _rd.paragraphs] + [c.text for t in _rd.tables for r in t.rows for c in r.cells])
PREV_VERSION = re.search(r"Package reviewed:\s*CKM_Paper4_submission_package_(v[\d.]*\d)", REV_TXT).group(1)
R_PREV = os.path.join(ROOT, f"submission package {PREV_VERSION}")
V_OLD = re.escape(PREV_VERSION)
_LET0 = re.sub(r"<!--.*?-->", "", rtext(R_LETTER), flags=re.S)
LETN0 = norm(_LET0)
NQ = len(re.findall(r"^> (.+)$", _LET0, flags=re.M))
for _p in (R_PKG, R_ZIP, R_LETTER, R_REPO, R_PREV):
    assert os.path.exists(_p), f"missing real source {_p}"


def lfind(pat, flags=0):
    """A value read from the (pristine) letter; a pattern the letter no longer carries REFUSES."""
    m = re.search(pat, LETN0, flags)
    if not m:
        raise Refuse(f"the letter no longer carries {pat!r}")
    return m


# ---- the scratch copy ----------------------------------------------------------------------------
WORK = tempfile.mkdtemp(prefix="r7mut_")
TMP_PKG = os.path.join(WORK, os.path.basename(R_PKG))
TMP_ZIP = os.path.join(WORK, os.path.basename(R_ZIP))       # the verifier looks for it next to the package
TMP_LETTER = os.path.join(WORK, os.path.basename(R_LETTER))
TMP_REPO = os.path.join(WORK, "repo")
MIR = os.path.join(WORK, "mirror", "paper 4")
MIR_VERIFIER = os.path.join(MIR, "independent_build", "scripts", "verify_rebuttal_r7.py")
MIR_PREV = os.path.join(MIR, os.path.basename(R_PREV))


def _rm_ro(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def copy_repo():
    if os.path.exists(TMP_REPO):
        shutil.rmtree(TMP_REPO, onerror=_rm_ro)
    shutil.copytree(R_REPO, TMP_REPO, symlinks=True)


shutil.copytree(R_PKG, TMP_PKG)
shutil.copy2(R_ZIP, TMP_ZIP)
shutil.copy2(R_LETTER, TMP_LETTER)
copy_repo()
for _d in ("scripts", "results", "manifest", "figures"):
    shutil.copytree(os.path.join(BASE, _d), os.path.join(MIR, "independent_build", _d),
                    ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy2(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R6.md"), os.path.join(MIR, "independent_build"))
shutil.copy2(R_REVIEW, MIR)
shutil.copytree(R_PREV, MIR_PREV)
# Round 10: r7 now reads the v4.5 package for the two claims round 10 superseded (the R7 Figure 4 title
# quote and the Methods diff), so the mirror carries it as well, or the mirror control cannot match.
_P45 = os.path.join(ROOT, "submission package v4.5")
if os.path.isdir(_P45) and os.path.abspath(_P45) != os.path.abspath(R_PREV):
    shutil.copytree(_P45, os.path.join(MIR, "submission package v4.5"))
# 28 September 2026: r7 now reads v4.6, the last package before round 11, for every claim round 11
# superseded (the quotations, the reference list, the cover letter, Figure 2, the title page, the
# Declarations, the Additional-file table, the workbook probe), so the mirror carries it too - a missing
# copy would crash the mirror control rather than let a mirror rung read the real tree.
_P46 = os.path.join(ROOT, "submission package v4.6")
MIR_P46 = os.path.join(MIR, "submission package v4.6")
assert os.path.isdir(_P46), f"missing real source {_P46}"
shutil.copytree(_P46, MIR_P46)
# the mirror verifier: the ROOT literal, and nothing else, points at the mirror
_vsrc = rtext(VERIFIER)
_root_pat = r'^ROOT = r"' + re.escape(ROOT) + r'"\s*$'
assert len(re.findall(_root_pat, _vsrc, flags=re.M)) == 1, "the verifier's ROOT literal is not where the ladder expects it"
_vmir = re.sub(_root_pat, lambda _m: 'ROOT = r"' + MIR.replace("\\", "/") + '"', _vsrc, flags=re.M)
assert not re.search(r"Downloads[/\\]+CKM papers", _vmir), "the mirror verifier still names the real tree"
with io.open(MIR_VERIFIER, "w", encoding="utf-8", newline="") as _fh:
    _fh.write(_vmir)
print(f"verify_rebuttal_r7_mutations — {os.path.basename(R_PKG)} (previous: {PREV_VERSION}); scratch copy {WORK}")

# ---- write guard and restore -----------------------------------------------------------------------
TOUCHED = []


def _guard(p):
    ap = os.path.abspath(p)
    if not ap.startswith(os.path.abspath(WORK) + os.sep):
        raise AssertionError(f"REFUSING to write outside the scratch copy: {p}")
    if os.path.abspath(ap) == os.path.abspath(MIR_VERIFIER):
        raise AssertionError("a rung may not touch the mirror verifier")
    return ap


def _touch(p):
    ap = _guard(p)
    if ap not in TOUCHED:
        TOUCHED.append(ap)
    return ap


def source_of(ap):
    if ap == os.path.abspath(TMP_LETTER):
        return R_LETTER
    if ap == os.path.abspath(TMP_ZIP):
        return R_ZIP
    for tmp, real in ((TMP_PKG, R_PKG), (MIR, ROOT)):
        t = os.path.abspath(tmp) + os.sep
        if ap.startswith(t):
            return os.path.join(real, ap[len(t):])
    raise AssertionError(f"no real source for {ap}")


def restore_all():
    for ap in TOUCHED:
        if ap == "REPO":
            copy_repo()
            continue
        src = source_of(ap)
        if os.path.exists(src):
            shutil.copy2(src, ap)
            assert md5f(src) == md5f(ap), f"restore failed for {ap}"
        elif os.path.exists(ap):
            os.remove(ap)
        for extra in (ap + ".rw", ap + ".tmp.pdf"):
            if os.path.exists(extra):
                os.remove(extra)
    TOUCHED.clear()


def pk(rel):
    return os.path.join(TMP_PKG, *rel.split("/"))


def mp(rel):
    return os.path.join(MIR, *rel.split("/"))


PREV_M = os.path.basename(R_PREV)          # the previous package's folder name inside the mirror

# ---- text mutations ----------------------------------------------------------------------------------
def _write(p, t):
    with io.open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(t)


def _eol(s, like):
    """Give an inserted string the line endings of the file it goes into."""
    return s.replace("\r\n", "\n").replace("\n", "\r\n") if "\r\n" in like else s


def _sub(p, old, new, n=1, regex=False, flags=0):
    """Replace a target that must occur exactly n times (n=1 unless declared)."""
    if not os.path.exists(p):
        raise Refuse(f"{p} does not exist")
    _touch(p)
    t = rtext(p)
    if not regex and "\r\n" in t:                        # the shipped .md files are CRLF: match their bytes
        old, new = _eol(old, t), _eol(new, t)
    c = len(re.findall(old, t, flags)) if regex else t.count(old)
    if c != n:
        raise Refuse(f"target {old!r} occurs {c}x in {os.path.basename(p)} (declared {n})")
    t2 = re.sub(old, new, t, flags=flags) if regex else t.replace(old, new)
    if t2 == t:
        raise Refuse(f"no-op mutation {old!r} in {os.path.basename(p)}")
    _write(p, t2)


def _num(p, pat, flags=0, step=1):
    """Change the number captured by group 1 of a pattern that must match exactly once."""
    _touch(p)
    t = rtext(p)
    ms = list(re.finditer(pat, t, flags))
    if len(ms) != 1:
        raise Refuse(f"number pattern {pat!r} matches {len(ms)}x in {os.path.basename(p)}")
    g = ms[0].group(1)
    v = int(g.replace(",", "")) + step
    new = f"{v:,}" if "," in g else str(v).zfill(len(g))
    _write(p, t[:ms[0].start(1)] + new + t[ms[0].end(1):])


WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]


def _word(p, pat, flags=0):
    """Change the number-word captured by group 1 (e.g. 'three' -> 'four')."""
    _touch(p)
    t = rtext(p)
    ms = list(re.finditer(pat, t, flags))
    if len(ms) != 1 or ms[0].group(1).lower() not in WORDS:
        raise Refuse(f"number-word pattern {pat!r} matches {len(ms)}x in {os.path.basename(p)}")
    g = ms[0].group(1)
    new = WORDS[(WORDS.index(g.lower()) + 1) % len(WORDS)]
    _write(p, t[:ms[0].start(1)] + new + t[ms[0].end(1):])


def L(old, new, n=1):
    _sub(TMP_LETTER, old, new, n)


def L_num(pat, flags=0, step=1):
    _num(TMP_LETTER, pat, flags, step)


def L_re(pat, repl, flags=0):
    _sub(TMP_LETTER, pat, repl, 1, regex=True, flags=flags)


def M(rel, old, new, n=1):
    _sub(pk(rel), old, new, n)


def M_re(rel, pat, repl, n=1, flags=0):
    _sub(pk(rel), pat, repl, n, regex=True, flags=flags)


def T(path, old, new, n=1):
    _sub(path, old, new, n)


def P_append(rel, text):
    p = pk(rel)
    if not os.path.exists(p):
        raise Refuse(f"{rel} does not exist")
    _touch(p)
    t = rtext(p)
    _write(p, t + _eol(text, t))


def T_append(path, text):
    if not os.path.exists(path):
        raise Refuse(f"{path} does not exist")
    _touch(path)
    t = rtext(path)
    _write(path, t + _eol(text, t))


def P_new(rel, text):
    p = pk(rel)
    if os.path.exists(p):
        raise Refuse(f"{rel} already exists")
    _touch(p)
    _write(p, text)


def P_delete(rel):
    p = pk(rel)
    if not os.path.exists(p):
        raise Refuse(f"{rel} does not exist")
    _touch(p)
    os.remove(p)


def P_bytes_append(rel, b=b"\x00"):
    p = pk(rel)
    if not os.path.exists(p):
        raise Refuse(f"{rel} does not exist")
    _touch(p)
    with open(p, "ab") as fh:
        fh.write(b)


def P_copy_in(src, rel):
    p = pk(rel)
    if os.path.exists(p):
        raise Refuse(f"{rel} already exists")
    _touch(p)
    shutil.copy2(src, p)


# ---- zip / docx / xlsx mutations ---------------------------------------------------------------------
def _zip_rewrite(p, edit):
    _touch(p)
    with zipfile.ZipFile(p) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    tmp = p + ".rw"
    with zipfile.ZipFile(tmp, "w") as z:
        for i, data in items:
            z.writestr(i, edit(i.filename, data))
    os.replace(tmp, p)


def _xml_esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _zip_xml_sub(p, members, old, new, n=1):
    if not os.path.exists(p):
        raise Refuse(f"{p} does not exist")
    o, w = _xml_esc(old), _xml_esc(new)
    with zipfile.ZipFile(p) as z:
        c = sum(z.read(m).decode("utf-8").count(o) for m in z.namelist() if members(m))
    if c != n:
        raise Refuse(f"target {old!r} occurs {c}x inside one XML text run of {os.path.basename(p)} (declared {n})")
    _zip_rewrite(p, lambda name, data: data.decode("utf-8").replace(o, w).encode("utf-8") if members(name) else data)


def docx_sub(p, old, new, n=1):
    _zip_xml_sub(p, lambda m: m == "word/document.xml", old, new, n)


def xlsx_sub(p, old, new, n=1):
    _zip_xml_sub(p, lambda m: m.startswith("xl/worksheets/") and m.endswith(".xml") or m == "xl/sharedStrings.xml",
                 old, new, n)


def docx_blank(p):
    """A reader gone blind: the manuscript .docx replaced by a valid document with no content."""
    _touch(p)
    d = docx.Document()
    d.core_properties.author = "Bertrand Tan"
    d.add_paragraph("blank")
    d.save(p)


def docx_pagebreak_before(p, text):
    _touch(p)
    d = docx.Document(p)
    hits = [q for q in d.paragraphs if q.text.strip() == text]
    if len(hits) != 1:
        raise Refuse(f"paragraph {text!r} occurs {len(hits)}x in {os.path.basename(p)}")
    from docx.enum.text import WD_BREAK
    hits[0].insert_paragraph_before("").add_run().add_break(WD_BREAK.PAGE)
    d.save(p)


def review_drop_row(key):
    p = os.path.join(MIR, os.path.basename(R_REVIEW))
    _touch(p)
    d = docx.Document(p)
    tabs = [t for t in d.tables if [c.text for c in t.rows[0].cells][:2] == ["Location", "Original"]]
    rows = [r for t in tabs for r in t.rows if r.cells[0].text.strip() == key]
    if len(tabs) != 1 or len(rows) != 1:
        raise Refuse(f"prose-table row {key!r}: tables={len(tabs)} rows={len(rows)}")
    rows[0]._tr.getparent().remove(rows[0]._tr)
    d.save(p)


def review_cell_sub(rowkey, old, new):
    p = os.path.join(MIR, os.path.basename(R_REVIEW))
    _touch(p)
    d = docx.Document(p)
    rows = [r for t in d.tables for r in t.rows if r.cells[0].text.startswith(rowkey)]
    if len(rows) != 1 or rows[0].cells[1].text.strip() != old:
        raise Refuse(f"review row {rowkey!r}: {len(rows)} rows, cell={rows[0].cells[1].text if rows else None!r}")
    para = rows[0].cells[1].paragraphs[0]
    for r in para.runs:
        r.text = ""
    (para.runs[0] if para.runs else para.add_run("")).text = new
    d.save(p)


def zip_delete():
    _touch(TMP_ZIP)
    os.remove(TMP_ZIP)


def zip_add_member(rel, name, text):
    p = pk(rel)
    _touch(p)
    with zipfile.ZipFile(p) as z:
        if name in z.namelist():
            raise Refuse(f"{name} already in {rel}")
    with zipfile.ZipFile(p, "a") as z:
        z.writestr(name, text)


def archive_stale():
    """The archive falls behind the folder: one member (the README) differs from the shipped file."""
    with zipfile.ZipFile(TMP_ZIP) as z:
        hits = [n for n in z.namelist() if n.split("/")[-1] == "README_SUBMISSION.md"]
    if len(hits) != 1:
        raise Refuse(f"README_SUBMISSION.md occurs {len(hits)}x in the archive")
    _zip_rewrite(TMP_ZIP, lambda name, data: data + b"\n<!-- stale -->\n" if name == hits[0] else data)


def manifest_flip_md5():
    t = rtext(pk("MANIFEST_checksums.txt"))
    row = next((l for l in t.split("\n") if re.match(r"[0-9a-f]{32}\s", l)), None)
    if not row:
        raise Refuse("no manifest data row")
    h = row[:32]
    M("MANIFEST_checksums.txt", row, h[:-1] + ("0" if h[-1] != "0" else "1") + row[32:])


# ---- PDF mutations (PyMuPDF on the copy) ---------------------------------------------------------------
def _pdf_save(d, p):
    try:
        d.save(p, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
        d.close()
    except Exception:                                    # not incrementally saveable: full save, then swap
        tmp = p + ".tmp.pdf"
        d.save(tmp)
        d.close()
        os.replace(tmp, p)


def _trace(p):
    d = fitz.open(p)
    pg = d[0]
    W, H = pg.rect.width, pg.rect.height
    out = [(chr(u) if u > 0 else "", tuple(bb)) for sp in pg.get_texttrace() if sp.get("type") != 3
           for u, _g, _o, bb in sp["chars"]]
    d.close()
    return out, W, H


def pdf_add(rel, text, probe=None, fontsize=6, at=(24, 24), fontfile=None):
    p = pk(rel)
    _touch(p)
    d = fitz.open(p)
    kw = dict(fontsize=fontsize)
    if fontfile:
        kw.update(fontname="LADDERF", fontfile=fontfile)
    d[0].insert_text(fitz.Point(*at), text, **kw)
    _pdf_save(d, p)
    if (probe or text) not in pdf_text(p):
        raise Refuse(f"PDF insertion of {text!r} did not reach the text layer of {rel}")


def pdf_offpage(rel, text):
    p = pk(rel)
    _touch(p)
    d = fitz.open(p)
    W, H = d[0].rect.width, d[0].rect.height
    d[0].insert_text(fitz.Point(W - 6, H / 2), text, fontsize=8)
    _pdf_save(d, p)
    ch, W, H = _trace(p)
    if not any(bb[2] > W + 0.5 for c, bb in ch if c.strip()):
        raise Refuse(f"off-page insertion did not produce glyphs beyond the page edge in {rel}")


def pdf_invisible(rel, reps=60):
    """A text layer the page does not draw (render mode 3): pdf_text sees it, the glyph trace does not."""
    p = pk(rel)
    _touch(p)
    before = sum(1 for c in pdf_text(p) if not c.isspace())
    d = fitz.open(p)
    r = d[0].rect
    rc = d[0].insert_textbox(fitz.Rect(10, 10, r.width - 10, r.height - 10), "invisible filler text " * reps,
                             fontsize=4, render_mode=3)
    _pdf_save(d, p)
    after = sum(1 for c in pdf_text(p) if not c.isspace())
    if rc < 0 or after < before * 1.3:
        raise Refuse(f"invisible text did not take in {rel} (rc={rc}, {before}->{after})")


def pdf_flood(rel, nchars=9000):
    p = pk(rel)
    _touch(p)
    d = fitz.open(p)
    r = d[0].rect
    rc = d[0].insert_textbox(fitz.Rect(4, 4, r.width - 4, r.height - 4), "flood " * (nchars // 6 + 1), fontsize=2)
    _pdf_save(d, p)
    if rc < 0 or len(pdf_text(p)) <= 8000:
        raise Refuse(f"flood did not take in {rel} (rc={rc}, len={len(pdf_text(p))})")


def pdf_sparse(rel):
    """A near-blind text layer: a one-page PDF of the same size carrying a single short label."""
    p = pk(rel)
    _touch(p)
    d = fitz.open(p)
    W, H = d[0].rect.width, d[0].rect.height
    d.close()
    nd = fitz.open()
    nd.set_metadata({"author": "Bertrand Tan", "creator": "Bertrand Tan"})
    nd.new_page(width=W, height=H).insert_text(fitz.Point(40, 40), "Sparse figure label", fontsize=8)
    nd.save(p)
    nd.close()
    n = len(pdf_text(p))
    if not 0 < n < 200:
        raise Refuse(f"sparse PDF text length {n}")


def pdf_swap(rel, src):
    if not os.path.exists(src):
        raise Refuse(f"swap source {src} missing")
    p = pk(rel)
    if md5f(src) == md5f(p):
        raise Refuse(f"swap source is identical to {rel}")
    _touch(p)
    shutil.copy2(src, p)


def pdf_overprint_yx(rel):
    """'y = x' drawn over the offset-formula line (the Figure 4c defect), as a separate text line."""
    p = pk(rel)
    _touch(p)
    d = fitz.open(p)
    lines = [(fitz.Rect(l["bbox"]), "".join(s["text"] for s in l["spans"]))
             for b in d[0].get_text("dict")["blocks"] for l in b.get("lines", [])]
    f = [r for r, s in lines if "0.436" in s and "EAS" in s]
    if len(f) != 1:
        raise Refuse(f"offset-formula line occurs {len(f)}x in {rel}")
    r = f[0]
    d[0].insert_text(fitz.Point(r.x0 + 2, (r.y0 + r.y1) / 2 + 1.0), "y = x", fontsize=5)
    _pdf_save(d, p)
    d = fitz.open(p)
    ok = [fitz.Rect(l["bbox"]) for b in d[0].get_text("dict")["blocks"] for l in b.get("lines", [])
          if "".join(s["text"] for s in l["spans"]).strip() == "y = x" and fitz.Rect(l["bbox"]).intersects(r)]
    d.close()
    if not ok:
        raise Refuse("the inserted 'y = x' did not form its own line over the formula")


# ---- deposit-clone mutations (git on the COPY only) ---------------------------------------------------
def _repo_touch():
    _guard(os.path.join(TMP_REPO, "x"))
    if "REPO" not in TOUCHED:
        TOUCHED.append("REPO")


def rp(rel):
    return os.path.join(TMP_REPO, *rel.split("/"))


def repo_new(rel, text):
    _repo_touch()
    if os.path.exists(rp(rel)):
        raise Refuse(f"repo {rel} already exists")
    _write(rp(rel), text)


def repo_append(rel, text):
    _repo_touch()
    _write(rp(rel), rtext(rp(rel)) + text)


def repo_sub(rel, pat, repl, flags=0):
    _repo_touch()
    t = rtext(rp(rel))
    if len(re.findall(pat, t, flags)) != 1:
        raise Refuse(f"repo {rel}: pattern {pat!r} matches {len(re.findall(pat, t, flags))}x")
    _write(rp(rel), re.sub(pat, repl, t, flags=flags))


def git_copy(*args, binary=False):
    _repo_touch()
    r = subprocess.run(["git", "-C", TMP_REPO, "-c", "user.name=r7-ladder", "-c", "user.email=r7-ladder@invalid"]
                       + list(args), capture_output=True)
    if r.returncode != 0:
        raise Refuse(f"git {' '.join(args)} failed on the copy: {r.stderr.decode('utf-8', 'replace')[:200]}")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def letter_tag():
    return lfind(r"so tag (v[\d.]*\d) tracks no file there").group(1)


def repo_commit_data_under_tag():
    """The defect the tag check exists for: a tag whose tree tracks a panel-data file."""
    tag = letter_tag()
    # 1 October 2026: since release v1.2.4 the deposit's HEAD tracks the panel data, so there is nothing to commit;
    # pointing the letter's tag at that HEAD is the defect. A deposit tracking none still gets one file committed.
    if not git_copy("ls-files", "code/figures/data").split():
        f = sorted(os.listdir(rp("code/figures/data")))[0]
        git_copy("add", "-f", "code/figures/data/" + f)
        git_copy("commit", "-q", "-m", "ladder: track one panel-data file")
    git_copy("tag", "-f", tag)


def repo_revert_to_tag(rel):
    data = git_copy("show", f"{letter_tag()}:{rel}", binary=True)
    with open(rp(rel), "rb") as fh:
        if fh.read() == data:
            raise Refuse(f"{rel} already equals the tag's version")
    with open(rp(rel), "wb") as fh:
        fh.write(data)


def repo_zenodo_claim(sentence):
    _repo_touch()
    j = json.loads(rtext(rp(".zenodo.json")))
    j["description"] = j["description"] + " " + sentence
    _write(rp(".zenodo.json"), json.dumps(j, ensure_ascii=False, indent=2) + "\n")


# ---- derived targets (read from the pristine letter / review at run time, never typed) -----------------
def cf():
    return json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))


RETIRED = "The core cascade replicated with no overlap"   # a review-quoted phrase no other named check reads


def inject_retired():
    prev_md = "\n".join(rtext(p) for p in glob.glob(os.path.join(R_PREV, "**", "*.md"), recursive=True))
    cur_md = "\n".join(rtext(p) for p in glob.glob(os.path.join(R_PKG, "**", "*.md"), recursive=True))
    if RETIRED not in REV_TXT or RETIRED.lower() not in prev_md.lower() or RETIRED.lower() in cur_md.lower():
        raise Refuse(f"{RETIRED!r} is no longer a review-quoted phrase present in {PREV_VERSION} and absent now")
    P_append("05_source_data/SOURCE_DATA_MANIFEST.md", f"\n{RETIRED}.\n")


def s7_sentence():
    return lfind(r'the S7 legend sentence "([^"]+)" is removed').group(1)


def stale_fig1_p():
    g = lfind(r"the no-stage-3 bar printed P = ([\d.]+ × 10⁻[⁰¹²³⁴⁵⁶⁷⁸⁹]+)").group(1)
    return g.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-"))


def cover_date():
    return lfind(r"dated ([A-Z][a-z]+ \d{1,2}, \d{4})").group(1)


def abstract_limit():
    return lfind(r"limit (\d+)\);").group(1)


def prev_scrub(phrase, repl):
    """Remove a phrase from every surface of the previous package that carries it (mirror only)."""
    n = 0
    for p in glob.glob(os.path.join(MIR_PREV, "**", "*"), recursive=True):
        if p.endswith(".md") and phrase in rtext(p):
            T(p, phrase, repl, rtext(p).count(phrase))
            n += 1
        elif p.endswith(".docx"):
            with zipfile.ZipFile(p) as z:
                c = z.read("word/document.xml").decode("utf-8").count(phrase)
            if c:
                docx_sub(p, phrase, repl, c)
                n += 1
    if not n:
        raise Refuse(f"{phrase!r} not found in the mirrored {PREV_VERSION}")


MS_DOCX = "01_manuscript/CKM_Paper4_manuscript.docx"
FIG = "03_main_figures/"
SUP = "04_supplementary/"
TIMES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "times.ttf")

# ---- the ladder: (named check, mode, defect injected, apply) ------------------------------------------
# Labels are the verifier's own, with {PREV}/{PKGV}/{NQ} resolved at run time.
MUT = [
    # ================= §0 liveness =================
    ("§0 the package was fully read: every text-bearing file the letter counts was opened", "fast",
     "a text-bearing file the letter does not count", lambda: P_new(SUP + "STRAY_NOTES.txt", "uncounted\n")),
    ("§0 every package file is either read as text or classified as binary (png/zip/lock)", "fast",
     "a file type the reader neither reads nor classifies", lambda: P_new(FIG + "Figure1.svg", "<svg/>\n")),
    ("§0 the docx reader recovered real content (manuscript .docx carries the Additional-file table)", "fast",
     "the manuscript .docx reads as an empty document", lambda: docx_blank(pk(MS_DOCX))),
    # 28 September 2026: round 11 removed the workbook's only "Waist circumference" (the Taiwan Biobank S1
    # row); the probe and the rungs that used that cell as an injection anchor now use "CKDGen (Wuttke)".
    ("§0 the xlsx reader recovered real content", "fast",
     "the workbook's liveness string is gone",
     lambda: xlsx_sub(pk(SUP + "Supplementary_Tables.xlsx"), "CKDGen (Wuttke)", "CKDGen (W.)")),
    ("§0 all 12 figure PDFs read, each in the plausible 200–8,000 char band", "fast",
     "near-blind reader: a figure PDF with a 19-character text layer", lambda: pdf_sparse(SUP + "SupplFig7.pdf")),
    ("§0 all 12 figure PDFs read, each in the plausible 200–8,000 char band", "fast",
     "flooded reader: a figure PDF with >8,000 characters", lambda: pdf_flood(SUP + "SupplFig7.pdf")),
    ("§0 the previous package was read as fully (so its phrases can prove the absence checks live)", "mirror",
     "the previous package's Conclusions no longer carry the retired phrase",
     lambda: T(mp(f"{PREV_M}/01_manuscript/CONCLUSIONS.md"), "East-Asian-underpowered", "East-Asian-limited")),
    # 28 September 2026: the verifier now reads v4.6 as a frozen baseline; this rung edits the mirror's copy.
    ("§0 the frozen v4.6 package, read for the claims round 11 superseded, matches its own manifest", "mirror",
     "a file of the frozen v4.6 package changed after it shipped",
     lambda: T_append(mp("submission package v4.6/README_SUBMISSION.md"), "\n<!-- edited after shipping -->\n")),
    ("§0 the review was read: 8 mandatory items and a 19-row prose table", "mirror",
     "one prose-table row missing from the review", lambda: review_drop_row("Introduction, final paragraph")),
    ("§0 the letter was parsed (sections 1–9 and at least ten blockquotes)", "fast",
     "section 9's heading unparseable", lambda: L("## 9. What remains", "## 9 What remains")),
    ("§0 the letter names the package the review actually reviewed", "fast",
     "letter names the wrong reviewed package", lambda: L(f"review of package {PREV_VERSION}", "review of package v0.0")),
    ("§0 the glyph trace and pdf_text agree on every figure PDF (non-space chars within 15%)", "fast",
     "an invisible text layer only one reader sees", lambda: pdf_invisible(SUP + "SupplFig3.pdf")),
    # ================= §1 headline numbers =================
    ("§1 Abstract words = CANONICAL_FACTS abstract_full_words", "fast", "letter abstract count +1",
     lambda: L_num(r"Abstract \*\*([\d,]+)\*\* words")),
    ("§1 an independent recount of the SHIPPED ABSTRACT.md gives the same full-abstract count", "fast",
     "one word added to the shipped abstract", lambda: M("01_manuscript/ABSTRACT.md", "graph-level portability is uncertain",
                                                         "graph-level portability is still uncertain")),
    ("§1 the package convention does drop standalone '=' and '×' (derive_facts.OPERATORS)", "mirror",
     "'×' dropped from derive_facts.OPERATORS",
     lambda: _sub(mp("independent_build/scripts/derive_facts.py"), r'^(OPERATORS\s*=\s*\{"=", )"×", ', r"\1",
                  1, regex=True, flags=re.M)),
    ("§1 the abstract limit the letter quotes is the one the shipped Abstract heading states", "fast",
     "the shipped Abstract heading states another limit",
     lambda: M("01_manuscript/ABSTRACT.md", abstract_limit() + "-word limit", "300-word limit")),
    ("§1 main-text words = CANONICAL_FACTS", "fast", "letter main-text count +1",
     lambda: L_num(r"main text \*\*([\d,]+)\*\* words")),
    ("§1 Introduction words = CANONICAL_FACTS", "fast", "letter Introduction count +1",
     lambda: L_num(r"\(Introduction ([\d,]+), Methods")),
    ("§1 Methods words = CANONICAL_FACTS", "fast", "letter Methods count +1", lambda: L_num(r", Methods ([\d,]+), Results")),
    ("§1 Results words = CANONICAL_FACTS", "fast", "letter Results count +1", lambda: L_num(r"Results ([\d,]+), Discussion")),
    ("§1 Discussion words = CANONICAL_FACTS", "fast", "letter Discussion count +1",
     lambda: L_num(r", Discussion ([\d,]+), Conclusions")),
    ("§1 Conclusions words = CANONICAL_FACTS", "fast", "letter Conclusions count +1",
     lambda: L_num(r", Conclusions ([\d,]+)\);")),
    ("§1 Introduction: an independent recount of the SHIPPED section agrees", "fast",
     "one word added to the SHIPPED Introduction section",
     lambda: P_append("01_manuscript/INTRODUCTION.md", "\nextra\n")),
    ("§1 Methods: an independent recount of the SHIPPED section agrees", "fast",
     "one word added to the SHIPPED Methods section",
     lambda: P_append("01_manuscript/METHODS.md", "\nextra\n")),
    ("§1 Results: an independent recount of the SHIPPED section agrees", "fast",
     "one word added to the SHIPPED Results section",
     lambda: M("01_manuscript/RESULTS.md",
               "The dominant biological pattern was adiposity-centred",
               "The dominant biological pattern was clearly adiposity-centred")),
    ("§1 Discussion: an independent recount of the SHIPPED section agrees", "fast",
     "one word added to the SHIPPED Discussion section",
     lambda: P_append("01_manuscript/DISCUSSION.md", "\nextra\n")),
    ("§1 Conclusions: an independent recount of the SHIPPED section agrees", "fast",
     "one word added to the SHIPPED Conclusions section",
     lambda: P_append("01_manuscript/CONCLUSIONS.md", "\nextra\n")),
    ("§1 4 main figures / 25 panels: letter = CANONICAL_FACTS = shipped legends = shipped files", "fast",
     "a main-figure PNG missing from the package", lambda: P_delete(FIG + "Figure4.png")),
    ("§1 7 supplementary figures: letter = CANONICAL_FACTS = shipped legends = shipped files", "fast",
     "letter supplementary-figure count +1", lambda: L_num(r"(\d+) supplementary figures;")),
    ("§1 S1–S22 across 28 table worksheets of 29 sheets: letter = CANONICAL_FACTS = the shipped workbook",
     "fast", "letter table-worksheet count -1",
     lambda: L_num(r"across (\d+) table worksheets", step=-1)),
    ("§1 reference count = CANONICAL_FACTS", "fast", "letter reference count -1",
     lambda: L_num(r"\*\*(\d+) references\*\*", step=-1)),
    ("§1 the shipped reference list carries exactly that many entries, numbered 1..N", "fast",
     "a duplicated reference number", lambda: M_re("01_manuscript/REFERENCES_NUMBERED.md", r"^18\. ", "17. ", flags=re.M)),
    # ================= §Q quotations =================
    # 28 September 2026: the Introduction quotation these two rungs mutated is superseded by round 11 (dated
    # note in the letter), so they now mutate a quotation that still ships - the Results kidney opener - and
    # two new rungs cover the superseded-quotation check. The first two labels were reworded the same day so
    # they no longer read as if all {NQ} quotations were checked (the verifier checks those without a note).
    ("§Q of the letter's {NQ} '> ' quotations, each one not dated superseded occurs verbatim in a "
     "shipped 01_manuscript/ or 02_cover_declarations/ .md", "fast", "a letter quotation drifts from the shipped text",
     lambda: L("> The blood-pressure–kidney contrast seen against Biobank Japan attenuated",
               "> The blood-pressure–kidney contrast seen against Biobank Japan weakened")),
    ("§Q each quotation not dated superseded also reaches a shipped .docx (the representation the journal reads)", "fast",
     "the manuscript .docx twin diverges from the .md",
     lambda: docx_sub(pk(MS_DOCX), "attenuated when a better-powered East Asian kidney outcome",
                      "attenuated once a better-powered East Asian kidney outcome")),
    ("§Q each quotation dated superseded (28 September 2026) was verbatim in v4.6 (.md and .docx), ships nowhere "
     "now, and the successor its note quotes ships in a .md and a .docx", "fast",
     "the retired R7 wording is back in the shipped Introduction",
     lambda: M("01_manuscript/INTRODUCTION.md", "A clinically important question is whether",
               "The clinically decisive question is whether")),
    ("§Q each quotation dated superseded (28 September 2026) was verbatim in v4.6 (.md and .docx), ships nowhere "
     "now, and the successor its note quotes ships in a .md and a .docx", "fast",
     "the successor drifts in the manuscript .docx only",
     lambda: docx_sub(pk(MS_DOCX), "A clinically important question", "A clinically relevant question")),
    # ================= §2 mandatory corrections =================
    ("§2 eight items, 1–8, as the review numbers them; 7 Done and item 5 Declined, as the summary says", "fast",
     "a second item marked Declined", lambda: L("by HERMES. Done.**", "by HERMES. Declined.**")),
    ("§2 item 1: the Conclusions carry the quoted SBP→CKD sentence", "fast", "the Conclusions sentence drifts",
     lambda: M("01_manuscript/CONCLUSIONS.md", "in Europeans and in the larger Taiwanese", "in Europeans and in the large Taiwanese")),
    ("§2 item 1: the adapted clause is in the Conclusions, and without 'earlier'", "fast",
     "'earlier' re-inserted", lambda: M("01_manuscript/CONCLUSIONS.md", "the Biobank Japan null is most consistent",
                                        "the earlier Biobank Japan null is most consistent")),
    ("§2 item 1: the Conclusions run mechanism, then staging bound, then East Asian findings", "fast",
     "SBP→CKD moved ahead of the staging bound", lambda: M("01_manuscript/CONCLUSIONS.md", "For T2D, by contrast,",
                                                           "For T2D and SBP→CKD, by contrast,")),
    ("§2 items 1–2: 'European-supported' is in no shipped file (and was in {PREV})", "fast",
     "retired phrase in a source-data CSV", lambda: P_append("05_source_data/fig2_mediation.csv", "European-supported\n")),
    ("§2 items 1–2: 'East-Asian-underpowered' is in no shipped file (and was in {PREV})", "fast",
     "retired phrase in the supplementary .docx only",
     lambda: docx_sub(pk(SUP + "SUPPLEMENTARY_INFORMATION.docx"), "Supplementary Figure S7 | The atherogenic lipoprotein axis.",
                      "Supplementary Figure S7 | The atherogenic lipoprotein axis. East-Asian-underpowered.")),
    ("§2 item 2: STROBE-MR row 17 carries the quoted generalisability statement", "fast", "STROBE row 17 drifts",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "with no evidence of ancestry-specific effect modification",
               "with no evidence of ancestry-specific modification")),
    ("§2 item 2: the phrase the letter names is absent from every text-bearing file", "fast",
     "the named phrase in the workbook", lambda: xlsx_sub(pk(SUP + "Supplementary_Tables.xlsx"), "CKDGen (Wuttke)",
                                                         "CKDGen (Wuttke) (East-Asian-underpowered)")),
    ("§2 item 3: 'outcome size was matched' is in no shipped file", "fast", "the phrase, hard-wrapped across two lines",
     lambda: P_append("01_manuscript/ABBREVIATIONS.md", "\nIn Biobank Japan the outcome size\nwas matched to Europe.\n")),
    ("§2 item 3: 'outcome size is matched' is in no shipped file", "fast", "the present-tense phrase in a manuscript file",
     lambda: P_append("01_manuscript/ABBREVIATIONS.md", "\nOnce outcome size is matched the contrast attenuates.\n")),
    ("§2 item 3: 'outcome size was matched' was in {PREV} (the absence check is live)", "mirror",
     "the phrase scrubbed from every surface of the previous package",
     lambda: prev_scrub("outcome size was matched", "outcome sizes differed")),
    ("§2 item 3: 'reverses' survives nowhere in the manuscript or front matter, and 'contrast reverses' nowhere at all "
     "(it was in the renal sentence of {PREV})", "fast", "'reverses' in a manuscript file",
     lambda: P_append("01_manuscript/ABBREVIATIONS.md", "\nThe sign reverses in East Asians.\n")),
    ("§2 item 3: the Abstract carries the quoted Taiwanese-outcome clause", "fast", "the Abstract clause drifts",
     lambda: M("01_manuscript/ABSTRACT.md", "Taiwanese outcome, in East Asians", "Taiwanese outcome in East Asians")),
    ("§2 item 3: the Results kidney subsection OPENS with the quoted sentence", "fast", "a sentence put ahead of it",
     lambda: M("01_manuscript/RESULTS.md", "The blood-pressure–kidney contrast seen against Biobank Japan",
               "Kidney findings follow. The blood-pressure–kidney contrast seen against Biobank Japan")),
    ("§2 item 3: the case counts are renal_contrast.csv's (EUR / BBJ / both Taiwanese designs)", "fast",
     "letter Taiwanese case count +1", lambda: L_num(r"([\d,]+) Taiwanese\)")),
    ("§2 item 3: the Results state all three case counts", "fast", "the European case count dropped from Results",
     lambda: M("01_manuscript/RESULTS.md", "41,395 cases", "many cases")),
    ("§2 item 3: no shipped sentence that states a kidney case count calls it 'matched'", "fast",
     "a case-count sentence calls the outcome matched",
     lambda: P_append("01_manuscript/ABBREVIATIONS.md", "\nThe 25,906-case outcome was matched to the European one.\n")),
    ("§2 item 4: S6 draws the new axis title (glyph trace and pdf_text agree)", "fast", "the stale S6 ships",
     lambda: pdf_swap(SUP + "SupplFig6.pdf", os.path.join(R_PREV, "04_supplementary", "SupplFig6.pdf"))),
    ("§2 item 4: panel b's x axis carries exactly the stated number of numeric ticks (two readers)", "fast",
     "letter tick count wrong", lambda: _word(TMP_LETTER, r"with (\w+) ticks")),
    ("§2 item 4: the {PREV} S6 drew exactly the letter's string beyond the page edge", "fast",
     "letter misquotes the off-page string", lambda: L_re(r'"(\w+)" beyond the page edge', r'"\1x" beyond the page edge')),
    ("§2 item 4: the {PKGV} S6 draws nothing beyond the page edge (legend inside the page)", "fast",
     "S6 draws a label beyond the right page edge", lambda: pdf_offpage(SUP + "SupplFig6.pdf", "Population")),
    ("§2 item 4: the S6 image embedded in the supplementary .docx is byte-identical to SupplFig6.png", "fast",
     "SupplFig6.png no longer matches the embedded image", lambda: P_bytes_append(SUP + "SupplFig6.png")),
    ("§2 item 5: Reference 4 is Zheng et al. and keeps the 2022 issue year, volume 50(6), pages, PMID", "fast",
     "Reference 4 changed to 2021", lambda: M("01_manuscript/REFERENCES_NUMBERED.md", "Int J Epidemiol. 2022;50(6)",
                                              "Int J Epidemiol. 2021;50(6)")),
    ("§2 item 5: the quoted citation string is Reference 4's own", "fast", "letter quotes another PMID",
     lambda: L_num(r"^> Int J Epidemiol\..*PMID: (\d+)\.", flags=re.M)),
    ("§2 item 5: live PubMed — CitedMedium, issue PubDate and electronic ArticleDate are the letter's", "fast",
     "letter's electronic ArticleDate off by a day", lambda: L_num(r"electronic ArticleDate \d{4}-\d{2}-(\d{2})")),
    ("§2 item 5: live Crossref — published-print, published-online and issued are the letter's; "
     "volume/issue/pages match Reference 4", "fast", "letter's published-print off by a day",
     lambda: L_num(r"`published-print` \*\*\d{4}-\d{2}-(\d{2})\*\*")),
    ("§2 item 5: the DOI the letter checked is the one Reference 4 ships with", "fast", "Reference 4 ships another DOI",
     lambda: M("01_manuscript/REFERENCES_NUMBERED.md", "10.1093/ije/dyab203", "10.1093/ije/dyab204")),
    ("§2 item 5: the reviewer did report 'December 2021' (the Oxford Academic issue label)", "mirror",
     "the review never said 'December 2021'",
     lambda: docx_sub(os.path.join(MIR, os.path.basename(R_REVIEW)), "December 2021", "January 2022", n=2)),
    ("§2 item 5: round 6 declined the same Reference 4 change on the same registry evidence", "mirror",
     "the R6 letter carries different registry evidence",
     lambda: T(mp("independent_build/RESPONSE_TO_INTERNAL_REVIEW_R6.md"), "2022-01-06", "2022-01-07")),
    ("§2 item 6: the clinical-practice row holds exactly the quoted highlight", "fast", "a second highlight in the row",
     lambda: M("01_manuscript/RESEARCH_INSIGHTS.md", "therapies were not compared. |",
               "glucose-lowering not tested.<br>• A second highlight. |")),
    ("§2 item 6: the letter's character count is the highlight's true length and fits the limit", "fast",
     "letter character count +1", lambda: L_num(r"It is exactly (\d+) characters")),
    ("§2 item 6: the reviewer's suggested sentence has the character count the letter gives", "fast",
     "letter's count of the reviewer's sentence +1", lambda: L_num(r"The suggested sentence has (\d+)\.")),
    ("§2 item 6: the highlight also reaches the manuscript .docx", "fast", "the .docx highlight diverges",
     lambda: docx_sub(pk(MS_DOCX), "therapies were not compared", "glucose-lowering untested")),
    ("§2 item 6: 'bypasses' is in no shipped file (and was in {PREV})", "fast", "'bypasses' in a figure PDF",
     lambda: pdf_add(FIG + "Figure2.pdf", "BMI bypasses CAD")),
    ("§2 item 6: 'not glycaemia-directed' is in no shipped file (and was in {PREV})", "fast",
     "the retired highlight wording in the supplementary text",
     lambda: P_append(SUP + "SUPPLEMENTARY_INFORMATION.md", "\nPrevention is adiposity-directed, not glycaemia-directed.\n")),
    ("§2 item 7: 'first reported' is in no shipped file (and was in {PREV})", "fast", "'first reported' in the workbook",
     lambda: xlsx_sub(pk(SUP + "Supplementary_Tables.xlsx"), "CKDGen (Wuttke)", "CKDGen (Wuttke), first reported")),
    ("§2 item 7: the Discussion and Table 1 say 'previously reported' of HERMES", "fast", "Table 1 drops 'previously'",
     lambda: M("01_manuscript/TABLES.md", "previously reported by HERMES", "reported by HERMES")),
    ("§2 item 8: the letter's frozen version is PKG_VERSION", "fast", "letter names another frozen version",
     # Round 8b: the letter wraps between "frozen as" and the version, so the one-line literal
     # matched nothing and the rung refused. Mutate the version token itself.
     lambda: L(f"submission package {PKG_VERSION}. Seven of the eight",
               "submission package v9.9. Seven of the eight")),
    ("§2 item 8: README and the manifest header carry the frozen version", "fast", "README names another version",
     lambda: M("README_SUBMISSION.md", f"# Submission package {PKG_VERSION} ", "# Submission package v9.9 ")),
    ("§2 item 8: the archive the letter names exists next to the package, carrying the version", "fast",
     "the archive is missing", zip_delete),
    ("§2 item 8: no text-bearing file names {PREV}", "fast", "the old version named in a source-data file",
     lambda: P_append("05_source_data/SOURCE_DATA_MANIFEST.md", f"\nCarried over from package {PREV_VERSION}.\n")),
    ("§2 item 8 (stricter): nor does renv.lock or any member of Source_Data.zip", "fast",
     "the old version named inside Source_Data.zip",
     lambda: zip_add_member(SUP + "Source_Data.zip", "NOTE.txt", f"built from package {PREV_VERSION}\n")),
    ("§2 item 8: the manifest lists the letter's file count, every row matching the folder in md5 and size", "fast",
     "a manifest row's md5 no longer matches its file", manifest_flip_md5),
    ("§2 item 8: the archive holds the letter's entry count, each byte-identical to the folder; the one entry "
     "beyond the manifest rows is the manifest", "fast", "the archive's README is stale", archive_stale),
    # ================= §3 prose audit =================
    ("§3 the prose table has one row per review row, and the tally matches the summary", "fast",
     "summary tally disagrees with the table", lambda: L_num(r"\| (\d+) applied, \d+ adapted")),
    ("§3 Abstract: the 80% sentence opens 'in MVMR' and names the referent; 'in the specified model' not repeated",
     "fast", "'in the specified model' back in the Abstract",
     lambda: M("01_manuscript/ABSTRACT.md", "in MVMR, a 1-SD higher", "in the specified model, a 1-SD higher")),
    ("§3 Abstract: the T2D sentence quoted in the note is in the Abstract", "fast", "the Abstract T2D sentence drifts",
     lambda: M("01_manuscript/ABSTRACT.md", "imprecisely quantified CAD mediation", "imprecisely estimated CAD-mediated")),
    # 28 September 2026: labels follow the round-11 re-pointing; the second RI rung reverts the highlight to
    # the retired "~80%" wording, which the check must refuse.
    ("§3 Research Insights: 'bypasses' replaced by the quoted highlight (v4.6), now by its round-11 successor", "fast",
     "the highlight drifts",
     lambda: M("01_manuscript/RESEARCH_INSIGHTS.md", "was not CAD-mediated.",
               "association is not mediated through CAD.")),
    ("§3 Research Insights: 'bypasses' replaced by the quoted highlight (v4.6), now by its round-11 successor", "fast",
     "the retired '~80%' highlight is back",
     lambda: M("01_manuscript/RESEARCH_INSIGHTS.md", "an estimated 80% of the BMI–HF", "~80% of the BMI–HF")),
    ("§3 Introduction: split before 'The network comprises', the clinical question in the paragraph before "
     "(the R7 sentence through v4.6, its round-11 successor now)", "fast",
     "the two Introduction paragraphs merged", lambda: M("01_manuscript/INTRODUCTION.md", "\n\nThe network comprises",
                                                          " The network comprises")),
    ("§3 Results opening: the biology comes first and the battery is referred to Methods in one sentence", "fast",
     "a Methods sentence ahead of the biology",
     lambda: M("01_manuscript/RESULTS.md", "The dominant biological pattern was adiposity-centred",
               "Estimators are listed in Methods. The dominant biological pattern was adiposity-centred")),
    ("§3 Results: 'substantially' (not 'predominantly'); the T2D span is the independence row of the sweep", "fast",
     "'predominantly' restored", lambda: M("01_manuscript/RESULTS.md", "substantially through CAD", "predominantly through CAD")),
    ("§3 Results: the zero-overlap sentence is calibrated and every edge it lists has P < 0.05", "fast",
     "a null zero-overlap edge (SBP→CAD) listed as replicated",
     lambda: M("01_manuscript/RESULTS.md", "total-cholesterol→CAD, HbA1c→T2D", "total-cholesterol→CAD, SBP→CAD, HbA1c→T2D")),
    ("§3 'cohort-specific rather than a consistent East Asian feature' is quoted in the letter and present in the "
     "shipped section", "fast", "the shipped wording drifts",
     lambda: M("01_manuscript/RESULTS.md", "cohort-specific rather than a consistent", "cohort-specific, not a consistent")),
    ("§3 'compatible with index-event bias and residual directional pleiotropy' is quoted in the letter and present in "
     "the shipped section", "fast", "the shipped wording drifts",
     lambda: M("01_manuscript/RESULTS.md", "index-event bias and residual directional", "index-event bias or residual directional")),
    ("§3 'remained upstream' is quoted in the letter and present in the shipped section", "fast", "the shipped wording drifts",
     lambda: M("01_manuscript/DISCUSSION.md", "remained upstream", "stayed upstream")),
    ("§3 'partly through pathways other than coronary disease' is quoted in the letter and present in the shipped "
     "section", "fast", "the shipped wording drifts",
     lambda: M("01_manuscript/DISCUSSION.md", "partly through pathways other than coronary", "partly through routes other than coronary")),
    ("§3 'representing an upstream genetic determinant' is quoted in the letter and present in the shipped section",
     "fast", "the shipped wording drifts",
     lambda: M("01_manuscript/DISCUSSION.md", "an upstream genetic determinant", "an upstream genetic driver")),
    ("§3 the review-quoted wording 'single-cohort Biobank Japan artefact' is in no shipped file (and was in {PREV})",
     "fast", "the retired wording in the source-data manifest",
     lambda: P_append("05_source_data/SOURCE_DATA_MANIFEST.md", "\nBMI→CAD is a single-cohort Biobank Japan artefact.\n")),
    ("§3 the review-quoted wording 'index-event-type' is in no shipped file (and was in {PREV})", "fast",
     "the retired wording in the STROBE checklist",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "Mechanism is discussed:",
               "Mechanism is discussed (CAD→SBP is an index-event-type edge):")),
    ("§3 the review-quoted wording 'cascade intermediate' is in no shipped file (and was in {PREV})", "fast",
     "the retired wording in the workbook",
     lambda: xlsx_sub(pk(SUP + "Supplementary_Tables.xlsx"), "CKDGen (Wuttke)", "CKDGen (Wuttke) (cascade intermediate)")),
    ("§3 the review-quoted wording 'predicts that lowering body mass' is in no shipped file (and was in {PREV})", "fast",
     "the retired wording in the cover-letter .docx only",
     lambda: docx_sub(pk("02_cover_declarations/COVER_LETTER.docx"), "Dear Editors,",
                      "Dear Editors, the genetics predicts that lowering body mass helps,")),
    ("§3 the review-quoted wording 'sat upstream' is in no shipped file (and was in {PREV})", "fast",
     "'sat upstream' in the STROBE checklist",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "Mechanism is discussed:",
               "Mechanism is discussed (body mass sat upstream):")),
    ("§3 the review-quoted wording 'proximal genetic lever' is in no shipped file (and was in {PREV})", "fast",
     "'proximal genetic lever' in the manuscript .docx only",
     lambda: docx_sub(pk(MS_DOCX), "Research Insights", "Research Insights (the proximal genetic lever)")),
    ("§3 scan_claims.py does carry the retracted-claim pattern 'fully mediated', and nothing ships it", "fast",
     "'fully mediated' in the supplementary text",
     lambda: P_append(SUP + "SUPPLEMENTARY_INFORMATION.md", "\nThe effect was fully mediated.\n")),
    ("§3 Discussion ancestry paragraph opens on the organ-level message and also covers BMI→CKD", "fast",
     "the organ-level opener truncated",
     lambda: M("01_manuscript/DISCUSSION.md", "appeared shared across ancestries rather than ancestry-specific",
               "appeared shared across ancestries")),
    ("§3 Conclusions: the priorities are one sentence carrying all four", "fast", "one priority dropped",
     lambda: M("01_manuscript/CONCLUSIONS.md", "experimental interrogation", "experimental work")),
    # 28 September 2026: round 11 removed both clauses, so the old drift target is gone; the rung now puts the
    # retired glycaemic-treatment clause back into the live cover letter, which the check must refuse.
    # Re-targeted (2026-09-28): the practical-reading sentence now reads "...beyond coronary disease and
    # distinguish them from diabetes liability in the same model; therapies were not compared", so the old
    # anchor "coronary disease and give no support" occurs nowhere and the rung refused. The clause goes back
    # in at the same place, after the stem the check keeps.
    ("§3 Cover letter: both recommended wordings were in the v4.6 cover letter (HF/CAD spelled out); round 11 "
     "removed both clauses and keeps the prioritisation stem with 'therapies were not compared'", "fast",
     "the retired glycaemic-treatment clause is back in the cover letter",
     lambda: M("02_cover_declarations/COVER_LETTER.md", "coronary disease and distinguish them",
               "coronary disease, without excluding benefit from glycaemic treatment, and distinguish them")),
    ("§3 Cover letter: 'direction of travel' is gone (and was in the {PREV} cover letter)", "fast",
     "'direction of travel' in the cover-letter .docx only",
     lambda: docx_sub(pk("02_cover_declarations/COVER_LETTER.docx"), "Dear Editors,", "Dear Editors, on the same direction of travel,")),
    ("§3 Cover letter: 'rather than glycaemia, as the lever' is gone (and was in the {PREV} cover letter)", "fast",
     "the retired binary back in the cover-letter .md",
     lambda: P_append("02_cover_declarations/COVER_LETTER.md", "\nThe genetics place adiposity, rather than glycaemia, as the lever.\n")),
    # ================= §4 narrative =================
    ("§4 cardiac anchor: the CAD HFrEF>HFpEF sentence sits in the paragraph directly after the mediation split", "fast",
     "a paragraph interposed", lambda: M("01_manuscript/DISCUSSION.md", "\n\nThree further analyses bear on that route.",
                                         "\n\nA paragraph interposed here.\n\nThree further analyses bear on that route.")),
    ("§4 cardiac anchor: HFrEF > HFpEF in direction and the between-subtype P is hf_subtype_heterogeneity.csv's",
     "fast", "the shipped subtype direction is reversed against the results file",
     lambda: M("01_manuscript/DISCUSSION.md", "more strongly with HFrEF than HFpEF",
               "more strongly with HFpEF than HFrEF")),
    ("§4 the kidney pathway is carried in the Results heading, Figure 4e legend, Discussion, Abstract, Conclusions", "fast",
     "the Figure 4e legend loses the kidney wording",
     lambda: M("01_manuscript/FIGURE_LEGENDS.md", "(**e**) Both kidney-damage edges", "(**e**) Both renal-damage edges")),
    ("§4 the hedged lean-diabetes sentence is unchanged from {PREV}", "fast", "the lean-diabetes sentence edited",
     lambda: M("01_manuscript/CONCLUSIONS.md", "East Asian analyses warrants", "East Asian analyses merits")),
    ("§4 (1) the staging, MVMR and lipid subsections still open with their design sentences (unchanged)", "fast",
     "the lipid subsection's opening edited",
     lambda: M("01_manuscript/RESULTS.md", "We next evaluated the lipid fraction", "We then evaluated the lipid fraction")),
    ("§4 (2) exactly one Results/Discussion paragraph opens on a flagged term, and it is the named one", "fast",
     "a second paragraph opens on 'null battery'",
     lambda: P_append("01_manuscript/RESULTS.md", "\n\nThe null battery was stable across every estimator.\n")),
    ("§4 (5) the Figure 4 legend title is as quoted (v4.5), and its round-10 successor ships", "fast",
     "the shipped legend title drifts",
     lambda: M("01_manuscript/FIGURE_LEGENDS.md", "shared directional MR signals, uncertain topology",
               "shared directional MR signals and uncertain topology")),
    ("§4 (6) the kidney paragraph names the open question and the limitations end on the next tests", "fast",
     "the closing sentence no longer names the next tests",
     lambda: M("01_manuscript/DISCUSSION.md", "The decisive next tests", "The next tests")),
    # 28 September 2026: round 11 dropped Reference 47 (Wei, the old target) and renumbered 48-56 to 47-55;
    # the rungs now edit the live entry for Packer (52), cut the renumbered trial citation [53,54], and move
    # the renumbered Packer citation [52].
    ("§4 Reference 53 was Packer and the list unchanged from {PREV} through v4.6; round 11 dropped only Wei [47] "
     "(Taiwan Biobank) and appended only the deposit [56], so Packer is 52 (no haemodynamic source added)",
     "fast", "a live reference entry edited (Packer's pages)",
     lambda: M("01_manuscript/REFERENCES_NUMBERED.md", "2018;71(20):2360-2372", "2018;71(20):2360-2373")),
    ("§4 the two HFpEF trial references stay context: 'Those trials came first' beside them "
     "([54,55] through v4.6, renumbered by round 11)", "fast", "[53,54] cut to [53]",
     lambda: M("01_manuscript/DISCUSSION.md", "[53,54]. Those trials came first", "[53]. Those trials came first")),
    ("§4 the Packer citation follows the epicardial route only, haemodynamic load uncited (it did not in {PREV})",
     "fast", "the citation moved onto the haemodynamic route",
     lambda: M("01_manuscript/DISCUSSION.md", "remodelling [52], or haemodynamic load",
               "remodelling, or haemodynamic load [52]")),
    # ================= §5 figures =================
    ("§5 graphical abstract: the qualifier and the value print as the letter says; the old qualifier is gone", "fast",
     "the old qualifier printed in the graphical abstract",
     lambda: pdf_add(FIG + "GraphicalAbstract.pdf", "(~80% not mediated via CAD)")),
    ("§5 graphical abstract: subtitle not adopted (unchanged, no 'genetically inferred'); its title is the manuscript "
     "title's main clause", "fast", "'genetically inferred' printed in the graphical abstract",
     lambda: pdf_add(FIG + "GraphicalAbstract.pdf", "genetically inferred")),
    ("§5 Figure 1: the panel-c axis note and the legend title are as quoted", "fast", "letter misquotes the legend title",
     lambda: L("its bounded concordance with AHA staging", "its limited concordance with AHA staging")),
    # 28 September 2026: label follows the round-11 re-pointing; the added rung restores the retired legend
    # wording "(common driver)", which the check must refuse.
    ("§5 Figure 2: 'common driver' kept through v4.6 beside '~80% not via CAD'; round 11 relabels panel a "
     "'estimated ~80% not via CAD' and the legend says 'in parallel'; 'common upstream association' nowhere", "fast",
     "'common upstream association' in the supplementary text",
     lambda: P_append(SUP + "SUPPLEMENTARY_INFORMATION.md", "\nA common upstream association links the traits.\n")),
    ("§5 Figure 2: 'common driver' kept through v4.6 beside '~80% not via CAD'; round 11 relabels panel a "
     "'estimated ~80% not via CAD' and the legend says 'in parallel'; 'common upstream association' nowhere", "fast",
     "the retired '(common driver)' is back in the Figure 2 legend",
     lambda: M("01_manuscript/FIGURE_LEGENDS.md", "CAD and HF in parallel, whereas", "CAD and HF (common driver), whereas")),
    ("§5 Figure 2: the Methods use the term (as 'common upstream driver')", "fast", "the Methods lose the term",
     lambda: M("01_manuscript/METHODS.md", "common upstream driver", "common upstream cause")),
    ("§5 Figure 3: the axis reads 'MR estimate' and the CAUSE calibration panel is kept", "fast", "the stale Figure 3 ships",
     lambda: pdf_swap(FIG + "Figure3.pdf", os.path.join(R_PREV, "03_main_figures", "Figure3.pdf"))),
    ("§5 Figure1.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal effect' printed in Figure 1", lambda: pdf_add(FIG + "Figure1.pdf", "causal effect (per SD)")),
    ("§5 Figure3.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal estimate' printed in Figure 3", lambda: pdf_add(FIG + "Figure3.pdf", "Causal estimate (log-OR)")),
    ("§5 Figure4.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal estimate' printed in Figure 4", lambda: pdf_add(FIG + "Figure4.pdf", "causal estimate (per SD)")),
    ("§5 SupplFig2.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal estimate' printed in S2", lambda: pdf_add(SUP + "SupplFig2.pdf", "IVW causal estimate")),
    ("§5 SupplFig5.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal estimate' printed in S5", lambda: pdf_add(SUP + "SupplFig5.pdf", "IVW causal estimate")),
    ("§5 SupplFig6.pdf: no 'causal effect/estimate' axis text (it had one in {PREV})", "fast",
     "'causal effect' printed in S6", lambda: pdf_add(SUP + "SupplFig6.pdf", "causal effect (per SD)")),
    ("§5 S2: 'Adiposity established (strong)' and 'IVW MR estimate'; no 'causal' label left", "fast",
     "an 'X causal' label printed in S2", lambda: pdf_add(SUP + "SupplFig2.pdf", "Adiposity causal")),
    ("§5 S5 and S6 axes read as quoted", "fast", "the stale S5 ships",
     lambda: pdf_swap(SUP + "SupplFig5.pdf", os.path.join(R_PREV, "04_supplementary", "SupplFig5.pdf"))),
    ("§5/§7 the S7 revision-history sentence is gone from both SI representations (it was in {PREV})", "fast",
     "the sentence survives in the supplementary .docx only",
     lambda: docx_sub(pk(SUP + "SUPPLEMENTARY_INFORMATION.docx"), "Supplementary Figure S7 | The atherogenic lipoprotein axis.",
                      "Supplementary Figure S7 | The atherogenic lipoprotein axis. " + s7_sentence())),
    ("§5 the number of optional figure suggestions not adopted matches the introduction", "fast",
     "letter introduction miscounts the non-adopted suggestions",
     lambda: _word(TMP_LETTER, r"\((\w+) figure items,")),
    ("§5 swap: Figure 4 now draws the kidney panel and S6 the anomalies — and the reverse held before", "fast",
     "the pre-swap Figure 4 ships",
     lambda: pdf_swap(FIG + "Figure4.pdf", os.path.join(R_PREV, "03_main_figures", "Figure4.pdf"))),
    ("§5 Figure 4e prints each of renal_contrast.csv's eight P values at its printed precision", "mirror",
     "the results file's P no longer matches the figure",
     lambda: T(mp("independent_build/results/renal_contrast.csv"), "0.741939961373869", "0.0741939961373869")),
    ("§5 Figure 4e: four designs over three outcomes (renal_contrast.csv), per SD, as the legend says", "fast",
     "the legend miscounts the outcomes",
     lambda: M("01_manuscript/FIGURE_LEGENDS.md", "in four designs over three outcomes, per SD",
               "in four designs over two outcomes, per SD")),
    ("§5 swap carried through the Results callouts and the S6 legend", "fast", "a Results callout not updated",
     lambda: M("01_manuscript/RESULTS.md", "(Supplementary Figure S6a)", "(Supplementary Figure S6)")),
    ("§5 swap carried through STROBE rows 11d and 13e", "fast", "STROBE 11d not updated",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "the kidney-damage edges across ancestries",
               "the renal edges across ancestries")),
    ("§5 the source-data map lists fig5_source.csv under Figure 4, and it holds the eight kidney estimates", "fast",
     "a source-data estimate disagrees with the results file",
     lambda: M("05_source_data/fig5_source.csv", "0.298703", "0.298704")),
    ("§5 there are still four main figures", "fast", "a fifth main-figure legend",
     lambda: P_append("01_manuscript/FIGURE_LEGENDS.md", "\n\n**Figure 5 | An extra figure.** (**a**) An extra panel.\n")),
    # ================= §6 front matter =================
    ("§6 the cover letter carries the date the letter gives (.md and .docx), not the old one", "fast",
     "the cover-letter .docx carries another date",
     lambda: docx_sub(pk("02_cover_declarations/COVER_LETTER.docx"), cover_date(), "September 1, 2026")),
    # 28 September 2026: labels follow the round-11 re-pointing (unchanged through v4.6; live = v4.6 plus
    # exactly the round-11 edits); each added rung reverts one round-11 edit, which the check must refuse.
    ("§6 title page wording unchanged from {PREV} through v4.6; round 11 changed only the H1 ('Title page') and two "
     "degrees; the title itself unchanged", "fast", "a title-page heading edited",
     lambda: M("02_cover_declarations/TITLE_PAGE.md", "## Running head", "## Short title")),
    ("§6 title page wording unchanged from {PREV} through v4.6; round 11 changed only the H1 ('Title page') and two "
     "degrees; the title itself unchanged", "fast", "a round-11 degree reverted",
     lambda: M("02_cover_declarations/TITLE_PAGE.md", "Son Tung Nguyen, BS —", "Son Tung Nguyen —")),
    ("§6 Declarations unchanged from {PREV} through v4.6 (.md bytes and .docx text); round 11 changed only the ethics, "
     "data-availability (no Taiwan Biobank; software block; deposit [56]), acknowledgement and Additional-files "
     "entries", "fast", "the Declarations .docx edited",
     lambda: docx_sub(pk("02_cover_declarations/DECLARATIONS.docx"), "The authors declare no competing interests.",
                      "The authors declare competing interests.")),
    ("§6 Declarations unchanged from {PREV} through v4.6 (.md bytes and .docx text); round 11 changed only the ethics, "
     "data-availability (no Taiwan Biobank; software block; deposit [56]), acknowledgement and Additional-files "
     "entries", "fast", "the round-11 UK Biobank acknowledgement reverted",
     lambda: M("02_cover_declarations/DECLARATIONS.md", "FinnGen, UK Biobank)", "FinnGen)")),
    ("§6 the manuscript's Additional-file table is unchanged from {PREV} through v4.6; round 11 changed only the Format "
     "column (.docx/.docx/.xlsx/.zip) and the Additional file 3 worksheet count", "fast", "an Additional-file cell edited",
     lambda: docx_sub(pk(MS_DOCX), "Machine-readable per-panel source data", "Per-panel source data")),
    ("§6 the Methods changed from {PREV} only in the kidney paragraph and the two sentences the letter names",
     "mirror", "another Methods paragraph edited",
     # Round 8b: round 8 (M2) rewrote the Methods opening, retiring the blanket "two-sample" label,
     # so the old target matched nothing and this rung covered nothing.
     # The opening paragraph already differs from v4.3 (round 8 rewrote it), so editing it again
     # adds no NEW difference and the count-based check cannot see it. Edit one of the 34 paragraphs
     # that is still identical to v4.3.
     # Round 10: the check now diffs the frozen v4.5 Methods (round 10 edited the live one), so the
     # defect goes into the mirror's v4.5 copy; editing the live package no longer reaches the check.
     lambda: T(mp("submission package v4.5/01_manuscript/METHODS.md"),
               "The staging analysis carries a deliberately restricted estimand.",
               "The staging analysis carries a deliberately narrow restricted estimand.")),
    ("§6 Word: the title page is the letter's page count (previous version: its count), keywords on page 1", "slow",
     "a page break pushes the keywords to page 2",
     lambda: docx_pagebreak_before(pk("02_cover_declarations/TITLE_PAGE.docx"), "Keywords")),
    ("§6 Word: the cover letter is the letter's page count (previous version: its count)", "slow",
     "letter misstates the previous cover-letter page count",
     lambda: L_num(r"Cover letter: done\.\*\* \d+ page \(" + V_OLD + r": (\d+)\)")),
    ("§6 Word: the Research Insights heading and every table row fall on the letter's page (previous version: split as "
     "stated); no row may break", "slow", "letter misstates the previous page split",
     lambda: L_num(r"across pages (\d+)–\d+\)")),
    ("§6/§7 Word: ComputeStatistics over the four FULL-abstract paragraphs gives the letter's counts", "slow",
     "letter misstates the previous Word abstract count",
     lambda: L_num(r"over the four paragraphs \(" + V_OLD + r": (\d+)\)")),
    ("§6 Word: the paragraphs Word counted are the shipped ABSTRACT.md FULL paragraphs", "slow",
     "the .md abstract diverges from its .docx twin (same word count)",
     lambda: M("01_manuscript/ABSTRACT.md", "graph-level portability is uncertain",
               "graph-level portability is unclear")),
    # ================= §7 further corrections =================
    ("§7.1 renal_interaction.csv is reproduced by a z-test on renal_contrast.csv (all six comparisons)", "mirror",
     "an interaction P the z-test does not reproduce",
     lambda: T(mp("independent_build/results/renal_interaction.csv"), "0.9606297660776277", "0.8606297660776277")),
    ("§7.1 the European SBP per-SD value is network_ckd.csv's per-mmHg IVW × SD_SBP (14_standardise.py)", "mirror",
     "the network IVW disagrees with the kidney contrast file",
     lambda: T(mp("independent_build/results/network_ckd.csv"), "0.0145475814421114", "0.0155475814421114")),
    ("§7.1 every interaction P in the letter's table is renal_interaction.csv's at the printed precision", "fast",
     "a letter table cell wrong", lambda: L("| 0.96 |", "| 0.69 |")),
    ("§7.1 SBP→CKD: no interaction against any East Asian estimate; BMI→CKD: significant only within TPMI", "mirror",
     "the zero-overlap BMI interaction becomes significant",
     lambda: T(mp("independent_build/results/renal_interaction.csv"), "0.050373023311068285", "0.040373023311068285")),
    ("§7.1 the BMI→CKD estimates the letter quotes (BBJ, TPMI, zero-overlap; EUR) are renal_contrast.csv's", "fast",
     "a letter estimate wrong", lambda: L("+0.30 per SD) exceed", "+0.31 per SD) exceed")),
    ("§7.1 both Taiwanese designs use PheCode 585.3; Europe uses eGFR < 60", "fast", "the Results lose the PheCode",
     lambda: M("01_manuscript/RESULTS.md", "PheCode 585.3", "PheCode 585")),
    ("§7.1 {PREV} did report both as non-significant, and those were the Biobank Japan comparisons", "fast",
     "letter misquotes the previous P", lambda: L("BMI→CKD *P* = 0.15)", "BMI→CKD *P* = 0.16)")),
    ("§7.1 the Results carry the quoted BMI→CKD sentence", "fast", "the Results sentence drifts",
     lambda: M("01_manuscript/RESULTS.md", "was significant only within TPMI", "was significant within TPMI")),
    ("§7.1 the Discussion, Methods, Table 1 and Figure 4 legend report all three comparators", "fast",
     "Table 1 drops the Biobank Japan comparator",
     # Round 8b: the target went stale when Table 1 began printing the zero-overlap P at four
     # decimals (0.0504, not 0.05). The rung refused loudly rather than reporting a false MISS,
     # which is the behaviour we want; the string is corrected here.
     lambda: M("01_manuscript/TABLES.md", "against Biobank Japan, 0.0504 with zero overlap", "against BBJ, 0.0504 with zero overlap")),
    ("§7.1 STROBE item 17 reports only SBP→CKD", "fast", "BMI→CKD added to STROBE item 17",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "ancestry-specific effect modification",
               "ancestry-specific effect modification, nor for BMI→CKD")),
    ("§7.1 the Abstract's interaction P moved as stated, and is the zero-overlap comparator it sits beside", "fast",
     "letter misstates the new Abstract P", lambda: L("to 0.63, the zero-overlap", "to 0.36, the zero-overlap")),
    ("§7.1 the Abstract conclusion now says the association 'appears shared across ancestries'", "fast",
     "the Abstract conclusion drifts",
     lambda: M("01_manuscript/ABSTRACT.md", "association appears shared across ancestries", "association appears similar across ancestries")),
    ("§1/§7.1 no new analysis: the TPMI and zero-overlap estimates were already shipped in {PREV}", "mirror",
     "the previous package's TPMI estimate differs",
     lambda: T(mp(f"{PREV_M}/05_source_data/renal_contrast.csv"), ",per SD,0.569109,", ",per SD,0.569110,")),
    ("§7.2 the Zheng non-reproduction sentence is in the Discussion; Results and STROBE 13d say the same", "fast",
     "STROBE 13d drifts", lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "does not reproduce", "does not replicate")),
    ("§7.2 'outcome size and case definition' is in no shipped file (and was in {PREV})", "fast",
     "the over-attribution in the supplementary text",
     lambda: P_append(SUP + "SUPPLEMENTARY_INFORMATION.md", "\nThe contrast reflects outcome size and case definition.\n")),
    ("§7.3 SBP precision: source value, SD, and both products are as the letter states", "fast",
     "letter misstates the source value", lambda: L("The source value is 0.014548", "The source value is 0.014549")),
    ("§7.3 0.0145 per mmHg is printed in the Results, the Discussion and STROBE 11b; 0.014 per mmHg nowhere", "fast",
     "the Discussion prints the truncated 0.014",
     lambda: M("01_manuscript/DISCUSSION.md", "0.0145 per mmHg", "0.014 per mmHg")),
    ("§7.4 {PREV} Figure 1 printed the stale value and the canonical one; {PKGV} prints only the canonical", "fast",
     "the stale P printed in Figure 1",
     lambda: pdf_add(FIG + "Figure1.pdf", "P = " + stale_fig1_p(), probe=stale_fig1_p())),
    ("§7.4 after the re-run only the no-stage-3 reference value changed in the panel file", "fast",
     "a second panel value changed", lambda: M("05_source_data/fig1_cac_staging.csv", "0.941,0.00012", "0.941,0.00013")),
    ("§7.4 the CAC result the letter quotes is staging_cac_stage3.txt's (0.941; 3/25,740 = 1.2e-4)", "fast",
     "letter misquotes the CAC concordance", lambda: L("the CAC result is unchanged (0.941;", "the CAC result is unchanged (0.942;")),
    ("§7.4 the CAC result the letter quotes is staging_cac_stage3.txt's (0.941; 3/25,740 = 1.2e-4)", "mirror",
     "the staging output file disagrees with the letter",
     lambda: T(mp("independent_build/results/staging_cac_stage3.txt"), "concordance = 0.941", "concordance = 0.942")),
    ("§7.5 {PREV} Figures 1 and 4 used U+207B; {PKGV} Figures 1 and 4 (and every figure PDF) do not", "fast",
     "U+207B printed in Figure 4",
     lambda: pdf_add(FIG + "Figure4.pdf", "10\u207b\u00b3", probe="\u207b", fontfile=TIMES)),
    ("§7.5/§8 every glyph in all 12 figure PDFs is in its font and on the page; in the previous package the "
     "missing-glyph files and the off-page files are exactly the ones the letter names, and the tally matches", "fast",
     "a figure draws characters beyond the page edge", lambda: pdf_offpage(SUP + "SupplFig3.pdf", "Slope")),
    ("§7.5 the review's own figure-integrity check did pass", "mirror", "the review's integrity row says FAIL",
     lambda: review_cell_sub("Main figure integrity", "PASS", "FAIL")),
    ("§7.6 Figure 2a: every arrowhead was hidden under a node disc in {PREV}; all are visible now", "fast",
     "the stale Figure 2 ships (hidden arrowheads)",
     lambda: pdf_swap(FIG + "Figure2.pdf", os.path.join(R_PREV, "03_main_figures", "Figure2.pdf"))),
    ("§7.6 Figure 2b: value labels straddled a facet's top edge (cut) in {PREV}; none do now", "fast",
     "the stale Figure 2 ships (cut labels)",
     lambda: pdf_swap(FIG + "Figure2.pdf", os.path.join(R_PREV, "03_main_figures", "Figure2.pdf"))),
    ("§7.6 Figure 4c: 'y = x' overprinted the offset formula in {PREV} and no longer does", "fast",
     "'y = x' drawn over the offset formula", lambda: pdf_overprint_yx(FIG + "Figure4.pdf")),
    ("§7.6 Figure 1a: node discs overlapped in {PREV}; the node boxes do not (2026-09-25 redesign)", "fast",
     "the overlapping-disc Figure 1 ships again",
     lambda: pdf_swap(FIG + "Figure1.pdf", os.path.join(R_PREV, "03_main_figures", "Figure1.pdf"))),
    ("§7.8 Table 1's cascade row is the quoted one and is true of the results files: every listed edge holds in BBJ "
     "and TPMI; BMI→CAD in TPMI only; with zero overlap all but SBP→CAD and SBP→HF", "mirror",
     "BMI→CAD null in the TPMI results file",
     lambda: T(mp("independent_build/results/network_tpmi_full.csv"), "2.26235772504814e-06", "0.226235772504814")),
    ("§7.8 {PREV}'s row did claim the edges held with zero overlap (which SBP→CAD/HF contradict)", "mirror",
     "the previous Table 1 row made no zero-overlap claim",
     lambda: T(mp(f"{PREV_M}/01_manuscript/TABLES.md"), "in a design sharing no participants", "in a design")),
    ("§7.9 the 'is now' narrations were in STROBE rows 16b and 17 of {PREV} and are gone", "fast",
     "'is now' back in STROBE 16b",
     lambda: M("02_cover_declarations/STROBE_MR_CHECKLIST.md", "Mechanism is discussed:", "Mechanism is now discussed:")),
    ("§7.10 the tag the letter names carries the unanchored data/, the deposit now the anchored /data/",
     "fast", "the working .gitignore still unanchored",
     lambda: repo_sub(".gitignore", r"^/data/$", "data/", flags=re.M)),
    ("§7.10 the tag tracks no file in code/figures/data", "fast", "the tag tracks a panel-data file",
     repo_commit_data_under_tag),
    ("§7.10 the figure scripts that read code/figures/data are exactly those the letter names", "fast",
     "a further figure script reads the data folder",
     lambda: repo_new("code/figures/fig7.R", 'x <- read.csv(file.path(FIG, "data", "fig7.csv"))\n')),
    ("§7.10 every panel-data file is present, pending or tracked, and none is git-ignored", "fast",
     "one more panel-data file than the letter counts",
     lambda: repo_new("code/figures/data/fig7_extra.csv", "a,b\n1,2\n")),
    ("§7.10/§9 each panel-data file is one some deposit script reads, and so belongs in the commit",
     "fast", "a panel-data file no script reads",
     lambda: repo_new("code/figures/data/unread_notes.csv", "a,b\n1,2\n")),
    ("§7.10 README names the two figures a clone cannot regenerate and no longer tells readers to run "
     "qa_manuscript.py (the tag's README did)", "fast", "README tells readers to run qa_manuscript.py again",
     lambda: repo_append("README.md", "\n    python code/scripts/qa_manuscript.py\n")),
    ("§7.10 .zenodo.json matches: the same two exceptions, and no 'every figure is regenerated' claim", "fast",
     "the regenerate-everything claim back in .zenodo.json",
     lambda: repo_zenodo_claim("Every figure and supplementary table is regenerated from the deposited code.")),
    # The MISS recorded here on 2026-09-18 is closed in round 8b: the check read `git status`, which reports
    # ' M' for a file whose CONTENT equals the tag because the index holds CRLF-checkout sizes. It asks
    # `git diff` now, which is what this mutation was always testing.
    ("§7.10/§9 the deposit is released at the tag the letter names, and that release tracks the panel data", "fast",
     "the letter names a release that does not exist",
     # Anchored to the first occurrence's own sentence: "released as **v1.2.2**" alone now occurs
     # twice, and L() refuses a non-unique target rather than mutating an arbitrary one.
     lambda: L("are tracked and released as **v1.2.2**",
               "are tracked and released as **v9.9.9**")),
    # Round 8b: this check was added with no rung, so nothing had ever proved it could fail.
    ("§8 the letter's suite size is verify_all.py's", "fast", "letter understates the suite by one script",
     # Derived, not typed: the suite grew from eleven to twelve the day after this rung was
     # written, and a literal here goes stale as fast as a literal in the letter.
     lambda: L_num(r"\((\d+) scripts\)", step=-1)),
    # ================= §8 verification table =================
    ("§8 SI-embedded figures vs shipped PNGs: the letter's tally, in document order", "fast",
     "a second SI PNG diverges from its embed", lambda: P_bytes_append(SUP + "SupplFig3.png")),
    ("§8 manifest and zip tallies are the ones measured in §2 item 8", "fast", "letter zip tally wrong",
     lambda: L_num(r"\| \d+ / \d+; \d+ / (\d+) \|")),
    ("§8 the Word row agrees with §6 and §7.7 of the letter", "fast", "letter Word row disagrees with §7.7",
     lambda: L_num(r"page \d+ only; (\d+) words \|")),
    ("§8 every phrase the review retired (derived from its quotations; each verbatim in the previous package) is in "
     "none of the text-bearing files; the letter's phrase count does not exceed the derivable set", "fast",
     "a review-retired phrase no other check reads, in a source-data file", inject_retired),
    ("§8 every phrase the review retired (derived from its quotations; each verbatim in the previous package) is in "
     "none of the text-bearing files; the letter's phrase count does not exceed the derivable set", "fast",
     "letter claims more retired phrases than the review supports",
     lambda: L_re(r"\| \d+ phrases this review retired", "| 99 phrases this review retired")),
    ("§8 qa_manuscript.py (sandbox) returns the letter's pass / fail tally", "slow", "letter QA tally wrong",
     lambda: L_num(r"\| `qa_manuscript\.py` \| (\d+) / \d+ \|")),
    ("§8 gate_package.py (sandbox) is green over the letter's file and figure-PDF counts", "slow",
     "letter gate file count wrong", lambda: L_num(r"\(Gates A–F, (\d+) files")),
    ("§8 verify_rebuttal_r2..r6 (sandbox) each report 0 failed", "slow",
     "the package breaks round 6's verifier (LLM disclosure no longer names the tool)",
     lambda: M("01_manuscript/METHODS.md", "Anthropic Claude", "an assistant")),
    ("§8 scan_claims.py over the package reports the letter's hit count", "slow", "a retracted claim ships",
     lambda: P_append("01_manuscript/ABBREVIATIONS.md", "\nThe topology does not port.\n")),
    ("§8 derive_facts.py re-run (sandbox) is identical to manifest/CANONICAL_FACTS.json", "slow",
     "letter claims a difference", lambda: L("| identical |", "| differs |")),
    ("§8 refcheck.py live, no cache: the letter's entry count, CLEAN", "slow", "a reference title drifts from PubMed",
     lambda: M("01_manuscript/REFERENCES_NUMBERED.md", "143 risk variants", "134 risk variants")),
    # ================= §9 what remains =================
    ("§9 the legend wording the letter lists as done really is: no 'IVW causal estimate' in the S1/S2 "
     "legends and no 'strongly causal' in the S4 legend or the S4_CAUSE worksheet", "fast",
     "the S4 legend leftover back", 
     lambda: M(SUP + "SUPPLEMENTARY_INFORMATION.md", "leaves it strongly positive", "leaves it strongly causal")),
    ("§9 AUTHOR_TODO.md records the TPMI item, and records it as confirmed", "fast",
     "the TPMI item dropped from the record",
     lambda: M("_author_todo/AUTHOR_TODO.md", "TPMI and KoGES data-access wording", "TPMI and KoGES access wording")),
    ("§9 AUTHOR_TODO.md records the arge-language-model item, and records it as confirmed", "fast",
     "the LLM item dropped from the record",
     lambda: M("_author_todo/AUTHOR_TODO.md", "Large-language-model disclosure", "LLM disclosure")),
    ("§9 the confirmation is dated, so the record says WHEN the authors signed off", "fast",
     "one confirmation loses its date",
     lambda: M("_author_todo/AUTHOR_TODO.md", "wording CONFIRMED by the authors (2026-09-23)",
               "wording CONFIRMED by the authors")),
    ("§9 the response letter does not ship (no file, no heading, no opening sentence in any surface or the archive)",
     "fast", "the response letter copied into the package",
     lambda: P_copy_in(R_LETTER, "02_cover_declarations/RESPONSE_TO_INTERNAL_REVIEW_R7.md")),
    ("§9 no shipped surface names the internal review", "fast", "the cover letter names the internal review",
     lambda: P_append("02_cover_declarations/COVER_LETTER.md", "\nAs requested in the internal review.\n")),
]


# Checks with no rung, and why (stated so that silence is not read as coverage):
NOT_MUTATED = [
    ("§6 Word rendered copies only: the shipped .docx files are byte-unchanged",
     "the defect would be Word writing into the shipped file; no input override can make the verifier's own Word run do that"),
    ("§7.5 U+207B is not in Arial (the installed font file's cmap)", "its input is the system font file in C:/Windows/Fonts"),
    ("§8 sandbox: after path rewriting no sandbox script names the real tree (refuse to run otherwise)",
     "needs a script in the REAL build tree that names the real root in an unrewritten form"),
    ("§8 qa_manuscript.py and gate_package.py do write into the build tree (why a sandbox was needed)",
     "reads the REAL scripts/; the mirror cannot run the sandbox (its scripts name the real tree, which the verifier refuses)"),
    ("§8 the sandbox runs changed nothing in the real tree or package",
     "the defect is a write into the real build tree; injecting it would break the ladder's own no-write rule"),
]


def lab(s):
    return s.replace("{PREV}", PREV_VERSION).replace("{PKGV}", PKG_VERSION).replace("{NQ}", str(NQ))


# ---- running the verifier ------------------------------------------------------------------------------
def run(mode):
    env = dict(os.environ, CKM_R7_PKG=TMP_PKG, CKM_R7_LETTER=TMP_LETTER, CKM_R7_REPO=TMP_REPO, PYTHONIOENCODING="utf-8")
    env.pop("CKM_R7_SKIP_RERUN", None)
    if mode in ("fast", "mirror"):
        env["CKM_R7_SKIP_RERUN"] = "1"
    script = MIR_VERIFIER if mode == "mirror" else VERIFIER
    try:
        r = subprocess.run([sys.executable, script], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, cwd=WORK, timeout=1500 if mode == "slow" else 600)
        out = (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as exc:
        out = f"TIMEOUT after {exc.timeout}s"
    res = re.search(r"^RESULT: (\d+) verified, (\d+) FAILED", out, flags=re.M)
    return {"done": bool(res), "n_ok": int(res.group(1)) if res else None, "n_bad": int(res.group(2)) if res else None,
            "ok": set(re.findall(r"^  ok   (.+?)\s*$", out, flags=re.M)),
            "bad": set(re.findall(r"^  ✗ FAILED: (.+?)  \[", out, flags=re.M)),
            "skipped": set(re.findall(r"^  --   SKIPPED \(CKM_R7_SKIP_RERUN\): (.+?)\s*$", out, flags=re.M)),
            "detail": dict(re.findall(r"^  ✗ FAILED: (.+?)  \[(.*)\]\s*$", out, flags=re.M)),
            "tail": out.strip()[-700:]}


UNREAD = ("§7.10/§9 each panel-data file is one some deposit script reads, and so belongs in the commit")


def repair_probe(base):
    """Verify the verifier on a RED control: remove exactly the files the check names from the repo COPY and
    confirm that this check, and only a count check that depends on the same files, changes."""
    import ast
    m = re.search(r"not read by any script: (\[.*\])", base["detail"].get(UNREAD, ""))
    if not m:
        return None
    named = ast.literal_eval(m.group(1))
    for rel in named:
        if not os.path.isfile(rp(rel)):
            return f"named file {rel} not in the copy"
        _repo_touch()
        os.remove(rp(rel))
    r = run("fast")
    restore_all()
    turned = sorted(base["bad"] - r["bad"])
    newly = sorted(r["bad"] - base["bad"])
    return (f"removing {named} from the repo copy turns green: {turned}; turns red: {newly}"
            if r["done"] else "verifier crashed on the repaired copy")


def main():
    rungs = [(lab(l), m, d, f) for l, m, d, f in MUT if (not ONLY or ONLY in lab(l)) and not (FAST_ONLY and m == "slow")]
    modes = sorted({m for _, m, _, _ in rungs})
    print(f"{len(rungs)} rung(s) selected ({', '.join(f'{sum(1 for r in rungs if r[1] == m)} {m}' for m in modes)})\n")

    # ---- controls ----
    BASEL = {"fast": run("fast")}
    b = BASEL["fast"]
    assert b["done"], "FAST CONTROL CRASHED:\n" + b["tail"]
    known = b["ok"] | b["bad"] | b["skipped"]
    control = {"fast": sorted(b["bad"])}
    print(f"CONTROL (fast, unmutated copy): {b['n_ok']} verified, {b['n_bad']} FAILED, {len(b['skipped'])} skipped"
          + ("" if not b["bad"] else "  <-- THE UNMUTATED COPY IS NOT GREEN"))
    for x in sorted(b["bad"]):
        print(f"     red at baseline: {x}\n        [{b['detail'].get(x, '')[:300]}]")
    if UNREAD in b["bad"] and not DRY:
        control["repair_probe"] = repair_probe(b)
        print(f"REPAIR PROBE (verify the verifier on the red control): {control['repair_probe']}")
    if "mirror" in modes or DRY:
        BASEL["mirror"] = bm = run("mirror")
        same = bm["done"] and bm["ok"] == b["ok"] and bm["bad"] == b["bad"]
        control["mirror_matches_fast"] = same
        print(f"CONTROL (mirror, unmutated): {bm['n_ok']} verified, {bm['n_bad']} FAILED — "
              + ("identical to the fast control" if same else "DIFFERS from the fast control: mirror rungs REFUSED"))
    if "slow" in modes and not DRY:
        BASEL["slow"] = bs = run("slow")
        control["slow"] = sorted(bs["bad"]) if bs["done"] else ["CRASHED"]
        print(f"CONTROL (full, unmutated copy): {bs['n_ok']} verified, {bs['n_bad']} FAILED"
              + ("" if bs["done"] and not bs["bad"] else "  <-- NOT GREEN") + ("" if bs["done"] else "\n" + bs["tail"]))
        for x in sorted(bs["bad"]):
            print(f"     red at baseline: {x}")
    control_green = all(not v for k, v in control.items() if k in ("fast", "slow")) and control.get("mirror_matches_fast", True)

    # ---- labels must exist before any rung is spent ----
    stale = sorted({l for l, _, _, _ in rungs if l not in known})
    for l in stale:
        print(f"  REFUSED (label not printed by the verifier — stale rung): {l}")
    print()

    results = []
    for i, (label, mode, defect, apply) in enumerate(rungs, 1):
        head = f"[{i:3d}/{len(rungs)} {mode:6s} {time.time() - T0:6.0f}s]"
        status, why = None, ""
        if label in stale:
            status, why = "REFUSED", "label not printed by the verifier"
        elif mode == "mirror" and not control.get("mirror_matches_fast", False):
            status, why = "REFUSED", "mirror control differs from the fast control"
        else:
            try:
                apply()
            except Refuse as exc:
                status, why = "REFUSED", f"mutation target: {exc}"
            if status is None and not TOUCHED:
                status, why = "REFUSED", "the mutation touched nothing"
            if status is None and DRY:
                status, why = "DRY", "applied and restored"
            elif status is None:
                base = BASEL[mode]
                if label in base["bad"]:
                    status, why = "UNTESTABLE", "named check is already red on the unmutated copy"
                else:
                    r = run(mode)
                    if not r["done"]:
                        status, why = "CRASHED", "verifier did not complete: " + r["tail"][-300:].replace("\n", " | ")
                    elif label in r["bad"]:
                        status = "TRIPPED"
                        why = f"{len(r['bad'] - base['bad']) - 1} collateral check(s) also went red"
                    else:
                        status, why = "MISSED", (f"named check stayed green; went red instead: "
                                                 f"{sorted(r['bad'] - base['bad'])[:3]}")
            restore_all()
        results.append({"label": label, "mode": mode, "defect": defect, "status": status, "why": why})
        mark = {"TRIPPED": "✓", "DRY": "·"}.get(status, "✗")
        print(f"{head} {mark} {status:10s} {label[:110]}\n{' ' * 26}defect: {defect}" + (f"\n{' ' * 26}{why}" if status != "TRIPPED" else ""))

    # ---- the copy must be pristine again ----
    bad_restore = []
    _files = lambda d: {os.path.relpath(p, d) for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                        if os.path.isfile(p) and "__pycache__" not in p}
    trees = [(TMP_PKG, R_PKG), (MIR_PREV, R_PREV), (MIR_P46, _P46)] + [(os.path.join(MIR, "independent_build", d), os.path.join(BASE, d))
                                                    for d in ("scripts", "results", "manifest", "figures")]
    for tmp, real in trees:
        ft, fr = _files(tmp), _files(real)
        bad_restore += sorted(os.path.join(tmp, f) for f in ft ^ fr)
        bad_restore += [os.path.join(tmp, f) for f in ft & fr if md5f(os.path.join(tmp, f)) != md5f(os.path.join(real, f))
                        and os.path.abspath(os.path.join(tmp, f)) != os.path.abspath(MIR_VERIFIER)]
    for tmp, real in ((TMP_LETTER, R_LETTER), (TMP_ZIP, R_ZIP), (os.path.join(MIR, os.path.basename(R_REVIEW)), R_REVIEW),
                      (os.path.join(MIR, "independent_build", "RESPONSE_TO_INTERNAL_REVIEW_R6.md"), os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R6.md"))):
        if not os.path.isfile(tmp) or md5f(tmp) != md5f(real):
            bad_restore.append(tmp)
    print(f"\nscratch copy restored to the real sources after every rung: {'yes' if not bad_restore else 'NO ' + str(bad_restore[:5])}")

    n = len(results)
    k = sum(1 for r in results if r["status"] == "TRIPPED")
    misses = [r for r in results if r["status"] not in ("TRIPPED", "DRY")]
    print(f"\nCONTROL: {'green' if control_green else 'NOT GREEN — ' + json.dumps(control, ensure_ascii=False)}")
    if DRY:
        print(f"DRY RUN: {sum(1 for r in results if r['status'] == 'DRY')} of {n} mutations applied and restored; "
              f"{len(misses)} refused")
    else:
        print(f"LADDER: {k} of {n} mutations tripped their named check")
    for r in misses:
        print(f"  - {r['status']}: {r['label']}\n      ({r['defect']}) {r['why']}")
    covered = {r["label"] for r in results}
    print(f"\nNOT MUTATED ({len(NOT_MUTATED)} checks; no rung can reach their input without writing outside the copy):")
    for l_, why_ in NOT_MUTATED:
        print(f"  - {l_}\n      {why_}")
    orphan = sorted(known - covered - {l_ for l_, _ in NOT_MUTATED}) if not ONLY and not FAST_ONLY else []
    if orphan:
        print(f"CHECKS WITH NO RUNG AND NO STATED REASON ({len(orphan)}):")
        for l_ in orphan:
            print("  -", l_)
    print("LADDER-JSON: " + json.dumps({"rungs": n, "tripped": k, "control_green": control_green, "control": control,
                                        "restored": not bad_restore, "checks_printed": len(known),
                                        "checks_with_rung": len(covered & known), "not_mutated": [l_ for l_, _ in NOT_MUTATED],
                                        "orphans": orphan,
                                        "misses": [{k_: r[k_] for k_ in ("status", "label", "defect", "why")} for r in misses],
                                        "seconds": round(time.time() - T0),
                                        # 28 September 2026: printed by the run itself. The r10 record's script_md5
                                        # had been typed in by hand; a later letter's check can now require the
                                        # ladder to describe the current ladder AND the current verifier.
                                        "partial": bool(ONLY or FAST_ONLY or DRY),
                                        "script_md5": md5f(os.path.abspath(__file__)), "verifier_md5": md5f(VERIFIER)},
                                       ensure_ascii=False))
    return 0 if (control_green and not misses and not bad_restore and not DRY) else 1


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        shutil.rmtree(WORK, onerror=_rm_ro)
    sys.exit(rc)
