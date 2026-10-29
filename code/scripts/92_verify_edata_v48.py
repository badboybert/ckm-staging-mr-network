# -*- coding: utf-8 -*-
"""Step 92 (v4.8, A2 task E-data; was numbered 88 until 2026-10-21 (v4.8 A2f), when 88 was found to be also used by 88_renal_prior_comparison.py): independent re-checks on a DIFFERENT tool stack from the producing scripts.
 V1  R (not Python) refits the global slope / dispersion from the v48 CSVs and compares with the Python JSON.
 V2  openpyxl on the PUBLISHER workbook spr_MOESM3.xlsx (not the TSV extract) recomputes the AGEN totals and Taiwanese rows.
 V3  pandas (string dtype) diffs forward_local_edges_v48.csv against the shipped file cell by cell.
 V4  the Zheng S10A SBP -> CKD rows re-read with pandas (header=None) rather than openpyxl iteration.
Writes results/v48/logs/88_verify_edata_v48.log.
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

import os, io, json, subprocess, re, math
import pandas as pd
import openpyxl

ROOT = CKM_ROOT
BASE = os.path.join(ROOT, "paper 4/independent_build")
V48 = os.path.join(BASE, "results", "v48")
PL = os.path.join(ROOT, "paper 4/v4.8_planning/scratch")
L = []
fails = 0


def rep(name, cond, extra=""):
    global fails
    line = f"[{'PASS' if cond else 'FAIL'}] {name} {extra}"
    L.append(line); print(line, flush=True)
    if not cond:
        fails += 1


# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/egfr_scale_SPEC.txt", "results/v48/forward_local_edges_wm_SPEC.txt", "results/v48/prior_work_extract_SPEC.txt", "results/v48/renal_prior_comparison_SPEC.txt", "results/v48/interaction_global_scale_SPEC.txt"], outputs=["results/v48/logs/88_verify_edata_v48.log"], log=lambda s: (L.append(s), print(s, flush=True)))
js = json.load(io.open(os.path.join(V48, "interaction_global_scale_v48.json"), encoding="utf-8"))

# ---------------------------------------------------------------- V1: R refit
rcode = r'''
f <- function(path) {
  d <- read.csv(path, stringsAsFactors = FALSE)
  w <- 1 / d$se_eas^2
  s <- sum(w * d$b_eur_used * d$b_eas) / sum(w * d$b_eur_used^2)
  fit <- lm(b_eas ~ 0 + b_eur_used, data = d, weights = w)
  za <- (s * d$b_eur_used - d$b_eas) / sqrt((s * d$se_eur_used)^2 + d$se_eas^2)
  K <- nrow(d)
  cat(sprintf("%s|%d|%.6f|%.6f|%.4f|%d\n", basename(path), K, s, coef(fit)[1], sum(za^2) / (K - 1),
              sum(2 * pnorm(-abs(za)) < 0.05 / K)))
}
f(commandArgs(TRUE)[1]); f(commandArgs(TRUE)[2])
'''
tmp = os.path.join(V48, "logs", "_v1.R")
io.open(tmp, "w", encoding="utf-8").write(rcode)
res = subprocess.run(["Rscript", tmp, os.path.join(V48, "interaction_global_scale_v48.csv"),
                      os.path.join(V48, "interaction_global_scale_v48_zero_overlap.csv")], capture_output=True, text=True, timeout=120)
os.remove(tmp)
rows = [l.split("|") for l in res.stdout.strip().splitlines() if "|" in l]
if len(rows) != 2:
    rep("V1 R refit ran", False, res.stderr[-300:])
else:
    (n1, K1, s1, s1b, phi1, nb1), (n2, K2, s2, s2b, phi2, nb2) = rows
    rep("V1 within-family slope (R weighted regression) equals Python", abs(float(s1) - js["current"]["slope"]) < 5e-6 and abs(float(s1b) - float(s1)) < 1e-9,
        f"R {s1} vs Python {js['current']['slope']:.6f}")
    rep("V1 within-family dispersion equals Python", abs(float(phi1) - js["current"]["phi"]) < 5e-3, f"R {phi1} vs Python {js['current']['phi']:.4f}")
    rep("V1 zero-overlap slope and dispersion equal Python", abs(float(s2) - js["zero_overlap"]["slope"]) < 5e-6 and abs(float(phi2) - js["zero_overlap"]["phi"]) < 5e-3,
        f"R {s2}/{phi2} vs Python {js['zero_overlap']['slope']:.6f}/{js['zero_overlap']['phi']:.4f}")
    rep("V1 absorbed Bonferroni survivor counts equal Python", int(nb1) == js["current"]["n_abs"] and int(nb2) == js["zero_overlap"]["n_abs"], f"R {nb1}, {nb2}")

# ---------------------------------------------------------------- V2: publisher workbook
wb = openpyxl.load_workbook(os.path.join(PL, "g0_docs/spr_MOESM3.xlsx"), read_only=True, data_only=True)
ws = None
for name in wb.sheetnames:
    r0 = [str(c) for c in next(wb[name].iter_rows(values_only=True))]
    if r0 and "Sample characteristics of East Asian studies" in " ".join(r0):
        ws = wb[name]
if ws is None:
    # fall back: locate by content
    for name in wb.sheetnames:
        vals = [str(c) for r in wb[name].iter_rows(min_row=1, max_row=3, values_only=True) for c in r if c is not None]
        if any("East Asian studies" in v for v in vals):
            ws = wb[name]
if ws is None:
    rep("V2 located Supplementary Table 2 in the publisher workbook", False, str(wb.sheetnames))
else:
    sets, cur = [], None
    for r in ws.iter_rows(values_only=True):
        r = list(r) + [None] * 12
        if r[3] == "Case" and r[0]:
            cur = dict(name=str(r[0]), country=r[2], neff=r[4], cases=r[5])
            sets.append(cur)
        elif r[3] == "Control" and cur is not None and "controls" not in cur:
            cur["controls"] = r[5]
    num = lambda x: float(x) if isinstance(x, (int, float)) else None
    use = [s for s in sets if "Nat Comms 2016" not in s["name"] and num(s["cases"]) is not None and num(s.get("controls")) is not None]
    tc, tn = sum(num(s["cases"]) for s in use), sum(num(s["controls"]) for s in use)
    tw = [s for s in use if s["country"] == "Taiwan"]
    rep("V2 publisher workbook: AGEN totals 77,418 / 356,122", (tc, tn) == (77418, 356122), f"{tc:.0f}/{tn:.0f}")
    rep("V2 publisher workbook: Taiwanese cases 995 + 956 = 1,951, controls 894 + 768",
        sorted((s["name"], num(s["cases"]), num(s["controls"])) for s in tw) == [("TWT2D", 995.0, 894.0), ("TaiChi-G", 956.0, 768.0)] or
        sorted((s["name"], num(s["cases"]), num(s["controls"])) for s in tw) == [("TaiChi-G", 956.0, 768.0), ("TWT2D", 995.0, 894.0)],
        str([(s["name"], s["cases"], s["controls"]) for s in tw]))

# ---------------------------------------------------------------- V3: cell diff of the WM file
a = pd.read_csv(os.path.join(BASE, "results/forward_local_edges.csv"), dtype=str, keep_default_na=False)
b = pd.read_csv(os.path.join(V48, "forward_local_edges_v48.csv"), dtype=str, keep_default_na=False)
# 2026-10-21 (v4.8 A2f): the file now has a last column wm_note and the four cells are NA (not reconstructed medians); the check is
# the same cell-by-cell diff, now over the shipped columns, plus the two statements about the NA cells and the flag.
NOTE = "rounded source; sign not identifiable"
rep("V3 same rows; columns = the shipped columns + wm_note",
    a.shape[0] == b.shape[0] and list(b.columns) == list(a.columns) + ["wm_note"], f"{a.shape} -> {b.shape}")
if "wm_note" not in b.columns:
    b["wm_note"] = "<column missing>"         # the check above has recorded the failure; the checks below then fail too, not crash
b0 = b.drop(columns="wm_note")
dif = [(i + 2, c) for c in a.columns for i in range(len(a)) if a.at[i, c] != b0.at[i, c]]
rep("V3 exactly 8 cells differ, all wm_b/wm_p of rows 3, 37, 48, 103", sorted(dif) == sorted([(r, c) for r in (3, 37, 48, 103) for c in ("wm_b", "wm_p")]), str(dif))
chg = b.iloc[[1, 35, 46, 101]][["exposure", "outcome", "wm_b", "wm_p", "wm_note"]]
rep("V3 the four rows are BMI, HbA1c, HDL, T2D -> eGFR, wm_b and wm_p are NA, and each carries the flag",
    list(chg.exposure) == ["BMI", "HbA1c", "HDL", "T2D"] and list(chg.outcome) == ["eGFR"] * 4
    and all(x == "NA" for x in chg.wm_b) and all(x == "NA" for x in chg.wm_p) and all(x == NOTE for x in chg.wm_note), chg.to_string())
rep("V3 no other row carries the flag or an NA in wm_b/wm_p",
    sorted(b.index[b.wm_note != ""]) == [1, 35, 46, 101] and not ((b.wm_b == "NA") | (b.wm_p == "NA")).drop([1, 35, 46, 101]).any())

# ---------------------------------------------------------------- V4: Zheng SBP -> CKD rows by pandas
z = pd.read_excel(os.path.join(PL, "lit_C6/supp_zheng/File008.xlsx"), sheet_name="TableS10.MR-BBJ", header=None)
row = z[(z[0] == "Systolic blood pressure") & (z[1] == "CKD-BBJ") & (z[2] == "Inverse variance weighted")]
ex = pd.read_csv(os.path.join(V48, "renal_priors_extracted.csv"))
mine = ex[(ex.exposure == "SBP") & (ex.outcome == "CKD") & (ex.outcome_cohort == "BioBank Japan") & (ex.method == "Inverse variance weighted") & ex.study.str.startswith("Zheng") & ex.table.str.startswith("Table S10A")]
rep("V4 pandas read of Zheng S10A equals the extracted SBP -> CKD (BBJ) IVW row",
    len(row) == 1 and len(mine) == 1 and abs(float(row.iloc[0][4]) - float(mine.iloc[0].beta)) < 1e-12 and abs(float(row.iloc[0][5]) - float(mine.iloc[0].se)) < 1e-12,
    f"b {float(row.iloc[0][4]):.6f} SE {float(row.iloc[0][5]):.6f}")
n_z = (ex.study.str.startswith("Zheng")).sum()
rep("V4 extraction row count: 384 Zheng + 6 Clarke", n_z == 384 and (ex.study.str.startswith("Clarke")).sum() == 6, f"{n_z}")

io.open(os.path.join(V48, "logs", "88_verify_edata_v48.log"), "w", encoding="utf-8").write("\n".join(L) + "\n")
print(f"\n{fails} failure(s)")
raise SystemExit(1 if fails else 0)
