# -*- coding: utf-8 -*-
"""Mutation ladder for verify_rebuttal_r11.py: does each check FAIL when the defect it names is present?

A check that has only ever been seen green proves nothing. Each rung copies the package, the frozen v4.6 package,
the result files, the archive, the letter, the saved audits, the Steiger count file, the build tree's workbook and
the suite's run record into a scratch folder, injects ONE defect there, runs verify_rebuttal_r11.py against the
copies (the CKM_R11_* overrides), and requires the check the rung NAMES to go red. Checks are matched on their
bracketed ID EXACTLY: a rung naming N1 is not satisfied by N12 going red, nor B2 by B2a. The unmutated copy is run
first as the control and must be fully green; a mutation whose target is missing or not unique REFUSES rather than
reporting a miss. The real tree is never written.

COVERAGE IS PER CHECK, NOT PER FAMILY (fix pass, 28 September 2026). Every check the control prints must be named
by a rung, or be listed in NOT_MUTATED with the reason no rung can reach it; anything else is 'unrunged', fails the
ladder, and is reported in LADDER-JSON (checks_with_rung / checks_printed). Rungs for the checks that come in
numbered series (S4.x, B1b.x, Q3.x, Q4.x, Q5.x, T1.x, T2.x) are generated from the verifier's own lists.

FIXTURE MODE. While the real letter still carries its {{FINAL_AUDIT}} / {{VERIFY_ROWS}} placeholders (and the
letter defects the verifier found), the control cannot be green. The ladder then completes the SCRATCH copies:
  * PACKAGE_CHANGES: the package changes the verifier showed are needed (the 'at most' bound rounded up), made at
    XML level so no metadata moves, with the scratch manifest and archive regenerated to match;
  * LETTER_CHANGES: the letter changes the verifier showed are needed, then each register line's 'diff <digest>'
    as the verifier prints it (REGISTER-DIGESTS), the Final paragraph from the saved final audit (or, before that
    exists, the saved midpoint audit, a real run of the same schema) in the phrases the verifier derives
    (--expect-final), and the section 9 rows.
The ladder prints each change it applied; each is also the lead's to-do. The fixture's control is green BY
CONSTRUCTION for those checks, so a fixture run proves only that each rung trips its check; LADDER-JSON records
"fixture": true, and the verifier's F4 refuses a fixture run. The run that fills section 9 must be made on the
completed real letter and package.

In every mode the verifier reads a ladders.json and a suite run record the ladder writes, consistent with the
letter's section 9 rows, the current scripts and the scratch letter, so F3-F7 are mutation-tested too. LADDER-JSON
carries the md5s of this script, the verifier and the letter the control ran on (F5 requires all three current).

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r11_mutations.py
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

import csv, datetime, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
import docx                                                                      # noqa: E402
import fitz                                                                      # noqa: E402
import openpyxl                                                                  # noqa: E402

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
VER = os.path.join(SCR, "verify_rebuttal_r11.py")
_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
R_PKG = os.path.join(ROOT, f"submission package {PKG_VERSION}")
R_PKG46 = os.path.join(ROOT, "submission package v4.6")
R_RES = os.path.join(BASE, "results")
R_LET = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R11.md")
R_ZIP = os.path.join(ROOT, f"CKM_Paper4_submission_package_{PKG_VERSION}.zip")
R_MID = os.path.join(BASE, "r11_triage", "midpoint", "midpoint.json")
R_FIN = os.path.join(BASE, "r11_triage", "final", "final.json")
R_COUNTS = os.path.join(SCR, "lib_steiger_counts.R")
R_BUILT = os.path.join(BASE, "manuscript", "Supplementary_Tables.xlsx")
md5f = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


T0 = time.time()
WORK = tempfile.mkdtemp(prefix="r11mut_")
PKG, PKG46, RES = os.path.join(WORK, "pkg"), os.path.join(WORK, "pkg46"), os.path.join(WORK, "results")
LET, ZIP, MID = os.path.join(WORK, "letter.md"), os.path.join(WORK, "pkg.zip"), os.path.join(WORK, "midpoint.json")
FIN, LAD, COUNTS = os.path.join(WORK, "final.json"), os.path.join(WORK, "ladders.json"), os.path.join(WORK, "lib_steiger_counts.R")
BUILT, RUNREC = os.path.join(WORK, "built", "Supplementary_Tables.xlsx"), os.path.join(WORK, "VERIFY_LASTRUN.json")
os.makedirs(os.path.dirname(BUILT))           # the copy keeps its name: T1 requires the generator to name its output
EXTRA = os.path.join(WORK, "extra_scripts")
shutil.copytree(R_PKG, PKG)                  # copy2: mtimes preserved, so the staleness checks see the real order
shutil.copytree(R_PKG46, PKG46)
shutil.copytree(R_RES, RES)
for _s, _d in ((R_LET, LET), (R_ZIP, ZIP), (R_MID, MID), (R_COUNTS, COUNTS), (R_BUILT, BUILT)):
    shutil.copy2(_s, _d)
os.makedirs(EXTRA)
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "CKM_R11_PKG": PKG, "CKM_R11_PKG46": PKG46, "CKM_R11_RES": RES,
       "CKM_R11_LETTER": LET, "CKM_R11_ZIP": ZIP, "CKM_R11_MID": MID, "CKM_R11_FIN": FIN, "CKM_R11_LAD": LAD,
       "CKM_R11_COUNTS": COUNTS, "CKM_R11_EXTRA_SCRIPTS": EXTRA, "CKM_R11_RUNREC": RUNREC, "CKM_R11_BUILT_XLSX": BUILT}
ENV.pop("CKM_R11_IN_LADDER", None)


class Refuse(Exception):
    pass


def run():
    r = subprocess.run([sys.executable, VER], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    out = (r.stdout or "") + (r.stderr or "")
    failed = re.findall(r"^\s+\u2717 FAIL\s+\[([^\]]+)\]", out, flags=re.M)
    printed = re.findall(r"^\s+(?:ok|\u2717 FAIL)\s+\[([^\]]+)\]", out, flags=re.M)
    m = re.search(r"RESULT: (\d+) verified, (\d+) FAILED", out)
    return failed, printed, m, out


# ------------------------------------------------------------------------------------------ mutators
def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


def swap_text(path, old, new):
    t = io.open(path, encoding="utf-8").read()
    if t.count(old) != 1:
        raise Refuse(f"target occurs {t.count(old)}x in {os.path.basename(path)}: {old[:60]!r}")
    io.open(path, "w", encoding="utf-8", newline="").write(t.replace(old, new))


def swap_re(path, pattern, repl, flags=0):
    t = io.open(path, encoding="utf-8").read()
    n = len(re.findall(pattern, t, flags=flags))
    if n != 1:
        raise Refuse(f"pattern matches {n}x in {os.path.basename(path)}: {pattern[:60]!r}")
    io.open(path, "w", encoding="utf-8", newline="").write(re.sub(pattern, repl, t, flags=flags))


def append(path, text):
    if not os.path.isfile(path):
        raise Refuse(f"missing {path}")
    io.open(path, "a", encoding="utf-8", newline="").write(text)


def swap_docx(path, old, new):
    """Replace text in the one paragraph (body or table cell) that holds it."""
    d = docx.Document(path)
    paras = list(d.paragraphs) + [p for t in d.tables for r in t.rows for c in r.cells for p in c.paragraphs]
    hits = list({id(p): p for p in paras if old in p.text}.values())
    if len(hits) != 1:
        raise Refuse(f"docx target occurs in {len(hits)} paragraphs: {old[:60]!r}")
    p = hits[0]
    full = p.text.replace(old, new)
    for i, r in enumerate(p.runs):
        r.text = full if i == 0 else ""
    d.save(path)


def docx_edit(path, old, new, section=None, pred=None):
    """Replace `old` in the one unit (body paragraph, or table row) of a .docx that holds it, inside the heading
    section `section` if given, and whose text satisfies `pred` if given. Refuses unless exactly one unit and one
    paragraph in it hold the target once, and unless the edit is then read back."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = docx.Document(path)
    units, lvl, inside = [], None, section is None
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            q = Paragraph(el, d)
            hm = re.match(r"Heading (\d)$", q.style.name if q.style is not None else "")
            if section is not None and hm:
                n = int(hm.group(1))
                if lvl is None and q.text.strip().startswith(section):
                    lvl, inside = n, True
                    continue
                if lvl is not None and lvl > 0 and n <= lvl:
                    lvl, inside = 0, False
            if inside:
                units.append((q.text, [q]))
        elif tag == "tbl" and inside:
            for r in Table(el, d).rows:
                units.append((" | ".join(c.text for c in r.cells), [p for c in r.cells for p in c.paragraphs]))
    hits = [(t, ps) for t, ps in units if old in t and (pred is None or pred(norm(t)))]
    if len(hits) != 1:
        raise Refuse(f"docx unit target occurs in {len(hits)} units{' of ' + section if section else ''}: {old[:60]!r}")
    ps = list({id(p): p for p in hits[0][1] if old in p.text}.values())
    if len(ps) != 1 or ps[0].text.count(old) != 1:
        raise Refuse(f"docx target is not once in one paragraph of its unit: {old[:60]!r}")
    before = sum(q.text.count(new) for q in d.paragraphs) + sum(p.text.count(new) for t in d.tables for r in t.rows
                                                               for c in r.cells for p in c.paragraphs)
    full = ps[0].text.replace(old, new)
    for i, r in enumerate(ps[0].runs):
        r.text = full if i == 0 else ""
    d.save(path)
    d2 = docx.Document(path)
    after = sum(q.text.count(new) for q in d2.paragraphs) + sum(p.text.count(new) for t in d2.tables for r in t.rows
                                                                for c in r.cells for p in c.paragraphs)
    if after <= before:
        raise Refuse(f"docx edit did not read back: {new[:60]!r}")


_TAB = re.compile(r"^\s*(\|.*\||\d+\.\s.+|.+ -> \[\d+(?:,\s*\d+)*\])\s*$")


def md_unit_swap(path, pred, old, new):
    """Replace `old` (spaces may be line breaks) in the one md unit (paragraph, or table/list line) that holds it
    and satisfies pred."""
    t = io.open(path, encoding="utf-8").read()
    rx = re.escape(old).replace(r"\ ", r"\s+")
    blocks = re.split(r"(\n\s*\n)", t)
    hits = []
    for bi, b in enumerate(blocks):
        if not b.strip():
            continue
        lines = b.split("\n")
        if all(_TAB.match(l) for l in lines if l.strip()):
            hits += [(bi, li) for li, l in enumerate(lines) if re.search(rx, l) and pred(norm(l))]
        elif re.search(rx, b) and pred(norm(b)):
            hits.append((bi, None))
    if len(hits) != 1:
        raise Refuse(f"{len(hits)} units of {os.path.basename(path)} hold {old!r}")
    bi, li = hits[0]
    if li is None:
        if len(re.findall(rx, blocks[bi])) != 1:
            raise Refuse(f"{old!r} is not once in its unit")
        blocks[bi] = re.sub(rx, new, blocks[bi])
    else:
        lines = blocks[bi].split("\n")
        if len(re.findall(rx, lines[li])) != 1:
            raise Refuse(f"{old!r} is not once in its line")
        lines[li] = re.sub(rx, new, lines[li])
        blocks[bi] = "\n".join(lines)
    io.open(path, "w", encoding="utf-8", newline="").write("".join(blocks))


def csv_edit(path, pred, col, val):
    with io.open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    hit = [r for r in rows if pred(r)]
    if len(hit) != 1:
        raise Refuse(f"{len(hit)} rows match in {os.path.basename(path)}")
    hit[0][col] = val
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def csv_drop(path, pred):
    with io.open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    keep = [r for r in rows if not pred(r)]
    if len(keep) != len(rows) - 1:
        raise Refuse(f"{len(rows) - len(keep)} rows would be dropped in {os.path.basename(path)}")
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(keep)


P = lambda rel: os.path.join(PKG, *rel.split("/"))
P46 = lambda rel: os.path.join(PKG46, *rel.split("/"))
R = lambda n: os.path.join(RES, n)
XL = "04_supplementary/Supplementary_Tables.xlsx"


def xl_set(sheet, find, col, val, path=None):
    path = path or P(XL)
    wb = openpyxl.load_workbook(path)
    rows = [r for r in wb[sheet].iter_rows() if all(any(c.value == f for c in r) for f in find)]
    if len(rows) != 1:
        raise Refuse(f"{len(rows)} {sheet} rows match {find}")
    rows[0][col].value = val
    wb.save(path)


def xl_sub(sheet, old, new):
    path = P(XL)
    wb = openpyxl.load_workbook(path)
    hits = [c for r in wb[sheet].iter_rows() for c in r if isinstance(c.value, str) and old in c.value]
    if len(hits) != 1 or hits[0].value.count(old) != 1:
        raise Refuse(f"{len(hits)} {sheet} cells contain {old!r}")
    hits[0].value = hits[0].value.replace(old, new)
    wb.save(path)


def xl_sub_all(rx, new):
    """Replace every match of regex rx in every string cell of the shipped workbook (at least one)."""
    path = P(XL)
    wb = openpyxl.load_workbook(path)
    n = 0
    for ws in wb.worksheets:
        for r in ws.iter_rows():
            for c in r:
                if isinstance(c.value, str) and re.search(rx, c.value):
                    c.value, k = re.subn(rx, new, c.value)
                    n += k
    if not n:
        raise Refuse(f"no workbook cell matches {rx[:60]!r}")
    wb.save(path)


def zip_edit(zpath, member_suffix, fn):
    """Rewrite a zip with one member (the one whose name ends with member_suffix) transformed by fn(bytes)."""
    with zipfile.ZipFile(zpath) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    hit = [i for i, _ in items if i.filename.endswith(member_suffix)]
    if len(hit) != 1:
        raise Refuse(f"{len(hit)} members of {os.path.basename(zpath)} end with {member_suffix!r}")
    tmp = zpath + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i, b in items:
            z.writestr(i, fn(b) if i.filename.endswith(member_suffix) else b)
    shutil.copystat(zpath, tmp)
    os.replace(tmp, zpath)


def ooxml_replace(path, old, new):
    """Replace `old` in the one XML part of a .docx/.xlsx that holds it once, touching nothing else: no metadata,
    no generator stamp, and the file's own mtime kept."""
    st = os.stat(path)
    with zipfile.ZipFile(path) as z:
        parts = {i.filename: z.read(i.filename) for i in z.infolist()}
    hit = [n for n, b in parts.items() if n.endswith(".xml") and b.count(old.encode("utf-8"))]
    if len(hit) != 1 or parts[hit[0]].count(old.encode("utf-8")) != 1:
        raise Refuse(f"{old!r} is not once in one XML part of {os.path.basename(path)}: {hit}")
    zip_edit(path, hit[0], lambda b: b.replace(old.encode("utf-8"), new.encode("utf-8")))
    os.utime(path, (st.st_atime, st.st_mtime))


def json_edit(path, fn):
    j = json.load(io.open(path, encoding="utf-8"))
    fn(j)
    io.open(path, "w", encoding="utf-8").write(json.dumps(j))


def plant(name, text):
    io.open(os.path.join(EXTRA, name), "w", encoding="utf-8").write(text)


def old_mtime(path):
    if not os.path.isfile(path):
        raise Refuse(f"missing {path}")
    os.utime(path, (946684800, 946684800))          # 1 January 2000


def future_mtime(path):
    if not os.path.isfile(path):
        raise Refuse(f"missing {path}")
    t = time.time() + 86400
    os.utime(path, (t, t))


def blank_pdf(path):
    if not os.path.isfile(path):
        raise Refuse(f"missing {path}")
    d = fitz.open()
    d.new_page().insert_text((72, 72), "x")
    d.save(path)
    d.close()


def pdf_add_text(path, text):
    """Add a text line (it may hold a line break: a two-line label) to page 1 of a PDF."""
    d = fitz.open(path)
    d[0].insert_text((20, 20), text, fontsize=5)
    tmp = path + ".tmp.pdf"
    d.save(tmp)
    d.close()
    os.replace(tmp, path)


def drop_para(path, start):
    t = io.open(path, encoding="utf-8").read()
    paras = re.split(r"(\n\s*\n)", t)
    hit = [i for i, x in enumerate(paras) if x.lstrip().startswith(start)]
    if len(hit) != 1:
        raise Refuse(f"{len(hit)} paragraphs of {os.path.basename(path)} start with {start!r}")
    del paras[hit[0]:hit[0] + 2]
    io.open(path, "w", encoding="utf-8", newline="").write("".join(paras))


def drop_sole_citation_row():
    """Delete the section-3 row that alone cites some review section (the coverage check's defect)."""
    t = io.open(LET, encoding="utf-8").read()
    sec3 = re.search(r"^## 3\. .*?(?=^## \d+\. )", t, flags=re.M | re.S).group(0)
    rows = re.findall(r"^\| \d+ \| [^|\n]+ \|.*\|$", sec3, flags=re.M)
    cites = {r: set(re.findall(r"\u00a7(\d+)", r.split("|")[2])) for r in rows}
    for r in rows:
        for s in cites[r]:
            if sum(1 for x in rows if s in cites[x]) == 1:
                swap_text(LET, r + "\n", "")
                return
    raise Refuse("every cited review section is cited by more than one row")


def in_para(tag, pattern, repl):
    """Substitute exactly one match of `pattern` inside the letter paragraph that opens with **tag.** (the fixture's
    Final paragraph repeats the Midpoint phrases, so a letter-wide target would not be unique)."""
    t = io.open(LET, encoding="utf-8").read()
    m = re.search(rf"^\*\*{tag}\.\*\*.*?(?=\n\s*\n)", t, flags=re.M | re.S)
    if not m or len(re.findall(pattern, m.group(0))) != 1:
        raise Refuse(f"no single {pattern!r} in the **{tag}.** paragraph")
    swap_text(LET, m.group(0), re.sub(pattern, repl, m.group(0)))


def docx_title(rel, title):
    """Set one shipped .docx's core title, keeping the file's mtime so nothing but the title differs."""
    p = P(rel)
    st = os.stat(p)
    d = docx.Document(p)
    d.core_properties.title = title
    d.save(p)
    os.utime(p, (st.st_atime, st.st_mtime))


def docx_heading_to_normal(rel, text):
    """Demote the one Heading 1 paragraph reading `text` to body text (a section boundary disappears)."""
    p = P(rel)
    d = docx.Document(p)
    hits = [q for q in d.paragraphs if q.style.name == "Heading 1" and q.text.strip() == text]
    if len(hits) != 1:
        raise Refuse(f"{len(hits)} Heading 1 paragraphs read {text!r}")
    hits[0].style = d.styles["Normal"]
    d.save(p)


def final_count_up():
    t = io.open(LET, encoding="utf-8").read()
    m = re.search(r"^\*\*Final\.\*\*.*?(?=\n\s*\n)", t, flags=re.M | re.S)
    if not m or len(re.findall(r"They\s+returned\s+(\d+)\s+findings", m.group(0))) != 1:
        raise Refuse("no single 'They returned N findings' in a **Final.** paragraph")
    para = re.sub(r"(They\s+returned\s+)(\d+)(\s+findings)", lambda k: k.group(1) + str(int(k.group(2)) + 1) + k.group(3), m.group(0))
    swap_text(LET, m.group(0), para)


def suite_row_down():
    swap_re(LET, r"`verify_all\.py` \((\d+) scripts\) \| (\d+) / (\d+) green",
            lambda k: f"`verify_all.py` ({int(k.group(1)) - 1} scripts) | {int(k.group(2)) - 1} / {int(k.group(3)) - 1} green")


def _unchanged_intro_para():
    p7, p6 = P("01_manuscript/INTRODUCTION.md"), P46("01_manuscript/INTRODUCTION.md")
    old = [x.strip() for x in re.split(r"\n\s*\n", io.open(p6, encoding="utf-8").read())]
    for para in re.split(r"\n\s*\n", io.open(p7, encoding="utf-8").read()):
        s = para.strip()
        if s in old and not s.startswith("#") and ". " in s:
            return p7, s
    raise Refuse("no unchanged Introduction paragraph")


def drop_unchanged_intro():
    p7, s = _unchanged_intro_para()
    drop_para(p7, s[:60])


def _max40(r):
    rows = list(csv.DictReader(io.open(R("steiger_prevalence_40x.csv"), encoding="utf-8")))
    return abs(float(r["rel_change"])) == max(abs(float(x["rel_change"])) for x in rows)


def unregistered_intro_edit():
    """Append a word to the first sentence of the first INTRODUCTION.md paragraph unchanged since v4.6."""
    p7, s = _unchanged_intro_para()
    first = s.split(". ")[0]
    swap_text(p7, first + ". ", first + ", clearly. ")


def register_digest_off():
    """One register line's diff digest no longer describes its file."""
    swap_re(LET, r"(^- `RESULTS\.md`: .*?\bdiff )([0-9a-f])", lambda k: k.group(1) + ("0" if k.group(2) != "0" else "1"), flags=re.M)


def rec_edit(fn):
    return lambda: json_edit(RUNREC, fn)


S = "\u00a7"
RUNGS = [
    # ---- readers
    ("X1", "the manuscript .docx loses the Methods Steiger-margin opening sentence",
     lambda: swap_docx(P("01_manuscript/CKM_Paper4_manuscript.docx"), "To show whether these direction calls are fragile",
                       "To show whether these direction calls are brittle")),
    ("X2", "the workbook's S20 caption loses its opening words",
     lambda: xl_sub("S20_Steiger_margins", "Table S20 | Steiger direction margins", "Table S20 | Steiger margins")),
    ("X3", "the v4.6 Figure 2 PDF ('(common driver)') ships again",
     lambda: shutil.copy2(os.path.join(R_PKG46, "03_main_figures", "Figure2.pdf"), P("03_main_figures/Figure2.pdf"))),
    ("X4", "a figure PDF whose text layer is one character (a blind reader's view)",
     lambda: blank_pdf(P("04_supplementary/SupplFig1.pdf"))),
    ("X5", "a stray Office lock file (~$*.docx) sits in the manuscript folder (it used to crash the run)",
     lambda: io.open(P("01_manuscript/~$_Paper4_manuscript.docx"), "wb").write(b"\x00lock")),
    ("X6", "the manuscript .docx's Results heading is body text, so its Methods section runs on into the Results",
     lambda: docx_heading_to_normal("01_manuscript/CKM_Paper4_manuscript.docx", "Results")),
    # ---- the letter's arithmetic
    ("S1", "the summary loses its 'No action needed' tally", lambda: swap_text(LET, "| No action needed | 3 |\n", "")),   # 29 September 2026: the tally is 3
    ("S2", "the summary's item count drifts", lambda: swap_text(LET, "| Review items | 49 |", "| Review items | 50 |")),   # 29 September 2026: 49 items
    ("S3", "an item row is misnumbered", lambda: swap_re(LET, r"^\| 45 \| ", "| 46 | ", flags=re.M)),
    ("S4", "a row carries a disposition the summary does not have",
     lambda: swap_text(LET, '| 12 | \u00a77: Introduction "clinically decisive" | Applied as written |',
                       '| 12 | \u00a77: Introduction "clinically decisive" | Applied |')),
    ("S4.1", "one 'Applied as written' row becomes 'Applied as adapted'",
     lambda: swap_text(LET, '| 12 | \u00a77: Introduction "clinically decisive" | Applied as written |',
                       '| 12 | \u00a77: Introduction "clinically decisive" | Applied as adapted |')),
    ("S5", "the only row citing some review section is deleted", drop_sole_citation_row),
    ("S6", "one of the author's decisions disappears from section 5",
     lambda: swap_re(LET, r"^16\. Deposit the nine KoGES.*\n", "", flags=re.M)),
    ("S7", "one section-4 defect row disappears",
     lambda: swap_text(LET, '| The S12 note said "below the threshold" of two *P* values above it | "misses the threshold" |\n', "")),
    ("S8", "the header's file count drifts",
     lambda: swap_text(LET, "**Package this response describes:** **submission package v4.7** (103 files)",
                       "**Package this response describes:** **submission package v4.7** (104 files)")),
    ("S9", "the letter says it reviewed v4.5",
     lambda: swap_text(LET, "**Package reviewed:** submission package v4.6", "**Package reviewed:** submission package v4.5")),
    ("S11", "the letter's main-text growth drifts by one word",
     lambda: swap_text(LET, "more than v4.6 (Introduction +1,", "more than v4.6 (Introduction +2,")),
    ("S11", "the v4.7 README's Methods count no longer sums to its total",
     lambda: swap_text(P("README_SUBMISSION.md"), "| Methods | 4,375 words |", "| Methods | 4,376 words |")),
    ("S10", "the summary calls all three blockers closed",
     lambda: swap_text(LET, "| Blockers closed in the package | 2 of 3;", "| Blockers closed in the package | 3 of 3;")),
    # ---- blocker 1 (B1b.x rungs are generated below, one per selector)
    ("B1a", "the letter says release v1.2.3 archives v4.6",
     lambda: swap_text(LET, "Release v1.2.3 archives the code of package v4.5", "Release v1.2.3 archives the code of package v4.6")),
    ("B1c", "the Methods mention an older released version",
     lambda: swap_text(P("01_manuscript/METHODS.md"), "Python package versions are pinned", "Python package versions (v1.2.2) are pinned")),
    ("B1d", "the release is ticked off in AUTHOR_TODO",
     lambda: swap_text(P("_author_todo/AUTHOR_TODO.md"), "- [ ] **Deposit release.**", "- [x] **Deposit release.**")),
    ("B1e", "the source-data manifest (folder 05, no twin) names an unreleased 'release v1.2.5'",
     lambda: append(P("05_source_data/SOURCE_DATA_MANIFEST.md"), "\n\nCode: release v1.2.5.\n")),
    # ---- blocker 2
    ("B2a", "the count file's CAD controls no longer sum to its asserted total",
     lambda: swap_re(COUNTS, r"ncontrol =\s+984168", "ncontrol =  984169")),
    ("B2a", "the count file reassigns a count after its list (R evaluates Mahajan's T2D cases; the list literal is unchanged)",
     lambda: append(COUNTS, "STEIGER_BIN$T2D$ncase <- 74124\n")),
    ("B2o", "the count file assigns a count outside its list (the same value, so R's result is unchanged)",
     lambda: append(COUNTS, "STEIGER_BIN[['CKD']]$ncase = 41395\n")),
    ("B2b", "the letter's new CAD control count drifts",
     lambda: swap_text(LET, "the CAD controls (1,047,847; now 984,168)", "the CAD controls (1,047,847; now 984,169)")),
    ("B2c", "Supplementary Methods 11 prints a different CAD control count",
     lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"), "984,168 controls for CAD", "984,169 controls for CAD")),
    ("B2d", "S1 prints the retired CAD control count",
     lambda: xl_sub("S1_data_sources", "181,522 cases / 984,168 controls", "181,522 cases / 1,047,847 controls")),
    ("B2e", "a planted script calls get_r_from_lor without the count file",
     lambda: plant("zz_steiger.R", "r <- get_r_from_lor(lor=b, af=af, ncase=m$ncase, ncontrol=m$ncontrol, prevalence=0.1)\n")),
    ("B2e", "a planted R script hard-codes a control count with '<-'",
     lambda: plant("zz_counts.R", "ncontrol <- 984168\n")),
    ("B2e", "a planted script NAMED lib_steiger_counts.R, in another folder, reassigns a count",
     lambda: plant("lib_steiger_counts.R", "STEIGER_BIN$T2D$ncase <- 74124\n")),
    ("B2f", "a planted script carries the retired CAD control count (underscore-grouped)",
     lambda: plant("zz_counts.py", "CONTROLS = 1_047_847\n")),
    ("B2f", "the count file itself carries Mahajan's retired T2D case count",
     lambda: append(COUNTS, "mahajan_cases <- 74124\n")),
    ("B2g", "one S11 cell carries v4.6's HF->CAD P",
     lambda: xl_set("S11_Steiger", ["HF", "CAD", 45], 6, 2.05267968432459e-78)),
    ("B2h", "HF->CAD flips to direction-correct in steiger_lor.csv",
     lambda: csv_edit(R("steiger_lor.csv"), lambda r: r["exposure"] == "HF" and r["outcome"] == "CAD", "correct_dir", "TRUE")),
    ("B2i", "one prevalence combination's call flips",
     lambda: csv_edit(R("steiger_prevalence_sweep.csv"), lambda r: r["exposure"] == "BMI" and r["outcome"] == "CAD"
                      and r["prev_out"] == "0.03", "correct_dir", "FALSE")),
    ("B2j", "the Results print v4.6's HF->CAD P again",
     lambda: swap_text(P("01_manuscript/RESULTS.md"), "(*P*\u00a0=\u00a05\u00a0\u00d7\u00a010\u207b\u2077\u2078)", "(*P*\u00a0=\u00a02\u00a0\u00d7\u00a010\u207b\u2077\u2078)")),   # 2026-10-09: the sources carry non-breaking spaces here
    ("B2j", "the manuscript .docx's DISCUSSION alone prints another HF->CAD P (the Results section of the .docx still has it)",
     lambda: docx_edit(P("01_manuscript/CKM_Paper4_manuscript.docx"), "5\u00a0\u00d7\u00a010\u207b\u2077\u2078", "6\u00a0\u00d7\u00a010\u207b\u2077\u2078",   # 2026-10-09: non-breaking spaces in the .docx
                       section="Discussion")),
    ("B2k", "the letter's new HF->CAD P drifts",
     lambda: swap_text(LET, "to 5 \u00d7 10\u207b\u2077\u2078 in the Results", "to 6 \u00d7 10\u207b\u2077\u2078 in the Results")),
    ("B2l", "one S20 margin cell drifts from steiger_margin.csv",
     lambda: xl_set("S20_Steiger_margins", ["BMI", "T2D", "forward"], 6, 2.5)),
    ("B2m", "the S20 caption prints v4.6's maximum",
     lambda: xl_sub("S20_Steiger_margins", "at 51\u00d7 on the liability scale", "at 135\u00d7 on the liability scale")),
    ("B2m", "the S20 caption's 'at most' bound is the maximum rounded to nearest (below the maximum)",
     lambda: xl_sub("S20_Steiger_margins", "by at most 4.7%", "by at most 4.6%")),
    ("B2n", "the letter's new S20 maximum drifts",
     lambda: swap_text(LET, "falls from 135\u00d7 to 51\u00d7", "falls from 135\u00d7 to 52\u00d7")),
    # ---- blocker 3
    ("B3a", "'Taiwan Biobank' returns to the Conclusions (.md)",
     lambda: swap_re(P("01_manuscript/CONCLUSIONS.md"), r"\A", "Taiwan Biobank. ")),
    ("B3a", "'TWB' returns inside a Source_Data.zip member only",
     lambda: zip_edit(P("04_supplementary/Source_Data.zip"), "renal_contrast.csv", lambda b: b + b"\nTWB,1\n")),
    ("B3a", "'Taiwan<NBSP>Biobank' returns to the Declarations .docx",
     lambda: docx_edit(P("02_cover_declarations/DECLARATIONS.docx"), "Project name:", "Taiwan\u00a0Biobank. Project name:")),
    ("B3a", "'Taiwan / Biobank', wrapped over two lines, is added to the source-data manifest (a .md with no twin)",
     lambda: append(P("05_source_data/SOURCE_DATA_MANIFEST.md"), "\n\nA comparator from the Taiwan\nBiobank.\n")),
    ("B3a", "SupplFig6.pdf carries a two-line label 'KoGES-DM to Taiwan' / 'Biobank waist (WM)'",
     lambda: pdf_add_text(P("04_supplementary/SupplFig6.pdf"), "KoGES-DM to Taiwan\nBiobank waist (WM)")),
    ("B3b", "reference 56 cites the version DOI",
     lambda: swap_text(P("01_manuscript/REFERENCES_NUMBERED.md"), "Zenodo; 2026. https://doi.org/10.5281/zenodo.22813026",
                       "Zenodo; 2026. https://doi.org/10.5281/zenodo.22907603")),
    ("B3b", "the manuscript .docx's reference list drifts from the .md (entry 12)",
     lambda: swap_re(P("01_manuscript/REFERENCES_NUMBERED.md"), r"^12\. (\S+)", r"12. X\1", flags=re.M)),
    ("B3c", "one author-date map line is not renumbered",
     lambda: swap_re(P("01_manuscript/REFERENCES_NUMBERED.md"), r"^Swerdlow 2015 -> \[47\]$", "Swerdlow 2015 -> [48]", flags=re.M)),
    ("B3d", "one in-text citation is renumbered twice",
     lambda: swap_text(P("01_manuscript/DISCUSSION.md"), "Richardson et al. [49]", "Richardson et al. [48]")),
    ("B3e", "the deposit is cited from the Conclusions",
     lambda: swap_re(P("01_manuscript/CONCLUSIONS.md"), r"\.\s*\Z", " [56].\n")),
    ("B3f", "the letter says three comparator scripts",
     lambda: swap_text(LET, "The deposit excludes the two comparator scripts", "The deposit excludes the three comparator scripts")),
    ("B3g", "one S6c source-data ratio drifts from the saved file",
     lambda: csv_edit(P("05_source_data/fig5_source.csv"), lambda r: r["panel"] == "c" and r["row"] == "rs6567160", "b", "0.494")),
    ("D1", "one shipped .docx carries the internal paper label as its title again (mtime kept)",
     lambda: docx_title("02_cover_declarations/DECLARATIONS.docx", "CKM Paper 4 declarations")),
    ("B3h", "the letter's renumbered range drifts",
     lambda: swap_re(LET, r"became\s+47\u201355", "became 46\u201354")),
    # ---- numbers vs source (a mutation in the .md alone breaks the md/docx pair; a result-file one breaks both)
    ("N1", "the Methods' smallest margin", lambda: swap_text(P("01_manuscript/METHODS.md"),
                                                               "anywhere in the graph is 1.06\u00d7 (TC\u2192LDL)", "anywhere in the graph is 1.07\u00d7 (TC\u2192LDL)")),
    ("N2", "STROBE 12a's smallest margin", lambda: swap_text(P("02_cover_declarations/STROBE_MR_CHECKLIST.md"),
                                                               "its smallest value being 1.06\u00d7", "its smallest value being 1.05\u00d7")),
    ("N3", "the Methods' LDL->TC margin", lambda: swap_text(P("01_manuscript/METHODS.md"), "LDL\u2192TC (1.08\u00d7)", "LDL\u2192TC (1.09\u00d7)")),
    ("N4", "STROBE 12a names the wrong lipid edge", lambda: swap_text(P("02_cover_declarations/STROBE_MR_CHECKLIST.md"),
                                                                        "(TC\u2192LDL, LDL\u2192TC and TG\u2192HDL)", "(TC\u2192LDL, LDL\u2192TC and TC\u2192HDL)")),
    ("N5", "the Methods' concordance", lambda: swap_text(P("01_manuscript/METHODS.md"), "25-of-27 concordance", "26-of-27 concordance")),
    ("N6", "the Discussion's concordance after the 76-edge check",
     lambda: swap_text(P("01_manuscript/DISCUSSION.md"), "leaving concordance at 25 of 27", "leaving concordance at 25 of 28")),
    ("N6", "the manuscript .docx's Discussion alone says 24 of 27 (the Methods section of the .docx still says 25)",
     lambda: docx_edit(P("01_manuscript/CKM_Paper4_manuscript.docx"), "leaving concordance at 25 of 27",
                       "leaving concordance at 24 of 27", section="Discussion")),
    ("N7", "the allele-compatible CAD->SBP margin moves in the result file",
     lambda: csv_edit(R("steiger_sbp_strict.csv"), lambda r: r["exposure"] == "CAD" and r["outcome"] == "SBP", "margin_strict_floored", "1.9")),
    ("N8", "SM11 counts twelve SBP calls", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                               "none of the 11 calls changes", "none of the 12 calls changes")),
    ("N9", "the smallest cross-stage liability margin falls below the Methods' bound",
     lambda: csv_edit(R("steiger_margin.csv"), lambda r: r["exposure"] == "BMI" and r["outcome"] == "T2D", "margin", "2.25")),
    ("N10", "the largest 40-fold prevalence change moves",
     lambda: csv_edit(R("steiger_prevalence_40x.csv"), _max40, "rel_change", "0.052")),
    ("N10", "the Methods print the 'at most' bound rounded to nearest, below the maximum",
     lambda: swap_text(P("01_manuscript/METHODS.md"), "by at most 4.7%", "by at most 4.6%")),
    ("N11", "SM11's floor-free smallest margin", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                                     "moves from 1.06\u00d7 to 1.01\u00d7 (TC\u2192LDL)", "moves from 1.06\u00d7 to 1.02\u00d7 (TC\u2192LDL)")),
    ("N12", "SM11's LDL->TC floor-free margin", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                                    "LDL\u2192TC 1.12\u00d7", "LDL\u2192TC 1.13\u00d7")),
    ("N13", "SM11's smallest floor-free cross-stage margin", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                                                 "cross-stage margin is 2.34\u00d7", "cross-stage margin is 2.35\u00d7")),
    ("N14", "SM11's floor-free CAD->SBP quantitative margin", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                                                  "moves from 1.33\u00d7 to 1.37\u00d7", "moves from 1.33\u00d7 to 1.38\u00d7")),
    ("N15", "one binary-endpoint network edge is missing from the liability recomputation",
     lambda: csv_drop(R("steiger_network_liability.csv"), lambda r: r["exposure"] == "BMI" and r["outcome"] == "CAD")),
    ("N15", "the manuscript .docx's Discussion alone says 75 network edges (its Methods section still says 76)",
     lambda: docx_edit(P("01_manuscript/CKM_Paper4_manuscript.docx"), "for all 76 network edges", "for all 75 network edges",
                       section="Discussion")),
    ("N16", "T2D->HbA1c's floor-free margin moves",
     lambda: csv_edit(R("steiger_network_liability.csv"), lambda r: r["exposure"] == "T2D" and r["outcome"] == "HbA1c", "margin_exact", "1.25")),
    ("N17", "the Methods call T2D->HbA1c cross-stage", lambda: swap_text(P("01_manuscript/METHODS.md"),
                                                                          "(T2D\u2192HbA1c, within a stage)", "(T2D\u2192HbA1c, across stages)")),
    ("N18", "SM11's CAD->TC floored margin", lambda: swap_text(P("04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
                                                                 "CAD\u2192TC (1.88\u00d7)", "CAD\u2192TC (1.89\u00d7)")),
    ("N19", "one staging-graph call flips without the floor",
     lambda: csv_edit(R("steiger_margin_exact.csv"), lambda r: r["set"] == "staging" and r["exposure"] == "BMI" and r["outcome"] == "CAD", "flip", "TRUE")),
    # ---- quotations (Q3.x, Q4.x, Q5.x rungs are generated below from the verifier's lists)
    ("Q1", "a '> ' quotation that ships nowhere",
     lambda: swap_text(LET, "## 7. Positioning", "> A sentence that ships nowhere.\n\n## 7. Positioning")),
    ("Q2", "an unclassified quotation", lambda: swap_text(LET, "Every check that went red was examined",
                                                            'Every "red check" that went red was examined')),
    ("Q3.20", "the v4.6 Figure 4 PDF (no 'P < 0.05 in both' key) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG46, "03_main_figures", "Figure4.pdf"), P("03_main_figures/Figure4.pdf"))),
    ("Q4.1", "'clinically decisive' returns to the Introduction",
     lambda: swap_text(P("01_manuscript/INTRODUCTION.md"), "A clinically important question", "The clinically decisive question")),
    ("Q5.2", "'one table per worksheet' returns to the Declarations",
     lambda: swap_text(P("02_cover_declarations/DECLARATIONS.md"), "indexed by a contents sheet", "one table per worksheet")),
    ("Q6", "the header comment misnames the review",
     lambda: swap_text(LET, 'internal review, "Final Pre-submission Audit"', 'internal review, "Final Submission Audit"')),
    ("Q7", "'global offset' returns to the Methods",
     lambda: swap_text(P("01_manuscript/METHODS.md"), "fitting one multiplicative factor", "fitting one global offset factor")),
    ("Q8", "'(common driver)' returns to the Figure 2 legend",
     lambda: swap_text(P("01_manuscript/FIGURE_LEGENDS.md"), "with both CAD and HF in parallel", "with both CAD and HF (common driver) in parallel")),
    ("Q8", "'(Common driver)', capitalised, returns to the Figure 2 legend",
     lambda: swap_text(P("01_manuscript/FIGURE_LEGENDS.md"), "with both CAD and HF in parallel", "with both CAD and HF (Common driver) in parallel")),
    ("Q9", "the letter's abstract word count drifts", lambda: swap_text(LET, "349 Microsoft Word words", "348 Microsoft Word words")),
    ("Q10", "the letter's bullet length drifts", lambda: swap_text(LET, "(88 characters)", "(89 characters)")),
    ("Q11", "the title the letter says is kept is respelled in v4.7",
     lambda: swap_text(P("02_cover_declarations/TITLE_PAGE.md"), "**Adiposity-centred causal architecture of",
                       "**Adiposity-centered causal architecture of")),
    # ---- the final check's figure fixes (2026-09-28)
    ("G1", "the v4.6 Figure 2 PDF (panel-a note 'no CAD-independent ...') ships again",
     lambda: shutil.copy2(os.path.join(R_PKG46, "03_main_figures", "Figure2.pdf"), P("03_main_figures/Figure2.pdf"))),
    ("G1", "v4.6's panel-a note is planted back on the v4.7 Figure 2",
     lambda: pdf_add_text(P("03_main_figures/Figure2.pdf"), "no CAD-independent T2D\u2192HF association")),
    ("G2", "the v4.6 Figure 2 PDF (whole-number F labels) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG46, "03_main_figures", "Figure2.pdf"), P("03_main_figures/Figure2.pdf"))),
    ("G2", "a whole-number label 'F=12' is planted on Figure 2",
     lambda: pdf_add_text(P("03_main_figures/Figure2.pdf"), "F=12")),
    ("G2", "the source table's smallest conditional F moves to 12.31 and Figure 2 is not re-rendered",
     lambda: csv_edit(R("mvmr_cascade.csv"), lambda r: r["model"] == "HF_via_CAD" and r["exposure"] == "CAD", "cond_F", "12.31")),
    ("G3", "the v4.6 Figure 3 PDF (panel c's x axis blanked) ships again",
     lambda: shutil.copy2(os.path.join(R_PKG46, "03_main_figures", "Figure3.pdf"), P("03_main_figures/Figure3.pdf"))),
    # ---- midpoint audit
    ("M1", "the summary's midpoint split drifts",
     lambda: swap_text(LET, "| 85 (1 blocker, 8 major, 73 minor, 3 refuted) |", "| 85 (1 blocker, 8 major, 74 minor, 3 refuted) |")),
    ("M2", "the midpoint paragraph's agent count drifts",
     lambda: in_para("Midpoint", r"\bnineteen(\s+agents\s+audited)", r"eighteen\1")),
    ("M2", "the saved midpoint run lost its completeness critic (eighteen agents, the letter still says nineteen)",
     lambda: json_edit(MID, lambda j: j.__setitem__("critic", ""))),
    ("M3", "one auditor finding loses its verifier verdict",
     lambda: json_edit(MID, lambda j: j["res"][5]["v"]["verdicts"].pop(0))),
    ("M4", "the midpoint paragraph stops disclosing the verifier-raised finding",
     lambda: in_para("Midpoint", r"[;,]?\s+the\s+verifiers?\s+(?:found|added|returned)\s+[a-z-]+\s+(?:more|further)", "")),
    # ---- final audit, the verification table, the ladders and the suite record
    ("F1", "a placeholder returns", lambda: swap_text(LET, "## 10. What remains", "{{PENDING}}\n\n## 10. What remains")),
    ("F2", "the Final paragraph's finding count drifts from the saved final audit", final_count_up),
    ("F3", "the R11 ladder's line is missing from ladders.json", lambda: json_edit(LAD, lambda j: j.pop("r11"))),
    ("F4", "the saved R11 ladder recorded a miss", lambda: json_edit(LAD, lambda j: j["r11"].__setitem__("misses", ["X9"]))),
    ("F4", "the saved R7 ladder was a partial run (--fast/--only/--dry)", lambda: json_edit(LAD, lambda j: j["r7"].__setitem__("partial", True))),
    ("F4", "the saved R11 ladder left a check with no rung", lambda: json_edit(LAD, lambda j: j["r11"].__setitem__("unrunged", ["X9"]))),
    ("F5", "the saved R7 ladder ran against another r7 mutation script",
     lambda: json_edit(LAD, lambda j: j["r7"].__setitem__("script_md5", "0" * 32))),
    ("F5", "the saved R7 ladder exercised another r7 verifier", lambda: json_edit(LAD, lambda j: j["r7"].__setitem__("verifier_md5", "0" * 32))),
    ("F5", "the r11 verifier was edited after its ladder ran", lambda: json_edit(LAD, lambda j: j["r11"].__setitem__("verifier_md5", "0" * 32))),
    ("F5", "the letter was edited after the R11 ladder ran", lambda: json_edit(LAD, lambda j: j["r11"].__setitem__("letter_md5", "0" * 32))),
    ("F6", "the letter's suite row is one short", suite_row_down),
    ("F6", "the last suite run had verify_rebuttal_r10.py red",
     rec_edit(lambda j: j["results"]["verify_rebuttal_r10.py"].__setitem__("ok", False))),
    ("F6", "gate_package.py was edited after the last suite run",
     rec_edit(lambda j: j["results"]["gate_package.py"].__setitem__("md5", "0" * 32))),
    ("F6", "a file the suite reads changed after the last suite run",
     rec_edit(lambda j: j["inputs"].__setitem__(sorted(j["inputs"])[0], "0" * 16))),
    ("F6", "the last suite run's read-set does not cover this package",
     rec_edit(lambda j: j.__setitem__("inputs", {os.path.join(SCR, "verify_all.py"): sha16(os.path.join(SCR, "verify_all.py"))}))),
    ("F6", "there is no suite run record", lambda: os.remove(RUNREC)),
    ("F7", "the saved R11 ladder's control printed one check more than this verifier",
     lambda: json_edit(LAD, lambda j: j["r11"].__setitem__("checks_printed", j["r11"]["checks_printed"] + 1))),
    # ---- staleness and the package's integrity (T1.x and T2.x rungs are generated below)
    ("T2.2", "a v4.6 SupplFig6.pdf ships instead of the built one",
     lambda: shutil.copy2(os.path.join(R_PKG46, "04_supplementary", "SupplFig6.pdf"), P("04_supplementary/SupplFig6.pdf"))),
    ("Z1", "one archive member differs from the folder",
     lambda: zip_edit(ZIP, "01_manuscript/CONCLUSIONS.md", lambda b: b + b" ")),
    ("Z2", "a package file no longer matches the manifest", lambda: io.open(P("01_manuscript/CONCLUSIONS.md"), "a", encoding="utf-8").write(" ")),
    ("Z3", "a file of the frozen v4.6 package is edited", lambda: io.open(P46("01_manuscript/CONCLUSIONS.md"), "a", encoding="utf-8").write(" ")),
    # ---- the change register
    ("A1", "a register line is duplicated",
     lambda: swap_re(LET, r"^(- `ABSTRACT\.md`: .*)$", r"\1\n\1", flags=re.M)),
    ("A2", "the Abstract's Background change loses its anchor",
     lambda: swap_text(LET, "- `ABSTRACT.md`: \u00abis genetically unresolved\u00bb; ", "- `ABSTRACT.md`: ")),
    ("A2", "an Introduction anchor points at unchanged words of its changed paragraph",
     lambda: swap_text(LET, "\u00abA clinically important question\u00bb", "\u00abwhether adiposity and diabetes reach heart failure\u00bb")),
    ("A2", "an unregistered edit to an unchanged v4.7 Introduction paragraph", unregistered_intro_edit),
    ("A2", "Table 1: the deleted: anchor for the split title-and-legend paragraph is dropped",
     lambda: swap_text(LET, "; deleted: \u00ab**Table 1. Graded synthesis of the study's claims.** Each claim\u00bb", "")),
    ("A2", "Table 1: the moved legend is also reworded (no longer verbatim moved text)",
     lambda: swap_text(P("01_manuscript/TABLES.md"), "Each claim is placed in the evidence tier it reaches",
                       "Each claim is placed in the tier it reaches")),
    ("A3", "an unchanged v4.6 Introduction paragraph disappears from v4.7", drop_unchanged_intro),
    ("A4", "the Discussion's renumber-only count drifts",
     lambda: swap_text(LET, "renumbered only: 4 paragraphs", "renumbered only: 3 paragraphs")),
    ("A5", "an anchor names only unchanged text",
     lambda: swap_text(LET, "- `ABSTRACT.md`: ", "- `ABSTRACT.md`: \u00abConclusions.\u00bb; ")),
    ("A5", "a deleted: anchor names words v4.7 still carries",
     lambda: swap_text(LET, "- `METHODS.md`: ", "- `METHODS.md`: deleted: \u00abSteiger directionality\u00bb; ")),
    # 29 September 2026: every in-scope .md changed this round, so the register cannot be made to name a real unchanged
    # file; instead one registered file's change is reverted, which leaves the register naming a file that did not change.
    ("A6", "the register names a file that did not change (v4.6's CONCLUSIONS.md ships again)",
     lambda: shutil.copy2(os.path.join(R_PKG46, "01_manuscript", "CONCLUSIONS.md"), P("01_manuscript/CONCLUSIONS.md"))),
    ("A7", "the cover letter carries another date",
     lambda: swap_re(P("02_cover_declarations/COVER_LETTER.md"), r"^[A-Z][a-z]+ \d{1,2}, \d{4}$", "January 1, 2026",
                   flags=re.M)),   # 29 September 2026: any date line, not one build day's
    ("A8", "an anchored Discussion paragraph gains an unregistered edit ('strong evidence' -> 'decisive evidence')",
     lambda: swap_text(P("01_manuscript/DISCUSSION.md"), "strong evidence for CAD\u2192HF", "decisive evidence for CAD\u2192HF")),
    ("A8", "an anchored Results paragraph gains an unregistered number change ('(0.89' -> '(0.80')",
     lambda: swap_text(P("01_manuscript/RESULTS.md"), "(0.89", "(0.80")),
    ("A8", "a register line's diff digest no longer describes its file", register_digest_off),
    # ---- section 8's process claims
    # 1 October 2026: r4 now carries a dated round-11 comment and the R4 letter a dated note (its legend check was
    # re-pointed), so these rungs list r1, which has a letter with no round-11 note and no verifier at all.
    ("P1", "section 8 says r1 was re-pointed (no r1 verifier carries a dated round-11 comment)",
     lambda: swap_text(LET, "  - r8: the S6 legend;", "  - r1: the S6 legend;\n  - r8: the S6 legend;")),
    ("P2", "section 8 says r1 was re-pointed (the R1 letter carries no dated round-11 note)",
     lambda: swap_text(LET, "  - r8: the S6 legend;", "  - r1: the S6 legend;\n  - r8: the S6 legend;")),
    ("P3", "section 8 names a gate that does not exist",
     lambda: swap_text(LET, "**Gate F35** now requires", "**Gate F99** now requires")),
]

# Checks no rung can reach without writing the real tree, each with its reason (reported, never silently skipped)
NOT_MUTATED = {
    "T1.11": "SupplFig6.pdf, its generator fig5.R and its input fig5_source.csv are all read from the build tree "
             "(figures/), which the ladder never writes; the shipped copy is T2.2's",
}

# The package changes verify_rebuttal_r11.py showed are needed (N10, B2m: an 'at most' bound is the maximum rounded
# UP, 4.611% -> 4.7%). Applied to the SCRATCH package only, in fixture mode, at XML level; each is the lead's to-do.
PACKAGE_CHANGES = [
    ("01_manuscript/METHODS.md", "at most 4.6%", "at most 4.7%", "N10: the Methods' 40-fold bound"),
    ("01_manuscript/CKM_Paper4_manuscript.docx", "at most 4.6%", "at most 4.7%", "N10: the manuscript .docx's Methods bound"),
    ("02_cover_declarations/STROBE_MR_CHECKLIST.md", "at most 4.6%", "at most 4.7%", "N10: STROBE 12a's bound (.md)"),
    ("02_cover_declarations/STROBE_MR_CHECKLIST.docx", "at most 4.6%", "at most 4.7%", "N10: STROBE 12a's bound (.docx)"),
    (XL, "by at most 4.6%", "by at most 4.7%", "B2m: the S20 caption's bound (shipped and built workbook)"),
]

# The letter changes verify_rebuttal_r11.py showed are needed (checks S5, Q4.5, M4, A2, A3, A4). They are applied to
# the SCRATCH letter only, in fixture mode, so that the control can be green; each is also the lead's to-do. The A8
# digests and the section 6/9 fills are added after these.
LETTER_CHANGES = [
    ("| 1 | \u00a73 item 1: release the exact v4.6 code |", "| 1 | \u00a71, \u00a73 item 1 and \u00a714 step 3: release the exact v4.6 code |",
     "S5: item 1 also answers review \u00a71 (the pause table) and \u00a714 step 3"),
    ('| 8 | \u00a74 item 5: global "offset" terminology |', '| 8 | \u00a74 item 5 and \u00a711: global "offset" terminology |',
     "S5: item 8 also answers review \u00a711 (the cross-file register)"),
    ('| 22 | \u00a77: Research Insights "estimated" |', '| 22 | \u00a76.3 and \u00a77: Research Insights "estimated" |',
     "S5: item 22 also answers review \u00a76.3"),
    ("| 43 | \u00a712.1: the journal's CKM collection |", "| 43 | \u00a72.4 and \u00a712.1: the journal's CKM collection |",
     "S5: item 43 also answers review \u00a72.4"),
    ('the Methods\' "every cross-stage call clears 1.9\u00d7" was false', 'the Methods\' "every cross-stage direction call clears 1.9\u00d7" was false',
     "Q4.5: quote v4.6's Methods verbatim"),
    ("three refuted. The blocker was the release", "three refuted; the verifiers found one more, minor. The blocker was the release",
     "M4: disclose the verifier-raised finding NEW-L4v-01"),
    ("; \u00abindexed by a contents sheet\u00bb\n- `STROBE_MR_CHECKLIST.md`",
     "; \u00abindexed by a contents sheet\u00bb; \u00ab| .docx |\u00bb; \u00ab| .zip |\u00bb\n- `STROBE_MR_CHECKLIST.md`",
     "A2: register the Additional-file format cells DOCX/ZIP -> .docx/.zip"),
    ("\u00abderived result tables it produces\u00bb\n- `TITLE_PAGE.md`",
     "\u00abderived result tables it produces\u00bb; \u00abwere recorded before that refit was run, after the univariable\u00bb; "
     "deleted: \u00ab(TPMI, Taiwan Biobank, ApoB)\u00bb\n- `TITLE_PAGE.md`",
     "A2: register STROBE 9b's rewording and 4c's deletion"),
    ("- `REFERENCES_NUMBERED.md`: \u00ab56. Nguyen ST\u00bb; \u00abNguyen 2026 -> [56]\u00bb\n",
     "- `REFERENCES_NUMBERED.md`: \u00ab56. Nguyen ST\u00bb; \u00abNguyen 2026 -> [56]\u00bb; deleted: \u00ab47. Wei CY\u00bb; "
     "deleted: \u00abWei 2021 -> [47]\u00bb; renumbered only: 18 entries and map lines\n",
     "A3/A4: register the dropped Wei entry and map line, and the 18 renumbered list lines"),
]


def _suite():
    va = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
    return re.findall(r'\("([A-Za-z0-9_]+\.py)"', re.search(r"^SUITE = \[(.*?)^\]", va, re.S | re.M).group(1))


def write_runrec():
    """The suite run record the verifier's F6 reads here: every member green with its current md5, over a read-set
    of the real package's files (unchanged while the ladder runs). By construction, like ladders.json."""
    rec = {"recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "complete": True, "suite": _suite(),
           "results": {s: {"ok": True, "rc": 0, "md5": md5f(os.path.join(SCR, s))} for s in _suite()},
           "inputs": {p: sha16(p) for p in sorted(os.path.join(dp, f) for dp, _, fs in os.walk(R_PKG) for f in fs)}}
    io.open(RUNREC, "w", encoding="utf-8").write(json.dumps(rec))


def write_ladders(let_text, checks_printed=None):
    """The ladders.json the verifier reads here: consistent with the letter's section-9 rows, the current scripts
    and the scratch letter."""
    lad = {}
    for nm, key, scr, ver in (("R7", "r7", "verify_rebuttal_r7_mutations.py", "verify_rebuttal_r7.py"),
                              ("R11", "r11", "verify_rebuttal_r11_mutations.py", "verify_rebuttal_r11.py")):
        m = re.search(rf"\| {nm} mutation ladder \| (\d+) / (\d+) rungs", let_text)
        if m:
            lad[key] = {"rungs": int(m.group(2)), "tripped": int(m.group(1)), "misses": [], "refused": [], "orphans": [],
                        "control_green": True, "script_md5": md5f(os.path.join(SCR, scr)), "verifier_md5": md5f(os.path.join(SCR, ver))}
            if key == "r7":
                lad[key]["partial"] = False
            else:
                lad[key].update({"unrunged": [], "letter_md5": md5f(LET), "checks_printed": checks_printed})
    io.open(LAD, "w", encoding="utf-8").write(json.dumps(lad))


# ------------------------------------------------------------------------------------------ fixture
_let = io.open(LET, encoding="utf-8").read()
FIXTURE = "{{" in _let
applied, already, pkg_applied = [], [], []
if FIXTURE:
    # 1. the package changes, at XML level, then the scratch manifest and archive regenerated to match
    _changed = set()
    for rel, old, new, why in PACKAGE_CHANGES:
        p = P(rel)
        body = open(p, "rb").read()
        if rel.endswith(".md"):
            t = body.decode("utf-8")
            if t.count(old) == 1:
                st = os.stat(p)
                io.open(p, "w", encoding="utf-8", newline="").write(t.replace(old, new))
                os.utime(p, (st.st_atime, st.st_mtime))
                pkg_applied.append(why)
                _changed.add(rel)
            elif t.count(old) or new not in t:
                print(f"FIXTURE REFUSED: {why}: target occurs {t.count(old)}x and the replacement is absent")
                sys.exit(2)
        else:
            try:
                ooxml_replace(p, old, new)
                if rel == XL:                      # the build tree's workbook is the shipped one (T2.1)
                    shutil.copy2(p, BUILT)
                pkg_applied.append(why)
                _changed.add(rel)
            except Refuse as e:
                with zipfile.ZipFile(p) as z:
                    if not any(new.encode("utf-8") in z.read(n) for n in z.namelist() if n.endswith(".xml")):
                        print(f"FIXTURE REFUSED: {why}: {e}")
                        sys.exit(2)
    if _changed:
        _man = P("MANIFEST_checksums.txt")
        mt = io.open(_man, encoding="utf-8").read()
        for rel in _changed:
            b = open(P(rel), "rb").read()
            mt, k = re.subn(rf"^[0-9a-f]{{32}}(\s+)\d+(\s+){re.escape(rel)}\s*$",
                            lambda m: f"{hashlib.md5(b).hexdigest()}{m.group(1)}{len(b)}{m.group(2)}{rel}", mt, flags=re.M)
            if k != 1:
                print(f"FIXTURE REFUSED: {rel} has {k} manifest rows")
                sys.exit(2)
        io.open(_man, "w", encoding="utf-8", newline="").write(mt)
        for rel in sorted(_changed) + ["MANIFEST_checksums.txt"]:
            _b = open(P(rel), "rb").read()
            zip_edit(ZIP, "/" + rel, lambda _x, _b=_b: _b)
        os.utime(ZIP, None)                        # written after the manifest (Z1)
    # 2. the letter changes
    for old, new, why in LETTER_CHANGES:
        if _let.count(old) == 1:
            _let = _let.replace(old, new)
            applied.append(why)
        elif _let.count(old) == 0 and new in _let:
            already.append(why)
        else:
            print(f"FIXTURE REFUSED: {why}: target occurs {_let.count(old)}x and the replacement is absent")
            sys.exit(2)
    # 3. the Final paragraph and the section-9 rows
    shutil.copy2(R_FIN if os.path.isfile(R_FIN) else R_MID, FIN)
    _exp = json.loads(subprocess.run([sys.executable, VER, "--expect-final", FIN], capture_output=True, text=True,
                                     encoding="utf-8", env=ENV).stdout.strip().split("\n")[-1])
    _final = (f"**Final.** After the midpoint fixes, {_exp['agents']} agents audited the rebuilt package over {_exp['lenses']} lenses. "
              f"They returned {_exp['n']} findings: {_exp['split']}" + (f"; the verifiers found {_exp['new']} more" if _exp["new"] else "") + ".")
    _n = len(_suite())
    _rows = (f"| `verify_all.py` ({_n} scripts) | {_n} / {_n} green |\n"
             f"| R7 mutation ladder | 203 / 203 rungs trip the check they name; 0 missed |\n"
             f"| R11 mutation ladder | {{RUNGS}} / {{RUNGS}} rungs trip the check they name; 0 missed |")
    for _ph, _txt in (("{{FINAL_AUDIT}}", _final), ("{{VERIFY_ROWS}}", _rows)):
        if _let.count(_ph) != 1:
            print(f"FIXTURE REFUSED: {_ph} occurs {_let.count(_ph)}x")
            sys.exit(2)
        _let = _let.replace(_ph, _txt)
    io.open(LET, "w", encoding="utf-8", newline="").write(_let)
elif os.path.isfile(R_FIN):
    shutil.copy2(R_FIN, FIN)
write_runrec()

# ------------------------------------------------------------------------------------------ generated rungs
_vsrc = io.open(VER, encoding="utf-8").read()
_g = {}
exec(_vsrc[_vsrc.index('_MS = "01_manuscript/'):_vsrc.index("QREVIEW = [")], _g)      # QNEW, QOLD, QINTRO as the verifier has them
_DISPS = ["Applied as written", "Applied as adapted", "Done differently", "Not adopted", "No action needed"]


def _phrase_rx(frag):
    """A regex for a qn()-normalised phrase in raw text: spaces may be line breaks or markdown emphasis, arrows may
    carry spaces."""
    out = []
    for ch in frag:
        out.append(r"[\s*]+" if ch == " " else r"\s*\u2192\s*" if ch == "\u2192" else re.escape(ch))
    return "".join(out)


def _qn(s):
    return re.sub(r"\s*\u2192\s*", "\u2192", norm(s))


def revert_new(phrase, where):
    parts = [_qn(x).strip(" ,;") for x in phrase.split("\u2026") if _qn(x).strip(" ,;")]
    long_ = max(parts, key=len)
    rel = next((w for w in where if w.endswith(".md")), None) or next((w for w in where if w.endswith((".xlsx", ".pdf"))), None)
    if rel is None:
        raise Refuse(f"no .md, .xlsx or .pdf surface for {phrase[:40]!r}")
    if rel.endswith(".md"):
        t = io.open(P(rel), encoding="utf-8").read()
        t2, k = re.subn(_phrase_rx(long_), "REVERTED", t)
        if not k:
            raise Refuse(f"{long_[:50]!r} not found in {rel}")
        io.open(P(rel), "w", encoding="utf-8", newline="").write(t2)
    elif rel.endswith(".xlsx"):
        xl_sub_all(_phrase_rx(long_), "REVERTED")
    else:
        shutil.copy2(P46(rel), P(rel))           # the v4.6 figure, which does not carry it


def add_para(rel, text):
    append(P(rel), f"\n\n{text}\n")


def _flipcase(s):
    i = next(k for k, c in enumerate(s) if c.isalpha())
    return s[:i] + (s[i].lower() if s[i].isupper() else s[i].upper()) + s[i + 1:]


def generated_rungs(printed):
    out = []
    for i, d in enumerate(_DISPS, 1):
        if f"S4.{i}" in printed and i > 1:
            out.append((f"S4.{i}", f"the first '{d}' row of section 3 becomes 'Applied as written'",
                        lambda d=d: _swap_first_disp(d)))
    _MSD = P("01_manuscript/CKM_Paper4_manuscript.docx")
    b1b = {2: ("md", "02_cover_declarations/DECLARATIONS.md", lambda u: u.startswith("Availability of data and materials.")),
           3: ("md", "02_cover_declarations/DECLARATIONS.md", lambda u: u.startswith("Archived version:")),
           4: ("md", "02_cover_declarations/STROBE_MR_CHECKLIST.md", lambda u: u.startswith("| 19.")),
           5: ("md", "02_cover_declarations/COVER_LETTER.md", lambda u: "archived on Zenodo" in u),
           6: ("dx", _MSD, "Methods", lambda u: "Code availability" in u),
           7: ("dx", _MSD, "Declarations", lambda u: u.startswith("Availability of data and materials.")),
           8: ("dx", P("02_cover_declarations/DECLARATIONS.docx"), None, lambda u: u.startswith("Availability of data and materials.")),
           10: ("dx", P("02_cover_declarations/COVER_LETTER.docx"), None, lambda u: "archived on Zenodo" in u),
           11: ("dx", P("02_cover_declarations/DECLARATIONS.docx"), None, lambda u: u.startswith("Archived version:")),
           12: ("dx", _MSD, "Declarations", lambda u: u.startswith("Archived version:"))}
    for i, spec in b1b.items():
        if spec[0] == "md":
            fn = (lambda spec=spec: md_unit_swap(P(spec[1]), spec[2], "release v1.2.4", "release v1.2.5"))
        else:
            fn = (lambda spec=spec: docx_edit(spec[1], "release v1.2.4", "release v1.2.5", section=spec[2], pred=spec[3]))
        out.append((f"B1b.{i}", f"one B1b.{i} unit names the unreleased 'release v1.2.5'", fn))
    out.append(("B1b.1", "the Methods name the released v1.2.3 instead of v1.2.4",
                lambda: swap_text(P("01_manuscript/METHODS.md"), "archived on Zenodo as release v1.2.4 (DOI", "archived on Zenodo as release v1.2.3 (DOI")))
    out.append(("B1b.9", "the STROBE .docx item 19 cell cites a version record instead of the concept DOI",
                lambda: swap_docx(P("02_cover_declarations/STROBE_MR_CHECKLIST.docx"), "release v1.2.4 (https://doi.org/10.5281/zenodo.22813026)",
                                  "release v1.2.4 (https://doi.org/10.5281/zenodo.22907603)")))
    for i, (q, where) in enumerate(_g["QNEW"], 1):
        if f"Q3.{i}" in printed and i != 20:
            out.append((f"Q3.{i}", f"the new wording is reverted where it was written ({where[0].split('/')[-1]}): {q[:40]!r}",
                        lambda q=q, where=where: revert_new(q, where)))
    for i, q in enumerate(_g["QOLD"], 1):
        if f"Q4.{i}" in printed and i != 1:
            out.append((f"Q4.{i}", f"the retired wording returns, first letter re-cased, to the Conclusions: {q!r}",
                        lambda q=q: add_para("01_manuscript/CONCLUSIONS.md", f"{_flipcase(q)} appears here.")))
    for i, q in enumerate(_g["QINTRO"], 1):
        if f"Q5.{i}" in printed and i != 2:
            out.append((f"Q5.{i}", f"the wording fixed within this round returns, re-cased, to the Conclusions: {q!r}",
                        lambda q=q: add_para("01_manuscript/CONCLUSIONS.md", f"{_flipcase(q)} appears here.")))
    t1 = {1: "steiger_lor.csv", 2: "steiger_prevalence_sweep.csv", 3: "steiger_prevalence_40x.csv", 4: "steiger_margin.csv",
          5: "steiger_margin_exact.csv", 6: "steiger_network_exact.csv", 7: "steiger_network_liability.csv",
          8: "steiger_sbp_strict.csv", 9: "koges_dm_bmi_persnp_wald.csv"}
    for i, f in t1.items():
        out.append((f"T1.{i}", f"{f} is older than the script that writes it", lambda f=f: old_mtime(R(f))))
    out.append(("T1.10", "fig5_source.csv is older than its input (the saved per-SNP Wald file was rewritten)",
                lambda: future_mtime(R("koges_dm_bmi_persnp_wald.csv"))))
    out.append(("T1.12", "the build tree's workbook is older than build_supp_tables.py", lambda: old_mtime(BUILT)))
    out.append(("T2.1", "the build tree's workbook differs from the shipped one (rebuilt after the package was cut)",
                lambda: io.open(BUILT, "ab").write(b"\x00")))
    out.append(("T2.3", "the shipped fig5_source.csv is not the built one", lambda: append(P("05_source_data/fig5_source.csv"), "\n")))
    out.append(("T2.4", "the shipped per-SNP Wald file is not the saved one",
                lambda: append(P("05_source_data/koges_dm_bmi_persnp_wald.csv"), "\n")))
    return out


def _swap_first_disp(d):
    t = io.open(LET, encoding="utf-8").read()
    m = re.search(rf"^(\| \d+ \| [^|\n]+ \| ){re.escape(d)}( \|)", t, flags=re.M)
    if not m:
        raise Refuse(f"no section-3 row reads {d!r}")
    io.open(LET, "w", encoding="utf-8", newline="").write(t[:m.start()] + m.group(1) + "Applied as written" + m.group(2) + t[m.end():])


def snapshot():
    snap = os.path.join(WORK, "_snap")
    if os.path.isdir(snap):
        shutil.rmtree(snap)
    os.makedirs(snap)
    for d, s in ((PKG, "pkg"), (PKG46, "pkg46"), (RES, "results"), (EXTRA, "extra")):
        shutil.copytree(d, os.path.join(snap, s))
    for f, s in ((LET, "letter.md"), (ZIP, "pkg.zip"), (MID, "midpoint.json"), (LAD, "ladders.json"), (COUNTS, "counts.R"),
                 (BUILT, "built.xlsx"), (RUNREC, "runrec.json")) + (((FIN, "final.json"),) if os.path.isfile(FIN) else ()):
        shutil.copy2(f, os.path.join(snap, s))
    return snap


def restore(snap):
    for d, s in ((PKG, "pkg"), (PKG46, "pkg46"), (RES, "results"), (EXTRA, "extra")):
        shutil.rmtree(d)
        shutil.copytree(os.path.join(snap, s), d)
    for f, s in ((LET, "letter.md"), (ZIP, "pkg.zip"), (MID, "midpoint.json"), (LAD, "ladders.json"), (COUNTS, "counts.R"),
                 (FIN, "final.json"), (BUILT, "built.xlsx"), (RUNREC, "runrec.json")):
        if os.path.isfile(os.path.join(snap, s)):
            shutil.copy2(os.path.join(snap, s), f)


# ------------------------------------------------------------------------------------------ control
# The register digests (A8) and the check count (F7) are read from the verifier, on the scratch copies as completed.
write_ladders(_let)
_, _printed0, _, _out0 = run()
_dig = re.search(r"^REGISTER-DIGESTS: (\{.*\})$", _out0, flags=re.M)
_dig = json.loads(_dig.group(1)) if _dig else {}
if FIXTURE:
    _let = io.open(LET, encoding="utf-8").read()
    _nd = 0
    for f, d in _dig.items():
        m = re.search(rf"^- `{re.escape(f)}`: .*$", _let, flags=re.M)
        if not m:
            continue
        line = m.group(0)
        new = re.sub(r"\bdiff [0-9a-f]{8}\b", f"diff {d}", line) if re.search(r"\bdiff [0-9a-f]{8}\b", line) else f"{line}; diff {d}"
        if new != line:
            _let = _let.replace(line, new)
            _nd += 1
    if _nd:
        applied.append(f"A8: add 'diff <digest>' to {_nd} register lines, as REGISTER-DIGESTS prints them")
    io.open(LET, "w", encoding="utf-8", newline="").write(_let)
# the check count (the placeholder {RUNGS} is filled once the generated rungs are known)
_gen = generated_rungs(set(_printed0))
ALL = RUNGS + _gen
if FIXTURE:
    _let = io.open(LET, encoding="utf-8").read().replace("{RUNGS} / {RUNGS}", f"{len(ALL)} / {len(ALL)}")
    io.open(LET, "w", encoding="utf-8", newline="").write(_let)
_let = io.open(LET, encoding="utf-8").read()
write_ladders(_let)
_, _printed1, _, _ = run()
write_ladders(_let, checks_printed=len(_printed1))

print(f"verify_rebuttal_r11_mutations \u2014 {len(ALL)} rungs ({len(RUNGS)} written, {len(_gen)} generated); scratch {WORK}")
if FIXTURE:
    print(f"FIXTURE MODE: the real letter still has placeholders. The scratch copies were completed with {len(pkg_applied)} "
          f"package change(s) and {len(applied)} letter change(s) the verifier requires ({len(already)} already in the letter), "
          f"a Final paragraph from {'final.json' if os.path.isfile(R_FIN) else 'midpoint.json (the final audit is not saved yet)'}, "
          f"and section-9 rows:")
    for w in pkg_applied:
        print(f"   package: {w}")
    for w in applied:
        print(f"   applied: {w}")
    for w in already:
        print(f"   already in the letter: {w}")
failed, printed, m, out = run()
if failed or not m:
    print("CONTROL NOT GREEN \u2014 the ladder cannot run:")
    print("\n".join(l for l in out.split("\n") if "FAIL" in l or "Traceback" in l or "Error" in l)[:4000])
    shutil.rmtree(WORK, ignore_errors=True)
    sys.exit(2)
print(f"CONTROL (unmutated copies): {m.group(1)} verified, 0 FAILED\n")
_let_md5 = md5f(LET)
SNAP = snapshot()
trip, miss, refused = 0, [], []
for i, (cid, defect, apply) in enumerate(ALL, 1):
    try:
        apply()
    except Refuse as e:
        refused.append(cid)
        print(f"[{i:3d}/{len(ALL)}] \u2717 REFUSED  {cid}: {defect}\n          {e}")
        restore(SNAP)
        continue
    failed, _, m, out = run()
    ok = cid in failed and m is not None
    if ok:
        trip += 1
    else:
        miss.append(f"{cid}: {defect}")
    also = [f for f in failed if f != cid]
    print(f"[{i:3d}/{len(ALL)}] {'  TRIPPED' if ok else '\u2717 MISSED '}  {cid}: {defect}"
          + (f"\n          also red: {also[:6]}" if also and ok else "")
          + ("" if ok else f"\n          red instead: {failed[:6]}" + ("" if m else " (the verifier did not finish)")))
    restore(SNAP)
_fam = lambda c: c.split(".")[0]
families = sorted({_fam(c) for c in printed})
orphans = sorted(set(families) - {_fam(c) for c, _, _ in ALL})
_named = {c for c, _, _ in ALL}
unrunged = [c for c in printed if c not in _named and c not in NOT_MUTATED]
shutil.rmtree(WORK, ignore_errors=True)
print(f"\nLADDER: {trip}/{len(ALL)} rungs tripped the check they name; {len(miss)} missed; {len(refused)} refused; "
      f"{len([c for c in printed if c in _named])}/{len(printed)} checks named by a rung; not mutated (with a reason): "
      f"{sorted(c for c in printed if c in NOT_MUTATED)}; unrunged: {unrunged}; {len(orphans)} families without a rung {orphans}")
for c in sorted(c for c in printed if c in NOT_MUTATED):
    print(f"   not mutated {c}: {NOT_MUTATED[c]}")
print("LADDER-JSON: " + json.dumps({"rungs": len(ALL), "tripped": trip, "misses": miss, "refused": refused,
                                    "orphans": orphans, "unrunged": unrunged,
                                    "not_mutated": {c: NOT_MUTATED[c] for c in printed if c in NOT_MUTATED},
                                    "control_green": True, "fixture": FIXTURE,
                                    "fixture_letter_changes": applied, "fixture_package_changes": pkg_applied,
                                    "families": len(families), "checks_printed": len(printed),
                                    "checks_with_rung": len([c for c in printed if c in _named]),
                                    "seconds": round(time.time() - T0),
                                    "script_md5": md5f(os.path.abspath(__file__)), "verifier_md5": md5f(VER),
                                    "letter_md5": _let_md5}, ensure_ascii=False))
sys.exit(0 if trip == len(ALL) and not refused and not orphans and not unrunged else 1)
