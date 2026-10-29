# -*- coding: utf-8 -*-
"""verify_word_mutations.py -- injects the defect each verify_word.py check names into a COPY and shows it trips (v4.8 A1b).

Not a SUITE member (it drives Word nine times, ~10 minutes). Run it after any change to verify_word.py or to the Word
measures in ~/.claude/lib/docxcheck.py:    python scripts/verify_word_mutations.py   [--only E2,J5] [--judge-only]

TWO LAYERS, because a defect can live in either (the layer where the defect lives is the layer that must be mutated):
  E1-E8  END-TO-END. A mutated COPY of a .docx (and, for the abstract, its ABSTRACT.md twin) goes through the real
         measure() -> Word -> judge(). These prove the measurement layer sees what the check claims to see: a longer bullet
         really moves the table in Word's layout engine, a page break really makes the title page two pages.
  J1-J15 JUDGE. Real measurements from one unmutated Word run are doctored one field at a time and passed to the pure
         judge(). These cover what Word will not produce on demand: a reader that returns too little, a Word that could
         not run, a shipped file changed during the run, a surviving WINWORD.EXE.

EACH RUNG asserts that the tripped set is EXACTLY the set it predicted, by id (W3b is not W3a; W4a is not W4b). Predictions
are written down before the run (one was wrong; see E1). A mutation whose target is not unique, or that changes nothing, REFUSES rather than
reporting a pass. Controls: the unmutated copy trips nothing, and every one of the 14 ids is tripped by at least one rung.
The real package is never written (its file hashes are compared before and after).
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

import argparse, copy, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile

# RETIRED 2026-10-24 (v4.8 A4f, finding C-22). This ladder has been stale since A3.3: it assumes verify_word.py has 14 ids (it has 24), and its package mirror omits the Supplementary Information, so its
# own control aborts. The guarding of W8-W11 moved to tools/mutate_a30.py (groups L, P, R, T, with Word-made .docx mutants), which the close of every step runs. Nothing in the suite, the history guard or
# any builder runs this file; it is kept (byte-for-byte below this notice) because it is deposited and fingerprinted, and it refuses to run so that a reader cannot take its silence for coverage.
if __name__ == "__main__":
    raise SystemExit("verify_word_mutations.py is RETIRED (A4f, C-22): see tools/mutate_a30.py groups L, P, R and T for the mutation ladders of verify_word.py")

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("verify_word", os.path.join(HERE, "verify_word.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

REAL = os.path.join(V.ROOT, f"submission package {V.PKG_VERSION}")
MIRROR = [("01_manuscript", "CKM_Paper4_manuscript.docx"), ("01_manuscript", "ABSTRACT.md"),
          ("01_manuscript", "RESEARCH_INSIGHTS.md"), ("02_cover_declarations", "TITLE_PAGE.docx"),
          ("02_cover_declarations", "COVER_LETTER.docx")]
ALL_IDS = ["W1a", "W1b", "W2", "W3a", "W3b", "W3c", "W3d", "W3e", "W4a", "W4b", "W4c", "W5", "W6", "W7"]


class Refuse(Exception):
    """The mutation could not be applied exactly once: refuse, never report a pass."""


def md5f(p):
    with open(p, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def tree_md5(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = md5f(p)
    return out


def mk_mirror():
    dst = tempfile.mkdtemp(prefix="vwm_")
    for sub, name in MIRROR:
        os.makedirs(os.path.join(dst, sub), exist_ok=True)
        shutil.copyfile(os.path.join(REAL, sub, name), os.path.join(dst, sub, name))
    return dst


def sub_once(text, old, new):
    n = text.count(old)
    if n != 1:
        raise Refuse(f"target {old[:60]!r} occurs {n}x, need exactly 1")
    return text.replace(old, new)


def docx_edit(path, fn):
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                new = fn(data.decode("utf-8")).encode("utf-8")
                if new == data:
                    raise Refuse("the mutation changed nothing")
                data = new
            zout.writestr(item, data)
    os.replace(tmp, path)


def text_edit(path, old, new):
    s = io.open(path, encoding="utf-8").read()
    io.open(path, "w", encoding="utf-8", newline="").write(sub_once(s, old, new))


def ri_span(xml):
    """(start, end) of the <w:tbl> that holds the Research Insights table (and only that one)."""
    if xml.count("What is currently known") != 1:
        raise Refuse("the Research Insights marker is not unique")
    k = xml.index("What is currently known")
    a, b = xml.rfind("<w:tbl>", 0, k), xml.find("</w:tbl>", k) + len("</w:tbl>")
    if a < 0 or b < len("</w:tbl>") or "<w:tbl>" in xml[a + 7:b]:
        raise Refuse("could not isolate the Research Insights table")
    return a, b


def in_ri(xml, fn):
    a, b = ri_span(xml)
    return xml[:a] + fn(xml[a:b]) + xml[b:]


LONG = ("therapies were not compared, and the estimates describe genetically predicted exposure, so they should not be "
        "read as evidence for or against any intervention.")


def lengthen_last_bullet(xml):
    return in_ri(xml, lambda t: sub_once(t, "therapies were not compared.", LONG))


def strip_keepnext_ri(xml):
    def f(t):
        n = t.count("<w:pPr><w:keepNext/></w:pPr>")
        if n < 3:
            raise Refuse(f"expected keepNext paragraphs in the RI table, found {n}")
        return t.replace("<w:pPr><w:keepNext/></w:pPr>", "")
    return in_ri(xml, f)


def strip_cantsplit_ri(xml):
    def f(t):
        if t.count("<w:cantSplit/>") != 4:
            raise Refuse(f"expected 4 cantSplit rows, found {t.count('<w:cantSplit/>')}")
        return t.replace("<w:trPr><w:cantSplit/></w:trPr>", "")
    return in_ri(xml, f)


def drop_last_row(xml):
    def f(t):
        if t.count("<w:tr>") != 4:
            raise Refuse(f"expected 4 rows, found {t.count('<w:tr>')}")
        i = t.rfind("<w:tr>")
        return t[:i] + "</w:tbl>"
    return in_ri(xml, f)


def pagebreak_before_keywords(xml):
    old = '<w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Keywords</w:t></w:r>'
    return sub_once(xml, old, '<w:pPr><w:pStyle w:val="Heading2"/><w:pageBreakBefore/></w:pPr><w:r><w:t>Keywords</w:t></w:r>')


def pagebreak_before_sincerely(xml):
    return sub_once(xml, "<w:p><w:r><w:t>Sincerely,</w:t></w:r></w:p>",
                    "<w:p><w:pPr><w:pageBreakBefore/></w:pPr><w:r><w:t>Sincerely,</w:t></w:r></w:p>")


ABS_OLD, ABS_NEW = "graph-level portability is uncertain.", "graph-level portability is uncertain in these data."


def MS(d):
    return os.path.join(d, "01_manuscript", "CKM_Paper4_manuscript.docx")


def mut_e5(d):                                         # three words added to the Abstract, docx AND ABSTRACT.md
    docx_edit(MS(d), lambda x: sub_once(x, ABS_OLD, ABS_NEW))
    text_edit(os.path.join(d, "01_manuscript", "ABSTRACT.md"), ABS_OLD, ABS_NEW)


def mut_e6(d):                                         # same word count, docx only: Word's text != ABSTRACT.md
    docx_edit(MS(d), lambda x: sub_once(x, "graph-level portability is uncertain", "graph-level portability is unclear"))


E = [  # (id, label, expected tripped set, apply(mirror_dir))
    # E1's first prediction was {W3b, W3e} ("the builder's keep-with-next moves heading and table together to page 5").
    # WRONG: the first run showed Word leaves the heading and the first rows on page 4 and moves only the last row to
    # page 5 even with keepNext on every paragraph of rows 1-3, so W3a trips as well. The expectation was corrected
    # after that run, not before it; this is the finding that the builder's keep-with-next does not hold the table
    # together once the last bullet gains lines, which is why a page check, not the XML, has to guard it.
    ("E1", "one Research Insights bullet lengthened (keep-with-next left on): the last row alone spills to page 5",
     {"W3a", "W3b", "W3e"}, lambda d: docx_edit(MS(d), lengthen_last_bullet)),
    ("E2", "same bullet lengthened AND keep-with-next removed: the same outcome [also run through the CLI]",
     {"W3a", "W3b", "W3e"}, lambda d: docx_edit(MS(d), lambda x: strip_keepnext_ri(lengthen_last_bullet(x)))),
    ("E3", "cantSplit removed from every Research Insights row (layout unchanged)",
     {"W3c"}, lambda d: docx_edit(MS(d), strip_cantsplit_ri)),
    ("E4", "the last Research Insights row deleted", {"W3d", "W3e"}, lambda d: docx_edit(MS(d), drop_last_row)),
    ("E5", "three words added to the Abstract in the .docx and in ABSTRACT.md (352 > 350, the two agree)",
     {"W4a"}, mut_e5),
    ("E6", "one Abstract word changed in the .docx only (same count): Word counted a paragraph ABSTRACT.md does not hold",
     {"W5"}, mut_e6),
    ("E7", "a page break before Keywords: the title page becomes two pages",
     {"W1a", "W1b"}, lambda d: docx_edit(os.path.join(d, "02_cover_declarations", "TITLE_PAGE.docx"), pagebreak_before_keywords)),
    ("E8", "a page break before the signature: the cover letter becomes two pages",
     {"W2"}, lambda d: docx_edit(os.path.join(d, "02_cover_declarations", "COVER_LETTER.docx"), pagebreak_before_sincerely)),
]


def _set(path, value):
    """Return fn(m) that sets m[...][...] = value along `path` (a list of keys); refuses if nothing changes."""
    def f(m):
        o = m
        for k in path[:-1]:
            o = o[k]
        if o[path[-1]] == value:
            raise Refuse(f"{path} already equals {value!r}")
        o[path[-1]] = value
    return f


def _unwrap(m):
    return m


def j_word_missing(m):                                  # Word never ran
    m["word"], m["pdf"], m["error"] = None, {}, "Word: com_error: could not start"


def j_abstract_absent(m):                               # Word found no labelled Abstract paragraphs
    del m["word"]["ms"]["abstract_words"]
    m["word"]["ms"]["abstract_paras"] = []


def j_orphan_error(m):
    m["error"] = "Word: WordOrphan: WINWORD.EXE still running after Quit()"
    m["pids_left"] = [4242]


def j_pdf_ri_page(m):                                   # the printed PDF puts every RI question on page 5; Word says 4
    m["pdf"]["ms"]["text"] = [""] * 4 + [" ".join(m["md"]["ri_questions"])] + [""] * 3
    m["pdf"]["ms"]["pages"] = 8


def j_ri_row_split(m):                                  # Word says the last row starts on 4 and ends on 5
    m["word"]["ms"]["ri_table_pages"] = (4, 5)
    m["word"]["ms"]["ri_row_pages"][3] = (4, 5)


def j_ri_row_break(m):
    m["word"]["ms"]["ri_rows_may_break"][3] = True


def j_ri_page5(m):                                      # everything together, but on page 5 (the pin moved)
    w = m["word"]["ms"]
    w["ri_heading_page"], w["ri_table_pages"] = 5, (5, 5)
    w["ri_row_pages"] = [(5, 5)] * len(w["ri_row_pages"])


def j_words(n):
    def f(m):
        m["word"]["ms"]["abstract_words"] = n
    return f


def j_words_both(n):
    def f(m):
        m["word"]["ms"]["abstract_words"] = n
        m["indep"]["words"] = n
    return f


def j_pdf_tp_pages(m):
    m["pdf"]["tp"]["pages"] = 2


def j_md5_changed(m):
    m["md5_post"]["ms"] = "0" * 32


def j_heading(m):
    m["md"]["abs_heading"] = m["md"]["abs_heading"].replace("350-word limit", "400-word limit")
    if "400-word" not in m["md"]["abs_heading"]:
        raise Refuse("heading does not state 350-word limit")


def j_paras_differ(m):
    m["word"]["ms"]["abstract_paras"][1] = m["word"]["ms"]["abstract_paras"][1] + " extra"


J = [  # (id, label, expected tripped set, mutate(m) in place)
    ("J1", "Word returns an implausibly SHORT Abstract count (120, still <= 350) that the second reader contradicts",
     {"W4b"}, j_words(120)),
    ("J2", "Word returns 0 for the Abstract", {"W4a", "W4b"}, j_words(0)),
    ("J3", "Word returns 5000 for the Abstract", {"W4a", "W4b"}, j_words(5000)),
    ("J4", "Word found no labelled Abstract paragraph (count absent, paragraphs absent)",
     {"W4a", "W4b", "W5"}, j_abstract_absent),
    ("J5", "both readers say the Abstract is 351 words", {"W4a"}, j_words_both(351)),
    ("J6", "Word could not run at all: every Word-dependent check must FAIL, none may be skipped",
     {"W1a", "W1b", "W2", "W3a", "W3b", "W3c", "W3d", "W3e", "W4a", "W4b", "W5"}, j_word_missing),
    ("J7", "a WINWORD.EXE survives the run (orphan)", {"W7"}, _set(["pids_left"], [4242])),
    ("J8", "a shipped .docx changed during the run", {"W6"}, j_md5_changed),
    ("J9", "Word says the title page is on page 1 but its printed PDF has two pages", {"W1a"}, j_pdf_tp_pages),
    ("J10", "Word puts Keywords on page 2 (title page still one page)", {"W1b"}, _set(["word", "tp", "keywords_page"], 2)),
    ("J11", "Word says the cover letter is two pages (its PDF still one)", {"W2"}, _set(["word", "cl", "pages"], 2)),
    ("J12", "the Research Insights table is split between pages 4 and 5", {"W3a", "W3b"}, j_ri_row_split),
    ("J13", "the table is whole but sits on page 5, not the pinned page 4 (PDF unchanged)", {"W3b"}, j_ri_page5),
    ("J14", "a Research Insights row is allowed to break across pages", {"W3c"}, j_ri_row_break),
    ("J15", "Word finds 3 rows where RESEARCH_INSIGHTS.md has 4 questions", {"W3d"}, _set(["word", "ms", "ri_rows"], 3)),
    ("J16", "the printed PDF puts the Research Insights questions on page 5 while Word says 4", {"W3e"}, j_pdf_ri_page),
    ("J17", "ABSTRACT.md's heading states a 400-word limit", {"W4c"}, j_heading),
    ("J18", "Word's Abstract paragraphs differ from ABSTRACT.md's", {"W5"}, j_paras_differ),
]


def tripped(res):
    return {cid for cid, ok, _l, _d in res if not ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma list of rung ids, e.g. E2,J5")
    ap.add_argument("--judge-only", action="store_true", help="skip the end-to-end rungs (no Word beyond the base run)")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    want = lambda rid: (only is None or rid in only) and not (a.judge_only and rid.startswith("E"))   # noqa: E731

    real_before = tree_md5(REAL)
    results, covered = [], set()

    def rung(rid, label, expect, got, detail=""):
        ok = got == expect
        results.append((rid, ok))
        if ok:
            covered.update(expect)
        print(("  ok   " if ok else "  FAIL ") + f"{rid}  {label}\n          expected {sorted(expect)}  tripped {sorted(got)}"
              + (f"  | {detail}" if detail else ""), flush=True)

    # ---- the unmutated mirror: the control for every rung, and the base the judge rungs doctor ----
    t0 = time.time()
    d0 = mk_mirror()
    m0 = V.measure(d0)
    base = tripped(V.judge(m0))
    rung("C1", "CONTROL: the unmutated mirror of the live package trips nothing (so every rung below is a CHANGE)",
         set(), base, f"{m0['secs']} s; word_words={m0['word']['ms'].get('abstract_words') if m0['word'] else None}")
    shutil.rmtree(d0, ignore_errors=True)
    if m0.get("error") or base:
        print("ABORT: the control is not green; no rung below would mean anything", flush=True)
        return 1

    for rid, label, expect, fn in J:
        if not want(rid):
            continue
        m = copy.deepcopy(m0)
        try:
            fn(m)
            if m == m0:
                raise Refuse("the doctored measurement equals the original")
        except Refuse as e:
            results.append((rid, False))
            print(f"  FAIL {rid}  {label}\n          REFUSED: {e}", flush=True)
            continue
        rung(rid, label, expect, tripped(V.judge(m)))

    for rid, label, expect, fn in E:
        if not want(rid):
            continue
        d = mk_mirror()
        try:
            fn(d)
            t1 = time.time()
            if rid == "E2":                              # the red path through the real CLI: exit code, FAIL lines, tally
                r = subprocess.run([sys.executable, os.path.join(HERE, "verify_word.py"), "--pkg", d],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
                out = (r.stdout or "") + (r.stderr or "")
                got = set(re.findall(r"^\s+FAIL (W\d[a-z]?)\b", out, flags=re.M))
                tally = re.search(r"WORD RESULT: (\d+) verified, (\d+) FAILED", out)
                cli_ok = r.returncode == 1 and tally and int(tally.group(2)) == len(got) and int(tally.group(1)) == 14 - len(got)
                rung(rid, label, expect, got if cli_ok else got | {"CLI-WIRING"}, f"CLI rc={r.returncode}, {tally.group(0) if tally else 'no tally'}")
            else:
                m = V.measure(d)
                w = m["word"] or {}
                rung(rid, label, expect, tripped(V.judge(m)),
                     f"{round(time.time() - t1)} s; words={w.get('ms', {}).get('abstract_words')} ri={w.get('ms', {}).get('ri_heading_page')}/"
                     f"{w.get('ms', {}).get('ri_table_pages')} tp={w.get('tp', {}).get('pages')} cl={w.get('cl', {}).get('pages')}")
        except Refuse as e:
            results.append((rid, False))
            print(f"  FAIL {rid}  {label}\n          REFUSED: {e}", flush=True)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    if only is None and not a.judge_only:
        miss = sorted(set(ALL_IDS) - covered)
        results.append(("COVERAGE", not miss))
        print(("  ok   " if not miss else "  FAIL ") + f"COVERAGE every one of the {len(ALL_IDS)} check ids is tripped by at least one rung"
              + ("" if not miss else f"  never tripped: {miss}"), flush=True)
    same = tree_md5(REAL) == real_before
    results.append(("REAL-UNTOUCHED", same))
    print(("  ok   " if same else "  FAIL ") + f"REAL-UNTOUCHED the live package's {len(real_before)} files are byte-identical after the run", flush=True)
    bad = [r for r, ok in results if not ok]
    print(f"VERIFY_WORD MUTATIONS: {len(results) - len(bad)} verified, {len(bad)} FAILED in {round(time.time() - t0)} s", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
