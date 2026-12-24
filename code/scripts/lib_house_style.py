# -*- coding: utf-8 -*-
"""eBioMedicine house style applied at .docx build time (P3a, 2026-12-23). ONE implementation, imported by the builder and the gates.

    house_style(text, where) -> (text, log)     log = [(where, old, new, class)]

Rules (EBIOM_AUTHOR_RULES_2026-04.md):
  5. "Type decimal points midline (ie, 23·4, not 23.4)"            -> class 'decimal' (U+00B7)
  6. "p values to two significant figures unless p<0·0001"         -> class 'p-value' (see P_RULE below)
Scope: body text, tables and figure legends of the manuscript .docx. NOT applied to the reference list, URLs, DOIs, version
strings, rsIDs, accessions or file names (audit M6). Citations are converted to superscript markers AFTER this transform
(audit M3), by cite_markers(), so a decimal can never be formed across a citation.

P_RULE (audit M5). A p value is never re-rounded from its printed string. Every p value is FOUND and LOGGED with its class:
  'p-2sf'        printed with two significant figures: only the decimal point changes;
  'p-exponent'   printed as m x 10^-n (below 0.0001): kept as printed (the author has not decided to print p<0.0001);
  'p-threshold'  a threshold (0.05, 0.05/132, 5 x 10^-8 ...), not a p value: decimal point only;
  'p-other-sf'   printed with one or three+ significant figures: decimal point only, NOT re-rounded here; listed for
                 re-derivation from its canonical result file (P3a did not do this; see P3A_REPORT).
The digits of a p value are never changed by this module.

Self-test: python -s lib_house_style.py --self-test  (one known instance of each excluded class survives; one of each converted
class is converted; a mutation that removes the URL exclusion must make the self-test fail).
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

import re, sys

MID = "·"
_URLISH = re.compile(r"(https?://|www\.|doi\.org|doi:|zenodo\.|\b10\.\d{4,9}/|\.(?:tsv|gz|bgz|csv|xlsx|txt|md|py|R|pdf|png|zip|json)\b)", re.I)
_VERSION = re.compile(r"^v?\d+\.\d+(?:\.\d+)+$|^v\d+\.\d+$")
SOFTWARE = ("R", "PLINK", "Python", "version", "release", "v", "MR-PRESSO", "TwoSampleMR", "MRPRESSO", "MVMR", "CAUSE", "metafor", "RadialMR")   # round 4: package names as written in SM24
# Round 3 (independent check VERIFY_P3A Major 3): identifiers whose point is not a decimal. The token AFTER one of these words keeps its
# ASCII point: PheCode 585.3 / PheCodes 433.21, the licence "CC BY 4.0", ICD codes after "ICD-10".
IDENT_PREFIX = ("PheCode", "PheCodes", "phecode", "phecodes", "BY", "ICD-9", "ICD-10", "ICD")
_ICD = re.compile(r"^[A-TV-Z]\d{2}\.\d{1,2}$")     # an ICD-10 code written alone, e.g. I50.0
# Round 4 (VERIFY_END m1): model-variant names that Supplementary Table S24 prints as in the result files (r2_0.001), so a reader can
# find them in the deposit; the point in such a name is not a decimal.
_VARIANT_ID = re.compile(r"^r2_\d+\.\d+")
_DEC = re.compile(r"(?<=\d)\.(?=\d)")
_P_RX = re.compile(r"(?:\*?P\*?|\bp)\s*(=|<|>|≤|≥)\s*([0-9]+(?:\.[0-9]+)?(?:\s*[×x]\s*10[⁻\-−]?[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+)?)")
_THRESH = {"0.05", "0.01", "0.001", "0.0001", "5", "1"}


def _sig(s):
    d = s.replace(".", "").lstrip("0")
    return len(d)


_SUPD = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻−", "0123456789--")


def classify_p(token, sentence, op="="):
    t = re.sub(r"\s", "", token)
    m = re.fullmatch(r"([0-9.]+)[×x]10([⁻\-−]?[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+)", t)
    if m:
        e = int(m.group(2).translate(_SUPD))
        val = float(m.group(1)) * 10 ** e
        if val < 1e-4:
            return "p-exponent"                       # below 0.0001: kept as printed (author decision pending)
        return "p-2sf" if _sig(m.group(1)) == 2 else "p-other-sf"
    if op in ("<", "≤", "\u2264", ">") and (t in _THRESH or re.search(r"0\.05\s*/\s*\d+", sentence)):
        return "p-threshold"
    return "p-2sf" if _sig(t) == 2 else "p-other-sf"


def _word_decimal(word):
    """Midline decimal inside one whitespace-delimited word, unless the word is an excluded class."""
    core = word.strip("()[],;:")
    if _URLISH.search(word) or _VERSION.match(core.rstrip(".")) or re.match(r"^rs\d+$", core) or _ICD.match(core.rstrip(".")) or _VARIANT_ID.match(core):
        return word, None
    new = _DEC.sub(MID, word)
    return new, ("decimal" if new != word else None)


def house_style(text, where=""):
    log = []
    # p values: found and logged (digits never changed; the decimal point is changed below with every other decimal)
    for sent in re.split(r"(?<=[.;])\s+", text):
        for m in _P_RX.finditer(sent):
            log.append((where, m.group(2), m.group(2).replace(".", MID), classify_p(m.group(2), sent, m.group(1)), sent[:160]))
    out, prev = [], ""
    for part in re.split(r"(\s+)", text):
        if not part or part.isspace():
            out.append(part); continue
        if prev.strip("()[],;:") in SOFTWARE + IDENT_PREFIX and _DEC.search(part):
            out.append(part); prev = part; continue          # "R 4.4.1", "PLINK 1.9", "Python 3.12": a version string
        new, cls = _word_decimal(part)
        if cls:
            log.append((where, part, new, cls, ""))
        out.append(new); prev = part
    return "".join(out), log


# ---- citations: "[3,4,5]" (lib_vancouver output) -> superscript marker after punctuation, ranges with an en dash (rule 7)
# Round 3 (independent check minor): a closing parenthesis FOLLOWED by punctuation is taken whole, so "(... Levin [15])." puts the number
# after both (").15"), not between them (")15.").
CITE_RX = re.compile(r"\s?\[(\d+(?:,\d+)*)\]((?:\)[.,;:])|[.,;:)]?)")
SUP_OPEN, SUP_CLOSE = "⟦", "⟧"     # ⟦ ⟧ : a superscript run in add_inline; never in a source file (asserted)


def compress(nums):
    ns = sorted(set(int(x) for x in nums))
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(f"{ns[i]}–{ns[j]}" if j - i >= 2 else ",".join(str(x) for x in ns[i:j + 1]))
        i = j + 1
    return ",".join(out)


def cite_markers(text):
    assert SUP_OPEN not in text and SUP_CLOSE not in text
    n = [0]

    def rep(m):
        n[0] += 1
        num = f"{SUP_OPEN}{compress(m.group(1).split(','))}{SUP_CLOSE}"
        # A named citation ("Shah et al. [12]; ..."): the number attaches after "al." (itself punctuation) and a following
        # list separator or clause mark stays after the number; otherwise the number moves after the punctuation (rule 7).
        if text[:m.start()].endswith("et al."):
            return num + m.group(2)
        return f"{m.group(2)}{num}"
    return CITE_RX.sub(rep, text), n[0]


def inverse(docx_text, log):
    """Independent inverse for the md/docx twin gate (audit M4): U+00B7 -> '.'; every changed token must be in the log."""
    return docx_text.replace(MID, ".")


def _self_test():
    cases_keep = {"URL": "see https://doi.org/10.5281/zenodo.22813026 now", "DOI": "doi:10.1101/2020.09.23.20200360",
                  "version": "release v1.2.7 and v4.8", "software": "R 4.4.1 and PLINK 1.9 and Python 3.12",
                  "file": "4080_raw.gwas.imputed_v3.both_sexes.tsv.bgz", "rsID": "rs1421085", "accession": "hum0014",
                  "zenodo": "zenodo.22813026", "PheCode": "PheCode 585.3 and PheCode 433.21", "licence": "CC BY 4.0 for the data",
                  "ICD-10 code": "codes I50.0 and ICD-10 I11.0",
                  "package version": "MRPRESSO 1.0 and MVMR 0.4.8", "variant name": "the r2_0.001 variant and r2_0.001_noUKB"}
    cases_conv = {"decimal": ("odds ratio 1.51 (1.42–1.61)", "odds ratio 1·51 (1·42–1·61)"),
                  "unit": ("mL/min/1.73 m²", "mL/min/1·73 m²"), "fold": ("5.6-fold", "5·6-fold"), "near": ("near-0.5", "near-0·5"),
                  "p": ("*P* = 0.67", "*P* = 0·67")}
    bad = []
    for k, s in cases_keep.items():
        if house_style(s)[0] != s:
            bad.append(("kept", k, house_style(s)[0]))
    for k, (s, want) in cases_conv.items():
        if house_style(s)[0] != want:
            bad.append(("converted", k, house_style(s)[0]))
    t, n = cite_markers("as reported [3,4,5]. Then [7] and [2,9].")
    if t != f"as reported.{SUP_OPEN}3\u20135{SUP_CLOSE} Then{SUP_OPEN}7{SUP_CLOSE} and.{SUP_OPEN}2,9{SUP_CLOSE}" or n != 3:
        bad.append(("cite", t))
    t2, _ = cite_markers("(Shah et al. [12]; Katsoulis et al. [4]; Figure 4a). By Katsoulis et al. [4], CAD")
    if t2 != f"(Shah et al.{SUP_OPEN}12{SUP_CLOSE}; Katsoulis et al.{SUP_OPEN}4{SUP_CLOSE}; Figure 4a). By Katsoulis et al.{SUP_OPEN}4{SUP_CLOSE}, CAD":
        bad.append(("cite-named", t2))
    ps = [c for (_, _, _, c, _) in house_style("intercept *P* = 0.67, P = 3.1 × 10⁻⁵³ and P = 0.001; P < 0.05/132.")[1] if c.startswith("p-")]
    if ps != ["p-2sf", "p-exponent", "p-other-sf", "p-threshold"]:
        bad.append(("p-classes", ps))
    print("lib_house_style self-test:", "PASS" if not bad else f"FAIL {bad}")
    return not bad


if __name__ == "__main__" and "--self-test" in sys.argv:
    sys.exit(0 if _self_test() else 1)
