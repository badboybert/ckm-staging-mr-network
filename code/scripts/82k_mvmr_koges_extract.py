# -*- coding: utf-8 -*-
"""82k (v4.8 stage A2, task E-plink part 2): build the model matrices for pinned addendum 1
(results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt): KoGES BMI + BBJ CAD + AGEN T2D -> TPMI heart failure.

Spec note: results/v48/koges_mvmr_extract_SPEC.txt (written before this script ran).
Reuses the G0 code by import: 82a_mvmr_eas_extract.py (pool resolution on the 1000G-EAS panel, liftover, harmonisation,
model construction, PLINK clump with --memory 2000 --threads 1, matrix writer) and 82n_null_corr_eas.py (HapMap3 z extraction).
Only the output directory (data/v48_koges), the exposure labels (KBMI/CAD/T2D) and the KoGES source entry are new.
NO model is fitted and no outcome beta is used for selection.

Run:  python 82k_mvmr_koges_extract.py          (streams ~49 M GWAS rows; run in the background; resumable per source)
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

import os, sys, io, json, time, importlib.util, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib_mvmr_eas as L
from lib_mvmr_eas import log


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


A = _load("a82", "82a_mvmr_eas_extract.py")      # imported BEFORE the output directory is switched
N82 = _load("n82", "82n_null_corr_eas.py")       # its BACKBONE path stays on the G0 directory (read-only reuse)
G0_MV = L.MV

# ------------------------------------------------------------------ v4.8 KoGES configuration (module level: spawn workers re-run it)
KMV = os.path.join(L.BASE, "data/v48_koges")
os.makedirs(KMV, exist_ok=True)
L.MV = KMV                                            # every helper joins L.MV at call time
KOGES_PATH = os.path.join(L.BASE, "data/uploads/koges/phenocode-KoGES_BMI.tsv.gz")
L.SRC["KBMI"] = dict(path=KOGES_PATH, build="hg19", chr="chrom", pos="pos", ea="alt", oa="ref", eaf="af", beta="beta",
                     se="sebeta", p="pval", n=None, n_const=72298, rsid="rsids", qc=None, check_cols=None)
L.EXPECTED_ROWS["KBMI"] = 7982452                     # zcat | wc -l minus the header, counted independently of this script
KX = ["KBMI", "CAD", "T2D"]
INSTR_FILE = {"KBMI": "KoGES_BMI", "CAD": "CAD", "T2D": "T2D"}
A.EXPOS = KX
A.PRIMARY3 = KX
A.POOLF = os.path.join(KMV, "pool_snps.tsv")
COUNTS = os.path.join(L.RES, "koges_extract_counts.json")


import subprocess
_orig_run_plink = A.run_plink


def _run_plink_exclusive(args, tag):
    """One PLINK process at a time machine-wide: wait while any other plink.exe is alive (rule of the task)."""
    for _ in range(360):
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq plink.exe", "/NH"], capture_output=True).stdout.decode("ascii", "replace")
        if "plink.exe" not in out:
            break
        time.sleep(10)
    else:
        raise RuntimeError("another plink.exe ran for > 1 h; aborting rather than running two at once")
    return _orig_run_plink(args, tag)


A.run_plink = _run_plink_exclusive


def raw_path(name):
    return os.path.join(KMV, f"raw_{name}.tsv")


def load_pool_table():
    return A.load_pool_table()


def stream_task_k(name):
    """Same logic as 82a.stream_task, on the v4.8 KoGES pool and directory (top-level so spawn can pickle it)."""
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


def build_pool_k():
    inst = {e: L.read_instruments(INSTR_FILE[e]) for e in KX}
    n_inst = {e: len(v) for e, v in inst.items()}
    for e, n in (("KBMI", 30), ("CAD", 52), ("T2D", 166)):
        if n_inst[e] != n:
            raise RuntimeError(f"{e} clumped instruments: {n_inst[e]} != {n} stated in the addendum")
    pool = {}
    for e in KX:
        for r in inst[e]:
            pool.setdefault(r["snp"], {})[e] = r
    recs, _ = L.read_bim(set(pool))
    unresolved, out = [], {}
    for rs, own in pool.items():
        lst = recs.get(rs, [])
        e0 = next(iter(own))
        ok = [x for x in lst if L.alleles_compatible(x[2], x[3], own[e0]["ea"], own[e0]["oa"])]
        if len(ok) != 1:
            unresolved.append((rs, len(lst), len(ok)))
            continue
        c, bp, a1, a2 = ok[0]
        bad = [e for e, r in own.items() if not L.alleles_compatible(a1, a2, r["ea"], r["oa"])]
        if bad:
            unresolved.append((rs, f"{bad} alleles disagree", 0))
            continue
        out[rs] = dict(chr=c, pos19=bp, a1=a1, a2=a2, own=own)
    return inst, n_inst, pool, out, unresolved


def check_own(inst, pool_ok, H):
    """Full-GWAS rows at each exposure's own clumped instruments must equal the clumped files (as 82a)."""
    rep = {}
    for e in KX:
        n_chk = n_pal = 0
        notfound, differ = [], []
        for r in inst[e]:
            rs = r["snp"]
            if rs not in pool_ok:
                continue
            p, h = pool_ok[rs], H[e][rs]
            if h["status"] == "palindromic":
                n_pal += 1
                continue
            if h["status"] != "ok":
                notfound.append((rs, h["status"]))
                continue
            flip = L.harmonise(p["a1"], p["a2"], r["ea"], r["oa"])[0]
            bi = -r["beta"] if flip else r["beta"]
            n_chk += 1
            if not (abs(bi - h["beta"]) <= 1e-6 * abs(bi) + 1e-12 and abs(r["se"] - h["se"]) <= 1e-6 * abs(r["se"]) + 1e-12):
                differ.append((rs, bi, h["beta"], r["se"], h["se"]))
        rep[e] = dict(n_checked=n_chk, n_palindromic_skipped=n_pal, not_found=notfound, differ=differ)
        if differ:
            raise RuntimeError(f"own-instrument reproduction failed for {e}: {differ[:5]}")
    return rep


def known_answer_g0(pool_t, raws, H):
    """b. raw rows identical to the G0 caches for rsIDs in both pools; c. matrix cells identical to G0 model_primary."""
    old_pool = {}
    with io.open(os.path.join(G0_MV, "pool_snps.tsv"), encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        for ln in f:
            r = dict(zip(h, ln.rstrip("\n").split("\t")))
            old_pool[r["rsid"]] = r
    shared = [s for s in pool_t if s in old_pool]
    rep = dict(n_shared_rsids=len(shared))
    for name in ("TPMI", "CAD", "T2D"):
        old = L.read_raw(os.path.join(G0_MV, f"raw_{name}.tsv"))
        n_same = n_diff = n_only_one = 0
        for s in shared:
            if pool_t[s]["pos19"] != old_pool[s]["pos19"] or pool_t[s]["pos38"] != old_pool[s]["pos38"]:
                raise RuntimeError(f"pool coordinates for {s} differ between G0 and v48_koges")
            a, b = old.get(s, []), raws[name].get(s, [])
            if bool(a) != bool(b):
                n_only_one += 1
            elif a == b:
                n_same += 1
            else:
                n_diff += 1
        rep[name] = dict(identical=n_same, different=n_diff, present_in_only_one=n_only_one)
        if n_diff or n_only_one:
            raise RuntimeError(f"known-answer failure vs G0 raw_{name}: {rep[name]}")
    return rep


def known_answer_matrix(kept_primary):
    """c. cells shared with the G0 primary matrix."""
    def rd(path):
        d = {}
        with io.open(path, encoding="utf-8") as f:
            h = f.readline().rstrip("\n").split("\t")
            for ln in f:
                r = dict(zip(h, ln.rstrip("\n").split("\t")))
                d[r["SNP"]] = r
        return d
    old = rd(os.path.join(G0_MV, "model_primary.tsv"))
    new = rd(os.path.join(KMV, "model_K_primary.tsv"))
    shared = sorted(set(old) & set(new))
    n_ok = 0
    for s in shared:
        for c in ("bx_CAD", "sx_CAD", "bx_T2D", "sx_T2D", "by", "sy", "ea", "nea"):
            if old[s][c] != new[s][c]:
                raise RuntimeError(f"matrix known-answer failure at {s} {c}: {old[s][c]} vs {new[s][c]}")
        n_ok += 1
    return dict(n_snps_in_both_matrices=n_ok, n_old=len(old), n_new=len(new))


def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/koges_mvmr_extract_SPEC.txt", "results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt"], outputs=["results/v48/koges_extract_counts.json"], log=log)
    t00 = time.time()
    counts = {}
    inst, n_inst, pool_raw, pool_ok, unresolved = build_pool_k()
    n_un = A.liftover(pool_ok)
    A.write_pool(pool_ok)
    pool_t = A.load_pool_table()
    counts["stage0"] = dict(n_instruments=n_inst, union_all=len(pool_raw), panel_resolved=len(pool_ok), unresolved=unresolved,
                            palindromic_in_resolved=sum(r["palindromic"] == "1" for r in pool_t.values()), unlifted_to_hg38=n_un,
                            shared_by_2_or_more=sum(len(v) > 1 for v in pool_raw.values()))
    log(f"[stage0] {json.dumps(counts['stage0'])}")

    names = ["KBMI", "CAD", "T2D", "TPMI"]
    metas = {}
    t0 = time.time()
    with mp.get_context("spawn").Pool(len(names)) as p:
        for name, meta, how in p.imap_unordered(stream_task_k, names):
            metas[name] = meta
            log(f"[stream] {name}: {how}; rows {meta['nrows']:,}; hits {meta['nhits']}; {meta.get('seconds','?')}s (elapsed {time.time()-t0:.0f}s)")
    if set(metas["TPMI"]["qc_vals"]) - {"PASS", "FAIL"}:
        raise RuntimeError(f"TPMI QC values: {metas['TPMI']['qc_vals']}")
    counts["stream"] = {k: {kk: v for kk, v in m.items() if kk != "path"} for k, m in metas.items()}
    for k, exp in (("KBMI", 7982452), ("CAD", 13436083), ("T2D", 11825584), ("TPMI", 15588353)):
        if metas[k]["nrows"] != exp:
            raise RuntimeError(f"{k}: streamed {metas[k]['nrows']} rows, expected {exp}")

    raws, H = {}, {}
    for name in names:
        raws[name] = L.read_raw(raw_path(name))
        H[name] = A.harmonise_source(name, pool_t, raws[name])
        st = {}
        for h in H[name].values():
            st[h["status"]] = st.get(h["status"], 0) + 1
        st["strand_flipped_ok"] = sum(1 for h in H[name].values() if h["status"] == "ok" and h["strand"])
        st["multi_allele_match"] = sum(1 for h in H[name].values() if h["status"] == "ok" and h["nmatch"] > 1)
        counts.setdefault("status", {})[name] = st
        log(f"[harmonise] {name}: {st}")

    counts["own_instrument_reproduction"] = check_own(inst, pool_ok, H)
    log("[check a] own-instrument rows reproduce the clumped files: " +
        json.dumps({e: (v["n_checked"], len(v["differ"]), len(v["not_found"])) for e, v in counts["own_instrument_reproduction"].items()}))
    counts["known_answer_g0_raw"] = known_answer_g0(pool_t, raws, H)
    log(f"[check b] G0 raw caches reproduced: {json.dumps(counts['known_answer_g0_raw'])}")

    # allele-frequency screen, outcome vs each exposure on the same aligned allele
    conc = {}
    for e in KX:
        pairs = [(s, abs(H["TPMI"][s]["eaf"] - H[e][s]["eaf"])) for s in pool_t
                 if H["TPMI"][s]["status"] == "ok" and H[e][s]["status"] == "ok"
                 and H["TPMI"][s]["eaf"] == H["TPMI"][s]["eaf"] and H[e][s]["eaf"] == H[e][s]["eaf"]]
        conc[f"TPMI_vs_{e}"] = dict(n=len(pairs), max_abs_diff=round(max(d for _, d in pairs), 3), n_gt_0p15=sum(d > 0.15 for _, d in pairs),
                                    snps_gt_0p25=[(s, round(d, 3)) for s, d in pairs if d > 0.25])
    counts["eaf_concordance"] = conc
    log("[check] EAF concordance: " + json.dumps({k: (v["n"], v["max_abs_diff"], v["n_gt_0p15"]) for k, v in conc.items()}))

    # models
    universe_all = list(pool_t)
    universe_kc = [s for s in pool_t if pool_t[s]["in_KBMI"] == "1" or pool_t[s]["in_CAD"] == "1"]
    universe_k = [s for s in pool_t if pool_t[s]["in_KBMI"] == "1"]
    specs = [("K_primary", universe_all, KX), ("K_S2_kbmi_cad", universe_kc, ["KBMI", "CAD"]), ("K_S1_univariable", universe_k, ["KBMI"])]
    M, kept_sets = {}, {}
    for name, uni, exps in specs:
        kept, steps = A.build_model(name, pool_t, H, exps, exps, "TPMI", uni, 0.01, 10000, ())
        kept_sets[name] = kept
        M[name] = steps
        log(f"[model] {name}: rows {steps['final_rows']}; own {steps['own_instruments']}; steps {json.dumps({k: v for k, v in steps.items() if k.startswith('after') or k == 'pool'})}; "
            f"clump {json.dumps({k: v for k, v in steps['clump'].items() if k != 'dropped_by_repair'})}")
    counts["models"] = M
    counts["known_answer_g0_matrix"] = known_answer_matrix(kept_sets["K_primary"])
    log(f"[check c] G0 matrix cells reproduced: {json.dumps(counts['known_answer_g0_matrix'])}")
    own_k = M["K_primary"]["own_instruments"]["KBMI"]
    counts["gate_K_G1"] = dict(final_rows=M["K_primary"]["final_rows"], own_KBMI=own_k, own_CAD=M["K_primary"]["own_instruments"]["CAD"],
                               own_T2D=M["K_primary"]["own_instruments"]["T2D"],
                               passes=bool(M["K_primary"]["final_rows"] >= 50 and own_k >= 15))
    log(f"[gate K-G1] {json.dumps(counts['gate_K_G1'])}")
    # waterfall by cause on the union
    counts["status_on_union"] = {e: {k: sum(1 for s in pool_t if H[e][s]["status"] == k)
                                     for k in ("ok", "missing", "allele_mismatch", "palindromic", "qc_fail", "bad_se")
                                     if any(H[e][s]["status"] == k for s in pool_t)} for e in KX + ["TPMI"]}
    counts["runtime_matrices_s"] = round(time.time() - t00, 1)
    L.write_atomic(COUNTS, json.dumps(counts, indent=1, default=str))
    log(f"[done matrices] counts -> {COUNTS} ({counts['runtime_matrices_s']}s)")

    # HapMap3-backbone z-vector for KoGES BMI (covariance options need it); no correlation is estimated here
    name, meta, how = N82.extract_z("KBMI")
    counts["hm3_z_KBMI"] = {k: v for k, v in meta.items() if k != "path"}
    log(f"[hm3 z] KBMI {how}: found {meta['n_found']}/{meta['n_backbone']}")
    L.write_atomic(COUNTS, json.dumps(counts, indent=1, default=str))
    log("[done] all")


if __name__ == "__main__":
    mp.freeze_support()
    main()
