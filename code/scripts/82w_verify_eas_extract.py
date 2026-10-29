"""82w (v4.8 G0 step 5a) - INDEPENDENT-CHECKER extraction for the East Asian conditional HF model.

Written from scratch by the step-5a independent checker. Shares no code with 82a / lib_mvmr_eas.py. Reads the RAW GWAS files,
the shipped clumped instrument lists (rsIDs only) and the 1000G-EAS panel .bim. Writes only under
data/mvmr_eas/verify_82w/ and results/v48/verify_82w/.

Usage:
  python 82w_verify_eas_extract.py prep            # union, bim lookup, liftover -> union.tsv
  python 82w_verify_eas_extract.py stream SRC      # SRC in BMI CAD T2D TPMI; rows at union positions -> rows_SRC.tsv
  python 82w_verify_eas_extract.py assemble        # allele match, complete cases, clump input
Each unit (prep, each source) is checkpointed: a finished unit writes a .done file with its row count.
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

# 2026-10-21 (v4.8 A1d): docstring wording only (the internal noun for a checking script -> 'independent checker'): the deposit's vocabulary check scans this deposited file. No code changed.
import sys, os, gzip, io, json, time, csv, hashlib

ROOT = CKM_ROOT
BASE = ROOT + "/paper 4/independent_build"
OUT = BASE + "/data/mvmr_eas/verify_82w"
RES = BASE + "/results/v48/verify_82w"
os.makedirs(OUT, exist_ok=True)
os.makedirs(RES, exist_ok=True)

INSTR = {e: BASE + f"/data/instruments/{e}.eas.clumped.tsv" for e in ("BMI", "CAD", "T2D")}
N_INSTR = {"BMI": 66, "CAD": 52, "T2D": 166}
BIM = BASE + "/data/g1000_eas_merged.bim"
CHAIN = ROOT + "/V3/R1_stage1/S1R1_R2_11_extchecks/_ref/hg19ToHg38.over.chain"

# raw sources: path, column names, effect-allele column, expected total data rows (asserted)
SRC = {
    "BMI": dict(path=BASE + "/data/raw/BMI_BBJ_Akiyama2017_EAS.txt.gz", chr="CHR", pos="POS", ea="ALT", oa="REF",
                eaf="Frq", beta="BETA", se="SE", p="P", qc=None, build="hg19"),
    "CAD": dict(path=ROOT + "/paper 3.eas/analysis/data/eas_outcomes/BBJ_CAD.txt.gz", chr="CHR", pos="POS",
                ea="Allele2", oa="Allele1", eaf="AF_Allele2", beta="BETA", se="SE", p="p.value", qc=None, build="hg19",
                rsid="SNPID"),
    "T2D": dict(path=ROOT + "/paper 3.eas/analysis/data/eas_outcomes/AGEN_T2D_full.txt.gz", chr="Chr", pos="Pos",
                ea="EA", oa="NEA", eaf="EAF", beta="Beta", se="SE", p="P", qc=None, build="hg19"),
    "TPMI": dict(path=BASE + "/data/uploads/tpmi/428.saige.txt.gz", chr="CHR", pos="POS", ea="Allele2", oa="Allele1",
                 eaf="AF_Allele2", beta="BETA", se="SE", p="p.value", qc="QC", build="hg38"),
    "ENZAN": dict(path=ROOT + "/paper 6/analysis/data/outcomes/eas/HF_GCST90668009.gz", chr="chromosome",
                  pos="base_pair_location", ea="effect_allele", oa="other_allele", eaf="effect_allele_frequency",
                  beta="beta", se="standard_error", p="p_value", qc=None, build="hg19"),
}

COMP = {"A": "T", "T": "A", "C": "G", "G": "C"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def opentext(path):
    with open(path, "rb") as fh:
        magic = fh.read(2)
    if magic == b"\x1f\x8b":
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", errors="replace", newline="")
    return open(path, "rt", encoding="utf-8", errors="replace", newline="")


def normchr(c):
    c = c.strip()
    if c.lower().startswith("chr"):
        c = c[3:]
    return c


def palindromic(a1, a2):
    return len(a1) == 1 and len(a2) == 1 and COMP.get(a1) == a2


def prep():
    done = OUT + "/union.done"
    if os.path.exists(done):
        log("prep already done"); return
    inst = {}
    for e, f in INSTR.items():
        rows = list(csv.DictReader(open(f, encoding="utf-8"), delimiter="\t"))
        if len(rows) != N_INSTR[e]:
            raise SystemExit(f"{e}: {len(rows)} instruments, expected {N_INSTR[e]}")
        inst[e] = {r["SNP"]: r for r in rows}
    union = sorted(set().union(*[set(v) for v in inst.values()]))
    log("union", len(union))
    # bim lookup: every record carrying a union rsID
    hits = {}
    n = 0
    with open(BIM, "rt") as f:
        for line in f:
            n += 1
            t = line.rstrip("\n").split("\t")
            if t[1] in inst["BMI"] or t[1] in inst["CAD"] or t[1] in inst["T2D"]:
                hits.setdefault(t[1], []).append((t[0], int(t[3]), t[4].upper(), t[5].upper()))
    log("bim rows", n)
    if n != 8768561:
        raise SystemExit(f"bim rows {n} != 8768561 (PLINK log count)")
    from pyliftover import LiftOver
    lo = LiftOver(CHAIN)
    out = []
    for s in union:
        h = hits.get(s, [])
        if len(h) != 1:
            rec = dict(rsid=s, chr="NA", pos19="NA", a1="NA", a2="NA", pos38="NA", lift="NA", nbim=len(h))
        else:
            c, p, a1, a2 = h[0]
            L = lo.convert_coordinate("chr" + c, p - 1)
            if L and len(L) == 1 and normchr(L[0][0]) == c:
                p38 = L[0][1] + 1; how = "exact"
            else:
                p38 = "NA"; how = "nolift" if not L else "ambiguous"
            rec = dict(rsid=s, chr=c, pos19=p, a1=a1, a2=a2, pos38=p38, lift=how, nbim=1)
        rec["pal"] = int(rec["a1"] != "NA" and palindromic(rec["a1"], rec["a2"]))
        for e in inst:
            rec["in_" + e] = int(s in inst[e])
        out.append(rec)
    keys = ["rsid", "chr", "pos19", "pos38", "lift", "a1", "a2", "pal", "nbim", "in_BMI", "in_CAD", "in_T2D"]
    with open(OUT + "/union.tsv", "w", encoding="utf-8") as f:
        f.write("\t".join(keys) + "\n")
        for r in out:
            f.write("\t".join(str(r[k]) for k in keys) + "\n")
    open(done, "w").write(str(len(out)))
    log("prep done", len(out), "not on bim", sum(r["nbim"] != 1 for r in out),
        "palindromic", sum(r["pal"] for r in out), "lift != exact", sum(r["lift"] != "exact" for r in out))


def read_union():
    rows = list(csv.DictReader(open(OUT + "/union.tsv", encoding="utf-8"), delimiter="\t"))
    if not rows:
        raise SystemExit("union.tsv empty")
    return rows


def stream(src):
    cfg = SRC[src]
    done = OUT + f"/rows_{src}.done"
    if os.path.exists(done):
        log(src, "already done"); return
    U = read_union()
    poskey = "pos38" if cfg["build"] == "hg38" else "pos19"
    want = {}
    for r in U:
        if r[poskey] != "NA":
            want[(r["chr"], r[poskey])] = r["rsid"]
    t0 = time.time()
    n = 0
    found = []
    with opentext(cfg["path"]) as f:
        hdr = f.readline().rstrip("\r\n").split("\t")
        ix = {k: hdr.index(v) for k, v in cfg.items() if k in ("chr", "pos", "ea", "oa", "eaf", "beta", "se", "p", "qc", "rsid") and v}
        ic, ip = ix["chr"], ix["pos"]
        mx = max(ic, ip) + 1
        for line in f:
            n += 1
            t = line.split("\t", mx + 1)
            key = (normchr(t[ic]), t[ip].strip())
            if key in want:
                t = line.rstrip("\r\n").split("\t")
                rec = [want[key], key[0], key[1]] + [t[ix[k]] if k in ix else "NA" for k in ("ea", "oa", "eaf", "beta", "se", "p", "qc", "rsid")]
                found.append(rec)
            if n % 2000000 == 0:
                log(src, "rows", n, "hits", len(found), f"{time.time()-t0:.0f}s")
    hdrout = ["rsid", "chr", "pos", "ea", "oa", "eaf", "beta", "se", "p", "qc", "file_rsid"]
    tmp = OUT + f"/rows_{src}.tsv.tmp"
    with open(tmp, "w", encoding="utf-8") as g:
        g.write("\t".join(hdrout) + "\n")
        for r in found:
            g.write("\t".join(r) + "\n")
    os.replace(tmp, OUT + f"/rows_{src}.tsv")
    json.dump(dict(src=src, path=cfg["path"], nrows=n, nhits=len(found), seconds=round(time.time() - t0, 1)),
              open(OUT + f"/rows_{src}.meta.json", "w"), indent=1)
    open(done, "w").write(str(n))
    log(src, "done rows", n, "hits", len(found))


def align(a1, a2, ea, oa):
    """+1 if (ea,oa) == (a1,a2), -1 if swapped, strand-complement allowed for non-palindromic; 0 if no match."""
    ea, oa = ea.upper(), oa.upper()
    if (ea, oa) == (a1, a2):
        return 1, "same"
    if (ea, oa) == (a2, a1):
        return -1, "swap"
    if not palindromic(a1, a2) and len(ea) == 1 and len(oa) == 1:
        ce, co = COMP.get(ea, "?"), COMP.get(oa, "?")
        if (ce, co) == (a1, a2):
            return 1, "comp"
        if (ce, co) == (a2, a1):
            return -1, "compswap"
    return 0, "nomatch"


def assemble():
    U = read_union()
    srcs = ["BMI", "CAD", "T2D", "TPMI"] + (["ENZAN"] if os.path.exists(OUT + "/rows_ENZAN.done") else [])
    rows = {}
    for s in srcs:
        if not os.path.exists(OUT + f"/rows_{s}.done"):
            raise SystemExit(f"{s} stream not done")
        rr = list(csv.DictReader(open(OUT + f"/rows_{s}.tsv", encoding="utf-8"), delimiter="\t"))
        rows[s] = {}
        for r in rr:
            rows[s].setdefault(r["rsid"], []).append(r)
    recs = []
    stat = {s: {} for s in srcs}
    for u in U:
        rec = dict(u)
        for s in srcs:
            st = "absent"
            cand = rows[s].get(u["rsid"], [])
            m = []
            for r in cand:
                if u["a1"] == "NA":
                    continue
                sg, how = align(u["a1"], u["a2"], r["ea"], r["oa"])
                if sg != 0:
                    m.append((sg, how, r))
            if s == "TPMI":
                mp = [x for x in m if x[2]["qc"] == "PASS"]
                if not m:
                    st = "absent"
                elif not mp:
                    st = "qcfail"
                else:
                    m = mp
                    st = "present"
            elif m:
                st = "present"
            if len(m) > 1 and st == "present":
                st = "multi"
            if st == "present":
                sg, how, r = m[0]
                eaf = float(r["eaf"]) if r["eaf"] not in ("NA", "") else float("nan")
                rec["b_" + s] = sg * float(r["beta"])
                rec["s_" + s] = float(r["se"])
                rec["p_" + s] = float(r["p"])
                rec["f_" + s] = eaf if sg == 1 else 1 - eaf
                rec["how_" + s] = how
                if s == "CAD" and r["file_rsid"] not in (u["rsid"], "NA", "."):
                    rec["cad_rsid_mismatch"] = r["file_rsid"]
            rec["st_" + s] = st
            stat[s][st] = stat[s].get(st, 0) + 1
        recs.append(rec)
    json.dump(dict(union=len(U), status=stat), open(RES + "/extract_status.json", "w"), indent=1)
    import pickle
    pickle.dump(recs, open(OUT + "/assembled.pkl", "wb"))
    log("assembled", len(recs), json.dumps(stat))


if __name__ == "__main__":
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/extract_status.json"], log=None)
    cmd = sys.argv[1]
    if cmd == "prep":
        prep()
    elif cmd == "stream":
        stream(sys.argv[2])
    elif cmd == "assemble":
        assemble()
    else:
        raise SystemExit("unknown command")
