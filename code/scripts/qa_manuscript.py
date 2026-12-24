# -*- coding: utf-8 -*-
"""Pre-submission QA for CKM Paper 4: file existence, figure/table cross-reference callouts,
citation<->reference correspondence, MR causal-language / calibration-invariant compliance, and
key-number presence across sections. Deterministic; prints PASS/FAIL per check + a final tally."""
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

import os, re, glob, csv, json, math

BASE = P4_BASE
# 2026-10-20 (v4.8 A1c): the figures folder is overridable so that the mutation tests (tools/mutate_a1c.py) can run this
# gate against a COPY with one defect injected. Default is always the real folder; nothing else reads the variable.
FIG  = os.environ.get("CKM_QA_FIG", os.path.join(BASE, "figures"))
RES  = os.path.join(BASE, "results")
MAN  = os.path.join(BASE, "manuscript")

def rd(p):
    # 2026-10-09: the prose sources carry U+00A0 inside "P = ..." and "x 10^-n" so Word cannot break them
    # across lines; the number checks below match with ordinary spaces, so read the two as the same.
    return open(p, encoding="utf-8").read().replace(" ", " ") if os.path.exists(p) else ""

def shipped(txt):
    """Strip HTML provenance comments before any check.

    build_manuscript_docx.py strips these comments, so they never reach the reader. Scanning them
    made the gate fail on its own changelog -- e.g. the RESULTS header comment records that this
    draft 'supersedes the 111-edge draft', which is a true statement ABOUT the file, not a stale
    claim IN the manuscript. A gate must assert on what ships."""
    return re.sub(r"<!--.*?-->", "", txt, flags=re.S)

SEC = {n: shipped(rd(os.path.join(FIG, f"{n}.md"))) for n in
       ["INTRODUCTION","METHODS","RESULTS","DISCUSSION","CONCLUSIONS","ABBREVIATIONS",
        "ABSTRACT","FIGURE_LEGENDS","SUPPL_FIGURES","SUPPL_RESULTS"]}
# 2026-10-25 (v4.8 A5.1r, B12): SUPPL_RESULTS is a section of its own now (ten relocated blocks of the Results). It is read by the keys that moved with their text (UKB-free staging, the 44-116 range, the CAC
# staging 0.941, the SBP->CKD interaction range) and by the D9 ledger below; it is NOT part of BODY (the manuscript callouts), whose supplementary-table scan is unchanged.
# 2026-12-23 (P3a): CONCLUSIONS is folded into the Discussion and leaves the manuscript, so it leaves BODY (re-scoped, not retired).
BODY = (SEC["INTRODUCTION"] + SEC["METHODS"] + SEC["RESULTS"] + SEC["DISCUSSION"])
# Round 10: ABSTRACT.md holds TWO abstracts - the FULL one that ships and an unshipped CAP variant for a
# stricter journal. The calibration claims below read the whole file, so the CAP variant satisfied the
# "portability suggestive" hedge on its own and the check could not see the shipped abstract at all.
# The claims now read the FULL block only, sliced exactly as derive_facts.py slices it.
_mf = re.search(r"##\s*FULL abstract[^\n]*\n(.*?)(?:\n---|\Z)", SEC["ABSTRACT"], re.S)
# 2026-12-23 (P3a): the eBioMedicine ABSTRACT.md is ONE five-paragraph abstract (no CAP variant): the whole file is the shipped block.
if not _mf and re.search(r"^\*\*Findings\*\* ", SEC["ABSTRACT"], re.M):
    _mf = re.search(r"(.*)", SEC["ABSTRACT"], re.S)
assert _mf, "qa: no FULL abstract block in ABSTRACT.md"
# 2026-10-21 (v4.8 A1e): the FULL block is run through the BUILD's own cleaning (lib_callouts.shipped_md = what
# build_submission_v1.clean_md removes: HTML comments and whole-line italic notes) before the KEY and CLAIMS checks read it.
# shipped() above removed comments only, so a key number or a calibration hedge that survived ONLY in a whole-line italic
# note (which the build strips, so the reader never sees it) still satisfied both (the independent check's probe Q1).
import sys
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_callouts as LC
SEC["ABSTRACT_FULL"] = LC.shipped_md(_mf.group(1))

fails, warns, oks = [], [], []
def check(cond, msg):
    (oks if cond else fails).append(msg)
def warn(cond, msg):
    if not cond: warns.append(msg)

# ---------- 1. EXISTENCE ----------
# The figure ranges are DERIVED from the legend files rather than written as literals. Hardcoded
# ranges (1..7 main, 1..6 supplementary) had to be edited by hand every time the main/supplementary
# split moved, and on 2026-07-25 (Figures 5 and 6 -> Supplementary S6 and S7) they failed for the
# wrong reason: they asserted the CONTINUED EXISTENCE of files the split had deliberately removed.
_main_ids = sorted(int(x) for x in re.findall(r"^\*\*Figure (\d+) \|",
                                              SEC["FIGURE_LEGENDS"], flags=re.M))
_supp_ids = sorted(int(x) for x in re.findall(r"^\*\*Supplementary Figure S(\d+) \|",
                                              SEC["SUPPL_FIGURES"], flags=re.M))
check(_main_ids == list(range(1, len(_main_ids) + 1)),
      f"main figure legends are numbered contiguously from 1 (found {_main_ids})")
check(_supp_ids == list(range(1, len(_supp_ids) + 1)),
      f"supplementary figure legends are numbered contiguously from 1 (found {_supp_ids})")
must_exist = (
    [os.path.join(FIG, f"Figure{i}.{e}") for i in _main_ids for e in ("png", "pdf")] +
    [os.path.join(FIG, f"SupplFig{i}.{e}") for i in _supp_ids for e in ("png", "pdf")] +
    [os.path.join(FIG, f"{n}.md") for n in ["INTRODUCTION","METHODS","RESULTS","DISCUSSION",
        "CONCLUSIONS","ABBREVIATIONS",
        "ABSTRACT","FIGURE_LEGENDS","SUPPL_FIGURES","REFERENCES_MASTER","REFERENCES_NUMBERED","FRONT_MATTER"]] +
    [os.path.join(MAN, "CKM_Paper4_manuscript.docx"), __import__("lib_package").SUPP_TABLES_SRC]
)
# A retired figure file must not linger in the tree either: it would be copied by a future build.
for _stray in sorted(glob.glob(os.path.join(FIG, "Figure*.pdf"))):
    _n = int(re.search(r"Figure(\d+)\.pdf$", os.path.basename(_stray)).group(1))
    check(_n in _main_ids, f"NO STRAY main-figure file: Figure{_n}.pdf has no legend")
for p in must_exist:
    check(os.path.exists(p), f"EXISTS: {os.path.relpath(p, BASE)}")

# ---------- 2. MAIN-FIGURE CALLOUTS vs legends ----------
# legends define "Figure N | ..." and panels "(a)".."(e)"
leg = SEC["FIGURE_LEGENDS"]
panels_def = {}
# 2026-10-20 (v4.8 A1c): \d -> \d+ (a two-digit figure number must be read whole, not as its first digit).
for m in re.finditer(r"\*\*Figure (\d+) \|", leg):
    n = m.group(1)
    seg = leg[m.end(): leg.find("**Figure", m.end()) if leg.find("**Figure", m.end())>0 else len(leg)]
    panels_def[n] = set(re.findall(r"\(\*{0,2}(\w)\*{0,2}\)", seg))   # legends use bold panels (**a**)
# Do not hardcode the figure count: assert the legends and the rendered files agree. A literal here
# would have to be edited every time the main/supplementary split moves (it did, 6 -> 4 on
# 2026-07-25), and a stale literal fails for the wrong reason or passes for none.
_fig_pdfs = sorted(int(m.group(1)) for m in
                   (re.match(r"Figure(\d+)\.pdf$", os.path.basename(p))
                    for p in glob.glob(os.path.join(FIG, "Figure*.pdf"))) if m)
check(sorted(int(k) for k in panels_def) == _fig_pdfs,
      f"FIGURE_LEGENDS defines the same figures that are rendered "
      f"(legends {sorted(int(k) for k in panels_def)} vs files {_fig_pdfs})")
# callouts in Results/Discussion like "Figure 1e", "Figure 2a", "Figure 4b,c", "Figure 5a–c"
callout_txt = SEC["RESULTS"] + SEC["DISCUSSION"]
bad_callouts = []
for m in re.finditer(r"Figure (\d+)([a-z](?:[,–\-][a-z])*)?", callout_txt):
    fn, pnls = m.group(1), m.group(2)
    if fn not in panels_def:
        bad_callouts.append(f"Figure {fn} (no legend)"); continue
    if pnls:
        for pl in re.findall(r"[a-z]", pnls):
            if pl not in panels_def[fn]:
                bad_callouts.append(f"Figure {fn}{pl} (panel not in legend {sorted(panels_def[fn])})")
check(not bad_callouts, f"main-figure panel callouts all defined in legends" + (f" -- BAD: {bad_callouts}" if bad_callouts else ""))

# ---------- 3. SUPPLEMENTARY callouts exist ----------
# Supp figures S1-S6 (SUPPL_FIGURES.md), Supp tables S1-S12 (workbook)
supp_fig_callouts = set(re.findall(r"Supplementary Fig(?:ure|\.)?\s*S?(\d+)", BODY, re.I))
supp_tab_callouts = set(re.findall(r"Supplementary Table\s*S?(\d+)", BODY, re.I))
# 2026-10-20 (v4.8 A1c): S(\d) read S12 as S1, so a callout to S12 would have been "defined" by S1's legend.
sf_defined = set(re.findall(r"Supplementary Figure S(\d+)", SEC["SUPPL_FIGURES"]))
for n in sorted(supp_fig_callouts):
    check(n in sf_defined, f"Supplementary Fig S{n} callout -> legend exists")
# workbook sheet names
try:
    import openpyxl
    wb = openpyxl.load_workbook(__import__("lib_package").SUPP_TABLES_SRC, read_only=True)
    sheet_tabs = set(re.findall(r"S(\d+)", " ".join(wb.sheetnames)))
except Exception as e:
    sheet_tabs = set(); warns.append(f"could not read workbook: {e}")
for n in sorted(supp_tab_callouts):
    check(n in sheet_tabs, f"Supplementary Table S{n} callout -> workbook sheet exists")
# 2026-10-24 (v4.8 A3.7): BODY excludes Table 1 and every other reader-facing surface, so 'Supplementary Table S23' in Table 1 row 2 was checked by nothing (and lib_callouts covers figures only).
# The same sheet-exists test now reads Table 1, the Research Insights, the legends, the Supplementary Methods, the STROBE checklist and the cover letter, and the workbook's own captions and notes
# (a table that cites another table). 'S13b' must be read whole: the pattern takes the digits and an optional letter, and the sheet name must carry that id.
_TAB_SURF = {n: shipped(rd(os.path.join(FIG, n + ".md"))) for n in ["TABLES", "RESEARCH_INSIGHTS", "FIGURE_LEGENDS", "SUPPL_FIGURES", "SUPPL_METHODS", "STROBE_MR_CHECKLIST", "COVER_LETTER"]}
try:
    _wbq = openpyxl.load_workbook(__import__("lib_package").SUPP_TABLES_SRC, read_only=True, data_only=True)
    _tab_ids = {re.match(r"(S\d+[a-z]?)", n).group(1) for n in _wbq.sheetnames if re.match(r"S\d+[a-z]?", n)}
    _TAB_SURF["WORKBOOK"] = "\n".join(v for ws in _wbq.worksheets for row in ws.iter_rows(values_only=True) for v in row if isinstance(v, str))
    _wbq.close()
except Exception as e:
    _tab_ids = set(); _TAB_SURF["WORKBOOK"] = ""; fails.append(f"table callout scope: could not read the workbook ({e})")
_tab_calls = {}
for _n, _t in _TAB_SURF.items():
    for _m in re.finditer(r"(?:Supplementary\s+)?Tables?\s+(S\d+[a-z]?)(?![\w])", _t.replace(" ", " ")):
        _tab_calls.setdefault(_m.group(1), set()).add(_n)
_t1_calls = {m.group(1) for m in re.finditer(r"Supplementary\s+Table\s+(S\d+[a-z]?)(?![\w])", _TAB_SURF["TABLES"].replace(" ", " "))}
import lib_package as _LPq
check(len(_tab_calls) >= 10 and {"S13b", f"S{_LPq.EAS_MVMR_TABLE}"} <= _t1_calls, f"table callout parser is live: {len(_tab_calls)} distinct tables called over {len(_TAB_SURF)} surfaces; Table 1 calls {sorted(_t1_calls)} (it must call S13b and the East Asian multivariable table, S{_LPq.EAS_MVMR_TABLE})")
check(not (set(_tab_calls) - _tab_ids), f"every Supplementary Table callout in Table 1, the legends, the Supplementary Information, the checklist and the workbook names a sheet that exists"
      + (f" -- BAD: {sorted((c, sorted(_tab_calls[c])) for c in set(_tab_calls) - _tab_ids)}" if set(_tab_calls) - _tab_ids else ""))

# ---------- 3b. EVERY FIGURE / PANEL CALLOUT, over every reader-facing surface (v4.8 A1c) ----------
# 2026-10-20. Sections 2 and 3 above read two or three files and know only a main-figure panel letter; nothing checked a
# SUPPLEMENTARY panel letter, nothing read the cover letter, STROBE, the declarations, Table 1 or the workbook, and no
# check asked whether a panel is called at all. This is the shared parser (lib_callouts.py, also run over the shipped
# package by gate_package.py F36). Surfaces: the main sections, the shipped FULL abstract, both legend files, the
# Supplementary Methods, Table 1, the cover letter, the STROBE checklist, the declarations (FRONT_MATTER), Research
# Insights, the abbreviations, and the workbook's text cells and sheet names. Whole-line italic notes and HTML comments are
# removed first, as the package build removes them: SUPPL_FIGURES.md names Figure 4b in a retirement note that never ships.
import sys
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_callouts as LC
_CO = {n: LC.shipped_md(rd(os.path.join(FIG, n + ".md")))
       for n in ["INTRODUCTION", "METHODS", "RESULTS", "DISCUSSION", "CONCLUSIONS", "FIGURE_LEGENDS", "SUPPL_FIGURES",
                 "SUPPL_METHODS", "TABLES", "COVER_LETTER", "STROBE_MR_CHECKLIST", "FRONT_MATTER",
                 "RESEARCH_INSIGHTS", "ABBREVIATIONS", "SUPPL_RESULTS"]}
# 2026-10-25 (v4.8 A5.1r, B12): the Supplementary Results are a reader-facing surface that calls supplementary panels (S6a-f, S7a/c/d, S9b, S10a-c moved there with their text); without it 13 panels read as uncalled.
_CO["ABSTRACT"] = SEC["ABSTRACT_FULL"]
try:
    _wbt = openpyxl.load_workbook(__import__("lib_package").SUPP_TABLES_SRC, read_only=True, data_only=True)
    _CO["WORKBOOK"] = "\n".join(list(_wbt.sheetnames) + [v for ws in _wbt.worksheets
                                for row in ws.iter_rows(values_only=True) for v in row if isinstance(v, str)])
    _wbt.close()
except Exception as e:
    _CO["WORKBOOK"] = ""
    fails.append(f"callout scope: could not read the workbook captions ({e})")
_mp_q = LC.legend_panels(_CO["FIGURE_LEGENDS"], LC.MAIN)
_sp_q = LC.legend_panels(_CO["SUPPL_FIGURES"], LC.SUPP)
_n_co_q = sum(len(LC.parse_callouts(t)) for t in _CO.values())
_n_co_qp = sum(1 for t in _CO.values() for c in LC.parse_callouts(t) if c["panels"])
# floors are about half of what the source tree yields today (measured 2026-10-20: 94 callouts, 41 naming a panel, before
# the abstract and the workbook are added)
check(_n_co_q >= 50 and _n_co_qp >= 20 and len(_CO) >= 15 and bool(_mp_q) and bool(_sp_q),
      f"callout parser is live: {_n_co_q} callouts ({_n_co_qp} naming a panel) over {len(_CO)} surfaces; "
      f"legends define main {sorted(_mp_q)} / supplementary {sorted(_sp_q)}")
_co_problems = LC.check_callouts(_CO, _mp_q, _sp_q)
for _cid in ("CALLOUT-FIG", "CALLOUT-PANEL", "PANEL-UNCALLED", "ACCEPTED-STALE"):
    _hits = [m for i, m in _co_problems if i == _cid]
    check(not _hits, f"callouts [{_cid}] over {len(_CO)} reader-facing surfaces" + (f" -- {_hits}" if _hits else ""))

# ---------- 4. CITATION <-> REFERENCE correspondence ----------
numbered = rd(os.path.join(FIG, "REFERENCES_NUMBERED.md"))
m = re.search(r"(\d+) references cited", numbered)
check(bool(m), "REFERENCES_NUMBERED.md reports a cited count")
# 2026-12-23 (P3a): a placeholder check that could not fail ('... or True', empty message) was deleted here; it added one
# vacuous PASS to every run. The real correspondence check is the build_numbered_refs.py re-run below.
# re-run the numbered builder's core logic by importing counts from its output tail is unreliable;
# instead re-execute it and capture stdout
import subprocess, sys
r = subprocess.run([sys.executable, os.path.join(BASE,"scripts","build_numbered_refs.py")],
                   capture_output=True, text=True)
out = r.stdout
mm = re.search(r"(\d+) cited, (\d+) uncited, (\d+) unmatched", out)
if mm:
    c,u,x = map(int, mm.groups())
    check(u==0, f"references: {u} uncited (want 0)")
    check(x==0, f"references: {x} unmatched (want 0)")
    check(c>=45, f"references cited = {c} (>=45)")
else:
    fails.append("could not parse build_numbered_refs output")

# ---------- 5. MR causal-language / forbidden phrases ----------
FORBIDDEN = [r"proves\s+caus", r"demonstrat\w*\s+caus", r"establish\w*\s+that\s+\w+\s+caus",
             r"\bproven\s+to\s+cause\b", r"definitively\s+caus"]
for pat in FORBIDDEN:
    hits = [n for n in ["INTRODUCTION","METHODS","RESULTS","DISCUSSION","ABSTRACT"] if re.search(pat, SEC[n], re.I)]
    check(not hits, f"no forbidden causal phrase /{pat}/" + (f" -- in {hits}" if hits else ""))
# banned staging mis-rounding: the PRIMARY 0.926 concordance must pair with 1.2e-3 (the 132-edge
# value), never with the superseded 1.8e-3 (111-edge) or a bare 1e-3.
# (UKB-free staging is legitimately 1.1e-3, paired with concordance 1.000 -- so check proximity to 0.926.)
for n in ["RESULTS","DISCUSSION","FIGURE_LEGENDS","ABSTRACT"]:
    for mm in re.finditer(r"0\.926", SEC[n]):
        window = SEC[n][mm.start(): mm.start()+90]
        check("1.8 × 10⁻³" not in window, f"{n}: 0.926 not mis-paired with the superseded '1.8 × 10⁻³'")

# superseded values must not reappear anywhere in the main text (the 111-edge network and the
# retired Kendall-tau / binomial portability statistics).
SUPERSEDED = {
    # NB: a bare \b111\b is WRONG here -- the Results legitimately says the staging result "survived
    # completing the network from 111 to 132 edges", a deliberate historical reference. Only stale
    # USES of 111 as the current network size are banned.
    "111 as current network size": r"111[- ]edge|111 directed|network of 111|all 111\b",
    "0.05/111 Bonferroni":   r"0\.05/111",
    "111-edge staging P":    r"1\.8 × 10⁻³",
    "retired Kendall tau":   r"Kendall|τ = 0\.49",
    "retired binomial 44/65": r"44 of 65|44/65",
    "abandoned exclusive T2D": r"only via CAD|reaches heart failure only",
    "pre-registered (invariant #10)": r"[Pp]re-registered",
}
for label, pat in SUPERSEDED.items():
    hits = [n for n in ["INTRODUCTION","METHODS","RESULTS","DISCUSSION","ABSTRACT","FIGURE_LEGENDS"]
            if re.search(pat, SEC[n])]
    check(not hits, f"superseded '{label}' absent" + (f" -- FOUND in {hits}" if hits else ""))

# ---------- 6. KEY-NUMBER presence across sections ----------
# 28 September 2026: the HF->CAD liability-scale Steiger P was pinned by its exponent alone
# ("10⁻⁷⁸"), so the prose could print ANY mantissa and pass -- including the "2 × 10⁻⁷⁸" that
# Round 11 corrected to 5 (steiger_lor.csv holds 5.48e-78). The value is now read from the file that
# computes it and the prose must print its 1-significant-figure form; every "× 10⁻⁷⁸" printed in a
# Steiger context must carry that same mantissa, so the retired value is refused, not merely outvoted.
def _sci_n(p, n):
    """p as 'm × 10^e' with n significant figures (the manuscript's one P format is two; one survives on the surfaces A5.2 has not rewritten)."""
    _m, _e = f"{p:.{n - 1}e}".split("e")
    return f"{_m} × 10{str(int(_e)).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))}"
_sci2 = lambda p: _sci_n(p, 2)
_hfcad = [r for r in csv.DictReader(open(os.path.join(RES, "steiger_lor.csv"), encoding="utf-8"))
          if r["exposure"] == "HF" and r["outcome"] == "CAD"]
assert len(_hfcad) == 1, f"qa: expected one HF->CAD row in steiger_lor.csv, found {len(_hfcad)}"
HFCAD_STEIGER_P = _sci2(float(_hfcad[0]["steiger_p"]))            # 2026-10-25 (v4.8 A5.1): two significant figures, the one P format
# 2026-10-27 (v4.8 A5.2, B14a): the one-significant-figure form (HFCAD_STEIGER_P_1SF, 5 × 10⁻⁷⁸) was accepted only for the Discussion, which the A5.2 rewrite no longer prints it in; the allowance is deleted,
# so every Steiger P printed as '× 10⁻⁷⁸' on any surface now carries the two-significant-figure mantissa.
_hf_mant, _hf_pow = HFCAD_STEIGER_P.split(" × ")
_hf_wrong = [(n, mm.group(0)) for n in SEC
             for mm in re.finditer(r"(\d+(?:\.\d+)?)\s*×\s*" + re.escape(_hf_pow) + r"(?![⁰¹²³⁴⁵⁶⁷⁸⁹])", SEC[n])
             if "Steiger" in SEC[n][max(0, mm.start() - 200): mm.start()]
             and mm.group(1) != _hf_mant]
check(not _hf_wrong, f"every Steiger P printed as '× {_hf_pow}' carries the steiger_lor.csv mantissa "
                     f"({HFCAD_STEIGER_P}; two significant figures on every surface)" + (f" -- WRONG: {_hf_wrong}" if _hf_wrong else ""))
def _q1_p_normal():
    _facts = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
    _m, _e = f"{_facts['v48']['Q1']['derived']['p_normal']['v']:.1e}".split("e")
    return f"{_m} × 10{str(int(_e)).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))}"
_Q1_P_NORMAL = _q1_p_normal()
# 2026-10-25 (v4.8 A5.1, author default 1 = D9): P values the finding-first Results print, DERIVED (never typed) from the files that hold them and written in the one P format (two significant
# figures, with the text before it that places it). T2D->HF is the normal-theory P of the multivariable-IVW fit (lib_package.mvmr_ivw_normal_p), the file's t-based value is retired.
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_package as _LPk
_F48 = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
_rc = {(r["exposure"], r["source"]): r for r in csv.DictReader(open(os.path.join(RES, "renal_contrast.csv"), encoding="utf-8")) if r["outcome"] == "CKD"}
_P_EUR_SBP = float(_rc[("SBP", "EUR")]["p"])
_P_EAS_SBP = float(_F48["Q8"]["values"]["ivw_p"]["v"])
_q8or = (_F48["Q8"]["derived"]["or_lo"]["v"], _F48["Q8"]["derived"]["or_hi"]["v"])
_mvr = [r for r in csv.DictReader(open(os.path.join(RES, "v48", "mvmr_robust_v48.csv"), encoding="utf-8"))
        if r["model"] == "HF_via_CAD" and r["exposure"] == "T2D" and r["estimator"] == "MVMR-IVW"]
assert len(_mvr) == 1, f"qa: expected one HF_via_CAD T2D MVMR-IVW row, found {len(_mvr)}"
_P_T2D_N = _LPk.mvmr_ivw_normal_p(_mvr[0]["b"], _mvr[0]["se"], _mvr[0]["lo"], _mvr[0]["hi"], what="T2D->HF MVMR-IVW")
_T2D_CI = f"{math.exp(float(_mvr[0]['lo'])):.3f}–{math.exp(float(_mvr[0]['hi'])):.3f}"
KEY = {
  # 2026-10-27 (v4.8 A5.2, B14a): RE-SCOPED. The A5.2 Discussion and Abstract no longer repeat these Results numbers (the Abstract has the D6 staging sentence and no P; the Discussion opens with the BMI-to-HF finding), so
  # DISCUSSION and ABSTRACT leave the surface lists below; every pin stays on each surface that still prints its value (read from the files on this date: 0.285 and 10⁻¹¹⁹ RESULTS; 0.926 RESULTS + FIGURE_LEGENDS;
  # 1.0 × 10⁻³ RESULTS + FIGURE_LEGENDS + METHODS). Not weakened: a number dropped from a listed surface still fails.
  "CAD->HF 0.285":        (["RESULTS"], "0.285"),
  "CAD->HF P 1e-119":     (["RESULTS"], "10⁻¹¹⁹"),
  "staging conc 0.926":   (["RESULTS","FIGURE_LEGENDS"], "0.926"),
  # 2026-12-13 (v126/nhan1213, release v1.2.7): the third Methods pass moved the exact staging P out of the Methods; it stands in the Results and the Figure 1 legend.
  "staging P 1.0e-3 (exact)":(["RESULTS","FIGURE_LEGENDS"], "1.0 × 10⁻³"),
  # Scope narrowed to RESULTS on 2026-07-25: the Cardiovascular Diabetology 350-word abstract limit
  # cannot carry the reverse-edge Steiger P. What mattered about it in the abstract was the CALIBRATION
  # -- that CAD->HF must not read as a resolved direction -- so the number check is replaced there by
  # a claim check on the hedge itself, asserted immediately below. That is a stronger test, not a
  # weaker one: the number could be present while the hedge was dropped.
  # 28 September 2026: DISCUSSION added (it prints the same P) and the value is derived; see above.
  "HF->CAD Steiger P (steiger_lor.csv, 2 s.f.)": (["RESULTS"], HFCAD_STEIGER_P),
  # 2026-10-27 (v4.8 A5.2, B14a): the Discussion-only Steiger entry is DELETED: the A5.2 Discussion prints no Steiger P (it states the reverse direction in words), and the only other surface that printed it, the Results, is pinned above.
  "SBP->CKD EUR P (renal_contrast.csv, 2 s.f.)": (["RESULTS"], f"*P* = {_sci2(_P_EUR_SBP)}"),
  # 2026-10-27 (v4.8 A5.2, B14a): the Discussion/Abstract entries for the SBP->CKD EUR and EAS P (accepted in one or two significant figures until A5.2) are DELETED: neither rewritten surface prints either P; the Results pins stay.
  "SBP->CKD EAS zero-overlap P (Q8, 2 s.f.)": (["RESULTS"], f"{_q8or[0]:.2f}–{_q8or[1]:.2f}; *P* = {_sci2(_P_EAS_SBP)}"),
  # 2026-10-24 (v4.8 A4f, author decision D9): the European conditional MVMR-IVW BMI P is the NORMAL-theory P of z = b / se (2.7 x 10^-40),
  # the convention of the interval beside it; the file's t-based 1.3 x 10^-31 is no longer printed. The value is DERIVED from the pinned
  # v48 block (Q1 derived p_normal), never typed; the surfaces carry no-break spaces, which rd() reads as plain ones.
  # 2026-10-27 (v4.8 A5.2, B14a): RE-SCOPED to RESULTS: the A5.2 Abstract keeps the confidence intervals and drops the two BMI P values; the Discussion prints none.
  "BMI->HF normal-theory P (Q1 p_normal)": (["RESULTS"], _Q1_P_NORMAL),
  # D9: the T2D->HF conditional P is the normal-theory 0.40, printed beside its interval; the t-based 0.41 is retired.
  # 2026-10-27 (v4.8 A5.2, B14a): ONE form on every surface that prints the P beside the interval (RESULTS, DISCUSSION, ABSTRACT full block): '0.985–1.038; *P* = 0.40', DERIVED from mvmr_robust_v48.csv. The 0.41 tolerance
  # for the Discussion and Abstract is dropped. Surface completeness (the cover letter and the unshipped CAP variant print the P without the interval) is asserted by the sweep after section 7 below.
  "T2D->HF direct P (D9 single form, normal theory, 2 d.p.)": (["RESULTS","DISCUSSION","ABSTRACT"], f"{_T2D_CI}; *P* = {_P_T2D_N:.2f}"),
  # 2026-12-13 (v126/nhan1213, release v1.2.7; the author's choice F2 of 13 December): the Abstract prints CAD's contribution to the two HF subtypes as integers; both are DERIVED here from CANONICAL_FACTS v48 Q6 (rho = 0, the reported convention), never typed.
  "Abstract HF-subtype CAD contribution (Q6 rho=0, integer %)": (["ABSTRACT"], f"reduced ({_F48['Q6']['values']['rho_0.HFrEF.point']['v']:.0f}%) than preserved ({_F48['Q6']['values']['rho_0.HFpEF.point']['v']:.0f}%)"),
  "132 edges":            (["RESULTS","DISCUSSION","METHODS","ABSTRACT","INTRODUCTION"], "132"),
  # UKB-free staging was re-run under EXACT enumeration on 2026-07-24. 3 × 10⁻⁴ was a 10,000-draw
  # Monte-Carlo estimate and is not attainable on the exact support (min non-zero 1/1980 = 5.1 × 10⁻⁴).
  # 2026-10-25 (v4.8 A5.1r, B12): RE-SCOPED from RESULTS to SUPPL_RESULTS. The UK-Biobank-free staging paragraph moved to Supplementary Results 1 (author-chosen Results review); the value is unchanged.
  # (pinned to the UK-Biobank-free sentence, 'exact P = 7.6e-4 for both': the genome-wide-strict variant, also exact P 7.6e-4, is printed three lines earlier and must not satisfy this key)
  "UKBfree staging exact P": (["SUPPL_RESULTS"], "exact *P* = 7.6 × 10⁻⁴ for both"),
  # --- the six recalibrations of the 132-edge rewrite must each be visible in the main text ---
  # 0.31 -> 0.27 on 2026-07-26: the shipped value came from a chain of 162 ATTEMPTS at 8.9%
  # acceptance, i.e. ~0.27 successful swaps per edge. The mixed chain (50 successful swaps/edge)
  # gives 0.27, flat from 10x to 100x across three seeds. Conclusion unchanged; the number moved.
  # 2026-10-27 (v4.8 A5.2, B14a): RE-SCOPED to RESULTS: the A5.2 Abstract and Discussion state the degree-preserving result through the D6 sentence, which carries no number.
  "degree-null 0.27":     (["RESULTS"], "0.27"),
  # Mediation is now reported as covariance-dependent ranges (round-2 #1), not a firm 68-79%.
  # 2026-10-22 (v4.8 A3.2): the redrawn Figure 2c shows no T2D share (its panel and legend print the independence interval, 38–142%), so the strong-correlation
  # interval (44–116%) now lives in the Results and the Discussion and in the covariance sweep shipped as source data, not in Table 1 (A3.2f, V3: Table 1 does not carry it). The key asserted a requirement the redesign retires;
  # it is re-scoped to the surface that still carries the value, as A3.1 did for the CAC key below. The Results must still print it.
  # 2026-10-25 (v4.8 A5.1r, B12): RE-SCOPED from RESULTS to SUPPL_RESULTS (the T2D interval moved to Supplementary Results 2; the main Results state that the T2D fraction is unstable and not summarised).
  "mediation covariance range": (["SUPPL_RESULTS"], "44–116"),
  "mediation CI 16-25%":  (["RESULTS","FIGURE_LEGENDS"], "16–25"),
  # 2026-10-21 (v4.8 A3.1): the CAC staging panel moved from main Figure 1 (g) to Supplementary Figure S8, so its 0.941 lives in
  # SUPPL_FIGURES.md now and no longer in FIGURE_LEGENDS.md. The key asserted a requirement the move retires; it is re-scoped
  # to the legend that now carries the value, and the Results still must print it.
  # 2026-10-25 (v4.8 A5.1r, B12): RE-SCOPED again, from RESULTS to SUPPL_RESULTS (the CAC tier moved to Supplementary Results 1); the legend of Supplementary Figure S8 still must print it.
  "CAC staging 0.941":    (["SUPPL_RESULTS","SUPPL_FIGURES"], "0.941"),
  # Round 7c: 0.55 is Europe vs the 2,117-case Biobank Japan outcome. The Abstract sits its interaction
  # beside the ZERO-OVERLAP estimate, so it must print that comparison, read from the file that computes it.
  # 2026-10-25 (v4.8 A5.1r, B12): the Results no longer print the Europe-vs-Biobank-Japan interaction P (it moved to Supplementary Results 6 as the range over the three East Asian estimates). With RESULTS in the
  # list the key would have gone on passing by coincidence: the new Results print '0.55-1.31' (the CI of an unrelated ratio). So the key is kept for the Discussion alone, and the Results/Supplementary
  # Results range is pinned below as a range DERIVED from renal_interaction.csv (an absence of the old Results requirement, not a weaker test of it).
  # 2026-10-27 (v4.8 A5.2, B14a): both entries DELETED. The first was Discussion-only and the A5.2 Discussion no longer prints 0.55 (Supplementary Results 6 pins the range, below); the second pinned the Abstract's zero-overlap interaction P
  # and the A5.2 Abstract carries no kidney result (D15 note 4(1)). No surface the pairs listed prints either value now.
  # Was "1.1 × 10⁻³" over ["RESULTS","METHODS"] — the 111-edge value, which this gate went on
  # asserting after the network was completed. The UKB-free staging is now rebuilt on 132 edges.
  # 2026-10-25 (v4.8 A5.1r, B12): RE-SCOPED from RESULTS to SUPPL_RESULTS (Supplementary Results 1); the values are unchanged.
  "UKBfree staging MAIN":  (["SUPPL_RESULTS"], "0.960"),
  "UKBfree staging FinnGen":(["SUPPL_RESULTS"], "0.913"),
}
# 2026-10-20 (v4.8 A1c, FZ-19): the ABSTRACT entries above were looked up in SEC["ABSTRACT"], i.e. the WHOLE file, which
# holds the shipped FULL abstract AND the unshipped CAP variant. The CAP variant prints the same numbers, so a key number
# dropped from the FULL abstract (the one a reader gets) still passed. Presence is now asserted on the FULL block only,
# sliced as the CLAIMS below already slice it. Absence checks elsewhere keep reading the whole file (stricter, harmless).
# 2026-10-21 (v4.8 A2 E-code, O1 of the A1e check): every section is run through the BUILD's own cleaning (LC.shipped_md:
# HTML comments and whole-line italic notes, as build_submission_v1.clean_md removes them) before a PRESENCE check reads it,
# as the abstract already was. dict(SEC) held comments-stripped text only, so a key number or a hedge kept in a whole-line
# italic note of RESULTS/DISCUSSION/METHODS/INTRODUCTION/FIGURE_LEGENDS still satisfied the KEY and CLAIMS checks while the
# build removed it (probes QR1: "dependence-robust interval as the primary"; QR2: KEY 'UKBfree staging FinnGen' 0.913).
# Absence checks (forbidden phrases, superseded values, the Steiger mantissa) keep reading SEC, the fuller text: stricter.
_SEC_SHIPPED = {_n: LC.shipped_md(_t) for _n, _t in SEC.items()}
_SEC_SHIPPED["ABSTRACT"] = SEC["ABSTRACT_FULL"]
for label,(files,val) in KEY.items():
    _forms = val if isinstance(val, tuple) else (val,)
    missing = [n for n in files if not any(v in _SEC_SHIPPED[n] for v in _forms)]
    check(not missing, f"key-number '{label}' ({val}) present in {files}" + (f" -- MISSING in {missing}" if missing else ""))

# 2026-10-25 (v4.8 A5.1r, B12): the Europe-vs-East-Asia SBP->CKD interaction P range now lives in Supplementary Results 6. It is DERIVED from renal_interaction.csv (the three SBP rows) and must be printed as
# 'P = lo-hi' (two decimals), so it cannot be satisfied by an unrelated '0.55' (the Results print 0.55-1.31, the CI of a different ratio).
_ri = [r for r in csv.DictReader(open(os.path.join(RES, "renal_interaction.csv"), encoding="utf-8")) if r["exposure"] == "SBP"]
assert len(_ri) == 3, f"qa: expected three SBP rows in renal_interaction.csv, found {len(_ri)}"
_ri_p = [float(r["p"]) for r in _ri]
_ri_tok = f"*P* = {min(_ri_p):.2f}–{max(_ri_p):.2f}"
check(_ri_tok in _SEC_SHIPPED["SUPPL_RESULTS"], f"SBP->CKD interaction range (renal_interaction.csv, three East Asian estimates) printed in Supplementary Results as '{_ri_tok}'")

# ---------- 6a. D9 LEDGER: the normal-theory P of EVERY multivariable-IVW estimate printed in the main Results, the Methods and the Supplementary Results ----------
# 2026-10-25 (v4.8 A5.1r, B12; the A5.1 independent check's major finding: D9 was enforced for 2 of 9 prose P). Author decision D9: the P beside a multivariable-IVW estimate whose interval is b -/+ 1.96 SE is the
# normal-theory P of z = b / SE, the convention of the interval beside it. Each entry below names the source row, derives the P through lib_package.mvmr_ivw_normal_p (which REFUSES an interval that is not
# b -/+ 1.96 SE when one is given), writes it in the one P format (two significant figures) and requires it in the sentence that prints the estimate (a head string DERIVED from the same row).
# A t-based value put back in place of any of them makes its entry fail, and the last check refuses the file's own (t-based or otherwise different) P printed beside the same estimate.
def _pfmt(p):
    """P in the manuscript's one format: two significant figures; 0.40 / 0.058 as decimals, below 0.01 as 'm × 10^-n'."""
    return f"{p:.2f}" if p >= 0.095 else (f"{p:.3f}" if p >= 0.0095 else _sci2(p))
def _mvr_row(model, exposure):
    _r = [r for r in csv.DictReader(open(os.path.join(RES, "v48", "mvmr_robust_v48.csv"), encoding="utf-8"))
          if r["model"] == model and r["exposure"] == exposure and r["estimator"] == "MVMR-IVW"]
    assert len(_r) == 1, f"qa: expected one {model} {exposure} MVMR-IVW row in mvmr_robust_v48.csv, found {len(_r)}"
    return _r[0]
def _csv_row(path, **sel):
    _r = [r for r in csv.DictReader(open(path, encoding="utf-8")) if all(r[k] == v for k, v in sel.items())]
    assert len(_r) == 1, f"qa: expected one row {sel} in {os.path.basename(path)}, found {len(_r)}"
    return _r[0]
_b95 = lambda b, lo, hi, d: f"{b:.{d}f}, 95% CI {lo:.{d}f}–{hi:.{d}f}"
_D9 = []          # (label, surface, head string derived from the row, the normal-theory P of the row, the row's file P)
_r = _mvr_row("HF_via_CAD", "BMI");  _D9.append(("BMI->HF conditional (European)", "RESULTS", f"(95% CI {math.exp(float(_r['lo'])):.2f}–{math.exp(float(_r['hi'])):.2f}; *P* = ", _r))
_r = _mvr_row("HF_via_CAD", "T2D");  _D9.append(("T2D->HF conditional (European)", "RESULTS", f"95% CI {math.exp(float(_r['lo'])):.3f}–{math.exp(float(_r['hi'])):.3f}; *P* = ", _r))
_r = _mvr_row("CAD_full", "BMI");    _D9.append(("BMI->CAD with T2D, LDL and SBP", "RESULTS", f"(log-odds {_b95(float(_r['b']), float(_r['lo']), float(_r['hi']), 2)}; *P* = ", _r))
_r = dict(_csv_row(os.path.join(RES, "v48", "mvmr_eas_hf.csv"), model="primary", exposure="BMI", estimator="MVMR-IVW"), z975=1.959964)     # the East Asian fits write their interval as b -/+ 1.959964 SE
_D9.append(("BMI->HF conditional (East Asian primary)", "RESULTS", f"(95% CI {math.exp(float(_r['lo'])):.2f}–{math.exp(float(_r['hi'])):.2f}; *P* = ", _r))
_r = _mvr_row("Stroke_full", "SBP");  _D9.append(("SBP->stroke in the stroke model", "SUPPL_RESULTS", f"({float(_r['b']):.3f} per mmHg; *P* = ", _r))
_r = _mvr_row("Stroke_full", "BMI");  _D9.append(("BMI->stroke in the stroke model", "SUPPL_RESULTS", f"({_b95(float(_r['b']), float(_r['lo']), float(_r['hi']), 2)}; *P* = ", _r))
_r = _mvr_row("Stroke_full", "LDL");  _D9.append(("LDL->stroke in the stroke model", "SUPPL_RESULTS", "no longer detected (*P* = ", _r))
_r = dict(_csv_row(os.path.join(RES, "v48", "mvmr_koges_hf.csv"), model="K_primary", exposure="KBMI", estimator="MVMR-IVW"), z975=1.959964)
_D9.append(("KoGES BMI->HF conditional", "SUPPL_RESULTS", f"(95% CI +{float(_r['lo']):.3f} to +{float(_r['hi']):.3f}; *P* = ", _r))
_r = _csv_row(os.path.join(RES, "mvmr_apob.csv"), model="ApoB_HDL_TG", exposure="ApoB")
_D9.append(("ApoB->CAD direct (lipid model)", "SUPPL_RESULTS", f"CAD ({float(_r['direct_b']):.2f}; *P* = ", dict(_r, b=_r["direct_b"], se=_r["direct_se"], p=_r["direct_p"], lo=None, hi=None)))
_r = _csv_row(os.path.join(RES, "mvmr_lipid_fulldensity.csv"), model="LDL_HDL_TG_630", exposure="HDL")
_D9.append(("HDL->CAD direct (630-instrument model)", "SUPPL_RESULTS", "630-instrument model (*P* = ", dict(_r, b=_r["direct_b"], se=_r["direct_se"], p=_r["direct_p"], lo=None, hi=None)))
check(len(_D9) == 10, f"D9 ledger lists the ten multivariable-IVW P printed in the main Results and the Supplementary Results ({len(_D9)} entries)")
_ret_hits, _n_ret = [], 0
for _lab, _surf, _head, _row in _D9:
    _pn = _LPk.mvmr_ivw_normal_p(_row["b"], _row["se"], _row["lo"], _row["hi"], z975=_row.get("z975", _LPk.NORMAL_Z975), what=_lab)
    _tok = _head + _pfmt(_pn)
    check(_tok in _SEC_SHIPPED[_surf], f"D9 normal-theory P of '{_lab}' printed in {_surf} as '{_tok[-48:]}' (z = b/SE; lib_package.mvmr_ivw_normal_p)")
    _pf = _pfmt(float(_row["p"]))
    if _pf != _pfmt(_pn):                # the file's own P (t-based or otherwise) differs in two significant figures: that value, beside THIS estimate, is the retired one
        _n_ret += 1
        _ret_hits += [(_surf, _lab)] if (_head + _pf) in _SEC_SHIPPED[_surf] else []
# A retired value is refused only beside its own estimate (the head string): a bare '*P* = 1.2 x 10^-5' is also the subtype-difference P, so a context-free sweep would be a false alarm. The ledger is
# complete by enumeration (every '*P*' token of the three surfaces was classified; the ten above are the multivariable-IVW ones), not by a semantic sweep, which no pattern can do.
check(not _ret_hits, f"no retired (non-normal-theory) P is printed beside its multivariable-IVW estimate ({_n_ret} of the ten differ from the file's own P)" + (f" -- FOUND {_ret_hits}" if _ret_hits else ""))

# 2026-10-24 (v4.8 A4f, author decision D3): the Figure 4c legend names the J-Kidney-Biobank/ToMMo estimate with its source-supported statistic (Zheng 2022, Table S11 row 40: beta and SE of the
# risk-difference-scale estimate, NOT an odds ratio) and says it is lower than ours "as published or converted". Both are READ from results/v48/renal_prior_comparison_v48.csv: the printed beta and SE
# must be the file's (three decimals), and every z of the comparison with it (as published, and each of the three conversions) must exceed 1.959964, or the clause is not true.
_rp = list(csv.DictReader(open(os.path.join(RES, "v48", "renal_prior_comparison_v48.csv"), encoding="utf-8")))
_zh = [r for r in _rp if r["key"] == "zheng_S11"]
assert len(_zh) == 1, f"qa: expected one zheng_S11 row, found {len(_zh)}"
_bz, _sz = float(_zh[0]["b"]), float(_zh[0]["se"])
_mn = lambda x: f"{x:.3f}".replace("-", "−")
_zs = [r for r in _rp if (r["key"] == "eas_vs_S11" and r["comparison"] in ("ours zero-overlap minus Zheng S11 [S11 as published]",
                                                                         "ours zero-overlap minus Zheng S11 [S11 converted to log-odds (pooled divisor)]"))
       or r["key"] == "eas_vs_S11_divisor"]
check(len(_zs) == 5 and all(float(r["z"]) > 1.959964 for r in _zs),
      f"J-Kidney-Biobank/ToMMo: the zero-overlap estimate exceeds it in all five readings (as published, pooled divisor, J-Kidney fraction, ToMMo fraction; z > 1.96): {[r['z'] for r in _zs]}")
_leg4 = SEC["FIGURE_LEGENDS"][SEC["FIGURE_LEGENDS"].find("**Figure 4 |"):]
check(f"published β {_mn(_bz)} (SE {_mn(_sz).replace(chr(0x2212), '')}" in _leg4 and "risk-difference scale" in _leg4 and "lower than ours as published or converted (Supplementary Table S13b)" in _leg4 and "OR 0.95" not in _leg4,
      "Figure 4c legend prints Zheng's J-Kidney-Biobank/ToMMo beta and SE as the file holds them (three decimals), names the risk-difference scale, says it is lower than ours as published or converted and points to Supplementary Table S13b (A5.1: the comparison is traceable), and prints no odds ratio for it")

# ---------- 6b. CALIBRATION CLAIMS, not just numbers ----------
# A number can survive while the hedge that makes it honest is trimmed away. These assert the hedge.
CLAIMS = {
    # 2026-12-13 (v126/nhan1213, release v1.2.7; the author's decision of 13 December, the Abstract carries the subtype result in place of
    # the CAD->HF direction sentence): the hedge is asserted where the direction is now reported, the Results.
    "results hedge the CAD->HF direction as unresolved":
        ("RESULTS", r"reverse direction unresolved|reverse .{0,40}(unresolved|not supported|directionally suspect)"),
    # 2026-10-27 (v4.8 A5.2, B14a): three abstract claims DELETED. 'degree-preserving ... not exceeded' and 'portability suggestive' asserted wording the author-decided D6 sentence replaces (the D6 byte-identity check below
    # carries the staging calibration; the A5.2 Abstract makes no portability claim). 'T2D mediated proportion imprecise' enforced the T2D framing V13 retired (the T2D result is a bounded null, D5; lib_retired
    # key 'compatible_substantial' now refuses the old framing).
    "results reports the node-level interval as the primary one":
        # 2026-12-13 (v126/nhan1213, release v1.2.7): the Results now word it "the primary interval comes from resampling traits".
        ("RESULTS", r"primary interval comes from resampling traits"),
}
for label, (sec, pat) in CLAIMS.items():
    check(bool(re.search(pat, _SEC_SHIPPED[sec], re.I)), f"calibration claim -- {label}")
# 2026-10-27 (v4.8 A5.2, B14a): byte-identity of the author-decided sentences (G0_LOG 'AUTHOR DECISIONS on the midpoint report', 2026-10-24: D6 and the D7 Discussion pair). The strings are copied from that entry (whitespace-normalised
# there); the shipped text reads them with no-break spaces read as plain ones (rd). Exactly once: D6 in the shipped (FULL) abstract, the D7 pair in DISCUSSION.md.
_D6 = "In this CKM map, most of the excess stage concordance was reproduced by networks preserving each trait's incoming and outgoing connections; stage alignment alone therefore provided limited additional evidence about pathway ordering."
# 2026-12-13 (v126/nhan1213, release v1.2.7): the author decided on 12 December (decision 3) that D6 stands once in full in the RESULTS and the FULL abstract carries
# its short form; the D7 pair swapped its two sentences (decision 8, so the paragraph ends on the implication) and says "HF" for
# "heart-failure" (decision 4, the abbreviation pass).
_D6_SHORT = "In the CKM map, stage alignment was largely reproduced by randomised networks preserving each trait's connections."
_D7 = ("The genetic estimates do not quantify the benefit of weight reduction or the proportion of HF preventable through coronary treatment. "
       "These findings support investigating BMI-related HF pathways alongside coronary disease, with attention to differences between HF phenotypes.")
check(_SEC_SHIPPED["RESULTS"].count(_D6) == 1, f"author-decided D6 sentence is byte-identical, once, in the RESULTS (found {_SEC_SHIPPED['RESULTS'].count(_D6)})")
check(_SEC_SHIPPED["ABSTRACT"].count(_D6) == 0 and _SEC_SHIPPED["ABSTRACT"].count(_D6_SHORT) == 1, f"the FULL abstract carries the short form of D6 once and not the full sentence (short {_SEC_SHIPPED['ABSTRACT'].count(_D6_SHORT)}, full {_SEC_SHIPPED['ABSTRACT'].count(_D6)})")
check(_SEC_SHIPPED["DISCUSSION"].count(_D7) == 1, f"author-decided D7 Discussion pair is byte-identical, once, in DISCUSSION.md (found {_SEC_SHIPPED['DISCUSSION'].count(_D7)})")

# ---------- 7. RETIRED WORDING outside the Results (v4.8 A5.1rf, M4, 2026-10-26) ----------
# The A5.1r review retired wording in the Results; the legends, Table 1, the supplementary legends and methods, the STROBE rows and the workbook kept saying it, so the documents contradicted
# each other. scripts/lib_retired.py holds the narrow keys, the ENUMERATED scan set (14 prose surfaces, the graphical-abstract string file and the BUILT workbook, each asserted opened and
# non-empty) and the dated, shrink-only A5.2 allowance for the files the A5.2 prose pass rewrites. The workbook path is overridable only for the mutation ladder (CKM_QA_XLSX).
import lib_retired as _LR
_ret_xlsx = os.environ.get("CKM_QA_XLSX", __import__("lib_package").SUPP_TABLES_SRC)
_ret_texts = _LR.read_scan_set(FIG, _ret_xlsx)
# 2026-10-29 (v4.8 A5.3, B16): the 15 figure PDFs are a scan surface of their own (shared reader pdftext, which raises rather than returning empty; the count 15 is asserted; one dated, exact exemption: the MR-PRESSO
# 'distorted' category key of Figure 3c, lib_retired.ACCEPTED_FIGURE_PDF). Read from FIG, so a mutation copy of figures/ carries its own PDFs.
_ret_pdf, _ret_pdf_err = _LR.read_pdf_texts(FIG)
for _kid, _ok, _msg in _LR.check_retired(_ret_texts, pdf_texts=_ret_pdf, pdf_errors=_ret_pdf_err, fig_dir=FIG):
    check(_ok, _msg)

# ---------- 7b. 'PRESPECIFIED' RETIRED FROM THE NON-CHRONOLOGY SURFACES (v4.8 A5.3, B17, 2026-10-29) ----------
# Author decision 3 (A5.2r critical review): "prespecified" is removed from the cover letter, the Table 1 row label and the graphical abstract, and (A5.3 step 0) from the Results, the Discussion and the Figure 4 legend; "primary" or
# "planned" says which analysis is meant. The chronology stays where it is the record of what was planned when: the Methods, the Supplementary Information (SUPPL_*, the workbook, the supplementary figures, the source data) and the
# STROBE checklist, so those surfaces are allowed. No retired-phrase key exists for it (lib_retired.KEYS would also have to spare the Methods), so this is its own check: 11 markdown surfaces, the graphical-abstract string file
# and the 5 MAIN figure PDFs (Figures 1-4 and GraphicalAbstract.pdf: the files of the package folder 03_main_figures). TABLES.md is the generated source of Table 1. The check prints every surface it read and FAILS when a named
# one is missing, unreadable or below the lib_retired floor.
# 2026-10-29 (A5.3 step 3, V17 Lens B): FRONT_MATTER.md (title, keywords, Declarations) and ABBREVIATIONS.md, both rendered into the manuscript .docx, were in neither list; both are forbidden now, and every surface the scan
# reads (lib_retired's scan set and 15 figure PDFs, plus ABBREVIATIONS.md) must sit in exactly one of the two lists, so a new surface cannot fall between them. Markdown is read with HTML comments removed only (lib_retired.shipped_md
# also drops whole-line italic notes, which the manuscript's Tables loop would print). Soft hyphens are removed before matching, and any hyphen or dash (ASCII, U+2010-U+2014), markdown emphasis or white space between 'pre'
# and 'specif' is read, so 'pre-specified', a non-breaking hyphen, '*pre*specified' and a wrapped 'pre-<newline>specified' cannot pass. A5.3 step 3c (V18 F1): a RUN
# of those characters is read (and U+2212, U+200B, U+2060), so '**pre**specified' and '*pre*-specified', which the .docx renders as the word, cannot pass either.
# A5.3 step 3d (V19 F1): '\b' is no boundary between '_' and 'p', so the italic '_prespecified_' passed; the pattern now starts with a look-behind that treats '_'
# as a boundary. Before matching, _pre_norm removes every Unicode format character (category Cf: soft hyphen, zero-width space/joiners, word joiner, BOM)
# and reads every dash (category Pd, including the fullwidth and small hyphen-minus) as '-'.
_PRE_RX = re.compile(r"(?<![^\W_])pre[*_\s\-\u2212]*specif\w*", re.I)
_PRE_SURFACES = ["COVER_LETTER.md", "ABSTRACT.md", "INTRODUCTION.md", "RESULTS.md", "DISCUSSION.md", "CONCLUSIONS.md", "FIGURE_LEGENDS.md", "RESEARCH_INSIGHTS.md", "TABLES.md",
                 "FRONT_MATTER.md", "ABBREVIATIONS.md", "data/ga_strings.csv", "Figure1.pdf", "Figure2.pdf", "Figure3.pdf", "Figure4.pdf", "GraphicalAbstract.pdf"]
_PRE_ALLOWED = ["METHODS.md", "SUPPL_METHODS.md", "SUPPL_RESULTS.md", "SUPPL_FIGURES.md", "STROBE_MR_CHECKLIST.md", _LR.RET_XLSX] + [_n for _n in _LR.RET_PDF if _n.startswith("SupplFig")]
_pre_scan = [_n + ".md" for _n in _LR.RET_MD] + ["ABBREVIATIONS.md"] + list(_LR.RET_CSV) + [_LR.RET_XLSX] + list(_LR.RET_PDF)
_pre_part = sorted(set(_pre_scan) ^ (set(_PRE_SURFACES) | set(_PRE_ALLOWED))) + sorted(set(_PRE_SURFACES) & set(_PRE_ALLOWED))


def _pre_norm(s):
    import unicodedata
    return "".join("-" if unicodedata.category(c) == "Pd" else c for c in s if unicodedata.category(c) != "Cf")


def _pre_md(n):
    try:
        with open(os.path.join(FIG, n), encoding="utf-8") as fh:
            return re.sub(r"<!--.*?-->", "", fh.read(), flags=re.S).replace(_LR.NBSP, " ")
    except OSError:
        return None


_pre_read, _pre_bad, _pre_found = [], [], []
for _n in _PRE_SURFACES:
    _is_pdf = _n.endswith(".pdf")
    _tx = _ret_pdf.get(_n) if _is_pdf else (_pre_md(_n) if _n.endswith(".md") else _ret_texts.get(_n))
    _floor = _LR.RET_MIN_CHARS["pdf" if _is_pdf else ("csv" if _n.endswith(".csv") else "md")]
    if _tx is None:
        _pre_bad.append(f"{_n} was not opened ({_ret_pdf_err.get(_n, 'missing') if _is_pdf else 'missing'})")
    elif len(_tx.strip()) < _floor:
        _pre_bad.append(f"{_n} read {len(_tx.strip())} characters (floor {_floor}): the reader is blind")
    else:
        _h = _PRE_RX.findall(_pre_norm(_tx))
        _pre_read.append(f"{_n} {len(_tx.strip())}c/{len(_h)}")
        if _h:
            _pre_found.append(f"{_n}: {sorted({x.lower() for x in _h})} x{len(_h)}")
print(f"'prespecified' retired: {len(_pre_read)} of {len(_PRE_SURFACES)} named surfaces read (chars/hits): " + "; ".join(_pre_read), flush=True)
check(not _pre_bad and not _pre_found and not _pre_part and len(_pre_read) == len(_PRE_SURFACES) == 17,
      f"'prespecified' retired (author decision 3) from the {len(_PRE_SURFACES)} non-chronology surfaces (cover letter, abstract, introduction, results, discussion, conclusions, main figure legends, Research Insights, Table 1, "
      f"front matter and Declarations, abbreviations, graphical-abstract strings, the 5 main figure PDFs); allowed in METHODS, SUPPL_*, STROBE_MR_CHECKLIST, the workbook, the supplementary figures and the source data; "
      f"{len(_pre_read)} surfaces read"
      + (f" -- FOUND {'; '.join(_pre_found)}" if _pre_found else "") + (f" -- UNREAD {'; '.join(_pre_bad)}" if _pre_bad else "")
      + (f" -- NOT PARTITIONED (in neither or both lists) {_pre_part}" if _pre_part else ""))

# ---------- 8. PRIOR-WORK NUMBERS (v4.8 A5.3, B16, 2026-10-29) ----------
# The claims printed for Shah 2020, Lumbers 2020, Mordi 2021, Liao 2026 and Sharma and Levin 2026 (Results, Discussion, the Figure 4 legend and every other prose surface of the scan set; Figure 4a's data) are built by
# scripts/lib_prior_work.py from figures/data/fig4_comparators.csv and the recorded constants, and each must appear once; every other decimal or percentage in a sentence naming one of the studies must match a value in
# one pool shared by the five studies and Figure 4a, so attribution is checked for the printed claims only (A5.3 step 3, 2026-10-29: this comment used to say every number equals its own study's source).
import lib_prior_work as _PW
for _ok, _msg in _PW.check_prior_work(_ret_texts, FIG):
    check(_ok, _msg)

# ---------- 8b. NUMBERS ADDED 2026-12-15 (review1215; independent check V7, MAJOR 3) ----------
# Every new number of the instrument-pool refit, the covariance sweep, Steiger and the Lumbers attenuation is derived by
# scripts/lib_refit_numbers.py from the file that produces it and must appear exactly once, as printed, on its surface.
import lib_refit_numbers as _RN
for _ok, _msg in _RN.check_refit_numbers(FIG):
    check(_ok, _msg)

# 2026-10-27 (v4.8 A5.2, B14a): SURFACE-COMPLETE sweep of the T2D conditional P (author decision D9, single form). Every shipped prose surface of the retired-phrase scan set (14 markdown files plus RESEARCH_INSIGHTS, the unshipped CAP abstract
# included) is searched for the sentence form 'accounting for BMI and CAD (... *P* = x' and EVERY x must equal the normal-theory value derived from mvmr_robust_v48.csv (so the retired t-based 0.41 is refused wherever
# it appears), and the surfaces that print it must be exactly the five known (a new surface printing the P fails until it is read and added here). Derived, never typed: the expected value is _P_T2D_N.
_t2d_rx = re.compile(r"accounting for BMI and CAD\s*\([^()]*?\*P\* = ([0-9.]+)")
_t2d_hits = {}
for _n, _tx in _ret_texts.items():
    if _n.endswith(".md"):
        _vals = _t2d_rx.findall(_tx)
        if _vals:
            _t2d_hits[_n] = _vals
_t2d_exp = f"{_P_T2D_N:.2f}"
_t2d_wrong = {n: v for n, v in _t2d_hits.items() if any(x != _t2d_exp for x in v)}
check(not _t2d_wrong, f"every printed T2D conditional P ('accounting for BMI and CAD (... *P* = x') equals the derived normal-theory value {_t2d_exp}" + (f" -- WRONG {_t2d_wrong}" if _t2d_wrong else ""))
_t2d_surf = {"ABSTRACT.md": 2, "COVER_LETTER.md": 1, "DISCUSSION.md": 1, "RESULTS.md": 1}
check({n: len(v) for n, v in _t2d_hits.items()} == _t2d_surf, f"the T2D conditional P is printed on exactly the surfaces {_t2d_surf} (Abstract: full block and CAP variant); found {({n: len(v) for n, v in _t2d_hits.items()})}")

# ---------- report ----------
print(f"\n===== QA RESULTS: {len(oks)} PASS, {len(fails)} FAIL, {len(warns)} WARN =====\n")
if fails:
    print("FAILURES:")
    for f in fails: print("  ✗", f)
if warns:
    print("\nWARNINGS:")
    for w in warns: print("  !", w)
print(f"\n(passed {len(oks)} checks)")

# This script had no exit code at all, so verify_all.py had only a substring to go on - and
# "0 FAIL" is a substring of "10 FAIL". The verdict is in the return code now as well.
sys.exit(1 if fails else 0)
