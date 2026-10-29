# -*- coding: utf-8 -*-
"""Step 84 (v4.8, A2 task E-data item 2): is the European eGFR trait ln(eGFR), and what is its residual SD?
POST HOC documentation check; specification in results/v48/egfr_scale_SPEC.txt (written first).

sigma_j = se_j * sqrt(2 f_j (1 - f_j) N_j)  (residual SD of the GWAS phenotype, linear model).
Known-answer first: the same code must give ~1 for rank-inverse-normal / per-SD traits (BBJ EAS instruments, GLGC lipids,
Yengo BMI) and ~19 mmHg for Evangelou SBP; otherwise the method is not trusted for eGFR.

Writes results/v48/egfr_scale_v48.json and egfr_scale_v48.txt, and a progress log under results/v48/logs/.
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

import csv, io, os, math, json, statistics, sys, time

BASE = P4_BASE
RES = os.path.join(BASE, "results", "v48")
INS = os.path.join(BASE, "data", "instruments")
EGFR = os.path.join(CKM_ROOT, "paper 6/analysis/data/outcomes/eur_upgraded/eGFR_Stanzick2021_EUR.tsv")
os.makedirs(os.path.join(RES, "logs"), exist_ok=True)

L = []


def out(t=""):
    L.append(t)
    print(t, flush=True)


def die(m):
    raise SystemExit("FATAL: " + m)


def quart(v):
    v = sorted(v)
    n = len(v)
    return v[n // 4], v[n // 2], v[(3 * n) // 4]


def instr_sigma(path, min_se=0.0):
    sig = []
    n_na = 0
    with io.open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                eaf, se, N = float(r["eaf"]), float(r["se"]), float(r["N"])
            except ValueError:
                n_na += 1
                continue
            if not (0.01 <= eaf <= 0.99) or se < min_se or N <= 0:
                continue
            v = 2 * eaf * (1 - eaf) * N
            sig.append(se * math.sqrt(v))
    if not sig:
        die("empty instrument read " + path)
    q1, med, q3 = quart(sig)
    return dict(n=len(sig), n_missing_eaf=n_na, q1=q1, median=med, q3=q3)


def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/egfr_scale_SPEC.txt"], outputs=["results/v48/egfr_scale_v48.json", "results/v48/egfr_scale_v48.txt"], log=out)
    out("=== Step 84 (v4.8): residual SD of GWAS phenotypes from se * sqrt(2 f (1-f) N)  [POST HOC] ===")
    out("")
    # ------------------------------------------------ known-answer table and all continuous traits
    out("A. Instrument files (clumped instruments; median sigma_j and IQR; min se 0.0 except eGFR rows below)")
    out(f"{'file':26s} {'n':>4s} {'q1':>9s} {'median':>9s} {'q3':>9s}   expectation")
    expect = {
        "BMI": "Yengo 2018 per-SD: ~1 (BMI kg/m2 SD ~4.8 if native)",
        "SBP": "Evangelou 2018 per mmHg: ~19 (native)",
        "TG": "GLGC per-SD: ~1", "HDL": "GLGC per-SD: ~1", "TC": "GLGC per-SD: ~1", "LDL": "GLGC per-SD: ~1",
        "HbA1c": "MAGIC % units: ~0.5 (native %-HbA1c)", "eGFR": "to be determined",
    }
    inst = {}
    for t in ["BMI", "SBP", "TG", "HDL", "TC", "LDL", "HbA1c", "eGFR"]:
        for suffix, lab in (("", "EUR"), (".eas", "EAS")):
            p = os.path.join(INS, f"{t}{suffix}.clumped.tsv")
            if not os.path.exists(p):
                continue
            try:
                s = instr_sigma(p)
            except SystemExit:
                out(f"{t+suffix:26s} no usable rows (e.g. eaf missing)")
                continue
            inst[t + suffix] = s
            ex = expect.get(t, "") if suffix == "" else "BBJ RINT per-SD: ~1"
            out(f"{(t+suffix+' ['+lab+']'):26s} {s['n']:>4d} {s['q1']:9.4f} {s['median']:9.4f} {s['q3']:9.4f}   {ex}")
    out("")
    out("   eGFR instruments carry se printed to 4 decimals (e.g. 6e-04): sigma_j from them is rounding-limited per variant;")
    out("   the median over variants is not, because symmetric rounding cancels.")
    out("")

    # ------------------------------------------------ full-genome EUR eGFR
    if not os.path.exists(EGFR):
        die("eGFR source file not found")
    out(f"B. Full European eGFR file ({os.path.basename(EGFR)})")
    t0 = time.time()
    n_all = 0
    sig_c = []                  # common variants, no filter on se
    sum_se = sum_inv = 0.0
    sig_disc = []               # first-run estimator (se >= 0.002): selection-biased, kept only to show it is discarded
    with io.open(EGFR, encoding="utf-8") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ix = {k: hdr.index(k) for k in ("n", "effect_allele_frequency", "beta", "standard_error")}
        for line in f:
            n_all += 1
            if n_all % 2000000 == 0:
                print(f"   ... {n_all:,} rows, {len(sig_c):,} usable ({time.time()-t0:.0f}s)", flush=True)
            t = line.rstrip("\n").split("\t")
            try:
                N, fr, se = float(t[ix["n"]]), float(t[ix["effect_allele_frequency"]]), float(t[ix["standard_error"]])
            except (ValueError, IndexError):
                continue
            if N <= 0 or se <= 0 or not (0.01 <= fr <= 0.99):
                continue
            v = 2 * fr * (1 - fr) * N
            if se >= 0.002:
                sig_disc.append(se * math.sqrt(v))
            if 0.05 <= fr <= 0.95 and N >= 500000:
                sig_c.append(se * math.sqrt(v))
                sum_se += se
                sum_inv += 1.0 / math.sqrt(v)
    if n_all == 0 or not sig_c:
        die("empty read of the eGFR file")
    q1, med, q3 = quart(sig_c)
    ratio = sum_se / sum_inv
    dq1, dmed, dq3 = quart(sig_disc)
    out(f"   rows read {n_all:,}; common variants (0.05<=f<=0.95, N>=500,000), no filter on se: {len(sig_c):,}")
    out(f"   sigma_j: q1 {q1:.4f}  median {med:.4f}  q3 {q3:.4f};  ratio of sums sum(se)/sum(1/sqrt(2f(1-f)N)) = {ratio:.4f}")
    out(f"   (first-run estimator se >= 0.002, n={len(sig_disc):,}, median {dmed:.3f}: DISCARDED, selection on se; see SPEC Amendment 1)")
    out("")

    sig_med = med
    out("C. Reading")
    out(f"   Residual SD of the European eGFR trait: about {sig_med:.2f}. A per-SD trait would give 1.0.")
    out("   An SD of this size is that of natural-log eGFR; the Stanzick 2021 Methods (read separately) state the trait")
    out("   as ln(eGFR) from creatinine. The effect of one allele is therefore a change in ln(eGFR) (x100 ~ percent change).")
    out(f"   Conversion to per-SD of the GWAS phenotype: multiply a per-ln-unit exposure effect by {sig_med:.2f}; divide an")
    out(f"   outcome effect (change in ln eGFR) by {sig_med:.2f}.")

    # ------------------------------------------------ self-checks (known answers)
    print("\n--- SELF-CHECKS (known answers) ---")
    def med_of(k):
        return inst[k]["median"] if k in inst else None
    checks = [
        ("GLGC LDL instruments: sigma within 0.8-1.2", med_of("LDL") and 0.8 <= med_of("LDL") <= 1.2),
        ("GLGC TG instruments: sigma within 0.8-1.2", med_of("TG") and 0.8 <= med_of("TG") <= 1.2),
        ("Yengo BMI instruments: sigma within 0.8-1.2", med_of("BMI") and 0.8 <= med_of("BMI") <= 1.2),
        ("Evangelou SBP instruments: sigma within 14-24 mmHg", med_of("SBP") and 14 <= med_of("SBP") <= 24),
        ("BBJ EAS LDL/TG/HDL/TC instruments: sigma within 0.8-1.2",
         all(med_of(k) and 0.8 <= med_of(k) <= 1.2 for k in ("LDL.eas", "TG.eas", "HDL.eas", "TC.eas"))),
        ("EUR eGFR: sigma is far from 1 (per-SD trait ruled out)", sig_med < 0.5),
        ("EUR eGFR: ratio-of-sums agrees with the full-file median within 15%", abs(ratio - med) / med < 0.15),
        ("EUR eGFR: full-file median agrees with the instrument median within 25%",
         abs(med - inst["eGFR"]["median"]) / inst["eGFR"]["median"] < 0.25),
        ("at least 1,000,000 eGFR variants read", n_all > 1_000_000),
    ]
    ok = True
    for name, cond in checks:
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
        ok &= bool(cond)
    print(f"ALL CHECKS PASS: {ok}")

    res = dict(egfr_full_file=dict(rows=n_all, n_common=len(sig_c), q1=q1, median=med, q3=q3, ratio_of_sums=ratio,
                                   discarded_se_ge_0002_median=dmed),
               instruments=inst, checks_passed=ok)
    json.dump(res, io.open(os.path.join(RES, "egfr_scale_v48.json"), "w", encoding="utf-8"), indent=2)
    io.open(os.path.join(RES, "egfr_scale_v48.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
