"""82w LD check: Pearson r2 of allele dosages (numpy, from PLINK --recode A) among retained SNPs within 10 Mb."""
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

import numpy as np, csv, json, pickle
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/ld_check.json"], log=None)
OUT = os.path.join(P4_BASE, "data/mvmr_eas/verify_82w")
RES = os.path.join(P4_BASE, "results/v48/verify_82w")
with open(OUT + "/dos.raw") as f:
    hdr = f.readline().split()
    G = np.array([[float(x) for x in l.split()[6:]] for l in f])
snps = [h.rsplit("_", 1)[0] for h in hdr[6:]]
assert G.shape == (481, len(snps)), G.shape
assert not np.isnan(G).any()
U = {r["rsid"]: r for r in csv.DictReader(open(OUT + "/union.tsv", encoding="utf-8"), delimiter="\t")}
ix = {s: i for i, s in enumerate(snps)}
C = np.corrcoef(G.T) ** 2
cc = pickle.load(open(OUT + "/cc.pkl", "rb"))
pmin = {r["rsid"]: min(r["p_BMI"], r["p_CAD"], r["p_T2D"]) for r in cc["cc"]}
out = {}
for name in ("V_primary", "V_S6", "V_S1"):
    kept = open(OUT + f"/{name}.kept").read().split()
    pairs = []
    for i, a in enumerate(kept):
        for b in kept[i + 1:]:
            if U[a]["chr"] == U[b]["chr"] and abs(int(U[a]["pos19"]) - int(U[b]["pos19"])) <= 10_000_000:
                pairs.append((C[ix[a], ix[b]], a, b))
    pairs.sort(reverse=True)
    thr = 0.001 if name == "V_S6" else 0.01
    over = [(round(r, 5), a, b) for r, a, b in pairs if r >= thr]
    out[name] = dict(n_kept=len(kept), n_pairs_within_10Mb=len(pairs), max_r2=round(pairs[0][0], 5) if pairs else None,
                     pairs_at_or_over_threshold=over)
    print(name, out[name]["n_kept"], "pairs", len(pairs), "max r2", out[name]["max_r2"], "over thr", over)
# S6 repair as described in DEVIATIONS C4: remove the weaker (larger min-P) SNP of each over-threshold pair, in P order
kept = open(OUT + "/V_S6.kept").read().split()
over = sorted(out["V_S6"]["pairs_at_or_over_threshold"], key=lambda t: min(pmin[t[1]], pmin[t[2]]))
removed = set()
for r, a, b in over:
    if a in removed or b in removed:
        continue
    removed.add(a if pmin[a] > pmin[b] else b)
out["S6_repair_removed_by_my_rule"] = sorted(removed)
print("S6 repair removes", sorted(removed))
json.dump(out, open(RES + "/ld_check.json", "w"), indent=1)
