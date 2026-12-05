# -*- coding: utf-8 -*-
"""94_sbp_unadj_nullcorr.py -- SBP-source sensitivity analysis (Paper 4, v4.8), part 2 of 4: sampling-correlation matrices.

Spec: results/v48/sbp_unadj_PRESPEC.txt, Design, "Conditional F": R is the 17n null-SNP correlation estimated with each source's
SBP column, as script 17b does for A.

Method = 17n_null_corr_eur.py's primary estimator, unchanged: mle_trunc (truncated bivariate-normal MLE on |z| < 1, variances
free) on the LD-thinned complete-case backbone, then nearest_corr. The two functions are imported from 17n (one
implementation, not a copy); nothing of 17n that writes or logs is called. The BMI, T2D, LDL and CAD z vectors, the backbone
and the PLINK-pruned set are 17n's cached files, read only. For source S the SBP column is S's z (A: 17n's cached z_SBP;
B and C: 93's nullz_{B,C}.npy); the complete-case set is recomputed with that column, intersected with 17n's pruned set,
and all ten pairs are re-estimated on it, so each matrix comes from one SNP set, as 17n's does.

Known-answer (raises): with source A the matrix reproduces 17n's shipped mle_t1 matrix (results/v48/eur_null_corr_matrices.csv)
to its printed 6 decimals, and the thinned count equals 17n's summary.json.
Out: results/v48/sbp_unadj_null_corr_matrices.csv (same layout as 17n's, plus a `source` column; rows A, B, C);
     results/v48/sbp_unadj_null_corr_pairs.csv (n per pair, estimate, fitted SDs).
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

import importlib.util, io, json, os, sys, time
import numpy as np

BASE = P4_BASE
sys.path.insert(0, os.path.join(BASE, "scripts"))
os.environ["CKM_SPEC_LEDGER"] = os.path.join(BASE, "results/v48/logs/spec_provenance_sbp_unadj.jsonl")
import lib_spec  # noqa: E402

SPEC = "results/v48/sbp_unadj_PRESPEC.txt"
NC = os.path.join(BASE, "results/v48/eur_nullcorr")
WORK = os.path.join(BASE, "results/v48/sbp_unadj_work")
OUT_M = os.path.join(BASE, "results/v48/sbp_unadj_null_corr_matrices.csv")
OUT_P = os.path.join(BASE, "results/v48/sbp_unadj_null_corr_pairs.csv")
SHIPPED = os.path.join(BASE, "results/v48/eur_null_corr_matrices.csv")
TRAITS = ["BMI", "T2D", "LDL", "SBP", "CAD"]
LOGF = os.path.join(WORK, "progress.log")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [94] {msg}"
    print(line, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fail(msg):
    log("STOP: " + msg)
    raise SystemExit("94_sbp_unadj_nullcorr STOP: " + msg)


def main():
    log("=== 94_sbp_unadj_nullcorr.py start ===")
    lib_spec.start(__file__, [SPEC], outputs=[os.path.relpath(OUT_M, BASE), os.path.relpath(OUT_P, BASE)], log=log)
    for p in (OUT_M, OUT_P):
        if os.path.exists(p):
            fail(f"{os.path.basename(p)} exists; this script does not overwrite")
    for s in ("B", "C"):
        if not os.path.exists(os.path.join(WORK, f"stats_{s}.json.done")):
            fail(f"93 has not finished source {s}")
    spec = importlib.util.spec_from_file_location("n17", os.path.join(BASE, "scripts", "17n_null_corr_eur.py"))
    n17 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(n17)
    mle_trunc, nearest_corr = n17.mle_trunc, n17.nearest_corr

    rs = []
    with io.open(os.path.join(NC, "backbone.tsv"), encoding="utf-8") as f:
        f.readline()
        for ln in f:
            rs.append(ln.split("\t", 1)[0])
    pruned = set(x.strip() for x in io.open(os.path.join(NC, "prune.prune.in"), encoding="utf-8") if x.strip())
    inpr = np.array([r in pruned for r in rs])
    Z = {t: np.load(os.path.join(NC, f"z_{t}.npy")) for t in TRAITS}
    for t in TRAITS:
        if len(Z[t]) != len(rs):
            fail(f"17n z_{t} has {len(Z[t])} entries, backbone {len(rs)}")
    sbp = {"A": Z["SBP"], "B": np.load(os.path.join(WORK, "nullz_B.npy")), "C": np.load(os.path.join(WORK, "nullz_C.npy"))}
    summ17 = json.load(io.open(os.path.join(NC, "summary.json"), encoding="utf-8"))

    K = len(TRAITS)
    mats, pairs = {}, []
    for src in ["A", "B", "C"]:
        if len(sbp[src]) != len(rs):
            fail(f"SBP z of {src} has {len(sbp[src])} entries, backbone {len(rs)}")
        M = np.column_stack([sbp[src] if t == "SBP" else Z[t] for t in TRAITS])
        cc = np.all(np.isfinite(M), axis=1)
        keep = cc & inpr
        Mk = M[keep]
        n = int(keep.sum())
        log(f"[{src}] complete-case {int(cc.sum()):,}; LD-thinned complete-case {n:,}; var(z_SBP) {np.var(Mk[:, 3]):.3f}")
        if src == "A" and n != summ17["thinned"]:
            fail(f"known-answer: thinned A set {n} != 17n summary {summ17['thinned']}")
        if n < 30_000:
            fail(f"{src}: thinned set unexpectedly small ({n})")
        R = np.eye(K)
        for i in range(K):
            for j in range(i + 1, K):
                x, y = Mk[:, i], Mk[:, j]
                box = (np.abs(x) < 1) & (np.abs(y) < 1)
                r_, s1, s2 = mle_trunc(x[box], y[box], 1.0)
                R[i, j] = R[j, i] = r_
                pairs.append(dict(source=src, pair=f"{TRAITS[i]}-{TRAITS[j]}", n_thinned=n, n_pair_t1=int(box.sum()),
                                  mle_t1=r_, sd1=s1, sd2=s2))
        ev = float(np.linalg.eigvalsh(R).min())
        R2, rep = nearest_corr(R)
        mats[src] = (R2, ev, rep)
        log(f"[{src}] SBP row: " + ", ".join(f"{t} {R2[3, k]:+.6f}" for k, t in enumerate(TRAITS) if t != "SBP")
            + f"; min eigen {ev:.6f}; PSD repaired {rep}")

    # known-answer: A reproduces the shipped mle_t1 matrix as printed
    shipped = {}
    with io.open(SHIPPED, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split(",")
        for ln in f:
            t = ln.rstrip("\n").split(",")
            if t[0] == "mle_t1":
                shipped[t[1]] = t[2:2 + K]
    if sorted(shipped) != sorted(TRAITS):
        fail("shipped mle_t1 matrix not found in eur_null_corr_matrices.csv")
    RA = mats["A"][0]
    bad = [(a, b) for ia, a in enumerate(TRAITS) for ib, b in enumerate(TRAITS) if f"{RA[ia, ib]:.6f}" != shipped[a][ib]]
    if bad:
        fail(f"known-answer: recomputed A matrix differs from the shipped mle_t1 matrix at {bad[:4]}")
    log("[KAT] source A reproduces 17n's shipped mle_t1 matrix at all 25 printed cells")

    with io.open(OUT_M + ".tmp", "w", encoding="utf-8", newline="\n") as w:
        w.write("source,estimator,trait," + ",".join(TRAITS) + ",min_eigen,psd_repaired\n")
        for src in ["A", "B", "C"]:
            R2, ev, rep = mats[src]
            for a in range(K):
                w.write(f"{src},mle_t1,{TRAITS[a]}," + ",".join(f"{R2[a, b]:.6f}" for b in range(K)) + f",{ev:.6f},{int(rep)}\n")
    with io.open(OUT_P + ".tmp", "w", encoding="utf-8", newline="\n") as w:
        cols = list(pairs[0].keys())
        w.write(",".join(cols) + "\n")
        for r in pairs:
            w.write(",".join(repr(r[c]) if isinstance(r[c], float) else str(r[c]) for c in cols) + "\n")
    os.replace(OUT_M + ".tmp", OUT_M)
    os.replace(OUT_P + ".tmp", OUT_P)
    log(f"wrote {os.path.basename(OUT_M)} and {os.path.basename(OUT_P)}")


if __name__ == "__main__":
    main()
