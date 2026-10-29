# -*- coding: utf-8 -*-
"""Step 88 (v4.8 A2, task S-A.2): zero-overlap East Asian SBP->CKD against Zheng 2022 and Clarke 2023, and our European
SBP->CKD against Zheng's European rows. POST HOC. Spec: results/v48/renal_prior_comparison_SPEC.txt (written first).
(The task text named this step 85; 85 was taken by the staging script before this file was created. 2026-10-21 (v4.8 A2f): that
script is now 89_staging_degree_bounds.py, because 85 was also used by 85_wm_egfr_v48.R.)

Known answers first (raise on failure): per-SNP IVW of our zero-overlap and European SBP->CKD (Python stack, lib_tsmr_py)
against the shipped tables; renal_interaction.csv EAS_ZERO z; the refute_plan_v2 Zheng numbers (checks_out.txt).
Added after the spec (see its DEVIATIONS): a precision-plausibility diagnostic for each prior row, and a log-odds
conversion of the J-Kidney-Biobank/ToMMo row, whose GWAS used BOLT-LMM, a linear mixed model (Zheng Supplementary Note S2).
No equivalence claims.

2026-10-21 (v4.8 A2f): re-run under spec amendment A2f-2 (appended to the spec before this run, with a dated correction).
  - The E-data extraction results/v48/renal_priors_extracted.csv is now REQUIRED, and its six Zheng SBP->CKD IVW rows must equal
    the supplement cells (check RPC-E1). The A2 version printed "cross-checked" without checking.
  - Clarke 2023: the genetic estimate (1,598 events, per 10 mmHg) is selected explicitly and its per-SD row checked (RPC-C1).
    The A2 loop kept the LAST row whose study named Clarke, which is the observational Cox estimate (3,730 events).
  - R2: the reading of S11 as linear-scale is tested across every exposure of the S11 table, not one row.
  - R1: the European SBP->CKD estimate is reconstructed against Zheng's CKDGen row (S8) from Zheng's own instruments (Table S2),
    the CKDGen file our estimate used, and Evangelou 2018 (known answers RPC-K1, RPC-K2, RPC-K3, RPC-Z0).
  Writes results/v48/renal_prior_comparison_v48.csv/.txt and renal_eur_sbp_ckd_snps_v48.csv. The A2 outputs
  (renal_prior_comparison.csv/.txt) are left as the record of the first run.
2026-10-23 (v4.8 A3.6): LABEL ONLY. Every 'Zheng 2021' this script prints is now 'Zheng 2022', the issue year adjudicated in REFERENCES_MASTER.md
  (a spec note was appended first; the run was repeated WITHOUT CKM_SPEC_ACK, because lib_spec did not require one (the spec had only grown), and the ledger line records acked=false;
  values byte-identical, checked against the copies of the old outputs). A3.7 (2026-10-23): this sentence said the run used CKM_SPEC_ACK; it did not. Comment only.
  None of the relabelled cells is copied from renal_priors_extracted.csv (script 90's output, not re-run, still labelled 2021); they are this script's own strings.
  Test overrides (environment, used only on copies by tools/mutate_a2f2.py): CKM_RPC_EDATA, CKM_RPC_CKDGEN, CKM_RPC_EVANGELOU,
  CKM_RPC_YENGO, CKM_RPC_OUTDIR (and lib_spec's CKM_SPEC_LEDGER).
Run: python -I -X utf8 88_renal_prior_comparison.py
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

import csv, gzip, io, math, os, re, sys, zipfile

BASE = P4_BASE
PLAN = os.path.join(P4_ROOT, "v4.8_planning")
ROOT = CKM_ROOT
RES = os.path.join(BASE, "results"); V48 = os.path.join(RES, "v48"); DATA = os.path.join(BASE, "data")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_tsmr_py as L  # noqa: E402

ZIP = os.path.join(PLAN, "scratch", "lit_C6", "supp_zheng", "supp.zip")
# 2026-10-21 (v4.8 A2f): inputs and outputs may be redirected to copies for the check ladder; a real run sets none of these.
EDATA = os.environ.get("CKM_RPC_EDATA") or os.path.join(V48, "renal_priors_extracted.csv")
CKDGEN = os.environ.get("CKM_RPC_CKDGEN") or os.path.join(ROOT, "paper 6", "analysis", "data", "outcomes", "CKD_GCST008065.txt.gz")
EVANG = os.environ.get("CKM_RPC_EVANGELOU") or os.path.join(DATA, "raw", "SBP_Evangelou2018_EUR.txt.gz")
YENGO = os.environ.get("CKM_RPC_YENGO") or os.path.join(DATA, "raw", "BMI_Yengo2018_EUR.txt.gz")
OUTD = os.environ.get("CKM_RPC_OUTDIR") or V48
OUT_CSV = os.path.join(OUTD, "renal_prior_comparison_v48.csv"); OUT_TXT = os.path.join(OUTD, "renal_prior_comparison_v48.txt")
OUT_SNP = os.path.join(OUTD, "renal_eur_sbp_ckd_snps_v48.csv")
SWEEP = (15.0, 17.0, 19.3, 21.0, 23.0)
SEED = 20261021
LOG, ROWS = [], []


def say(s=""):
    LOG.append(s); print(s, flush=True)


def fail(cid, msg):
    """A named refusal: the check id leads the message so the check ladder can tell which check fired."""
    raise RuntimeError(f"[{cid}] {msg}")

# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/renal_prior_comparison_SPEC.txt"], outputs=[OUT_CSV, OUT_TXT, OUT_SNP], log=say)


def p2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def zt(b1, s1, b2, s2):
    z = (b1 - b2) / math.sqrt(s1 ** 2 + s2 ** 2)
    return z, p2(z)


def fe(ests):
    w = [1 / s ** 2 for _, s in ests]
    b = sum(wi * bi for wi, (bi, _) in zip(w, ests)) / sum(w)
    se = math.sqrt(1 / sum(w))
    Q = sum(wi * (bi - b) ** 2 for wi, (bi, _) in zip(w, ests))
    df = len(ests) - 1
    I2 = max(0.0, (Q - df) / Q) if Q > 0 else 0.0
    from scipy.stats import chi2
    return dict(b=b, se=se, Q=Q, df=df, Qp=chi2.sf(Q, df), I2=I2, w=w)


def dl(ests):
    f = fe(ests); w = f["w"]
    c = sum(w) - sum(wi ** 2 for wi in w) / sum(w)
    tau2 = max(0.0, (f["Q"] - f["df"]) / c)
    ws = [1 / (s ** 2 + tau2) for _, s in ests]
    b = sum(wi * bi for wi, (bi, _) in zip(ws, ests)) / sum(ws)
    return dict(b=b, se=math.sqrt(1 / sum(ws)), tau2=tau2)


def est_row(key, source, cohort, definition, cases, ctrls, nsnp, b, se, units, instruments, overlap, provenance, note=""):
    ROWS.append(dict(kind="estimate", key=key, source=source, cohort=cohort, outcome_definition=definition, cases=cases,
                     controls=ctrls, nsnp=nsnp, b=f"{b:.6g}" if b is not None else "NA",
                     se=f"{se:.6g}" if se is not None else "NA",
                     or_95ci=(f"{math.exp(b):.3f} ({math.exp(b-1.96*se):.3f}-{math.exp(b+1.96*se):.3f})" if b is not None else "NA"),
                     units=units, instruments=instruments, overlap=overlap, provenance=provenance,
                     comparison="", z="", p="", Q="", df="", Q_p="", I2="", sweep_sd_mmHg="", note=note))


def cmp_row(key, comparison, z=None, p=None, b=None, se=None, Q=None, df=None, Qp=None, I2=None, sweep="", note=""):
    ROWS.append(dict(kind="comparison", key=key, source="", cohort="", outcome_definition="", cases="", controls="", nsnp="",
                     b="" if b is None else f"{b:.6g}", se="" if se is None else f"{se:.6g}", or_95ci="", units="",
                     instruments="", overlap="", provenance="", comparison=comparison,
                     z="" if z is None else f"{z:.4f}", p="" if p is None else f"{p:.3g}", Q="" if Q is None else f"{Q:.4f}",
                     df="" if df is None else str(df), Q_p="" if Qp is None else f"{Qp:.3g}", I2="" if I2 is None else f"{I2:.3f}",
                     sweep_sd_mmHg=sweep, note=note))


say("=== Step 88: SBP -> CKD, ours against Zheng 2022 / Clarke 2023 (POST HOC; spec results/v48/renal_prior_comparison_SPEC.txt,"
    " amendment A2f-2) ===")
say("")

# ---------------------------------------------------------------- 1. ours, re-derived per SNP (known answer)
def shipped(fn, e, o):
    with io.open(os.path.join(RES, fn), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["exposure"] == e and r["outcome"] == o:
                return r
    raise KeyError(f"{fn}: {e}->{o} not found")


say("--- 1. Known answers: our estimates re-derived from per-SNP data (Python stack) ---")
dz = L.load_pair(os.path.join(DATA, "instruments", "SBP.eas.clumped.tsv"),
                 os.path.join(DATA, "harmonised_crosscohort", "BBJ_SBP__TPMI_CKD.outcome.tsv"))
iz = L.ivw(dz); sz = shipped("network_crosscohort_bbj_tpmi.csv", "SBP", "CKD")
de = L.load_pair(os.path.join(DATA, "instruments", "SBP.clumped.tsv"), os.path.join(DATA, "harmonised_ckd", "SBP__CKD.outcome.tsv"))
ie = L.ivw(de); se_ = shipped("network_ckd.csv", "SBP", "CKD")
for lab, mine, sh in (("zero-overlap BBJ->TPMI", iz, sz), ("European CKDGen", ie, se_)):
    if mine["nsnp"] != int(float(sh["nsnp"])) or abs(mine["b"] - float(sh["ivw_b"])) > 1e-8 or abs(mine["se"] - float(sh["ivw_se"])) > 1e-8:
        raise AssertionError(f"known answer FAILED ({lab}): {mine} vs shipped {sh['nsnp']} {sh['ivw_b']} {sh['ivw_se']}")
    say(f"  {lab:24s} n={mine['nsnp']:3d} IVW {mine['b']:+.6f} ({mine['se']:.6f}) == shipped; Q {mine['Q']:.2f} on {mine['Q_df']} df")
rc = {r["source"]: r for r in csv.DictReader(io.open(os.path.join(RES, "renal_contrast.csv"), encoding="utf-8")) if r["exposure"] == "SBP"}
assert abs(float(rc["EAS_ZERO"]["b_perSD"]) - iz["b"]) < 1e-6 and abs(float(rc["EUR"]["b_native"]) - ie["b"]) < 1e-6
ri = {r["comparator"]: r for r in csv.DictReader(io.open(os.path.join(RES, "renal_interaction.csv"), encoding="utf-8")) if r["exposure"] == "SBP"}
m = re.search(r"^SD_SBP\s*=\s*([\d.]+)", io.open(os.path.join(BASE, "scripts", "14_standardise.py"), encoding="utf-8").read(), flags=re.M)
SD0 = float(m.group(1)); assert SD0 == 19.3, SD0
zi, _ = zt(ie["b"] * SD0, ie["se"] * SD0, iz["b"], iz["se"])
assert abs(zi - float(ri["EAS_ZERO"]["z"])) < 1e-3, (zi, ri["EAS_ZERO"]["z"])
say(f"  renal_interaction EAS_ZERO z {zi:.4f} == shipped {ri['EAS_ZERO']['z']}; SD_SBP {SD0} read from 14_standardise.py")
B0, S0 = iz["b"], iz["se"]
# 2026-10-21 (v4.8 A2f): RPC-K1, the other two estimators and Q of our European row against network_ckd.csv.
import numpy as np  # noqa: E402
eg_e = L.egger(de); wm_e = L.weighted_median(de, np.random.default_rng(SEED))
for nm, mine, ref, tol in (("Egger b", eg_e["b"], float(se_["egger_b"]), 1e-6), ("weighted-median b", wm_e["b"], float(se_["wm_b"]), 1e-6),
                           ("Q", ie["Q"], float(se_["Q"]), 1e-4)):
    if abs(mine - ref) > tol:
        fail("RPC-K1", f"European SBP->CKD {nm} {mine!r} differs from network_ckd.csv {ref!r} (tolerance {tol})")
say(f"  [RPC-K1] European Egger {eg_e['b']:+.6f}, weighted median {wm_e['b']:+.6f}, Q {ie['Q']:.2f} == network_ckd.csv")
# TPMI CKD counts from the shipped contrast table
est_row("ours_EAS_ZERO", "this study", "BBJ SBP instruments -> TPMI (zero overlap)", "PheCode 585.3 (hospital-coded)", "25,906",
        "294,706", iz["nsnp"], B0, S0, "log-odds per SD SBP (BBJ, Kanai 2018, rank-inverse-normal)", "Biobank Japan SBP (Kanai 2018)",
        "none (Japanese instruments, Taiwanese outcome)", "re-derived per SNP == network_crosscohort_bbj_tpmi.csv")
for k, lab in (("EAS_TPMI", "TPMI, within-cohort"), ("EAS_BBJ", "Biobank Japan (Sakaue 2021)")):
    r = rc[k]
    est_row("ours_" + k, "this study", lab, r["outcome_definition"], r["cases"], "", r["nsnp"], float(r["b_perSD"]),
            float(r["se_perSD"]), "log-odds per SD SBP", "TPMI SBP" if k == "EAS_TPMI" else "Biobank Japan SBP (Kanai 2018)",
            "complete (one-sample)" if k == "EAS_TPMI" else "within Biobank Japan", "renal_contrast.csv (context only)")
est_row("ours_EUR", "this study", "CKDGen (Wuttke 2019)", "eGFR < 60", "41,395", "439,303", ie["nsnp"], ie["b"], ie["se"],
        "log-odds per mmHg SBP (x SD for per-SD rows)", "ICBP + UK Biobank SBP (Evangelou 2018)", "small (CKDGen without UK Biobank)",
        "re-derived per SNP == network_ckd.csv")
say("  PASS")
say("")

# ---------------------------------------------------------------- 2. prior estimates
say("--- 2. Prior estimates ---")
ZT = {"S7": ("TableS7.MR-UKBB", "CKD-UKBB"), "S8": ("TableS8.MR-CKDGen", "CKD-CKDGen"), "S9": ("TableS9.MR-HUNT", "CKD-HUNT"),
      "S10A": ("TableS10.MR-BBJ", "CKD-BBJ"), "S11": ("TableS11.MR-JKB-ToMMo", "CKD-J-Kidney-Biobank/ToMMo"),
      "S12": ("TableS12.MR-CKB", "CKD-CKB")}
import openpyxl  # noqa: E402
outer = zipfile.ZipFile(ZIP)
inner = zipfile.ZipFile(io.BytesIO(outer.read("dyab203_supplementary_data.zip")))
wb = openpyxl.load_workbook(io.BytesIO(inner.read("ije-2021-06-0996-File008.xlsx")), read_only=True, data_only=True)
Z = {}
for tab, (sh, outc) in ZT.items():
    hits = [(i, r) for i, r in enumerate(wb[sh].iter_rows(values_only=True), start=1)
            if r and r[0] == "Systolic blood pressure" and r[1] == outc and r[2] == "Inverse variance weighted"]
    if len(hits) != 1:
        raise AssertionError(f"Zheng {tab}: expected one SBP IVW row, found {len(hits)}")
    i, r = hits[0]
    Z[tab] = dict(row=i, nsnp=int(r[3]), b=float(r[4]), se=float(r[5]), p=float(r[6]), Q=float(r[7]), Qdf=int(r[8]))
say("  Zheng 2022 cells (supplement on disk): " + "; ".join(f"{t} row {v['row']}: {v['b']:+.4f} ({v['se']:.4f}), n={v['nsnp']}"
                                                          for t, v in Z.items()))
# 2026-10-21 (v4.8 A2f): the E-data extraction is required and checked cell by cell (RPC-E1); Clarke is selected explicitly (RPC-C1).
if not os.path.exists(EDATA):
    fail("RPC-E1", f"{EDATA} is missing; amendment A2f-2 requires the E-data extraction")
with io.open(EDATA, encoding="utf-8") as f:
    ed = list(csv.DictReader(f))
NEED = ("study", "table", "outcome_cohort", "exposure", "exposure_unit", "outcome", "method", "n_snp", "beta", "se", "cases", "OR", "OR_lo", "OR_hi")
if len(ed) < 100 or any(c not in ed[0] for c in NEED):
    fail("RPC-E1", f"{EDATA}: {len(ed)} rows, columns {list(ed[0].keys()) if ed else []} (need >= 100 rows and {NEED})")
ELAB = {"S7": "S7A", "S8": "S8A", "S9": "S9A", "S10A": "S10A", "S11": "S11", "S12": "S12"}
for t, lab in ELAB.items():
    want = f"Table {lab} row {Z[t]['row']}"
    hits = [r for r in ed if r["table"] == want and r["exposure"] == "SBP" and r["outcome"] == "CKD"
            and r["method"] == "Inverse variance weighted"]
    if len(hits) != 1:
        fail("RPC-E1", f"E-data has {len(hits)} rows for '{want}' (SBP -> CKD, IVW); expected exactly one")
    h = hits[0]
    bad = []
    if int(h["n_snp"]) != Z[t]["nsnp"]:
        bad.append(f"n_snp {h['n_snp']} vs {Z[t]['nsnp']}")
    for c, k in (("beta", "b"), ("se", "se")):
        if abs(float(h[c]) - Z[t][k]) > 1e-9 * max(1.0, abs(Z[t][k])):
            bad.append(f"{c} {h[c]} vs {Z[t][k]!r}")
    if bad:
        fail("RPC-E1", f"E-data '{want}' differs from the supplement cell: " + "; ".join(bad))
say(f"  [RPC-E1] E-data extraction ({len(ed)} rows): the six Zheng SBP->CKD IVW rows equal the supplement cells")
PROV = "Zheng 2022 supplement File008 (on disk); equal, cell by cell, to the E-data extraction results/v48/renal_priors_extracted.csv"
cl = [r for r in ed if "Clarke" in r["study"] and r["exposure"].startswith("SBP (GRS-SBP") and r["outcome"] == "CKD"]
c10 = [r for r in cl if r["cases"] == "1598" and r["exposure_unit"].startswith("per 10 mmHg")]
csd = [r for r in cl if r["cases"] == "1598" and r["exposure_unit"].startswith("per 1 SD")]
c10n = [r for r in cl if r["cases"] == "806" and r["exposure_unit"].startswith("per 10 mmHg")]
if not (len(c10) == len(csd) == len(c10n) == 1):
    fail("RPC-C1", f"Clarke genetic rows: {len(c10)} per-10-mmHg (1,598 events), {len(csd)} per-SD, {len(c10n)} per-10-mmHg (806); "
                   "expected exactly one of each")
CB10, CS10 = float(c10[0]["beta"]), float(c10[0]["se"])
CB10n, CS10n = float(c10n[0]["beta"]), float(c10n[0]["se"])
if abs(float(csd[0]["beta"]) - CB10 * 2.13) > 1e-9 or abs(float(csd[0]["se"]) - CS10 * 2.13) > 1e-9:
    fail("RPC-C1", f"Clarke per-SD row ({csd[0]['beta']}, {csd[0]['se']}) is not the per-10-mmHg row x 2.13 ({CB10 * 2.13!r}, {CS10 * 2.13!r})")
for r, b, s in ((c10[0], CB10, CS10), (c10n[0], CB10n, CS10n)):    # b and se must re-print the hazard ratio and interval they came from
    hr = (math.exp(b), math.exp(b - 1.959964 * s), math.exp(b + 1.959964 * s))
    if any(abs(x - float(y)) > 0.0051 for x, y in zip(hr, (r["OR"], r["OR_lo"], r["OR_hi"]))):
        fail("RPC-C1", f"Clarke row ({r['cases']} events): b {b}, se {s} re-print HR {hr}, not the printed {r['OR']} ({r['OR_lo']}-{r['OR_hi']})")
CLARKE_SD = 21.3   # Clarke 2023 Table S5 (CKB SBP SD), as used by the E-data extraction
say(f"  [RPC-C1] Clarke 2023 genetic CKD row: HR {c10[0]['OR']} ({c10[0]['OR_lo']}-{c10[0]['OR_hi']}) per 10 mmHg, 1,598 events -> "
    f"log HR {CB10:+.4f} ({CS10:.4f}); per {CLARKE_SD} mmHg {CB10 * CLARKE_SD / 10:+.4f} ({CS10 * CLARKE_SD / 10:.4f})")
# Gate C: the refute_plan_v2 numbers must reproduce from these cells
ck = io.open(os.path.join(PLAN, "scratch", "refute_plan_v2", "checks_out.txt"), encoding="utf-8").read()
mm = re.search(r"Zheng EAS SBP->CKD FE pool ([-\d.]+) \(SE ([\d.]+)\); Q=([\d.]+) on 2 df", ck)
assert mm, "refute_plan_v2 pool line not found"
eas_raw = [(Z[t]["b"], Z[t]["se"]) for t in ("S10A", "S11", "S12")]
fr = fe(eas_raw)
assert (f"{fr['b']:.4f}", f"{fr['se']:.4f}", f"{fr['Q']:.2f}") == (mm.group(1), mm.group(2), mm.group(3)), (fr, mm.groups())
for lab, t in (("BBJ", "S10A"), ("JKB_ToMMo", "S11"), ("CKB", "S12")):
    m2 = re.search(r"ours vs " + lab + r": z=([+-][\d.]+)", ck); assert m2, lab
    assert f"{zt(B0, S0, Z[t]['b'], Z[t]['se'])[0]:+.2f}" == m2.group(1), (lab, m2.group(1))
m2 = re.search(r"ours vs pool: z=([+-][\d.]+)", ck)
assert f"{zt(B0, S0, fr['b'], fr['se'])[0]:+.2f}" == m2.group(1)
say(f"  known answer: refute_plan_v2 pool {fr['b']:+.4f} ({fr['se']:.4f}), Q {fr['Q']:.2f}, and the four z values reproduce. PASS")

ZMETA = {"S10A": ("Biobank Japan", "eGFR < 60", "8,586", "133,808", "within Biobank Japan (Takeuchi instruments include BBJ)"),
         "S11": ("J-Kidney-Biobank/ToMMo", "eGFR < 60 and/or urine abnormality", "4,046", "9,423", "none stated"),
         "S12": ("China Kadoorie Biobank", "ICD-10 N18", "461", "94,887", "none (Japanese-derived instruments, Chinese outcome)"),
         "S7": ("UK Biobank", "ICD-10 N18", "6,985", "454,323", "complete (UK Biobank instruments and outcome)"),
         "S8": ("CKDGen (Wuttke 2019)", "eGFR < 60", "41,395", "439,303", "small (UK Biobank instruments; CKDGen outcome)"),
         "S9": ("HUNT", "ICD-10 N18", "3,292", "64,476", "none")}
GWAS_MODEL = {"S10A": "not stated in Note S2", "S11": "BOLT-LMM linear mixed model on the binary outcome (Note S2): appears to be on the risk-difference scale",
              "S12": "SAIGE (log-odds)", "S7": "BOLT-LMM linear mixed model (Note S2); size implies conversion to log-odds",
              "S8": "CKDGen logistic meta-analysis (log-odds)",
              "S9": "logistic, then 'standardized to SD units' (Note S2): not log-odds"}
for t, (coh, dfn, ca, co, ov) in ZMETA.items():
    v = Z[t]; anc = "East Asian" if t in ("S10A", "S11", "S12") else "European"
    est_row(f"zheng_{t}", f"Zheng 2022 Table {t}", coh, dfn, ca, co, v["nsnp"], v["b"], v["se"],
            f"per SD SBP ({'Takeuchi 2018 Japanese GWAS' if anc == 'East Asian' else 'UK Biobank'}; Zheng S1 unit 'SD'); outcome model: {GWAS_MODEL[t]}",
            "Takeuchi 2018 (Japanese)" if anc == "East Asian" else "UK Biobank (MRC-IEU)", ov, PROV)
CDEF = ("broad ICD-10 composite incl. diabetic and hypertensive renal disease (I12-I13), N18-N19 (Clarke Table S2); first event")
est_row("clarke_2023_per10", "Clarke 2023 (Hypertension 80:566), Figure 5", "China Kadoorie Biobank", CDEF, "1,598", "case-cohort (86,060 genotyped)",
        "460", CB10, CS10, "log HR per 10 mmHg genetically predicted SBP", "GRS-SBP (460 Evangelou 2018 variants, European weights)", "none",
        "E-data extraction (HR and 95% CI read from Clarke Figure 5)", note="hazard ratio, not odds ratio (rare outcome)")
est_row("clarke_2023", "Clarke 2023, per SD", "China Kadoorie Biobank", CDEF, "1,598", "case-cohort (86,060 genotyped)", "460",
        CB10 * CLARKE_SD / 10, CS10 * CLARKE_SD / 10, f"log HR per SD SBP (SD {CLARKE_SD} mmHg, Clarke Table S5; conversion post hoc)",
        "GRS-SBP (460 Evangelou 2018 variants, European weights)", "none", "E-data extraction; per-SD row checked (RPC-C1)",
        note="not pooled with Zheng S12 (same cohort, overlapping participants)")
est_row("clarke_2023_noCVD", "Clarke 2023, per SD, no prior CVD", "China Kadoorie Biobank", CDEF, "806", "case-cohort", "460",
        CB10n * CLARKE_SD / 10, CS10n * CLARKE_SD / 10, f"log HR per SD SBP (SD {CLARKE_SD} mmHg)", "GRS-SBP (460 variants)", "none",
        "E-data extraction", note="reported as an estimate only (spec R3)")
say("")

# ---------------------------------------------------------------- 3. precision-plausibility diagnostic (added; see DEVIATIONS)
say("--- 3. Precision plausibility: reported SE vs the SE expected from the outcome's case count (same-ancestry log-odds reference) ---")
say("  expected SE_k = SE_ref,FE x sqrt(I_ref / I_k) x sqrt(max(1, Q_k/df_k)),  I = sum over studies of N phi (1 - phi)")
def info(*parts):
    return sum(ca * (1 - ca / (ca + co)) for ca, co in parts)
INFO = {"S10A": info((8586, 133808)), "S11": info((382, 3471), (3664, 5952)), "S12": info((461, 94887)),
        "S7": info((6985, 454323)), "S8": info((41395, 439303)), "S9": info((3292, 64476))}
REF = {"East Asian": "S12", "European": "S8"}   # documented log-odds models (SAIGE; CKDGen logistic)
DIAG = {}
for t in INFO:
    anc = "East Asian" if t in ("S10A", "S11", "S12") else "European"
    ref = Z[REF[anc]]
    se_ref_fe = ref["se"] / math.sqrt(max(1.0, ref["Q"] / ref["Qdf"]))
    exp_se = se_ref_fe * math.sqrt(INFO[REF[anc]] / INFO[t]) * math.sqrt(max(1.0, Z[t]["Q"] / Z[t]["Qdf"]))
    DIAG[t] = Z[t]["se"] / exp_se
    flag = "PLAUSIBLE" if 0.5 <= DIAG[t] <= 2.0 else "IMPLAUSIBLE for log-odds"
    say(f"  {t:4s} reported {Z[t]['se']:.4f}, expected {exp_se:.4f} (ref {REF[anc]}) -> ratio {DIAG[t]:.2f}  {flag}")
    cmp_row(f"diag_{t}", f"precision plausibility of Zheng {t} (reported/expected SE; ref {REF[anc]})", b=DIAG[t],
            note=f"{flag}; {GWAS_MODEL[t]}")
# the same formula on our own zero-overlap row (absolute, from instrument R^2) as a check of the diagnostic itself
R2 = sum(2 * r["eafx"] * (1 - r["eafx"]) * r["bx"] ** 2 for r in dz)
exp0 = 1 / math.sqrt(R2 * info((25906, 294706))) * math.sqrt(max(1.0, iz["Q"] / iz["Q_df"]))
say(f"  check on our zero-overlap row: R2 {R2:.4f}, expected SE {exp0:.4f} vs reported {S0:.4f} (ratio {S0/exp0:.2f})")
cmp_row("diag_ours", "precision plausibility of our zero-overlap row (absolute, from instrument R2)", b=S0 / exp0,
        note=f"R2 = {R2:.4f} from 21 BBJ SBP instruments; validates the diagnostic on a SAIGE log-odds row")
assert 0.5 <= S0 / exp0 <= 2.0, "diagnostic fails on our own log-odds row: the formula, not Zheng, would be wrong"
# J-Kidney-Biobank/ToMMo on the log-odds scale: linear-model beta ~ log-OR x phi(1-phi); METAL FE of two linear betas
# => pooled factor = sum N / sum (N / phi(1-phi)) under a common log-OR (derivation in a2_sA.md)
parts = ((382, 3471), (3664, 5952))
fac = sum(ca + co for ca, co in parts) / sum((ca + co) / ((ca / (ca + co)) * (1 - ca / (ca + co))) for ca, co in parts)
facs = {"pooled (METAL weights, common log-OR)": fac,
        "J-Kidney-Biobank case fraction only": (382 / 3853) * (1 - 382 / 3853),
        "ToMMo case fraction only": (3664 / 9616) * (1 - 3664 / 9616)}
JKB = {}
for lab, f_ in facs.items():
    JKB[lab] = (Z["S11"]["b"] / f_, Z["S11"]["se"] / f_)
    say(f"  S11 on log-odds, divisor {f_:.4f} ({lab}): {JKB[lab][0]:+.4f} ({JKB[lab][1]:.4f})")
bj, sj = JKB["pooled (METAL weights, common log-OR)"]
ref = Z["S12"]; se_ref_fe = ref["se"] / math.sqrt(max(1.0, ref["Q"] / ref["Qdf"]))
expj = se_ref_fe * math.sqrt(INFO["S12"] / INFO["S11"]) * math.sqrt(max(1.0, Z["S11"]["Q"] / Z["S11"]["Qdf"]))
say(f"  converted S11 SE {sj:.4f} vs expected {expj:.4f} -> ratio {sj/expj:.2f} (raw ratio {DIAG['S11']:.2f})")
est_row("zheng_S11_logodds", "Zheng 2022 Table S11, converted", "J-Kidney-Biobank/ToMMo", "eGFR < 60 and/or urine abnormality",
        "4,046", "9,423", Z["S11"]["nsnp"], bj, sj, f"log-odds per SD SBP (linear-model beta / {fac:.4f})", "Takeuchi 2018 (Japanese)",
        "none stated", PROV + "; conversion by this script (assumption: S11 appears to be on the linear scale)",
        note=f"precision ratio after conversion {sj/expj:.2f}; divisor range {min(facs.values()):.3f}-{max(facs.values()):.3f}")

# 2026-10-21 (v4.8 A2f): R2, the same diagnostic for EVERY exposure of the S11 table (spec amendment A2f-2), against two references.
say("  R2: the S11 precision ratio for every exposure with an IVW CKD row in S10A, S11 and S12 (a whole-table scale test)")
def ivw_block(sheet, outc):
    out = {}
    for i, r in enumerate(wb[sheet].iter_rows(values_only=True), start=1):
        if r and r[1] == outc and r[2] == "Inverse variance weighted" and isinstance(r[4], (int, float)) and isinstance(r[5], (int, float)):
            q = (float(r[7]), float(r[8])) if isinstance(r[7], (int, float)) and isinstance(r[8], (int, float)) and r[8] > 0 else None
            out.setdefault(r[0], []).append(dict(row=i, nsnp=r[3], b=float(r[4]), se=float(r[5]), Q=q))
    return {k: v[0] for k, v in out.items() if len(v) == 1}
TB = {t: ivw_block(*ZT[t]) for t in ("S10A", "S11", "S12")}
het = lambda d: math.sqrt(max(1.0, d["Q"][0] / d["Q"][1])) if d["Q"] else 1.0
common = sorted(set(TB["S10A"]) & set(TB["S11"]) & set(TB["S12"]))
if len(common) < 8 or "Systolic blood pressure" not in common:
    fail("RPC-R2", f"only {len(common)} exposures common to S10A/S11/S12 (expected >= 8 incl. SBP): the table reader is blind")
R2T = []
for ex in common:
    s11 = TB["S11"][ex]; rat = {}
    for refk in ("S10A", "S12"):
        rr = TB[refk][ex]
        e_se = rr["se"] / het(rr) * math.sqrt(INFO[refk] / INFO["S11"]) * het(s11)
        rat[refk] = s11["se"] / e_se
    b10 = TB["S10A"][ex]
    bratio = s11["b"] / b10["b"] if abs(b10["b"]) / b10["se"] > 2 else None
    R2T.append((ex, rat["S10A"], rat["S12"], bratio, s11, b10))
    say(f"    {ex[:38]:38s} n={s11['nsnp']!s:>4s}  S11 {s11['b']:+.4f} ({s11['se']:.4f})  ratio vs BBJ {rat['S10A']:.2f}, vs CKB {rat['S12']:.2f}"
        + (f"; b_S11/b_BBJ {bratio:+.2f}" if bratio is not None else ""))
    cmp_row("r2_s11_precision", f"S11 precision ratio, {ex} (ref S10A | ref S12)", b=rat["S10A"], se=rat["S12"],
            note=f"S11 b {s11['b']:.4g} se {s11['se']:.4g}; S10A b {b10['b']:.4g} se {b10['se']:.4g}" + (f"; b ratio {bratio:.3g}" if bratio is not None else ""))
sbp_r12 = [x for x in R2T if x[0] == "Systolic blood pressure"][0][2]
if abs(sbp_r12 - DIAG["S11"]) > 1e-9:
    fail("RPC-R2", f"the R2 ratio for SBP vs CKB ({sbp_r12!r}) does not equal the section-3 diagnostic ({DIAG['S11']!r})")
med = lambda v: float(np.median(v))
m10_all = med([x[1] for x in R2T]); m10_x = med([x[1] for x in R2T if x[0] != "Systolic blood pressure"])
m12_all = med([x[2] for x in R2T]); m12_x = med([x[2] for x in R2T if x[0] != "Systolic blood pressure"])
brs = [x[3] for x in R2T if x[3] is not None]
R2_READ = ("the S11 table as a whole appears to be on a non-log-odds (linear) scale" if m10_x < 0.5 else
           "the S11 SBP row appears to be an isolated anomaly" if m10_x <= 2 else "S11 SEs appear larger than log-odds allows")
say(f"    median ratio over {len(R2T)} exposures: vs BBJ {m10_all:.2f} (without SBP {m10_x:.2f}); vs CKB {m12_all:.2f} (without SBP {m12_x:.2f});"
    f" range vs BBJ {min(x[1] for x in R2T):.2f}-{max(x[1] for x in R2T):.2f}")
say(f"    b_S11/b_BBJ where BBJ |z| > 2: " + ", ".join(f"{b:+.2f}" for b in brs) + (f" (median {med(brs):+.2f})" if brs else " (none)"))
say(f"    preset reading: {R2_READ}. Source publication of the GWAS: Sugawara 2023 J Hum Genet 68:55 (PMID 36404353); its abstract"
    " states no model or scale; full text not accessible here, so this stays an inference.")
cmp_row("r2_s11_median", f"S11 precision ratio, median over {len(R2T)} exposures (ref S10A | ref S12), SBP excluded", b=m10_x, se=m12_x,
        note=f"with SBP: {m10_all:.3f} | {m12_all:.3f}; reading: {R2_READ}; b_S11/b_S10A median {med(brs) if brs else float('nan'):.3f} over {len(brs)}")
say("")

# ---------------------------------------------------------------- 4. East Asian comparisons
say("--- 4. Zero-overlap estimate against the East Asian priors (log-odds per SD SBP; errors assumed independent: shared exposure-side noise is second-order) ---")
def eas_block(label, s11, scale=1.0, sweep=""):
    rows = {"S10A": (Z["S10A"]["b"] * scale, Z["S10A"]["se"] * scale), "S11": (s11[0] * scale, s11[1] * scale),
            "S12": (Z["S12"]["b"] * scale, Z["S12"]["se"] * scale)}
    out = {}
    for t, (b, s) in rows.items():
        z, p = zt(B0, S0, b, s); out[t] = z
        cmp_row(f"eas_vs_{t}", f"ours zero-overlap minus Zheng {t} [{label}]", z, p, b=B0 - b, se=math.hypot(S0, s), sweep=sweep)
    f3 = fe(list(rows.values())); d3 = dl(list(rows.values()))
    cmp_row("zheng_eas_Q", f"heterogeneity among Zheng's three East Asian estimates [{label}]", Q=f3["Q"], df=f3["df"], Qp=f3["Qp"],
            I2=f3["I2"], b=f3["b"], se=f3["se"], sweep=sweep, note=f"FE pool {f3['b']:+.4f} ({f3['se']:.4f}); DL pool {d3['b']:+.4f} ({d3['se']:.4f}), tau2 {d3['tau2']:.4f}")
    for nm, pool in (("FE", f3), ("DL", d3)):
        z, p = zt(B0, S0, pool["b"], pool["se"]); out["pool_" + nm] = z
        cmp_row(f"eas_vs_pool_{nm}", f"ours zero-overlap minus Zheng's {nm} pool [{label}]", z, p, b=B0 - pool["b"],
                se=math.hypot(S0, pool["se"]), sweep=sweep)
    f4 = fe(list(rows.values()) + [(B0, S0)])
    cmp_row("eas_all4_Q", f"heterogeneity across ours + Zheng's three [{label}]", Q=f4["Q"], df=f4["df"], Qp=f4["Qp"], I2=f4["I2"],
            b=f4["b"], se=f4["se"], sweep=sweep)
    f2 = fe([rows["S10A"], rows["S12"]])
    z, p = zt(B0, S0, f2["b"], f2["se"])
    cmp_row("eas_vs_pool_BBJ_CKB", f"ours zero-overlap minus FE pool of Zheng BBJ + CKB (S11 excluded) [{label}]", z, p,
            b=B0 - f2["b"], se=math.hypot(S0, f2["se"]), sweep=sweep)
    out["pool_BBJ_CKB"] = z
    return out, f3, f4, d3


raw, f3r, f4r, d3r = eas_block("S11 as published", (Z["S11"]["b"], Z["S11"]["se"]))
cnv, f3c, f4c, d3c = eas_block("S11 converted to log-odds (pooled divisor)", (bj, sj))
for lab, o, f3, f4, d3 in (("S11 as published", raw, f3r, f4r, d3r), ("S11 converted", cnv, f3c, f4c, d3c)):
    say(f"  [{lab}] z vs BBJ {o['S10A']:+.2f}, vs JKB/ToMMo {o['S11']:+.2f}, vs CKB {o['S12']:+.2f}; vs FE pool {o['pool_FE']:+.2f}"
        f" (pool {f3['b']:+.3f}, SE {f3['se']:.3f}); vs DL pool {o['pool_DL']:+.2f}; vs BBJ+CKB pool {o['pool_BBJ_CKB']:+.2f}")
    say(f"      Zheng three: Q {f3['Q']:.2f} on {f3['df']} df (P {f3['Qp']:.3g}), I2 {f3['I2']:.2f};"
        f" all four: Q {f4['Q']:.2f} on {f4['df']} df (P {f4['Qp']:.3g}), I2 {f4['I2']:.2f}")
for lab, (b, s) in JKB.items():
    z, p = zt(B0, S0, b, s)
    cmp_row("eas_vs_S11_divisor", f"ours minus Zheng S11 converted ({lab})", z, p, b=B0 - b, se=math.hypot(S0, s))
    say(f"  vs S11 converted ({lab}): z {z:+.2f}")
say("  unit sweep (Zheng's East Asian rows x 19.3/s, i.e. their SD = s mmHg against ours at 19.3):")
for s in SWEEP:
    k = SD0 / s
    o, f3, _, _ = eas_block(f"unit sweep s={s}", (bj, sj), scale=k, sweep=f"{s}")
    o2, _, _, _ = eas_block(f"unit sweep s={s}, S11 as published", (Z["S11"]["b"], Z["S11"]["se"]), scale=k, sweep=f"{s}")
    say(f"    s={s:4.1f}: [converted S11] vs BBJ {o['S10A']:+.2f}, vs S11 {o['S11']:+.2f}, vs FE pool {o['pool_FE']:+.2f};"
        f" [published S11] vs FE pool {o2['pool_FE']:+.2f}")
# 2026-10-21 (v4.8 A2f): Clarke 2023 against our zero-overlap estimate (spec R3), primary SD 21.3 mmHg and a sweep.
say("  Clarke 2023 (genetic, CKB, 1,598 events; log HR; not pooled with Zheng S12):")
for s in (15.0, 17.0, 19.3, 21.3, 23.0):
    bc, sc = CB10 * s / 10, CS10 * s / 10
    z, p = zt(B0, S0, bc, sc)
    cmp_row("eas_vs_clarke", f"ours zero-overlap minus Clarke 2023 per SD of {s} mmHg", z, p, b=B0 - bc, se=math.hypot(S0, sc),
            sweep=f"{s}", note=("primary (Clarke Table S5 SD)" if s == CLARKE_SD else "sweep") + "; log HR vs log OR")
    say(f"    SD {s:4.1f} mmHg: Clarke {bc:+.3f} ({sc:.3f}); ours minus Clarke {B0 - bc:+.3f}, z {z:+.2f}"
        + ("  <- primary" if s == CLARKE_SD else ""))
say("")

# ---------------------------------------------------------------- 5. European comparisons
say("--- 5. Our European SBP->CKD (per mmHg x s) against Zheng's European rows (per SD UK Biobank SBP) ---")
for s in SWEEP:
    be, sse = ie["b"] * s, ie["se"] * s
    parts_ = []
    for t in ("S8", "S7", "S9"):
        z, p = zt(be, sse, Z[t]["b"], Z[t]["se"])
        cmp_row(f"eur_vs_{t}", f"ours European (x {s} mmHg) minus Zheng {t}", z, p, b=be - Z[t]["b"], se=math.hypot(sse, Z[t]["se"]),
                sweep=f"{s}", note={"S8": "same outcome GWAS (CKDGen, Wuttke 2019)", "S7": "Zheng row is one-sample (UK Biobank)",
                                    "S9": "Zheng row not on log-odds (standardized); not interpretable"}[t])
        parts_.append(f"{t} {z:+.2f}")
    say(f"  s={s:4.1f}: ours {be:+.3f} ({sse:.3f}); z vs " + ", ".join(parts_))
say(f"  Zheng S8 CKDGen {Z['S8']['b']:+.4f} ({Z['S8']['se']:.4f}); S7 UK Biobank {Z['S7']['b']:+.4f} ({Z['S7']['se']:.4f})")
# 2026-10-21 (v4.8 A2f): context row, Zheng's main-text pooled European SBP estimate, OR 1.24 (1.12-1.37) per SD (Results).
bp_, sp_ = math.log(1.24), (math.log(1.37) - math.log(1.12)) / (2 * 1.959964)
z, p = zt(ie["b"] * SD0, ie["se"] * SD0, bp_, sp_)
est_row("zheng_main_pooled_EUR", "Zheng 2022 main text (Results)", "European pooled (UK Biobank, CKDGen, HUNT)", "mixed", "", "", "",
        bp_, sp_, "log-odds per SD SBP (OR 1.24, 1.12-1.37)", "UK Biobank (MRC-IEU)", "mixed", "Zheng 2022 PMC8743120, Results paragraph 1")
cmp_row("eur_vs_zheng_pooled", "ours European (x 19.3 mmHg) minus Zheng's main-text pooled European estimate", z, p,
        b=ie["b"] * SD0 - bp_, se=math.hypot(ie["se"] * SD0, sp_), sweep="19.3", note="context only")
say(f"  Zheng main-text pooled European OR 1.24 (1.12-1.37) -> {bp_:+.3f} ({sp_:.3f}); ours minus it z {z:+.2f}")
say("")

# ---------------------------------------------------------------- 6. R1: European reconstruction (spec amendment A2f-2)
say("--- 6. R1: why our European SBP->CKD differs from Zheng's CKDGen row (same outcome GWAS) ---")
s2 = [r for r in wb["TableS2.Euro-instruements"].iter_rows(values_only=True) if r and r[0] == "Systolic blood pressure"]
ZS = {}
for r in s2:
    try:
        ZS[str(r[1]).strip()] = dict(ea=str(r[2]).strip().upper(), oa=str(r[3]).strip().upper(), eaf=float(r[4]), b=float(r[5]),
                                     se=float(r[6]), p=float(r[7]), n=float(r[8]))
    except (TypeError, ValueError):
        fail("RPC-Z0", f"Zheng S2 SBP row with a non-numeric field: {r[:9]}")
if len(s2) < 200 or len(ZS) != len(s2):
    fail("RPC-Z0", f"Zheng S2 SBP block: {len(s2)} rows, {len(ZS)} unique rsIDs (need >= 200, all unique)")
snv = lambda a, b: len(a) == 1 and len(b) == 1 and a in "ACGT" and b in "ACGT"
nonsnv = [k for k, v in ZS.items() if not snv(v["ea"], v["oa"])]
for k in nonsnv:
    del ZS[k]
say(f"  [RPC-Z0] Zheng S2 SBP instruments: {len(s2)} rows (Zheng S1 states 346), {len(nonsnv)} non-SNV dropped; "
    f"N {min(v['n'] for v in ZS.values()):.0f}-{max(v['n'] for v in ZS.values()):.0f}")
OUR_INSTR = L.read_sumstats(os.path.join(DATA, "instruments", "SBP.clumped.tsv"))
OUR_OUT = L.read_sumstats(os.path.join(DATA, "harmonised_ckd", "SBP__CKD.outcome.tsv"))
need = set(ZS) | set(OUR_INSTR)
# CKDGen stream (space-delimited; effect allele = Allele1, log-OR), last occurrence of an rsID kept, as 50_ckd_node.py does
CK, ck_dup, ck_n = {}, 0, 0
with gzip.open(CKDGEN, "rt", errors="replace") as f:
    hdr = f.readline().split()
    if hdr != ["Chr", "Pos_b37", "RSID", "Allele1", "Allele2", "Freq1", "Effect", "StdErr", "P-value", "n_total_sum"]:
        fail("RPC-K2", f"CKDGen header changed: {hdr}")
    for line in f:
        ck_n += 1
        t = line.split()
        if len(t) < 10 or t[2] not in need:
            continue
        ck_dup += t[2] in CK
        CK[t[2]] = dict(chr=t[0], pos=int(t[1]), ea=t[3].upper(), oa=t[4].upper(), eaf=L._f(t[5]), b=L._f(t[6]), se=L._f(t[7]), n=t[9])
bad = [s for s, o in OUR_OUT.items() if s not in CK or (CK[s]["ea"], CK[s]["oa"]) != (o["ea"], o["oa"])
       or CK[s]["b"] != o["b"] or CK[s]["se"] != o["se"]]
if bad or len(OUR_OUT) < 400:
    fail("RPC-K2", f"{len(bad)} of {len(OUR_OUT)} harmonised CKDGen rows not reproduced by the stream (first: {bad[:3]})")
say(f"  [RPC-K2] CKDGen stream ({ck_n} rows read, {ck_dup} duplicate rsIDs among needed): all {len(OUR_OUT)} rows of"
    f" harmonised_ckd/SBP__CKD.outcome.tsv reproduced; Zheng SNPs found {sum(s in CK for s in ZS)}/{len(ZS)}")
# Evangelou stream by chr:pos (positions from CKDGen), SNV records only; allele-matched below
want = {}
for s in need:
    if s in CK:
        want.setdefault((CK[s]["chr"], CK[s]["pos"]), []).append(s)
EV = {}
with gzip.open(EVANG, "rt", errors="replace") as f:
    hdr = f.readline().split()
    if hdr[:7] != ["MarkerName", "Allele1", "Allele2", "Freq1", "Effect", "StdErr", "P"]:
        fail("RPC-K3", f"Evangelou header changed: {hdr}")
    for line in f:
        t = line.split()
        mk = t[0].split(":")
        if len(mk) != 3 or mk[2] != "SNP":
            continue
        key = (mk[0], int(mk[1]))
        if key in want:
            EV.setdefault(key, []).append(dict(a1=t[1].upper(), a2=t[2].upper(), eaf=L._f(t[3]), b=L._f(t[4]), se=L._f(t[5]),
                                               p=L._f(t[6]), n=L._f(t[7])))
COMPL = {"A": "T", "T": "A", "C": "G", "G": "C"}
def ev_for(s, ea, oa):
    """Evangelou record at the rsID's position whose alleles are {ea, oa}, aligned to ea, as (ea, oa, eaf, b, se, p) per mmHg.
    The same strand is tried first (a palindromic SNP would otherwise match twice); the complement only if nothing matched."""
    if s not in CK:
        return None
    recs = EV.get((CK[s]["chr"], CK[s]["pos"]), [])
    for x, y in ((ea, oa), (COMPL.get(ea), COMPL.get(oa))):
        hits = []
        for r in recs:
            if (r["a1"], r["a2"]) == (x, y):
                hits.append((ea, oa, r["eaf"], r["b"], r["se"], r["p"]))
            elif (r["a1"], r["a2"]) == (y, x):
                hits.append((ea, oa, 1 - r["eaf"], -r["b"], r["se"], r["p"]))
        if hits:
            return hits[0] if len(hits) == 1 else None
    return None
k3 = [(s, ev_for(s, v["ea"], v["oa"]), v) for s, v in OUR_INSTR.items()]
k3m = [(s, e, v) for s, e, v in k3 if e is not None]
k3bad = [s for s, e, v in k3m if abs(e[3] - v["b"]) > 1e-9 or abs(e[4] - v["se"]) > 1e-9]
if len(k3m) < 0.95 * len(OUR_INSTR) or k3bad:
    fail("RPC-K3", f"Evangelou position match: {len(k3m)}/{len(OUR_INSTR)} matched, {len(k3bad)} disagree with SBP.clumped.tsv (first {k3bad[:3]})")
say(f"  [RPC-K3] Evangelou by position: {len(k3m)}/{len(OUR_INSTR)} of our instruments matched, every one equal to SBP.clumped.tsv")
# Yengo BMI P values (rsID)
YP = {}
with gzip.open(YENGO, "rt", errors="replace") as f:
    hdr = f.readline().rstrip("\n").split("\t")
    iy = {c: hdr.index(c) for c in ("SNP", "P")}
    for line in f:
        t = line.rstrip("\n").split("\t")
        if len(t) > iy["P"] and t[iy["SNP"]] in need:
            YP[t[iy["SNP"]]] = L._f(t[iy["P"]].strip())
say(f"  Yengo BMI P found for {sum(s in YP for s in ZS)}/{len(ZS)} Zheng and {sum(s in YP for s in OUR_INSTR)}/{len(OUR_INSTR)} our SNPs")

CKO = {s: dict(ea=v["ea"], oa=v["oa"], eaf=v["eaf"], b=v["b"], se=v["se"]) for s, v in CK.items() if snv(v["ea"], v["oa"])}
NAN = float("nan")
def est(d, lab):
    """IVW (always), Egger and weighted median (n >= 3). Exposure betas in d are already on the scale wanted for the estimate."""
    i = L.ivw(d) if len(d) >= 2 else dict(nsnp=len(d), b=NAN, se=NAN, Q=NAN)
    e = L.egger(d) if len(d) >= 3 else None
    w = L.weighted_median(d, np.random.default_rng(SEED)) if len(d) >= 3 else None
    return dict(lab=lab, n=i["nsnp"], b=i["b"], se=i["se"], Q=i["Q"], eb=e["b"] if e else NAN, ese=e["se"] if e else NAN,
                ei=e["b_i"] if e else NAN, wb=w["b"] if w else NAN, wse=w["se"] if w else NAN, d=d)
def sub(d, keep):
    return [r for r in d if r["SNP"] in keep]
def scale(d, k):
    """Multiply the exposure betas (and SEs) by k: k = 1/19.3 turns per-mmHg betas into per-SD betas (estimate x 19.3)."""
    return [dict(r, bx=r["bx"] * k, sx=r["sx"] * k) for r in d]
A = est(L.harmonise({s: v for s, v in ZS.items()}, CKO), "A: Zheng SNPs, Zheng (UK Biobank) betas")
EVM, EVX = {}, {}                      # Evangelou per mmHg (EVM) and per SD of 19.3 mmHg (EVX), aligned to Zheng's effect allele
for s, v in ZS.items():
    e = ev_for(s, v["ea"], v["oa"])
    if e is not None:
        EVM[s] = dict(ea=e[0], oa=e[1], eaf=e[2], b=e[3], se=e[4], p=e[5])
        EVX[s] = dict(ea=e[0], oa=e[1], eaf=e[2], b=e[3] / SD0, se=e[4] / SD0, p=e[5])
B = est(L.harmonise(EVX, CKO), "B: Zheng SNPs, Evangelou betas per 19.3 mmHg")
C = est(scale(de, 1 / SD0), "C: our SNPs, Evangelou betas per 19.3 mmHg (= ours)")
if abs(C["b"] - ie["b"] * SD0) > 1e-9:
    fail("RPC-K1", "set C is not our European estimate x 19.3")
keepAB = {r["SNP"] for r in A["d"]} & {r["SNP"] for r in B["d"]}
Ai = est(sub(A["d"], keepAB), "A_int: A on SNPs kept in both A and B"); Bi = est(sub(B["d"], keepAB), "B_int: B on the same SNPs")
repro = abs(A["n"] - Z["S8"]["nsnp"]) <= 3 and abs(A["b"] - Z["S8"]["b"]) < 0.25 * Z["S8"]["se"]
say(f"  Reproduction of Zheng S8 (IVW {Z['S8']['b']:+.4f} ({Z['S8']['se']:.4f}), {Z['S8']['nsnp']} SNPs, Q {Z['S8']['Q']:.1f}):"
    f" A gives {A['b']:+.4f} ({A['se']:.4f}), {A['n']} SNPs, Q {A['Q']:.1f}; Egger {A['eb']:+.4f} (S8 0.2892), weighted median"
    f" {A['wb']:+.4f} (S8 0.1393) -> {'REPRODUCED' if repro else 'NOT reproduced'} (preset: n within 3, |db| < 0.25 SE)")
# R1a units
m_ = [(s, ZS[s]["b"], EVM[s]["b"], ZS[s]["se"]) for s in EVM]
wts = [1 / z_se ** 2 for _, _, _, z_se in m_]
slope = sum(w * zb * eb for w, (_, zb, eb, _) in zip(wts, m_)) / sum(w * eb * eb for w, (_, zb, eb, _) in zip(wts, m_))
mmhg_per_unit = 1 / slope
sd_impl = [ZS[s]["se"] * math.sqrt(2 * ZS[s]["eaf"] * (1 - ZS[s]["eaf"]) * ZS[s]["n"]) for s in ZS]
sd_impl_med = med(sd_impl)
sign_agree = sum((zb > 0) == (eb > 0) for _, zb, eb, _ in m_) / len(m_)
ev_gw = sum(EVX[s]["p"] < 5e-8 for s in EVX)
say(f"  R1a units: {len(m_)} Zheng SNPs matched in Evangelou; slope of Zheng beta on Evangelou beta (per mmHg) {slope:.5f}"
    f" -> 1 Zheng unit = {mmhg_per_unit:.2f} mmHg (per-SD claim: 19.3; measured Evangelou sigma 18.65); sign agreement"
    f" {sign_agree:.3f}; {ev_gw} of {len(EVX)} at P < 5e-8 in Evangelou")
say(f"           Zheng SE x sqrt(2f(1-f)N) (= 1 if Zheng betas are per SD of the GWAS trait): median {sd_impl_med:.3f}"
    f" (IQR {np.percentile(sd_impl, 25):.3f}-{np.percentile(sd_impl, 75):.3f}), using S2's own N")
# Zheng beta = slope x beta per mmHg, so beta per 19.3 mmHg = Zheng beta / (slope x 19.3); the estimate becomes A x slope x 19.3
D = est(scale(A["d"], 1 / (slope * SD0)), "D: A rescaled to per 19.3 mmHg with the R1a slope")
unit_dep = abs(mmhg_per_unit / SD0 - 1)
# R1b subsets by locus (500 kb, positions from CKDGen)
posof = lambda s: (CK[s]["chr"], CK[s]["pos"])
def far(s, others):
    c, p = posof(s)
    return all(not (c == c2 and abs(p - p2) <= 500000) for c2, p2 in others)
posA = [posof(r["SNP"]) for r in A["d"]]; posC = [posof(r["SNP"]) for r in C["d"]]
zA_priv = {r["SNP"] for r in A["d"] if far(r["SNP"], posC)}; zC_priv = {r["SNP"] for r in C["d"] if far(r["SNP"], posA)}
shared_rs = {r["SNP"] for r in A["d"]} & {r["SNP"] for r in C["d"]}
SUBS = [est(sub(A["d"], shared_rs), "A on rsIDs in both sets"), est(sub(C["d"], shared_rs), "C on rsIDs in both sets"),
        est(sub(A["d"], {r["SNP"] for r in A["d"]} - zA_priv), "A on Zheng SNPs within 500 kb of ours"),
        est(sub(B["d"], {r["SNP"] for r in B["d"]} - zA_priv), "B on Zheng SNPs within 500 kb of ours"),
        est(sub(A["d"], zA_priv), "A on Zheng SNPs > 500 kb from all ours"),
        est(sub(B["d"], zA_priv), "B on Zheng SNPs > 500 kb from all ours"),
        est(sub(C["d"], {r["SNP"] for r in C["d"]} - zC_priv), "C on our SNPs within 500 kb of Zheng's"),
        est(sub(C["d"], zC_priv), "C on our SNPs > 500 kb from all Zheng's")]
# R1d BMI
bmi_hit = {s for s, p in YP.items() if p < 5e-8}
BMI = [est(sub(x["d"], {r["SNP"] for r in x["d"]} - bmi_hit), x["lab"] + ", BMI-associated SNPs (Yengo P < 5e-8) removed") for x in (A, B, C)]
GRID = [A, Ai, B, Bi, C, D] + SUBS + BMI
for x in GRID:
    say(f"    {x['lab'][:66]:66s} n={x['n']:3d}  IVW {x['b']:+.4f} ({x['se']:.4f})  Egger {x['eb']:+.4f}  WM {x['wb']:+.4f} ({x['wse']:.4f})")
    cmp_row("r1_eur_recon", x["lab"], b=x["b"], se=x["se"], Q=x["Q"], df=x["n"] - 1,
            note=f"n {x['n']}; log-odds CKD per SD-equivalent SBP; Egger {x['eb']:.4g} (se {x['ese']:.3g}, intercept {x['ei']:.3g});"
                 f" weighted median {x['wb']:.4g} (se {x['wse']:.3g}); outcome CKDGen GCST008065")
gap = C["b"] - Ai["b"]; st1 = Bi["b"] - Ai["b"]; st2 = C["b"] - Bi["b"]
z_AC, _ = zt(C["b"], C["se"], A["b"], A["se"])
say(f"  gap C - A_int {gap:+.4f}: A_int -> B_int (exposure GWAS, same {len(keepAB)} SNPs) {st1:+.4f} ({st1 / gap:.0%});"
    f" B_int -> C (SNP set, same exposure GWAS) {st2:+.4f} ({st2 / gap:.0%}); D - A closes {(D['b'] - A['b']) / (C['b'] - A['b']):.0%} of C - A")
if not repro:
    R1_READ = "unresolved: the reconstruction does not reproduce Zheng's S8 row"
elif unit_dep > 0.25 and (D["b"] - A["b"]) / (C["b"] - A["b"]) >= 0.5:
    R1_READ = f"the exposure scale (1 Zheng unit = {mmhg_per_unit:.1f} mmHg, not ~19 mmHg)"
elif abs(Bi["b"] - C["b"]) < abs(Bi["b"] - Ai["b"]) and abs(st1) >= 0.5 * abs(gap):
    R1_READ = "the exposure GWAS's SNP effects: the same SNPs give our estimate with Evangelou betas"
elif abs(Bi["b"] - Ai["b"]) < abs(Bi["b"] - C["b"]) and abs(st2) >= 0.5 * abs(gap):
    R1_READ = "the SNP set: Zheng's SNPs give Zheng's estimate whichever exposure GWAS supplies the betas"
else:
    R1_READ = "unresolved: no single step closes half of the gap"
say(f"  preset reading: {R1_READ}")
cmp_row("r1_eur_attribution", "share of the gap C - A_int closed by A_int -> B_int (exposure GWAS) | by B_int -> C (SNP set)",
        b=st1 / gap, se=st2 / gap, note=f"gap {gap:.4g}; {R1_READ}; Zheng S8 {'reproduced' if repro else 'not reproduced'} (A {A['b']:.4g}, {A['n']} SNPs)")
cmp_row("r1_eur_units", "R1a: mmHg per Zheng exposure unit (1/slope of Zheng beta on Evangelou beta) | median SE-implied SD",
        b=mmhg_per_unit, se=sd_impl_med, note=f"{len(m_)} matched SNPs; sign agreement {sign_agree:.3f}; per-SD claim 19.3 mmHg")
cmp_row("r1_eur_A_vs_C", "C minus A (ours minus Zheng reconstruction), independent-error z (instrument sets overlap: illustrative)",
        z_AC, p2(z_AC), b=C["b"] - A["b"], se=math.hypot(C["se"], A["se"]))
# 2026-10-21 (v4.8 A2f): POST HOC P1-P5 (spec DEVIATIONS A2f-2, appended after a debug run showed A = about 19.3 x Zheng S8 with
# the same SNPs, Q and Egger intercept). They describe the scale of Zheng's published European numbers; the preset reading above stands.
say("  POST HOC (spec DEVIATIONS A2f-2):")
S8E = {}
for i, r in enumerate(wb["TableS8.MR-CKDGen"].iter_rows(values_only=True), start=1):
    if r and r[0] == "Systolic blood pressure" and r[1] == "CKD-CKDGen":
        S8E[r[2]] = r
if not all(k in S8E for k in ("Inverse variance weighted", "MR Egger", "Weighted median")):
    fail("RPC-P1", f"Zheng S8 SBP rows not found: {sorted(S8E)}")
k_b = A["b"] / Z["S8"]["b"]
ks = dict(ivw_se=A["se"] / Z["S8"]["se"], egger=A["eb"] / float(S8E["MR Egger"][4]), wm=A["wb"] / float(S8E["Weighted median"][4]))
q_ok = abs(A["Q"] - Z["S8"]["Q"]) < 0.01; ei_ok = abs(A["ei"] - float(S8E["MR Egger"][10])) < 1e-5
P1 = all(abs(v / k_b - 1) < 0.01 for v in ks.values()) and q_ok and ei_ok and A["n"] == Z["S8"]["nsnp"]
say(f"    P1 k = A/S8 = {k_b:.4f} (IVW b); IVW se {ks['ivw_se']:.4f}, Egger {ks['egger']:.4f}, weighted median {ks['wm']:.4f};"
    f" Q {A['Q']:.4f} vs {Z['S8']['Q']:.4f}; Egger intercept {A['ei']:+.6f} vs {float(S8E['MR Egger'][10]):+.6f}"
    f" -> {'REPRODUCED up to a constant exposure scale k' if P1 else 'not reproduced up to a scale'}")
cmp_row("p1_s8_scale", "POST HOC P1: Zheng S8 reproduced up to an exposure scale k = A / S8 (IVW b | IVW se ratio)", b=k_b, se=ks["ivw_se"],
        Q=A["Q"], note=f"Egger ratio {ks['egger']:.4f}; WM ratio {ks['wm']:.4f}; Q equal {q_ok}; Egger intercept equal {ei_ok}; n {A['n']}; reproduced {P1}")
# P3 robustness of the unit slope
gw = [(ZS[s]["b"], EVM[s]["b"]) for s in EVM if EVM[s]["p"] < 5e-8]
r_med = med([zb / eb for zb, eb in gw]); r_sum = sum(abs(zb) for zb, _ in gw) / sum(abs(eb) for _, eb in gw)
say(f"    P3 unit slope: weighted {slope:.5f} (1 unit = {1 / slope:.1f} mmHg); median per-SNP ratio over {len(gw)} Evangelou-GW SNPs {r_med:.5f}"
    f" ({1 / r_med:.1f} mmHg); ratio of sums {r_sum:.5f} ({1 / r_sum:.1f} mmHg)")
cmp_row("p3_unit_slope", "POST HOC P3: mmHg per Zheng S2 unit, median per-SNP ratio | ratio of sums (Evangelou P < 5e-8)", b=1 / r_med, se=1 / r_sum,
        note=f"{len(gw)} SNPs; weighted slope gives {1 / slope:.4g}")
# P2 implied per-19.3-mmHg values of Zheng's European rows
fct = k_b * slope * SD0
say(f"    P2 factor from Zheng's printed European SBP estimate to per 19.3 mmHg: k x slope x 19.3 = {fct:.3f}"
    f" (Zheng's printed unit = {SD0 / fct:.2f} mmHg by this calibration)")
for key, lab, b_, s_ in (("p2_s8", "Zheng S8 (CKDGen)", Z["S8"]["b"], Z["S8"]["se"]),
                         ("p2_s7", "Zheng S7 (UK Biobank; ASSUMES the same exposure scale)", Z["S7"]["b"], Z["S7"]["se"]),
                         ("p2_pooled", "Zheng main-text pooled European (ASSUMES the same exposure scale)", bp_, sp_)):
    bb, ss = b_ * fct, s_ * fct
    z, p = zt(ie["b"] * SD0, ie["se"] * SD0, bb, ss)
    say(f"       {lab:62s} printed {b_:+.4f} ({s_:.4f}) -> per 19.3 mmHg {bb:+.4f} ({ss:.4f}); ours minus it z {z:+.2f}")
    cmp_row(key, f"POST HOC P2: {lab}, implied per 19.3 mmHg; ours minus it", z, p, b=bb, se=ss, sweep="19.3",
            note=f"printed {b_:.4g} ({s_:.4g}) x {fct:.4f}")
# P4 absolute precision of Zheng's rows from their own instrument tables
s3 = [r for r in wb["TableS3.EA-instruments"].iter_rows(values_only=True) if r and r[0] == "Systolic blood pressure"]
if len(s3) < 40:
    fail("RPC-P4", f"Zheng S3 SBP block has {len(s3)} rows (expected about 56)")
R2_S3 = sum(2 * float(r[4]) * (1 - float(r[4])) * float(r[5]) ** 2 for r in s3)
R2_A = sum(2 * ZS[r["SNP"]]["eaf"] * (1 - ZS[r["SNP"]]["eaf"]) * r["bx"] ** 2 for r in A["d"])
def abs_exp(r2, inf, q, df_):
    return math.sqrt(max(1.0, q / df_)) / math.sqrt(r2 * inf)
P4 = [("A (control: reconstruction, S2 units)", A["se"], abs_exp(R2_A, INFO["S8"], A["Q"], A["n"] - 1)),
      ("ours zero-overlap (control)", S0, exp0)]
for t, r2 in (("S8", R2_A), ("S7", R2_A), ("S10A", R2_S3), ("S11", R2_S3), ("S12", R2_S3)):
    P4.append((f"Zheng {t}", Z[t]["se"], abs_exp(r2, INFO[t], Z[t]["Q"], Z[t]["Qdf"])))
for lab, rep, ex in P4:
    say(f"    P4 {lab:40s} reported SE {rep:.4f}, expected from its own instruments {ex:.4f} -> ratio {rep / ex:.3f}")
    cmp_row("p4_abs_precision", f"POST HOC P4: {lab}, reported / expected SE from its own instrument R2", b=rep / ex, se=ex,
            note=f"reported {rep:.4g}; R2 from S2 (A's 233 SNPs) for European rows, S3 (all {len(s3)} SBP rows) for East Asian rows")
# P5 Zheng's East Asian SBP betas per SD?
sd3 = [float(r[6]) * math.sqrt(2 * float(r[4]) * (1 - float(r[4])) * float(r[8])) for r in s3]
say(f"    P5 Zheng S3 (East Asian SBP, {len(s3)} rows): SE x sqrt(2f(1-f)N) median {med(sd3):.3f} (IQR {np.percentile(sd3, 25):.3f}-"
    f"{np.percentile(sd3, 75):.3f}); about 1 if per SD. S2 (European): {sd_impl_med:.3f}")
cmp_row("p5_s3_sd", "POST HOC P5: SE-implied trait SD of Zheng's East Asian SBP betas (S3) | European (S2)", b=med(sd3), se=sd_impl_med)
R1_POSTHOC = (f"post hoc: Zheng S8 is reproduced up to a constant exposure scale k = {k_b:.2f} (same 233 SNPs, Q and Egger intercept);"
              f" calibrated against Evangelou, Zheng's printed European SBP unit is about {SD0 / fct:.1f} mmHg, so S8 per 19.3 mmHg is"
              f" {Z['S8']['b'] * fct:+.3f} ({Z['S8']['se'] * fct:.3f}); with Evangelou betas on Zheng's SNPs (no Zheng betas) {B['b']:+.3f} ({B['se']:.3f})"
              if P1 else "post hoc: no constant-scale reproduction either")
say(f"  {R1_POSTHOC}")
cmp_row("r1_eur_reading", "R1 reading: preset | post hoc", note=f"preset: {R1_READ} || {R1_POSTHOC}")
# R1c leverage
def lev(x):
    out = []
    d = x["d"]
    for j, r in enumerate(d):
        b_ = L.ivw(d[:j] + d[j + 1:])["b"]
        out.append((abs(b_ - x["b"]), b_ - x["b"], r))
    return sorted(out, key=lambda t: -t[0])[:10]
for x in (A, C):
    sw = sum(r["bx"] ** 2 / r["sy"] ** 2 for r in x["d"])
    say(f"  R1c leverage, {x['lab'][:40]}: the 10 SNPs whose removal moves the IVW most")
    for _, dlt, r in lev(x):
        c_, p_ = posof(r["SNP"])
        say(f"      {r['SNP']:12s} {c_}:{p_:<10d} Wald {r['by'] / r['bx']:+8.3f}  weight share {r['bx'] ** 2 / r['sy'] ** 2 / sw:.3f}  removal moves IVW {dlt:+.4f}"
            f"  BMI P {YP.get(r['SNP'], float('nan')):.1e}")
        cmp_row("r1_eur_leverage", f"leverage in {x['lab'][:1]}: {r['SNP']} ({c_}:{p_})", b=dlt, se=r["by"] / r["bx"],
                note=f"b = change in IVW on removal; se column = Wald ratio; weight share {r['bx'] ** 2 / r['sy'] ** 2 / sw:.4f}")
# per-SNP table
keptA = {r["SNP"]: r for r in A["d"]}; keptB = {r["SNP"]: r for r in B["d"]}; keptC = {r["SNP"]: r for r in C["d"]}
with io.open(OUT_SNP, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["SNP", "in_zheng_S2", "in_ours", "chr", "pos_b37", "zheng_ea", "zheng_oa", "zheng_beta_perunit", "zheng_se",
                "evangelou_beta_per_mmHg_zheng_ea", "kept_A", "kept_B", "kept_C", "by_ckdgen_A", "sy_ckdgen", "bx_C_per_mmHg",
                "by_ckdgen_C", "yengo_bmi_p", "zheng_snp_far_from_ours_500kb", "our_snp_far_from_zheng_500kb"])
    for s in sorted(set(ZS) | set(OUR_INSTR)):
        c_, p_ = posof(s) if s in CK else ("", "")
        w.writerow([s, int(s in ZS), int(s in OUR_INSTR), c_, p_, ZS.get(s, {}).get("ea", ""), ZS.get(s, {}).get("oa", ""),
                    f"{ZS[s]['b']:.6g}" if s in ZS else "", f"{ZS[s]['se']:.6g}" if s in ZS else "",
                    f"{EVM[s]['b']:.6g}" if s in EVM else "", int(s in keptA), int(s in keptB), int(s in keptC),
                    f"{keptA[s]['by']:.6g}" if s in keptA else "", f"{(keptA.get(s) or keptC.get(s) or {}).get('sy', float('nan')):.6g}" if (s in keptA or s in keptC) else "",
                    f"{keptC[s]['bx'] * SD0:.6g}" if s in keptC else "", f"{keptC[s]['by']:.6g}" if s in keptC else "",
                    f"{YP[s]:.3g}" if s in YP else "", int(s in zA_priv), int(s in zC_priv)])
say(f"  per-SNP table: {OUT_SNP}")
say("")

fields = ["kind", "key", "source", "cohort", "outcome_definition", "cases", "controls", "nsnp", "b", "se", "or_95ci", "units",
          "instruments", "overlap", "provenance", "comparison", "z", "p", "Q", "df", "Q_p", "I2", "sweep_sd_mmHg", "note"]
with io.open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(ROWS)
say(f"wrote {OUT_CSV} ({len(ROWS)} rows). POST HOC; no equivalence claims; errors assumed independent in every z (shared exposure-side noise second-order).")
io.open(OUT_TXT, "w", encoding="utf-8").write("\n".join(LOG) + "\n")
