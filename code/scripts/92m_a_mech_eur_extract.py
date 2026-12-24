# -*- coding: utf-8 -*-
"""92m_a (Paper 4, mech1221 Part A-EUR): European mediator breakdown of BMI -> HF, extraction.

Pinned prespec results/v48/mech1221_PRESPEC.txt (A-EUR, AF validity, shared definitions); DEVIATIONS blocks D, E, G, H
(H1-H5 author decisions; H6-H16 design entries written before this script existed).

  python -s -u 92m_a_mech_eur_extract.py extract    exposure-only matrices + presence keys + null correlations (no
                                                     outcome beta/SE is read: whitelists, see presence())
  python -s -u 92m_a_mech_eur_extract.py outcomes   REFUSES unless results/v48/mech1221/A_EUR_gates.{csv,json,md} exist;
                                                     reads the outcome betas and writes the fit matrices.
Resumable: per-file caches in data/mvmr_eur_mech1221/; progress in data/mvmr_eur_mech1221/progress.log.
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

import os, sys, io, json, time, gzip, math, hashlib, subprocess, importlib.util
from collections import Counter
import numpy as np
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from lib_formats import FORMATS, ROOT, _open  # noqa: E402

BASE = os.path.join(ROOT, "paper 4/independent_build")
DATA = os.path.join(BASE, "data/mvmr_eur_mech1221"); os.makedirs(DATA, exist_ok=True)
RES = os.path.join(BASE, "results/v48/mech1221"); os.makedirs(RES, exist_ok=True)
NC = os.path.join(BASE, "results/v48/eur_nullcorr")
PRESPEC = os.path.join(BASE, "results/v48/mech1221_PRESPEC.txt")
DEVIATIONS = os.path.join(BASE, "results/v48/mech1221_DEVIATIONS.txt")
PIN_SHA = "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
PLINK = os.path.join(ROOT, "lhcmr_eas_refs/tools/plink.exe")
PANEL = os.path.join(ROOT, "paper 6/analysis/g1000_eur/g1000_eur")
GLIST = os.path.join(ROOT, "paper 6/analysis/data/annotation/glist-hg19")
GLIST_MD5 = "d72643c547803fba23c7f70490fbe269"
HF_GENES = ["TTN", "BAG3", "HSPB7", "ALPK3", "LMNA", "MYH6", "MYH7", "PLN"]
AF_PATH = os.path.join(BASE, "data/ext_1221/nielsen2018_af/nielsen-thorolfsdottir-willer-NG2018-AFib-gwas-summary-statistics.tbl.gz")
AF_MD5 = "48f00733f264133438a8147deea0ddf4"                      # H6 (recorded 2026-12-22, before use)
AF_HDR = ["MarkerName", "rs_dbSNP147", "CHR", "POS_GRCh37", "A1", "A2", "Freq_A2", "Effect_A2", "StdErr", "Pvalue"]
SBP_PATH = os.path.join(BASE, "data/raw/SBP_Evangelou2018_EUR.txt.gz")
NEALE_PATH = os.path.join(BASE, "data/raw/sbp_unadj/neale4080/4080_raw.gwas.imputed_v3.both_sexes.tsv.bgz")
NEALE_SIZE, NEALE_MD5 = 532940975, "290f28292ec79072ed3679b47fd0ae73"   # 93 SRC["C"]
NEALE_NULLZ = os.path.join(BASE, "results/v48/sbp_unadj_work/nullz_C.npy")
HF_PATH = os.path.join(ROOT, FORMATS["HF"]["path"])
NOUKB_PATH = os.path.join(BASE, "data/uploads/eur_noukb/HF_HERMES_noUKB.tsv.gz")
FINN_PATH = os.path.join(BASE, "data/uploads/eur_noukb/HF_FinnGenR12_hg19.gz")
EXPOS = ["BMI", "CAD", "T2D", "SBP", "eGFR", "AF"]          # model order
FALLBACK = ["AF", "eGFR", "SBP"]                            # H4 / A6
GW = 5e-8; GWL = -math.log10(GW)
KB = 10000
JOINT = {"primary": 0.01, "r2_0.001": 0.001}                 # H2
NIELSEN_CASES, NIELSEN_CONTROLS = 60620, 970216              # PMID 30061737 abstract (H6)
EUR_NC = os.path.join(BASE, "results/v48/eur_null_corr.csv")
SBPU_NC = os.path.join(BASE, "results/v48/sbp_unadj_null_corr_pairs.csv")
LOGF = os.path.join(DATA, "progress.log")
GATE_FILES = [os.path.join(RES, f"A_EUR_gates.{x}") for x in ("csv", "json", "md")]


def log(msg):
    s = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(s, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def hfile(p, algo):
    h = hashlib.new(algo)
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def jdump(obj, path):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def jload(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def sethash(s):
    return hashlib.sha256("\n".join(sorted(map(str, s))).encode()).hexdigest()[:16]


def _imp(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


def pal(a1, a2):
    return {a1, a2} in ({"A", "T"}, {"C", "G"})


def mlog10(s):
    """-log10 P from the printed string (no underflow)."""
    s = s.strip().lower()
    if "e" in s:
        m, e = s.split("e")
        mv = float(m)
        if mv <= 0:
            return float("nan")
        return -(math.log10(mv) + int(e))
    v = float(s)
    return -math.log10(v) if v > 0 else float("inf")


def pkey(c, p):
    return f"{int(c)}:{int(p)}"


# ------------------------------------------------------------------ own lists (shipped)
def read_own(node):
    p = os.path.join(BASE, "data/instruments", f"{node}.clumped.tsv")
    d = {}
    with io.open(p, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        assert h[:7] == ["SNP", "effect_allele", "other_allele", "eaf", "beta", "se", "pval"], (node, h)
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            assert t[0].startswith("rs") and t[0] not in d, (node, t[0])
            assert float(t[6]) < GW, (node, t[0], t[6])
            d[t[0]] = float(t[6])
    return d


# ------------------------------------------------------------------ PLINK (one call at a time)
def run_plink(args):
    return subprocess.run([PLINK, "--bfile", PANEL, "--memory", "2000", "--threads", "1"] + args,
                          capture_output=True, text=True, errors="replace")


def max_r2(snps, tag, kb=KB):
    d = os.path.join(DATA, "clump"); os.makedirs(d, exist_ok=True)
    ext = os.path.join(d, f"{tag}.keep.txt"); out = os.path.join(d, tag)
    with io.open(ext, "w", encoding="utf-8", newline="") as w:
        w.write("".join(s + "\n" for s in sorted(snps)))
    if os.path.exists(out + ".ld"):
        os.remove(out + ".ld")
    run_plink(["--extract", ext, "--r2", "--ld-window-kb", str(kb), "--ld-window", "99999", "--ld-window-r2", "0", "--out", out])
    pairs = []
    if os.path.exists(out + ".ld"):
        with io.open(out + ".ld", encoding="utf-8") as f:
            h = f.readline().split(); ia, ib, ir = h.index("SNP_A"), h.index("SNP_B"), h.index("R2")
            for ln in f:
                t = ln.split(); pairs.append((t[ia], t[ib], float(t[ir])))
    return pairs


def clump(snp_p, r2, tag, repair=True):
    """91a clump(): plink 1.9 --clump p1 = p2 = 1, index ranked by P; 82a repair."""
    d = os.path.join(DATA, "clump"); os.makedirs(d, exist_ok=True)
    assoc = os.path.join(d, f"{tag}.assoc.txt"); out = os.path.join(d, tag)
    with io.open(assoc, "w", encoding="utf-8", newline="") as w:
        w.write("SNP\tP\n" + "".join(f"{s}\t{max(p, 1e-300):.6g}\n" for s, p in sorted(snp_p.items())))
    if os.path.exists(out + ".clumped"):
        os.remove(out + ".clumped")
    r = run_plink(["--clump", assoc, "--clump-p1", "1", "--clump-p2", "1", "--clump-r2", str(r2), "--clump-kb", str(KB),
                   "--clump-snp-field", "SNP", "--clump-field", "P", "--out", out])
    if not os.path.exists(out + ".clumped"):
        raise RuntimeError(f"clump {tag} failed\n{r.stdout[-1500:]}")
    idx = []
    with io.open(out + ".clumped", encoding="utf-8") as f:
        h = f.readline().split(); isnp = h.index("SNP")
        for ln in f:
            t = ln.split()
            if len(t) > isnp:
                idx.append(t[isnp])
    n_plink = len(idx); dropped = []
    pairs = max_r2(idx, tag)
    viol = [(a, b) for a, b, x in pairs if x > r2 + 1e-9]
    if viol and repair:
        nb = {}
        for a, b in viol:
            nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
        kept = set()
        for s in sorted(idx, key=lambda x: (snp_p[x], x)):
            if nb.get(s, set()) & kept:
                dropped.append(s)
            else:
                kept.add(s)
        idx = [s for s in idx if s in kept]
    ks = set(idx)
    mr = max([x for a, b, x in pairs if a in ks and b in ks] or [0.0])
    if repair and mr > r2 + 1e-9:
        raise RuntimeError(f"clump {tag}: retained r2 {mr}")
    return sorted(idx), dict(n_input=len(snp_p), n_index_plink=n_plink, n_index=len(idx), n_dropped_by_repair=len(dropped),
                             dropped_by_repair=dropped, max_r2_retained=mr)


# ------------------------------------------------------------------ panel
def bim_scan(rs_set, pos_set, tag):
    cache = os.path.join(DATA, f"bim_{tag}.json")
    hs = sethash(rs_set) + sethash(pos_set)
    if os.path.exists(cache):
        d = jload(cache)
        if d["hash"] == hs:
            return d["by_rs"], d["by_pos"]
    by_rs, by_pos = {}, {}
    with io.open(PANEL + ".bim", encoding="utf-8", errors="replace") as f:
        for ln in f:
            p = ln.split()
            if len(p) < 6:
                continue
            rec = [p[0], int(p[3]), p[4].upper(), p[5].upper(), p[1]]
            if p[1] in rs_set:
                by_rs.setdefault(p[1], []).append(rec)
            k = f"{p[0]}:{p[3]}"
            if k in pos_set:
                by_pos.setdefault(k, []).append(rec)
    jdump(dict(hash=hs, by_rs=by_rs, by_pos=by_pos), cache)
    log(f"[bim:{tag}] {len(by_rs):,} of {len(rs_set):,} rsIDs; {len(by_pos):,} of {len(pos_set):,} positions")
    return by_rs, by_pos


# ------------------------------------------------------------------ Nielsen AF stream (sig rows, capture positions, backbone z)
def stream_af(cap_pos, bbpos, bb_a1, bb_a2):
    cache = os.path.join(DATA, "stream_AF.json"); zp = os.path.join(DATA, "z_AF.npy")
    hs = sethash(cap_pos)
    if os.path.exists(cache) and os.path.exists(zp):
        d = jload(cache)
        if d["cap_hash"] == hs:
            log("[AF] stream resumed"); return d, np.load(zp)
    z = np.full(len(bb_a1), np.nan); dup = np.zeros(len(bb_a1), bool)
    sig, cap = {}, {}
    cnt = Counter(); n = 0; t0 = time.time()
    with gzip.open(AF_PATH, "rt", errors="replace") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        assert hdr == AF_HDR, hdr
        for ln in f:
            n += 1
            if n % 2_000_000 == 0:
                log(f"  [AF] {n:,} rows, {len(sig):,} sig, {time.time()-t0:.0f}s")
            t = ln.rstrip("\n").split("\t")
            if len(t) != 10:
                cnt["malformed"] += 1; continue
            rsf = t[1]
            if ";" in rsf:
                cnt["multi_id_dropped"] += 1; continue
            if not rsf.startswith("rs"):
                cnt["non_rs_dropped"] += 1; continue
            try:
                k = pkey(t[2], t[3])
            except ValueError:
                cnt["bad_pos"] += 1; continue
            a1, a2 = t[4].upper(), t[5].upper()
            try:
                lp = mlog10(t[9])
            except ValueError:
                cnt["bad_P"] += 1; continue
            if lp == lp and lp > GWL:
                sig.setdefault(k, []).append([a1, a2, t[6], t[7], t[8], t[9], lp, rsf])
                if float(t[9]) == 0.0:
                    cnt["sig_P_underflow_kept"] += 1
            if k in cap_pos:
                cap.setdefault(k, []).append([a1, a2, t[6], t[7], t[8], t[9], lp, rsf])
            j = bbpos.get(k)
            if j is not None:
                try:
                    b, se = float(t[7]), float(t[8])
                except ValueError:
                    continue
                if se > 0 and math.isfinite(b):
                    s = 1.0 if a2 == bb_a1[j] and a1 == bb_a2[j] else (-1.0 if a2 == bb_a2[j] and a1 == bb_a1[j] else 0.0)
                    if s != 0.0:
                        if not np.isnan(z[j]):
                            dup[j] = True
                        z[j] = s * b / se
    z[dup] = np.nan
    d = dict(cap_hash=hs, rows=n, counts=dict(cnt), sig=sig, cap=cap, backbone_z=int(np.isfinite(z).sum()),
             backbone_dup=int(dup.sum()), secs=round(time.time() - t0))
    np.save(zp, z); jdump(d, cache)
    log(f"[AF] {n:,} rows; {dict(cnt)}; sig positions {len(sig):,}; backbone z {d['backbone_z']:,}")
    return d, z


# ------------------------------------------------------------------ Evangelou SBP stream (capture positions)
def stream_sbp(cap_pos):
    cache = os.path.join(DATA, "stream_SBP.json"); hs = sethash(cap_pos)
    if os.path.exists(cache):
        d = jload(cache)
        if d["cap_hash"] == hs:
            log("[SBP] stream resumed"); return d
    cap = {}; n = 0; t0 = time.time()
    with gzip.open(SBP_PATH, "rt", errors="replace") as f:
        hdr = f.readline().split()
        ix = {c: hdr.index(c) for c in ["MarkerName", "Allele1", "Allele2", "Freq1", "Effect", "StdErr", "P"]}
        for ln in f:
            n += 1
            t = ln.split()
            mk = t[ix["MarkerName"]].split(":")
            if len(mk) < 3:
                continue
            k = f"{mk[0]}:{mk[1]}"
            if k in cap_pos:
                cap.setdefault(k, []).append([mk[2], t[ix["Allele1"]].upper(), t[ix["Allele2"]].upper(), t[ix["Effect"]],
                                              t[ix["StdErr"]], t[ix["P"]]])
    d = dict(cap_hash=hs, rows=n, cap=cap, secs=round(time.time() - t0))
    jdump(d, cache); log(f"[SBP] {n:,} rows; {len(cap):,} of {len(cap_pos):,} capture positions found")
    return d


# ------------------------------------------------------------------ Neale 4080 stream (capture positions)
def stream_neale(cap_pos):
    cache = os.path.join(DATA, "stream_Neale.json"); hs = sethash(cap_pos)
    if os.path.exists(cache):
        d = jload(cache)
        if d["cap_hash"] == hs:
            log("[Neale] stream resumed"); return d
    assert os.path.getsize(NEALE_PATH) == NEALE_SIZE
    cap = {}; n = 0; low = 0; t0 = time.time()
    with gzip.open(NEALE_PATH, "rt", errors="replace") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        assert hdr[:11] == ["variant", "minor_allele", "minor_AF", "low_confidence_variant", "n_complete_samples", "AC", "ytx",
                            "beta", "se", "tstat", "pval"], hdr
        for ln in f:
            n += 1
            if n % 3_000_000 == 0:
                log(f"  [Neale] {n:,} rows, {time.time()-t0:.0f}s")
            t = ln.rstrip("\n").split("\t")
            v = t[0].split(":")
            if len(v) != 4:
                continue
            k = f"{v[0]}:{v[1]}"
            if k not in cap_pos:
                continue
            if t[3] == "true":
                low += 1; continue
            cap.setdefault(k, []).append([v[3].upper(), v[2].upper(), t[7], t[8], t[10]])   # ea = alt, oa = ref
    d = dict(cap_hash=hs, rows=n, low_conf_dropped_at_capture=low, cap=cap, secs=round(time.time() - t0))
    jdump(d, cache); log(f"[Neale] {n:,} rows; {len(cap):,} of {len(cap_pos):,} positions")
    return d


# ------------------------------------------------------------------ rsID lookups (BMI, CAD, T2D) and eGFR (+ backbone z)
def lookup_exposure(node, wanted):
    cache = os.path.join(DATA, f"lookup_{node}.json")
    if os.path.exists(cache):
        d = jload(cache)
        if d["hash"] == sethash(wanted):
            log(f"[lookup] {node} resumed"); return d["rows"]
    cfg = FORMATS[node]; C = cfg["cols"]; path = os.path.join(ROOT, cfg["path"])
    got = {}; n = 0; t0 = time.time()
    with _open(path) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ix = {k: hdr.index(C[k]) for k in ("snp", "ea", "oa", "beta", "se", "p")}
        for ln in f:
            n += 1
            if n % 5_000_000 == 0:
                log(f"  [{node}] {n:,} lines")
            t = ln.rstrip("\n").split("\t")
            if len(t) != len(hdr):
                continue
            rs = t[ix["snp"]].strip()
            if rs not in wanted:
                continue
            try:
                rec = [t[ix["ea"]].strip().upper(), t[ix["oa"]].strip().upper(), float(t[ix["beta"]]), float(t[ix["se"]]),
                       float(t[ix["p"]])]
            except ValueError:
                continue
            got.setdefault(rs, []).append(rec)
    jdump(dict(hash=sethash(wanted), rows=got, lines=n), cache)
    log(f"[lookup] {node}: {len(got):,} of {len(wanted):,} in {n:,} lines ({time.time()-t0:.0f}s)")
    return got


def stream_egfr(wanted, bb_idx, bb_a1, bb_a2):
    """H5: z = sign(beta) Phi^-1(1 - p/2); instruments keep beta with se = |beta| / |z|."""
    cache = os.path.join(DATA, "lookup_eGFR.json"); zp = os.path.join(DATA, "z_eGFR.npy")
    if os.path.exists(cache) and os.path.exists(zp):
        d = jload(cache)
        if d["hash"] == sethash(wanted):
            log("[eGFR] resumed"); return d, np.load(zp)
    path = os.path.join(ROOT, FORMATS["eGFR"]["path"])
    z = np.full(len(bb_a1), np.nan); dup = np.zeros(len(bb_a1), bool)
    got = {}; n = 0; cnt = Counter(); t0 = time.time()
    with io.open(path, encoding="utf-8", errors="replace") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ix = {c: hdr.index(c) for c in ("variant_id", "effect_allele", "other_allele", "beta", "p_value")}
        for ln in f:
            n += 1
            t = ln.rstrip("\n").split("\t")
            if len(t) != len(hdr):
                continue
            rs = t[ix["variant_id"]]
            j = bb_idx.get(rs)
            if j is None and rs not in wanted:
                continue
            try:
                b = float(t[ix["beta"]]); p = float(t[ix["p_value"]])
            except ValueError:
                continue
            if not (0 < p <= 1):
                cnt["bad_p"] += 1; zz = float("nan")
            elif b == 0:
                cnt["beta_printed_0_z0"] += 1; zz = 0.0          # H17: sign unknown, |z| < ~0.17
            else:
                zz = math.copysign(float(norm.isf(p / 2)), b)
            ea, oa = t[ix["effect_allele"]].upper(), t[ix["other_allele"]].upper()
            if rs in wanted:
                se = abs(b) / abs(zz) if zz == zz and zz != 0 else float("nan")
                got.setdefault(rs, []).append([ea, oa, b, se, p])
            if j is not None and zz == zz:
                s = 1.0 if (ea, oa) == (bb_a1[j], bb_a2[j]) else (-1.0 if (ea, oa) == (bb_a2[j], bb_a1[j]) else 0.0)
                if s != 0.0:
                    if not np.isnan(z[j]):
                        dup[j] = True
                    z[j] = s * zz
    z[dup] = np.nan
    d = dict(hash=sethash(wanted), rows=got, lines=n, counts=dict(cnt), backbone_z=int(np.isfinite(z).sum()))
    np.save(zp, z); jdump(d, cache)
    log(f"[eGFR] {n:,} lines; {len(got):,} wanted found; backbone z {d['backbone_z']:,}; {dict(cnt)} ({time.time()-t0:.0f}s)")
    return d, z


# ------------------------------------------------------------------ outcome PRESENCE: keys only (whitelists)
PRES = {  # tag: (path, key columns, columns that must NOT be selected)
    "HF": (HF_PATH, ("rsid", "effect_allele", "other_allele"), {"beta", "standard_error", "effect_allele_frequency"}),
    "noUKB": (NOUKB_PATH, ("final_rsid", "Allele1", "Allele2"), {"Effect", "StdErr", "Freq1"}),
    "FinnGen": (FINN_PATH, ("#chrom", "pos", "ref", "alt"), {"beta", "sebeta", "af_alt"}),
}


def presence(tag, wanted_rs, wanted_pos):
    out = os.path.join(DATA, f"presence_{tag}.json")
    hs = sethash(wanted_rs) + sethash(wanted_pos)
    if os.path.exists(out):
        d = jload(out)
        if d["hash"] == hs:
            log(f"[presence] {tag} resumed"); return d["keys"]
    path, WL, BAN = PRES[tag]
    keys = {}; n = 0; t0 = time.time()
    with gzip.open(path, "rt", errors="replace") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        sel = [hdr.index(c) for c in WL]
        assert not ({hdr[i] for i in sel} & BAN), f"{tag}: outcome beta/SE selected"   # SEPARATION ASSERTION
        mx = max(sel)
        for ln in f:
            n += 1
            t = ln.rstrip("\n").split("\t")
            if len(t) <= mx:
                continue
            v = [t[i].strip() for i in sel]
            if tag == "FinnGen":
                k = f"{v[0]}:{v[1]}"
                if k in wanted_pos:
                    keys.setdefault(k, []).append([v[3].upper(), v[2].upper()])
            elif v[0] in wanted_rs:
                keys.setdefault(v[0], []).append([v[1].upper(), v[2].upper()])
    jdump(dict(hash=hs, keys=keys, lines=n, whitelist=list(WL)), out)
    log(f"[presence] {tag}: {len(keys):,} keys ({n:,} lines; keys only; {time.time()-t0:.0f}s)")
    return keys


# ------------------------------------------------------------------ covariance on the 17n backbone (H12)
def covariance(expos, Zx, bb_rs, tag):
    M17 = _imp("m17n", "17n_null_corr_eur.py"); M82n = _imp("m82n", "82n_null_corr_eas.py")
    summ = jload(os.path.join(NC, "summary.json"))
    Z = {t: np.load(os.path.join(NC, f"z_{t}.npy")) for t in ["BMI", "T2D", "LDL", "SBP", "CAD"]}
    for t, z in Z.items():
        assert len(z) == len(bb_rs), t
    cc = np.all(np.isfinite(np.column_stack([Z[t] for t in ["BMI", "T2D", "LDL", "SBP", "CAD"]])), axis=1)
    assert int(cc.sum()) == summ["complete_case"]
    pr = set(x.strip() for x in io.open(os.path.join(NC, "prune.prune.in"), encoding="utf-8") if x.strip())
    inpr = np.array([r in pr for r in bb_rs])
    k17 = cc & inpr
    assert int(k17.sum()) == summ["thinned"]
    chk = {}
    ref = {r["pair"]: float(r["mle_t1"]) for r in __import__("csv").DictReader(io.open(EUR_NC, encoding="utf-8"))}
    for a, b in [("BMI", "T2D"), ("BMI", "SBP"), ("BMI", "CAD"), ("T2D", "SBP"), ("T2D", "CAD"), ("SBP", "CAD")]:
        x, y = Z[a][k17], Z[b][k17]; m = (np.abs(x) < 1) & (np.abs(y) < 1)
        r = M17.mle_trunc(x[m], y[m], 1.0)[0]
        assert abs(r - ref[f"{a}-{b}"]) < 1e-3, (a, b, r, ref[f"{a}-{b}"])
        chk[f"{a}-{b}"] = dict(this=r, eur_null_corr=ref[f"{a}-{b}"])
    if tag == "neale":                                         # 94 source C pairs on 94's set
        import csv as _csv
        refc = {r["pair"]: float(r["mle_t1"]) for r in _csv.DictReader(io.open(SBPU_NC, encoding="utf-8")) if r["source"] == "C"}
        Zc = dict(Z); Zc["SBP"] = Zx["SBP"]
        cc94 = np.all(np.isfinite(np.column_stack([Zc[t] for t in ["BMI", "T2D", "LDL", "SBP", "CAD"]])), axis=1) & inpr
        for a, b in [("BMI", "SBP"), ("T2D", "SBP"), ("SBP", "CAD")]:
            x, y = Zc[a][cc94], Zc[b][cc94]; m = (np.abs(x) < 1) & (np.abs(y) < 1)
            r = M17.mle_trunc(x[m], y[m], 1.0)[0]
            assert abs(r - refc[f"{a}-{b}"]) < 1e-3, (a, b, r, refc[f"{a}-{b}"])
            chk[f"C:{a}-{b}"] = dict(this=r, sbp_unadj_C=refc[f"{a}-{b}"], n_set=int(cc94.sum()))
    cols_full = {e: (Zx[e] if e in Zx else Z[e]) for e in expos}
    S = k17.copy()
    for e in expos:
        S &= np.isfinite(cols_full[e])
    cols = {e: cols_full[e][S] for e in expos}
    K = len(expos)
    pin = {e: float(np.mean(np.abs(cols[e]) < 1)) for e in expos}
    est = {"mle_t1": np.eye(K), "rangecorr_infl": np.eye(K)}; pairs = {}
    for i in range(K):
        for j in range(i + 1, K):
            a, b = cols[expos[i]], cols[expos[j]]
            m = (np.abs(a) < 1) & (np.abs(b) < 1)
            rm = M17.mle_trunc(a[m], b[m], 1.0)[0]
            r0 = float(np.corrcoef(a[m], b[m])[0, 1])
            ca, cb = (float(norm.ppf((1 + pin[t]) / 2)) for t in (expos[i], expos[j]))
            rr = float(M82n.corrected(r0, M82n.trunc_corr_table(ca, cb)))
            est["mle_t1"][i, j] = est["mle_t1"][j, i] = rm
            est["rangecorr_infl"][i, j] = est["rangecorr_infl"][j, i] = rr
            pairs[f"{expos[i]}-{expos[j]}"] = dict(n_box=int(m.sum()), r_raw=r0, mle_t1=rm, rangecorr_infl=rr)
    ev = {k: float(np.linalg.eigvalsh(v).min()) for k, v in est.items()}
    for k, v in ev.items():
        if v <= 0:
            raise RuntimeError(f"{tag} {k} not positive definite ({v}); no repair (H13)")
    log(f"[cov:{tag}] set {int(S.sum()):,}; min eigen {ev}")
    return dict(order=expos, n_set=int(S.sum()), n_17n_set=int(k17.sum()), reproduction=chk, pin=pin, pairs=pairs,
                matrices={k: v.tolist() for k, v in est.items()}, min_eigen=ev)


# ------------------------------------------------------------------ extract
def extract():
    t00 = time.time()
    log("=== 92m_a extract start ===")
    assert hfile(PRESPEC, "sha256") == PIN_SHA, "prespec sha256 changed"
    dev = io.open(DEVIATIONS, encoding="utf-8").read()
    assert "## Block H, DESIGN ENTRIES" in dev and "- H16 " in dev, "H6+ design entries must exist first"
    assert hfile(GLIST, "md5") == GLIST_MD5
    am = hfile(AF_PATH, "md5"); assert am == AF_MD5, am
    nm = hfile(NEALE_PATH, "md5"); assert nm == NEALE_MD5, nm
    R = dict(prespec_sha256=PIN_SHA, prespec_mtime=os.path.getmtime(PRESPEC), af_md5=am, neale_md5=nm,
             af_cases_controls=[NIELSEN_CASES, NIELSEN_CONTROLS])

    own = {n: read_own(n) for n in ["BMI", "CAD", "T2D", "LDL", "SBP", "eGFR"]}
    R["own_shipped"] = {}
    for n, d in own.items():
        prs = max_r2(list(d), f"ownchk_{n}")
        mr = max([x for _, _, x in prs] or [0.0])
        R["own_shipped"][n] = dict(n=len(d), max_r2=mr, n_pairs_gt_0001=sum(x > 0.001 + 1e-9 for _, _, x in prs))
        assert mr < 0.01, (n, mr)
    log(f"[own] shipped checks {R['own_shipped']}")

    bb_rs, bb_ch, bb_bp, bb_a1, bb_a2 = [], [], [], [], []
    with io.open(os.path.join(NC, "backbone.tsv"), encoding="utf-8") as f:
        assert f.readline().rstrip("\n").split("\t") == ["SNP", "CHR", "BP", "A1", "A2"]
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            bb_rs.append(t[0]); bb_ch.append(t[1]); bb_bp.append(t[2]); bb_a1.append(t[3]); bb_a2.append(t[4])
    summ = jload(os.path.join(NC, "summary.json")); assert summ["backbone"] == len(bb_rs)
    bb_idx = {r: i for i, r in enumerate(bb_rs)}
    bbpos = {pkey(c, p): i for i, (c, p) in enumerate(zip(bb_ch, bb_bp))}

    shipped_rs = set().union(*[set(d) for d in own.values()])
    by_rs0, _ = bim_scan(shipped_rs, set(), "shipped")
    cap0 = {f"{v[0][0]}:{v[0][1]}" for rs, v in by_rs0.items() if len(v) == 1}

    # ---- AF own list (H6)
    AFS, zAF = stream_af(cap0, bbpos, bb_a1, bb_a2)
    sigpos = set(AFS["sig"])
    _, bypos_sig = bim_scan(set(), sigpos, "afsig")
    af_sig = {}; af_drop = Counter()
    for k, recs in AFS["sig"].items():
        for a1, a2, fq, b, se, ps, lp, rsf in recs:
            m = [r for r in bypos_sig.get(k, []) if {r[2], r[3]} == {a1, a2}]
            if len(m) != 1:
                af_drop["panel_" + ("absent" if not m else "ambiguous")] += 1; continue
            prs = m[0][4]
            if prs in af_sig:
                af_drop["duplicate_rs"] += 1; af_sig.pop(prs); continue
            af_sig[prs] = dict(pos=k, a1=a1, a2=a2, freq=fq, b=float(b), se=float(se), p=ps, lp=lp, rs147=rsf)
    o = af_sig.get("rs2200733")
    assert o is not None and ((o["a2"] == "T") == (o["b"] > 0)), ("rs2200733 orientation", o)
    mxl = max(v["lp"] for v in af_sig.values() if math.isfinite(v["lp"]))
    sc = min(1.0, 299.0 / mxl)
    af_idx, af_ci = clump({rs: 10 ** (-(min(v["lp"], mxl)) * sc) for rs, v in af_sig.items()}, 0.001, "own_AF", repair=False)
    own["AF"] = {rs: 10 ** (-min(af_sig[rs]["lp"], 299.0)) for rs in af_idx}
    R["AF_own"] = dict(stream_counts=AFS["counts"], sig_positions=len(sigpos), sig_rs_on_panel=len(af_sig),
                       sig_drop=dict(af_drop), clump=af_ci, n_own=len(af_idx), rs_mismatch_panel_vs_dbSNP147=sum(
                           af_sig[r]["rs147"] != r for r in af_idx), n_freq_NA=sum(af_sig[r]["freq"] == "NA" for r in af_idx),
                       max_neglog10P=mxl, rs2200733=o, backbone_z=AFS["backbone_z"])
    log(f"[AF own] {len(af_idx)} instruments; {dict(af_drop)}; clump {af_ci['n_index']}, max r2 {af_ci['max_r2_retained']}")

    # ---- panel records for the whole union
    union = set().union(*[set(d) for d in own.values()])
    by_rs, _ = bim_scan(union, set(), "union")
    upos = {f"{v[0][0]}:{v[0][1]}" for rs, v in by_rs.items() if len(v) == 1}
    _, by_pos = bim_scan(set(), upos, "unionpos")

    def panel_rec(rs):
        v = by_rs.get(rs)
        if not v or len(v) != 1:
            return None
        c, bp, a1, a2, _ = v[0]
        if not (len(a1) == 1 and len(a2) == 1 and a1 in "ACGT" and a2 in "ACGT"):
            return None
        return c, int(bp), a1, a2

    # ---- SBP strict (H7)
    SBPS = stream_sbp(upos)

    def sbp_strict(rs):
        pr = panel_rec(rs)
        if pr is None:
            return None, "panel_unresolved"
        c, bp, a1, a2 = pr
        k = f"{c}:{bp}"
        if len({r[4] for r in by_pos.get(k, [])}) != 1:
            return None, "panel_multi_rsid_at_pos"
        recs = SBPS["cap"].get(k, [])
        if len(recs) == 0:
            return None, "absent"
        if len(recs) > 1:
            return None, "multi_record_at_pos"
        typ, ea, oa, b, se, p = recs[0]
        if typ != "SNP":
            return None, "not_SNP"
        if {ea, oa} != {a1, a2}:
            return None, "allele_mismatch"
        b, se, p = float(b), float(se), float(p)
        if not se > 0:
            return None, "bad_se"
        return ((b if ea == a1 else -b), se, p), "ok"
    sl = Counter(); sbp_own = {}
    for rs, p in own["SBP"].items():
        v, why = sbp_strict(rs); sl[why] += 1
        if v is not None:
            sbp_own[rs] = p
    R["SBP_strict_own"] = dict(shipped=len(own["SBP"]), kept=len(sbp_own), outcome=dict(sl))
    log(f"[SBP strict] {len(own['SBP'])} shipped -> {len(sbp_own)} kept {dict(sl)}")
    own["SBP"] = sbp_own

    # ---- AF lookup by position (H6)
    def af_look(rs):
        pr = panel_rec(rs)
        if pr is None:
            return None, "panel_unresolved"
        c, bp, a1, a2 = pr; k = f"{c}:{bp}"
        recs = [r for r in (AFS["cap"].get(k, []) + AFS["sig"].get(k, [])) if {r[0], r[1]} == {a1, a2}]
        recs = [list(x) for x in {tuple(r) for r in recs}]
        if not recs:
            return None, "absent"
        if len(recs) > 1:
            return None, "duplicated"
        A1, A2, fq, b, se, ps, lp, _ = recs[0]
        b, se = float(b), float(se)
        if not se > 0:
            return None, "bad_se"
        f = float(fq) if fq != "NA" else float("nan")
        return ((b if A2 == a1 else -b), se, 10 ** (-min(lp, 300)), (f if A2 == a1 else 1 - f)), "ok"

    # ---- rsID lookups over the union
    LK = {n: lookup_exposure(n, union) for n in ("BMI", "CAD", "T2D")}
    EG, zEG = stream_egfr(union, bb_idx, bb_a1, bb_a2)
    LK["eGFR"] = EG["rows"]
    NE = stream_neale(upos)
    HFK = presence("HF", union, set()); NUK = presence("noUKB", union, set()); FGK = presence("FinnGen", set(), upos)

    def aligned(recs, a1, a2):
        if recs is None:
            return None, "absent"
        if len(recs) != 1:
            return None, "duplicated"
        ea, oa, b, se, p = recs[0]
        if {ea, oa} != {a1, a2}:
            return None, "allele_mismatch"
        if not (se > 0 and math.isfinite(b)):
            return None, "bad_se"
        return ((b if ea == a1 else -b), se, p), "ok"

    def neale_look(rs):
        pr = panel_rec(rs)
        c, bp, a1, a2 = pr; k = f"{c}:{bp}"
        recs = [r for r in NE["cap"].get(k, []) if {r[0], r[1]} == {a1, a2}]
        if len(recs) != 1:
            return None, ("absent" if not recs else "duplicated")
        ea, oa, b, se, p = recs[0]; b, se, p = float(b), float(se), float(p)
        if not se > 0:
            return None, "bad_se"
        return ((b if ea == a1 else -b), se, p), "ok"

    def present(keys, k, a1, a2):
        return any({ea, oa} == {a1, a2} for ea, oa in keys.get(k, []))

    def value(e, rs, a1, a2):
        if e == "SBP":
            return sbp_strict(rs)
        if e == "AF":
            v, why = af_look(rs)
            return (v[:3] if v else None), why
        return aligned(LK[e].get(rs), a1, a2)

    def build(cur, r2, tag):
        pool = {}
        for e in cur + ["LDL"]:
            for rs, p in own[e].items():
                pool[rs] = min(pool.get(rs, 1.0), p)
        kept, ci = clump(pool, r2, f"joint_{tag}")
        steps = Counter(); H = {}
        for rs in kept:
            pr = panel_rec(rs)
            if pr is None:
                steps["panel_unresolved"] += 1; continue
            c, bp, a1, a2 = pr
            if pal(a1, a2):
                steps["palindromic"] += 1; continue
            vals = {}; ok = True
            for e in cur:
                v, why = value(e, rs, a1, a2)
                if v is None:
                    steps[f"{e}_{why}"] += 1; ok = False; break
                vals[e] = v
            if not ok:
                continue
            if not present(HFK, rs, a1, a2):
                steps["HF_absent"] += 1; continue
            H[rs] = dict(chr=c, pos=bp, a1=a1, a2=a2, vals=vals)
        ownn = {e: sum(rs in own[e] for rs in H) for e in cur}
        g1 = len(H) >= 50 and all(v >= 15 for v in ownn.values())
        log(f"[build:{tag}] {'+'.join(cur)} pool {len(pool)} -> clump {len(kept)} -> complete {len(H)}; own {ownn}; G1 {g1}")
        return H, dict(exposures=list(cur), pool=len(pool), clump=ci, complete=len(H), dropped=dict(steps), own=ownn, G1=g1)

    # ---- fallback (A6 order, applied by G1 only; H4)
    memo = {}

    def build_m(cur):
        k = tuple(cur)
        if k not in memo:
            memo[k] = build(list(cur), JOINT["primary"], "primary_" + "_".join(cur))
        return memo[k]
    cur = list(EXPOS); steps = []
    for med in FALLBACK:                                   # A6 order, read literally (H4)
        H, st = build_m(cur); st = dict(st)
        if st["own"][med] < 15:
            st["fallback"] = f"{med} fails G1 ({st['own'][med]} own < 15): dropped"; cur.remove(med)
        else:
            st["fallback"] = f"{med} passes G1 ({st['own'][med]} own): kept"
        steps.append(st)
    H, st = build_m(cur); steps.append(dict(st, fallback="final"))
    final_g1 = steps[-1]["G1"]
    R["fallback_steps"] = steps
    R["final_model"] = dict(exposures=cur, rows=len(H), G1=final_g1,
                            verdict="extended model estimable" if final_g1 else "not estimable (an exposure fails G1)")
    log(f"[final] HF ~ {' + '.join(cur)}; {len(H)} rows; G1 {final_g1}")

    # ---- gene windows (AF own rows), EAF of AF
    genes = {}
    for ln in io.open(GLIST):
        t = ln.split()
        if len(t) == 4 and t[3] in HF_GENES:
            genes.setdefault(t[3], []).append((t[0].replace("chr", ""), int(t[1]), int(t[2])))
    assert set(genes) == set(HF_GENES)

    def gw(rs, h):
        return [g for g, lst in genes.items() for c, a, b in lst if h["chr"] == c and a - 500_000 <= h["pos"] <= b + 500_000] \
            if rs in own.get("AF", {}) and "AF" in cur else []

    Hs, st_s = build(cur, JOINT["r2_0.001"], "r2_0.001")
    R["r2_0.001_model"] = st_s
    allrs = sorted(set(H) | set(Hs))
    frq = {}
    if "AF" in cur:
        d = os.path.join(DATA, "clump"); ext = os.path.join(d, "freq.keep.txt")
        io.open(ext, "w", encoding="utf-8", newline="").write("".join(s + "\n" for s in allrs))
        run_plink(["--extract", ext, "--freq", "--out", os.path.join(d, "freq")])
        with io.open(os.path.join(d, "freq.frq"), encoding="utf-8") as f:
            h = f.readline().split()
            for ln in f:
                t = ln.split(); frq[t[h.index("SNP")]] = (t[h.index("A1")], float(t[h.index("MAF")]))

    def eaf_af(rs, h):
        v, _ = af_look(rs)
        if v is not None and v[3] == v[3]:
            return v[3], "Freq_A2"
        A1, maf = frq[rs]
        return (maf if A1 == h["a1"] else 1 - maf), "panel"

    def write(H, expos, tag, swap_sbp=None):
        rows = sorted(H, key=lambda s: (int(H[s]["chr"]), H[s]["pos"]))
        fpath = os.path.join(DATA, f"model_{tag}.tsv"); cnt = Counter(); gwr = []
        with io.open(fpath, "w", encoding="utf-8", newline="") as w:
            w.write("SNP\tCHR\tPOS19\tA1\tA2\t" + "\t".join(f"bx_{e}\tsx_{e}\tp_{e}" for e in expos) + "\t"
                    + "\t".join(f"own_{e}" for e in expos) + "\tgene_window\tin_noUKB\tin_FinnGen\teaf_AF\teaf_AF_src\n")
            n = 0
            for s in rows:
                h = H[s]; v = dict(h["vals"])
                if swap_sbp is not None:
                    nv, why = neale_look(s)
                    if nv is None:
                        cnt[f"Neale_{why}"] += 1; continue
                    v["SBP"] = nv
                g = gw(s, h)
                if g:
                    gwr.append([s, g])
                if "AF" in expos:
                    ea, src = eaf_af(s, h); cnt[f"eaf_{src}"] += 1
                else:
                    ea, src = float("nan"), "NA"
                w.write(f"{s}\t{h['chr']}\t{h['pos']}\t{h['a1']}\t{h['a2']}\t"
                        + "\t".join(f"{v[e][0]:.8g}\t{v[e][1]:.8g}\t{v[e][2]:.6g}" for e in expos) + "\t"
                        + "\t".join(str(int(s in own[e])) for e in expos)
                        + f"\t{int(bool(g))}\t{int(present(NUK, s, h['a1'], h['a2']))}"
                        + f"\t{int(present(FGK, h['chr'] + ':' + str(h['pos']), h['a1'], h['a2']))}\t{ea:.6g}\t{src}\n")
                n += 1
        own_n = {e: 0 for e in expos}; nuk = fg = 0
        hdr = io.open(fpath, encoding="utf-8").readline().rstrip("\n").split("\t")
        for ln in io.open(fpath, encoding="utf-8").read().splitlines()[1:]:
            t = ln.split("\t")
            for e in expos:
                own_n[e] += int(t[hdr.index(f"own_{e}")])
            nuk += int(t[hdr.index("in_noUKB")]); fg += int(t[hdr.index("in_FinnGen")])
        log(f"[write] {tag}: L {n}; own {own_n}; noUKB {nuk}; FinnGen {fg}; {dict(cnt)}; gene-window rows {len(gwr)}")
        return dict(file=os.path.relpath(fpath, BASE).replace("\\", "/"), sha256=hfile(fpath, "sha256"), L=n, K=len(expos),
                    own=own_n, L_noUKB=nuk, L_FinnGen=fg, counts=dict(cnt), gene_window_rows=gwr, exposures=expos)

    R["models"] = {"primary": write(H, cur, "primary"), "r2_0.001": write(Hs, cur, "r2_0.001")}
    if "SBP" in cur:
        R["models"]["neale"] = write(H, cur, "neale", swap_sbp=True)
    assert R["models"]["primary"]["L"] == len(H)
    R["genes"] = genes

    # ---- null correlations (H12)
    Zx = {"eGFR": zEG, "AF": zAF}
    R["covariance"] = {"primary": covariance(cur, Zx, bb_rs, "primary")}
    if "SBP" in cur:
        zc = np.load(NEALE_NULLZ); assert len(zc) == len(bb_rs)
        R["covariance"]["neale"] = covariance(cur, dict(Zx, SBP=zc), bb_rs, "neale")
    R["eGFR_counts"] = EG["counts"]; R["eGFR_backbone_z"] = EG["backbone_z"]
    R["neale_stream"] = dict(rows=NE["rows"], low_conf_dropped_at_capture=NE["low_conf_dropped_at_capture"])
    R["secs"] = round(time.time() - t00)
    R["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    jdump(R, os.path.join(RES, "A_EUR_extract.json"))
    log("=== 92m_a extract done (no outcome beta/SE read) ===")


# ------------------------------------------------------------------ outcomes (only after the gate files exist)
def outcomes():
    assert hfile(PRESPEC, "sha256") == PIN_SHA
    miss = [p for p in GATE_FILES if not os.path.exists(p)]
    assert not miss, f"REFUSED: gate files missing {miss}"                    # SEPARATION ASSERTION (order)
    pm = os.path.getmtime(PRESPEC)
    assert all(os.path.getmtime(p) > pm for p in GATE_FILES), "a gate file predates the pin"
    X = jload(os.path.join(RES, "A_EUR_extract.json"))
    gm = {os.path.basename(p): time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(os.path.getmtime(p))) for p in GATE_FILES}
    t_first = time.strftime("%Y-%m-%dT%H:%M:%S")
    log(f"[ORDER] gate files {gm}; first outcome beta read at {t_first}")
    rows = {}
    for tag, M in X["models"].items():
        f = os.path.join(BASE, M["file"]); assert hfile(f, "sha256") == M["sha256"], f"{f} changed"
        rows[tag] = list(__import__("csv").DictReader(io.open(f, encoding="utf-8"), delimiter="\t"))
    want_rs = {r["SNP"] for v in rows.values() for r in v}
    want_pos = {f"{r['CHR']}:{r['POS19']}" for v in rows.values() for r in v}
    OUT = {}
    # HF (GCST90728695): beta, se, eaf, n_case, N_total
    with gzip.open(HF_PATH, "rt", errors="replace") as fh:
        h = fh.readline().rstrip("\n").split("\t")
        ix = {c: h.index(c) for c in ("rsid", "effect_allele", "other_allele", "beta", "standard_error",
                                      "effect_allele_frequency", "n_case", "N_total")}
        d = {}
        for ln in fh:
            t = ln.rstrip("\n").split("\t")
            if len(t) == len(h) and t[ix["rsid"]] in want_rs:
                d.setdefault(t[ix["rsid"]], []).append([t[ix[c]] for c in ("effect_allele", "other_allele", "beta",
                                                        "standard_error", "effect_allele_frequency", "n_case", "N_total")])
    OUT["HF"] = d; log(f"[outcomes] HF: {len(d)} of {len(want_rs)}")
    with gzip.open(NOUKB_PATH, "rt", errors="replace") as fh:
        h = fh.readline().rstrip("\n").split("\t")
        ix = {c: h.index(c) for c in ("final_rsid", "Allele1", "Allele2", "Effect", "StdErr")}
        d = {}
        for ln in fh:
            t = ln.rstrip("\n").split("\t")
            if len(t) > ix["final_rsid"] and t[ix["final_rsid"]] in want_rs:
                d.setdefault(t[ix["final_rsid"]], []).append([t[ix["Allele1"]], t[ix["Allele2"]], t[ix["Effect"]], t[ix["StdErr"]]])
    OUT["noUKB"] = d; log(f"[outcomes] noUKB: {len(d)}")
    with gzip.open(FINN_PATH, "rt", errors="replace") as fh:
        h = fh.readline().rstrip("\n").split("\t")
        ix = {c: h.index(c) for c in ("#chrom", "pos", "ref", "alt", "beta", "sebeta")}
        d = {}
        for ln in fh:
            t = ln.rstrip("\n").split("\t")
            if len(t) > ix["sebeta"]:
                k = f"{t[ix['#chrom']]}:{t[ix['pos']]}"
                if k in want_pos:
                    d.setdefault(k, []).append([t[ix["alt"]], t[ix["ref"]], t[ix["beta"]], t[ix["sebeta"]]])
    OUT["FinnGen"] = d; log(f"[outcomes] FinnGen: {len(d)}")

    def outval(src, r):
        a1, a2 = r["A1"], r["A2"]
        recs = OUT[src].get(r["SNP"] if src != "FinnGen" else f"{r['CHR']}:{r['POS19']}", [])
        recs = [x for x in recs if {x[0].upper(), x[1].upper()} == {a1, a2}]
        if len(recs) != 1:
            return None
        x = recs[0]; b, se = float(x[2]), float(x[3])
        if not se > 0:
            return None
        s = 1.0 if x[0].upper() == a1 else -1.0
        extra = {}
        if src == "HF":
            f = float(x[4]) if x[4] not in ("", "NA") else float("nan")
            extra = dict(eaf_out=(f if s > 0 else 1 - f), ncase_out=float(x[5]), ntot_out=float(x[6]))
        return dict(by=s * b, sy=se, **extra)

    variants = [("primary", "primary", "HF"), ("r2_0.001", "r2_0.001", "HF"), ("primary_noUKB", "primary", "noUKB"),
                ("primary_FinnGen", "primary", "FinnGen")]
    if "neale" in rows:
        variants += [("neale", "neale", "HF"), ("neale_noUKB", "neale", "noUKB"), ("neale_FinnGen", "neale", "FinnGen")]
    info = dict(gate_mtimes=gm, first_outcome_read=t_first, variants={})
    for vt, mt, src in variants:
        out = []; miss = 0
        for r in rows[mt]:
            if src == "noUKB" and r["in_noUKB"] != "1":
                continue
            if src == "FinnGen" and r["in_FinnGen"] != "1":
                continue
            v = outval(src, r)
            if v is None:
                miss += 1; continue
            q = dict(r); q.update({k: f"{x:.8g}" for k, x in v.items()}); out.append(q)
        fp = os.path.join(DATA, f"fit_{vt}.tsv")
        cols = list(out[0].keys())
        with io.open(fp, "w", encoding="utf-8", newline="") as w:
            w.write("\t".join(cols) + "\n" + "".join("\t".join(q[c] for c in cols) + "\n" for q in out))
        info["variants"][vt] = dict(model=mt, outcome=src, file=os.path.relpath(fp, BASE).replace("\\", "/"), L=len(out),
                                    dropped_at_beta_read=miss, gate_L=X["models"][mt]["L"])
        log(f"[outcomes] {vt}: L {len(out)} (gate L {X['models'][mt]['L']}; dropped at beta read {miss})")
    jdump(info, os.path.join(RES, "A_EUR_outcomes.json"))


if __name__ == "__main__":
    {"extract": extract, "outcomes": outcomes}[sys.argv[1]]()
