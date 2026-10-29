# -*- coding: utf-8 -*-
"""Shared helpers for the v4.8 East Asian MVMR extraction (scripts 82n, 82a).

New file (v4.8 gate G0). Reads the shipped EAS_FORMATS only for paths and constants; edits nothing shipped.
Design rules (per the pinned prespecification mvmr_eas_hf_PRESPEC.txt):
  * every raw GWAS is streamed end to end and the row count is recorded (a short read raises);
  * association rows are matched by (chr, position) in the file's own build and then by ALLELES against the
    1000G-EAS panel record, so a position hit at a different variant never passes;
  * harmonisation target = the panel's A1 allele; strand-complement is accepted only for single-base,
    non-palindromic SNVs; palindromic SNVs are never aligned.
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

import gzip, io, os, sys, json, hashlib, time

ROOT = CKM_ROOT
BASE = os.path.join(ROOT, "paper 4/independent_build")
SCRIPTS = os.path.join(BASE, "scripts")
sys.path.insert(0, SCRIPTS)
from lib_formats_eas import EAS_FORMATS  # shipped; read-only use (paths, n_const)

INSTR = os.path.join(BASE, "data/instruments")
PANEL = os.path.join(BASE, "data/g1000_eas_merged")          # hg19, n=481
BIM = PANEL + ".bim"
PLINK = os.path.join(ROOT, "lhcmr_eas_refs/tools/plink.exe")
MV = os.path.join(BASE, "data/mvmr_eas")
RES = os.path.join(BASE, "results/v48")
HM3 = os.path.join(ROOT, "lhcmr_eas_refs/w_hm3.snplist")
for d in (MV, RES):
    os.makedirs(d, exist_ok=True)

TPMI_PATH = os.path.join(BASE, "data/uploads/tpmi/428.saige.txt.gz")
ENZAN_PATH = os.path.join(ROOT, "paper 6/analysis/data/outcomes/eas/HF_GCST90668009.gz")

# Row counts established by an independent full-stream audit (verify_salvage_feasibility.md section 1).
# They are used here as a known-answer check on OUR streaming (a short read raises). SBP/LDL are not in that
# audit; their counts are recorded, not asserted.
EXPECTED_ROWS = {"BMI": 5961600, "CAD": 13436083, "T2D": 11825584, "TPMI": 15588353, "ENZAN": 7968587}

def P(rel):
    return os.path.join(ROOT, rel)

# source -> file, build, columns (explicit; chr/pos columns exist in every file even when EAS_FORMATS uses rsID mode)
SRC = {
    "BMI": dict(path=P(EAS_FORMATS["BMI"]["path"]), build="hg19", chr="CHR", pos="POS", ea="ALT", oa="REF",
                eaf="Frq", beta="BETA", se="SE", p="P", n=None, n_const=EAS_FORMATS["BMI"]["n_const"], rsid=None,
                qc=None, check_cols=EAS_FORMATS["BMI"]["cols"]),
    "CAD": dict(path=P(EAS_FORMATS["CAD"]["path"]), build="hg19", chr="CHR", pos="POS", ea="Allele2", oa="Allele1",
                eaf="AF_Allele2", beta="BETA", se="SE", p="p.value", n="N", n_const=None, rsid="SNPID",
                qc=None, check_cols=EAS_FORMATS["CAD"]["cols"]),
    "T2D": dict(path=P(EAS_FORMATS["T2D"]["path"]), build="hg19", chr="Chr", pos="Pos", ea="EA", oa="NEA",
                eaf="EAF", beta="Beta", se="SE", p="P", n="Neff", n_const=None, rsid=None,
                qc=None, check_cols=EAS_FORMATS["T2D"]["cols"]),
    "SBP": dict(path=P(EAS_FORMATS["SBP"]["path"]), build="hg19", chr="CHR", pos="POS", ea="ALT", oa="REF",
                eaf="Frq", beta="BETA", se="SE", p="P", n="N", n_const=None, rsid="SNP",
                qc=None, check_cols=EAS_FORMATS["SBP"]["cols"]),
    "LDL": dict(path=P(EAS_FORMATS["LDL"]["path"]), build="hg19", chr="CHR", pos="POS", ea="ALT", oa="REF",
                eaf="Frq", beta="BETA", se="SE", p="P", n="N", n_const=None, rsid="SNP",
                qc=None, check_cols=EAS_FORMATS["LDL"]["cols"]),
    # outcome: effect allele = Allele2 (SAIGE); QC column PASS/FAIL; hg38
    "TPMI": dict(path=TPMI_PATH, build="hg38", chr="CHR", pos="POS", ea="Allele2", oa="Allele1",
                 eaf="AF_Allele2", beta="BETA", se="SE", p="p.value", n="N_case", n_const=None, rsid=None,
                 qc="QC", check_cols=None),
    # supportive outcome: Enzan 2025 BBJ HF, hg19 plain text despite the .gz name
    "ENZAN": dict(path=ENZAN_PATH, build="hg19", chr="chromosome", pos="base_pair_location", ea="effect_allele",
                  oa="other_allele", eaf="effect_allele_frequency", beta="beta", se="standard_error", p="p_value",
                  n="n", n_const=None, rsid=None, qc=None, check_cols=None),
}

def log(m):
    print(m, flush=True)

def norm_chr(c):
    c = c.strip()
    if c.lower().startswith("chr"):
        c = c[3:]
    return {"X": "23", "x": "23"}.get(c, c)

def open_text(path):
    """gzip-or-plain by magic bytes (the Enzan '.gz' is plain text)."""
    with open(path, "rb") as fh:
        magic = fh.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="\n")
    return open(path, "rt", encoding="utf-8", errors="replace", newline="\n")

_COMP = str.maketrans("ACGT", "TGCA")

def is_snv(a):
    return len(a) == 1 and a in "ACGT"

def palindromic(a1, a2):
    return is_snv(a1) and is_snv(a2) and {a1, a2} in ({"A", "T"}, {"C", "G"})

def harmonise(ref_a1, ref_a2, ea, oa):
    """Return (flip, strand_flipped) to put an (ea, oa) record on the panel allele ref_a1, or None.
    flip=True => negate beta, eaf -> 1-eaf. Palindromic panel SNVs return None (never aligned)."""
    ea = ea.upper(); oa = oa.upper()
    if palindromic(ref_a1, ref_a2):
        return None
    if ea == oa:
        return None
    if {ea, oa} == {ref_a1, ref_a2}:
        return (ea != ref_a1, False)
    if is_snv(ea) and is_snv(oa) and is_snv(ref_a1) and is_snv(ref_a2):
        eac = ea.translate(_COMP); oac = oa.translate(_COMP)
        if {eac, oac} == {ref_a1, ref_a2}:
            return (eac != ref_a1, True)
    return None

def alleles_compatible(ref_a1, ref_a2, ea, oa):
    """Allele-set compatibility ignoring the palindromic rule (used only to RESOLVE which panel record a
    clumped instrument refers to, and for the shipped-style TPMI cross-check)."""
    ea = ea.upper(); oa = oa.upper()
    if {ea, oa} == {ref_a1, ref_a2}:
        return True
    if is_snv(ea) and is_snv(oa) and is_snv(ref_a1) and is_snv(ref_a2):
        return {ea.translate(_COMP), oa.translate(_COMP)} == {ref_a1, ref_a2}
    return False

def read_bim(wanted=None):
    """rsid -> list of (chr, pos(str), a1, a2) for wanted rsIDs (or all if wanted is None)."""
    out = {}
    n = 0
    with io.open(BIM, errors="replace") as f:
        for ln in f:
            c, rs, cm, bp, a1, a2 = ln.split()
            n += 1
            if wanted is None or rs in wanted:
                out.setdefault(rs, []).append((norm_chr(c), bp, a1.upper(), a2.upper()))
    return out, n

def stream_hits(name, wanted, log=log, progress=2_000_000):
    """Stream one GWAS end to end. wanted: dict (chr, pos_str) -> list of rsIDs.
    Returns (rows, meta). rows: tuple(rsid, chr, pos, ea, oa, eaf, beta, se, p, n, qc, fileid).
    Every row at a wanted position is kept (all alleles), so allele resolution is done later, not here."""
    cfg = SRC[name]
    t0 = time.time()
    rows = []
    nrows = nbad = 0
    qc_vals = {}
    with open_text(cfg["path"]) as f:
        hdr = f.readline().rstrip("\r\n").split("\t")
        need = [cfg[k] for k in ("chr", "pos", "ea", "oa", "eaf", "beta", "se", "p") if cfg[k]]
        for opt in ("n", "qc", "rsid"):
            if cfg[opt]:
                need.append(cfg[opt])
        miss = [c for c in need if c not in hdr]
        if miss:
            raise RuntimeError(f"[{name}] columns missing from header: {miss}; header={hdr}")
        if cfg.get("check_cols"):
            m2 = [v for v in cfg["check_cols"].values() if v not in hdr]
            if m2:
                raise RuntimeError(f"[{name}] EAS_FORMATS columns absent from header: {m2}")
        ix = {k: hdr.index(cfg[k]) for k in ("chr", "pos", "ea", "oa", "eaf", "beta", "se", "p")}
        ixn = hdr.index(cfg["n"]) if cfg["n"] else None
        ixq = hdr.index(cfg["qc"]) if cfg["qc"] else None
        ixr = hdr.index(cfg["rsid"]) if cfg["rsid"] else None
        nh = len(hdr)
        ic, ip = ix["chr"], ix["pos"]
        for line in f:
            nrows += 1
            if nrows % progress == 0:
                log(f"  [{name}] {nrows:,} rows, {len(rows)} hits, {time.time()-t0:.0f}s")
            t = line.rstrip("\r\n").split("\t")
            if len(t) != nh:
                nbad += 1
                continue
            if ixq is not None:
                qc_vals[t[ixq]] = qc_vals.get(t[ixq], 0) + 1
            key = (norm_chr(t[ic]), t[ip])
            rs_list = wanted.get(key)
            if not rs_list:
                continue
            try:
                beta = float(t[ix["beta"]]); se = float(t[ix["se"]])
            except ValueError:
                continue
            n_ = t[ixn] if ixn is not None else (str(cfg["n_const"]) if cfg["n_const"] else "NA")
            qc_ = t[ixq] if ixq is not None else "NA"
            fid = t[ixr] if ixr is not None else "NA"
            for rs in rs_list:
                rows.append((rs, key[0], key[1], t[ix["ea"]].upper(), t[ix["oa"]].upper(), t[ix["eaf"]],
                             repr(beta), repr(se), t[ix["p"]], n_, qc_, fid))
    meta = dict(source=name, path=cfg["path"], nrows=nrows, nbad=nbad, nhits=len(rows), qc_vals=qc_vals,
                seconds=round(time.time() - t0, 1), size=os.path.getsize(cfg["path"]))
    if nbad:
        raise RuntimeError(f"[{name}] {nbad} malformed rows (field count != header)")
    exp = EXPECTED_ROWS.get(name)
    if exp is not None and nrows != exp:
        raise RuntimeError(f"[{name}] streamed {nrows:,} rows, independent audit says {exp:,}: short or changed read")
    if nrows == 0:
        raise RuntimeError(f"[{name}] empty file")
    return rows, meta

RAW_HDR = ["rsid", "chr", "pos", "ea", "oa", "eaf", "beta", "se", "p", "n", "qc", "fileid"]

def write_atomic(path, text):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as w:
        w.write(text)
    os.replace(tmp, path)

def write_raw(path, rows):
    write_atomic(path, "\t".join(RAW_HDR) + "\n" + "".join("\t".join(r) + "\n" for r in rows))

def read_raw(path):
    out = {}
    with io.open(path, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        assert h == RAW_HDR, (path, h)
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            out.setdefault(t[0], []).append(t)
    return out

def set_hash(keys):
    return hashlib.sha256("\n".join(sorted(keys)).encode()).hexdigest()[:16]

def pick_row(cands, ref_a1, ref_a2, require_pass=False):
    """First candidate (file order) whose alleles can be put on the panel allele. Returns (row, flip, strand, n_match)."""
    hit = None
    nm = 0
    for t in cands:
        if require_pass and t[10] != "PASS":
            continue
        h = harmonise(ref_a1, ref_a2, t[3], t[4])
        if h is None:
            continue
        nm += 1
        if hit is None:
            hit = (t, h[0], h[1])
    if hit is None:
        return None
    return hit + (nm,)

def read_instruments(exp):
    """own clumped instrument file -> list of dict(snp, ea, oa, eaf, beta, se, p, n)."""
    f = os.path.join(INSTR, f"{exp}.eas.clumped.tsv")
    out = []
    with io.open(f, encoding="utf-8") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        ix = {c: hdr.index(c) for c in ("SNP", "effect_allele", "other_allele", "eaf", "beta", "se", "pval")}
        for ln in fh:
            t = ln.rstrip("\n").split("\t")
            out.append(dict(snp=t[ix["SNP"]], ea=t[ix["effect_allele"]].upper(), oa=t[ix["other_allele"]].upper(),
                            eaf=t[ix["eaf"]], beta=float(t[ix["beta"]]), se=float(t[ix["se"]]),
                            p=float(t[ix["pval"]])))
    snps = [r["snp"] for r in out]
    assert len(snps) == len(set(snps)), f"duplicate SNPs in {f}"
    return out
