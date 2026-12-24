# -*- coding: utf-8 -*-
"""Retired-wording keys for every shipped prose surface outside the Results (v4.8 A5.1rf, M4, 2026-10-26).

WHY. The A5.1r review retired wording in the Results (and the Supplementary Results). Moving text leaves its old wording behind in the OTHER
representations: legends, Table 1 cells, supplementary legends and methods, the STROBE rows and the workbook still said what the Results no longer say,
so the documents contradicted themselves. qa_manuscript.py (section 7) now scans every shipped prose surface for each retired phrase.

SCOPE (the scan set is ENUMERATED by name and asserted, never globbed): the markdown surfaces in RET_MD (figures/<name>.md), the graphical-abstract
string file figures/data/ga_strings.csv, and the BUILT workbook (every string cell of every sheet: titles, captions, notes, Contents rows). A file that is
missing, unreadable or empty FAILS the scan ('scan set'); a scan that read nothing can never read as clean. Backups, *_retired_* files, results_variants/,
RESULTS_DRAFT.md and code (*.R, *.py comments) are outside the set by an explicit rule: they are not shipped.

KEYS. Each key is a NARROW regex with the reason it was retired. They are narrow on purpose: generic 'clean', 'distortion', 'upstream', 'cohort-specific',
'not estimable' and 'falsifiable' have legitimate uses in shipped text (the MR-PRESSO distortion TEST, 'clean L-axes', 'falsifiable (staging) ledger' as a component
name, the estimability matrix). The component name 'falsifiable (staging) ledger' and 'complete mediation' are NOT keys (author decision pending / corrective sense).

ACCEPTED_A5_2 is the dated, SHRINK-ONLY allowance for retired wording in the files the A5.2 prose pass rewrites (Abstract, Introduction, Discussion, Conclusions,
cover letter, the Discussion-describing STROBE rows, the graphical-abstract string). It is NOT a tolerance inside any key: each entry is
(file, key id, exact matched phrase, number of occurrences). The multiset of hits of a key in a file must EQUAL its allowance, so a hit beyond the list
fails the key AND an entry that no longer matches its file fails the key: when A5.2 removes a phrase the entry must be deleted in the same change, and the list can
only shrink. Owner: A5.2 (Abstract, Introduction, Discussion, Conclusions, cover letter). Emptied for those files on 2026-10-27 (B14a); the graphical-abstract string stays until the E4 re-render.

2026-10-29 (v4.8 A5.3, B16): (1) six keys for the phrases the author's critical review of A5.2r made A5.3 remove (no key for 'prespecified': it stays, correctly, in the Methods, the Supplement and
the STROBE rows). (2) The 15 figure PDFs are a scan surface of their own: read_pdf_texts() opens each of RET_PDF with the shared reader (~/.claude/lib/pdftext.py, which raises rather than returning
empty), check_pdf_scan_set() asserts all 15 were opened with a plausible text layer and that no figure PDF lies outside the list, and check_retired(..., pdf_texts=...) scans them with the same keys.
ACCEPTED_FIGURE_PDF is the one dated, exact exemption: the MR-PRESSO 'distorted' / 'robust' category key of Figure 3c (figures/fig3.R, line 91; the distortion TEST is not a retired sense). It names the
file, the key and the phrase and must match exactly once, so a second 'distorted' in Figure 3, or the same word in any other figure PDF, still fails the key.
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
import csv

NBSP = " "

# figures/<name>.md surfaces (RESULTS is scanned too: it holds none of the phrases, and the scan keeps it so)
RET_MD = ["RESULTS", "FIGURE_LEGENDS", "SUPPL_FIGURES", "SUPPL_METHODS", "SUPPL_RESULTS", "METHODS", "DISCUSSION", "TABLES",
          "ABSTRACT", "INTRODUCTION", "CONCLUSIONS", "COVER_LETTER", "STROBE_MR_CHECKLIST", "FRONT_MATTER",
          "RESEARCH_INSIGHTS", "RESEARCH_IN_CONTEXT"]                     # 2026-10-27 (v4.8 A5.2, B14a): RESEARCH_INSIGHTS added (V13 scan-set gap; 0 hits at the time)
RET_CSV = ["data/ga_strings.csv"]            # relative to figures/
RET_XLSX = "Supplementary_Tables_mech.xlsx"   # the BUILT workbook (manuscript/); = lib_package.SUPP_TABLES_NAME (asserted by gate_ebiom W-repoint)
RET_XLSX_MIN_SHEETS = 25                      # the shipped workbook has 31 sheets; fewer means the reader is blind
RET_MIN_CHARS = {"md": 300, "csv": 200, "xlsx": 20000, "pdf": 60}
# 2026-10-29 (v4.8 A5.3, B16): the 15 figure PDFs of the package (figures/<name>.pdf), ENUMERATED by name. Read with the shared reader pdftext.pdf_text, which raises on an empty or implausibly large read.
# Calibrated on the A5.3 renders: the shortest text layer is SupplFig8.pdf (129 characters), the longest Figure4.pdf (2,284); the floor 60 refuses a blind reader without refusing the sparsest figure.
RET_PDF = ["Figure1.pdf", "Figure2.pdf", "Figure3.pdf", "Figure4.pdf", "Figure5.pdf", "GraphicalAbstract.pdf"]  # P3a: Figure5 (pathway shares) joined in P2 + ["SupplFig%d.pdf" % i for i in range(1, 11)]
RET_PDF_GLOBS = ("Figure*.pdf", "SupplFig*.pdf", "GraphicalAbstract*.pdf")      # every figure PDF found by these in figures/ must be in RET_PDF (a 16th figure cannot lie outside the sweep)

# (id, regex, flags, why it was retired)
I, C = re.I, 0
KEYS = [
    ("upstream_source", r"upstream source", I, "a graph property read as a unique biological origin (review Table 1 R1)"),
    ("secure_than", r"\b(more|less) secure than\b", I, "the ancestry-mixture scenarios do not guarantee comparative validity (review 2C)"),
    ("clean_egger", r"clean Egger", I, "an intercept test is not a certification (review Table 1 R5)"),
    ("clean_magnitude", r"clean magnitude", I, "review Table 1 R5"),
    ("distorted", r"\bdistorted\b", I, "outlier-correction sense: say 'changed after MR-PRESSO outlier removal' (review Table 1 R4); the distortion TEST ('distortion P') is spared"),
    ("cohort_specific_null", r"null is cohort-specific|(Biobank Japan|BBJ|paradoxical BMI→CAD) null\b", I, "a positive, imprecise estimate called a cohort-specific null (review 3C)"),
    ("falsify_verb", r"\bfalsif(y|ied|ies|ying)\b", I, "reverse associations cannot falsify the forward order (review Table 1 R3); the component name 'falsifiable ledger' is spared"),
    ("well_behaved", r"well[- ]behaved", I, "say 'consistent across estimators' (review Table 1 R4)"),
    ("share_not_estimable", r"(share|proportion) (is )?not estimable", I, "an imprecise first path does not make the proportion non-estimable (review 3B)"),
    ("two_fifths", r"two[- ]fifths", I, "the cross-population magnitude comparison stays descriptive (review Table 1 R6)"),
    ("genetically_adjusted", r"genetically adjusted", I, "say 'BMI-adjusted WHR' (review 4C)"),
    ("not_demonstrable", r"\b(neither|not) a demonstrable", I, "report the estimator-sensitive pattern, not an exclusion of hospital selection (review 4C)"),
    ("differ_little", r"\bdiffers? little\b", I, "leans toward equal totals (V11 minor)"),
    ("routing_through_cad", r"routing through CAD", I, "steers the T2D null toward CAD mediation (review 2B; V12 M1)"),
    ("cad_independent", r"CAD[- ]independent", I, "retired in A5.1: 'after accounting for CAD and T2D liability' / 'not attributed to CAD in this model'"),
    ("balanced_pleiotropy", r"(pleiotropy (is|was) balanced|balanced pleiotropy)", I, "say 'no directional pleiotropy was detected by the Egger-intercept test' (review 4C)"),
    ("kidney_damage", r"kidney[- ]damage", I, "the binary CKD endpoint is eGFR below 60 in the source (review 4C)"),
    ("approx_50pct", r"~\s?50\s?%", C, "'roughly halved' (V12 3)"),
    ("true_null", r"rather than a true null", I, "an unprovable contrast (SR10: 'consistent with lower power')"),
    ("scaling_power", r"(scal(e|ing) and power|power or scaling difference)", I, "a poorly fitting average scaling model does not establish scaling or power over effect modification (review 4C)"),
    ("adiposity_reaches", r"adiposity reach(es|ed)", I, "use 'BMI' for measured BMI estimates (review Table 1 R7)"),
    ("against_any_ea", r"against any East Asian estimate", I, "reconcile with the lower J-Kidney/ToMMo estimate, or name the subset (review 4A)"),
    ("hypertension_contrast", r"hypertension (contrast|liability)", I, "the sentence switched the exposure being contrasted (review 4A)"),
    # 2026-10-27 (v4.8 A5.2, B14a): five keys from the V13 residue ('item 0'); each is narrow on purpose and matches 0 in the A5.2 texts. 'distorted' above is now
    # case-insensitive (the word boundary already spares 'distortion').
    ("compatible_substantial", r"compatible with (a )?substantial", I, "the T2D framing retired from Table 1 ('compatible with a substantial ... CAD/coronary-mediated ...'): the bounded T2D null is not a CAD-mediation claim (V13 major; A5.2 item 0)"),
    ("hospital_selection_not_required", r"hospital selection is not required", I, "contradicts Supplementary Results 9 and the S6 note: the estimator-sensitive T2D-to-BMI pattern does not exclude hospital selection (V13; A5.2)"),
    ("contrast_for_hypertension", r"contrast for hypertension", I, "the sentence switched the exposure being contrasted (review 4A; V13 carry-list gap; A5.2)"),
    ("headline_edges_results", r"headline edges in the Results", I, "pointed the reader at a 'headline edges' set the Results no longer names (V13 carry-list gap; A5.2)"),
    ("roughly_50pct", r"roughly 50\s?%", I, "'roughly halved' (V12 3); the STROBE row 13d spelling of the retired '~50%' (V13; A5.2)"),
    # 2026-10-28 (v4.8 A5.2r): fifteen keys from the author review of A5.2 (prose decisions applied); each is narrow on purpose and matches 0 in the A5.2r texts and at least once in the pre-A5.2r originals (proved by a working script (not deposited)).
    ("outcome_read", r"outcome associations?( for this model)? (were|was) read", I, "the East Asian model's univariable estimates were known when it was specified; say 'before its conditional estimates were computed' (V14 major) (author review of A5.2, 2026-10-28; A5.2r)"),
    ("koges_any_estimate", r"before any KoGES estimate", I, "KoGES-instrumented MR estimates existed from July 2026; say 'before any KoGES BMI-heart-failure estimate' (author review of A5.2, 2026-10-28; A5.2r)"),
    ("carry_little", r"\bcarr(y|ies) little\b", I, "the Sharma-Levin joint estimate reaches 24.4% (author review of A5.2, 2026-10-28; A5.2r)"),
    ("fits_null_t2d", r"fits the null T2D", I, "a joint mediated proportion is not one conditional coefficient (author review of A5.2, 2026-10-28; A5.2r)"),
    ("coronary_leg", r"coronary leg", I, "say 'CAD-HF association' (author review of A5.2, 2026-10-28; A5.2r)"),
    ("coronary_part_directly", r"coronary part directly", I, "say 'estimated coronary contribution' (author review of A5.2, 2026-10-28; A5.2r)"),
    ("new_interval", r"new interval", I, "the interval is evidence, not the novelty headline (author review of A5.2, 2026-10-28; A5.2r)"),
    ("any_mr_test", r"applies to any MR test", I, "limited to similarly assembled evidence maps (author review of A5.2, 2026-10-28; A5.2r)"),
    ("not_bounded", r"ha(ve|s) not (been )?bounded", I, "absence claim replaced by the scientific question (author review of A5.2, 2026-10-28; A5.2r)"),
    ("three_times_cases", r"three times as many cases", I, "case count is context, not the contribution (author review of A5.2, 2026-10-28; A5.2r)"),
    ("adds_interval", r"adds is (that|an) interval", I, "interval-led novelty claim retired (author review of A5.2, 2026-10-28; A5.2r)"),
    ("clinical_validation", r"without experimental or clinical validation", I, "self-negating blanket limitation retired (author review of A5.2, 2026-10-28; A5.2r)"),
    ("carries_rest", r"carr(y|ies) the rest", I, "the candidate routes are not an exhaustive partition (author review of A5.2, 2026-10-28; A5.2r)"),
    ("it_was_stable", r"\bIt was stable\b", I, "stability is attached to the minority contribution, not the interval (author review of A5.2, 2026-10-28; A5.2r)"),
    ("east_asian_lacking", r"East Asian populations (is|are) lacking|East Asian evidence is lacking", I, "absence claim retired (author review of A5.2, 2026-10-28; A5.2r)"),
    # 2026-10-29 (v4.8 A5.3, B16): six keys for the phrases A5.3 removed (author critical review of A5.2r, 2026-10-28). Each is narrow on purpose, spaces are \s+ so a hard-wrapped re-insertion is caught too, and each
    # matches 0 in the A5.3 scan set and at least once in the pre-A5.3 sources (proved by a working script (not deposited) and repeated by ladder group AA). No key for 'prespecified'.
    ("univariable_found", r"that\s+we\s+found\s+(there\s+)?were\s+univariable", I, "the Introduction's search claim ('that we found there were univariable') is replaced by what the cited East Asian studies reported (author critical review of A5.2r, 2026-10-28; A5.3)"),
    ("cad_adjusted_not_found", r"no\s+CAD-adjusted\s+BMI.HF\s+MR\s+was\s+found", I, "the Research Insights absence claim from a literature search; say what earlier MR reported (author critical review of A5.2r, 2026-10-28; A5.3)"),
    ("evidence_european_only", r"conditional\s+genetic\s+evidence\s+has\s+come\s+from\s+European\s+data", I, "the cover-letter absence framing of the East Asian gap (author critical review of A5.2r, 2026-10-28; A5.3)"),
    ("one_exception_ea", r"with\s+one\s+exception:\s+the\s+East\s+Asian", I, "the Methods sentence calling the East Asian model the one exception to the decomposition design (author critical review of A5.2r, 2026-10-28; A5.3)"),
    ("equal_mediated_proportions", r"do\s+not\s+establish\s+equal\s+mediated\s+proportions", I, "the Discussion sentence about equal mediated proportions across populations (author critical review of A5.2r, 2026-10-28; A5.3)"),
    ("earlier_ea_mr_studies", r"Earlier\s+East\s+Asian\s+MR\s+studies", I, "the Introduction opening of the East Asian paragraph, replaced by the neutral 'Earlier MR analyses in East Asian data' (author critical review of A5.2r, 2026-10-28; A5.3)"),
]
KEY_IDS = [k[0] for k in KEYS]
_KEY_RE = {k[0]: re.compile(k[1], k[2]) for k in KEYS}

# 2026-10-26 (v4.8 A5.1rf, M4; owner A5.2; SHRINK-ONLY). (file, key id, exact phrase, occurrences). Counted from the shipped tree on the date above by this
# module's own scan; every entry is in a file that A5.2 rewrites. Delete an entry in the change that removes its phrase; never add one.
ACCEPTED_A5_2 = [
    # 2026-10-27 (v4.8 A5.2, B14a, B14b): EMPTY. B14a deleted the 19 entries for the rewritten prose files (each matched 0 once the A5.2 texts were installed); B14b deleted the last two
    # (data/ga_strings.csv 'share is not estimable' / 'share not estimable') in the change that re-ran prep_graphical_abstract.py (b6 is now 'CAD-mediated proportion unresolved'; 0 matches).
    # A retired phrase re-inserted in any scanned file now fails at once. SHRINK-ONLY: never add an entry.
]

# 2026-10-29 (v4.8 A5.3, B16; dated, exact, SHRINK-ONLY). (file, key id, exact phrase, occurrences) in the FIGURE PDFs only (applied only when check_retired is given pdf_texts). Figure 3c is the MR-PRESSO panel;
# its colour key reads 'distorted' / 'robust' (figures/fig3.R line 91: pr$distort <- ifelse(distortion P < 0.05, "distorted", "robust")): the documented category of the MR-PRESSO distortion TEST, not the retired
# outlier-correction sense (key 'distorted', review Table 1 R4). The entry fixes the file and the count: a second 'distorted' in Figure 3, or the word in any other figure PDF, fails the key; so does an entry that no longer matches.
ACCEPTED_FIGURE_PDF = [
    ("Figure3.pdf", "distorted", "distorted", 1),
]


def shipped_md(t):
    """HTML comments and whole-line underscore notes removed, as build_submission_v1.clean_md does (NBSP read as a space)."""
    t = t.replace(NBSP, " ")
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    return "\n".join(ln for ln in t.split("\n") if not re.match(r"^_.+_$", ln.rstrip()))


def read_scan_set(fig_dir, xlsx_path):
    """{name: text} for every file of the scan set. Raises nothing: a file that cannot be read is simply ABSENT from the result, and check_scan_set names it."""
    out = {}
    for n in RET_MD:
        p = os.path.join(fig_dir, n + ".md")
        try:
            with open(p, encoding="utf-8") as fh:
                out[n + ".md"] = shipped_md(fh.read())
        except OSError:
            pass
    for rel in RET_CSV:
        p = os.path.join(fig_dir, *rel.split("/"))
        try:
            with open(p, encoding="utf-8", newline="") as fh:
                out[rel] = "\n".join(" | ".join(r) for r in csv.reader(fh)).replace(NBSP, " ")
        except OSError:
            pass
    try:
        import openpyxl
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        parts = []
        for ws in wb.worksheets:
            parts.append(ws.title)
            for row in ws.iter_rows(values_only=True):
                parts += [" ".join(v.split()) for v in row if isinstance(v, str)]
        out[RET_XLSX] = "\n".join(parts).replace(NBSP, " ")
        out["__sheets__"] = str(len(wb.worksheets))
        wb.close()
    except Exception:                                         # a missing or corrupt workbook is ABSENT; check_scan_set names it
        pass
    return out


def read_pdf_texts(fig_dir, reader=None):
    """(texts, errors) for the 15 figure PDFs of RET_PDF: {name: text layer, no-break spaces read as spaces} and {name: reason} for a file that could not be read. The default reader is the shared
    pdftext.pdf_text (PyMuPDF, with its own loud fallback), which RAISES on an empty or implausibly large read; a failure is never turned into '' here: the file is ABSENT from `texts` and named in `errors`,
    and check_pdf_scan_set fails on it. `reader` is injectable so a rung can feed a modified text layer through the same scan."""
    texts, errors = {}, {}
    try:
        if reader is None:
            from pdftext import pdf_text as reader
    except Exception as e:                                    # noqa: BLE001 - the whole sweep is blind; every file is reported
        return texts, {n: "pdftext unavailable: %s" % e for n in RET_PDF}
    for n in RET_PDF:
        try:
            texts[n] = reader(os.path.join(fig_dir, n)).replace(NBSP, " ")
        except Exception as e:                                # noqa: BLE001 - reported by check_pdf_scan_set, never read as clean
            errors[n] = "%s: %s" % (type(e).__name__, str(e)[:100])
    return texts, errors


def check_pdf_scan_set(texts, errors=None, fig_dir=None):
    """Failure strings for the figure-PDF sweep: all len(RET_PDF) files opened (the count is asserted), each with at least RET_MIN_CHARS['pdf'] characters, and, when fig_dir is given, no figure PDF in
    that folder (RET_PDF_GLOBS) outside the list."""
    import glob
    errors = errors or {}
    fails = []
    for n in RET_PDF:
        if n not in texts:
            fails.append("retired-phrase scan set (figure PDFs): %s was not opened (%s)" % (n, errors.get(n, "missing")))
        elif len(texts[n].strip()) < RET_MIN_CHARS["pdf"]:
            fails.append("retired-phrase scan set (figure PDFs): %s read %d characters (floor %d): the reader is blind" % (n, len(texts[n].strip()), RET_MIN_CHARS["pdf"]))
    opened = [n for n in RET_PDF if n in texts]
    if len(RET_PDF) != 15 or (not fails and len(opened) != 15):
        fails.append("retired-phrase scan set (figure PDFs): %d of %d figure PDFs opened (expected 15)" % (len(opened), len(RET_PDF)))
    if fig_dir is not None:
        found = sorted({os.path.basename(p) for g in RET_PDF_GLOBS for p in glob.glob(os.path.join(fig_dir, g))})
        outside = [n for n in found if n not in RET_PDF]
        if outside:
            fails.append("retired-phrase scan set (figure PDFs): %s lie outside the enumerated list" % outside[:3])
    return fails


def expected_names():
    return [n + ".md" for n in RET_MD] + list(RET_CSV) + [RET_XLSX]


def check_scan_set(texts):
    """Failure strings: every file of the set must be present, with a plausible non-empty text (the workbook with at least RET_XLSX_MIN_SHEETS sheets)."""
    fails = []
    for n in expected_names():
        kind = "xlsx" if n == RET_XLSX else ("csv" if n.endswith(".csv") else "md")
        if n not in texts:
            fails.append(f"retired-phrase scan set: {n} was not opened (missing or unreadable)")
        elif len(texts[n].strip()) < RET_MIN_CHARS[kind]:
            fails.append(f"retired-phrase scan set: {n} read {len(texts[n].strip())} characters (floor {RET_MIN_CHARS[kind]}): the reader is blind")
    if RET_XLSX in texts and int(texts.get("__sheets__", 0)) < RET_XLSX_MIN_SHEETS:
        fails.append(f"retired-phrase scan set: the workbook has {texts.get('__sheets__')} sheets (floor {RET_XLSX_MIN_SHEETS}): the reader is blind")
    return fails


def scan(texts):
    """{(file, key id, phrase): count} over every file of `texts`."""
    hits = {}
    for n, t in texts.items():
        if n == "__sheets__":
            continue
        for kid in KEY_IDS:
            for m in _KEY_RE[kid].finditer(t):
                k = (n, kid, m.group(0))
                hits[k] = hits.get(k, 0) + 1
    return hits


def check_retired(texts, allowance=None, pdf_texts=None, pdf_errors=None, fig_dir=None):
    """[(key id or 'scan set', ok, message)]. The multiset of hits of a key per file must EQUAL the A5.2 allowance for that (file, key): a hit beyond it fails
    the key, and an allowance entry that no longer matches its file fails the key (shrink-only).
    2026-10-29 (A5.3, B16): with pdf_texts (from read_pdf_texts) the 15 figure PDFs are scanned with the same keys, ACCEPTED_FIGURE_PDF is added to the allowance, and a 'scan set (figure PDFs)' row is
    returned; without it the result is exactly what it was before (the md/csv/xlsx scan set only)."""
    allowance = ACCEPTED_A5_2 if allowance is None else allowance
    res = []
    sf = check_scan_set(texts)
    res.append(("scan set", not sf, "retired-phrase scan set: all %d files opened and non-empty%s" % (len(expected_names()), (" -- " + "; ".join(sf[:3])) if sf else "")))
    hits = scan(texts)
    if pdf_texts is not None:
        pf = check_pdf_scan_set(pdf_texts, pdf_errors, fig_dir)
        res.append(("scan set (figure PDFs)", not pf, "retired-phrase scan set (figure PDFs): all %d figure PDFs opened by the shared reader (pdftext) and non-empty%s" % (len(RET_PDF), (" -- " + "; ".join(pf[:3])) if pf else "")))
        hits.update(scan(pdf_texts))
        allowance = list(allowance) + ACCEPTED_FIGURE_PDF
    allowed = {}
    for f, kid, ph, n in allowance:
        allowed[(f, kid, ph)] = allowed.get((f, kid, ph), 0) + n
    for kid, _rx, _fl, why in KEYS:
        found = {(f, ph): n for (f, k, ph), n in hits.items() if k == kid}
        bad = []
        for (f, ph), n in sorted(found.items()):
            a = allowed.get((f, kid, ph), 0)
            if n > a:
                bad.append(f"{f}: {ph!r} x{n}" + (f" (A5.2 allowance {a})" if a else ""))
        stale = []
        for (f, k, ph), a in sorted(allowed.items()):
            if k == kid and found.get((f, ph), 0) < a:
                stale.append(f"({f}, {kid}, {ph!r}, {a}) matches {found.get((f, ph), 0)}")
        msg = f"retired-phrase key '{kid}' absent from the scanned surfaces ({why})"
        if bad:
            msg += " -- FOUND " + "; ".join(bad[:4])
        if stale:
            msg += " -- STALE A5.2 allowance " + "; ".join(stale[:3]) + " (delete the entry)"
        res.append((kid, not bad and not stale, msg))
    unknown = sorted({k for (_f, k, _p, _n) in allowance} - set(KEY_IDS))
    if unknown:
        res.append(("allowance", False, f"retired-phrase allowance names unknown key(s) {unknown}"))
    return res
