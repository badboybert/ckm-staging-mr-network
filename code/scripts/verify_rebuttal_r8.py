# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R8.md.

R8 answers the round-8 final integrity review of v4.4 (18 September 2026) and its figure addendum
(19 September 2026). Same inherited rules as the r7 verifier:

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Counts stated in the letter are PARSED from the letter
    and compared with manifest/CANONICAL_FACTS.json and with an independent recount of the shipped
    files. The package version is derived from build_submission_v1.py.
  * ABSENCE CLAIMS ARE PAIRED WITH PRESENCE. Every "X is gone" claim is checked against the CURRENT
    package AND against the PREVIOUS one, so a blind reader cannot pass it: if the phrase was not in
    v4.4 either, the claim was vacuous and the check fails.
  * CROSS-REPRESENTATION. Every "> " quotation must occur verbatim in a shipped .md AND in the .docx
    the journal actually reads.
  * FIGURE CLAIMS ARE READ FROM THE PDF, not from the R source: the S6b axis title, the new category
    shapes' legend labels, and the annotation sizes the letter says were raised.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r8.py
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

import glob
import io
import json
import os
import re
import sys
import zipfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
RES = os.path.join(BASE, "results")

_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
PKG = os.environ.get("CKM_R8_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
LETTER = os.environ.get("CKM_R8_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R8.md")
# The package the round-8 review actually read, taken from the review's own file name, never typed.
_rv = glob.glob(os.path.join(ROOT, "CKM_Paper4_round8_final_integrity_review_*.docx"))
assert len(_rv) == 1, f"expected exactly one round-8 integrity review, found {_rv}"
REVIEW = _rv[0]
PREV_VERSION = re.search(r"_review_(v[\d.]*\d)_", os.path.basename(REVIEW)).group(1)
PREV = os.path.join(ROOT, f"submission package {PREV_VERSION}")
for _p in (PKG, LETTER, PREV):
    assert os.path.exists(_p), f"missing {_p}"

sys.path.insert(0, SHARED_LIB)
from pdftext import pdf_text                                                # noqa: E402

OK, BAD = [], []


def check(label, cond, detail=""):
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  \u2717 FAIL "), label, "" if cond else f" [{detail}]")


def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


def docx_text(p):
    import docx
    d = docx.Document(p)
    return "\n".join([q.text for q in d.paragraphs] +
                     [c.text for t in d.tables for r in t.rows for c in r.cells])


def xlsx_text(p):
    import openpyxl
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = "\n".join(list(wb.sheetnames) +
                    [str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                     for v in row if isinstance(v, str)])
    wb.close()
    return out


def surfaces(pkg):
    out = {}
    for p in sorted(glob.glob(os.path.join(pkg, "**", "*"), recursive=True)):
        if not os.path.isfile(p):
            continue
        rel = os.path.relpath(p, pkg).replace("\\", "/")
        e = os.path.splitext(p)[1].lower()
        try:
            if e in (".md", ".txt", ".csv"):
                out[rel] = io.open(p, encoding="utf-8", errors="replace").read()
            elif e == ".docx":
                out[rel] = docx_text(p)
            elif e == ".xlsx":
                out[rel] = xlsx_text(p)
            elif e == ".pdf":
                out[rel] = pdf_text(p)
        except Exception as exc:                 # a reader that fails must be loud, never "clean"
            print(f"  READER FAILED on {rel}: {exc}")
            raise
    return out


LET = re.sub(r"<!--.*?-->", "", io.open(LETTER, encoding="utf-8").read(), flags=re.S)
LETN = norm(LET)
SURF = surfaces(PKG)
PSURF = surfaces(PREV)
FACTS = json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
MD = "\n".join(v for k, v in SURF.items() if k.endswith(".md"))
DOCX = "\n".join(v for k, v in SURF.items() if k.endswith(".docx"))
ALLTXT = "\n".join(SURF.values())
PALL = "\n".join(PSURF.values())

print(f"verify_rebuttal_r8 — letter vs {os.path.basename(PKG)} (previous: {os.path.basename(PREV)})")
print(f"  {len(SURF)} text-bearing shipped surfaces read\n")


def lint(pat, flags=0):
    return re.search(pat, LETN, flags)


def stated(pat, expected, label):
    m = lint(pat)
    got = m and int(m.group(1).replace(",", ""))
    check(label, got == expected, f"letter={got} package={expected}")


# ================================== 0. liveness ==================================================
check("§0 the package was read as text (a known string from the manuscript is recoverable)",
      "cardiovascular\u2013kidney\u2013metabolic" in MD and len(SURF) >= 60, f"{len(SURF)} surfaces")
check("§0 the previous package was read too (absence claims are checked against it)",
      "cardiovascular\u2013kidney\u2013metabolic" in PALL and len(PSURF) >= 60, f"{len(PSURF)} surfaces")

# ================================== 1. headline numbers ==========================================
def _pkg_files(pkg):
    return sorted(os.path.relpath(p, pkg).replace("\\", "/")
                  for p in glob.glob(os.path.join(pkg, "**", "*"), recursive=True) if os.path.isfile(p))


def _man_rows(pkg):
    _m = io.open(os.path.join(pkg, "MANIFEST_checksums.txt"), encoding="utf-8").read()
    return [l for l in _m.split("\n") if re.match(r"^[0-9a-f]{32}\s+\d+\s+\S", l)]


def _zip_entries(pkg, ver):
    _z = os.path.join(os.path.dirname(os.path.abspath(pkg)), f"CKM_Paper4_submission_package_{ver}.zip")
    assert os.path.isfile(_z), f"missing archive {_z}"              # refuse loudly, never count zero
    with zipfile.ZipFile(_z) as z:
        return [n for n in z.namelist() if not n.endswith("/")]


# 28 September 2026: these three counts are a DATED record, not live state. Section 7 item 9 explains
# the 102 by the round-8 addition of renal_interaction.csv, and Section 8 names the package the round
# verified ("against submission package v4.5"). reconcile_letters.py re-derives the letter's word and
# reference counts but has no rule for these three shapes, so they stayed at the round-8 values while
# round 11 added a source-data file (v4.7: 103 / 102 / 103) and these checks went red against the live
# package. They now read the package the letter's OWN Section 8 heading names - parsed, never typed -
# and every "package holds N files" in the letter must agree with it, not just the first. The letter
# carries a dated note stating the round-11 counts; that note is checked against its own package below.
_hv = lint(r"Verification \(\d{4}-\d{2}-\d{2}, against submission package (v[\d.]*\d)\)")
assert _hv, "the letter's Section 8 heading no longer names the package it verified"
HIST_VERSION = _hv.group(1)
HIST = os.path.join(ROOT, f"submission package {HIST_VERSION}")
assert os.path.isdir(HIST), f"the package the letter verified is missing: {HIST}"
# 28 September 2026 (non-vacuity pass): the heading alone is not an anchor. Rewriting it AND the dated
# note to v4.6, whose counts coincide with v4.5's (102 / 101 / 102), left this verifier green. The
# package round 8 produced is also the one the NEXT review read, and that version is in the round-9
# review's own file name - a source outside this letter, derived the same way PREV_VERSION is.
_r9rv = glob.glob(os.path.join(ROOT, "CKM_Paper4_round9_*review_v*.docx"))
assert len(_r9rv) == 1, f"expected exactly one round-9 review, found {_r9rv}"
NEXT_READ = re.search(r"_review_(v[\d.]*\d)_", os.path.basename(_r9rv[0])).group(1)
check("§1 the package Section 8 names is the one the round-9 review read (an anchor outside this letter)",
      HIST_VERSION == NEXT_READ, f"letter={HIST_VERSION} round-9 review={NEXT_READ}")
_hfiles = _pkg_files(HIST)
# 28 September 2026: every file count the letter gives for that package, the Section 8 table's
# "Gates A–F, N files" row included - it is the same dated count, and was checked by nothing.
_holds = sorted({int(x) for x in re.findall(r"(?:package holds|Gates A–F,) (\d+) files", LETN)})
_nholds = len(re.findall(r"(?:package holds|Gates A–F,) (\d+) files", LETN))
check(f"§1 the file count the letter states is the folder's ({HIST_VERSION}, the package Section 8 verified)",
      _holds == [len(_hfiles)] and _nholds >= 3, f"letter={_holds} x{_nholds} {HIST_VERSION}={len(_hfiles)}")
stated(r"MANIFEST_checksums\.txt lists (\d+) files", len(_man_rows(HIST)),
       f"§1 the manifest row count the letter states is the manifest's ({HIST_VERSION})")
stated(r"archive holds (\d+) entries", len(_zip_entries(HIST, HIST_VERSION)),
       f"§1 the archive entry count the letter states is the archive's ({HIST_VERSION})")
# the dated note: what changed since, and the three counts of the package that changed it
_nt = lint(r"\[28 September 2026: superseded — these three counts are those of (v[\d.]*\d)[^\]]*?"
           r"`([^`]+)`[^\]]*?so (v[\d.]*\d) has (\d+) files on disk, (\d+) manifest rows and (\d+) archive entries")
NOTE_PKG, _nfiles, _prior = None, [], None
if _nt:
    _nv = _nt.group(3)
    NOTE_PKG = os.path.join(ROOT, f"submission package {_nv}")
    assert os.path.isdir(NOTE_PKG), f"the package the dated note names is missing: {NOTE_PKG}"
    _nfiles = _pkg_files(NOTE_PKG)
    # the package immediately before the note's (the round-10 package), found on disk, so "added in
    # round 11" is tested rather than asserted
    _vkey = lambda v: tuple(int(x) for x in v.lstrip("v").split("."))       # noqa: E731
    _older = sorted((os.path.basename(d)[len("submission package "):]
                     for d in glob.glob(os.path.join(ROOT, "submission package v*")) if os.path.isdir(d)),
                    key=_vkey)
    _older = [v for v in _older if re.fullmatch(r"v\d+(?:\.\d+)*", v) and _vkey(v) < _vkey(_nv)]
    _prior = _older[-1] if _older else None
check("§1 the dated note names the package Section 8 verified, the one added file, and the new counts",
      _nt is not None and _nt.group(1) == HIST_VERSION
      and set(_nfiles) - set(_hfiles) == {_nt.group(2)} and not set(_hfiles) - set(_nfiles)
      and _prior is not None and _nt.group(2) not in _pkg_files(os.path.join(ROOT, f"submission package {_prior}"))
      and "added in round 11" in LETN
      and [int(_nt.group(i)) for i in (4, 5, 6)]
      == [len(_nfiles), len(_man_rows(NOTE_PKG)), len(_zip_entries(NOTE_PKG, _nv))],
      _nt and f"note={_nt.groups()} added={sorted(set(_nfiles) - set(_hfiles))} prior={_prior}")
stated(r"main text (\d[\d,]*) words", FACTS["main_text_words"], "§1 main-text words match CANONICAL_FACTS")
stated(r"Abstract (\d+) words by the package convention", FACTS["abstract_full_words"],
       "§1 the abstract's package-convention count matches CANONICAL_FACTS")
stated(r"(\d+) references", FACTS["references_cited"], "§1 the reference count matches CANONICAL_FACTS")
_secs = lint(r"Introduction (\d+), Methods ([\d,]+), Results ([\d,]+), Discussion ([\d,]+), Conclusions (\d+)")
check("§1 the per-section word counts are CANONICAL_FACTS'",
      _secs and [int(g.replace(",", "")) for g in _secs.groups()] ==
      [FACTS["word_counts"][k] for k in ("INTRODUCTION", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSIONS")],
      _secs and _secs.groups())

# ================================== quotations ===================================================
QUOTES = [q.strip() for q in re.findall(r"^> (.+)$", LET, flags=re.M)]
check("§Q the letter carries the quotations it claims to", len(QUOTES) >= 8, f"{len(QUOTES)} quotations")
_qmd = [q for q in QUOTES if norm(q) not in norm(MD)]
check("§Q every '> ' quotation occurs verbatim in a shipped .md", not _qmd, _qmd[:2])
_qdx = [q for q in QUOTES if norm(q) not in norm(DOCX)]
check("§Q every quotation also reaches a shipped .docx (the representation the journal reads)",
      not _qdx, _qdx[:2])

# ================================== 2. mandatory corrections =====================================
def retired(phrase, label, where=None):
    """An absence claim, paired with a presence check on the PREVIOUS package."""
    hay = where or ALLTXT
    check(label, phrase.lower() not in norm(hay).lower() and phrase.lower() in norm(PALL).lower(),
          f"now={phrase.lower() in norm(hay).lower()} before={phrase.lower() in norm(PALL).lower()}")


# M2 / M3 / M4 — the new sentences are in the shipped Methods and Introduction
check("§2 M2 the summary-data design sentence is in the shipped Methods",
      "summary-data Mendelian randomization" in SURF["01_manuscript/METHODS.md"]
      and "one-sample" in SURF["01_manuscript/METHODS.md"])
retired("two-sample Mendelian randomization (MR) study", "§2 M2 the blanket two-sample label is gone (it was in " + PREV_VERSION + ")")
check("§2 M3 the Introduction states the battery's true scope",
      "MR-PRESSO on every Bonferroni-significant edge" in SURF["01_manuscript/INTRODUCTION.md"]
      and "targeted CAUSE analyses" in SURF["01_manuscript/INTRODUCTION.md"])
retired("carried through a fixed sensitivity battery", "§2 M3 the 'fixed sensitivity battery' phrasing is gone")
check("§2 M4 both the Introduction and the Methods state the KoGES purpose as persistence",
      "outside hospital-based ascertainment" in SURF["01_manuscript/INTRODUCTION.md"]
      and "outside hospital-based ascertainment" in SURF["01_manuscript/METHODS.md"])
retired("separate ascertainment selection from ancestry biology", "§2 M4 the separation claim is gone")

# M4's stated evidence is the KoGES row itself
_kog = [r for r in io.open(os.path.join(RES, "koges_triangulation.csv"), encoding="utf-8").read().split("\n")
        if r.startswith('"KoGES_DM","KoGES_BMI"')]
_kp = float(_kog[0].split(",")[5]) if _kog else None
_lp4 = lint(r"KoGES IVW is null \(P = ([\d.]+)\)")
check("§2 M4 the KoGES IVW P the letter quotes is koges_triangulation.csv's",
      _lp4 and _kp is not None and abs(float(_lp4.group(1)) - _kp) < 0.005, f"letter={_lp4 and _lp4.group(1)} csv={_kp}")

# M5 — the unit note, the cascade claim cell, and the interaction precision
check("§2 M5 the native-scale unit note is in Table 1",
      "native scale" in SURF["01_manuscript/TABLES.md"]
      and "per unit increase in log-odds liability" in SURF["01_manuscript/TABLES.md"])
retired("All effects are per standard deviation", "§2 M5 the universal per-SD sentence is gone")
_ri = [r for r in io.open(os.path.join(RES, "renal_interaction.csv"), encoding="utf-8").read().split("\n")
       if r.startswith("BMI,CKD,EAS_ZERO")]
_zp = float(_ri[0].split(",")[-1]) if _ri else None
check("§2 M5 the zero-overlap interaction is printed at the letter's precision on every surface that carries it",
      _zp is not None and f"{_zp:.4f}" == "0.0504"
      and all("0.0504" in SURF[k] for k in ("01_manuscript/RESULTS.md", "01_manuscript/DISCUSSION.md",
                                            "01_manuscript/TABLES.md", "01_manuscript/FIGURE_LEGENDS.md")),
      f"csv={_zp}")
check("§2 M5 no surface still prints that interaction as 0.05",
      not re.search(r"zero.overlap design \(\*?P\*? = 0\.05\)", ALLTXT)
      and not re.search(r"0\.05 with zero overlap", ALLTXT))

# M6 / M7 / M8 / M11 — retired phrasings, each paired with the previous package
retired("bidirectional and unresolved", "§2 M6 'bidirectional and unresolved' is gone")
check("§2 M6 the calibrated CAD→HF sentence is in the Discussion",
      "strong evidence for CAD\u2192HF" in SURF["01_manuscript/DISCUSSION.md"])
retired("suffice to explain the pattern", "§2 M7 'suffice to explain the pattern' is gone")
retired("underpowered signal", "§2 M7 'underpowered signal' is gone from the manuscript")
# Round 8b (review): this was three PRESENCE tests, so it could not notice a fourth surface carrying
# the word - and one did (Table S13's caption), while the letter said "two places". The set is derived
# and compared, so an unnamed surface fails.
_UP_NAMED = {"01_manuscript/TABLES.md", "01_manuscript/CKM_Paper4_manuscript.docx",
             "02_cover_declarations/STROBE_MR_CHECKLIST.md",
             "02_cover_declarations/STROBE_MR_CHECKLIST.docx",
             "04_supplementary/Supplementary_Tables.xlsx"}
_UP_FOUND = {k for k, v in SURF.items() if "underpowered" in v.lower()}
check("§2 M7 'underpowered' survives on exactly the surfaces the letter names",
      _UP_FOUND == _UP_NAMED, f"unexpected={sorted(_UP_FOUND - _UP_NAMED)} missing={sorted(_UP_NAMED - _UP_FOUND)}")
check("§2 M7 the letter says three places, and Table S13's caption is one of them",
      "survives in three places" in LETN and "Table S13's caption" in LETN
      and "underpowered" not in SURF["01_manuscript/ABSTRACT.md"].lower())
check("§2 M7 the Abstract carries the staging limitation the letter quotes",
      "neither graph-level portability nor stage concordance was established" in SURF["01_manuscript/ABSTRACT.md"])
retired("bound magnitude but not direction", "§2 M8 'bound magnitude but not direction' is gone")
retired("pleiotropy-inflated linear null", "§2 M11 'pleiotropy-inflated linear null' is gone")
retired("pleiotropy-inflated heterogeneity", "§2 M11 the same jargon is gone from Table 1 too")

# M9 / S-table captions live in the workbook
WB = SURF["04_supplementary/Supplementary_Tables.xlsx"]
PWB = PSURF["04_supplementary/Supplementary_Tables.xlsx"]
for _phrase, _lab in (("not reverse causation", "§2 M9 the S5 'not reverse causation' assertion is gone"),
                      ("the reverse signal is real", "§2 M9 the S5 'reverse signal is real' assertion is gone"),
                      ("feedback or an index-event effect", "§2 M9 the S5b mechanism assertion is gone"),
                      ("stays beyond chance", "§4 the S12 'beyond chance' title is gone"),
                      ("consistent with a causal effect on CAD", "§4 the S18 causal title is gone")):
    check(_lab, _phrase.lower() not in WB.lower() and _phrase.lower() in PWB.lower(),
          f"now={_phrase.lower() in WB.lower()} before={_phrase.lower() in PWB.lower()}")
for _phrase, _lab in (("not treated as directionally supported", "§2 M9 S5 states the calibrated verdict"),
                      ("statistically non-null but pleiotropy-caveated", "§2 M9 S5's caveated verdict is calibrated"),
                      ("compatible with feedback, index-event bias", "§2 M9 S5b is calibrated"),
                      ("beyond the label-permutation null", "§4 S12 names the null it clears"),
                      ("showed MR associations with CAD and T2D", "§4 S18 is an association title"),
                      ("per unit increase in log-odds liability", "§4 S2 spells out the unit"),
                      ("shorthand for per unit increase in log-odds liability", "§4 S10 defines its own shorthand")):
    check(_lab, _phrase.lower() in WB.lower(), "absent from the workbook")

# M10 — the figure itself, read from the PDF
S6 = SURF["04_supplementary/SupplFig6.pdf"]
check("§2 M10 Supplementary Figure S6 draws the corrected axis title",
      "T2D / DM \u2192 adiposity" in S6 and "(BMI or waist)" in S6
      and "T2D / DM \u2192 adiposity" not in PSURF["04_supplementary/SupplFig6.pdf"],
      "axis title not found in the PDF text layer")
# 28 September 2026: round 11 removed the Taiwan Biobank comparator and with it the TWB waist row S6b
# drew, so the caption's (b) clause moved from "covering BMI and two waist outcomes" to "covering BMI
# and waist". The R8 claim - the caption states the KoGES IVW null and the estimator dependence - is
# unchanged and still asserted, now inside the S6 legend rather than anywhere in the file. The waist
# clause is no longer a pinned literal: the number of waist outcomes the caption states must equal the
# number of waist rows the PDF draws, so the retired "two waist outcomes" fails against a one-waist
# figure, and a reader that recovers no waist row fails rather than passing.
_WAISTN = {"two": 2, "three": 3, "four": 4}


def _s6_waist(si_md, s6_pdf_text):
    """(waist outcomes the S6 legend's (b) clause states, waist rows the S6 PDF draws, the legend)."""
    # 28 September 2026 (non-vacuity pass): split(marker)[-1] returns the WHOLE document when the marker
    # is absent, so a renamed S6 heading widened both M10 checks to every legend before S7 and neither
    # tripped. The scope is now asserted - one S6 heading, one S7 heading after it, and exactly one
    # (b) and one (c) inside the legend, in order - and a failed scope returns an empty legend and no
    # stated count, so both checks fail closed.
    _m6, _m7 = "**Supplementary Figure S6 |", "**Supplementary Figure S7"
    if si_md.count(_m6) != 1 or si_md.count(_m7) != 1 or si_md.find(_m6) > si_md.find(_m7):
        return None, 0, ""
    _leg = si_md.split(_m6, 1)[1].split(_m7, 1)[0]
    if _leg.count("(**b**)") != 1 or _leg.count("(**c**)") != 1 or _leg.find("(**b**)") > _leg.find("(**c**)"):
        return None, 0, ""
    _b = _leg.split("(**b**)", 1)[1].split("(**c**)", 1)[0]
    _m = re.search(r"covering BMI and (?:(\w+) waist outcomes|waist)\b", _b)
    _stated = None if not _m else (1 if _m.group(1) is None else _WAISTN.get(_m.group(1).lower()))
    _drawn = len([l for l in s6_pdf_text.split("\n") if re.search(r"→\S*Waist \(", l)])
    return _stated, _drawn, _leg


_s6_st, _s6_dr, _S6LEG = _s6_waist(SURF["04_supplementary/SUPPLEMENTARY_INFORMATION.md"], S6)
check("§2 M10 the S6 caption states the KoGES IVW null and the estimator dependence",
      "the KoGES IVW estimate was null" in _S6LEG and "negative but estimator-sensitive" in _S6LEG)
check("§2 M10 the S6b caption's waist-outcome count is the number of waist rows the figure draws",
      _s6_dr >= 1 and _s6_st == _s6_dr, f"caption={_s6_st} drawn={_s6_dr}")
# The letter's dated note on M10 describes the package its Section 1 note names (fixed, not live), and
# "removed" is tested against the package before it: the TWB waist row and "two waist outcomes" were
# there, and are not in the note's package.
_n10 = lint(r"\[28 September 2026: superseded — round 11 removed the Taiwan Biobank comparator, so "
            r"S6b now draws (\w+) waist row \(KoGES\) and its caption says \"([^\"]+)\"")
_n10_ok, _n10_det = False, "note not found (or the Section 1 note that names its package)"
if _n10 and _nt and _prior:
    _pp = lambda pkg, f: os.path.join(pkg, "04_supplementary", f)                  # noqa: E731
    _npdf, _ppdf = pdf_text(_pp(NOTE_PKG, "SupplFig6.pdf")), pdf_text(_pp(os.path.join(
        ROOT, f"submission package {_prior}"), "SupplFig6.pdf"))
    _psi = io.open(_pp(os.path.join(ROOT, f"submission package {_prior}"), "SUPPLEMENTARY_INFORMATION.md"),
                   encoding="utf-8").read()
    _n10_st, _n10_dr, _n10_leg = _s6_waist(
        io.open(_pp(NOTE_PKG, "SUPPLEMENTARY_INFORMATION.md"), encoding="utf-8").read(), _npdf)
    _n10_ok = ({"one": 1}.get(_n10.group(1)) == _n10_dr == _n10_st
               and "KoGES DM→Waist" in _npdf and "TWB" not in _npdf and "TWB-Waist" in _ppdf
               and _n10.group(2) in _n10_leg and "two waist outcomes" in _psi)
    _n10_det = f"note={_n10.groups()} caption={_n10_st} drawn={_n10_dr} prior={_prior}"
check("§2 M10 the dated note's waist row count and caption phrase are the package's", _n10_ok, _n10_det)

# ================================== 4. cascade claim =============================================
retired("replicates in East Asians edge by edge", "§4 Table 1's 'edge by edge' claim is gone")
retired("cascade replicated edge by edge", "§4 the Discussion's 'edge by edge' claim is gone")
# Round 10 superseded the R8 label: "Most" had no denominator (7 of 23 European-significant forward
# edges hold in both East Asian cohorts) and the Conclusions and cover letter already said "Selected".
# The R8 claim - Table 1 carries a CALIBRATED East Asian claim cell - is asserted against its
# successor, and the R8 wording must not come back.
check("§4 Table 1's calibrated claim cell is shipped (R8 label, superseded in R10 by 'Selected')",
      "Selected forward risk-factor\u2192disease directions are concordant in East Asians" in SURF["01_manuscript/TABLES.md"]
      and "Most forward risk-factor\u2192disease directions" not in SURF["01_manuscript/TABLES.md"])
_xc = io.open(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv"), encoding="utf-8").read().strip().split("\n")
stated(r"holds (\d+) rows \(9 exposures", len(_xc) - 1,
       "§7 the zero-overlap file's row count is the one the letter gives")
check("§7 no surface states a denominator the analysis files do not define",
      "of the eight prespecified" not in norm(ALLTXT))

# ================================== 5. figures ===================================================
F1, F4, F3 = SURF["03_main_figures/Figure1.pdf"], SURF["03_main_figures/Figure4.pdf"], SURF["03_main_figures/Figure3.pdf"]
check("§5 Figure 1's verdict legend is intact after the shape change",
      all(k in F1 for k in ("concordant", "indeterminate", "reverse-supported", "reverse-caveated")))
check("§5 Figure 4 names all four cohorts in its legend",
      all(k in F4 for k in ("EUR", "BBJ", "TPMI", "BBJ\u2192TPMI")))
try:
    import fitz
    _d = fitz.open(os.path.join(PKG, "03_main_figures", "Figure3.pdf"))
    _sizes = [round(max(s["size"] for s in l["spans"] if s["text"].strip()), 1)
              for b in _d[0].get_text("dict")["blocks"] for l in b.get("lines", [])
              if [s for s in l["spans"] if s["text"].strip()]]
    _d.close()
    _lo = lint(r"were 5\.2\u20136\.3 pt and are now (\d)\u2013(\d) pt")
    check("§5 Figure 3's smallest annotation is at least the size the letter claims",
          _lo and min(_sizes) >= float(_lo.group(1)), f"min={min(_sizes)} letter={_lo and _lo.groups()}")
except ImportError:
    check("§5 Figure 3 annotation sizes (PyMuPDF unavailable)", False, "install PyMuPDF")

# the supplementary document binds each figure to its legend
_sx = zipfile.ZipFile(os.path.join(PKG, "04_supplementary", "SUPPLEMENTARY_INFORMATION.docx")
                      ).read("word/document.xml").decode("utf-8")
# This check used to count descr attributes matching the boilerplate's OWN prefix, which passed by
# construction on seven identical pointers - it could not have failed. It now requires the values to
# be DISTINCT and each to carry words from its own figure's legend title, so a pointer fails.
_alt_vals = re.findall(r'docPr[^>]*descr="([^"]+)"', _sx)
_keep = len(re.findall(r"<w:keepNext/>", _sx))
_si_md = SURF["04_supplementary/SUPPLEMENTARY_INFORMATION.md"]
_alt_bad = []
for _i, _v in enumerate(_alt_vals, 1):
    _lt = re.search(rf"\*\*Supplementary Figure S{_i} \|\s*([^*]+?)\*\*", _si_md)
    _words = re.findall(r"[A-Za-z]{5,}", _lt.group(1)) if _lt else []
    if not _words or not any(_w.lower() in _v.lower() for _w in _words):
        _alt_bad.append(f"S{_i}: {_v[:60]}")
check("§5 every embedded supplementary figure carries alt text and is bound to its legend",
      len(_alt_vals) == _keep == FACTS["supp_figures"],
      f"alt={len(_alt_vals)} keepNext={_keep} figures={FACTS['supp_figures']}")
check("§5 the alt text describes each figure (distinct, and drawn from its own legend title)",
      len(set(_alt_vals)) == len(_alt_vals) and not _alt_bad, f"{_alt_bad[:3]}")

# ================================== 6. narrative =================================================
retired("mechanism adjudication", "§6 'mechanism adjudication' is gone")
check("§6 'pathway decomposition' replaced it", "pathway decomposition" in SURF["01_manuscript/DISCUSSION.md"])
retired("rather than being explained away", "§6 the 'explained away' clause is gone")
check("§6 the named construct 'falsifiable ledger' is kept, as the letter says",
      "falsifiable ledger" in norm(ALLTXT).lower())
check("§6 the declined 'causal order' phrase is still in the sentence that criticises it",
      re.search(r"overstates the evidence for a staged causal order", norm(ALLTXT)))
_q6 = next((q for q in QUOTES if "Supports research" in q), "")
_rirow = SURF["01_manuscript/RESEARCH_INSIGHTS.md"]
_n6 = lint(r"\((\d+) characters\)")
check("§6 the Research Insights line is the quoted one, at the stated length",
      "Supports research on adiposity-related HF pathways beyond CAD; therapies were not compared." in _rirow
      and _n6 and len("Supports research on adiposity-related HF pathways beyond CAD; therapies were not compared.")
      == int(_n6.group(1)), f"letter={_n6 and _n6.group(1)}")
check("§6 the mediation bullet carries the model qualifier",
      "In the specified model" in _rirow)

# ================================== 7. our own findings ==========================================
check("§7 renal_interaction.csv ships, with all six kidney interaction tests",
      "05_source_data/renal_interaction.csv" in SURF
      and len([r for r in SURF["05_source_data/renal_interaction.csv"].strip().split("\n")[1:] if r.strip()]) == 6)
check("§7 the shipped interaction table carries every comparator, not just Biobank Japan",
      all(c in SURF["05_source_data/fig5_interaction.csv"] for c in ("Biobank Japan", "TPMI (within-cohort)", "zero-overlap")))
check("§7 no backup-named file is in the package",
      not [k for k in SURF if re.search(r"\.bak\b|\.orig\b|~$", os.path.basename(k), re.I)])
check("§7 'REVEAL' is used in the manuscript and classified in the abbreviation builder",
      "REVEAL" in MD and '"REVEAL",' in io.open(os.path.join(SCR, "build_abbreviations.py"), encoding="utf-8").read())
check("§7 the abbreviation list uses the manuscript's dialect",
      "body mass index" in SURF["01_manuscript/ABBREVIATIONS.md"]
      and "body-mass index" not in SURF["01_manuscript/ABBREVIATIONS.md"])

# ================================== 8. process claims ============================================
_suite = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
# A dated verification table states the suite as it stood THEN. Round 10 had rewritten these tables to
# the live size, which made a dated record false; the size is now the suite minus the scripts later
# rounds added.
# 28 September 2026: verify_rebuttal_r11.py is listed ahead of its entry into SUITE, so the dated count
# does not go red the moment round 11's verifier joins the suite. _LATER only filters; a name not in
# SUITE changes nothing.
_LATER = {"verify_rebuttal_r10.py", "verify_rebuttal_r11.py"}
_n_suite = len([s for s in re.findall(r'^\s*\("((?:verify|gate|qa|scan)[^"]*\.py)"', _suite, flags=re.M) if s not in _LATER])
stated(r"verify_all\.py` \((\d+) scripts", _n_suite, "§8 the suite size the letter states is verify_all's")
# derived from the suite, never typed: the letter's green tally must be the suite's own size
check("§8 the letter does not claim a green run it cannot name",
      f"{_n_suite} / {_n_suite} green" in LETN and "verify_rebuttal_r7.py" in _suite,
      f"suite={_n_suite}")
check("§9 this letter does not ship", not any("round-8 final integrity review" in v for v in SURF.values()))

print("\n" + "=" * 96)
print(f"RESULT: {len(OK)} verified, {len(BAD)} FAILED")
for b in BAD:
    print("  x", b)
print("=" * 96)
sys.exit(1 if BAD else 0)
