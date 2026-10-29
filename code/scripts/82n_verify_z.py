# -*- coding: utf-8 -*-
"""82n independent re-check (awk stack): for 40 random pruned HapMap3 backbone SNPs, re-fetch the raw rows of the five
exposure GWAS with zcat+awk, form z = beta/se aligned to the backbone's A1 allele by hand, and compare with the cached
z vectors that 82n used. Also recomputes BMI-CAD and BMI-T2D null correlations from the cached vectors in a second
code path (plain loops, no numpy) and compares with eas_null_corr.tsv. Run after 82n."""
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

import os, io, random, subprocess, math, json
import numpy as np

ROOT = CKM_ROOT
BASE = ROOT + "/paper 4/independent_build"
MV = BASE + "/data/mvmr_eas"; RES = BASE + "/results/v48"
SRC = {"BMI": (BASE + "/data/raw/BMI_BBJ_Akiyama2017_EAS.txt.gz", "CHR", "POS", "ALT", "REF", "BETA", "SE"),
       "CAD": (ROOT + "/paper 3.eas/analysis/data/eas_outcomes/BBJ_CAD.txt.gz", "CHR", "POS", "Allele2", "Allele1", "BETA", "SE"),
       "T2D": (ROOT + "/paper 3.eas/analysis/data/eas_outcomes/AGEN_T2D_full.txt.gz", "Chr", "Pos", "EA", "NEA", "Beta", "SE"),
       "SBP": (BASE + "/data/raw/hum0014.v7.SBP/BBJ.SBP.autosome.txt", "CHR", "POS", "ALT", "REF", "BETA", "SE"),
       "LDL": (BASE + "/data/raw/hum0014.v7.LDL/BBJ.LDL-C.autosome.txt", "CHR", "POS", "ALT", "REF", "BETA", "SE")}
TR = ["BMI", "CAD", "T2D", "SBP", "LDL"]

def awk(name, keys):
    path, cc, pc, ec, oc, bc, sc = SRC[name]
    kf = os.path.join(MV, f"verifyz_keys_{name}.txt")
    open(kf, "w").write("".join(f"{c}\t{p}\n" for c, p in keys))
    prog = ('BEGIN{FS="\\t"} FNR==NR{w[$1"\\t"$2]=1;next} FNR==1{for(i=1;i<=NF;i++)h[$i]=i;cc=h["%s"];pc=h["%s"];ec=h["%s"];oc=h["%s"];bc=h["%s"];sc=h["%s"];next} '
            '{k=$cc"\\t"$pc; if(k in w) print $cc"\\t"$pc"\\t"toupper($ec)"\\t"toupper($oc)"\\t"$bc"\\t"$sc}') % (cc, pc, ec, oc, bc, sc)
    rd = f'zcat "{path}"' if path.endswith(".gz") else f'cat "{path}"'
    r = subprocess.run(["bash", "-c", f"{rd} | awk '{prog}' '{kf}' -"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])
    out = {}
    for ln in r.stdout.splitlines():
        t = ln.split("\t"); out.setdefault((t[0], t[1]), []).append((t[2], t[3], float(t[4]), float(t[5])))
    return out

def main():
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/g0_verify_nullcorr.json"], log=None)
    bb = [ln.rstrip("\n").split("\t") for ln in io.open(MV + "/hm3_backbone.tsv", encoding="utf-8")][1:]
    Z = {t: np.load(f"{MV}/hm3_z_{t}.npy") for t in TR}
    kept = set(open(MV + "/hm3_prune.prune.in").read().split())
    idx = [i for i, r in enumerate(bb) if r[0] in kept and not np.isnan(Z["BMI"][i]) and not np.isnan(Z["CAD"][i])
           and not np.isnan(Z["T2D"][i]) and not np.isnan(Z["SBP"][i]) and not np.isnan(Z["LDL"][i])]
    rng = random.Random(7)
    pick = rng.sample(idx, 40)
    n_ok = 0; n_tot = 0; bad = []
    for t in TR:
        got = awk(t, [(bb[i][1], bb[i][2]) for i in pick])
        for i in pick:
            rs, c, p, a1, a2 = bb[i]
            z = None
            for ea, oa, b, se in got.get((c, p), []):
                if {ea, oa} == {a1, a2}:
                    z = (b if ea == a1 else -b) / se; break
            n_tot += 1
            if z is not None and math.isclose(z, Z[t][i], rel_tol=1e-9, abs_tol=1e-12):
                n_ok += 1
            else:
                bad.append((t, rs, z, float(Z[t][i])))
    print(f"[z-check] {n_ok}/{n_tot} z values reproduced from raw rows via awk")
    # second code path for the correlations (plain python, no numpy, no bootstrap)
    res = {}
    rows = [l.rstrip("\n").split("\t") for l in io.open(RES + "/eas_null_corr.tsv", encoding="utf-8")][1:]
    tab = {(r[0], r[3]): (int(r[4]), float(r[6])) for r in rows}
    keep_i = [i for i, r in enumerate(bb) if r[0] in kept]
    def pc(a, b, setname):
        xs = []; ys = []
        for i in keep_i:
            za, zb = Z[a][i], Z[b][i]
            if za != za or zb != zb:
                continue
            if setname == "all3_null":
                if any(not (abs(Z[t][i]) < 1) for t in ("BMI", "CAD", "T2D")): continue
            elif setname == "pair_null":
                if not (abs(za) < 1 and abs(zb) < 1): continue
            xs.append(za); ys.append(zb)
        n = len(xs); mx = sum(xs) / n; my = sum(ys) / n
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys)); sxx = sum((x - mx) ** 2 for x in xs); syy = sum((y - my) ** 2 for y in ys)
        return n, sxy / math.sqrt(sxx * syy)
    for a, b, sname in (("BMI", "CAD", "all3_null"), ("BMI", "T2D", "all3_null"), ("CAD", "T2D", "all3_null"),
                        ("BMI", "SBP", "pair_null"), ("CAD", "LDL", "pair_null")):
        n, r = pc(a, b, sname)
        n0, r0 = tab[(f"{a}-{b}", sname)]
        ok = bool(n == n0 and abs(r - r0) < 1e-4)
        print(f"[corr-check] {a}-{b} {sname}: n {n} vs {n0}; r {r:.5f} vs {r0:.5f}  {'OK' if ok else 'MISMATCH'}")
        res[f"{a}-{b}:{sname}"] = ok
    json.dump(dict(z_reproduced=f"{n_ok}/{n_tot}", bad=bad, corr_ok=res), open(RES + "/g0_verify_nullcorr.json", "w"), indent=1)
    if bad or not all(res.values()):
        raise SystemExit("VERIFY FAIL")
    print("VERIFY PASS")

if __name__ == "__main__":
    main()
