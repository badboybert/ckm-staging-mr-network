# -*- coding: utf-8 -*-
"""93_sbp_unadj_extract.py -- SBP-source sensitivity analysis (Paper 4, v4.8), part 1 of 4: extraction.

Spec: results/v48/sbp_unadj_PRESPEC.txt (frozen 2026-11-10). This script implements its "Design" bullets "Join",
"Effect alleles" and the identity part (i) of the screen. It fits nothing.

Sources (spec, "SBP sources"):
  A  Evangelou 2018, data/raw/SBP_Evangelou2018_EUR.txt.gz (BMI-adjusted). Instruments only: its null-SNP z vector is
     the one 17n_null_corr_eur.py cached, and it is reused unchanged by 94.
  B  Xu et al. 2024, BOLT-LMM, data/raw/sbp_unadj/xu2024/bolt_sbp.bgen.stats.gz (BMI-adjusted). Effect allele ALLELE1.
  C  Neale Lab round 2, field 4080 raw, data/raw/sbp_unadj/neale4080/4080_raw...bgz (no BMI adjustment). Effect allele = alt
     of `variant`; EAF = AC / (2 n_complete_samples); low_confidence_variant = true rows are dropped.
Positions: (1) every instrument of data/mvmr/model_CAD_full.tsv, model_Stroke_full.tsv and
data/harmonised/BMI__SBP.strict.outcome.tsv; (2) for B and C, the 17n null-SNP backbone (results/v48/eur_nullcorr/backbone.tsv).
Join: chromosome:position of the 1000G EUR panel bim plus the allele pair; aligned to the panel A1 (bim column 5). A row whose
alleles are not the panel pair is dropped, not flipped (as 13a and 80). Two rows matching one position and pair are both dropped.

Known-answer (raises): the A values extracted here equal the shipped model matrices' bx_SBP / se_SBP (as 13a wrote them, %.6g)
for every model SNP, and the beta / se of BMI__SBP.strict.outcome.tsv for every row.
Checks before use (raise): exact byte size and md5 of B and C against fetch.log. gzip integrity = the stream is read to its end
before anything is written (a truncated stream raises EOFError and nothing is written).

Outputs (results/v48/sbp_unadj_work/): instr_{A,B,C}.tsv, stats_{A,B,C}.json, nullz_{B,C}.npy.
Resumable per source: each source's files are written to .tmp, renamed, and a .done marker is written last. A final file that
exists without its marker stops the run (no existing file is overwritten).
Spec provenance: lib_spec.start() with its own ledger results/v48/logs/spec_provenance_sbp_unadj.jsonl (the shared ledger's
last record is pinned by close-ladder rung P.3g, so these scripts do not append to it).

Run:  python -u 93_sbp_unadj_extract.py        (about 5 minutes; progress in results/v48/sbp_unadj_work/progress.log)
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

import gzip, hashlib, io, json, math, os, sys, time
from array import array
import numpy as np

BASE = P4_BASE
ROOT = CKM_ROOT
sys.path.insert(0, os.path.join(BASE, "scripts"))
os.environ["CKM_SPEC_LEDGER"] = os.path.join(BASE, "results/v48/logs/spec_provenance_sbp_unadj.jsonl")
import lib_spec  # noqa: E402

SPEC = "results/v48/sbp_unadj_PRESPEC.txt"
WORK = os.path.join(BASE, "results/v48/sbp_unadj_work")
BIM = os.path.join(ROOT, "paper 6/analysis/g1000_eur/g1000_eur.bim")
BACKBONE = os.path.join(BASE, "results/v48/eur_nullcorr/backbone.tsv")
MODELS = {"CAD_full": "data/mvmr/model_CAD_full.tsv", "Stroke_full": "data/mvmr/model_Stroke_full.tsv"}
STRICT = "data/harmonised/BMI__SBP.strict.outcome.tsv"
SRC = {
    "A": dict(path="data/raw/SBP_Evangelou2018_EUR.txt.gz", size=None, md5=None, null=False),
    "B": dict(path="data/raw/sbp_unadj/xu2024/bolt_sbp.bgen.stats.gz", size=831925629,
              md5="a75e984fe3772e470c47d387e331d664", null=True),
    "C": dict(path="data/raw/sbp_unadj/neale4080/4080_raw.gwas.imputed_v3.both_sexes.tsv.bgz", size=532940975,
              md5="290f28292ec79072ed3679b47fd0ae73", null=True),
}
N_C = 340159          # manifest n_non_missing for 4080_raw (spec, screen (i))
os.makedirs(WORK, exist_ok=True)
LOGF = os.path.join(WORK, "progress.log")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fail(msg):
    log("STOP: " + msg)
    raise SystemExit("93_sbp_unadj_extract STOP: " + msg)


def palindromic(a1, a2):
    return {a1, a2} in ({"A", "T"}, {"C", "G"})


def read_cols(path, cols):
    with io.open(os.path.join(BASE, path), encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        ix = [h.index(c) for c in cols]
        return [[t[i] for i in ix] for t in (ln.rstrip("\n").split("\t") for ln in f if ln.strip())]


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def out_paths(src):
    p = {"instr": os.path.join(WORK, f"instr_{src}.tsv"), "stats": os.path.join(WORK, f"stats_{src}.json")}
    if SRC[src]["null"]:
        p["null"] = os.path.join(WORK, f"nullz_{src}.npy")
    return p


# ------------------------------------------------------------------ row parsers: (chr, pos) first, the rest on demand
def key_A(t):
    mk = t[0].split(":")
    return int(mk[0]), int(mk[1])


def rec_A(t):           # MarkerName Allele1 Allele2 Freq1 Effect StdErr P ...
    return dict(ea=t[1].upper(), oa=t[2].upper(), eaf=float(t[3]), beta=float(t[4]), se=float(t[5]), p=float(t[6]), extra={})


def key_B(t):
    return int(t[1]), int(t[2])


def rec_B(t):           # SNP CHR BP GENPOS ALLELE1 ALLELE0 A1FREQ INFO CHISQ_LINREG P_LINREG BETA SE ... P_BOLT_LMM
    b, s = float(t[10]), float(t[11])
    return dict(ea=t[4].upper(), oa=t[5].upper(), eaf=float(t[6]), beta=b, se=s,
                p=math.erfc(abs(b / s) / math.sqrt(2)) if s > 0 else float("nan"),
                extra=dict(rsid_B=t[0], info=t[7], p_bolt_lmm=t[15]))


def key_C(t):
    v = t[0].split(":")
    return int(v[0]), int(v[1])


def rec_C(t):           # variant minor_allele minor_AF low_confidence_variant n_complete_samples AC ytx beta se tstat pval
    v = t[0].split(":")
    n = float(t[4]); ac = float(t[5])
    return dict(ea=v[3].upper(), oa=v[2].upper(), eaf=ac / (2.0 * n), beta=float(t[7]), se=float(t[8]), p=float(t[10]),
                low_conf=(t[3] == "true"),
                extra=dict(variant=t[0], minor_allele=t[1], minor_AF=t[2], n_complete=t[4], AC=t[5], ytx=t[6]))


PARSE = {"A": (key_A, rec_A, None), "B": (key_B, rec_B, "\t"), "C": (key_C, rec_C, "\t")}


def extract(src, ins, posidx, nb):
    """Stream one source once. ins: (chr,pos) -> (rs, a1, a2). posidx: (chr,pos) -> backbone index (None for A)."""
    keyf, recf, sep = PARSE[src]
    path = os.path.join(BASE, SRC[src]["path"])
    hits = {}                      # rs -> list of aligned records (allele pair matches the panel)
    st = dict(lines=0, unparsed=0, instr_rows_at_position=0, instr_allele_mismatch=0, instr_low_conf=0, instr_bad_se=0)
    z = None
    if posidx is not None:
        z = np.full(nb, np.nan); zdup = np.zeros(nb, bool); zset = np.zeros(nb, bool)
        st.update(null_rows_at_position=0, null_allele_mismatch=0, null_low_conf=0, null_bad_se=0)
    ytx_ac = array("d") if src == "C" else None
    if src == "C":
        st.update(n_complete_mismatch=0, low_conf_rows=0)
    a1s = a2s = None
    if posidx is not None:
        a1s, a2s = BB_A1, BB_A2
    t0 = time.time()
    with gzip.open(path, "rt", errors="strict") as f:
        hdr = f.readline()
        st["header"] = hdr.rstrip("\n")
        for ln in f:
            st["lines"] += 1
            if st["lines"] % 2_000_000 == 0:
                log(f"  [{src}] {st['lines']:,} lines ({time.time()-t0:.0f}s); instruments matched {len(hits)}")
            t = ln.rstrip("\n").split(sep) if sep else ln.split()
            if src == "C":
                if t[4] != "340159":
                    try:
                        if int(float(t[4])) != N_C:
                            st["n_complete_mismatch"] += 1
                    except ValueError:
                        st["n_complete_mismatch"] += 1
                if t[3] == "true":
                    st["low_conf_rows"] += 1
                try:
                    ac = float(t[5])
                    if ac > 1000:
                        ytx_ac.append(float(t[6]) / ac)
                except (ValueError, IndexError):
                    pass
            try:
                k = keyf(t)
            except (ValueError, IndexError):
                st["unparsed"] += 1
                continue
            iv = ins.get(k)
            j = posidx.get(k) if posidx is not None else None
            if iv is None and j is None:
                continue
            try:
                r = recf(t)
            except (ValueError, IndexError):
                st["unparsed"] += 1
                continue
            if iv is not None:
                rs, a1, a2 = iv
                st["instr_rows_at_position"] += 1
                if r.get("low_conf"):
                    st["instr_low_conf"] += 1
                elif not (r["se"] > 0):
                    st["instr_bad_se"] += 1
                elif r["ea"] == a1 and r["oa"] == a2:
                    hits.setdefault(rs, []).append((1.0, r))
                elif r["ea"] == a2 and r["oa"] == a1:
                    hits.setdefault(rs, []).append((-1.0, r))
                else:
                    st["instr_allele_mismatch"] += 1
            if j is not None:
                st["null_rows_at_position"] += 1
                if r.get("low_conf"):
                    st["null_low_conf"] += 1
                    continue
                if not (r["se"] > 0):
                    st["null_bad_se"] += 1
                    continue
                if r["ea"] == a1s[j] and r["oa"] == a2s[j]:
                    s = 1.0
                elif r["ea"] == a2s[j] and r["oa"] == a1s[j]:
                    s = -1.0
                else:
                    st["null_allele_mismatch"] += 1
                    continue
                if zset[j]:
                    zdup[j] = True
                zset[j] = True
                z[j] = s * r["beta"] / r["se"]
    st["secs"] = round(time.time() - t0)
    st["stream_completed"] = True            # gzip integrity: EOFError / BadGzipFile would have been raised above
    if z is not None:
        z[zdup] = np.nan
        st["null_duplicates"] = int(zdup.sum())
        st["null_nonmissing"] = int(np.isfinite(z).sum())
        st["null_backbone"] = nb
    if ytx_ac is not None:
        v = np.frombuffer(ytx_ac, dtype=np.float64)
        st["n_ac_gt_1000"] = int(v.size)
        st["ytx_over_AC_median"] = float(np.median(v)) if v.size else float("nan")
    return hits, z, st


def main():
    log("=== 93_sbp_unadj_extract.py start ===")
    outs = [os.path.relpath(p, BASE).replace("\\", "/") for s in SRC for p in out_paths(s).values()]
    lib_spec.start(__file__, [SPEC], outputs=outs, log=log)

    # ---- instruments and their panel positions
    model_snps = {m: [r[0] for r in read_cols(p, ["SNP"])] for m, p in MODELS.items()}
    strict_rows = read_cols(STRICT, ["SNP", "effect_allele", "other_allele", "beta", "se"])
    strict_snps = [r[0] for r in strict_rows]
    for m, s in model_snps.items():
        if len(s) != len(set(s)):
            fail(f"{m}: duplicated SNP rows")
    if len(strict_snps) != len(set(strict_snps)):
        fail("strict BMI->SBP file: duplicated SNP rows")
    union = set(strict_snps).union(*model_snps.values())
    log(f"[instr] CAD_full {len(model_snps['CAD_full'])}, Stroke_full {len(model_snps['Stroke_full'])}, "
        f"BMI->SBP strict rows {len(strict_snps)}; union {len(union)}")
    seen = {}
    with io.open(BIM, encoding="utf-8", errors="replace") as f:
        for ln in f:
            p = ln.split()
            if len(p) >= 6 and p[1] in union:
                seen.setdefault(p[1], []).append((int(p[0]), int(p[3]), p[4].upper(), p[5].upper()))
    multi = sorted(r for r, v in seen.items() if len(v) > 1)
    missing = sorted(union - set(seen))
    if multi or missing:
        fail(f"panel bim: {len(missing)} instrument(s) unresolved {missing[:5]}, {len(multi)} on more than one line {multi[:5]}")
    pal = sorted(r for r, v in seen.items() if palindromic(v[0][2], v[0][3]))
    if pal:
        fail(f"{len(pal)} palindromic instrument(s) on the panel alleles (the spec asserts none): {pal[:5]}")
    ins = {}
    for r, v in seen.items():
        c, bp, a1, a2 = v[0]
        if (c, bp) in ins:
            fail(f"two instruments share position {c}:{bp}: {ins[(c, bp)][0]} and {r}")
        ins[(c, bp)] = (r, a1, a2)
    log(f"[instr] all {len(union)} instruments resolved on the panel bim, none palindromic, positions unique")
    rs_info = {r: v[0] for r, v in seen.items()}

    # ---- null backbone (17n), reused only for B and C
    global BB_A1, BB_A2
    bb = read_cols(os.path.relpath(BACKBONE, BASE), ["SNP", "CHR", "BP", "A1", "A2"])
    BB_A1 = [r[3] for r in bb]; BB_A2 = [r[4] for r in bb]
    posidx = {(int(r[1]), int(r[2])): i for i, r in enumerate(bb)}
    if len(posidx) != len(bb):
        fail("backbone positions are not unique")
    done_n = open(BACKBONE + ".done").read().strip()
    if str(len(bb)) != done_n:
        fail(f"backbone has {len(bb)} rows but its .done marker says {done_n}")
    log(f"[backbone] {len(bb):,} SNPs (17n)")

    for src in ["A", "B", "C"]:
        P = out_paths(src)
        donef = P["stats"] + ".done"
        if os.path.exists(donef):
            log(f"[{src}] resumed (done)")
            continue
        for p in P.values():
            if os.path.exists(p):
                fail(f"{os.path.basename(p)} exists without a .done marker: a previous run stopped mid-write; inspect it, do not overwrite")
        path = os.path.join(BASE, SRC[src]["path"])
        if SRC[src]["size"] is not None:
            sz = os.path.getsize(path)
            if sz != SRC[src]["size"]:
                fail(f"{src}: size {sz:,} != {SRC[src]['size']:,} (fetch.log)")
            m5 = md5_of(path)
            if m5 != SRC[src]["md5"]:
                fail(f"{src}: md5 {m5} != {SRC[src]['md5']} (fetch.log)")
            log(f"[{src}] size {sz:,} and md5 {m5} match fetch.log")
        log(f"[{src}] streaming {SRC[src]['path']} ...")
        hits, z, st = extract(src, ins, posidx if SRC[src]["null"] else None, len(bb))
        dups = sorted(r for r, v in hits.items() if len(v) > 1)
        st["instr_duplicate_matches_dropped"] = dups
        found = {r: v[0] for r, v in hits.items() if len(v) == 1}
        st["instr_found"] = len(found)
        st["instr_not_found"] = sorted(union - set(found))
        log(f"[{src}] {st['lines']:,} lines in {st['secs']}s; instruments found {len(found)}/{len(union)} "
            f"(allele mismatch rows {st['instr_allele_mismatch']}, duplicate matches {len(dups)}, low-confidence "
            f"{st['instr_low_conf']})" + (f"; null z non-missing {st['null_nonmissing']:,}/{len(bb):,}" if z is not None else ""))
        if src == "C":
            log(f"[C] n_complete_samples != {N_C} on {st['n_complete_mismatch']:,} rows; low-confidence rows "
                f"{st['low_conf_rows']:,}; median ytx/AC over {st['n_ac_gt_1000']:,} variants with AC > 1,000: "
                f"{st['ytx_over_AC_median']:.3f}")
        # write instruments (aligned to panel A1)
        rows = []
        for r in sorted(found, key=lambda x: (rs_info[x][0], rs_info[x][1])):
            s, rec = found[r]
            c, bp, a1, a2 = rs_info[r]
            eaf = rec["eaf"] if s > 0 else 1.0 - rec["eaf"]
            rows.append([r, str(c), str(bp), a1, a2, repr(s * rec["beta"]), repr(rec["se"]), repr(s * rec["beta"] / rec["se"]),
                         repr(rec["p"]), repr(eaf), "1" if s > 0 else "-1", json.dumps(rec["extra"], sort_keys=True)])
        tmp = P["instr"] + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as w:
            w.write("SNP\tCHR\tBP\tA1\tA2\tbeta\tse\tz\tp\teaf_A1\tflipped_sign\textra\n")
            for row in rows:
                w.write("\t".join(row) + "\n")
        if z is not None:
            np.save(P["null"] + ".tmp.npy", z)
        tmpj = P["stats"] + ".tmp"
        with io.open(tmpj, "w", encoding="utf-8") as w:
            json.dump(st, w, indent=1)
        os.replace(tmp, P["instr"])
        if z is not None:
            os.replace(P["null"] + ".tmp.npy", P["null"])
        os.replace(tmpj, P["stats"])
        with io.open(donef, "w") as w:
            w.write(time.strftime("%Y-%m-%d %H:%M:%S"))
        log(f"[{src}] wrote {', '.join(os.path.basename(p) for p in P.values())}")

    # ---- known-answer: A as extracted here equals the shipped inputs
    A = {r[0]: r for r in read_cols(os.path.relpath(out_paths("A")["instr"], BASE), ["SNP", "beta", "se", "A1", "A2"])}
    nbad = nchk = 0
    for m, p in MODELS.items():
        for snp, bx, se in read_cols(p, ["SNP", "bx_SBP", "se_SBP"]):
            nchk += 1
            a = A.get(snp)
            if a is None or float(f"{float(a[1]):.6g}") != float(bx) or float(f"{float(a[2]):.6g}") != float(se):
                nbad += 1
                if nbad <= 5:
                    log(f"  [KAT] {m} {snp}: shipped {bx}/{se}, extracted {a[1:3] if a else None}")
    for snp, ea, oa, b, se in strict_rows:
        nchk += 1
        a = A.get(snp)
        if a is None:
            nbad += 1; continue
        s = 1.0 if (ea.upper(), oa.upper()) == (a[3], a[4]) else (-1.0 if (ea.upper(), oa.upper()) == (a[4], a[3]) else 0.0)
        if s == 0.0 or abs(s * float(b) - float(a[1])) > 1e-12 or abs(float(se) - float(a[2])) > 1e-12:
            nbad += 1
            if nbad <= 5:
                log(f"  [KAT] strict {snp}: shipped {ea}/{oa} {b}/{se}, extracted {a}")
    if nbad:
        fail(f"known-answer: {nbad} of {nchk} shipped SBP values not reproduced by the A extraction")
    log(f"[KAT] A extraction reproduces all {nchk} shipped SBP values (model matrices at %.6g; strict file exactly)")
    log("=== 93 done ===")


if __name__ == "__main__":
    main()
