# -*- coding: utf-8 -*-
"""90a (Paper 4, mech1221 Part A-EAS, stage 1): instrument pool, complete-case matrices and sampling correlations
for HF ~ BMI + CAD + T2D + SBP + eGFR + AF (East Asian), with the pinned fallback order.

Pinned prespecification: results/v48/mech1221_PRESPEC.txt (parent: mvmr_eas_hf_PRESPEC.txt); clarifications in
results/v48/mech1221_DEVIATIONS.txt (block 1, written before this script existed).
Reuses lib_mvmr_eas, 82a (harmonise_source, clump, build_model, matrix_text, liftover) and 82n (z extraction,
truncation-corrected correlations) by import; edits none of them. Outcome rows enter only by PRESENCE (TPMI, QC PASS).
Writes only to data/mvmr_eas_mech1221/ and results/v48/mech1221/. Resumable: every stream is cached with a hash.

Run:  python -u 90a_mech_eas_extract.py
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

import os, sys, io, json, time, hashlib, importlib.util, itertools, subprocess, gzip
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib_mvmr_eas as L


def _imp(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


M82a = _imp("m82a", "82a_mvmr_eas_extract.py")      # import-time constants use the ORIGINAL L.MV (not used here)
M82n = _imp("m82n", "82n_null_corr_eas.py")         # BACKBONE constant = data/mvmr_eas/hm3_backbone.tsv (read only)

ROOT = L.ROOT
BASE = L.BASE
OLD_MV = os.path.join(BASE, "data/mvmr_eas")
MV = os.path.join(BASE, "data/mvmr_eas_mech1221")
RES = os.path.join(BASE, "results/v48/mech1221")
os.makedirs(MV, exist_ok=True); os.makedirs(RES, exist_ok=True)
L.MV = MV                                           # every call-time write of the reused code goes to MV
PRESPEC = os.path.join(BASE, "results/v48/mech1221_PRESPEC.txt")
PIN_SHA = "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
EAS = os.path.join(ROOT, "paper 3.eas/analysis/data/eas_outcomes")
AF_PATH = os.path.join(EAS, "BBJ_AF_2022.sumstats.gz")
AF_MD5 = "496ce37cef199e4b1a9b91b0eebd90c0"
EGFR_PATH = os.path.join(EAS, "hum0014.v7.eGFR/BBJ.eGFR.autosome.txt")
GLIST = os.path.join(ROOT, "paper 6/analysis/data/annotation/glist-hg19")
GLIST_MD5 = "d72643c547803fba23c7f70490fbe269"
HF_GENES = ["TTN", "BAG3", "HSPB7", "ALPK3", "LMNA", "MYH6", "MYH7", "PLN"]
GW = 5e-8

L.SRC["eGFR"] = dict(path=EGFR_PATH, build="hg19", chr="CHR", pos="POS", ea="ALT", oa="REF", eaf="Frq", beta="BETA",
                     se="SE", p="P", n="N", n_const=None, rsid="SNP", qc=None, check_cols=None)
L.SRC["AF"] = dict(path=AF_PATH, build="hg19", chr="CHR", pos="POS", ea="ALT", oa="REF", eaf="AAF", beta="BETA",
                   se="SE", p="P", n="N", n_const=None, rsid=None, qc=None, check_cols=None)

ALL6 = ["BMI", "CAD", "T2D", "SBP", "eGFR", "AF"]
M82a.EXPOS = ALL6                                   # own-instrument counts in build_model / matrix flags
log = L.log


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ------------------------------------------------------------------ AF: genome-wide significant rows (worker)
AF_SIG = os.path.join(MV, "AF.eas.sig.tsv")
AF_CLUMPED = os.path.join(MV, "AF.eas.clumped.tsv")


def af_sig_task(_=None):
    meta_p = AF_SIG + ".meta.json"
    if os.path.exists(AF_SIG) and os.path.exists(meta_p):
        return "AFsig", json.load(open(meta_p)), "cached"
    t0 = time.time()
    sig = []
    nrows = nbad = 0
    with gzip.open(AF_PATH, "rt", encoding="utf-8", newline="\n") as f:
        hdr = f.readline().rstrip("\r\n").split("\t")
        assert hdr == ["CHR", "POS", "REF", "ALT", "AAF", "BETA", "SE", "P", "N", "INFO"], hdr
        for ln in f:
            nrows += 1
            t = ln.rstrip("\r\n").split("\t")
            if len(t) != 10:
                nbad += 1; continue
            try:
                p = float(t[7])
            except ValueError:
                continue
            if p < GW:
                sig.append(t)
    if nbad:
        raise RuntimeError(f"AF: {nbad} malformed rows")
    # map chr:pos to a UNIQUE allele-compatible panel record
    pos = {(L.norm_chr(t[0]), t[1]) for t in sig}
    rec = {}
    with io.open(L.BIM, errors="replace") as f:
        for ln in f:
            c, rs, cm, bp, a1, a2 = ln.split()
            k = (L.norm_chr(c), bp)
            if k in pos:
                rec.setdefault(k, []).append((rs, a1.upper(), a2.upper()))
    out = {}
    n_nomap = n_ambig = 0
    for t in sig:
        k = (L.norm_chr(t[0]), t[1])
        ok = [r for r in rec.get(k, []) if L.alleles_compatible(r[1], r[2], t[3].upper(), t[2].upper())]
        if len(ok) != 1 or not ok[0][0].startswith("rs"):
            n_nomap += (len(ok) == 0); n_ambig += (len(ok) > 1); continue
        rs = ok[0][0]
        row = (rs, t[3].upper(), t[2].upper(), t[4], t[5], t[6], t[7], t[8], t[9])
        if rs not in out or float(row[6]) < float(out[rs][6]):
            out[rs] = row
    txt = "SNP\teffect_allele\tother_allele\teaf\tbeta\tse\tpval\tN\tINFO\n" + "".join("\t".join(r) + "\n" for r in out.values())
    L.write_atomic(AF_SIG, txt)
    meta = dict(nrows=nrows, n_sig_rows=len(sig), n_mapped_unique_rsid=len(out), n_unmapped=n_nomap, n_ambiguous=n_ambig,
                seconds=round(time.time() - t0, 1), size=os.path.getsize(AF_PATH))
    json.dump(meta, open(meta_p, "w"), indent=1)
    return "AFsig", meta, "streamed"


def stage_a_worker(name):
    if name == "AFsig":
        return af_sig_task()
    return M82n.extract_z(name)                         # writes data/mvmr_eas_mech1221/hm3_z_<name>.npy


def clump_af():
    """04_clump_eas.R rule: PLINK --clump, p1 = 1, r2 0.001, 10,000 kb, on the EAS panel."""
    if os.path.exists(AF_CLUMPED):
        return
    rows = [ln.rstrip("\n").split("\t") for ln in io.open(AF_SIG, encoding="utf-8")][1:]
    d = os.path.join(MV, "clump"); os.makedirs(d, exist_ok=True)
    assoc = os.path.join(d, "AF_own.assoc.txt")
    L.write_atomic(assoc, "SNP\tP\n" + "".join(f"{r[0]}\t{max(float(r[6]), 1e-300):.6g}\n" for r in rows))
    out = os.path.join(d, "AF_own")
    r = subprocess.run([L.PLINK, "--bfile", L.PANEL, "--memory", "2000", "--threads", "1", "--clump", assoc,
                        "--clump-p1", "1", "--clump-r2", "0.001", "--clump-kb", "10000", "--clump-snp-field", "SNP",
                        "--clump-field", "P", "--out", out], capture_output=True, text=True)
    if not os.path.exists(out + ".clumped"):
        raise RuntimeError("AF clump failed\n" + r.stdout[-1500:])
    idx = set()
    with io.open(out + ".clumped") as f:
        h = f.readline().split(); i = h.index("SNP")
        for ln in f:
            t = ln.split()
            if len(t) > i:
                idx.add(t[i])
    keep = [r_ for r_ in rows if r_[0] in idx]
    L.write_atomic(AF_CLUMPED, "SNP\teffect_allele\tother_allele\teaf\tbeta\tse\tpval\tN\tINFO\n" +
                   "".join("\t".join(r_) + "\n" for r_ in keep))


def read_own(e):
    if e != "AF":
        return L.read_instruments(e)
    out = []
    with io.open(AF_CLUMPED, encoding="utf-8") as f:
        f.readline()
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            out.append(dict(snp=t[0], ea=t[1], oa=t[2], eaf=t[3], beta=float(t[4]), se=float(t[5]), p=float(t[6]),
                            info=t[8]))
    return out


# ------------------------------------------------------------------ pool (82a build_pool logic, six exposures)
POOLF = os.path.join(MV, "pool_snps.tsv")


def build_pool():
    inst = {e: read_own(e) for e in ALL6}
    pool = {}
    for e in ALL6:
        for r in inst[e]:
            pool.setdefault(r["snp"], {})[e] = r
    recs, _ = L.read_bim(set(pool))
    out, unresolved = {}, []
    for rs, own in pool.items():
        e0 = next(iter(own))
        ok = [x for x in recs.get(rs, []) if L.alleles_compatible(x[2], x[3], own[e0]["ea"], own[e0]["oa"])]
        if len(ok) != 1:
            unresolved.append((rs, len(recs.get(rs, [])), len(ok))); continue
        c, bp, a1, a2 = ok[0]
        if all(L.alleles_compatible(a1, a2, r["ea"], r["oa"]) for r in own.values()):
            out[rs] = dict(chr=c, pos19=bp, a1=a1, a2=a2, own=own)
        else:
            unresolved.append((rs, "alleles disagree", 0))
    n_un = M82a.liftover(out)
    cols = ["rsid", "chr", "pos19", "pos38", "chr38", "how38", "a1", "a2", "palindromic"] + [f"in_{e}" for e in ALL6]
    t = "\t".join(cols) + "\n"
    for rs, d in out.items():
        t += "\t".join([rs, d["chr"], d["pos19"], d["pos38"] or "NA", d["chr38"] or "NA", d["how38"], d["a1"], d["a2"],
                        str(int(L.palindromic(d["a1"], d["a2"])))] + [str(int(e in d["own"])) for e in ALL6]) + "\n"
    L.write_atomic(POOLF, t)
    return inst, {e: len(v) for e, v in inst.items()}, unresolved, n_un


def load_pool():
    d = {}
    with io.open(POOLF, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        for ln in f:
            r = dict(zip(h, ln.rstrip("\n").split("\t"))); d[r["rsid"]] = r
    return d


def raw_path(name):
    return os.path.join(MV, f"raw_{name}.tsv")


def stream_task(name):
    pool = load_pool()
    ph = L.set_hash([f"{r['rsid']}|{r['chr']}|{r['pos19']}|{r['pos38']}" for r in pool.values()] + [name])
    meta_p = raw_path(name) + ".meta.json"
    size = os.path.getsize(L.SRC[name]["path"])
    if os.path.exists(raw_path(name)) and os.path.exists(meta_p):
        m = json.load(open(meta_p))
        if m.get("pool_hash") == ph and m.get("size") == size:
            return name, m, "cached"
    wanted = {}
    for rs, r in pool.items():
        if L.SRC[name]["build"] == "hg19":
            wanted.setdefault((r["chr"], r["pos19"]), []).append(rs)
        elif r["pos38"] != "NA":
            wanted.setdefault((r["chr38"], r["pos38"]), []).append(rs)
    hits, meta = L.stream_hits(name, wanted, log=lambda s: None)
    meta["pool_hash"] = ph; meta["n_wanted_keys"] = len(wanted)
    L.write_raw(raw_path(name), hits)
    json.dump(meta, open(meta_p, "w"), indent=1)
    return name, meta, "streamed"


# ------------------------------------------------------------------ sampling correlations (82n estimator, 6 traits)
def null_corr():
    rows = M82n.load_backbone()
    bh = L.set_hash(r[0] for r in rows)
    Z = []
    for t in ALL6:
        p = os.path.join(OLD_MV if t in ("BMI", "CAD", "T2D", "SBP") else MV, f"hm3_z_{t}.npy")
        m = json.load(open(p + ".meta.json"))
        assert m["backbone_hash"] == bh, (t, "backbone hash differs")
        Z.append(np.load(p))
    Z = np.column_stack(Z)
    chrom = np.array([int(r[1]) for r in rows]); pos = np.array([int(r[2]) for r in rows])
    ids = np.array([r[0] for r in rows])
    kept = set(open(os.path.join(OLD_MV, "hm3_prune.prune.in")).read().split())
    keep = np.array([s in kept for s in ids])
    Zk = Z[keep]; blk = chrom[keep].astype(np.int64) * 1000 + pos[keep] // M82n.BLOCK
    from scipy.stats import norm
    pin = [float((np.abs(Zk[:, j][~np.isnan(Zk[:, j])]) < 1).mean()) for j in range(len(ALL6))]
    rng = np.random.default_rng(M82n.SEED)
    absZ = np.abs(Zk)
    res = []
    for a, b in itertools.combinations(range(len(ALL6)), 2):
        both = ~np.isnan(Zk[:, a]) & ~np.isnan(Zk[:, b])
        m = both & (absZ[:, a] < 1) & (absZ[:, b] < 1)
        ca, cb = (float(norm.ppf((1 + pin[j]) / 2)) for j in (a, b))
        d = M82n.boot(Zk[m, a], Zk[m, b], blk[m], rng, corr=True, tab_infl=M82n.trunc_corr_table(ca, cb))
        res.append(dict(trait_a=ALL6[a], trait_b=ALL6[b], set="pair_null", n_snps=int(m.sum()), r_raw=d["r_raw"],
                        r_rangecorr=d["r_corr"], r_rangecorr_infl=d["r_corr_infl"], se_boot_rangecorr_infl=d["se_corr_infl"]))
    # known answer: pairs among the parent's traits reproduce results/v48/eas_null_corr.tsv
    old = {}
    with io.open(os.path.join(BASE, "results/v48/eas_null_corr.tsv"), encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        for ln in f:
            r = dict(zip(h, ln.rstrip("\n").split("\t")))
            if r["set"] == "pair_null":
                old[(r["trait_a"], r["trait_b"])] = r
    n_chk = 0
    for r in res:
        o = old.get((r["trait_a"], r["trait_b"]))
        if o is None:
            continue
        n_chk += 1
        for c in ("r_raw", "r_rangecorr", "r_rangecorr_infl"):
            if abs(float(o[c]) - r[c]) > 6e-5:
                raise RuntimeError(f"null corr {r['trait_a']}-{r['trait_b']} {c}: {r[c]} != parent {o[c]}")
    assert n_chk == 6, n_chk
    cols = list(res[0].keys())
    L.write_atomic(os.path.join(RES, "eas6_null_corr.tsv"), "\t".join(cols) + "\n" + "".join(
        "\t".join(f"{r[c]:.5f}" if isinstance(r[c], float) else str(r[c]) for c in cols) + "\n" for r in res))
    R = np.eye(6)
    for r in res:
        i, j = ALL6.index(r["trait_a"]), ALL6.index(r["trait_b"]); R[i, j] = R[j, i] = r["r_rangecorr_infl"]
    ev = float(np.linalg.eigvalsh(R).min())
    return dict(n_pairs=len(res), n_reproduced_parent=n_chk, min_eigen_est6=ev, pin=dict(zip(ALL6, pin)),
                n_pruned=int(keep.sum()))


# ------------------------------------------------------------------ main
def main():
    t00 = time.time()
    C = {}
    sha = sha256(PRESPEC)
    assert sha == PIN_SHA, f"prespec sha256 changed: {sha}"
    pin_mtime = os.path.getmtime(PRESPEC)
    assert os.path.getmtime(os.path.join(BASE, "results/v48/mech1221_DEVIATIONS.txt")) > pin_mtime
    am = md5(AF_PATH)
    assert am == AF_MD5, f"AF md5 {am} != pinned {AF_MD5}"
    assert md5(GLIST) == GLIST_MD5
    C["order"] = dict(prespec_sha256=sha, prespec_mtime=time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(pin_mtime)),
                      af_md5=am, af_size=os.path.getsize(AF_PATH))
    log(f"[order] prespec sha OK; AF md5 {am} == pinned")

    # stage A: AF significant rows + HapMap3 z for eGFR and AF (parallel)
    import multiprocessing as mp
    with mp.get_context("spawn").Pool(3) as p:
        for name, meta, how in p.imap_unordered(stage_a_worker, ["AFsig", "eGFR", "AF"]):
            C.setdefault("stageA", {})[name] = {k: v for k, v in meta.items() if k != "path"}
            log(f"[stageA] {name}: {how} {json.dumps({k: v for k, v in meta.items() if k in ('nrows','n_found','n_sig_rows','n_mapped_unique_rsid','seconds')})}")
    clump_af()
    af_own = read_own("AF")
    infos = [float(r["info"].split("=")[1]) for r in af_own]
    C["AF_instruments"] = dict(n=len(af_own), min_info=min(infos), n_info_lt_0p8=sum(i < 0.8 for i in infos))
    log(f"[AF] own instruments {len(af_own)}; min INFO {min(infos):.3f}")

    # stage B: pool, stream every source for pool rows (parallel)
    inst, n_inst, unresolved, n_un = build_pool()
    pool = load_pool()
    C["pool"] = dict(n_instruments=n_inst, union=len(pool) + len(unresolved), resolved=len(pool), unresolved=unresolved,
                     unlifted=n_un, palindromic=sum(r["palindromic"] == "1" for r in pool.values()))
    log(f"[pool] {json.dumps(C['pool'], default=str)}")
    names = ["BMI", "CAD", "T2D", "SBP", "eGFR", "AF", "TPMI"]
    with mp.get_context("spawn").Pool(len(names)) as p:
        for name, meta, how in p.imap_unordered(stream_task, names):
            C.setdefault("stream", {})[name] = {k: v for k, v in meta.items() if k not in ("path", "qc_vals")}
            log(f"[stream] {name}: {how}; rows {meta['nrows']:,}; hits {meta['nhits']}")
    H = {}
    for name in names:
        H[name] = M82a.harmonise_source(name, pool, L.read_raw(raw_path(name)))
        st = {}
        for h in H[name].values():
            st[h["status"]] = st.get(h["status"], 0) + 1
        C.setdefault("status", {})[name] = st

    # own-instrument reproduction (full file == instrument file); rsID-defined sources may miss (as 82a)
    rep = {}
    for e in ALL6:
        n_chk = n_bad = n_miss = 0
        for r in inst[e]:
            if r["snp"] not in pool or H[e][r["snp"]]["status"] == "palindromic":
                continue
            h = H[e][r["snp"]]
            if h["status"] != "ok":
                n_miss += 1; continue
            pr = pool[r["snp"]]
            hi = L.harmonise(pr["a1"], pr["a2"], r["ea"], r["oa"])
            bi = -r["beta"] if hi[0] else r["beta"]
            n_chk += 1
            if abs(bi - h["beta"]) > 1e-6 * max(1, abs(bi)) or abs(r["se"] - h["se"]) > 1e-6 * max(1, r["se"]):
                n_bad += 1
        rep[e] = dict(checked=n_chk, differ=n_bad, not_found=n_miss)
        if n_bad:
            raise RuntimeError(f"own-instrument reproduction failed for {e}: {rep[e]}")
    C["own_instrument_reproduction"] = rep
    log(f"[check] own instruments reproduce: {json.dumps(rep)}")

    # GWAS record: build check (allele-compatible position hits), effect allele, scale, N; EAF concordance vs BBJ BMI
    rec = {}
    for e in ALL6:
        ok = [h for h in H[e].values() if h["status"] == "ok"]
        sig = []
        for h in ok:
            try:
                n = float(h["n"]); f = h["eaf"]
            except ValueError:
                continue
            if 0.05 <= f <= 0.95 and n > 0:
                sig.append(h["se"] * np.sqrt(2 * f * (1 - f) * n))
        conc = [abs(h["eaf"] - H["BMI"][s]["eaf"]) for s, h in H[e].items()
                if h["status"] == "ok" and H["BMI"][s]["status"] == "ok" and h["eaf"] == h["eaf"] and H["BMI"][s]["eaf"] == H["BMI"][s]["eaf"]]
        ns = [float(h["n"]) for h in ok if h["n"] not in ("NA", "")]
        rec[e] = dict(path=os.path.relpath(L.SRC[e]["path"], ROOT), build=L.SRC[e]["build"], effect_allele_column=L.SRC[e]["ea"],
                      n_pool_rows_ok=len(ok), pool_hit_rate_nonpalindromic=round(len(ok) / max(1, sum(r["palindromic"] == "0" for r in pool.values())), 4),
                      residual_sd_median=float(np.median(sig)) if sig else None,
                      N_median=float(np.median(ns)) if ns else None,
                      eaf_vs_BBJ_BMI_n=len(conc), eaf_vs_BBJ_BMI_max_abs_diff=round(max(conc), 4) if conc else None,
                      eaf_vs_BBJ_BMI_n_gt_0p15=sum(c > 0.15 for c in conc))
    C["gwas_record"] = rec
    log("[record] " + json.dumps({e: (r["residual_sd_median"], r["N_median"], r["eaf_vs_BBJ_BMI_max_abs_diff"]) for e, r in rec.items()}))

    # sampling correlations
    C["null_corr"] = null_corr()
    log(f"[nullcorr] {json.dumps(C['null_corr'])}")

    # gene window for the AF sensitivity: AF own instruments within 500 kb of the HF gene bodies (no outcome used)
    genes = {}
    for ln in io.open(GLIST):
        t = ln.split()
        if len(t) == 4 and t[3] in HF_GENES:
            genes.setdefault(t[3], []).append((L.norm_chr(t[0]), int(t[1]), int(t[2])))
    assert set(genes) == set(HF_GENES), set(HF_GENES) - set(genes)
    near = {}
    for rs, r in pool.items():
        if r["in_AF"] != "1":
            continue
        for g, lst in genes.items():
            for c, s, e in lst:
                if r["chr"] == c and s - 500_000 <= int(r["pos19"]) <= e + 500_000:
                    near.setdefault(rs, []).append(g)
    C["af_gene_window"] = dict(genes=genes, af_own_in_window=near)

    # models with the pinned fallback order (A6)
    cur = list(ALL6)
    steps = []
    final = None
    for med in ["AF", "eGFR", "SBP", None]:
        uni = [s for s in pool if any(pool[s][f"in_{e}"] == "1" for e in cur)]
        tag = "m_" + "_".join(cur)
        kept, st = M82a.build_model(tag, pool, H, cur, cur, "TPMI", uni, 0.01, 10000)
        own = {e: st["own_instruments"][e] for e in cur}
        g1 = st["final_rows"] >= 50 and all(v >= 15 for v in own.values())
        steps.append(dict(model=tag, exposures=list(cur), rows=st["final_rows"], own=own, G1=g1, clump=st["clump"],
                          waterfall={k: v for k, v in st.items() if k.startswith("after_") or k == "pool"}))
        log(f"[model] {tag}: rows {st['final_rows']}; own {own}; G1 {g1}")
        if med is None or med not in cur:
            final = (tag, kept, cur, g1)
            if med is None:
                break
            continue
        if own[med] < 15:
            steps[-1]["fallback"] = f"{med} fails G1 ({own[med]} own < 15): dropped"
            cur = [e for e in cur if e != med]
        else:
            steps[-1]["fallback"] = f"{med} passes G1 ({own[med]} own): kept"
            final = (tag, kept, cur, g1)
    tag, kept, cur, g1 = final
    C["fallback_steps"] = steps
    C["final_model"] = dict(tag=tag, exposures=cur, rows=len(kept), G1=g1,
                            verdict=("extended model" if g1 and len(cur) > 3 else
                                     "only BMI, CAD, T2D remain: report the shipped model" if len(cur) == 3 else
                                     "extended model not estimable (an exposure fails G1; no other reduction permitted)"))
    # exposure-only copy for the outcome-free gate step, and the gene-window sensitivity matrix
    src = os.path.join(MV, f"model_{tag}.tsv")
    lines = io.open(src, encoding="utf-8").read().rstrip("\n").split("\n")
    hdr = lines[0].split("\t")
    drop = {"by", "sy", "p_out", "eaf_out"}
    keepc = [i for i, c in enumerate(hdr) if c not in drop]
    L.write_atomic(os.path.join(MV, "final_exposures_only.tsv"),
                   "".join("\t".join(ln.split("\t")[i] for i in keepc) + "\n" for ln in lines))
    if "AF" in cur:
        isnp = hdr.index("SNP")
        gw_rows = [ln for ln in lines[1:] if ln.split("\t")[isnp] not in near]
        L.write_atomic(os.path.join(MV, "final_genewindow_excl.tsv"), lines[0] + "\n" + "".join(l + "\n" for l in gw_rows))
        C["af_gene_window"]["rows_removed_from_final"] = sorted(set(near) & set(kept))
    C["final_model"]["file"] = os.path.relpath(src, BASE)
    C["final_model"]["sha256"] = sha256(src)
    C["runtime_s"] = round(time.time() - t00, 1)
    L.write_atomic(os.path.join(RES, "A_EAS_extract_counts.json"), json.dumps(C, indent=1, default=str))
    log(f"[done] final {tag} ({len(kept)} rows) in {C['runtime_s']}s")


if __name__ == "__main__":
    main()
