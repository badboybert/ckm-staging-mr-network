# -*- coding: utf-8 -*-
"""82a independent re-check of the model matrices, on a DIFFERENT tool stack from the extractor: the raw GWAS rows
are re-fetched with zcat/cat + awk (no Python parsing, no shared library code), the panel alleles/positions with awk
on the .bim, and compared with the matrix cells. Also asserts matrix invariants and that the check can fail
(a deliberately corrupted copy of one row must be caught).

Run after 82a:  python 82a_verify_matrices.py        (about 3-4 min; reads each large file once, in parallel)
Output: results/v48/g0_verify_matrices.json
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

import os, sys, io, json, random, subprocess, math, csv
from concurrent.futures import ThreadPoolExecutor

ROOT = CKM_ROOT
BASE = ROOT + "/paper 4/independent_build"
MV = BASE + "/data/mvmr_eas"
RES = BASE + "/results/v48"
BIM = BASE + "/data/g1000_eas_merged.bim"
SRC = {   # name: (path, gz?, chr col, pos col, effect col, other col, beta col, se col, posbuild)
    "BMI": (ROOT + "/paper 4/independent_build/data/raw/BMI_BBJ_Akiyama2017_EAS.txt.gz", True, "CHR", "POS", "ALT", "REF", "BETA", "SE", "pos_hg19"),
    "CAD": (ROOT + "/paper 3.eas/analysis/data/eas_outcomes/BBJ_CAD.txt.gz", True, "CHR", "POS", "Allele2", "Allele1", "BETA", "SE", "pos_hg19"),
    "T2D": (ROOT + "/paper 3.eas/analysis/data/eas_outcomes/AGEN_T2D_full.txt.gz", True, "Chr", "Pos", "EA", "NEA", "Beta", "SE", "pos_hg19"),
    "TPMI": (BASE + "/data/uploads/tpmi/428.saige.txt.gz", True, "CHR", "POS", "Allele2", "Allele1", "BETA", "SE", "pos_hg38"),
    "ENZAN": (ROOT + "/paper 6/analysis/data/outcomes/eas/HF_GCST90668009.gz", False, "chromosome", "base_pair_location", "effect_allele", "other_allele", "beta", "standard_error", "pos_hg19"),
}
MODEL_COL = {"BMI": ("bx_BMI", "sx_BMI"), "CAD": ("bx_CAD", "sx_CAD"), "T2D": ("bx_T2D", "sx_T2D"),
             "TPMI": ("by", "sy"), "ENZAN": ("by", "sy")}
MODELS = {"primary": ["BMI", "CAD", "T2D", "TPMI"], "S2_enzan_primary": ["BMI", "CAD", "T2D", "ENZAN"]}
N_SAMPLE = 30
COMP = {"A": "T", "C": "G", "G": "C", "T": "A"}

def read_tsv(p):
    with io.open(p, encoding="utf-8") as f:
        rd = csv.DictReader(f, delimiter="\t")
        return list(rd)

def awk_fetch(name, keys):
    path, gz, cc, pc, ec, oc, bc, sc, _ = SRC[name]
    kfile = os.path.join(MV, f"verify_keys_{name}.txt")
    with io.open(kfile, "w", encoding="utf-8", newline="\n") as w:
        for c, p in keys:
            w.write(f"{c}\t{p}\n")
    prog = ('BEGIN{FS="\\t"} FNR==NR{want[$1"\\t"$2]=1; next} '
            'FNR==1{for(i=1;i<=NF;i++){h[$i]=i}; cc=h["%s"];pc=h["%s"];ec=h["%s"];oc=h["%s"];bc=h["%s"];sc=h["%s"]; next} '
            '{k=$cc"\\t"$pc; if(k in want){print $cc"\\t"$pc"\\t"toupper($ec)"\\t"toupper($oc)"\\t"$bc"\\t"$sc}}') % (cc, pc, ec, oc, bc, sc)
    reader = f'zcat "{path}"' if gz else f'cat "{path}"'
    cmd = ["bash", "-c", f"{reader} | awk '{prog}' '{kfile}' -"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"awk fetch failed for {name}: {r.stderr[-500:]}")
    out = {}
    for ln in r.stdout.splitlines():
        t = ln.split("\t")
        out.setdefault((t[0], t[1]), []).append((t[2], t[3], float(t[4]), float(t[5])))
    return name, out

def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/g0_verify_matrices.json"], log=None)
    rng = random.Random(20261020)
    rows = {m: read_tsv(os.path.join(MV, f"model_{m}.tsv")) for m in ("primary", "S2_enzan_primary")}
    # ---- invariants on every matrix
    inv = {}
    for fn in sorted(os.listdir(MV)):
        if fn.startswith("model_") and fn.endswith(".tsv"):
            R = read_tsv(os.path.join(MV, fn))
            snps = [r["SNP"] for r in R]
            assert len(snps) == len(set(snps)), fn
            bad_pal = [r["SNP"] for r in R if {r["ea"], r["nea"]} in ({"A", "T"}, {"C", "G"})]
            assert not bad_pal, (fn, bad_pal)
            for r in R:
                for c in r:
                    if c.startswith(("bx_", "sx_")) and r[c] in ("NA", ""):
                        # only the S5 extras may be NA
                        assert c.split("_")[1] in ("SBP", "LDL"), (fn, r["SNP"], c)
                assert float(r["sy"]) > 0
            inv[fn] = dict(rows=len(R), duplicates=0, palindromes=0)
    # panel alleles via awk on the bim
    out = subprocess.run(["bash", "-c", f"awk '{{print $2\"\\t\"$1\"\\t\"$4\"\\t\"$5\"\\t\"$6}}' '{BIM}'"],
                         capture_output=True, text=True).stdout
    bim = {}
    wanted = set(r["SNP"] for m in rows.values() for r in m)
    for ln in out.splitlines():
        t = ln.split("\t")
        if t[0] in wanted:
            bim[t[0]] = t[1:]
    for m, R in rows.items():
        for r in R:
            b = bim[r["SNP"]]
            assert (r["chr"], r["pos_hg19"], r["ea"], r["nea"]) == (b[0], b[1], b[2], b[3]), (m, r["SNP"], b)
    # ---- sample rows, re-fetch raw values with awk
    sample = {m: rng.sample(R, min(N_SAMPLE, len(R))) for m, R in rows.items()}
    need = {}
    for m, srcs in MODELS.items():
        for s in srcs:
            need.setdefault(s, set())
            for r in sample[m]:
                need[s].add((r["chr"] if SRC[s][8] == "pos_hg19" else r["chr"], r[SRC[s][8]]))
    # hg38 chr equals hg19 chr for these autosomal SNPs (checked below if a row is missing)
    with ThreadPoolExecutor(5) as ex:
        fetched = dict(ex.map(lambda kv: awk_fetch(kv[0], sorted(kv[1])), need.items()))
    rep = {"invariants": inv, "compared": {}, "mismatches": []}
    def compare(m, r, s, corrupt=False):
        pos = r[SRC[s][8]]
        cands = fetched[s].get((r["chr"], pos), [])
        bcol, scol = MODEL_COL[s]
        mb, ms = float(r[bcol]), float(r[scol])
        if corrupt:
            mb = -mb
        for ea, oa, b, se in cands:
            if {ea, oa} == {r["ea"], r["nea"]} or {COMP.get(ea, ea), COMP.get(oa, oa)} == {r["ea"], r["nea"]}:
                al = ea if {ea, oa} == {r["ea"], r["nea"]} else COMP.get(ea, ea)
                bb = b if al == r["ea"] else -b
                if math.isclose(bb, mb, rel_tol=1e-6, abs_tol=1e-12) and math.isclose(se, ms, rel_tol=1e-6, abs_tol=1e-12):
                    return True
        return False
    for m, srcs in MODELS.items():
        for s in srcs:
            n_ok = 0
            for r in sample[m]:
                if compare(m, r, s):
                    n_ok += 1
                else:
                    rep["mismatches"].append((m, s, r["SNP"]))
            rep["compared"][f"{m}:{s}"] = f"{n_ok}/{len(sample[m])}"
    # ---- can the check fail? corrupt one row's beta sign and require a mismatch
    r0 = sample["primary"][0]
    caught = not compare("primary", r0, "BMI", corrupt=True)
    rep["corruption_caught"] = caught
    json.dump(rep, open(os.path.join(RES, "g0_verify_matrices.json"), "w"), indent=1)
    print(json.dumps(rep, indent=1))
    if rep["mismatches"] or not caught:
        raise SystemExit("VERIFY FAIL")
    print("VERIFY PASS")

if __name__ == "__main__":
    main()
