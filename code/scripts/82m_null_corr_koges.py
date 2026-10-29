# -*- coding: utf-8 -*-
"""82m (v4.8 stage A2, task S-K; was 82kn until 2026-10-21 (v4.8 A2f); log file logs/82kn.log unchanged): KoGES-specific sampling correlations among KoGES BMI (KBMI), BBJ CAD and AGEN T2D
from stringent null SNPs, computed the same way as G0's 82n_null_corr_eas.py, whose functions are imported unchanged.

Spec note: results/v48/mvmr_koges_hf_SPEC.txt; clarification K-1 in results/v48/mvmr_eas_hf_DEVIATIONS.txt.
No outcome data are read.

Known answers first (each raises on failure):
  KA-0  82n's own range-restriction self-test.
  KA-1  the G0 present-in-BMI/CAD/T2D list recomputed here equals data/mvmr_eas/hm3_prune_extract.txt;
  KA-2  a PLINK re-run of G0's prune command reproduces data/mvmr_eas/hm3_prune.prune.in exactly;
  KA-3  the generic routine below, on the G0 inputs (5 traits, G0 prune.in), reproduces results/v48/eas_null_corr.tsv byte for byte;
  KA-4  KBMI, CAD and T2D z at every K_primary matrix SNP on the backbone equal bx/sx of data/v48_koges/model_K_primary.tsv.
Then: prune the SNPs present in KBMI, CAD and T2D (same PLINK rule), estimate all3_null and pair_null for the three pairs.
Out:  results/v48/koges_null_corr.tsv, results/v48/koges_null_corr_meta.json, results/v48/logs/82kn.log,
      data/v48_koges/hm3_prune_K.* and data/v48_koges/ka_prune_G0/* (PLINK files).
Run:  PYTHONUTF8=1 python 82m_null_corr_koges.py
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

import os, sys, io, json, time, itertools, subprocess, importlib.util, hashlib, csv
import numpy as np
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib_mvmr_eas as L


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


N82 = _load("n82", "82n_null_corr_eas.py")          # functions only; its main() is never called (it would write G0 files)

G0_MV = os.path.join(L.BASE, "data/mvmr_eas")
KMV = os.path.join(L.BASE, "data/v48_koges")
V48 = os.path.join(L.BASE, "results/v48")
LOGF = os.path.join(V48, "logs", "82kn.log")
OUT = os.path.join(V48, "koges_null_corr.tsv")
META = os.path.join(V48, "koges_null_corr_meta.json")
ADD1 = os.path.join(V48, "mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt")
ADD1_SHA = "bc94a6b82bf4358397c0d7e41525560ed57ac6d03e3a04e218e93712d71c8343"
COLS = ["pair", "trait_a", "trait_b", "set", "n_snps", "n_blocks", "r_raw", "se_boot_raw", "r_rangecorr", "se_boot_rangecorr",
        "r_rangecorr_infl", "se_boot_rangecorr_infl"]
os.makedirs(os.path.dirname(LOGF), exist_ok=True)


def log(m):
    s = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(s, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def need(c, m):
    if not c:
        log("ASSERTION FAILED: " + m)
        raise SystemExit("ASSERTION FAILED: " + m)


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def plink_exclusive(args, tag):
    """One PLINK process at a time machine-wide: wait while any other plink.exe is alive."""
    for i in range(360):
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq plink.exe", "/NH"], capture_output=True).stdout.decode("ascii", "replace")
        if "plink.exe" not in out.lower():
            break
        if i % 6 == 0:
            log(f"[plink-wait] {tag}: another plink.exe is running; waiting")
        time.sleep(10)
    else:
        raise SystemExit("another plink.exe ran for > 1 h; not starting a second one")
    cmd = [L.PLINK] + args + ["--memory", "2000", "--threads", "1"]
    log(f"[plink] {tag}: " + " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return r


def load_z(path, bh, nb):
    need(os.path.exists(path) and os.path.exists(path + ".meta.json"), f"missing z vector {path}")
    m = json.load(open(path + ".meta.json"))
    need(m.get("backbone_hash") == bh, f"{path}: backbone hash {m.get('backbone_hash')} != {bh}")
    z = np.load(path)
    need(z.shape == (nb,), f"{path}: shape {z.shape} != ({nb},)")
    nf = int((~np.isnan(z)).sum())
    need(nf == m["n_found"], f"{path}: {nf} non-missing != meta n_found {m['n_found']}")
    need(nf >= 0.5 * nb, f"{path}: only {nf}/{nb} found (empty or short read)")
    return z


def null_corr(Z, traits, keep, chrom, pos):
    """The loop of 82n.main(), generic over the trait list (first three = the model exposures).
    For 5 traits it is 82n.main()'s loop line for line; for 3 traits the 'all5_null' set does not exist."""
    Zk = Z[keep]; ck = chrom[keep]; pk = pos[keep]
    blk = ck.astype(np.int64) * 1000 + pk // N82.BLOCK
    nt = len(traits)
    diag = {}
    for j, t in enumerate(traits):
        zz = Zk[:, j][~np.isnan(Zk[:, j])]
        sel = zz[np.abs(zz) < 1]
        diag[t] = dict(n=int(len(zz)), p_in_box=float(len(sel) / len(zz)), var_in_box=float(sel.var()))
        log(f"[diag] {t}: n={len(zz):,}, P(|z|<1)={len(sel)/len(zz):.3f} (N(0,1): 0.683), var of z in box={sel.var():.4f} (0.2911)")
    pin = [float((np.abs(Zk[:, j][~np.isnan(Zk[:, j])]) < 1).mean()) for j in range(nt)]
    rng = np.random.default_rng(N82.SEED)
    res = []
    absZ = np.abs(Zk)
    null_all3 = (absZ[:, :3] < 1).all(1) & ~np.isnan(Zk[:, :3]).any(1)
    null_all5 = (absZ < 1).all(1) & ~np.isnan(Zk).any(1) if nt == 5 else None
    for a, b in itertools.combinations(range(nt), 2):
        ta, tb = traits[a], traits[b]
        sets = []
        if a < 3 and b < 3:
            sets.append(("all3_null", null_all3, False))
        if nt == 5:
            sets.append(("all5_null", null_all5, False))
        both = ~np.isnan(Zk[:, a]) & ~np.isnan(Zk[:, b])
        sets.append(("pair_null", both & (absZ[:, a] < 1) & (absZ[:, b] < 1), True))
        for sname, m, corr in sets:
            need(m.sum() >= 1000, f"{ta}-{tb} {sname}: only {m.sum()} SNPs")
            tab_i = None
            if corr:
                ca, cb = (float(norm.ppf((1 + pin[j]) / 2)) for j in (a, b))
                tab_i = N82.trunc_corr_table(ca, cb)
            d = N82.boot(Zk[m, a], Zk[m, b], blk[m], rng, corr=corr, tab_infl=tab_i)
            res.append(dict(pair=f"{ta}-{tb}", trait_a=ta, trait_b=tb, set=sname, n_snps=int(m.sum()),
                            n_blocks=d["n_blocks"], r_raw=d["r_raw"], se_boot_raw=d["se_raw"],
                            r_rangecorr=d.get("r_corr", float("nan")), se_boot_rangecorr=d.get("se_corr", float("nan")),
                            r_rangecorr_infl=d.get("r_corr_infl", float("nan")), se_boot_rangecorr_infl=d.get("se_corr_infl", float("nan"))))
    txt = "\t".join(COLS) + "\n"
    for d in res:
        txt += "\t".join(str(d[c]) if not isinstance(d[c], float) else f"{d[c]:.5f}" for c in COLS) + "\n"
    keys = [(d["pair"], d["set"]) for d in res]
    need(len(keys) == len(set(keys)), "duplicate (pair, set)")
    npairs = nt * (nt - 1) // 2
    need(sum(1 for d in res if d["set"] == "pair_null") == npairs, "pair_null count")
    need(sum(1 for d in res if d["set"] == "all3_null") == 3, "all3_null count")
    return res, txt, dict(pin=dict(zip(traits, pin)), diag=diag, n_pruned=int(keep.sum()),
                          n_null_all3=int(null_all3.sum()))


def prune(ids, present, prefix, tag):
    ext = prefix + "_extract.txt"
    L.write_atomic(ext, "".join(s + "\n" for s in ids[present]))
    keepf = prefix + ".prune.in"
    if os.path.exists(keepf):
        os.remove(keepf)                                  # never reuse a stale prune result
    r = plink_exclusive(["--bfile", L.PANEL, "--extract", ext, "--indep-pairwise", "500kb", "1", "0.1", "--out", prefix], tag)
    need(os.path.exists(keepf), f"PLINK prune {tag} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    lg = open(prefix + ".log", encoding="utf-8", errors="replace").read()
    need("--memory 2000" in lg and "--threads 1" in lg, f"{tag}: PLINK log does not show --memory 2000 --threads 1")
    kept = open(keepf).read().split()
    need(len(kept) >= 20_000, f"{tag}: LD-pruned null set implausibly small ({len(kept)})")
    return ext, keepf, set(kept)


def main():
    t0 = time.time()
    log("=== 82m_null_corr_koges.py ===")
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_koges_hf_SPEC.txt", "results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt", "results/v48/mvmr_eas_hf_DEVIATIONS.txt"], outputs=["results/v48/koges_null_corr.tsv", "results/v48/koges_null_corr_meta.json"], log=log)
    # ---------------------------------------------------------------- order: addendum pinned and older than inputs and outputs
    need(sha256(ADD1) == ADD1_SHA, "addendum sha256 changed")
    am = os.path.getmtime(ADD1)
    kfiles = [os.path.join(dp, f) for dp, _, fs in os.walk(KMV) for f in fs]
    need(len(kfiles) >= 20, f"KoGES file enumeration too small: {len(kfiles)}")
    need(all(os.path.getmtime(p) > am for p in kfiles), "a data/v48_koges file predates the addendum")
    for p in (OUT, META):
        need(not os.path.exists(p) or os.path.getmtime(p) > am, f"{p} predates the addendum")
    log(f"[order] addendum sha256 {ADD1_SHA[:12]}... == pinned; mtime {time.strftime('%H:%M:%S', time.localtime(am))} "
        f"< all {len(kfiles)} files in data/v48_koges")

    # ---------------------------------------------------------------- KA-0
    N82.self_test()
    log("[KA-0] 82n range-restriction self-test passed")

    # ---------------------------------------------------------------- backbone and z vectors
    rows = N82.load_backbone()
    nb = len(rows)
    need(nb == 1_076_867, f"backbone size {nb}")
    bh = L.set_hash(r[0] for r in rows)
    ids = np.array([r[0] for r in rows])
    chrom = np.array([int(r[1]) for r in rows]); pos = np.array([int(r[2]) for r in rows])
    G0T = ["BMI", "CAD", "T2D", "SBP", "LDL"]
    Zg = np.column_stack([load_z(os.path.join(G0_MV, f"hm3_z_{t}.npy"), bh, nb) for t in G0T])

    # ---------------------------------------------------------------- KA-1: present-in-3 list
    present_g0 = ~np.isnan(Zg[:, :3]).any(1)
    g0_ext = [s for s in open(os.path.join(G0_MV, "hm3_prune_extract.txt")).read().split()]
    need(list(ids[present_g0]) == g0_ext, "KA-1: recomputed G0 present-in-3 list != hm3_prune_extract.txt")
    log(f"[KA-1] G0 present-in-BMI/CAD/T2D list reproduced ({len(g0_ext):,} SNPs)")

    # ---------------------------------------------------------------- KA-2: PLINK re-run of the G0 prune
    kadir = os.path.join(KMV, "ka_prune_G0"); os.makedirs(kadir, exist_ok=True)
    _, ka_keepf, _ = prune(ids, present_g0, os.path.join(kadir, "hm3_prune_G0rerun"), "KA-2 G0 prune re-run")
    need(open(ka_keepf).read() == open(os.path.join(G0_MV, "hm3_prune.prune.in")).read(),
         "KA-2: PLINK re-run of the G0 prune differs from data/mvmr_eas/hm3_prune.prune.in")
    g0_kept = set(open(os.path.join(G0_MV, "hm3_prune.prune.in")).read().split())
    log(f"[KA-2] PLINK re-run reproduces G0 hm3_prune.prune.in byte for byte ({len(g0_kept):,} SNPs)")

    # ---------------------------------------------------------------- KA-3: G0 table reproduced
    keep_g0 = np.array([s in g0_kept for s in ids])
    _, txt_g0, _ = null_corr(Zg, G0T, keep_g0, chrom, pos)
    shipped = open(os.path.join(V48, "eas_null_corr.tsv"), encoding="utf-8").read()
    need(txt_g0 == shipped, "KA-3: generic routine does not reproduce results/v48/eas_null_corr.tsv")
    log(f"[KA-3] generic routine reproduces results/v48/eas_null_corr.tsv byte for byte ({txt_g0.count(chr(10)) - 1} rows)")

    # ---------------------------------------------------------------- KoGES z vector; KA-4 sign/scale against the matrix
    KT = ["KBMI", "CAD", "T2D"]
    zK = load_z(os.path.join(KMV, "hm3_z_KBMI.npy"), bh, nb)
    Zk = np.column_stack([zK, Zg[:, 1], Zg[:, 2]])
    idx = {s: i for i, s in enumerate(ids)}
    # Clumped lead variants are mostly not HapMap3 SNPs (first run: 48 of 164 K_primary rows on the backbone), so the check
    # runs over the union of the three KoGES matrices, each exposure column it carries; floor 30 SNP-exposure pairs per trait.
    n_chk = {t: 0 for t in KT}; worst = 0.0; seen = set()
    for mf, nexp, ex in (("model_K_primary.tsv", 164, KT), ("model_K_S2_kbmi_cad.tsv", 58, ["KBMI", "CAD"]),
                         ("model_K_S1_univariable.tsv", 25, ["KBMI"])):
        mrows = list(csv.DictReader(io.open(os.path.join(KMV, mf), encoding="utf-8"), delimiter="\t"))
        need(len(mrows) == nexp, f"{mf} rows {len(mrows)} != {nexp}")
        for r in mrows:
            i = idx.get(r["SNP"])
            if i is None:
                continue
            for t in ex:
                if (r["SNP"], t) in seen:
                    continue
                seen.add((r["SNP"], t))
                j = KT.index(t)
                zm = float(r["bx_" + t]) / float(r["sx_" + t])
                need(np.isfinite(Zk[i, j]), f"KA-4: {r['SNP']} {t} missing on the backbone but present in {mf}")
                worst = max(worst, abs(Zk[i, j] - zm))
                n_chk[t] += 1
    need(min(n_chk.values()) >= 30, f"KA-4: too few matrix SNPs on the backbone: {n_chk}")
    need(worst < 1e-9, f"KA-4: backbone z differs from matrix bx/sx by {worst}")
    log(f"[KA-4] backbone z equal matrix bx/sx (max |diff| {worst:.1e}) at SNP-exposure pairs {n_chk} over the 3 KoGES matrices")

    # ---------------------------------------------------------------- KoGES prune and estimate
    present_k = ~np.isnan(Zk).any(1)
    log(f"[prune] SNPs present in KBMI, CAD and T2D: {present_k.sum():,} (G0 BMI/CAD/T2D: {present_g0.sum():,})")
    _, keepf, kept = prune(ids, present_k, os.path.join(KMV, "hm3_prune_K"), "KoGES prune")
    keep_k = np.array([s in kept for s in ids])
    log(f"[prune] LD-pruned (r2<0.1, 500 kb): {keep_k.sum():,}; shared with the G0 pruned set: {len(kept & g0_kept):,}")
    res, txt, extra = null_corr(Zk, KT, keep_k, chrom, pos)
    L.write_atomic(OUT, txt)
    for d in res:
        log("  {pair:9s} {set:10s} n={n_snps:6d}  r_raw={r_raw:+.4f} (SE {se_boot_raw:.4f})  r_rangecorr={r_rangecorr:+.4f} "
            "(SE {se_boot_rangecorr:.4f})  inflation-aware={r_rangecorr_infl:+.4f} (SE {se_boot_rangecorr_infl:.4f})".format(**d))
    meta = dict(script="82m_null_corr_koges.py", traits=KT, addendum_sha256=ADD1_SHA, n_backbone=nb, backbone_hash=bh,
                n_present_all3=int(present_k.sum()), prune_rule="PLINK --indep-pairwise 500kb 1 0.1 --memory 2000 --threads 1",
                prune_in=os.path.relpath(keepf, L.BASE), prune_in_sha256=sha256(keepf), seed=N82.SEED, nboot=N82.NBOOT,
                block=N82.BLOCK, estimated_correlation="pair_null r_rangecorr_infl (K-1, as G0 D3-1)",
                known_answers=dict(KA0="82n self-test passed", KA1=f"G0 present list reproduced ({len(g0_ext)})",
                                   KA2="PLINK re-run reproduces G0 hm3_prune.prune.in", KA3="eas_null_corr.tsv reproduced byte for byte",
                                   KA4=f"z == bx/sx (max diff {worst:.1e}) at SNP-exposure pairs {n_chk} (union of 3 KoGES matrices)"),
                z_sources={"KBMI": "data/v48_koges/hm3_z_KBMI.npy", "CAD": "data/mvmr_eas/hm3_z_CAD.npy",
                           "T2D": "data/mvmr_eas/hm3_z_T2D.npy"},
                output_sha256=sha256(OUT), seconds=round(time.time() - t0, 1), **extra)
    json.dump(meta, open(META, "w"), indent=1)
    need(os.path.getmtime(OUT) > am and os.path.getmtime(META) > am, "an output predates the addendum")
    log(f"[done] wrote {os.path.relpath(OUT, L.BASE)} ({len(res)} rows) and koges_null_corr_meta.json in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
