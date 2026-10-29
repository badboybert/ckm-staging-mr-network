# -*- coding: utf-8 -*-
"""82a known-answer check (v4.8 gate G0), Python half. Run AFTER 82a (the model matrices are already written, so
nothing here can influence instrument selection).

Phase 1 (no R output yet): write the BMI-instrument TPMI rows extracted by 82a in the shipped harmonised_crosscohort
format; compute the univariable BMI -> TPMI HF IVW from the panel-aligned, palindrome-dropped rows (informational:
it is expected to differ from the shipped 59-SNP estimate because the shipped route keeps frequency-resolved
palindromes).
Then run:  Rscript 82a_known_answer.R   (shipped code path on the 82a rows; must equal the shipped CSV line)
Phase 2 (R output present): re-compute the IVW in numpy on the rows TwoSampleMR kept and require equality with
mr_ivw (two implementations, same SNPs).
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

import os, sys, io, json, importlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_mvmr_eas as L
A = importlib.import_module("82a_mvmr_eas_extract")

KA = os.path.join(L.MV, "known_answer"); os.makedirs(KA, exist_ok=True)

def ivw(bx, by, sy):
    bx = np.asarray(bx); by = np.asarray(by); sy = np.asarray(sy)
    w = 1 / sy ** 2
    sxx = (w * bx * bx).sum()
    b = (w * bx * by).sum() / sxx
    Q = (w * (by - b * bx) ** 2).sum()
    n = len(bx)
    se = np.sqrt(1 / sxx) * np.sqrt(max(1.0, Q / (n - 1)))
    return float(b), float(se), float(Q), n

def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/g0_known_answer.json"], log=L.log)
    pool_t = A.load_pool_table()
    raws = {n: L.read_raw(A.raw_path(n)) for n in ("TPMI", "BMI")}
    H = {n: A.harmonise_source(n, pool_t, raws[n]) for n in ("TPMI", "BMI")}
    bmi_inst = L.read_instruments("BMI")
    ship = A.shipped_style_tpmi(pool_t, raws["TPMI"])
    out = os.path.join(KA, "BBJ_BMI__TPMI_HF.mine.tsv")
    n = 0
    with io.open(out, "w", encoding="utf-8", newline="\n") as w:
        w.write("SNP\teffect_allele\tother_allele\teaf\tbeta\tse\tpval\tN\tPhenotype\n")
        for r in bmi_inst:
            if r["snp"] in ship:
                ea, oa, eaf, b, se, pv = ship[r["snp"]]
                w.write(f"{r['snp']}\t{ea}\t{oa}\t{eaf}\t{b}\t{se}\t{pv}\t\tTPMI_HF\n"); n += 1
    print(f"[ka] wrote {n} BMI-instrument TPMI rows (of {len(bmi_inst)}) -> {out}")
    if n == 0:
        raise RuntimeError("no BMI instrument rows")
    # panel-aligned, palindromes dropped (the 82a matrix rule)
    rows = [(H["BMI"][r["snp"]], H["TPMI"][r["snp"]]) for r in bmi_inst
            if r["snp"] in H["BMI"] and H["BMI"][r["snp"]]["status"] == "ok" and H["TPMI"][r["snp"]]["status"] == "ok"]
    b, se, Q, k = ivw([x["beta"] for x, _ in rows], [y["beta"] for _, y in rows], [y["se"] for _, y in rows])
    print(f"[ka] panel-aligned, palindromes dropped: {k} SNPs, IVW b={b:.4f} se={se:.4f} Q={Q:.1f}  "
          f"(informational; the shipped 59-SNP route keeps frequency-resolved palindromes)")
    res = dict(panel_aligned_nopal=dict(nsnp=k, b=b, se=se, Q=Q), n_bmi_tpmi_rows=n)
    rp = os.path.join(KA, "R_harmonised_bmi_tpmi.tsv")
    if os.path.exists(rp):
        d = np.genfromtxt(rp, delimiter="\t", names=True, dtype=None, encoding="utf-8")
        b2, se2, Q2, k2 = ivw(d["bx"], d["by"], d["sy"])
        print(f"[ka] numpy IVW on the {k2} rows TwoSampleMR kept: b={b2:.6f} se={se2:.6f} Q={Q2:.4f}")
        csv = open(os.path.join(L.BASE, "results/network_crosscohort_bbj_tpmi.csv"), encoding="utf-8").read().splitlines()
        h = csv[0].replace('"', "").split(",")
        for ln in csv[1:]:
            t = ln.replace('"', "").split(",")
            if t[0] == "BMI" and t[1] == "HF":
                sb, sse, sn = float(t[h.index("ivw_b")]), float(t[h.index("ivw_se")]), int(t[h.index("nsnp")])
        print(f"[ka] shipped CSV: nsnp={sn} b={sb:.6f} se={sse:.6f}")
        if not (k2 == sn and abs(b2 - sb) < 1e-8 and abs(se2 - sse) < 1e-8):
            raise RuntimeError("KNOWN-ANSWER FAIL: numpy IVW on the TwoSampleMR-kept rows does not equal the shipped estimate")
        print("[ka] KNOWN-ANSWER PASS (numpy == mr_ivw == shipped)")
        res["twosamplemr_rows"] = dict(nsnp=k2, b=b2, se=se2, Q=Q2)
        res["shipped"] = dict(nsnp=sn, b=sb, se=sse)
    json.dump(res, open(os.path.join(L.RES, "g0_known_answer.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
