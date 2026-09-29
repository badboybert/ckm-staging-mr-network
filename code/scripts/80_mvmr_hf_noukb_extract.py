# -*- coding: utf-8 -*-
"""Step 80 (R10 section 3): UK-Biobank-free heart-failure OUTCOME for the headline HF_via_CAD MVMR.

Pre-specified in results/mvmr_hf_noukb_PRESPEC.txt, written before this script ran.

Reuses the primary model's harmonised 285-SNP matrix (data/mvmr/model_HF_via_CAD.tsv) and replaces ONLY
the outcome columns (by, sey) with a heart-failure GWAS that contains no UK Biobank participants:
  HERMESnoUKB : HERMES without UK Biobank (METAL), looked up by rsid
  FinnGen     : FinnGen R12 HF (pheweb, hg19), looked up by chromosome:position + allele set
Every outcome row is aligned to the 1000G EUR panel reference allele a1, the allele 13a_mvmr_extract.py
aligned the exposure columns to. A row whose alleles do not match the panel pair is dropped, not flipped.

For a like-for-like comparison it also writes the PRIMARY matrix restricted to exactly the SNPs each
outcome covers.
Out: data/mvmr_noukb/model_HF_via_CAD__<SOURCE>.tsv, model_HF_via_CAD__primary_on_<SOURCE>.tsv,
     results/mvmr_hf_noukb_extract.txt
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

import csv, gzip, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib_formats import ROOT

BASE = os.path.join(ROOT, "paper 4/independent_build")
PRIMARY = os.path.join(BASE, "data/mvmr/model_HF_via_CAD.tsv")
OUT = os.path.join(BASE, "data/mvmr_noukb"); os.makedirs(OUT, exist_ok=True)
UP = os.path.join(BASE, "data/uploads/eur_noukb")
BIM = os.path.join(ROOT, "paper 6/analysis/g1000_eur/g1000_eur.bim")
LOG = []


def log(s=""):
    LOG.append(s); print(s, flush=True)


def load_primary():
    with io.open(PRIMARY, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return rows, list(rows[0].keys())


def panel_alleles(rsids):
    ref = {}
    with io.open(BIM, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.split()
            if len(p) >= 6 and p[1] in rsids:
                ref[p[1]] = (p[0], p[3], p[4].upper(), p[5].upper())
    return ref


def align(ea, oa, beta, a1, a2):
    ea, oa = ea.upper(), oa.upper()
    if {ea, oa} != {a1, a2}:
        return None
    return beta if ea == a1 else -beta


def hermes(ref):
    got = {}
    with gzip.open(os.path.join(UP, "HF_HERMES_noUKB.tsv.gz"), "rt", errors="replace") as f:
        h = f.readline().rstrip("\n").split("\t")
        ix = {k: h.index(k) for k in ("Allele1", "Allele2", "Effect", "StdErr", "final_rsid")}
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) <= ix["final_rsid"]:
                continue
            rs = c[ix["final_rsid"]]
            if rs not in ref:
                continue
            try:
                b, s = float(c[ix["Effect"]]), float(c[ix["StdErr"]])
            except ValueError:
                continue
            if s <= 0:
                continue
            a = align(c[ix["Allele1"]], c[ix["Allele2"]], b, ref[rs][2], ref[rs][3])
            if a is not None:
                got[rs] = (a, s)
    return got


def finngen(ref):
    want = {(c, p): rs for rs, (c, p, a1, a2) in ref.items()}
    got = {}
    with gzip.open(os.path.join(UP, "HF_FinnGenR12_hg19.gz"), "rt", errors="replace") as f:
        h = f.readline().rstrip("\n").split("\t")
        ix = {k: h.index(k) for k in ("#chrom", "pos", "ref", "alt", "beta", "sebeta")}
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) <= ix["sebeta"]:
                continue
            key = (c[ix["#chrom"]], c[ix["pos"]])
            rs = want.get(key)
            if rs is None:
                continue
            try:
                b, s = float(c[ix["beta"]]), float(c[ix["sebeta"]])
            except ValueError:
                continue
            if s <= 0:
                continue
            # multi-allelic sites carry several records at one position: keep ONLY the record whose
            # allele pair is the panel pair (the rsid-keyed extractor kept whichever came last)
            a = align(c[ix["alt"]], c[ix["ref"]], b, ref[rs][2], ref[rs][3])
            if a is not None:
                got[rs] = (a, s)
    return got


def write(path, cols, rows):
    with io.open(path, "w", encoding="utf-8", newline="") as w:
        w.write("\t".join(cols) + "\n")
        for r in rows:
            w.write("\t".join(str(r[c]) for c in cols) + "\n")


def main():
    rows, cols = load_primary()
    rsids = {r["SNP"] for r in rows}
    ref = panel_alleles(rsids)
    log(f"primary HF_via_CAD matrix: {len(rows)} SNPs; panel alleles resolved for {len(ref)}")
    assert len(ref) == len(rows), "every primary instrument must resolve to the panel"
    for tag, fn in (("HERMESnoUKB", hermes), ("FinnGen", finngen)):
        got = fn(ref)
        keep = [r for r in rows if r["SNP"] in got]
        miss = sorted(rsids - set(got))
        new = []
        for r in keep:
            q = dict(r); q["by"], q["sey"] = f"{got[r['SNP']][0]:.6g}", f"{got[r['SNP']][1]:.6g}"
            new.append(q)
        write(os.path.join(OUT, f"model_HF_via_CAD__{tag}.tsv"), cols, new)
        write(os.path.join(OUT, f"model_HF_via_CAD__primary_on_{tag}.tsv"), cols, keep)
        log(f"{tag}: {len(keep)}/{len(rows)} instruments; missing {len(miss)}: {', '.join(miss) or '-'}")
    io.open(os.path.join(BASE, "results/mvmr_hf_noukb_extract.txt"), "w",
            encoding="utf-8").write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
