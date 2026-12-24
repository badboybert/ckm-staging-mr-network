# -*- coding: utf-8 -*-
"""Author-date -> numbered Vancouver, applied at BUILD TIME.

Cardiovascular Diabetology: "References must follow Vancouver style" (numbered, by order of first
appearance). The manuscript sources stay in author-date because that is the form a human can edit
without renumbering anything; the numbered form is DERIVED here, so the two cannot disagree and
switching journals is one flag, not a re-edit of every section.

`build_manuscript_docx.py`, `build_submission_v1.py`, `build_numbered_refs.py` and `gate_package.py`
all call the same functions, so the shipped .md, the shipped .docx, the numbered reference list and
the gate's expectation are the same transform of the same source by construction.

This module is the ONE implementation of the ordering: `build_numbered_refs.py` imports `scan()` and
`reference_list()` from here (2026-09-28; it used to carry its own copy over four sections only).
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

import json, os, re, unicodedata

_DEFAULT_FIG = os.path.join(P4_BASE, "figures")
# 2026-10-21 (v4.8 A2f): the figures folder follows CKM_QA_FIG, the same variable qa_manuscript.py reads, so that a mutation
# run on a COPY of figures/ reads that copy's REFERENCES_MASTER.md and section files and (through build_numbered_refs.py)
# rewrites that copy's REFERENCES_NUMBERED.md, not the real one. FIG was hard-coded, so qa_manuscript.py with CKM_QA_FIG set
# still scanned and rewrote the real reference list (mtime only; content identical) and never checked the copy's.
# CKM_PKG_OVERRIDE (a package folder, read by gate_package.py) has no figures to redirect: that gate reads the real sources
# and the package copy and writes neither the package nor a source prose file. It DOES rewrite three tree files (derive_facts.py, which it runs first, rewrites manifest/CANONICAL_FACTS.json and
# figures/REFERENCES_NUMBERED.md; the describing-document check records manifest/DESCRIBED_CONTENT.json), with the same content and a new mtime (checked from the file times after a gate run); 2026-10-25 (v4.8 A5.1r): this comment said 'writes neither'
# and was false (found on the A5.1 review). Default, with the variable unset or empty, is the real folder.
FIG = os.environ.get("CKM_QA_FIG") or _DEFAULT_FIG

# Assembly order for first-appearance numbering. CONCLUSIONS follows DISCUSSION in the manuscript,
# so it must be here too or a reference cited only in the Conclusions would get no number.
# 2026-12-23 (P3a, eBioMedicine): CONCLUSIONS.md is folded into the Discussion's final paragraph and leaves the build (rule: no
# separate Conclusions), so it leaves the numbering order too.
SECTIONS = ["INTRODUCTION.md", "METHODS.md", "RESULTS.md", "DISCUSSION.md"]

# The Declarations follow the Conclusions and the List of abbreviations, so a reference cited only
# there (the Zenodo deposit) is numbered after every body citation and no existing number moves
# (2026-09-28). They are authored in FRONT_MATTER.md, after its "# Declarations" heading.
DECLARATIONS_SOURCE = "FRONT_MATTER.md"
DECLARATIONS_HEADING = "# Declarations"

# 2026-10-23 (v4.8 A3.4f, B7). The main figure legends and the supplementary figure legends are SCANNED too. scan() read only SECTIONS and the
# Declarations, so a citation that lives only in a legend got no number and no check: the Figure 4 legend shipped six author-year citations
# that matched no reference ('Zheng 2021' among them: the epub year of a work listed, by its issue year adjudicated in REFERENCES_MASTER.md, as Zheng 2022) and gate C2 could not see any of them.
# NUMBERING POSITION of a legend-only citation: the figure legends follow the Declarations in the assembled manuscript (build_manuscript_docx.py
# adds "Figure Legends" after the reference list), so a reference cited only there is numbered AFTER every body and Declarations citation, in the
# order its legend first names it (Figure legends, then the supplementary legends). This is Vancouver's rule (order of first appearance in the
# assembled text) applied to the document as built, no existing number moves, and a reference the prose cites later (A5) is renumbered by scan()
# on its own, because the order is derived. The bare "Name YYYY" form is common in legends ("Shah 2020; Mordi 2021"), so for a legend an
# unresolved bare token with a lower-case letter in the name counts as UNMATCHED (an all-capital word such as HERMES 2025 or AHA 2023 is a
# cohort or a body, not a surname); LEGEND_NONCITE lists the one mixed-case word that is not a surname ("Draft 2026-07-15" in the supplement header).
# SUPPL_FIGURES.md is not in REWRITE: the supplement carries its own list ([S1], SUPPL_REFERENCES.md), so a main-list author-date token in a
# supplementary legend would ship unconverted; scan() reports it as UNMATCHED too.
FIGURE_LEGEND_SOURCE = "FIGURE_LEGENDS.md"
SUPPL_LEGEND_SOURCE = "SUPPL_FIGURES.md"
LEGEND_SOURCES = [FIGURE_LEGEND_SOURCE, SUPPL_LEGEND_SOURCE]
LEGEND_NONCITE = {"Draft"}

# Sections whose citations are rewritten. The abstract carries none (CVD forbids them there) and the
# figure legends do cite, so they are included. The Declarations are rewritten through
# convert_declarations(), because only the part of FRONT_MATTER.md after its heading ships as them.
REWRITE = SECTIONS + ["FIGURE_LEGENDS.md"]


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def has_pmid(entry):
    """A master entry carries a PubMed identifier (software and data deposits do not)."""
    return bool(re.fullmatch(r"\d{4,9}", (entry.get("pmid") or "").strip()))


def _master():
    m = {}
    for line in open(os.path.join(FIG, "REFERENCES_MASTER.md"), encoding="utf-8"):
        mm = re.match(r"\|\s*\*\*(.+?)\*\*\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|", line)
        if mm:
            key, cite, pmid, doi = (x.strip() for x in mm.groups())
            m[key] = dict(cite=cite, pmid=pmid.replace("**", "").strip(), doi=doi)
    _check_deposit_entry(m)
    return m


def _check_deposit_entry(master):
    """The reference for the Zenodo deposit must carry the record's exact title: the manuscript title
    plus DEPOSIT.json's record_title_suffix, which is what build_repo.py sends to Zenodo in
    .zenodo.json. Asserted whenever the bibliography is read, so every builder and the gate refuse a
    drifted title. (A shortened or replaced title is the defect class that survived longest in these
    reference lists; refcheck.py compares the same entry against DataCite online.)"""
    # 2026-10-21 (v4.8 A2f): the manifest is read from the build tree, not from beside FIG, so an overridden FIG (a temp copy
    # with no manifest next to it) cannot make this check silently skip.
    dep_p = os.path.join(os.path.dirname(_DEFAULT_FIG), "manifest", "DEPOSIT.json")
    if not os.path.exists(dep_p):
        return
    dep = json.load(open(dep_p, encoding="utf-8"))
    hits = [k for k, v in master.items() if v["doi"] == dep["concept_doi"]]
    if not hits:
        return
    assert len(hits) == 1, f"REFERENCES_MASTER.md: {len(hits)} entries carry the deposit DOI: {hits}"
    # 2026-12-23 (P3a): the deposit entry carries the title of the record it CITES. The cited version (DEPOSIT.json cited_version)
    # archives package `version_archives_package`, whose title page is the record's title; the manuscript's Title A belongs to
    # release v1.3, which does not exist yet. Before P3a this read FRONT_MATTER.md, which was the same title until the retitle.
    _tp = os.path.join(os.path.dirname(os.path.dirname(_DEFAULT_FIG)), f"submission package {dep['version_archives_package']}",
                       "02_cover_declarations", "TITLE_PAGE.md")
    front = open(_tp if os.path.exists(_tp) else os.path.join(FIG, "FRONT_MATTER.md"), encoding="utf-8").read()
    mt = re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", front, flags=re.S) or re.search(r"^\*\*(.+?)\*\*", front, flags=re.S | re.M)
    assert mt, "could not read the deposit record title"
    record_title = " ".join(mt.group(1).split()) + dep["record_title_suffix"]
    # 2026-12-24 (IR1g, author decision M1): the entry now cites release v1.3, whose record title is the one repo/.zenodo.json
    # carries into the new version (Zenodo copies .zenodo.json metadata); read it from there, never typed.
    _zj = os.path.join(os.path.dirname(os.path.dirname(_DEFAULT_FIG)), "repo", ".zenodo.json")
    assert os.path.exists(_zj), f"missing {_zj}: the v1.3 record title is read from it"
    record_title = " ".join(json.load(open(_zj, encoding="utf-8"))["title"].split())
    cite = master[hits[0]]["cite"]
    assert f". {record_title} [Software]. Zenodo; " in cite, (
        f"REFERENCES_MASTER.md {hits[0]}: the entry title is not the Zenodo record title\n"
        f"    record: {record_title}\n    entry:  {cite}")
    assert not has_pmid(master[hits[0]]), f"{hits[0]}: a software deposit has no PMID"


def declarations_text(front_text):
    """The part of FRONT_MATTER.md that ships as the Declarations (after its heading)."""
    parts = front_text.split(DECLARATIONS_HEADING, 1)
    return parts[1] if len(parts) == 2 else ""


def _ordered_texts():
    """(label, text) in manuscript order: the body sections, the Declarations, then the figure legends and the supplementary figure legends."""
    for sec in SECTIONS:
        p = os.path.join(FIG, sec)
        if os.path.exists(p):
            yield sec, _strip(p)
    p = os.path.join(FIG, DECLARATIONS_SOURCE)
    if os.path.exists(p):
        yield "Declarations", declarations_text(_strip(p))
    for leg in LEGEND_SOURCES:
        p = os.path.join(FIG, leg)
        if os.path.exists(p):
            yield leg, _strip(p)


# DETECTION regex. The optional parentheses let it recognise "Zheng et al. (2021)" as one token.
# 2026-10-23 (v4.8 A3.6): the comma form "Zheng et al., 2022" (Harvard / APA style, which a legend or a pasted sentence may carry) is a citation too. The pattern read only
# "et al. 2022" and "et al. (2022)", so a comma-form citation was invisible to scan() (no number, no unmatched report), to unconverted() and unresolved() (they read this pattern)
# and to the rewrite (SUB_RE below), and would have shipped as typed. The same ",?" is in SUB_RE and in the same-author multi-year rule of to_vancouver().
CITE_RE = re.compile(
    r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+et\s+al\.?,?\s*\(?(\d{4})\)?"
    r"|([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+and\s+[A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+\s+(\d{4})"
    r"|([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+\(?(\d{4})\)?")

# SUBSTITUTION regex: identical except that it NEVER consumes a parenthesis.
# Using the detection regex to substitute silently deleted the closing bracket of any citation that
# ended a parenthesis -- "(... Graham et al. 2021), and apolipoprotein B" became "... Graham et al.
# [12], and apolipoprotein B", losing the ")" and running two clauses together. The token check was
# clean throughout, because nothing author-date-shaped was left behind; only a bracket-balance check
# catches it, and that check is now part of unconverted().
SUB_RE = re.compile(
    r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+et\s+al\.?,?\s*(\d{4})"
    r"|([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+and\s+([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+(\d{4})"
    r"|([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+(\d{4})")


def _strip(p):
    return re.sub(r"<!--.*?-->", "", open(p, encoding="utf-8").read(), flags=re.S)


def scan():
    """-> (master, ordered_keys, {master_key: number}, uncited_keys, unmatched_tokens).

    Order = first appearance across SECTIONS, then the Declarations, then the figure legends and the
    supplementary figure legends (see LEGEND_SOURCES). An explicit "X et al. YYYY" or "X and Y YYYY"
    token with no master entry is UNMATCHED; a bare "X YYYY" in the body only counts when it resolves,
    so noise such as "AHA 2023" is ignored. In a LEGEND an unresolved bare token also counts when the
    name has a lower-case letter and is not in LEGEND_NONCITE, and a token that resolves inside the
    supplementary legends is UNMATCHED (the supplement is cited as [Sn], not from the main list)."""
    master = _master()
    mnorm = {norm(k): k for k in master}
    order, seen, unmatched = [], set(), set()
    for label, text in _ordered_texts():
        for m in CITE_RE.finditer(text):
            last = m.group(1) or m.group(3) or m.group(5)
            year = m.group(2) or m.group(4) or m.group(6)
            key = mnorm.get(norm(f"{last} {year}"))
            if key and label == SUPPL_LEGEND_SOURCE:
                unmatched.add(f"{last} {year} (main-list reference in a supplementary legend)")
            elif key:
                if key not in seen:
                    seen.add(key)
                    order.append(key)
            elif m.group(1) or m.group(3):
                unmatched.add(f"{last} {year}")
            elif label in LEGEND_SOURCES and re.search(r"[a-zà-ɏ]", last) and last not in LEGEND_NONCITE:
                unmatched.add(f"{last} {year}")
    uncited = sorted(k for k in master if k not in seen)
    return master, order, {k: i for i, k in enumerate(order, 1)}, uncited, sorted(unmatched)


def numbering():
    """-> (master, ordered_keys, {master_key: number}). Order = first appearance across SECTIONS,
    then the Declarations."""
    master, order, amap, _uncited, _unmatched = scan()
    return master, order, amap


def to_vancouver(text, amap=None, master=None):
    """Replace every resolvable author-date token with its bracketed number.

    Three in-text shapes occur and all three must survive the rewrite as grammatical English:
      "(Zheng et al. 2021)"        -> "[4]"                  parenthetical, alone
      "(GLGC 2021; Graham et al. 2021)" -> "[12,13]"         parenthetical, several
      "Zheng et al. (2021) mapped" -> "Zheng et al. [4] mapped"   narrative -- the NAME stays
    """
    if amap is None or master is None:
        master, _order, amap = numbering()
    mnorm = {norm(k): k for k in master}

    def number_of(last, year):
        key = mnorm.get(norm(f"{last} {year}"))
        return amap.get(key) if key else None

    # ---- 0. same-author multi-year: "Ndumele et al. 2023, 2026" is TWO references sharing one
    # author string. Without this rule the later years are orphaned and silently dropped -- the
    # Discussion's "(Ndumele et al. 2023, 2026)" became "(Ndumele et al. [1], 2026)", losing a
    # citation entirely. Must run before the single-token rules consume the first year.
    def multiyear(m):
        years = re.findall(r"\d{4}", m.group(2))
        nums = [number_of(m.group(1), y) for y in years]
        if any(n is None for n in nums):
            return m.group(0)
        return f"{m.group(1)} et al. [" + ",".join(str(n) for n in sorted(set(nums))) + "]"
    text = re.sub(r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+et\s+al\.,?\s*(\d{4}(?:\s*,\s*\d{4})+)", multiyear, text)

    # ---- 1. narrative form: "Name et al. (2021)" keeps the name, the year becomes the number.
    def narrative(m):
        n = number_of(m.group(1), m.group(2))
        return f"{m.group(0)[:m.group(0).index('(')]}[{n}]" if n else m.group(0)
    text = re.sub(r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+et\s+al\.\s+\((\d{4})\)", narrative, text)
    # Round 3 (independent check VERIFY_P3A Major 2): two-author narrative "Sharma and Levin (2026) reported" keeps both names.
    def narrative2(m):
        n = number_of(m.group(1), m.group(3))
        return f"{m.group(1)} and {m.group(2)} [{n}]" if n else m.group(0)
    text = re.sub(r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+and\s+([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)\s+\((\d{4})\)", narrative2, text)

    # ---- 2. parenthetical groups: rewrite the WHOLE parenthesis when every element resolves.
    def parenthetical(m):
        inner = m.group(1)
        parts = re.split(r"\s*;\s*", inner)
        nums, ok = [], True
        for part in parts:
            mm = CITE_RE.fullmatch(part.strip())
            if not mm:
                ok = False
                break
            n = number_of(mm.group(1) or mm.group(3) or mm.group(5),
                          mm.group(2) or mm.group(4) or mm.group(6))
            if n is None:
                ok = False
                break
            nums.append(n)
        if ok and nums:
            return "[" + ",".join(str(n) for n in sorted(set(nums))) + "]"
        return m.group(0)
    text = re.sub(r"\(([^()]*\d{4}[^()]*)\)", parenthetical, text)

    # ---- 3. any remaining bare token inside prose or a mixed parenthesis. SUB_RE, not CITE_RE:
    # see the comment on SUB_RE for the closing-bracket bug this distinction fixes.
    def bare(m):
        if m.group(1):                                  # "Name et al. 2021"
            n = number_of(m.group(1), m.group(2))
            return f"{m.group(1)} et al. [{n}]" if n else m.group(0)
        if m.group(3):                                  # "Name and Other 2021"
            n = number_of(m.group(3), m.group(5))
            return f"{m.group(3)} and {m.group(4)} [{n}]" if n else m.group(0)
        n = number_of(m.group(6), m.group(7))           # bare "Name 2021"
        return f"{m.group(6)} [{n}]" if n else m.group(0)
    text = SUB_RE.sub(bare, text)
    return text


def unconverted(text, master=None, amap=None):
    """Everything the rewrite may have missed. Must be empty.

    Two failure modes, not one. The obvious one is a surviving author-date token. The dangerous one
    is an ORPHANED YEAR -- "Ndumele et al. [1], 2026" -- where the first citation converted and the
    second was silently dropped. That leaves no author-date token to find, so a check that only
    looks for tokens reports success on a manuscript that has lost a reference."""
    if master is None or amap is None:
        master, _order, amap = numbering()
    mnorm = {norm(k): k for k in master}
    left = []
    for m in CITE_RE.finditer(text):
        last = m.group(1) or m.group(3) or m.group(5)
        year = m.group(2) or m.group(4) or m.group(6)
        if mnorm.get(norm(f"{last} {year}")):
            left.append("token: " + " ".join(m.group(0).split()))
    # Round 3: narrative forms with the year in parentheses ("X et al. (2020)", "X and Y (2026)", "X (2018)") are tokens too.
    for m in re.finditer(r"([A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)(?:\s+et\s+al\.|\s+and\s+[A-ZÀ-ɏ][A-Za-zÀ-ɏ\-]+)?\s+\(((?:19|20)\d{2})\)", text):
        if mnorm.get(norm(f"{m.group(1)} {m.group(2)}")):
            left.append("narrative token: " + " ".join(m.group(0).split()))
    for m in re.finditer(r"\[\d+(?:,\d+)*\]\s*,\s*((?:19|20)\d{2})\b", text):
        left.append("orphaned year after a citation: " +
                    " ".join(text[max(0, m.start() - 40):m.end() + 10].split()))
    return left


def bracket_delta(src, out):
    """Punctuation the rewrite must not touch. Returns the (open, close, square-open) differences;
    all three must be zero apart from the square brackets the citations themselves introduce."""
    return {"(": out.count("(") - src.count("("),
            ")": out.count(")") - src.count(")"),
            "[": out.count("[") - src.count("["),
            "]": out.count("]") - src.count("]")}


def unresolved(text, master=None):
    """Explicit author-date citations ("X et al. YYYY", "X and Y YYYY") that NO master entry resolves
    (2026-09-28). unconverted() cannot see these: it reports tokens the master resolves but the rewrite
    missed, so a citation with no entry at all survives the conversion unchanged and unreported. A bare
    "X YYYY" is not counted, for the reason scan() gives."""
    if master is None:
        master = _master()
    mnorm = {norm(k) for k in master}
    left = []
    for m in CITE_RE.finditer(text):
        if not (m.group(1) or m.group(3)):
            continue
        last = m.group(1) or m.group(3)
        year = m.group(2) or m.group(4)
        if norm(f"{last} {year}") not in mnorm:
            left.append("no reference entry: " + " ".join(m.group(0).split()))
    return left


def convert_declarations(text, amap=None, master=None):
    """Author-date -> Vancouver for the Declarations, with the same two checks the body sections
    get: nothing author-date-shaped may survive, and the rewrite may not unbalance any bracket.
    Raises rather than returning text that would ship a raw 'Name et al. YYYY' -- whether the master
    resolves that citation or not."""
    if amap is None or master is None:
        master, _order, amap = numbering()
    out = to_vancouver(text, amap, master)
    left = unconverted(out, master, amap) + unresolved(out, master)
    if left:
        raise ValueError(f"Declarations: citations left unconverted -> {left[:5]}")
    bd = bracket_delta(text, out)
    if bd["("] != bd[")"] or bd["["] != bd["]"]:
        raise ValueError(f"Declarations: Vancouver rewrite unbalanced brackets {bd}")
    return out


def reference_list(master, order):
    """Vancouver reference strings, numbered by first appearance, in CVD's stated example format
    (authors. Title. Journal abbrev. Year;Volume(Issue):Pages.) with the DOI appended -- CVD's own
    "Article within a journal by DOI" example carries a DOI, and the PMID aids the editor. An entry
    with no PMID (the software deposit) is printed with its DOI alone, never as "PMID: -"."""
    out = []
    for i, k in enumerate(order, 1):
        r = master[k]
        pm = f" PMID: {r['pmid']}." if has_pmid(r) else ""
        # 2026-12-23 (P3a): a web reference (no PMID, no DOI; the Neale UK Biobank release) is printed with the URL its entry carries.
        if r["doi"].strip() in ("—", "-", ""):
            assert "Available from: http" in r["cite"], f"{k}: an entry with no DOI must carry its URL"
            out.append(f"{i}. {r['cite']}{pm}")
            continue
        out.append(f"{i}. {r['cite']}{pm} https://doi.org/{r['doi']}")
    return out
