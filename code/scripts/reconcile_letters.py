# -*- coding: utf-8 -*-
"""Re-derive every package count quoted in the internal response letters from CANONICAL_FACTS.

WHY THIS EXISTS. The letters quote the package's headline counts. Every edit that moves a word
count makes them stale, and chasing the literals by hand has now gone wrong twice in two different
ways: a bulk regex ate the commas separating clauses ("Methods 3,975 Results 4,291"), and targeted
replacements kept missing by one because the literal had already moved since the last run.

So: match the SHAPE of each statement and rewrite its numbers from the manifest. Never match a
specific value -- that is what kept going stale.

TRAP THIS MUST NOT REPEAT: R4 carries "and **54**" as the GRAPH SIZE, not a reference count. Nothing
here touches a bare number; every pattern is anchored on its surrounding words.

Run after derive_facts.py, then rebuild the letter .docx twins.
"""
# --- portable roots -----------------------------------------------------------------------------
# Injected by scripts/build_repo.py. The working tree hardcoded an absolute local path; the deposit
# resolves it from CKM_P4_BASE, or from this file's own location (repo/code/ plays the role the
# working tree called independent_build/). Raw GWAS summary statistics are NOT deposited: set
# CKM_ROOT to wherever you obtained them if you intend to re-run the upstream extraction steps.
import os as _os
P4_BASE = _os.environ.get("CKM_P4_BASE") or _os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__)))
P4_ROOT = _os.environ.get("CKM_P4_ROOT") or _os.path.dirname(P4_BASE)
CKM_ROOT = _os.environ.get("CKM_ROOT") or _os.path.dirname(P4_ROOT)
SHARED_LIB = _os.environ.get("CKM_SHARED_LIB") or _os.path.join(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------

import glob
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
w = F["word_counts"]
MAIN, REFS, AB = F["main_text_words"], F["references_cited"], F["abstract_full_words"]
# The package the letters describe is the one the build cuts (verify_rebuttal_r4/r5 assert it). Read
# from build_submission_v1.py, never typed; anchored on "submission package" / the zip name so review
# FILENAMES that merely contain a version (e.g. "..._review_v4.3_2026-08-11.docx") are left alone.
_bsv = io.open(os.path.join(BASE, "scripts", "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
BASELINE = 12436                      # the pre-trim main-text length the letters compare against
# The number of files in the frozen package, counted on disk rather than stated.
PKG_DIR = os.path.join(os.path.dirname(BASE), f"submission package {PKG_VERSION}")
PKG_FILES = sum(len(_f) for _, _, _f in os.walk(PKG_DIR)) if os.path.isdir(PKG_DIR) else None
assert PKG_FILES, f"reconcile_letters: no package at {PKG_DIR} to count"
TRIM = (BASELINE - MAIN) / BASELINE * 100

SUBS = [
    # "main text **11,518** words"  /  "Main text **11,518 words**"
    (re.compile(r"(main text \*\*)[\d,]+(\*\* words)", re.I), lambda m: f"{m.group(1)}{MAIN:,}{m.group(2)}"),
    (re.compile(r"(Main text \*\*)[\d,]+( words\*\*)"), lambda m: f"{m.group(1)}{MAIN:,}{m.group(2)}"),
    # "(Introduction 703, Methods 4,024, Results 4,294, Discussion 2,283, Conclusions 263)"
    (re.compile(r"Introduction [\d,]+, Methods [\d,]+, Results [\d,]+, Discussion [\d,]+, "
                r"Conclusions [\d,]+"),
     lambda m: (f"Introduction {w['INTRODUCTION']:,}, Methods {w['METHODS']:,}, "
                f"Results {w['RESULTS']:,}, Discussion {w['DISCUSSION']:,}, "
                f"Conclusions {w['CONCLUSIONS']:,}")),
    # "12,436 → 11,518 words, −7.0%"
    (re.compile(r"(12,436 → )[\d,]+( words, )−?[\d.]+%"),
     lambda m: f"{m.group(1)}{MAIN:,}{m.group(2)}−{TRIM:.1f}%"),
    # "Abstract **324** words"
    (re.compile(r"(Abstract \*\*)\d{3}(\*\* words)"), lambda m: f"{m.group(1)}{AB}{m.group(2)}"),
    # round 7b: the same statement in the other two shapes the letters use -- "Abstract **324 words**"
    # (R4) and "Now **324 words** against the 350-word limit" (R2); both went stale unnoticed until the
    # abstract moved, because only the shape above was reconciled.
    (re.compile(r"(Abstract \*\*)\d{3}( words\*\*)"), lambda m: f"{m.group(1)}{AB}{m.group(2)}"),
    (re.compile(r"(Now \*\*)\d{3}( words\*\* against the 350-word limit)"),
     lambda m: f"{m.group(1)}{AB}{m.group(2)}"),
    # reference counts, always anchored on the word "references"/"entries ... resolve"
    (re.compile(r"\*\*\d{2,3} references\*\*"), lambda m: f"**{REFS} references**"),
    (re.compile(r"\b\d{2,3}( references in numbered Vancouver order)"),
     lambda m: f"{REFS}{m.group(1)}"),
    (re.compile(r"All \d{2,3}( entries now resolve)"), lambda m: f"All {REFS}{m.group(1)}"),
    (re.compile(r"(references resolved against PubMed/Crossref \| )\d{2,3} / \d{2,3}"),
     lambda m: f"{m.group(1)}{REFS} / {REFS}"),
    # Round 8: the package FILE COUNT, which drifted when queue A3 added a source-data file. It is
    # read from the package on disk (PKG_FILES below), never typed, and anchored on the two shapes
    # the letters use: "(101 files)" beside the package name, and "clean over 101 files".
    (re.compile(r"(submission package v[\d.]+\*{0,2} ?\()\d{2,4}( files\))"),
     lambda m: f"{m.group(1)}{PKG_FILES}{m.group(2)}"),
    (re.compile(r"(`?submission package v[\d.]+`?\*{0,2} ?\()\d{2,4}( files\))"),
     lambda m: f"{m.group(1)}{PKG_FILES}{m.group(2)}"),
    (re.compile(r"(clean over )\d{2,4}( files)"), lambda m: f"{m.group(1)}{PKG_FILES}{m.group(2)}"),
    (re.compile(r"(md5-identical across all )\d{2,4}\b"), lambda m: f"{m.group(1)}{PKG_FILES}"),
    # package identity: "submission package v4.3" and "CKM_Paper4_submission_package_v4.3.zip"
    # Round 9: this matched the BARE phrase, so it rewrote retrospective statements - "the review
    # was written against submission package vX" - into claims that a July reviewer read the
    # September package. Only the forward-looking shapes are rewritten now: the BOLD form, which
    # the letters use for the package being shipped, and the two fixed phrases that introduce it.
    (re.compile(r"(\*\*submission package )v\d+(?:\.\d+)*(\*\*)"),
     lambda m: f"{m.group(1)}{PKG_VERSION}{m.group(2)}"),
    (re.compile(r"(frozen as (?:\*\*)?submission package )v\d+(?:\.\d+)*"),
     lambda m: f"{m.group(1)}{PKG_VERSION}"),
    (re.compile(r"(folders 01\u201305 of the )v\d+(?:\.\d+)*( package)"),
     lambda m: f"{m.group(1)}{PKG_VERSION}{m.group(2)}"),
    (re.compile(r"(CKM_Paper4_submission_package_)v\d+(?:\.\d+)*(\.zip)"),
     lambda m: f"{m.group(1)}{PKG_VERSION}{m.group(2)}"),
]



def cover_letter_date():
    """The date the build stamped on the shipped cover letter.

    Round 9: the cover-letter date became a build-time stamp, so any letter that typed it went stale
    on the next rebuild - r7's own check compares the two and turned the suite red the following day.
    Read it from the artifact instead.
    """
    p = os.path.join(PKG_DIR, "02_cover_declarations", "COVER_LETTER.md")
    m = re.search(r"^([A-Z][a-z]+ \d{1,2}, \d{4})$", io.open(p, encoding="utf-8").read(), re.M)
    assert m, "no date line in the shipped cover letter"
    return m.group(1)


def sync_cover_date(text):
    """Keep a letter's 'dated <date>' claim equal to the shipped cover letter's stamp."""
    return re.sub(r"(dated )[A-Z][a-z]+ \d{1,2}, \d{4}", lambda _m: _m.group(1) + cover_letter_date(),
                  text)

def sync_r3_abstract():
    """R3 §9b quotes the shipped abstract in full and says the block is generated, not retyped; until
    round 7b nothing in the tree generated it, and it had drifted ("about 80%" against the shipped "an
    estimated 80%"). Regenerate it from the canonical FULL block. verify_rebuttal_r3.py still compares
    it, independently, with the PACKAGED 01_manuscript/ABSTRACT.md."""
    p = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R3.md")
    if not os.path.exists(p):
        return
    src = re.sub(r"<!--.*?-->", "", io.open(os.path.join(BASE, "figures", "ABSTRACT.md"),
                                             encoding="utf-8").read(), flags=re.S)
    full = re.search(r"##\s*FULL abstract[^\n]*\n(.*?)\n---", src, flags=re.S).group(1)
    paras = [" ".join(x.split()) for x in re.findall(
        r"\*\*(?:Background|Methods|Results|Conclusions)\.\*\*.*?(?=\n\s*\n|\Z)", full, flags=re.S)]
    assert len(paras) == 4, f"expected 4 structured abstract paragraphs, found {len(paras)}"
    block = "\n>\n".join("> " + x for x in paras) + "\n"
    t0 = io.open(p, encoding="utf-8").read()
    m = re.search(r"^## 9b\.(?:.*?\n)*?((?:^>.*\n)+)", t0, flags=re.M)
    assert m, "R3 has no §9b quoted-abstract block"
    t = t0[:m.start(1)] + block + t0[m.end(1):]
    if t != t0:
        io.open(p, "w", encoding="utf-8", newline="\n").write(t)
        print("  RESPONSE_TO_INTERNAL_REVIEW_R3.md       §9b abstract regenerated")


def sync_qa_tally():
    """R4 §6 quotes the manuscript QA tally ("| `qa_manuscript.py` | 120 / 0 |"). It went stale the
    first time a check was added (round 7c). Run the QA and write what it actually returns;
    verify_rebuttal_r4.py still re-runs it independently and compares."""
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(BASE, "scripts", "qa_manuscript.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"QA RESULTS: (\d+) PASS, (\d+) FAIL", r.stdout or "")
    assert m, "qa_manuscript.py printed no QA RESULTS line"
    for p in sorted(glob.glob(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R*.md"))):
        t0 = io.open(p, encoding="utf-8").read()
        t = re.sub(r"(\| `qa_manuscript\.py` \| )\d+ / \d+( \|)",
                   lambda k: f"{k.group(1)}{m.group(1)} / {m.group(2)}{k.group(2)}", t0)
        if t != t0:
            io.open(p, "w", encoding="utf-8", newline="\n").write(t)
            print(f"  {os.path.basename(p):38s} qa tally -> {m.group(1)} / {m.group(2)}")


def main():
    print(f"canonical: main {MAIN:,} | abstract {AB} | refs {REFS} | trim −{TRIM:.1f}% | "
          f"sections {dict(w)}")
    sync_r3_abstract()
    sync_qa_tally()
    total = 0
    for p in sorted(glob.glob(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R*.md"))):
        t0 = io.open(p, encoding="utf-8").read()
        t, n = t0, 0
        for rx, rep in SUBS:
            t, k = rx.subn(rep, t)
            n += k
        # the cover-letter date is a build-time stamp, so a typed copy goes stale every rebuild
        t2 = sync_cover_date(t)
        if t2 != t:
            n += 1
            t = t2
        if t != t0:
            io.open(p, "w", encoding="utf-8", newline="\n").write(t)
            print(f"  {os.path.basename(p):38s} {n} rewritten")
            total += n
    print(f"{total} statement(s) re-derived")

    # the graph size must survive untouched -- it is a 54 that is NOT a reference count
    r4 = os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R4.md")
    if os.path.exists(r4):
        assert "and **54**" in io.open(r4, encoding="utf-8").read(), \
            "R4's graph-size 54 was destroyed -- it is not a reference count"
        print("checked: R4's graph-size 54 is intact")

    # and nothing may be left mangled the way the old bulk regex left it
    bad = []
    for p in sorted(glob.glob(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R*.md"))):
        for i, ln in enumerate(io.open(p, encoding="utf-8").read().split("\n"), 1):
            # NOTE the [\d,]*\d: a greedy [\d,]+ swallows the comma that legitimately separates the
            # clauses, so "Results 4,294, Discussion" matched and the detector cried wolf on
            # correctly-formatted lines. Require the number to END before the separator.
            if re.search(r"Methods [\d,]*\d Results|\*\*\d+\*\* words\*\* words|"
                         r"Results [\d,]*\d Discussion", ln):
                bad.append(f"{os.path.basename(p)}:{i}")
    print(f"mangled lines: {bad or 'none'}")


if __name__ == "__main__":
    main()
