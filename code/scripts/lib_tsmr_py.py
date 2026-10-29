# -*- coding: utf-8 -*-
"""lib_tsmr_py (v4.8 A2): a Python re-implementation of the TwoSampleMR 0.7.8 steps the build uses, so that v4.8
re-derivations run on a different stack from the R scripts that produced the shipped results.

Implements, following the 0.7.8 source (printed and read 2026-10-21):
  harmonise(exp, out)      harmonise_22 with action = 2, tolerance 0.08; mr_keep = !remove & !ambiguous & complete cases
  ivw(d)                   mr_ivw: WLS through the origin, weights 1/se_out^2, se = se_lm / min(1, sigma); Q
  egger(d)                 mr_egger_regression: orient on exposure sign, WLS with intercept, se / min(1, sigma), t on n-2 df
  weighted_median(d, rng)  mr_weighted_median: second-order weights; bootstrap SE (nboot draws of b_exp and b_out)
Readers raise on a missing file, an empty file or a file with no usable rows (never return empty).
Only SNVs are handled (the build's instrument files carry no indels; an indel row raises).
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

import io, math, os

COMP = {"A": "T", "T": "A", "C": "G", "G": "C"}
COLS = ("SNP", "effect_allele", "other_allele", "eaf", "beta", "se")


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return float("nan")
    return v


def read_sumstats(path):
    """Read a build instrument / harmonised-outcome TSV (SNP effect_allele other_allele eaf beta se ...)."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    rows, seen = {}, set()
    with io.open(path, encoding="utf-8") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        miss = [c for c in COLS if c not in hdr]
        if miss:
            raise ValueError(f"{path}: missing columns {miss}")
        ix = {c: hdr.index(c) for c in hdr}
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) < len(hdr):
                continue
            snp = p[ix["SNP"]].strip()
            if not snp or snp in seen:       # format_data keeps the first occurrence of a duplicated SNP
                continue
            seen.add(snp)
            ea, oa = p[ix["effect_allele"]].strip().upper(), p[ix["other_allele"]].strip().upper()
            rows[snp] = dict(ea=ea, oa=oa, eaf=_f(p[ix["eaf"]]), b=_f(p[ix["beta"]]), se=_f(p[ix["se"]]))
    if not rows:
        raise ValueError(f"{path}: no rows read")
    return rows


def _palin(a1, a2):
    return (a1, a2) in (("A", "T"), ("T", "A"), ("G", "C"), ("C", "G"))


def harmonise(expo, outc, tolerance=0.08):
    """TwoSampleMR harmonise_22, action = 2. Returns list of dicts for SNPs with mr_keep TRUE."""
    keep = []
    n_common = 0
    for snp, e in expo.items():
        o = outc.get(snp)
        if o is None:
            continue
        n_common += 1
        A1, A2, B1, B2 = e["ea"], e["oa"], o["ea"], o["oa"]
        if max(len(A1), len(A2), len(B1), len(B2)) > 1 or "D" in (A1, A2) or "I" in (A1, A2):
            raise ValueError(f"{snp}: indel allele not handled by lib_tsmr_py")
        bB, fB = o["b"], o["eaf"]
        fA = e["eaf"]
        if A1 == B2 and A2 == B1:                       # swap
            B1, B2 = B2, B1; bB = -bB; fB = 1 - fB
        status1 = (A1 == B1 and A2 == B2)
        pal = _palin(A1, A2)
        if not pal and not status1:                      # flip strand
            B1, B2 = COMP.get(B1, B1), COMP.get(B2, B2)
            if A1 == B2 and A2 == B1:
                B1, B2 = B2, B1; bB = -bB; fB = 1 - fB
        status1 = (A1 == B1 and A2 == B2)
        remove = not status1
        tfA = 0.5 if math.isnan(fA) else fA
        tfB = 0.5 if math.isnan(fB) else fB
        ambA = (0.5 - tolerance) < tfA < (0.5 + tolerance)
        ambB = (0.5 - tolerance) < tfB < (0.5 + tolerance)
        if pal and not remove and ((tfA < 0.5 and tfB > 0.5) or (tfA > 0.5 and tfB < 0.5)):
            bB = -bB; fB = 1 - fB
        ambiguous = (ambA or ambB) and pal
        vals = (e["b"], e["se"], bB, o["se"])
        if remove or ambiguous or any(math.isnan(v) for v in vals):
            continue
        keep.append(dict(SNP=snp, bx=e["b"], sx=e["se"], by=bB, sy=o["se"], eafx=fA))
    if not keep:
        raise ValueError(f"harmonise: 0 SNPs kept from {n_common} in common")
    return keep


def load_pair(exp_path, out_path):
    return harmonise(read_sumstats(exp_path), read_sumstats(out_path))


def _ncdf2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def ivw(d):
    w = [1 / r["sy"] ** 2 for r in d]
    x = [r["bx"] for r in d]; y = [r["by"] for r in d]
    sxx = sum(wi * xi * xi for wi, xi in zip(w, x))
    b = sum(wi * xi * yi for wi, xi, yi in zip(w, x, y)) / sxx
    n = len(d)
    Q = sum(wi * (yi - b * xi) ** 2 for wi, xi, yi in zip(w, x, y))
    sigma = math.sqrt(Q / (n - 1)) if n > 1 else float("nan")
    se_fe = math.sqrt(1 / sxx)
    se = se_fe * sigma / min(1.0, sigma)
    return dict(b=b, se=se, se_fe=se_fe, p=_ncdf2(b / se), nsnp=n, Q=Q, Q_df=n - 1, sigma=sigma)


def _t_sf2(t, df):
    from scipy.stats import t as tdist
    return 2 * tdist.sf(abs(t), df)


def egger(d):
    sgn = [(-1.0 if r["bx"] < 0 else 1.0) for r in d]
    x = [abs(r["bx"]) for r in d]
    y = [r["by"] * s for r, s in zip(d, sgn)]
    w = [1 / r["sy"] ** 2 for r in d]
    n = len(d)
    S = sum(w); Sx = sum(wi * xi for wi, xi in zip(w, x)); Sy = sum(wi * yi for wi, yi in zip(w, y))
    Sxx = sum(wi * xi * xi for wi, xi in zip(w, x)); Sxy = sum(wi * xi * yi for wi, xi, yi in zip(w, x, y))
    det = S * Sxx - Sx * Sx
    b = (S * Sxy - Sx * Sy) / det
    a = (Sy - b * Sx) / S
    rss = sum(wi * (yi - a - b * xi) ** 2 for wi, xi, yi in zip(w, x, y))
    sigma = math.sqrt(rss / (n - 2))
    var_b = sigma ** 2 * S / det; var_a = sigma ** 2 * Sxx / det
    se = math.sqrt(var_b) / min(1.0, sigma); se_i = math.sqrt(var_a) / min(1.0, sigma)
    return dict(b=b, se=se, p=_t_sf2(b / se, n - 2), b_i=a, se_i=se_i, p_i=_t_sf2(a / se_i, n - 2), nsnp=n)


def _wmed(biv, wts):
    order = sorted(range(len(biv)), key=lambda i: biv[i])
    bo = [biv[i] for i in order]; wo = [wts[i] for i in order]
    tot = sum(wo); cs, acc = [], 0.0
    for wi in wo:
        acc += wi; cs.append((acc - 0.5 * wi) / tot)
    below = max(i for i, v in enumerate(cs) if v < 0.5)
    return bo[below] + (bo[below + 1] - bo[below]) * (0.5 - cs[below]) / (cs[below + 1] - cs[below])


def weighted_median(d, rng, nboot=1000):
    """rng: numpy Generator. Point estimate is deterministic; the SE is a bootstrap (random) as in TwoSampleMR."""
    import numpy as np
    bx = np.array([r["bx"] for r in d]); sx = np.array([r["sx"] for r in d])
    by = np.array([r["by"] for r in d]); sy = np.array([r["sy"] for r in d])
    biv = by / bx
    vbj = sy ** 2 / bx ** 2 + by ** 2 * sx ** 2 / bx ** 4
    w = 1 / vbj
    b = _wmed(list(biv), list(w))
    meds = []
    for _ in range(nboot):
        bxb = rng.normal(bx, sx); byb = rng.normal(by, sy)
        meds.append(_wmed(list(byb / bxb), list(w)))
    se = float(np.std(meds, ddof=1))
    return dict(b=b, se=se, p=_ncdf2(b / se), nsnp=len(d))


def self_test():
    """Exact-arithmetic checks on a tiny constructed set (the real known answers live in each calling script)."""
    d = [dict(SNP=str(i), bx=bx, sx=0.01, by=by, sy=0.02, eafx=0.3)
         for i, (bx, by) in enumerate([(0.1, 0.05), (0.2, 0.09), (-0.15, -0.08), (0.05, 0.03)])]
    r = ivw(d)
    num = sum(x * y / 0.02 ** 2 for x, y in [(0.1, 0.05), (0.2, 0.09), (-0.15, -0.08), (0.05, 0.03)])
    den = sum(x * x / 0.02 ** 2 for x in (0.1, 0.2, -0.15, 0.05))
    assert abs(r["b"] - num / den) < 1e-12
    e = harmonise({"rs1": dict(ea="A", oa="G", eaf=0.3, b=0.1, se=0.01)},
                  {"rs1": dict(ea="G", oa="A", eaf=0.7, b=0.2, se=0.02)})
    assert e[0]["by"] == -0.2, "allele swap must flip the outcome beta"
    e = harmonise({"rs1": dict(ea="A", oa="G", eaf=0.3, b=0.1, se=0.01)},
                  {"rs1": dict(ea="T", oa="C", eaf=0.3, b=0.2, se=0.02)})
    assert e[0]["by"] == 0.2, "strand flip keeps the outcome beta"
    try:
        harmonise({"rs1": dict(ea="A", oa="T", eaf=0.45, b=0.1, se=0.01)},
                  {"rs1": dict(ea="A", oa="T", eaf=0.45, b=0.2, se=0.02)})
        raise AssertionError("an ambiguous palindrome must not be kept")
    except ValueError:
        pass
    e = harmonise({"rs1": dict(ea="A", oa="T", eaf=0.2, b=0.1, se=0.01)},
                  {"rs1": dict(ea="A", oa="T", eaf=0.8, b=0.2, se=0.02)})
    assert e[0]["by"] == -0.2, "palindrome with opposite-side frequency must be flipped (action 2)"
    return True


if __name__ == "__main__":
    print("lib_tsmr_py self-test:", self_test())
