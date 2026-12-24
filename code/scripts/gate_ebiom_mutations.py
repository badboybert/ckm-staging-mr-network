# -*- coding: utf-8 -*-
"""Mutation ladder for gate_ebiom.py (P3a, 2026-12-23). Each mutation edits a COPY (figures/ files, the docx, the workbook or
the v4.11 package; never the real files), asserts its target is UNIQUE (a missing or repeated target refuses loudly), runs the
whole gate suite on the copy and requires the gate it NAMES to fail (ids matched exactly, so EB-1 is never satisfied by EB-10).

    python -s gate_ebiom_mutations.py          -> 'EBIOM MUTATIONS: <n> TRIPPED, <m> MISSED'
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

import copy, io, os, re, shutil, subprocess, sys, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
IB = os.path.dirname(HERE)
P4 = os.path.dirname(IB)
FIG = os.path.join(IB, "figures")
MAN = os.path.join(IB, "manuscript")
DOCX = os.path.join(MAN, "CKM_Paper4_eBioMedicine_manuscript.docx")
sys.path.insert(0, HERE)
import lib_package as LP
import docx
import openpyxl

WORK = tempfile.mkdtemp(prefix="ebiom_mut_")


class Refuse(Exception):
    pass


def fresh():
    d = tempfile.mkdtemp(dir=WORK)
    fd = os.path.join(d, "figures"); os.makedirs(os.path.join(fd, "data"))
    for n in os.listdir(FIG):
        if n.endswith(".md") or n == "Figure4.pdf":
            shutil.copy2(os.path.join(FIG, n), fd)
    for n in os.listdir(os.path.join(FIG, "data")):
        if n.startswith("fig4_"):
            shutil.copy2(os.path.join(FIG, "data", n), os.path.join(fd, "data"))
    md = os.path.join(d, "man"); os.makedirs(md)
    shutil.copy2(DOCX, md); shutil.copy2(os.path.join(MAN, "HOUSE_STYLE_LOG.tsv"), md)
    return d, fd, os.path.join(md, os.path.basename(DOCX))


def sub_file(path, old, new):
    t = open(path, "rb").read().decode("utf-8")
    if t.count(old) != 1:
        raise Refuse(f"target occurs {t.count(old)} times in {os.path.basename(path)}: {old[:60]!r}")
    open(path, "wb").write(t.replace(old, new).encode("utf-8"))


def docx_edit(path, fn):
    d = docx.Document(path)
    fn(d)
    d.save(path)


def para_run(d, needle, sup=None):
    hits = [(p, r) for p in d.paragraphs for r in p.runs if needle in r.text and (sup is None or bool(r.font.superscript) == sup)]
    if len(hits) != 1:
        raise Refuse(f"run target {needle!r} occurs {len(hits)} times")
    return hits[0]


def heading(d, text):
    h = [p for p in d.paragraphs if p.style.name.startswith("Heading") and p.text == text]
    if len(h) != 1:
        raise Refuse(f"heading {text!r} occurs {len(h)} times")
    return h[0]


def m_rename_heading(old, new):
    return lambda d: setattr(heading(d, old).runs[0], "text", new)


def m_run_replace(needle, old, new, sup=None):
    def f(d):
        p, r = para_run(d, needle, sup)
        if r.text.count(old) != 1:
            raise Refuse(f"{old!r} not unique in its run")
        r.text = r.text.replace(old, new)
    return f


def m_author_ph(d):
    """IR1e: the Contributors names replaced by the old placeholder (EB-34 now passes, so it can be shown to trip)."""
    who = "S.T.N., T.H.N. and B.C.-M.T. directly accessed"
    p = [q for q in d.paragraphs if who in q.text]
    if len(p) != 1:
        raise Refuse("Contributors data-access sentence not found once")
    p[0].add_run(" [AUTHOR: names]")


def m_add_words(d):
    p = [p for p in d.paragraphs if p.text.startswith("Findings")]
    if len(p) != 1:
        raise Refuse("Findings paragraph")
    # Round 2: sized to land ONE word over the limit (a fixed five words went under-powered once the abstract fell to 243).
    n = sum(len(q.text.split()) for q in d.paragraphs if q.text.startswith(("Background", "Methods ", "Findings", "Interpretation", "Funding")))
    k = 251 - n
    if k < 1:
        raise Refuse(f"abstract already at {n} words")
    p[0].add_run(" " + " ".join(["word"] * k))


def m_ric_sup(d):
    p = [p for p in d.paragraphs if p.text.startswith("We searched PubMed")]
    if len(p) != 1:
        raise Refuse("RiC paragraph")
    p[0].add_run("5").font.superscript = True


def m_cite(kind):
    def f(d):
        last = None
        for p in d.paragraphs:
            if p.style.name == "Heading 1" and p.text == "References":
                break
            for r in p.runs:
                if r.font.superscript and re.fullmatch(r"[\d,–]+", r.text):
                    last = (p, r)
        allnums = [r.text for p in d.paragraphs for r in p.runs if r.font.superscript]
        # the number that is cited exactly once, in a run of its own
        single = [r for p in d.paragraphs for r in p.runs if r.font.superscript and re.fullmatch(r"\d+", r.text)
                  and sum(1 for x in allnums if re.search(rf"(?<![\d–]){r.text}(?![\d–])", x)) == 1]
        if not single:
            raise Refuse("no citation number cited exactly once in its own run")
        r = single[-1]
        if kind == "delete":
            r.text = ""
        else:
            r.font.superscript = False
    return f


def m_table_wide(d):
    from docx.oxml.ns import qn
    g = d.tables[0]._tbl.tblGrid.findall(qn("w:gridCol"))[0]
    g.set(qn("w:w"), str(int(g.get(qn("w:w"))) + 3000))


def m_author(d):
    d.core_properties.author = "python-docx"


def m_ref_url(d):
    p = [p for p in d.paragraphs if "Neale Lab. UK Biobank GWAS results" in p.text]
    if len(p) != 1:
        raise Refuse("Neale reference")
    for r in p[0].runs:
        r.text = r.text.replace(" Available from: http://www.nealelab.is/uk-biobank", "")


def wb_mutate(path):
    wb = openpyxl.load_workbook(path)
    ws = wb["S2_full_network"] if "S2_full_network" in wb.sheetnames else wb[wb.sheetnames[2]]
    c = ws.cell(5, 3)
    c.value = (str(c.value) + "x") if c.value is not None else "x"
    wb.save(path)


# ---- Round 3 (VERIFY_P3A Majors 1-4, 6, 7)
def _body_sups(d):
    out = []
    for p in d.paragraphs:
        if p.style.name == "Heading 1" and p.text == "References":
            break
        out += [(p, i, r) for i, r in enumerate(p.runs) if r.font.superscript and re.fullmatch(r"[\d,–]+", r.text or "")]
    return out


def m_sup_after_digit(d):
    s = [(p, i, r) for p, i, r in _body_sups(d) if i > 0 and p.runs[i - 1].text and p.runs[i - 1].text[-1].isalpha()]
    if not s:
        raise Refuse("no superscript after a word")
    p, i, r = s[len(s) // 2]
    p.runs[i - 1].text = p.runs[i - 1].text + " of 10"


def m_retarget(d):
    s = [r for p, i, r in _body_sups(d) if r.text == "16"]
    if not s:
        raise Refuse("no superscript run reading exactly 16")
    s[0].text = "12"      # PLANT-3: Henry 2025 -> Shah 2020, a number that stays inside the cited set


def m_json(fn):
    return fn


def j_abs(r): r["abstract_words_word"] = 251
def j_tab(r): r["table1_pages"] = [58, 59]
def j_words(r): r["sections"]["Results"]["diffs"].append(["replace", "increased", "decreased"])
def j_nums(r): r["sections"]["Results"]["num_diffs"].append(["replace", "1.51", "1.52"])
def j_cites(r): r["sections"]["Results"]["cite_diffs"].append([0, [4], [5]])


MUT = []   # (gate id, label, kind, action)
MUT += [("EB-1", "rename the Acknowledgements heading", "docx", m_rename_heading("Acknowledgements", "Acknowledgments")),
        ("EB-2", "words in the Findings paragraph to one over the 250 limit", "docx", m_add_words),
        ("EB-34", "an author placeholder back in the Contributors paragraph", "docx", m_author_ph),
        ("EB-3", "a Keywords field back in FRONT_MATTER", "fig", ("FRONT_MATTER.md", "## Manuscript metrics", "## Keywords\nx; y\n\n## Manuscript metrics")),
        ("EB-4", "a superscript in Research in context", "docx", m_ric_sup),
        ("EB-5", "Statistics heading renamed", "docx", m_rename_heading("Statistics", "Statistical analysis")),
        ("EB-6", "a Results subheading over 100 characters", "docx",
         m_rename_heading("Additional CKM findings", "Additional CKM findings " + "x" * 90)),
        ("EB-7", "the Future studies sentence back in the Discussion", "docx",
         m_run_replace("In summary, most of the genetic", "In summary,", "Future studies should test. In summary,")),
        ("EB-8", "an ASCII decimal in the abstract", "docx", m_run_replace("1·51 (95% CI 1·42–1·61) per SD in Europeans", "1·51 (95% CI", "1.51 (95% CI")),
        ("EB-9", "delete one superscript citation", "docx", m_cite("delete")),
        ("EB-9", "flip one superscript citation to plain text", "docx", m_cite("flip")),
        ("EB-10", "a changed digit in the abstract-free body (Discussion 20%)", "docx",
         m_run_replace("CAD accounted for 20% (95% interval 16–25%)", "20% (95%", "21% (95%")),
        ("EB-11", "one word of the AI declaration in FRONT_MATTER", "fig", ("FRONT_MATTER.md", "ChatGPT (OpenAI) assisted with", "ChatGPT (OpenAI) helped with")),
        ("EB-12", "the pre-IR1 Figure 4 (Katsoulis label, Author set)", "fig4", None),
        ("EB-13", "a planted Katsoulis citation", "fig", ("DISCUSSION.md", "In the preprint by Lumbers et al. (2020)", "In the preprint by Katsoulis et al. (2020)")),
     ("EB-35", "the data-access sentence dropped", "fig", ("FRONT_MATTER.md", "All authors had full access to all the data in the study and accepted responsibility to submit for publication. ", "")),
        ("EB-13", "a wrong CAD-only value", "fig", ("DISCUSSION.md", "odds ratio from 1.64 to 1.52", "odds ratio from 1.64 to 1.53")),
        ("EB-14", "a workbook cell outside the allowed deltas", "wb", wb_mutate),
        ("EB-15", "the title's spelling in FRONT_MATTER", "fig", ("FRONT_MATTER.md", "Mendelian randomisation study**", "Mendelian randomization study**")),
        ("EB-18", "the Neale URL removed from the reference list", "docx", m_ref_url),
        ("EB-19", "the Neale citation removed from Methods", "fig", ("METHODS.md", "UK Biobank GWAS (Neale 2018) is reported", "UK Biobank GWAS is reported")),
        ("EB-21", "a source newer than the docx", "touch", "DISCUSSION.md"),
        ("EB-22", "one file of the v4.11 package changed", "pkg", None),
        ("EB-23", "a table wider than the text width", "docx", m_table_wide),
        ("EB-24", "generator author on the docx", "docx", m_author),
        ("EB-25", "Word's abstract count 251 in a read-back copy", "json", j_abs),
        ("EB-27", "Table 1 across two pages in a read-back copy", "json", j_tab),
        ("EB-28", "one word differs in Word's Results (read-back copy)", "json", j_words),
        ("EB-28", "one NUMBER differs in Word's Results (read-back copy)", "json", j_nums),
        ("EB-28", "one CITATION differs in Word's Results (read-back copy)", "json", j_cites),
        ("EB-29", "a superscript citation placed straight after a numeral", "docx", m_sup_after_digit),
        ("EB-30", "one superscript re-pointed 16 -> 12 (stays in the cited set)", "docx", m_retarget),
        ("EB-31", "an unconverted author-date token in the Discussion", "docx",
         m_run_replace("In summary, most of the genetic", "In summary,", "In summary (Shah et al. 2020),")),
        ("EB-31", "an unconverted two-author token in the Methods (built text)", "docx",
         m_run_replace("values above 10, the conventional threshold", "values above 10,", "values above 10 (Sharma and Levin 2026),")),
        ("EB-32", "the licence version midlined (CC BY 4·0)", "docx", m_run_replace("CC BY 4.0", "CC BY 4.0", "CC BY 4·0")),
        # round 4 (VERIFY_END m1/m2): the two new exemption classes, each removed from a copy of lib_house_style.py
        ("EB-20", "package-version exemption removed (MRPRESSO 1.0 would midline)", "lib", ('"MRPRESSO", ', '')),
        ("EB-20", "variant-name exemption removed (r2_0.001 would midline)", "lib", (' or _VARIANT_ID.match(core)', '')),
        ("EB-33", "a CD 'Conclusions' location back in STROBE-MR", "fig",
         ("STROBE_MR_CHECKLIST.md", "Discussion, closing paragraph: the translational implication", "Conclusions: the translational implication"))]
NOT_MUTATED = {"EB-16": "compares the REAL figures/ with the working copies; a mutation would edit the real tree (promote_p3.py --check is itself the assertion)",
               "EB-17": "reads working_notes/sections, not a copy; its scripts carry their own ladders (mutate_draft2.py, mutate_p2.py)",
               "EB-26": "fails by design (author-accepted exception: Discussion 8 A4 pages double-spaced); a mutation cannot show it trips"}

trip = miss = refused = 0
for gid, label, kind, act in MUT:
    d, fd, dx = fresh()
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "CKM_QA_FIG": fd, "CKM_EBIOM_DOCX": dx}
    try:
        if kind == "docx":
            docx_edit(dx, act)
        elif kind == "fig":
            sub_file(os.path.join(fd, act[0]), act[1], act[2])
        elif kind == "fig4":
            shutil.copy2(os.path.join(IB, "_pre_p3", "ir1", "independent_build", "figures", "Figure4.pdf"), os.path.join(fd, "Figure4.pdf"))  # IR1: the Katsoulis-label render
        elif kind == "wb":
            w = os.path.join(d, LP.SUPP_TABLES_NAME); shutil.copy2(LP.SUPP_TABLES_SRC, w); act(w); env["CKM_EBIOM_WB"] = w
        elif kind == "json":
            import json as _js
            rj = os.path.join(P4, "working_notes", "P3A_WORD_READBACK.json")
            obj = _js.load(open(rj, encoding="utf-8")); act(obj)
            jp = os.path.join(d, "readback.json"); _js.dump(obj, open(jp, "w", encoding="utf-8"))
            env["CKM_EBIOM_READBACK"] = jp
            env["CKM_EBIOM_DOCX"] = DOCX        # the real docx: only the read-back copy is mutated
        elif kind == "lib":
            src = open(os.path.join(HERE, "lib_house_style.py"), encoding="utf-8").read()
            if src.count(act[0]) != 1:
                raise Refuse(f"mutation target {act[0]!r} occurs {src.count(act[0])} times in lib_house_style.py")
            lp = os.path.join(d, "lib_house_style.py"); open(lp, "w", encoding="utf-8").write(src.replace(act[0], act[1]))
            env["CKM_HOUSE_LIB"] = lp
        elif kind == "touch":
            t = os.path.getmtime(dx) + 60; os.utime(os.path.join(fd, act), (t, t))
        elif kind == "pkg":
            pk = os.path.join(d, "v411"); shutil.copytree(os.path.join(P4, "submission package v4.11"), pk)
            with open(os.path.join(pk, "01_manuscript", "DISCUSSION.md"), "ab") as fh:
                fh.write(b" ")
            env["CKM_EBIOM_V411"] = pk
    except Refuse as e:
        refused += 1
        print(f"  REFUSED {gid} ({label}): {e}")
        continue
    r = subprocess.run([sys.executable, "-s", os.path.join(HERE, "gate_ebiom.py")], capture_output=True, text=True, encoding="utf-8", env=env)
    failed = re.findall(r"^\s+FAIL (EB-\d+)\b", r.stdout, flags=re.M)
    ok = gid in failed
    trip += ok; miss += not ok
    print(f"  {'TRIPPED' if ok else 'MISSED '} {gid:6s} {label}" + (f"   (also failed: {sorted(set(failed) - {gid})})" if set(failed) - {gid} else "")
          + ("" if ok else f"   rc={r.returncode} {r.stdout.strip()[-200:]} {r.stderr.strip()[-300:]}"))
shutil.rmtree(WORK, ignore_errors=True)
for k, v in NOT_MUTATED.items():
    print(f"  not mutated {k}: {v}")
print(f"EBIOM MUTATIONS: {trip} TRIPPED, {miss} MISSED, {refused} REFUSED")
sys.exit(0 if not miss and not refused else 1)
