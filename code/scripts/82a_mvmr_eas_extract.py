# -*- coding: utf-8 -*-
"""82a (v4.8 gate G0, workstream B, step 2.2): build the East Asian multivariable-MR input matrices.

Follows the pinned prespecification (results/v48/mvmr_eas_hf_PRESPEC.txt) exactly:
  * pool = union of the existing clumped East Asian instruments (BMI 66, CAD 52, T2D 166; for S5 also BBJ SBP
    and LDL), P < 5e-8;
  * harmonise to the 1000G-EAS panel allele (g1000_eas_merged, n=481, hg19); palindromic SNVs dropped; no proxies;
  * every exposure association is read from the FULL GWAS files, not only from the existing lookups;
  * outcome rows: TPMI PheCode 428 (hg38, QC == PASS) primary; Enzan 2025 BBJ HF (hg19) supportive. Only the
    PRESENCE of an outcome row enters instrument selection; no outcome beta is used before the matrices are fixed;
  * complete cases first, THEN joint PLINK clump ranked by the smallest exposure P: r2 < 0.01 / 10,000 kb (primary);
    r2 < 0.001 / 10 Mb for sensitivity S6; --memory 2000, one PLINK process at a time.
No multivariable model is fitted and no conditional exposure -> HF estimate is computed here.

Run:  python 82a_mvmr_eas_extract.py    (streams ~65 M GWAS rows; run in the background, resumable)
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

import os, sys, io, json, time, subprocess, glob, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_mvmr_eas as L
from lib_mvmr_eas import log

EXPOS = ["BMI", "CAD", "T2D", "SBP", "LDL"]
PRIMARY3 = ["BMI", "CAD", "T2D"]
POOLF = os.path.join(L.MV, "pool_snps.tsv")
COUNTS = os.path.join(L.RES, "g0_extract_counts.json")
GW = 5e-8

# ------------------------------------------------------------------ stage 0: pool, panel records, hg38
def build_pool():
    inst = {e: L.read_instruments(e) for e in EXPOS}
    n_inst = {e: len(v) for e, v in inst.items()}
    for e, n in (("BMI", 66), ("CAD", 52), ("T2D", 166)):
        if n_inst[e] != n:
            raise RuntimeError(f"{e} clumped instruments: {n_inst[e]} != {n} stated in the prespecification")
    pool = {}
    for e in EXPOS:
        for r in inst[e]:
            pool.setdefault(r["snp"], {})[e] = r
    recs, _ = L.read_bim(set(pool))
    unresolved = []
    out = {}
    for rs, own in pool.items():
        lst = recs.get(rs, [])
        e0 = next(iter(own))
        ok = [x for x in lst if L.alleles_compatible(x[2], x[3], own[e0]["ea"], own[e0]["oa"])]
        if len(ok) != 1:
            unresolved.append((rs, len(lst), len(ok)))
            continue
        c, bp, a1, a2 = ok[0]
        # all exposures' instrument alleles must describe the same variant
        for e, r in own.items():
            if not L.alleles_compatible(a1, a2, r["ea"], r["oa"]):
                unresolved.append((rs, f"{e} alleles disagree", 0))
                break
        else:
            out[rs] = dict(chr=c, pos19=bp, a1=a1, a2=a2, own=own)
    return inst, n_inst, pool, out, unresolved

def liftover(out):
    """hg19 -> hg38. Primary: the 0-based-correct call. Fallback, only when that fails: script 38's convention (the
    1-based position passed as if 0-based), which lifts the NEXT base; it is kept because script 38 used it and its
    TPMI rows must be reproduced. Allele agreement then guards the match; a frequency check is reported in main()."""
    from pyliftover import LiftOver
    lo = LiftOver("hg19", "hg38")
    n_un = 0
    for rs, d in out.items():
        r = lo.convert_coordinate("chr" + d["chr"], int(d["pos19"]) - 1)      # pyliftover is 0-based in and out
        how = "exact"
        if not r:
            r = lo.convert_coordinate("chr" + d["chr"], int(d["pos19"]))
            how = "script38_convention_fallback"
            if r:
                d["pos38"] = str(r[0][1]); d["chr38"] = r[0][0].replace("chr", ""); d["how38"] = how
                continue
            d["pos38"] = None; d["chr38"] = None; d["how38"] = "unlifted"; n_un += 1
            continue
        d["pos38"] = str(r[0][1] + 1)
        d["chr38"] = r[0][0].replace("chr", "")
        d["how38"] = how
    return n_un

def write_pool(out):
    cols = ["rsid", "chr", "pos19", "pos38", "chr38", "how38", "a1", "a2", "palindromic"] + [f"in_{e}" for e in EXPOS]
    t = "\t".join(cols) + "\n"
    for rs, d in out.items():
        t += "\t".join([rs, d["chr"], d["pos19"], d["pos38"] or "NA", d["chr38"] or "NA", d["how38"], d["a1"], d["a2"],
                        str(int(L.palindromic(d["a1"], d["a2"])))] + [str(int(e in d["own"])) for e in EXPOS]) + "\n"
    L.write_atomic(POOLF, t)

def load_pool_table():
    d = {}
    with io.open(POOLF, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            r = dict(zip(h, t))
            d[r["rsid"]] = r
    return d

# ------------------------------------------------------------------ stage 1: stream every source (worker)
def raw_path(name):
    return os.path.join(L.MV, f"raw_{name}.tsv")

def stream_task(name):
    pool = load_pool_table()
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
    meta["pool_hash"] = ph
    meta["n_wanted_keys"] = len(wanted)
    L.write_raw(raw_path(name), hits)
    json.dump(meta, open(meta_p, "w"), indent=1)
    return name, meta, "streamed"

def stage_stream():
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    names = ["BMI", "CAD", "T2D", "SBP", "LDL", "TPMI", "ENZAN"]
    metas = {}
    t0 = time.time()
    with ctx.Pool(len(names)) as p:
        for name, meta, how in p.imap_unordered(stream_task, names):
            metas[name] = meta
            log(f"[stream] {name}: {how}; rows {meta['nrows']:,}; hits {meta['nhits']}; "
                f"{meta.get('seconds','?')}s  (elapsed {time.time()-t0:.0f}s)")
    q = metas["TPMI"]["qc_vals"]
    if set(q) - {"PASS", "FAIL"}:
        raise RuntimeError(f"TPMI QC column has values other than PASS/FAIL: {q}")
    return metas

# ------------------------------------------------------------------ stage 2: harmonise and cross-check
def harmonise_source(name, pool, raw):
    """rsid -> dict(status, beta, se, eaf, p, n, strand, nmatch, pos) aligned to the panel A1 allele."""
    res = {}
    for rs, r in pool.items():
        a1, a2 = r["a1"], r["a2"]
        if L.palindromic(a1, a2):
            res[rs] = dict(status="palindromic")
            continue
        c = raw.get(rs)
        if not c:
            res[rs] = dict(status="missing")
            continue
        pk = L.pick_row(c, a1, a2, require_pass=(name == "TPMI"))
        if pk is None:
            if name == "TPMI" and all(t[10] != "PASS" for t in c) and any(
                    L.alleles_compatible(a1, a2, t[3], t[4]) for t in c):
                res[rs] = dict(status="qc_fail")
            else:
                res[rs] = dict(status="allele_mismatch")
            continue
        t, flip, strand, nm = pk
        b = float(t[6]); s = float(t[7])
        if not (s > 0) or b != b:
            res[rs] = dict(status="bad_se")
            continue
        eaf = float(t[5]) if t[5] not in ("", "NA", "nan") else float("nan")
        res[rs] = dict(status="ok", beta=-b if flip else b, se=s, eaf=(1 - eaf) if flip else eaf,
                       p=float(t[8]) if t[8] not in ("", "NA") else float("nan"), n=t[9], strand=strand,
                       nmatch=nm, flip=flip, pos=t[2])
    return res

def shipped_style_tpmi(pool, raw_tpmi):
    """Replicates script 38: first TPMI row at the lifted position with compatible alleles and QC != FAIL
    (palindromes are NOT dropped there). Returns rsid -> (ea, oa, eaf, beta, se, p)."""
    got = {}
    for rs, r in pool.items():
        for t in raw_tpmi.get(rs, []):
            if t[10].strip().upper() == "FAIL":
                continue
            if L.alleles_compatible(r["a1"], r["a2"], t[3], t[4]):
                got[rs] = (t[3], t[4], t[5], float(t[6]), float(t[7]), t[8])
                break
    return got

def check_own_instruments(inst, pool_ok, H):
    """Full-GWAS rows at each exposure's OWN clumped instruments must equal the clumped files (same file,
    same variant): proves the position+allele join recovers what the shipped extraction recovered."""
    rep = {}
    for e in EXPOS:
        n_chk = n_bad = n_missing = n_pal = 0
        bad = []
        for r in inst[e]:
            rs = r["snp"]
            if rs not in pool_ok:
                continue
            p = pool_ok[rs]
            h = H[e][rs]
            if h["status"] == "palindromic":
                n_pal += 1
                continue
            if h["status"] != "ok":
                n_missing += 1
                bad.append((rs, h["status"]))
                continue
            hi = L.harmonise(p["a1"], p["a2"], r["ea"], r["oa"])
            bi = -r["beta"] if hi[0] else r["beta"]
            n_chk += 1
            if not (math.isclose(bi, h["beta"], rel_tol=1e-6, abs_tol=1e-12) and
                    math.isclose(r["se"], h["se"], rel_tol=1e-6, abs_tol=1e-12)):
                n_bad += 1
                bad.append((rs, "beta/se differ", bi, h["beta"], r["se"], h["se"]))
        rep[e] = dict(n_checked=n_chk, n_palindromic_skipped=n_pal, n_not_found=n_missing, n_differ=n_bad,
                      not_found=[b for b in bad if b[1] != "beta/se differ"], differ=[b for b in bad if b[1] == "beta/se differ"][:10])
        if n_bad or (n_missing and e not in ("CAD", "SBP", "LDL")):
            # rsID-bearing sources (CAD, SBP, LDL) may hold an rsID at a different position than the panel; those are
            # explained and excluded in main(). A mismatch in beta/se, or a miss in BMI/T2D (position-defined), is a bug.
            raise RuntimeError(f"own-instrument reproduction failed for {e}: {rep[e]}")
    return rep

def scan_by_rsid(name, rsids):
    """Stream a rsID-bearing source and return rsid -> (chr, pos, ea, oa) as the FILE has it."""
    cfg = L.SRC[name]
    got = {}
    with L.open_text(cfg["path"]) as f:
        hdr = f.readline().rstrip("\r\n").split("\t")
        ir, ic, ip, ie, io_ = (hdr.index(cfg[k]) for k in ("rsid", "chr", "pos", "ea", "oa"))
        for line in f:
            t = line.rstrip("\r\n").split("\t")
            if t[ir] in rsids:
                got[t[ir]] = (L.norm_chr(t[ic]), t[ip], t[ie].upper(), t[io_].upper())
    return got

def explain_discordant(rep, pool_t):
    """Own instruments of CAD/SBP/LDL that the position+allele join could not find: show that the file's rsID sits at a
    different position (or different alleles) than the panel's record of the same rsID, i.e. two variants share the
    rsID. Such SNPs cannot be placed on the LD panel unambiguously and are removed from every matrix."""
    out = {}
    for e in ("CAD", "SBP", "LDL"):
        nf = [b[0] for b in rep[e]["not_found"] if b[0] in pool_t]
        if not nf:
            continue
        got = scan_by_rsid(e, set(nf))
        for rs in nf:
            if rs not in got:
                raise RuntimeError(f"{e} instrument {rs} not found in its own GWAS by rsID either")
            c, pos, ea, oa = got[rs]
            pr = pool_t[rs]
            same_pos = (c == pr["chr"] and pos == pr["pos19"])
            if same_pos:
                raise RuntimeError(f"{e} instrument {rs}: file position equals panel position but the join failed (bug)")
            out[rs] = dict(source=e, file_pos=f"{c}:{pos}", file_alleles=f"{ea}/{oa}", panel_pos=f"{pr['chr']}:{pr['pos19']}",
                           panel_alleles=f"{pr['a1']}/{pr['a2']}")
    return out

def check_tpmi_vs_shipped(pool_t, raw_tpmi, removed=()):
    """TPMI rows for SNPs already in data/harmonised_crosscohort must match those files exactly."""
    ship = shipped_style_tpmi(pool_t, raw_tpmi)
    rep = {}
    for e in EXPOS:
        f = os.path.join(L.BASE, f"data/harmonised_crosscohort/BBJ_{e}__TPMI_HF.outcome.tsv")
        ex = {}
        with io.open(f, encoding="utf-8") as fh:
            h = fh.readline().rstrip("\n").split("\t")
            ix = {c: h.index(c) for c in ("SNP", "effect_allele", "other_allele", "eaf", "beta", "se", "pval")}
            for ln in fh:
                t = ln.rstrip("\n").split("\t")
                ex[t[ix["SNP"]]] = (t[ix["effect_allele"]], t[ix["other_allele"]], t[ix["eaf"]],
                                    float(t[ix["beta"]]), float(t[ix["se"]]), t[ix["pval"]])
        mine = {rs: ship[rs] for rs in ship if pool_t[rs][f"in_{e}"] == "1"}
        only_ex = sorted(set(ex) - set(mine) - set(removed)); only_mine = sorted(set(mine) - set(ex))
        shipped_rows_for_removed = sorted(set(ex) & set(removed))
        n_diff = [rs for rs in set(ex) & set(mine) if ex[rs] != mine[rs]]
        rep[e] = dict(n_existing=len(ex), n_mine=len(mine), n_identical=len(set(ex) & set(mine)) - len(n_diff),
                      only_in_existing=only_ex, only_in_mine=only_mine, shipped_rows_for_removed_discordant=shipped_rows_for_removed, n_differ=len(n_diff), differ=n_diff[:10])
        if only_ex or only_mine or n_diff:
            raise RuntimeError(f"TPMI rows do not match harmonised_crosscohort for {e}: {rep[e]}")
    return rep

def existing_lookup_pairs():
    """(snp, target exposure) pairs that the existing per-SNP files already carry: the target's own clumped
    file, or any harmonised_eas/<X>__<target>.outcome.tsv."""
    have = {e: set() for e in ("BMI", "CAD", "T2D")}
    for e in have:
        for r in L.read_instruments(e):
            have[e].add(r["snp"])
        for f in glob.glob(os.path.join(L.BASE, f"data/harmonised_eas/*__{e}.outcome.tsv")):
            with io.open(f, encoding="utf-8") as fh:
                fh.readline()
                for ln in fh:
                    have[e].add(ln.split("\t", 1)[0])
    return have

# ------------------------------------------------------------------ stage 3: models and clumping
def run_plink(args, tag):
    cmd = [L.PLINK, "--bfile", L.PANEL, "--memory", "2000", "--threads", "1"] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r

def clump(snp_p, r2, kb, tag):
    """PLINK 1.9 joint clump, index SNPs ranked by smallest P. Returns the list of index SNPs."""
    d = os.path.join(L.MV, "clump"); os.makedirs(d, exist_ok=True)
    assoc = os.path.join(d, f"{tag}.assoc.txt")
    L.write_atomic(assoc, "SNP\tP\n" + "".join(f"{s}\t{max(p, 1e-300):.6g}\n" for s, p in snp_p.items()))
    out = os.path.join(d, tag)
    if os.path.exists(out + ".clumped"):
        os.remove(out + ".clumped")
    r = run_plink(["--clump", assoc, "--clump-p1", "1", "--clump-p2", "1", "--clump-r2", str(r2),
                   "--clump-kb", str(kb), "--clump-snp-field", "SNP", "--clump-field", "P", "--out", out], tag)
    if not os.path.exists(out + ".clumped"):
        raise RuntimeError(f"PLINK clump failed for {tag}:\n{r.stdout[-1500:]}\n{r.stderr[-800:]}")
    idx = []
    with io.open(out + ".clumped", encoding="utf-8") as f:
        h = f.readline().split()
        isnp = h.index("SNP")
        for ln in f:
            t = ln.split()
            if len(t) > isnp:
                idx.append(t[isnp])
    if len(idx) == 0:
        raise RuntimeError(f"clump {tag} returned no index SNPs")
    # independent check: maximum pairwise r2 among the retained SNPs within the window must not exceed the threshold
    ext = os.path.join(d, f"{tag}.keep.txt")
    L.write_atomic(ext, "".join(s + "\n" for s in idx))
    if os.path.exists(out + ".ld"):
        os.remove(out + ".ld")
    r = run_plink(["--extract", ext, "--r2", "--ld-window-kb", str(kb), "--ld-window", "99999",
                   "--ld-window-r2", "0", "--out", out], tag)
    pairs = []
    if os.path.exists(out + ".ld"):
        with io.open(out + ".ld", encoding="utf-8") as f:
            h = f.readline().split()
            ia, ib, ir = h.index("SNP_A"), h.index("SNP_B"), h.index("R2")
            for ln in f:
                t = ln.split()
                pairs.append((t[ia], t[ib], float(t[ir])))
    # PLINK 1.9 --clump can leave index pairs slightly above the r2 threshold (seen: 0.00125 at r2<0.001, pairs 2-8 Mb
    # apart). The invariant a clump must deliver is "no retained pair above the threshold", so enforce it with a
    # P-ordered greedy pass over the pairs PLINK itself reports, and record what was removed.
    viol = [(a, b) for a, b, r in pairs if r > r2 + 1e-9]
    n_plink = len(idx)
    dropped = []
    if viol:
        bad_nb = {}
        for a, b in viol:
            bad_nb.setdefault(a, set()).add(b); bad_nb.setdefault(b, set()).add(a)
        kept = set()
        for sn in sorted(idx, key=lambda x: (snp_p[x], x)):
            if bad_nb.get(sn, set()) & kept:
                dropped.append(sn)
            else:
                kept.add(sn)
        idx = [sn for sn in idx if sn in kept]
    kset = set(idx)
    maxr2 = max([r for a, b, r in pairs if a in kset and b in kset] or [0.0])
    if maxr2 > r2 + 1e-9:
        raise RuntimeError(f"clump {tag}: retained pair with r2 {maxr2} > threshold {r2} after repair")
    return idx, dict(n_index_plink=n_plink, n_index=len(idx), n_dropped_by_repair=len(dropped), dropped_by_repair=dropped,
                     n_pairs_in_window=len(pairs), max_r2_retained=maxr2)

def build_model(name, pool_t, H, exposures, rank_exposures, outcome, snp_universe, r2, kb, extra=()):
    """Complete cases on `exposures` + `outcome` among `snp_universe` (non-palindromic), then clump, then matrix."""
    steps = {}
    steps["pool"] = len(snp_universe)
    nonpal = [s for s in snp_universe if pool_t[s]["palindromic"] == "0"]
    steps["after_palindrome_drop"] = len(nonpal)
    cur = nonpal
    for e in exposures:
        cur = [s for s in cur if H[e][s]["status"] == "ok"]
        steps[f"after_{e}_present"] = len(cur)
    cur = [s for s in cur if H[outcome][s]["status"] == "ok"]
    steps[f"after_{outcome}_row"] = len(cur)
    snp_p = {}
    for s in cur:
        ps = [H[e][s]["p"] for e in rank_exposures if H[e][s]["status"] == "ok"]
        ps = [p for p in ps if p == p]
        if not ps:
            raise RuntimeError(f"{name}: {s} has no exposure P to rank by")
        snp_p[s] = min(ps)
    idx, cinfo = clump(snp_p, r2, kb, name)
    steps["clump"] = cinfo
    kept = [s for s in idx if s in snp_p]
    if len(kept) != len(idx):
        raise RuntimeError(f"{name}: clump returned SNPs outside the complete-case set")
    kept.sort(key=lambda s: (int(pool_t[s]["chr"]), int(pool_t[s]["pos19"])))
    steps["final_rows"] = len(kept)
    own = {e: sum(pool_t[s][f"in_{e}"] == "1" for s in kept) for e in EXPOS}
    gws = {e: sum(1 for s in kept if H[e][s]["status"] == "ok" and H[e][s]["p"] < GW) for e in exposures}
    steps["own_instruments"] = own
    steps["genome_wide_sig_in_exposure"] = gws
    # write the matrix
    txt = matrix_text(pool_t, H, kept, exposures, outcome, extra)
    path = os.path.join(L.MV, f"model_{name}.tsv")
    L.write_atomic(path, txt)
    steps["file"] = path
    steps["outcome"] = outcome
    steps["exposures"] = exposures
    steps["clump_rule"] = f"r2<{r2} / {kb} kb"
    return kept, steps

def matrix_text(pool_t, H, kept, exposures, outcome, extra=()):
    """One model matrix. Columns: SNP chr pos_hg19 pos_hg38 ea nea, then per exposure bx sx p eaf (extra exposures
    are written as NA where absent), outcome by sy p_out eaf_out, and own-instrument flags per exposure."""
    allx = list(exposures) + list(extra)
    cols = ["SNP", "chr", "pos_hg19", "pos_hg38", "ea", "nea"]
    for e in allx:
        cols += [f"bx_{e}", f"sx_{e}", f"p_{e}", f"eaf_{e}"]
    cols += ["by", "sy", "p_out", "eaf_out"] + [f"own_{e}" for e in allx]
    txt = "\t".join(cols) + "\n"
    for s in kept:
        r = pool_t[s]
        row = [s, r["chr"], r["pos19"], r["pos38"], r["a1"], r["a2"]]
        for e in allx:
            h = H[e][s]
            row += [repr(h["beta"]), repr(h["se"]), repr(h["p"]), repr(h["eaf"])] if h["status"] == "ok" else ["NA"] * 4
        o = H[outcome][s]
        row += [repr(o["beta"]), repr(o["se"]), repr(o["p"]), repr(o["eaf"])]
        row += [r[f"in_{e}"] for e in allx]
        txt += "\t".join(row) + "\n"
    return txt

# ------------------------------------------------------------------ main
def main():
    counts = {}
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/g0_extract_counts.json"], log=log)
    t00 = time.time()
    inst, n_inst, pool_raw, pool_ok, unresolved = build_pool()
    n_un = liftover(pool_ok)
    write_pool(pool_ok)
    pool_t = load_pool_table()
    pal = [s for s, r in pool_t.items() if r["palindromic"] == "1"]
    counts["stage0"] = dict(n_instruments=n_inst, union_primary3=len(set(s for s in pool_raw if any(e in pool_raw[s] for e in PRIMARY3))),
                            union_all5=len(pool_raw), shared_primary3=sum(sum(e in pool_raw[s] for e in PRIMARY3) > 1 for s in pool_raw),
                            panel_resolved_with_alleles=len(pool_ok), unresolved=unresolved,
                            palindromic_in_resolved=len(pal), unlifted_to_hg38=n_un)
    log(f"[stage0] {json.dumps(counts['stage0'])}")
    if counts["stage0"]["union_primary3"] != 283:
        raise RuntimeError(f"primary union is {counts['stage0']['union_primary3']}, expected 283")
    if unresolved:
        log(f"  WARNING unresolved on the panel by allele: {unresolved}")

    metas = stage_stream()
    counts["stream"] = {k: {kk: v for kk, v in m.items() if kk != "path"} for k, m in metas.items()}
    H = {}
    raws = {}
    for name in ("BMI", "CAD", "T2D", "SBP", "LDL", "TPMI", "ENZAN"):
        raws[name] = L.read_raw(raw_path(name))
        H[name] = harmonise_source(name, pool_t, raws[name])
        st = {}
        for s, h in H[name].items():
            st[h["status"]] = st.get(h["status"], 0) + 1
        st["strand_flipped_ok"] = sum(1 for h in H[name].values() if h["status"] == "ok" and h["strand"])
        st["multi_allele_match"] = sum(1 for h in H[name].values() if h["status"] == "ok" and h["nmatch"] > 1)
        counts.setdefault("status", {})[name] = st
        log(f"[harmonise] {name}: {st}")

    counts["own_instrument_reproduction"] = check_own_instruments(inst, pool_ok, H)
    log("[check] own-instrument rows reproduce the clumped files: " +
        json.dumps({e: (v['n_checked'], v['n_differ']) for e, v in counts['own_instrument_reproduction'].items()}))
    disc = explain_discordant(counts["own_instrument_reproduction"], pool_t)
    counts["rsid_discordant_removed"] = disc
    log(f"[check] rsID shared by two different variants (file vs panel), removed from every matrix: {json.dumps(disc)}")
    for rs in disc:
        del pool_t[rs]
        for nm in H:
            del H[nm][rs]
        for nm in raws:
            raws[nm].pop(rs, None)
    union3 = [s for s in pool_t if any(pool_t[s][f"in_{e}"] == "1" for e in PRIMARY3)]
    union_bbj2 = [s for s in pool_t if any(pool_t[s][f"in_{e}"] == "1" for e in ("BMI", "CAD"))]
    union5 = list(pool_t)
    counts["unions_after_discordant_removal"] = dict(primary3=len(union3), bbj_bmi_cad=len(union_bbj2), pool5=len(union5))
    # wrong-variant / strand screen: allele frequencies of the outcome rows vs the exposure rows, same aligned allele
    conc = {}
    for out in ("TPMI", "ENZAN"):
        for e in ("BMI", "CAD", "T2D"):
            pairs = [(s, abs(H[out][s]["eaf"] - H[e][s]["eaf"])) for s in pool_t
                     if H[out][s]["status"] == "ok" and H[e][s]["status"] == "ok"
                     and H[out][s]["eaf"] == H[out][s]["eaf"] and H[e][s]["eaf"] == H[e][s]["eaf"]]
            conc[f"{out}_vs_{e}"] = dict(n=len(pairs), max_abs_diff=round(max(d for _, d in pairs), 3),
                                         n_gt_0p15=sum(d > 0.15 for _, d in pairs),
                                         snps_gt_0p25=[(s, round(d, 3)) for s, d in pairs if d > 0.25])
    counts["eaf_concordance"] = conc
    log("[check] outcome-vs-exposure EAF concordance: " + json.dumps({k: (v["n"], v["max_abs_diff"], v["n_gt_0p15"]) for k, v in conc.items()}))
    how = {}
    for r in pool_t.values():
        how[r["how38"]] = how.get(r["how38"], 0) + 1
    counts["hg38_liftover"] = how
    counts["tpmi_vs_harmonised_crosscohort"] = check_tpmi_vs_shipped(pool_t, raws["TPMI"], removed=disc)
    log("[check] TPMI rows identical to data/harmonised_crosscohort: " +
        json.dumps({e: (v['n_existing'], v['n_identical']) for e, v in counts['tpmi_vs_harmonised_crosscohort'].items()}))

    # what the existing per-SNP lookups would have missed: exposure associations that the full GWAS provides for
    # a non-palindromic primary-union SNP and that no existing instrument/lookup file carries
    have = existing_lookup_pairs()
    np3 = [s for s in union3 if pool_t[s]["palindromic"] == "0"]
    gap = {}
    for e in PRIMARY3:
        full = {s for s in np3 if H[e][s]["status"] == "ok"}
        ex = {s for s in np3 if s in have[e]}
        gap[e] = dict(full_gwas_found=len(full), existing_files_carry=len(ex),
                      found_only_in_full_gwas=len(full - ex), in_existing_but_not_found_in_full=len(ex - full))
    def complete(s, use_existing):
        for e in PRIMARY3:
            if H[e][s]["status"] != "ok" or (use_existing and s not in have[e]):
                return False
        return H["TPMI"][s]["status"] == "ok"
    counts["existing_lookup_gap"] = dict(
        per_exposure=gap, n_nonpalindromic_union=len(np3),
        pairs_recovered_only_by_full_gwas=sum(g["found_only_in_full_gwas"] for g in gap.values()),
        complete_cases_full_gwas=sum(complete(s, False) for s in np3),
        complete_cases_if_existing_lookups_only=sum(complete(s, True) for s in np3))
    log(f"[gap] {json.dumps(counts['existing_lookup_gap'])}")

    # ---- models
    M = {}
    P_ = pool_t
    gw_t2d = lambda s: H["T2D"][s]["status"] == "ok" and H["T2D"][s]["p"] < GW and P_[s]["in_BMI"] == "1"
    specs = [
        # name, universe, exposures, rank exposures, outcome, r2, kb, extra exposures written to the matrix
        ("primary", union3, PRIMARY3, PRIMARY3, "TPMI", 0.01, 10000, ()),
        ("S1_bmi_cad", union_bbj2, ["BMI", "CAD"], ["BMI", "CAD"], "TPMI", 0.01, 10000, ()),
        ("S2_enzan_primary", union3, PRIMARY3, PRIMARY3, "ENZAN", 0.01, 10000, ()),
        ("S2_enzan_S1", union_bbj2, ["BMI", "CAD"], ["BMI", "CAD"], "ENZAN", 0.01, 10000, ()),
        ("S4_noT2Dsig_bmi", None, PRIMARY3, None, "TPMI", None, None, ()),
        ("S5_pool5", union5, PRIMARY3, EXPOS, "TPMI", 0.01, 10000, ("SBP", "LDL")),
        ("S6_strict_clump", union3, PRIMARY3, PRIMARY3, "TPMI", 0.001, 10000, ()),
    ]
    kept_sets = {}
    for name, uni, exps, rankx, out, r2, kb, extra in specs:
        if name == "S4_noT2Dsig_bmi":
            # S4 = primary minus BMI instruments with AGEN T2D P<5e-8, deleted from the primary clumped set
            kept0 = kept_sets["primary"]
            kept, steps = build_model_from_primary(name, P_, H, exps, out, kept0, [s for s in kept0 if gw_t2d(s)])
        else:
            kept, steps = build_model(name, P_, H, exps, rankx, out, uni, r2, kb, extra)
        kept_sets[name] = kept
        M[name] = steps
        log(f"[model] {name}: rows {steps['final_rows']}; own {steps['own_instruments']}; gws {steps['genome_wide_sig_in_exposure']}")
    # S4 list (rule applied to the full complete-case primary pool as well, for the record)
    full_bmi_t2dsig = sorted(s for s in union3 if P_[s]["in_BMI"] == "1" and H["T2D"][s]["status"] == "ok" and H["T2D"][s]["p"] < GW)
    S4_list = dict(own_BMI_instruments_gw_sig_in_AGEN_T2D=full_bmi_t2dsig,
                   of_which_also_own_T2D=[s for s in full_bmi_t2dsig if P_[s]["in_T2D"] == "1"],
                   of_which_also_own_CAD=[s for s in full_bmi_t2dsig if P_[s]["in_CAD"] == "1"],
                   in_primary_matrix=[s for s in kept_sets["primary"] if gw_t2d(s)],
                   n_own_BMI_instruments_total=sum(P_[s]["in_BMI"] == "1" for s in P_),
                   n_with_T2D_row=sum(1 for s in P_ if P_[s]["in_BMI"] == "1" and H["T2D"][s]["status"] == "ok"))
    counts["S4_rule"] = S4_list
    counts["models"] = M

    # ---- sensitivity bookkeeping a reader will want: waterfall for the primary pool by cause
    wf = {}
    for e in PRIMARY3 + ["TPMI", "ENZAN"]:
        wf[e] = {k: sum(1 for s in union3 if H[e][s]["status"] == k) for k in ("ok", "missing", "allele_mismatch", "palindromic", "qc_fail", "bad_se") if any(H[e][s]["status"] == k for s in union3)}
    counts["status_on_primary_union"] = wf
    counts["runtime_s"] = round(time.time() - t00, 1)
    L.write_atomic(COUNTS, json.dumps(counts, indent=1, default=str))
    log(f"[done] counts -> {COUNTS}  ({counts['runtime_s']}s)")

def build_model_from_primary(name, pool_t, H, exposures, outcome, kept0, exclude):
    ex = set(exclude)
    kept = [s for s in kept0 if s not in ex]
    path = os.path.join(L.MV, f"model_{name}.tsv")
    L.write_atomic(path, matrix_text(pool_t, H, kept, exposures, outcome))
    own = {e: sum(pool_t[s][f"in_{e}"] == "1" for s in kept) for e in EXPOS}
    gws = {e: sum(1 for s in kept if H[e][s]["p"] < GW) for e in exposures}
    steps = dict(pool="primary clumped set", final_rows=len(kept), n_excluded=len(ex), excluded=sorted(ex),
                 own_instruments=own, genome_wide_sig_in_exposure=gws, file=path, outcome=outcome,
                 exposures=exposures, clump_rule="primary clump, then rows deleted")
    return kept, steps

if __name__ == "__main__":
    main()
