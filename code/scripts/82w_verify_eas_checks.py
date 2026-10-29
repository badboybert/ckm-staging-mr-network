"""82w checks (v4.8 G0 step 5a independent checker). Independent code. Reads data/mvmr_eas/verify_82w/assembled.pkl (from
82w_verify_eas_extract.py), the panel frequencies, the instrument files, and - only for COMPARISON - step 2's
matrices. Writes complete-case lists and PLINK clump inputs under data/mvmr_eas/verify_82w/, a JSON under
results/v48/verify_82w/.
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
import os, sys, csv, json, pickle, math, random
import numpy as np
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/checks.json"], log=None)

ROOT = CKM_ROOT
BASE = ROOT + "/paper 4/independent_build"
OUT = BASE + "/data/mvmr_eas/verify_82w"
RES = BASE + "/results/v48/verify_82w"
MV = BASE + "/data/mvmr_eas"
recs = pickle.load(open(OUT + "/assembled.pkl", "rb"))
assert len(recs) == 283, len(recs)
R = {r["rsid"]: r for r in recs}
report = {}

# ---- panel frequencies (PLINK --freq: MAF is the frequency of A1) ----
frq = {}
for line in open(OUT + "/panel_freq.frq"):
    t = line.split()
    if t[0] == "CHR":
        continue
    frq[t[1]] = (t[2].upper(), t[3].upper(), float(t[4]))
assert len(frq) == 283, len(frq)
for r in recs:
    a1, a2, f = frq[r["rsid"]]
    assert (a1, a2) == (r["a1"], r["a2"]), (r["rsid"], a1, a2, r["a1"], r["a2"])
    r["f_panel"] = f  # freq of panel A1

# ---- effect-allele convention: aligned EAF (freq of panel A1 per the claimed effect allele) vs panel A1 freq ----
conv = {}
for s in ("BMI", "CAD", "T2D", "TPMI"):
    xs = [(r["f_" + s], r["f_panel"]) for r in recs if r.get("st_" + s) == "present" and r["pal"] == "0"
          and not math.isnan(r["f_" + s])]
    a = np.array(xs)
    c = float(np.corrcoef(a[:, 0], a[:, 1])[0, 1])
    d = float(np.max(np.abs(a[:, 0] - a[:, 1])))
    conv[s] = dict(n=len(xs), corr_aligned_eaf_vs_panel=round(c, 4), max_absdiff=round(d, 3),
                   n_absdiff_gt_0p2=int(np.sum(np.abs(a[:, 0] - a[:, 1]) > 0.2)))
    if c < 0.9:
        raise SystemExit(f"{s}: effect-allele convention suspect, corr {c}")
report["allele_convention"] = conv
print("allele convention", json.dumps(conv))

# ---- identity: own instruments, instrument-file beta vs raw-file beta at the panel position ----
ident = {}
bad = []
for e in ("BMI", "CAD", "T2D"):
    rows = list(csv.DictReader(open(BASE + f"/data/instruments/{e}.eas.clumped.tsv", encoding="utf-8"), delimiter="\t"))
    n_ok = n_bad = n_missing = n_pal = 0
    for ir in rows:
        r = R[ir["SNP"]]
        if r.get("st_" + e) != "present":
            n_missing += 1; bad.append((e, ir["SNP"], "raw row absent at panel position")); continue
        ea, oa = ir["effect_allele"].upper(), ir["other_allele"].upper()
        b = float(ir["beta"])
        if (ea, oa) == (r["a1"], r["a2"]):
            bi = b
        elif (ea, oa) == (r["a2"], r["a1"]):
            bi = -b
        else:
            n_bad += 1; bad.append((e, ir["SNP"], f"allele set differs: instr {ea}/{oa} panel {r['a1']}/{r['a2']}")); continue
        if r["pal"] == "1":
            # palindromic: alignment by allele label only; compare magnitude and record
            n_pal += 1
            if abs(abs(bi) - abs(r["b_" + e])) > 1e-6:
                bad.append((e, ir["SNP"], f"palindromic |beta| differs {bi} vs {r['b_'+e]}"))
            continue
        if abs(bi - r["b_" + e]) <= 1e-6 * max(1, abs(bi)) and abs(float(ir["se"]) - r["s_" + e]) < 1e-6:
            n_ok += 1
        else:
            n_bad += 1; bad.append((e, ir["SNP"], f"beta/se differ instr {bi},{ir['se']} raw {r['b_'+e]},{r['s_'+e]}"))
    ident[e] = dict(n=len(rows), ok_nonpal=n_ok, palindromic=n_pal, bad=n_bad, missing=n_missing)
report["identity_own_instruments"] = ident
report["identity_failures"] = bad
print("identity", json.dumps(ident))
for b in bad:
    print("  IDENTITY", b)

# ---- complete cases among non-palindromic SNPs; identity failures removed ----
idfail = {b[1] for b in bad if "palindromic" not in b[2]}
stages = {}
nonpal = [r for r in recs if r["pal"] == "0"]
stages["union"] = len(recs)
stages["nonpal"] = len(nonpal)
stages["identity_fail_removed"] = sorted(idfail)
np2 = [r for r in nonpal if r["rsid"] not in idfail]
stages["nonpal_minus_identity_fail"] = len(np2)
for s in ("BMI", "CAD", "T2D", "TPMI"):
    stages["status_" + s] = {k: sum(1 for r in np2 if r["st_" + s] == k) for k in ("present", "absent", "qcfail", "multi")}
cc = [r for r in np2 if all(r["st_" + s] == "present" for s in ("BMI", "CAD", "T2D", "TPMI"))]
stages["complete_case_primary"] = len(cc)
s1pool = [r for r in np2 if r["in_BMI"] == "1" or r["in_CAD"] == "1"]
cc1 = [r for r in s1pool if all(r["st_" + s] == "present" for s in ("BMI", "CAD", "TPMI"))]
stages["S1_pool_nonpal"] = len(s1pool)
stages["complete_case_S1"] = len(cc1)
report["stages"] = stages
print("stages", json.dumps(stages))

# ---- clump inputs: P = min over the model's exposures ----
def write_assoc(name, rows, exps):
    with open(OUT + f"/{name}.assoc", "w") as f:
        f.write("SNP\tP\n")
        for r in rows:
            f.write(f"{r['rsid']}\t{min(r['p_'+e] for e in exps):.6g}\n")
    with open(OUT + f"/{name}.snps", "w") as f:
        for r in rows:
            f.write(r["rsid"] + "\n")
write_assoc("cc_primary", cc, ("BMI", "CAD", "T2D"))
write_assoc("cc_S1", cc1, ("BMI", "CAD"))
zero_p = [(r["rsid"], e) for r in cc for e in ("BMI", "CAD", "T2D") if r["p_" + e] <= 0]
report["zero_p"] = zero_p
pickle.dump(dict(cc=cc, cc1=cc1, recs=recs), open(OUT + "/cc.pkl", "wb"))

# ---- comparison with step 2's complete-case set (presence only) and cells ----
def read_tsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"))
prim = read_tsv(MV + "/model_primary.tsv")
assert len(prim) == 167, len(prim)
P2 = {r["SNP"]: r for r in prim}
mine = {r["rsid"] for r in cc}
report["step2_primary_not_in_my_cc"] = sorted(set(P2) - mine)
# cell comparison for every primary-matrix SNP
cells = dict(n=0, bad=[])
for s, r2 in P2.items():
    if s not in R:
        cells["bad"].append((s, "not in my union")); continue
    r = R[s]
    if (r2["ea"], r2["nea"]) != (r["a1"], r["a2"]):
        cells["bad"].append((s, "allele order differs")); continue
    for e, col in (("BMI", "BMI"), ("CAD", "CAD"), ("T2D", "T2D")):
        for k, kk in (("b_", "bx_"), ("s_", "sx_")):
            v2 = float(r2[kk + col]); v = r[k + e]
            cells["n"] += 1
            if abs(v - v2) > 1e-9 * max(1, abs(v)):
                cells["bad"].append((s, kk + col, v, v2))
    for k, kk in (("b_", "by"), ("s_", "sy")):
        v2 = float(r2[kk]); v = r[k + "TPMI"]
        cells["n"] += 1
        if abs(v - v2) > 1e-9 * max(1, abs(v)):
            cells["bad"].append((s, kk, v, v2))
report["primary_cell_compare"] = dict(n_cells=cells["n"], n_bad=len(cells["bad"]), bad=cells["bad"][:30])
print("primary cells compared", cells["n"], "bad", len(cells["bad"]))

# ---- 25 random union SNPs: detailed record ----
rng = random.Random(20261020)
pick = rng.sample(sorted(R), 25)
tab = []
for s in pick:
    r = R[s]
    row = dict(rsid=s, chr=r["chr"], pos19=r["pos19"], pos38=r["pos38"], A1=r["a1"], A2=r["a2"], pal=r["pal"],
               f_panel=r["f_panel"])
    for e in ("BMI", "CAD", "T2D", "TPMI"):
        row["st_" + e] = r["st_" + e]
        if r["st_" + e] == "present":
            row["b_" + e] = r["b_" + e]; row["s_" + e] = r["s_" + e]; row["f_" + e] = r["f_" + e]; row["how_" + e] = r["how_" + e]
    row["in_step2_primary"] = int(s in P2)
    row["in_my_cc"] = int(s in mine)
    tab.append(row)
report["random25"] = tab
json.dump(report, open(RES + "/checks.json", "w"), indent=1, default=str)
print("written")
