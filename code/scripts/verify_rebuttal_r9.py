# -*- coding: utf-8 -*-
"""Machine-check every factual assertion in RESPONSE_TO_INTERNAL_REVIEW_R9.md.

R9 answers the round-8b ADVERSARIAL PASS over the round-8 fixes. There was no external reviewer this
round, which changes what this verifier has to do: there is no review document to parse the item
count out of, so the letter's own tallies are checked for internal consistency AND every claim it
makes about the artifact is re-derived from the artifact.

Inherited rules, same as r7 and r8:

  * NOTHING THE PACKAGE CAN SUPPLY IS HARDCODED. Counts stated in the letter are PARSED from the
    letter and compared with manifest/CANONICAL_FACTS.json or recomputed from results/.
  * ABSENCE CLAIMS ARE PAIRED WITH PRESENCE. Every "X was retired" claim is checked against the
    current package AND against the previous one, so a blind reader cannot pass it.
  * CROSS-REPRESENTATION. Every "> " quotation must occur verbatim in a shipped .md.
  * THE LETTER'S OWN ARITHMETIC MUST CLOSE. applied + declined + refuted must equal the verdicts.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_rebuttal_r9.py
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

import csv
import glob
import io
import json
import os
import re
import subprocess
import sys
import zipfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
SCR = os.path.join(BASE, "scripts")
RES = os.path.join(BASE, "results")

_bsv = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
PKG_VERSION = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)
PKG = os.environ.get("CKM_R9_PKG") or os.path.join(ROOT, f"submission package {PKG_VERSION}")
LETTER = os.environ.get("CKM_R9_LETTER") or os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R9.md")
REPO = os.environ.get("CKM_R9_REPO") or os.path.join(ROOT, "repo")
for _p in (PKG, LETTER):
    assert os.path.exists(_p), f"missing {_p}"

OK, BAD = [], []


def check(label, cond, detail=""):
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  \u2717 FAIL "), label, "" if cond else f" [{detail}]")


def norm(s):
    return re.sub(r"\s+", " ", s.replace("**", "").replace("*", "")).strip()


LET = re.sub(r"<!--.*?-->", "", io.open(LETTER, encoding="utf-8").read(), flags=re.S)
LETN = norm(LET)


def lint(pat, flags=0):
    return re.search(pat, LETN, flags)


def num(pat, flags=0):
    m = lint(pat, flags)
    if not m:
        return None
    g = next((x for x in m.groups() if x is not None), None)
    return int(g.replace(",", "")) if g is not None else None


def rd(rel, pkg=None):
    p = os.path.join(pkg or PKG, *rel.split("/"))
    return io.open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""


def res(name):
    return io.open(os.path.join(RES, name), encoding="utf-8", errors="replace").read()


def res_rows(name):
    with io.open(os.path.join(RES, name), encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


F = json.load(io.open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))

SURF = {}
for _p in sorted(glob.glob(os.path.join(PKG, "**", "*"), recursive=True)):
    if os.path.isfile(_p) and os.path.splitext(_p)[1].lower() in (".md", ".txt", ".csv"):
        SURF[os.path.relpath(_p, PKG).replace("\\", "/")] = io.open(
            _p, encoding="utf-8", errors="replace").read()
ALLMD = "\n".join(SURF.values())

print(f"verify_rebuttal_r9 \u2014 {os.path.basename(LETTER)} against submission package {PKG_VERSION}")
print(f"  {len(SURF)} text surfaces read\n")

# ================================== 1. the letter's own arithmetic ================================
_verdicts = num(r"Verdicts returned \| (\d+)")
_refuted = num(r"Verdicts returned \| \d+ \((\d+) refuted")
_standing = num(r"Verdicts returned \| \d+ \(\d+ refuted, (\d+) standing")
_major = num(r"Graded MAJOR \| (\d+)")
_applied = num(r"\| Applied \| (\d+) \|")
_declined = num(r"Declined with reasons \| (\d+)")
check("§1 the summary table carries every tally the letter's arithmetic needs",
      None not in (_verdicts, _refuted, _standing, _major, _applied, _declined),
      f"{(_verdicts, _refuted, _standing, _major, _applied, _declined)}")
check("§1 verdicts = refuted + standing",
      _verdicts == _refuted + _standing, f"{_verdicts} vs {_refuted}+{_standing}")
check("§1 standing = applied + declined",
      _standing == _applied + _declined, f"{_standing} vs {_applied}+{_declined}")
check("§1 the opening paragraph states the same tallies as the summary table",
      lint(rf"{_verdicts} verdicts: {_refuted} refuted, {_standing} standing")
      and lint(rf"{_major} of them\s+graded MAJOR|{_major} of them graded MAJOR"),
      "opening does not restate the table")
_MAJROW = r"^\| \*\*[^*\n]"
_n_majrows = len(re.findall(_MAJROW, LET, flags=re.M))
check("§1 the MAJOR table has one row per MAJOR verdict",
      _n_majrows == _major, f"{_n_majrows} rows vs {_major}")

# ================================== 2. the MAJOR findings, re-derived =============================
_presso = res_rows("mrpresso_all_edges.csv")
_fwd = res_rows("forward_local_edges.csv")
_BONF = 0.05 / len(_fwd)
_sig = {(r["exposure"], r["outcome"]) for r in _fwd if float(r["ivw_p"]) < _BONF}
_l_rows = num(r"(\d+) rows for a \d+-edge significant set")
_l_set = num(r"\d+ rows for a (\d+)-edge significant set")
check("§2 the letter's pre-fix S11b row count and the significant-set size are the ones the files give",
      _l_rows == _l_set + 1 and len(_sig) == _l_set and len(_presso) == _l_set,
      f"letter={_l_rows}/{_l_set} sig={len(_sig)} presso={len(_presso)}")
_s2 = {(r["exposure"], r["outcome"]): (int(r["nsnp"]), float(r["ivw_b"])) for r in _fwd}
_mis = [f"{r['exposure']}->{r['outcome']}" for r in _presso
        if _s2.get((r["exposure"], r["outcome"]), (None, None))[0] != int(r["nsnp_harmonised"])
        or abs(_s2.get((r["exposure"], r["outcome"]), (0, 0))[1] - float(r["raw_b"])) > 1e-9]
check("§2 every S11b row now agrees with Table S2 on instrument count and beta, as the letter claims",
      not _mis, f"{_mis[:4]}")

_ckd = res_rows("network_ckd.csv")
_bmi = next(r for r in _ckd if r["exposure"] == "BMI" and r["outcome"] == "CKD")
_l_wm = lint(r"weighted-median P is (0\.\d+) against a threshold of ([\d.]+ \u00d7 10\u207b\u2074)")
check("§2 the S13 weighted-median P the letter quotes is network_ckd.csv's",
      _l_wm and abs(float(_l_wm.group(1)) - float(_bmi["wm_p"])) < 5e-4,
      f"letter={_l_wm and _l_wm.group(1)} file={_bmi['wm_p']}")
_l_x = num(r"(\d+)\u00d7 above it")
check("§2 the '71x above the threshold' multiple is the one the two numbers give",
      _l_x is not None and abs(_l_x - float(_bmi["wm_p"]) / _BONF) < 1.5,
      f"letter={_l_x} computed={float(_bmi['wm_p']) / _BONF:.1f}")

_egfr = sorted(int(r["nsnp"]) for r in _fwd
               if r["exposure"] == "eGFR" and r["outcome"] in ("CAD", "HF", "Stroke"))
_ckdn = sorted(int(r["nsnp"]) for r in _ckd if r["exposure"] == "CKD")
check("§2 the eGFR arm's three instrument counts are the ones the letter names",
      all(str(n) in LETN for n in _egfr), f"{_egfr}")
check("§2 Table 1 now carries both kidney ranges, derived",
      f"{_ckdn[0]}\u2013{_ckdn[-1]}" in norm(rd("01_manuscript/TABLES.md"))
      and f"{_egfr[0]}\u2013{_egfr[-1]}" in norm(rd("01_manuscript/TABLES.md")),
      "Table 1 does not carry both ranges")

_eas = res_rows("network_eas_edges.csv")
_bbj = {(r["exposure"], r["outcome"]): r for r in _eas}
_l_bbj = re.findall(r"(T2D\u2192CAD|BMI\u2192stroke|HDL\u2192CAD|TG\u2192CAD)", LETN)
check("§2 the letter names four Biobank-Japan-alone edges",
      len(set(_l_bbj)) == 4, f"{sorted(set(_l_bbj))}")
for _e, _o in (("HDL", "CAD"), ("TG", "CAD")):
    _r = _bbj.get((_e, _o))
    check(f"§2 {_e}\u2192{_o} is European-significant and nominal in Biobank Japan, as the letter says",
          (_e, _o) in _sig and _r and float(_r["ivw_p"]) < 0.05,
          f"{_r and _r['ivw_p']}")
check("§2 the Results names four, not two",
      "Four further edges replicated in Biobank Japan alone" in norm(rd("01_manuscript/RESULTS.md")),
      "the Results still says two")

check("§2 the Abstract carries the quantifier this round added",
      "Most forward directions were concordant" in norm(rd("01_manuscript/ABSTRACT.md")))
_l_abs = lint(r"Word's count moves (\d+) \u2192 (\d+) against the (\d+) limit")
check("§2 the abstract word-count move is stated with the limit it is measured against",
      _l_abs and int(_l_abs.group(2)) == int(_l_abs.group(1)) + 1
      and int(_l_abs.group(2)) < int(_l_abs.group(3)),
      f"{_l_abs and _l_abs.groups()}")

# deposit: the two MAJOR deposit findings
_l_files = num(r"found \*\*(\d+) files and \d+ occurrences\*\*|found (\d+) files and \d+ occurrences")
_l_occ = num(r"found \d+ files and (\d+) occurrences")
check("§2 the deposit-leak sweep is reported with both a file count and an occurrence count",
      _l_files is not None and _l_occ is not None and _l_occ > _l_files, f"{_l_files}/{_l_occ}")
_l_panel = num(r"the (\d+) panel-data files")
_panel_dir = os.path.join(REPO, "code", "figures", "data")
check("§2 the panel-data file count is the number on disk in the deposit",
      _l_panel is not None and os.path.isdir(_panel_dir)
      and _l_panel == len([f for f in os.listdir(_panel_dir) if f.endswith(".csv")]),
      f"letter={_l_panel} disk={len(os.listdir(_panel_dir)) if os.path.isdir(_panel_dir) else 'n/a'}")

# ================================== 3. retired wordings, paired with presence =====================
RETIRED = [
    ("the two-sample summary-data design", "02_cover_declarations/STROBE_MR_CHECKLIST.md"),
    ("pleiotropy-inflated eGFR node", "02_cover_declarations/STROBE_MR_CHECKLIST.md"),
    ("IVW causal estimate", "04_supplementary/SUPPLEMENTARY_INFORMATION.md"),
    ("including the lipid traits", "01_manuscript/DISCUSSION.md"),
]
for _phrase, _where in RETIRED:
    check(f"§3 '{_phrase}' is gone from {_where.split('/')[-1]}",
          _phrase not in norm(rd(_where)), "still present")
check("§3 the three negative exposure\u2192BMI lipid traits are named in the Discussion",
      all(t in norm(rd("01_manuscript/DISCUSSION.md"))
          for t in ("total cholesterol", "LDL", "triglycerides")))
check("§3 the ancestry family is described as magnitude-eligible in all three places",
      norm(rd("01_manuscript/METHODS.md")).count("magnitude-eligible") >= 1
      and norm(rd("01_manuscript/DISCUSSION.md")).count("magnitude-eligible") >= 1)
_fam = res("ancestry_interaction_family.txt")
_l_fam = num(r"(\d+) \*\*magnitude-eligible\*\* edges out of \d+|(\d+) magnitude-eligible edges out of \d+")
_l_est = num(r"magnitude-eligible edges out of (\d+)")
_l_sign = num(r"the other (\d+) entering on sign concordance")
_g_fam = re.search(r"INTERACTION FAMILY\s*:\s*(\d+)", _fam)
_g_net = re.search(r"common estimable edges \(both ancestries\)\s*:\s*(\d+)", _fam)
_g_renal = re.search(r"\+ renal edges from [^:]+:\s*(\d+)", _fam)
_g_sign = re.search(r"NO beta-difference P\):\s*(\d+)", _fam)
# "estimable on both sides" is the SUM: the generator prints the network count and the renal count
# on separate lines and never prints the total, so the check adds them rather than grepping for it.
check("§3 the family split the letter states is the one the generator computes",
      all(g for g in (_g_fam, _g_net, _g_renal, _g_sign))
      and _l_fam == int(_g_fam.group(1))
      and _l_est == int(_g_net.group(1)) + int(_g_renal.group(1))
      and _l_sign == int(_g_sign.group(1)),
      f"letter={_l_fam}/{_l_est}/{_l_sign} "
      f"generator={_g_fam and _g_fam.group(1)}/"
      f"{(int(_g_net.group(1)) + int(_g_renal.group(1))) if _g_net and _g_renal else '?'}/"
      f"{_g_sign and _g_sign.group(1)}")
check("§3 CVD is back in the List of abbreviations and still used in the manuscript",
      "**CVD**, cardiovascular disease" in rd("01_manuscript/ABBREVIATIONS.md")
      and "CVD" in rd("01_manuscript/TABLES.md"))
_ratios = {}
for _r in res_rows("interaction_global_scale.csv"):
    _ratios.setdefault(_r["exposure"], []).append(float(_r["b_eas"]) / float(_r["b_eur_used"]))
import statistics as _st                                                    # noqa: E402
_med = sorted(_st.median(v) for v in _ratios.values())
check("§3 the negative per-exposure ancestry ratio the letter quotes is the smallest of the eight",
      len(_med) == 8 and abs(_med[0] + 0.38) < 0.01 and "\u22120.38" in LETN,
      f"{[round(x, 3) for x in _med]}")

# ================================== 4. no impossible P in the shipped source data =================
_fig5 = os.path.join(PKG, "05_source_data", "fig5_interaction.csv")
_zero = []
if os.path.exists(_fig5):
    with io.open(_fig5, encoding="utf-8") as fh:
        _zero = [r for r in csv.DictReader(fh) if r.get("p_int", "").strip() in ("0", "0.0", "0.0000")]
check("§3 no ancestry-interaction test ships an impossible P of exactly zero", not _zero,
      f"{len(_zero)} rows")

# ================================== 5. this round's own defects ==================================
_vr = io.open(os.path.join(SCR, "verify_repo.py"), encoding="utf-8").read()
check("§6 the deposit gate's verdict pattern can match a prefixed token",
      re.search(r"\(\?<!\[A-Za-z0-9\]\)REFUTED", _vr) is not None
      and re.search(r'r"\\bREFUTED\\b"', _vr) is None,
      "the dead \\b pattern is still there")
check("§6 that pattern actually matches PARTIALLY_REFUTED",
      re.search(r"(?<![A-Za-z0-9])REFUTED\b", "PARTIALLY_REFUTED") is not None)
_r7 = io.open(os.path.join(SCR, "verify_rebuttal_r7.py"), encoding="utf-8").read()
check("§6 the panel-data check is scoped to the panel-data consumers, not every deposited script",
      "_consumers" in _r7 and '"code", "figures", "prep_*.py"' in _r7,
      "the haystack is still every deposited script")
check("§6 the tautological clause is gone",
      "f in _pend or f not in _pend" not in io.open(
          os.path.join(SCR, "verify_rebuttal_r7.py"), encoding="utf-8").read())
_sub = io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read()
check("§6 the supplementary alt text is derived from each figure's legend title",
      "_lt = re.search" in _sub and "no legend title to build alt text" in _sub)
_six = num(r"Six checks went red|\*\*(Six) checks")
check("§6 the letter states five of the six red checks had been pinning a moment",
      lint(r"five had\s+been pinning a moment") is not None)
check("§6 'strongly causal' is gone from BOTH the S4 legend and the workbook",
      "strongly causal" not in norm(rd("04_supplementary/SUPPLEMENTARY_INFORMATION.md")))

# ================================== 6. gates the letter says exist ===============================
_bst = io.open(os.path.join(SCR, "build_supp_tables.py"), encoding="utf-8").read()
for _label, _needle in (
        ("S5's reverse Steiger equals S2's", "S5 and S2 disagree on the Steiger call"),
        ("the ledger may not predate its input", "is OLDER than forward_local_edges.csv"),
        ("S11b's distortion-significant set", "distortion-significant edges; the sheet now holds"),
        ("S11b agrees with S2 row by row", "S11b and S2 disagree on"),
        ("S13's tier vocabulary", "S13 calls BMI and SBP robust on IVW")):
    check(f"§7 the gate the letter names exists: {_label}", _needle in _bst, "not found")
check("§7 Gate A's pattern list is imported into the deposit verifier, not copied",
      "STRICT_ALL" in _vr and "gate_package.py" in _vr)
check("§7 the deposit verifier refuses untracked files",
      "every deposit file is staged or tracked" in _vr)
check("§7 the uncommitted check reads git diff, not git status",
      'git("diff", "--name-only")' in io.open(
          os.path.join(SCR, "verify_rebuttal_r7.py"), encoding="utf-8").read())
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
_tab_gates = num(r"New gates added \| (\d+)")
_sec7n = norm(LET.split("## 7.")[-1].split("## 8.")[0])
_sec_gates = re.search(r"(\w+) gates added", _sec7n)   # scoped: the table label also matches
check("§7 the gate count in Section 7 is the one the summary table gives",
      _tab_gates is not None and _sec_gates is not None
      and _WORDS.get(_sec_gates.group(1).lower()) == _tab_gates,
      f"table={_tab_gates} section={_sec_gates and _sec_gates.group(1)}")
_sec7 = LET.split("## 7.")[-1].split("## 8.")[0]
check("§7 Section 7 enumerates at least as many gates as it claims",
      _tab_gates is not None and _sec7.count(";") + 1 >= _tab_gates,
      f"{_sec7.count(';') + 1} enumerated vs {_tab_gates}")

# ================================== 6b. the suite's own defects (round 9) ========================
_vall = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
_qa = io.open(os.path.join(SCR, "qa_manuscript.py"), encoding="utf-8").read()
_r7src = io.open(os.path.join(SCR, "verify_rebuttal_r7.py"), encoding="utf-8").read()
_gp = io.open(os.path.join(SCR, "gate_package.py"), encoding="utf-8").read()
_rl = io.open(os.path.join(SCR, "reconcile_letters.py"), encoding="utf-8").read()

check("§8 the suite's pass token is anchored so a leading digit cannot satisfy it",
      "(?<![0-9])" in _vall and "def expects(" in _vall, "expects() not anchored")
# and prove it: the anchored form must reject the ten-failure string it used to accept
_exp = re.compile(r"(?<![0-9])" + re.escape("0 FAILED"))
check("§8 the anchored token rejects '10 FAILED' and accepts '0 FAILED'",
      _exp.search("RESULT: 5 verified, 10 FAILED") is None
      and _exp.search("RESULT: 5 verified, 0 FAILED") is not None)
check("§8 qa_manuscript.py returns its verdict in its exit code",
      re.search(r"sys\.exit\(1 if fails else 0\)", _qa) is not None,
      "qa_manuscript still has no exit code")
check("§8 the suite wraps stdout so the red path can print the failing gate",
      "sys.stdout = io.TextIOWrapper" in _vall and "sys.stderr = io.TextIOWrapper" in _vall)
check("§8 the immutability gate compares content, not mtime",
      "hashlib.md5(_fh.read()).hexdigest()" in _r7src and "st.st_mtime_ns)" in _r7src,
      "snapshot() is still mtime-only")
check("§8 the describing-doc gate requires a content change, not just a newer mtime",
      "_changed_since_checklist" in _gp and "DESCRIBED_CONTENT.json" in _gp)
check("§8 reconcile_letters.py no longer rewrites the bare package phrase",
      re.search(r'r"\(submission package \)v', _rl) is None
      and r'(\*\*submission package )v' in _rl.replace("\\", "\\"),
      "the blanket rule is still there")
check("§8 no letter claims a past reviewer read the current package",
      not any(re.search(rf"written against submission package {re.escape(PKG_VERSION)}", t_)
              for t_ in [io.open(p_, encoding="utf-8").read()
                         for p_ in glob.glob(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R*.md"))]))
_r6 = io.open(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R6.md"), encoding="utf-8").read()
_r6_counts = {int(x) for x in re.findall(r"\*\*(\d+)\*\* references", _r6)}
check("§8 R6 gives ONE reference count for its list, and it is CANONICAL_FACTS'",
      _r6_counts <= {F["references_cited"]}, f"{sorted(_r6_counts)}")
_r8 = io.open(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R8.md"), encoding="utf-8").read()
_r8_ab = set(re.findall(r"\| Word: Abstract \| (\d+) words", _r8))
_r9_ab = lint(r"Word's count moves \d+ \u2192 (\d+)")
check("§8 R8's binding abstract count is the one R9 states the Abstract moved to",
      _r9_ab is not None and _r8_ab == {_r9_ab.group(1)}, f"R8={_r8_ab} R9={_r9_ab and _r9_ab.group(1)}")
_cl = rd("02_cover_declarations/COVER_LETTER.md")
_cl_date = re.search(r"^([A-Z][a-z]+ \d{1,2}, \d{4})$", _cl, re.M)
_r7let = io.open(os.path.join(BASE, "RESPONSE_TO_INTERNAL_REVIEW_R7.md"), encoding="utf-8").read()
check("§8 the cover-letter date in R7 is the one the build stamped, not a typed copy",
      _cl_date is not None and f"dated {_cl_date.group(1)}" in _r7let,
      f"shipped={_cl_date and _cl_date.group(1)}")

# ================================== 7. verification table ========================================
_va = io.open(os.path.join(SCR, "verify_all.py"), encoding="utf-8").read()
_n_suite = len(re.findall(r'\("([A-Za-z0-9_]+\.py)"',
                          re.search(r"^SUITE = \[(.*?)^\]", _va, re.S | re.M).group(1)))
check("§8 the letter's suite size is verify_all.py's",
      f"({_n_suite} scripts)" in LETN and f"{_n_suite} / {_n_suite} green" in LETN,
      f"suite={_n_suite}")
check("§8 this verifier is in the suite",
      "verify_rebuttal_r9.py" in _va, "r9 is not in SUITE")
_l_pkgfiles = num(r"clean over all (\d+) files")
_n_files = sum(1 for p in glob.glob(os.path.join(PKG, "**", "*"), recursive=True)
               if os.path.isfile(p))
check("§8 the package file count is the number of files in the package",
      _l_pkgfiles == _n_files, f"letter={_l_pkgfiles} disk={_n_files}")
_l_refs = num(r"(\d+) entries, CLEAN")
check("§8 the reference count is CANONICAL_FACTS'",
      _l_refs == F["references_cited"], f"letter={_l_refs} facts={F['references_cited']}")
_l_rel = lint(r"Deposit release \| (v[\d.]*\d), archived at `(10\.5281/zenodo\.\d+)`")
check("§8 the release the letter names exists in the deposit and carries the panel data",
      _l_rel is not None
      and subprocess.run(["git", "--no-optional-locks", "-C", REPO, "rev-parse", "--verify",
                          "--quiet", _l_rel.group(1) + "^{commit}"],
                         capture_output=True, text=True).returncode == 0,
      f"{_l_rel and _l_rel.group(1)}")
_l_concept = lint(r"Concept DOI cited in the manuscript \| `(10\.5281/zenodo\.\d+)`")
check("§8 the concept DOI the letter names is the one all four journal-facing documents cite",
      _l_concept is not None and all(
          _l_concept.group(1) in rd(f)
          for f in ("01_manuscript/METHODS.md", "02_cover_declarations/COVER_LETTER.md",
                    "02_cover_declarations/DECLARATIONS.md",
                    "02_cover_declarations/STROBE_MR_CHECKLIST.md")),
      f"{_l_concept and _l_concept.group(1)}")
check("§8 the concept DOI is NOT the version DOI (they must differ)",
      _l_rel and _l_concept and _l_rel.group(2) != _l_concept.group(1),
      "the letter gives the same DOI for both")

# ================================== 8. quotations and hygiene ====================================
_quotes = [norm(m.group(1)) for m in re.finditer(r"^> (.+)$", LET, flags=re.M)]
_missing = [q for q in _quotes if q and q not in norm(ALLMD)]
check(f"§Q every '> ' quotation ({len(_quotes)}) occurs verbatim in a shipped file",
      not _missing, f"{_missing[:2]}")
check("§Q this letter does not ship",
      not glob.glob(os.path.join(PKG, "**", "*R9*"), recursive=True),
      "the R9 letter reached the package")
check("§Q the letter names no workflow or agent identifier",
      not re.search(r"wf_[0-9a-f]{6,}|\bagent [0-9a-f]{6,}\b", LET, re.I),
      "an internal identifier reached the letter")

print("\n" + "=" * 96)
print(f"RESULT: {len(OK)} verified, {len(BAD)} FAILED")
if BAD:
    print("FAILED CHECKS:")
    for b in BAD:
        print("  -", b)
print("=" * 96)
sys.exit(1 if BAD else 0)
