# -*- coding: utf-8 -*-
"""17n_null_corr_eur.py  (v4.8 gate G0, step 4: decision D25 + rule A3, European covariance fix)

Pairwise SAMPLING correlation among the five European MVMR exposure GWAS
(BMI Yengo 2018, T2D Xue 2018, LDL GLGC 2021, SBP Evangelou 2018, CAD Aragam 2022), all of which
contain UK Biobank, estimated from stringent null SNPs. This is the matrix that MVMR::qhet_mvmr
(pcor) and MVMR::phenocov_mvmr expect; the shipped script 17 used cor(BX) instead.

Backbone : HapMap3 SNPs (lhcmr_eas_refs/w_hm3.snplist) present in the 1000G EUR panel, biallelic
           SNVs, non-palindromic, alleles compatible with HM3, MHC (chr6:25-35 Mb) removed.
           z-scores are read from the SAME files and columns as 13a_mvmr_extract.py (lib_formats.FORMATS;
           SBP by panel chr:pos as in 13a) and aligned to the panel A1 allele.
LD-thin  : PLINK --indep-pairwise 500kb 1 0.1 --maf 0.01 on the 1000G EUR panel over the complete-case
           backbone (z-agnostic, so null selection after pruning does not depend on LD).
Estimates (per pair):
  naive_all5   Pearson r on SNPs with |z| < 1 in ALL five traits (the brief's literal rule).
  naive_pair   Pearson r on SNPs with |z| < 1 in the two members of the pair.
  inv_unitvar  method-of-moments inversion of naive_pair, assuming unit z variance (same correction as the
               East Asian arm, 82n): truncation to |z| < 1 shrinks a small correlation to ~0.29 x its value.
  mle_t{0.5,1,1.96}  maximum-likelihood truncated bivariate normal on the box |z| < t, variances FREE
               (absorbs polygenic inflation of the null core). mle_t1 is PRIMARY; t = 0.5 and 1.96 show
               whether polygenic leakage moves the estimate (leakage would grow with t).
SEs      : delete-one-block jackknife, 100 contiguous genomic blocks.
Known-answer checks (raise on failure): simulated truncated bivariate normals are recovered by the MLE and
the unit-variance inversion; panel positions agree with Yengo positions; counts are non-trivial.
No outcome data are read. Resumable: per-trait z vectors are checkpointed in results/v48/eur_nullcorr/.

Run (background):  PYTHONUTF8=1 python -u 17n_null_corr_eur.py > ../results/v48/eur_nullcorr/run.log 2>&1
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

import io, os, sys, math, time, json, subprocess
import numpy as np
from scipy import optimize, stats
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_formats import FORMATS, ROOT, _open

BASE = os.path.join(ROOT, "paper 4/independent_build")
RES = os.path.join(BASE, "results/v48")
OUT = os.path.join(RES, "eur_nullcorr")
os.makedirs(OUT, exist_ok=True)
PLINK = os.path.join(ROOT, "lhcmr_eas_refs/tools/plink.exe")
PANEL = os.path.join(ROOT, "paper 6/analysis/g1000_eur/g1000_eur")
HM3 = os.path.join(ROOT, "lhcmr_eas_refs/w_hm3.snplist")
SBP_RAW = os.path.join(BASE, "data/raw/SBP_Evangelou2018_EUR.txt.gz")   # same file as 13a
TRAITS = ["BMI", "T2D", "LDL", "SBP", "CAD"]
THRESH = [0.5, 1.0, 1.96]
NBLOCK = 100
LOGF = os.path.join(OUT, "progress.log")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def palindromic(a1, a2):
    return {a1, a2} in ({"A", "T"}, {"C", "G"})


COMP = {"A": "T", "T": "A", "C": "G", "G": "C"}


# ------------------------------------------------------------------ 1. backbone (HM3 x EUR panel)
def build_backbone():
    path = os.path.join(OUT, "backbone.tsv")
    if os.path.exists(path + ".done"):
        rs, ch, bp, a1, a2 = [], [], [], [], []
        with io.open(path, encoding="utf-8") as f:
            f.readline()
            for ln in f:
                t = ln.rstrip("\n").split("\t")
                rs.append(t[0]); ch.append(int(t[1])); bp.append(int(t[2])); a1.append(t[3]); a2.append(t[4])
        log(f"[backbone] resumed: {len(rs):,} SNPs")
        return rs, np.array(ch), np.array(bp), a1, a2
    hm3 = {}
    with io.open(HM3, encoding="utf-8") as f:
        h = f.readline().split()
        assert h[:3] == ["SNP", "A1", "A2"], h
        for ln in f:
            s, x1, x2 = ln.split()[:3]
            hm3[s] = (x1.upper(), x2.upper())
    log(f"[backbone] HapMap3 list: {len(hm3):,}")
    if len(hm3) < 1_000_000:
        raise RuntimeError("HapMap3 list unexpectedly small")
    seen = {}
    nb = 0
    with io.open(PANEL + ".bim", encoding="utf-8", errors="replace") as f:
        for ln in f:
            nb += 1
            p = ln.split()
            if len(p) < 6 or p[1] not in hm3:
                continue
            seen.setdefault(p[1], []).append((p[0], int(p[3]), p[4].upper(), p[5].upper()))
    log(f"[backbone] panel bim lines {nb:,}; HM3 rsIDs on panel {len(seen):,}")
    keep = []
    n_multi = n_allele = n_pal = n_mhc = n_auto = 0
    for rs, lst in seen.items():
        if len(lst) > 1:
            n_multi += 1; continue
        c, bp, a1, a2 = lst[0]
        if c not in [str(i) for i in range(1, 23)]:
            n_auto += 1; continue
        if not (len(a1) == 1 and len(a2) == 1 and a1 in "ACGT" and a2 in "ACGT"):
            n_allele += 1; continue
        h1, h2 = hm3[rs]
        if {a1, a2} != {h1, h2} and {a1, a2} != {COMP.get(h1), COMP.get(h2)}:
            n_allele += 1; continue
        if palindromic(a1, a2):
            n_pal += 1; continue
        if c == "6" and 25_000_000 <= bp <= 35_000_000:
            n_mhc += 1; continue
        keep.append((rs, int(c), bp, a1, a2))
    keep.sort(key=lambda r: (r[1], r[2]))
    log(f"[backbone] kept {len(keep):,} (dropped: multi {n_multi}, non-autosomal {n_auto}, allele {n_allele}, "
        f"palindromic {n_pal}, MHC {n_mhc})")
    if len(keep) < 900_000:
        raise RuntimeError("backbone unexpectedly small")
    with io.open(path, "w", encoding="utf-8", newline="") as w:
        w.write("SNP\tCHR\tBP\tA1\tA2\n")
        for r in keep:
            w.write("\t".join(map(str, r)) + "\n")
    with io.open(path + ".done", "w") as w:
        w.write(str(len(keep)))
    return ([r[0] for r in keep], np.array([r[1] for r in keep]), np.array([r[2] for r in keep]),
            [r[3] for r in keep], [r[4] for r in keep])


# ------------------------------------------------------------------ 2. per-trait z (checkpointed)
def save_z(node, z, stats_d):
    path = os.path.join(OUT, f"z_{node}.npy")
    np.save(path, z)
    with io.open(path + ".done", "w", encoding="utf-8") as w:
        json.dump(stats_d, w)


def load_z(node):
    path = os.path.join(OUT, f"z_{node}.npy")
    if os.path.exists(path + ".done"):
        with io.open(path + ".done", encoding="utf-8") as f:
            st = json.load(f)
        return np.load(path), st
    return None, None


def align(ea, oa, a1, a2):
    if ea == a1 and oa == a2:
        return 1.0
    if ea == a2 and oa == a1:
        return -1.0
    return 0.0


def extract_standard(node, idx_of, a1s, a2s, extra_pos=None):
    cfg = FORMATS[node]; C = cfg["cols"]; path = os.path.join(ROOT, cfg["path"])
    z = np.full(len(a1s), np.nan); dup = np.zeros(len(a1s), bool)
    n = nf = nmis = 0
    with _open(path) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ws = False
        if len(hdr) < 5:
            hdr = hdr[0].split(); ws = True
        ix = {k: hdr.index(v) for k, v in C.items() if v is not None and v in hdr}
        for k in ("snp", "ea", "oa", "beta", "se"):
            if k not in ix:
                raise KeyError(f"{node}: column {k} missing; header {hdr[:10]}")
        isnp = ix["snp"]; ncol = len(hdr)
        for ln in f:
            n += 1
            if n % 5_000_000 == 0:
                log(f"  [{node}] {n:,} lines, {nf:,} backbone hits")
            if not ws and isnp == 0:
                rs = ln.split("\t", 1)[0].strip()
            elif not ws and isnp == ncol - 1:
                rs = ln.rstrip("\n").rsplit("\t", 1)[-1].strip()
            else:
                t = ln.split() if ws else ln.rstrip("\n").split("\t")
                if len(t) <= isnp:
                    continue
                rs = t[isnp].strip()
            j = idx_of.get(rs)
            if j is None:
                continue
            t = ln.split() if ws else ln.rstrip("\n").split("\t")
            if len(t) != ncol:
                t = ln.split()
                if len(t) != ncol:
                    continue
            try:
                ea = t[ix["ea"]].strip().upper(); oa = t[ix["oa"]].strip().upper()
                b = float(t[ix["beta"]]); se = float(t[ix["se"]])
            except (ValueError, IndexError):
                continue
            if not (se > 0) or not math.isfinite(b):
                continue
            s = align(ea, oa, a1s[j], a2s[j])
            if s == 0.0:
                nmis += 1; continue
            if not np.isnan(z[j]):
                dup[j] = True
            z[j] = s * b / se
            nf += 1
    z[dup] = np.nan
    st = dict(lines=n, hits=nf, allele_mismatch=nmis, duplicates=int(dup.sum()),
              nonmissing=int(np.isfinite(z).sum()))
    return z, st


def extract_sbp(posidx, a1s, a2s):
    z = np.full(len(a1s), np.nan); dup = np.zeros(len(a1s), bool)
    n = nf = nmis = 0
    import gzip
    with gzip.open(SBP_RAW, "rt", errors="replace") as f:
        hdr = f.readline().split()
        ix = {c: hdr.index(c) for c in ["MarkerName", "Allele1", "Allele2", "Effect", "StdErr"]}
        for ln in f:
            n += 1
            t = ln.split()
            try:
                mk = t[ix["MarkerName"]].split(":")
                j = posidx.get((int(mk[0]), int(mk[1])))
            except (IndexError, ValueError):
                continue
            if j is None:
                continue
            try:
                ea = t[ix["Allele1"]].upper(); oa = t[ix["Allele2"]].upper()
                b = float(t[ix["Effect"]]); se = float(t[ix["StdErr"]])
            except (ValueError, IndexError):
                continue
            if not (se > 0):
                continue
            s = align(ea, oa, a1s[j], a2s[j])
            if s == 0.0:
                nmis += 1; continue        # INDEL records at the same position land here
            if not np.isnan(z[j]):
                dup[j] = True
            z[j] = s * b / se
            nf += 1
    z[dup] = np.nan
    return z, dict(lines=n, hits=nf, allele_mismatch=nmis, duplicates=int(dup.sum()),
                   nonmissing=int(np.isfinite(z).sum()))


def check_positions(rs, ch, bp):
    """Known-answer: Yengo CHR/POS (hg19) must agree with the 1000G EUR panel positions used for SBP."""
    cfg = FORMATS["BMI"]; path = os.path.join(ROOT, cfg["path"])
    want = {r: (c, p) for r, c, p in zip(rs, ch.tolist(), bp.tolist())}
    agree = tot = 0
    with _open(path) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ic, ip, isn = hdr.index("CHR"), hdr.index("POS"), hdr.index("SNP")
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            r = t[isn]
            if r in want:
                tot += 1
                try:
                    if (int(t[ic]), int(t[ip])) == want[r]:
                        agree += 1
                except ValueError:
                    pass
    frac = agree / max(tot, 1)
    log(f"[check] Yengo vs panel positions: {agree:,}/{tot:,} agree ({frac:.4f})")
    if tot < 500_000 or frac < 0.99:
        raise RuntimeError("panel/Yengo position agreement failed: SBP chr:pos mapping not trustworthy")
    return frac


# ------------------------------------------------------------------ 3. PLINK prune (one PLINK at a time)
def other_plink_running():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq plink.exe", "/NH"], capture_output=True, text=True,
                       errors="replace")
    return "plink.exe" in (r.stdout or "").lower()


def prune(rs_cc):
    prefix = os.path.join(OUT, "prune")
    if os.path.exists(prefix + ".prune.in") and os.path.exists(prefix + ".done"):
        with io.open(prefix + ".prune.in", encoding="utf-8") as f:
            s = set(x.strip() for x in f if x.strip())
        log(f"[prune] resumed: {len(s):,} SNPs")
        return s
    ext = os.path.join(OUT, "prune_extract.txt")
    with io.open(ext, "w", encoding="utf-8", newline="") as w:
        for r in rs_cc:
            w.write(r + "\n")
    waited = 0
    while other_plink_running():
        if waited % 300 == 0:
            log(f"[prune] another plink.exe is running; waiting ({waited}s)")
        time.sleep(30); waited += 30
    cmd = [PLINK, "--bfile", PANEL, "--extract", ext, "--maf", "0.01", "--indep-pairwise", "500kb", "1", "0.1",
           "--memory", "2000", "--threads", "1", "--out", prefix]
    log("[prune] " + " ".join(cmd[1:]))
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if not os.path.exists(prefix + ".prune.in"):
        raise RuntimeError("PLINK prune failed:\n" + r.stdout[-2000:] + r.stderr[-2000:])
    with io.open(prefix + ".prune.in", encoding="utf-8") as f:
        s = set(x.strip() for x in f if x.strip())
    log(f"[prune] {len(s):,} of {len(rs_cc):,} SNPs kept ({time.time()-t0:.0f}s)")
    if len(s) < 30_000:
        raise RuntimeError("pruned set unexpectedly small")
    with io.open(prefix + ".done", "w") as w:
        w.write(str(len(s)))
    return s


# ------------------------------------------------------------------ 4. estimators
GLX, GLW = np.polynomial.legendre.leggauss(160)


def box_prob(a, b, r):
    """P(|U|<a, |V|<b), (U,V) standard bivariate normal with correlation r (Gauss-Legendre in U)."""
    u = a * GLX; w = a * GLW
    s = math.sqrt(1.0 - r * r)
    inner = stats.norm.cdf((b - r * u) / s) - stats.norm.cdf((-b - r * u) / s)
    return float(np.sum(w * stats.norm.pdf(u) * inner))


def trunc_corr_unit(r, t):
    """Correlation of a unit-variance bivariate normal (corr r) restricted to |u|<t, |v|<t (2-D quadrature)."""
    u = t * GLX; w = t * GLW
    U, V = np.meshgrid(u, u, indexing="ij"); W = np.outer(w, w)
    q = (U * U - 2 * r * U * V + V * V) / (1 - r * r)
    dens = W * np.exp(-0.5 * q)
    m = dens.sum()
    return float((dens * U * V).sum() / m / ((dens * U * U).sum() / m))


def invert_unit(r_obs, t):
    f = lambda r: trunc_corr_unit(r, t) - r_obs
    return optimize.brentq(f, -0.95, 0.95, xtol=1e-10)


def mle_trunc(x, y, t):
    n = len(x)
    sx = max(np.std(x), 0.05); sy = max(np.std(y), 0.05)
    r0 = np.corrcoef(x, y)[0, 1]
    vt = 1 - 2 * t * stats.norm.pdf(t) / (2 * stats.norm.cdf(t) - 1)   # var of N(0,1) truncated to |z|<t
    th0 = np.array([math.log(sx / math.sqrt(vt)), math.log(sy / math.sqrt(vt)), math.atanh(np.clip(r0 / vt, -0.9, 0.9))])
    xx = x * x; yy = y * y; xy = x * y
    Sxx, Syy, Sxy = xx.sum(), yy.sum(), xy.sum()

    def nll(th):
        s1, s2, r = math.exp(th[0]), math.exp(th[1]), math.tanh(th[2])
        if abs(r) > 0.999:
            return 1e300
        q = (Sxx / s1 ** 2 - 2 * r * Sxy / (s1 * s2) + Syy / s2 ** 2) / (1 - r * r)
        ll = -n * math.log(2 * math.pi * s1 * s2 * math.sqrt(1 - r * r)) - 0.5 * q
        P = box_prob(t / s1, t / s2, r)
        if P <= 0:
            return 1e300
        return -(ll - n * math.log(P))

    res = optimize.minimize(nll, th0, method="Nelder-Mead",
                            options=dict(xatol=1e-7, fatol=1e-7, maxiter=4000, maxfev=8000))
    if not res.success:
        res = optimize.minimize(nll, res.x, method="Nelder-Mead",
                                options=dict(xatol=1e-7, fatol=1e-7, maxiter=8000, maxfev=16000))
    if not res.success:
        raise RuntimeError(f"truncated MLE did not converge: {res.message}")
    return math.tanh(res.x[2]), math.exp(res.x[0]), math.exp(res.x[1])


def known_answer_tests():
    rng = np.random.default_rng(20261020)
    for rho, s1, s2 in [(0.20, 1.30, 1.10), (-0.12, 1.05, 1.20), (0.0, 1.0, 1.0)]:
        cov = [[s1 * s1, rho * s1 * s2], [rho * s1 * s2, s2 * s2]]
        Z = rng.multivariate_normal([0, 0], cov, size=400_000)
        m = (np.abs(Z[:, 0]) < 1) & (np.abs(Z[:, 1]) < 1)
        x, y = Z[m, 0], Z[m, 1]
        r_mle, a, b = mle_trunc(x, y, 1.0)
        r_naive = np.corrcoef(x, y)[0, 1]
        log(f"[KAT] true rho {rho:+.3f} (sd {s1},{s2}) n_box {m.sum():,}: naive {r_naive:+.4f}  "
            f"MLE {r_mle:+.4f} (sd {a:.3f},{b:.3f})")
        if abs(r_mle - rho) > 0.03 or abs(a - s1) > 0.08 or abs(b - s2) > 0.08:
            raise RuntimeError("known-answer test failed: truncated MLE does not recover the simulated values")
        if rho != 0 and not (abs(r_naive) < abs(rho) * 0.6):
            raise RuntimeError("known-answer test failed: naive truncated r is not attenuated as expected")
    # unit-variance inversion: exact attenuation factor at small rho should be ~0.29 at t = 1
    fac = trunc_corr_unit(0.01, 1.0) / 0.01
    log(f"[KAT] unit-variance attenuation factor at |z|<1: {fac:.4f}")
    if not (0.25 < fac < 0.33):
        raise RuntimeError("known-answer test failed: attenuation factor out of range")
    if abs(invert_unit(trunc_corr_unit(0.15, 1.0), 1.0) - 0.15) > 1e-6:
        raise RuntimeError("known-answer test failed: inversion")


def jackknife(fun, n, blocks):
    G = blocks.max() + 1
    est = []
    for g in range(G):
        keep = blocks != g
        est.append(fun(keep))
    est = np.array(est)
    return math.sqrt((G - 1) / G * np.sum((est - est.mean()) ** 2))


def nearest_corr(R):
    w, V = np.linalg.eigh(R)
    if w.min() > 1e-8:
        return R, False
    w = np.clip(w, 1e-6, None)
    A = V @ np.diag(w) @ V.T
    d = np.sqrt(np.diag(A))
    return A / np.outer(d, d), True


# ------------------------------------------------------------------ main
def main():
    log("=== 17n_null_corr_eur.py start ===")
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/eur_null_corr.csv", "results/v48/eur_null_corr_matrices.csv"], log=log)
    known_answer_tests()
    rs, ch, bp, a1s, a2s = build_backbone()
    idx_of = {r: i for i, r in enumerate(rs)}
    posidx = {(int(c), int(p)): i for i, (c, p) in enumerate(zip(ch.tolist(), bp.tolist()))}
    if not os.path.exists(os.path.join(OUT, "poscheck.done")):
        frac = check_positions(rs, ch, bp)
        with io.open(os.path.join(OUT, "poscheck.done"), "w") as w:
            w.write(f"{frac:.6f}")
    Z = {}
    for node in TRAITS:
        z, st = load_z(node)
        if z is None:
            log(f"[extract] {node} ...")
            t0 = time.time()
            z, st = extract_sbp(posidx, a1s, a2s) if node == "SBP" else extract_standard(node, idx_of, a1s, a2s)
            st["secs"] = round(time.time() - t0)
            save_z(node, z, st)
        else:
            log(f"[extract] {node} resumed")
        log(f"[extract] {node}: {st}")
        if st["nonmissing"] < 0.6 * len(rs):
            raise RuntimeError(f"{node}: only {st['nonmissing']:,} of {len(rs):,} backbone SNPs found")
        Z[node] = z
    M = np.column_stack([Z[t] for t in TRAITS])
    cc = np.all(np.isfinite(M), axis=1)
    log(f"[merge] complete-case backbone SNPs: {cc.sum():,} of {len(rs):,}")
    if cc.sum() < 700_000:
        raise RuntimeError("complete-case backbone unexpectedly small")
    rs_cc = [r for r, k in zip(rs, cc) if k]
    pruned = prune(rs_cc)
    keep = cc & np.array([r in pruned for r in rs])
    Mk = M[keep]; chk = ch[keep]; bpk = bp[keep]
    n = len(Mk)
    log(f"[thin] LD-thinned complete-case SNPs: {n:,}")
    if n < 30_000:
        raise RuntimeError("thinned set unexpectedly small")
    # z variance per trait over the thinned set (polygenic inflation) and |z|<1 fractions
    for k, t in enumerate(TRAITS):
        log(f"[thin] {t}: var(z) {np.var(Mk[:, k]):.3f}; frac |z|<1 {np.mean(np.abs(Mk[:, k]) < 1):.3f}")
    # contiguous genomic blocks for the jackknife
    order = np.lexsort((bpk, chk))
    blocks = np.empty(n, int); blocks[order] = (np.arange(n) * NBLOCK) // n
    all5 = np.all(np.abs(Mk) < 1, axis=1)
    log(f"[null] |z|<1 in all five: {all5.sum():,} SNPs")
    if all5.sum() < 2_000:
        raise RuntimeError("too few all-five null SNPs")
    # sensitivity: the unthinned complete-case set (LD does not bias a correlation; the block jackknife carries
    # the dependence), to show the precision lost by thinning is not hiding a different answer
    Mu = M[cc]; chu = ch[cc]; bpu = bp[cc]; nu = len(Mu)
    ordu = np.lexsort((bpu, chu)); blocku = np.empty(nu, int); blocku[ordu] = (np.arange(nu) * NBLOCK) // nu
    rows = []
    K = len(TRAITS)
    Rm = {t: np.eye(K) for t in ["naive_all5", "inv_unitvar"] + [f"mle_t{t:g}" for t in THRESH]}
    for i in range(K):
        for j in range(i + 1, K):
            x, y = Mk[:, i], Mk[:, j]
            pair = f"{TRAITS[i]}-{TRAITS[j]}"
            row = dict(pair=pair, trait1=TRAITS[i], trait2=TRAITS[j])
            r5 = np.corrcoef(x[all5], y[all5])[0, 1]
            row.update(n_all5=int(all5.sum()), naive_all5=r5,
                       naive_all5_se=jackknife(lambda kk: np.corrcoef(x[all5 & kk], y[all5 & kk])[0, 1], n, blocks))
            box1 = (np.abs(x) < 1) & (np.abs(y) < 1)
            rp = np.corrcoef(x[box1], y[box1])[0, 1]
            row.update(n_pair_t1=int(box1.sum()), naive_pair=rp,
                       inv_unitvar=invert_unit(rp, 1.0),
                       inv_unitvar_se=jackknife(lambda kk: invert_unit(np.corrcoef(x[box1 & kk], y[box1 & kk])[0, 1], 1.0), n, blocks))
            for t in THRESH:
                box = (np.abs(x) < t) & (np.abs(y) < t)
                r_, s1, s2 = mle_trunc(x[box], y[box], t)
                se_ = jackknife(lambda kk: mle_trunc(x[box & kk], y[box & kk], t)[0], n, blocks)
                row.update({f"n_pair_t{t:g}": int(box.sum()), f"mle_t{t:g}": r_, f"mle_t{t:g}_se": se_,
                            f"mle_t{t:g}_sd1": s1, f"mle_t{t:g}_sd2": s2})
                Rm[f"mle_t{t:g}"][i, j] = Rm[f"mle_t{t:g}"][j, i] = r_
            xu, yu = Mu[:, i], Mu[:, j]
            boxu = (np.abs(xu) < 1) & (np.abs(yu) < 1)
            ru = mle_trunc(xu[boxu], yu[boxu], 1.0)[0]
            row.update(n_pair_t1_unthinned=int(boxu.sum()), mle_t1_unthinned=ru,
                       mle_t1_unthinned_se=jackknife(lambda kk: mle_trunc(xu[boxu & kk], yu[boxu & kk], 1.0)[0], nu, blocku))
            Rm["naive_all5"][i, j] = Rm["naive_all5"][j, i] = r5
            Rm["inv_unitvar"][i, j] = Rm["inv_unitvar"][j, i] = row["inv_unitvar"]
            log(f"[est] {pair}: naive_all5 {r5:+.4f} (se {row['naive_all5_se']:.4f}); naive_pair {rp:+.4f}; "
                f"inv_unitvar {row['inv_unitvar']:+.4f} (se {row['inv_unitvar_se']:.4f}); "
                + "; ".join(f"mle_t{t:g} {row[f'mle_t{t:g}']:+.4f} (se {row[f'mle_t{t:g}_se']:.4f})" for t in THRESH)
                + f"; unthinned mle_t1 {ru:+.4f} (se {row['mle_t1_unthinned_se']:.4f}, n {int(boxu.sum()):,})")
            rows.append(row)
    # write long table
    cols = list(rows[0].keys())
    with io.open(os.path.join(RES, "eur_null_corr.csv"), "w", encoding="utf-8", newline="") as w:
        w.write(",".join(cols) + "\n")
        for r in rows:
            w.write(",".join(f"{r[c]:.6g}" if isinstance(r[c], float) else str(r[c]) for c in cols) + "\n")
    # matrices (primary = mle_t1), PSD-checked
    psd = {}
    with io.open(os.path.join(RES, "eur_null_corr_matrices.csv"), "w", encoding="utf-8", newline="") as w:
        w.write("estimator,trait," + ",".join(TRAITS) + ",min_eigen,psd_repaired\n")
        for name, R in Rm.items():
            ev = float(np.linalg.eigvalsh(R).min())
            R2, rep = nearest_corr(R)
            psd[name] = dict(min_eigen=ev, repaired=rep)
            for a in range(K):
                w.write(f"{name},{TRAITS[a]}," + ",".join(f"{R2[a, b]:.6f}" for b in range(K)) + f",{ev:.6f},{int(rep)}\n")
    summ = dict(backbone=len(rs), complete_case=int(cc.sum()), thinned=n, all5_null=int(all5.sum()),
                nblock=NBLOCK, thresholds=THRESH, psd=psd,
                var_z={t: float(np.var(Mk[:, k])) for k, t in enumerate(TRAITS)})
    with io.open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as w:
        json.dump(summ, w, indent=1)
    log(f"[done] wrote eur_null_corr.csv ({len(rows)} pairs) and eur_null_corr_matrices.csv; PSD {psd}")


if __name__ == "__main__":
    main()
