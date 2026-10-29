# -*- coding: utf-8 -*-
"""82n (v4.8 gate G0, workstream B, step 2.1): pairwise sampling correlations among the East Asian exposures
BBJ BMI, BBJ CAD, AGEN T2D (and BBJ SBP, BBJ LDL for specification S5), from stringent null SNPs.

Prespecification (mvmr_eas_hf_PRESPEC.txt, COVARIANCE): null SNPs |z| < 1 in every exposure, LD-pruned,
HapMap3. This script follows that rule literally ('all3_null' for the three primary exposures, 'all5_null' for
the five-trait set) and reports two additions that do not replace it:
  * 'pair_null': SNPs with |z| < 1 in the two members only (more SNPs);
  * a range-restriction-corrected estimate for 'pair_null'. Truncating both z-scores to |z| < 1 attenuates a
    correlation to about 0.29 x its true value when the correlation is small, so the literal estimate is biased
    toward zero by construction. The correction inverts the exact truncated bivariate-normal correlation.
SEs are block-bootstrap SEs (2-Mb blocks resampled with replacement, 2000 draws, seed 12345).
No outcome data are read. Resumable: per-trait z vectors are cached in data/mvmr_eas/.

Run:  python 82n_null_corr_eas.py          (about 10-20 min; run in the background)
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

import os, sys, io, json, time, subprocess, itertools, hashlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_mvmr_eas as L
from lib_mvmr_eas import log

TRAITS = ["BMI", "CAD", "T2D", "SBP", "LDL"]
PRIMARY3 = ["BMI", "CAD", "T2D"]
BACKBONE = os.path.join(L.MV, "hm3_backbone.tsv")
OUT = os.path.join(L.RES, "eas_null_corr.tsv")
SEED = 12345
NBOOT = 2000
BLOCK = 2_000_000

# ---------------------------------------------------------------- backbone
def build_backbone():
    if os.path.exists(BACKBONE):
        return
    hm3 = {}
    with io.open(L.HM3, encoding="utf-8") as f:
        h = f.readline().split()
        assert h[:3] == ["SNP", "A1", "A2"], h
        for ln in f:
            s, a1, a2 = ln.split()[:3]
            hm3[s] = (a1.upper(), a2.upper())
    log(f"[backbone] HapMap3 list: {len(hm3):,} rsIDs")
    recs, nbim = L.read_bim(set(hm3))
    log(f"[backbone] panel bim lines {nbim:,}; HM3 rsIDs found on panel: {len(recs):,}")
    rows = []
    n_pal = n_mhc = n_allele = n_multi = 0
    for rs, lst in recs.items():
        a1h, a2h = hm3[rs]
        ok = [r for r in lst if L.alleles_compatible(r[2], r[3], a1h, a2h)]
        if not ok:
            n_allele += 1
            continue
        if len(ok) > 1:
            n_multi += 1
            continue
        c, bp, a1, a2 = ok[0]
        if L.palindromic(a1, a2):
            n_pal += 1
            continue
        if c == "6" and 25_000_000 <= int(bp) <= 35_000_000:
            n_mhc += 1
            continue
        rows.append((rs, c, bp, a1, a2))
    # drop positions claimed by more than one rsID
    cnt = {}
    for r in rows:
        cnt[(r[1], r[2])] = cnt.get((r[1], r[2]), 0) + 1
    rows = [r for r in rows if cnt[(r[1], r[2])] == 1]
    rows.sort(key=lambda r: (int(r[1]), int(r[2])))
    log(f"[backbone] dropped: allele-incompatible {n_allele}, multi-record {n_multi}, palindromic {n_pal}, "
        f"MHC {n_mhc}; kept {len(rows):,}")
    if len(rows) < 500_000:
        raise RuntimeError(f"backbone implausibly small: {len(rows)}")
    L.write_atomic(BACKBONE, "rsid\tchr\tpos\ta1\ta2\n" + "".join("\t".join(r) + "\n" for r in rows))

def load_backbone():
    rows = []
    with io.open(BACKBONE, encoding="utf-8") as f:
        f.readline()
        for ln in f:
            rows.append(ln.rstrip("\n").split("\t"))
    return rows

# ---------------------------------------------------------------- per-trait z (worker)
def zpath(name):
    return os.path.join(L.MV, f"hm3_z_{name}.npy")

def extract_z(name):
    rows = load_backbone()
    bh = L.set_hash(r[0] for r in rows)
    meta_p = zpath(name) + ".meta.json"
    if os.path.exists(zpath(name)) and os.path.exists(meta_p):
        m = json.load(open(meta_p))
        if m.get("backbone_hash") == bh and m.get("size") == os.path.getsize(L.SRC[name]["path"]):
            return name, m, "cached"
    wanted = {}
    for r in rows:
        wanted.setdefault((r[1], r[2]), []).append(r[0])
    hits, meta = L.stream_hits(name, wanted, log=lambda s: None)
    by = {}
    for t in hits:
        by.setdefault(t[0], []).append(t)
    z = np.full(len(rows), np.nan)
    n_found = n_allele_fail = n_multi = n_strand = 0
    for i, r in enumerate(rows):
        c = by.get(r[0])
        if not c:
            continue
        pk = L.pick_row(c, r[3], r[4])
        if pk is None:
            n_allele_fail += 1
            continue
        t, flip, strand, nm = pk
        if nm > 1:
            n_multi += 1
        n_strand += int(strand)
        b = float(t[6]); s = float(t[7])
        if not (s > 0) or b != b:
            continue
        z[i] = (-b if flip else b) / s
        n_found += 1
    meta.update(backbone_hash=bh, n_backbone=len(rows), n_found=n_found, n_allele_fail=n_allele_fail,
                n_multi_match=n_multi, n_strand_flipped=n_strand)
    if n_found < 0.5 * len(rows):
        raise RuntimeError(f"[{name}] only {n_found}/{len(rows)} backbone SNPs found: join is losing rows")
    np.save(zpath(name), z)
    json.dump(meta, open(meta_p, "w"), indent=1)
    return name, meta, "streamed"

# ---------------------------------------------------------------- range-restriction correction
def trunc_corr_table(ca=1.0, cb=1.0):
    """Correlation of (x, y) ~ bivariate N(0,1; rho) restricted to the box |x|<ca, |y|<cb, on a grid of rho.
    ca = cb = 1 is the prespecified |z|<1 box with unit-variance z; ca, cb = 1/sd(z) allow for inflated z (polygenic signal)."""
    gx, gw = np.polynomial.legendre.leggauss(160)
    X, Y = np.meshgrid(gx * ca, gx * cb, indexing="ij")
    W = np.outer(gw * ca, gw * cb)
    rhos = np.linspace(-0.95, 0.95, 381)
    out = []
    for r in rhos:
        q = (X * X - 2 * r * X * Y + Y * Y) / (2 * (1 - r * r))
        d = np.exp(-q) / (2 * np.pi * np.sqrt(1 - r * r))
        z = (d * W).sum()
        exy = (d * W * X * Y).sum() / z
        exx = (d * W * X * X).sum() / z
        eyy = (d * W * Y * Y).sum() / z
        out.append(exy / np.sqrt(exx * eyy))
    return rhos, np.array(out)

_TAB = None
def corrected(r, tab=None):
    global _TAB
    if tab is None:
        if _TAB is None:
            _TAB = trunc_corr_table()
        tab = _TAB
    rhos, rt = tab
    return np.interp(r, rt, rhos)

def self_test():
    """Known-answer: simulate, truncate, correct. Also the small-rho attenuation factor."""
    rng = np.random.default_rng(1)
    for rho in (0.3, -0.2, 0.0, 0.6):
        n = 4_000_000
        x = rng.standard_normal(n)
        y = rho * x + np.sqrt(1 - rho ** 2) * rng.standard_normal(n)
        m = (np.abs(x) < 1) & (np.abs(y) < 1)
        r = np.corrcoef(x[m], y[m])[0, 1]
        rc = float(corrected(r))
        log(f"[self-test] true rho {rho:+.2f}: truncated r {r:+.4f} (x{(r/rho if rho else float('nan')):.3f}), corrected {rc:+.4f}")
        if abs(rc - rho) > 0.01:
            raise RuntimeError(f"range-restriction correction failed known-answer: rho={rho} got {rc}")
    # LD-free sanity of the tabulated attenuation near zero
    rhos, rt = trunc_corr_table()
    k = np.argmin(np.abs(rhos - 0.05))
    log(f"[self-test] table: rho=0.05 -> truncated r {rt[k]:.4f}  (factor {rt[k]/rhos[k]:.3f})")

# ---------------------------------------------------------------- statistics
def block_stats(x, y, blk):
    ub, inv = np.unique(blk, return_inverse=True)
    nb = len(ub)
    S = np.zeros((nb, 6))
    S[:, 0] = np.bincount(inv, minlength=nb)
    S[:, 1] = np.bincount(inv, weights=x, minlength=nb)
    S[:, 2] = np.bincount(inv, weights=y, minlength=nb)
    S[:, 3] = np.bincount(inv, weights=x * x, minlength=nb)
    S[:, 4] = np.bincount(inv, weights=y * y, minlength=nb)
    S[:, 5] = np.bincount(inv, weights=x * y, minlength=nb)
    return S

def r_from(T):
    n, sx, sy, sxx, syy, sxy = (T[..., i] for i in range(6))
    cov = sxy / n - (sx / n) * (sy / n)
    vx = sxx / n - (sx / n) ** 2
    vy = syy / n - (sy / n) ** 2
    return cov / np.sqrt(vx * vy)

def boot(x, y, blk, rng, corr=False, tab_infl=None):
    S = block_stats(x, y, blk)
    r0 = float(r_from(S.sum(0)))
    nb = S.shape[0]
    cnt = rng.multinomial(nb, np.full(nb, 1.0 / nb), size=NBOOT)
    rb = r_from(cnt @ S)
    out = dict(r_raw=r0, se_raw=float(np.nanstd(rb, ddof=1)), n_blocks=nb)
    if corr:
        out["r_corr"] = float(corrected(r0))
        out["se_corr"] = float(np.nanstd(corrected(rb), ddof=1))
    if tab_infl is not None:
        out["r_corr_infl"] = float(corrected(r0, tab_infl))
        out["se_corr_infl"] = float(np.nanstd(corrected(rb, tab_infl), ddof=1))
    return out

# ---------------------------------------------------------------- main
def main():
    self_test()
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/eas_null_corr.tsv", "results/v48/eas_null_corr_meta.json"], log=log)
    build_backbone()
    rows = load_backbone()
    nb = len(rows)
    chrom = np.array([int(r[1]) for r in rows]); pos = np.array([int(r[2]) for r in rows])
    # per-trait z, in parallel processes (one pass over each GWAS)
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    t0 = time.time()
    metas = {}
    with ctx.Pool(len(TRAITS)) as pool:
        for name, meta, how in pool.imap_unordered(extract_z, TRAITS):
            metas[name] = meta
            log(f"[z] {name}: {how}; rows {meta['nrows']:,}; backbone {meta['n_backbone']:,}; found "
                f"{meta['n_found']:,}; allele-fail {meta['n_allele_fail']}; strand-flipped {meta['n_strand_flipped']}; "
                f"multi {meta['n_multi_match']}  ({time.time()-t0:.0f}s)")
    Z = np.column_stack([np.load(zpath(t)) for t in TRAITS])

    # LD pruning of the backbone (independent of z): SNPs present in the three primary exposures.
    # r2 < 0.1 in 500 kb, not 0.01 in 1 Mb: in a panel of n=481 the chance r2 exceeds 0.01 for ~3% of unlinked pairs,
    # so a 0.01 rule prunes ~99% of a dense HapMap3 set on noise (first attempt kept 9,940 of 1.0 M).
    pr_prefix = os.path.join(L.MV, "hm3_prune")
    keep_file = pr_prefix + ".prune.in"
    ids = np.array([r[0] for r in rows])
    present3 = ~np.isnan(Z[:, :3]).any(1)
    if not os.path.exists(keep_file):
        ext = os.path.join(L.MV, "hm3_prune_extract.txt")
        L.write_atomic(ext, "".join(s + "\n" for s in ids[present3]))
        cmd = [L.PLINK, "--bfile", L.PANEL, "--extract", ext, "--indep-pairwise", "500kb", "1", "0.1",
               "--memory", "2000", "--threads", "1", "--out", pr_prefix]
        log("[plink] " + " ".join(cmd))
        r = subprocess.run(cmd, capture_output=True, text=True)
        if not os.path.exists(keep_file):
            raise RuntimeError("PLINK prune failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])
    kept = set(open(keep_file).read().split())
    keep = np.array([s in kept for s in ids])
    log(f"[prune] backbone {nb:,}; present in BMI/CAD/T2D {present3.sum():,}; LD-pruned (r2<0.1, 500 kb): {keep.sum():,}")
    if keep.sum() < 20_000:
        raise RuntimeError("LD-pruned null set implausibly small")

    Zk = Z[keep]; ck = chrom[keep]; pk = pos[keep]
    blk = ck.astype(np.int64) * 1000 + pk // BLOCK
    # inflation diagnostic: variance of z within |z|<1 (N(0,1) gives 0.2911; inflation raises it)
    for j, t in enumerate(TRAITS):
        zz = Zk[:, j][~np.isnan(Zk[:, j])]
        sel = zz[np.abs(zz) < 1]
        log(f"[diag] {t}: n={len(zz):,}, P(|z|<1)={len(sel)/len(zz):.3f} (N(0,1): 0.683), var of z in box={sel.var():.4f} (0.2911)")

    # P(|z|<1) per trait among pruned SNPs: N(0,1) gives 0.683; less means inflated z (more polygenic signal)
    pin = [float((np.abs(Zk[:, j][~np.isnan(Zk[:, j])]) < 1).mean()) for j in range(5)]
    rng = np.random.default_rng(SEED)
    res = []
    absZ = np.abs(Zk)
    null_all3 = (absZ[:, :3] < 1).all(1) & ~np.isnan(Zk[:, :3]).any(1)
    null_all5 = (absZ < 1).all(1) & ~np.isnan(Zk).any(1)
    for a, b in itertools.combinations(range(5), 2):
        ta, tb = TRAITS[a], TRAITS[b]
        sets = []
        if a < 3 and b < 3:
            sets.append(("all3_null", null_all3, False))
        sets.append(("all5_null", null_all5, False))
        both = ~np.isnan(Zk[:, a]) & ~np.isnan(Zk[:, b])
        sets.append(("pair_null", both & (absZ[:, a] < 1) & (absZ[:, b] < 1), True))
        for sname, m, corr in sets:
            if m.sum() < 1000:
                raise RuntimeError(f"{ta}-{tb} {sname}: only {m.sum()} SNPs")
            tab_i = None
            if corr:
                from scipy.stats import norm
                ca, cb = (float(norm.ppf((1 + pin[j]) / 2)) for j in (a, b))
                tab_i = trunc_corr_table(ca, cb)
            d = boot(Zk[m, a], Zk[m, b], blk[m], rng, corr=corr, tab_infl=tab_i)
            res.append(dict(pair=f"{ta}-{tb}", trait_a=ta, trait_b=tb, set=sname, n_snps=int(m.sum()),
                            n_blocks=d["n_blocks"], r_raw=d["r_raw"], se_boot_raw=d["se_raw"],
                            r_rangecorr=d.get("r_corr", float("nan")), se_boot_rangecorr=d.get("se_corr", float("nan")),
                            r_rangecorr_infl=d.get("r_corr_infl", float("nan")), se_boot_rangecorr_infl=d.get("se_corr_infl", float("nan"))))
    cols = ["pair", "trait_a", "trait_b", "set", "n_snps", "n_blocks", "r_raw", "se_boot_raw", "r_rangecorr", "se_boot_rangecorr",
            "r_rangecorr_infl", "se_boot_rangecorr_infl"]
    txt = "\t".join(cols) + "\n"
    for d in res:
        txt += "\t".join(str(d[c]) if not isinstance(d[c], float) else f"{d[c]:.5f}" for c in cols) + "\n"
    # integrity: every pair x applicable set present, no duplicates
    keys = [(d["pair"], d["set"]) for d in res]
    assert len(keys) == len(set(keys))
    assert sum(1 for d in res if d["set"] == "all3_null") == 3
    assert sum(1 for d in res if d["set"] == "all5_null") == 10
    assert sum(1 for d in res if d["set"] == "pair_null") == 10
    L.write_atomic(OUT, txt)
    log(f"[done] wrote {OUT} ({len(res)} rows)")
    for d in res:
        log("  {pair:9s} {set:10s} n={n_snps:6d}  r_raw={r_raw:+.4f} (SE {se_boot_raw:.4f})  r_rangecorr={r_rangecorr:+.4f} (SE {se_boot_rangecorr:.4f})  inflation-aware={r_rangecorr_infl:+.4f} (SE {se_boot_rangecorr_infl:.4f})".format(**d))
    json.dump(dict(metas=metas, n_backbone=nb, n_pruned=int(keep.sum()), n_null_all3=int(null_all3.sum()),
                   n_null_all5=int(null_all5.sum()), seed=SEED, nboot=NBOOT, block=BLOCK),
              open(os.path.join(L.RES, "eas_null_corr_meta.json"), "w"), indent=1, default=str)

if __name__ == "__main__":
    main()
