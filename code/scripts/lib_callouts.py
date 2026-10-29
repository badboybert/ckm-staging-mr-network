# -*- coding: utf-8 -*-
"""Figure and supplementary-figure CALLOUTS, parsed once and checked against the legends.

2026-10-20 (v4.8 A1c). Written before any panel moves, because v4.8 relocates Figure 1g to a supplementary
figure and adds a figure past S7. The checks that existed before this module were single-digit regexes
(`Figure (\\d)`, `Supplementary Figure S(\\d)`) that read two files, and nothing at all checked a
SUPPLEMENTARY panel letter, so "Supplementary Figure S6d" could name a panel that does not exist and every
gate stayed green.

What is checked, over every reader-facing surface the caller passes in:
  1. a callout names a figure whose legend exists (main Figure N, Supplementary Figure SN, N may be two digits);
  2. a callout that names a panel names one the legend defines, and a figure whose legend defines no
     panels takes no panel letter at all;
  3. every panel a legend defines is called by some callout on some surface (a panel nobody refers to is
     either dead or mis-lettered);
  4. (package only) the panels the .md legends define are the panels the .docx twins define.

A callout is `Figure 2d,e`, `Figures 2a-c and 3`, `Fig. 4(c)`, `Supplementary Figure S7b,d`,
`Supplementary Figures S1-S7`, `Figure S4` (bare S means supplementary), `S3/S4`. Legend headers
(`**Figure 1 | ...**`) are definitions, not callouts, and are skipped.

Pure functions; no file access, no globals, so the same code runs over the source tree (qa_manuscript.py)
and over the shipped package (gate_package.py) and can be mutation-tested on a copy.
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

import re

MAIN, SUPP = "main", "supp"

_RANGE = "–−" + r"\-"             # en dash, minus, hyphen (an em dash is a break, not a range)
# A figure number is one or two digits. A single panel letter is a lone letter, so that
# "Figure 4e, where" and "Figure 3a" do not read the first letter of an English word as a panel.
# 2026-10-21 (v4.8 A1e): UPPERCASE panel letters are parsed too ("Figure 3H"). The legends define lowercase panels, so
# an uppercase callout is read as the letter it names and checked like any other: "Figure 3e and 3H" calls a panel H
# that the legend does not define (CALLOUT-PANEL). Before, `[a-z]` made the parser blind to it. A panel LIST keeps the
# case of its first letter ("Figure 2D, E" is a list; "Figure 2d, E" is prose after the panel d).
_HEAD = re.compile(r"(?<![A-Za-z])(?P<supp>Supplementary\s+)?(?:Figures|Figure|Figs|Fig)\.?\s+(?=S?\d)")
_NUM = re.compile(r"(?P<s>S)?(?P<n>\d{1,2})(?!\d)")
_LET = r"[A-Za-z](?![A-Za-z0-9])"
# Letters after a comma or "and" are panel letters only when no English word follows them directly
# ("Figure 2d, a pattern" is prose; "Figure 2d, e)" and "Figure 2c, d and e" are panel lists).
_NOT_PROSE = r"(?!\s+(?!and\b)[a-z]{2,})"
_P_RANGE = re.compile(rf"\s*[{_RANGE}]\s*(?P<l>{_LET})")
_P_TIGHT = re.compile(rf",(?P<l>{_LET})")          # "2d,e": no space, always a panel list
_P_LIST = re.compile(rf"(?:\s*,\s*|\s+and\s+|\s*&\s*|\s*/\s*)(?P<l>{_LET}){_NOT_PROSE}")
_N_SEP = re.compile(r"\s*(?:,|and|&|/)\s*")
_N_RANGE = re.compile(rf"\s*[{_RANGE}]\s*(?=S?\d)")


def _letters(a, b):
    lo, hi = sorted((ord(a), ord(b)))
    return [chr(c) for c in range(lo, hi + 1)]


def _panel_spec(t, i):
    """Panel letters immediately after a figure number at t[i:]. Returns (letters, new_i)."""
    out = []
    m = re.compile(rf"\((?P<body>{_LET}(?:\s*[{_RANGE},]\s*{_LET})*)\)").match(t, i)   # Figure 2(a-c)
    if m:
        body = m.group("body")
        for part in re.split(r"\s*,\s*", body):
            ends = re.split(rf"\s*[{_RANGE}]\s*", part)
            out += _letters(ends[0], ends[-1]) if len(ends) == 2 else [ends[0]]
        return out, m.end()
    m = re.compile(_LET).match(t, i)
    if not m:
        return [], i
    out.append(m.group(0))
    i = m.end()
    while True:
        r = _P_RANGE.match(t, i)
        if r and re.match(_LET, t[r.start("l"):]) and r.group("l").isupper() == out[-1].isupper():
            out = out[:-1] + _letters(out[-1], r.group("l"))
            i = r.end()
            continue
        r = _P_TIGHT.match(t, i) or _P_LIST.match(t, i)
        if r and r.group("l").isupper() == out[0].isupper():
            out.append(r.group("l"))
            i = r.end()
            continue
        return out, i


def parse_callouts(text):
    """All figure callouts in `text` as dicts: kind, num, panels (list of letters, [] if none), raw."""
    found = []
    for h in _HEAD.finditer(text):
        # a legend header or an inventory row ("Figure 1 | ...") defines a figure, it does not call it
        first = _NUM.match(text, h.end())
        if not first:
            continue
        after = re.match(r"[^\n]{0,12}", text[first.end():first.end() + 12]).group(0)
        if re.match(r"[a-z]?\s*\|", after) or re.match(r"\*\*\s*\|", after):
            continue
        i = h.end()
        supp_head = bool(h.group("supp"))
        items = []
        while True:
            m = _NUM.match(text, i)
            if not m:
                break
            is_supp = supp_head or bool(m.group("s"))
            if items and (bool(m.group("s")) != items[0]["s"]) and not supp_head:
                break                                  # "Figure 3, S4": a different family, not a list
            n = int(m.group("n"))
            i = m.end()
            panels, i = _panel_spec(text, i)
            rg = _N_RANGE.match(text, i)
            if rg and not panels:                      # "Figures 1-4", "S1-S7"
                m2 = _NUM.match(text, rg.end())
                if m2:
                    n2 = int(m2.group("n"))
                    for k in range(min(n, n2), max(n, n2) + 1):
                        items.append({"s": is_supp, "n": k, "panels": []})
                    i = m2.end()
                    panels2, i = _panel_spec(text, i)
                    if panels2:
                        items[-1]["panels"] = panels2
                else:
                    items.append({"s": is_supp, "n": n, "panels": panels})
            else:
                items.append({"s": is_supp, "n": n, "panels": panels})
            sep = _N_SEP.match(text, i)
            if not sep:
                break
            nxt = _NUM.match(text, sep.end())
            if not nxt:
                break
            if supp_head and not nxt.group("s"):
                break                                  # "Supplementary Figures S3, 4 samples": not a list
            if not supp_head and nxt.group("s"):
                break
            i = sep.end()
        raw = " ".join(text[h.start():i].split())
        for it in items:
            found.append({"kind": SUPP if it["s"] else MAIN, "num": it["n"],
                          "panels": it["panels"], "raw": raw})
    return found


_MAIN_HDR = re.compile(r"^\s*\**Figure (\d{1,2}) \|", re.M)
_SUPP_HDR = re.compile(r"^\s*\**Supplementary Figure S(\d{1,2}) \|", re.M)
# markdown legends mark a panel "(**a**)"; the .docx twin carries "(a)" with the bold in a run
_PANEL_MD = re.compile(r"\(\*\*([a-z])\*\*\)")
_PANEL_PLAIN = re.compile(r"\((?:\*\*)?([a-z])(?:\*\*)?\)")


def legend_panels(text, kind, plain=False):
    """{figure number: set of panel letters its legend defines}. A figure with a legend and no panel
    labels maps to an empty set. The legend runs from its header to the next legend header or the next
    section heading / note line."""
    hdr = _MAIN_HDR if kind == MAIN else _SUPP_HDR
    pat = _PANEL_PLAIN if plain else _PANEL_MD
    heads = list(hdr.finditer(text))
    out = {}
    for k, m in enumerate(heads):
        end = len(text)
        nxt = [x.start() for x in (_MAIN_HDR, _SUPP_HDR) for x in x.finditer(text, m.end())]
        if nxt:
            end = min(nxt)
        seg = text[m.end():end]
        stop = re.search(r"\n(?:#{1,3} |_\()", seg)
        if stop:
            seg = seg[:stop.start()]
        found = pat.findall(seg)
        if plain:
            # a .docx legend has no bold marker to tell a panel label from any other "(x)", so keep the
            # run a, b, c, ... in order of first appearance: panel labels are always lettered from a
            run = []
            for ch in found:
                if ch == chr(ord("a") + len(run)):
                    run.append(ch)
            found = run
        out.setdefault(int(m.group(1)), set()).update(found)
    return out


def shipped_md(t):
    """What a reader receives from a markdown source: HTML comments and whole-line italic meta notes are
    removed, as build_submission_v1.clean_md does. Without this a callout inside a retirement note that
    never ships (SUPPL_FIGURES.md names Figure 4b in one) would count as calling the panel."""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    return "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))


# Panels that the SHIPPED v4.7 text defines in a legend and no prose surface calls (measured 2026-10-20 with
# this module over the package: Figure 3a, 4a and 4b; Supplementary Figure S3a and S3b - the source-data
# manifest names 4b in an inventory row, which is not a call). They are recorded, not excused: each is
# listed by name, a listed panel that gains a callout (or loses its legend) fails as ACCEPTED-STALE so the
# list can only shrink, and the v4.8 prose pass is expected to call them and empty it.
# 2026-10-22 (v4.8 A3.1f): Figure 1d added, as an accepted-uncalled panel with a dated note. A5: one Results sentence for Figure 1d (10 specifications,
# degree-null intervals, node bootstrap). Until A5 writes it no prose surface calls 1d: the A3.1 callout pairing it with the genome-wide (5 x 10^-8) sentence was
# wrong (1d's strictest row is P < 1e-8, 37 edges, not the genome-wide variant's 39) and was removed. When A5 adds the sentence this entry fails as ACCEPTED-STALE
# and must be deleted.
# 2026-10-22 (v4.8 A3.2): Figure 2e (exploratory subtype CAD shares) was described by no Results sentence yet and was listed here.
# 2026-10-22 (v4.8 A3.2f): RESULTS.md:38 now describes 2e (the post hoc shares, the difference and its interval, P at rho = 0) and calls it, so the entry is removed
# (it would fail as ACCEPTED-STALE).
# 2026-10-23 (v4.8 A3.4): main Figure 4 was redrawn. The old 4a and 4b (staging by cohort) are now Supplementary Figure S10a and S10b, which RESULTS.md does not call either; the
# entries (MAIN, 4, "a") and (MAIN, 4, "b") now name the NEW panels (a: conditional BMI -> HF odds ratios by adjustment set; b: univariable designs and the zero-overlap HF-edge
# contrast). No Results sentence describes either yet. A5 writes them (the East Asian conditional estimates, the zero-overlap contrast) and must delete both entries; they fail as
# ACCEPTED-STALE the day a sentence calls them. Supplementary Figure S10a, b and c are called from RESULTS.md (the staging sentence and the global-scaling sentence).
# 2026-10-24 (v4.8 A3.7): Table 1 row 2 now calls Figure 4a ('all three in Figure 4a': the primary, Biobank-Japan-only and KoGES odds ratios, which is what the panel shows; V8 had found the row
# citing 'Figure 4' for fits no figure shows). A panel that a reader-facing surface calls is not uncalled, so (MAIN, 4, "a") leaves the list (it would fail as ACCEPTED-STALE). A Results sentence
# for 4a is still owed in A5 (RESTART_A3.md), but no gate enforces it any longer; 4b is still uncalled.
# 2026-10-24 (v4.8 A4f): (MAIN, 1, "d") left the list. The Supplementary Figure S9 legend now says "as under Figure 1d's P < 10^-8 rule" (C-17), which is a callout of 1d.
# 2026-10-25 (v4.8 A5.1): the finding-first Results call every panel (Figure 3a in "Figure 3a,f", Figure 4b in the univariable-designs paragraph, Supplementary Figure S3a and S3b in
# "Supplementary Figure S3a,b"), so all four remaining entries would fail as ACCEPTED-STALE and the list is EMPTY. It stays a shrink-only mechanism: an entry may be added only for a panel a
# reader-facing surface does not call, with a dated note, and fails as ACCEPTED-STALE the day a surface calls it.
ACCEPTED_UNCALLED = set()


def check_callouts(surfaces, main_panels, supp_panels, called_from=None, accepted=ACCEPTED_UNCALLED):
    """Return a list of (check id, message). `surfaces` is {name: text}; `called_from`, if given, is the
    subset of surface names whose callouts count as CALLING a panel (default: all of them).

    Check ids: CALLOUT-FIG   a callout to a figure whose legend does not exist
               CALLOUT-PANEL a callout to a panel its legend does not define
               PANEL-UNCALLED a legend panel no callout reaches (unless listed in ACCEPTED_UNCALLED)
               ACCEPTED-STALE an ACCEPTED_UNCALLED entry that is now called or no longer defined
    """
    problems, called = [], set()
    for name in sorted(surfaces):
        for c in parse_callouts(surfaces[name]):
            table = supp_panels if c["kind"] == SUPP else main_panels
            label = (f"Supplementary Figure S{c['num']}" if c["kind"] == SUPP else f"Figure {c['num']}")
            if c["num"] not in table:
                problems.append(("CALLOUT-FIG", f"{name}: '{c['raw']}' names {label}, which has no legend"))
                continue
            defined = table[c["num"]]
            for p in c["panels"]:
                if p not in defined:
                    shown = (f"defines panels {sorted(defined)}" if defined
                             else "defines no panels (a single-panel figure takes no letter)")
                    problems.append(("CALLOUT-PANEL", f"{name}: '{c['raw']}' calls {label}{p}, "
                                                      f"but its legend {shown}"))
                elif called_from is None or name in called_from:
                    called.add((c["kind"], c["num"], p))
    for kind, table in ((MAIN, main_panels), (SUPP, supp_panels)):
        for n, letters in sorted(table.items()):
            for p in sorted(letters):
                if (kind, n, p) not in called and (kind, n, p) not in accepted:
                    label = f"Supplementary Figure S{n}" if kind == SUPP else f"Figure {n}"
                    problems.append(("PANEL-UNCALLED", f"{label}{p} is defined in its legend but no "
                                                      f"surface calls it"))
    for kind, n, p in sorted(accepted):
        label = f"Supplementary Figure S{n}" if kind == SUPP else f"Figure {n}"
        table = supp_panels if kind == SUPP else main_panels
        if p not in table.get(n, set()):
            problems.append(("ACCEPTED-STALE", f"{label}{p} is on the accepted-uncalled list but its legend "
                                               f"no longer defines it; remove it from lib_callouts.ACCEPTED_UNCALLED"))
        elif (kind, n, p) in called:
            problems.append(("ACCEPTED-STALE", f"{label}{p} is on the accepted-uncalled list but is now "
                                               f"called; remove it from lib_callouts.ACCEPTED_UNCALLED"))
    return problems


def self_test():
    """The parser against hand-written cases; returns a list of failures (empty = all agree)."""
    cases = [
        ("see Figure 2d,e for", [("main", 2, ["d", "e"])]),
        ("(Figure 2a–c)", [("main", 2, ["a", "b", "c"])]),
        ("Figures 2 and 4", [("main", 2, []), ("main", 4, [])]),
        ("Figures 1–4 show", [("main", k, []) for k in (1, 2, 3, 4)]),
        ("Figure 4e, where SBP", [("main", 4, ["e"])]),
        ("Figure 4e, a pattern of", [("main", 4, ["e"])]),
        ("Figure 4c and 4d carry", [("main", 4, ["c"]), ("main", 4, ["d"])]),
        ("Figure 2c, d and e", [("main", 2, ["c", "d", "e"])]),
        ("Figure 1f and Figure 3c–f", [("main", 1, ["f"]), ("main", 3, ["c", "d", "e", "f"])]),
        ("Figs. 3b", [("main", 3, ["b"])]),
        ("Fig 4(c)", [("main", 4, ["c"])]),
        ("Figure 4e — corroborated", [("main", 4, ["e"])]),
        # 2026-10-21 (v4.8 A1e): uppercase panel letters
        ("Figure 3e and 3H", [("main", 3, ["e"]), ("main", 3, ["H"])]),
        ("Figure 2A–C show", [("main", 2, ["A", "B", "C"])]),
        ("Supplementary Figure S7B,D)", [("supp", 7, ["B", "D"])]),
        ("Fig 4(C)", [("main", 4, ["C"])]),
        ("Figure 4E, where SBP", [("main", 4, ["E"])]),
        ("Figure 2D, E and F", [("main", 2, ["D", "E", "F"])]),
        ("Figure 2d, E", [("main", 2, ["d"])]),
        ("Figure 2d, I found", [("main", 2, ["d"])]),
        ("Supplementary Figure S7b,d)", [("supp", 7, ["b", "d"])]),
        ("Supplementary Figure S12a", [("supp", 12, ["a"])]),
        ("Supplementary Figure S10b–d and S11", [("supp", 10, ["b", "c", "d"]), ("supp", 11, [])]),
        ("Supplementary Figures S1–S7, with", [("supp", k, []) for k in range(1, 8)]),
        ("Supplementary Figures S8–S12", [("supp", k, []) for k in range(8, 13)]),
        ("Supplementary Figure S3/S4 legends", [("supp", 3, []), ("supp", 4, [])]),
        ("Supplementary Figure S1 and Table S2", [("supp", 1, [])]),
        ("Figure S4, and the", [("supp", 4, [])]),
        ("Supplementary Figures S3, S4 and S12c", [("supp", 3, []), ("supp", 4, []), ("supp", 12, ["c"])]),
        ("**Figure 1 | Genetically inferred", []),
        ("**Supplementary Figure S7 | The atherogenic", []),
        ("Figure 1 | `fig1_bootstrap.csv`", []),
        ("Config 3 and Configuration 4", []),
    ]
    bad = []
    for text, want in cases:
        got = [(c["kind"], c["num"], c["panels"]) for c in parse_callouts(text)]
        if got != want:
            bad.append(f"parse {text!r}: wanted {want}, got {got}")
    leg = ("**Figure 1 | A.**\n(**a**) x (**b**) y\n\n**Figure 2 | B.**\nno panels here\n\n"
           "## next heading\n")
    if legend_panels(leg, MAIN) != {1: {"a", "b"}, 2: set()}:
        bad.append(f"legend_panels main: {legend_panels(leg, MAIN)}")
    sleg = "**Supplementary Figure S10 | T.**\n(**a**) p (**c**) q\n"
    if legend_panels(sleg, SUPP) != {10: {"a", "c"}}:
        bad.append(f"legend_panels two-digit supp: {legend_panels(sleg, SUPP)}")
    probs = check_callouts({"x": "Figure 1a, Figure 1c, Supplementary Figure S10c, Supplementary Figure S11"},
                           {1: {"a", "b"}}, {10: {"a", "c"}}, accepted=set())
    ids = sorted(i for i, _ in probs)
    if ids != ["CALLOUT-FIG", "CALLOUT-PANEL", "PANEL-UNCALLED", "PANEL-UNCALLED"]:
        bad.append(f"check_callouts ids: {ids}")
    # 2026-10-21 (v4.8 A1e): an uppercase panel the legend does not define is a CALLOUT-PANEL, and it does not call 'a'
    probs = check_callouts({"x": "Figure 1a and 1H, Figure 1B"}, {1: {"a", "b"}}, {}, accepted=set())
    ids = sorted(i for i, _ in probs)
    if ids != ["CALLOUT-PANEL", "CALLOUT-PANEL", "PANEL-UNCALLED"]:
        bad.append(f"check_callouts uppercase panels: {ids}")
    # a single-panel figure takes no letter; an accepted panel that is called, or gone, is stale
    probs = check_callouts({"x": "Supplementary Figure S5b and Figure 1a"}, {1: {"a", "b"}}, {5: set()},
                           accepted={(MAIN, 1, "a"), (MAIN, 1, "b"), (MAIN, 1, "z")})
    ids = sorted(i for i, _ in probs)
    if ids != ["ACCEPTED-STALE", "ACCEPTED-STALE", "CALLOUT-PANEL"]:
        bad.append(f"check_callouts single-panel / stale ids: {ids}")
    # called_from: a callout on a surface outside the set does not call a panel
    probs = check_callouts({"prose": "no callouts", "manifest": "Figure 1a"}, {1: {"a"}}, {},
                           called_from={"prose"}, accepted=set())
    if [i for i, _ in probs] != ["PANEL-UNCALLED"]:
        bad.append(f"check_callouts called_from: {probs}")
    # docx legends: only the run a, b, c... counts, so a later "(i)" or "(s)" is not a panel
    dleg = "Figure 1 | T.\n(a) x (b) y (s) z (d) w\n"
    if legend_panels(dleg, MAIN, plain=True) != {1: {"a", "b"}}:
        bad.append(f"legend_panels plain run filter: {legend_panels(dleg, MAIN, plain=True)}")
    note_in = "keep\n_a note about Figure 9z_\nalso keep <!-- Figure 8 -->"
    if shipped_md(note_in) != "keep\nalso keep ":
        bad.append(f"shipped_md: {shipped_md(note_in)!r}")
    return bad


if __name__ == "__main__":
    import sys
    bad = self_test()
    for b in bad:
        print("SELF-TEST FAIL:", b)
    print("lib_callouts self-test:", "FAILED" if bad else "ok")
    sys.exit(1 if bad else 0)
