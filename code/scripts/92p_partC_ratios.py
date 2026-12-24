# -*- coding: utf-8 -*-
"""Part C (mech1221; exploratory, Supplement only): variant-level BMI->HF vs BMI->CAD ratio heterogeneity and ONE
pre-named contrast (metabolic- vs brain-specific nearest genes, top vs bottom tertile of ratio_HF - ratio_CAD).
Design fixed in mech1221_DEVIATIONS.txt J1-J13 before this script existed. Inputs: C_harmonised_{HF,CAD}.csv from
92p_partC_harmonise.R (which asserted the shipped IVW). Run: python -s -B 92p_partC_ratios.py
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

import gzip, hashlib, math, os, sys
import numpy as np, pandas as pd
from scipy import stats

ROOT = CKM_ROOT
BASE = ROOT + "/paper 4/independent_build"
OUT = BASE + "/results/v48/mech1221"
PIN = BASE + "/results/v48/mech1221_PRESPEC.txt"
PIN_SHA = "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
INPUTS = {  # path -> md5 (J7)
    BASE + "/data/instruments/BMI.clumped.tsv": "6f43d70b603d44cb6e716f24bc555bdf",
    BASE + "/data/harmonised/BMI__HF.outcome.tsv": "73fbd8e71fb2bbd4dc00dbfaa9782fac",
    BASE + "/data/harmonised/BMI__CAD.outcome.tsv": "c6efbc113f544f2f3183a98784ad8e87",
    BASE + "/data/raw/BMI_Yengo2018_EUR.txt.gz": "ccca6c58bc45a53aec16619497da3f00",
    ROOT + "/paper 6/analysis/data/annotation/glist-hg19": "d72643c547803fba23c7f70490fbe269",
    ROOT + "/weight-loss.omics/data/transcriptome/raw/gencode.v25.annotation.gtf.gz": "38eb0e7820ba5b347cb74382ab37e7b9",
    ROOT + "/weight-loss.omics/signature-pivot/data/features/raw/gtex_median_tpm.gct": "3d6ec49c6d524437362d70f2b6822367",
}
SHIP_HF, SHIP_CAD = 0.524648, 0.386981
B, SEED, WIN = 10000, 20261222, 500_000
AUTHOR = "Bertrand Chin-Ming Tan"
log = []
def say(s):
    print(s, flush=True); log.append(s)

def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()

# ---- provenance ----
assert hashlib.sha256(open(PIN, "rb").read()).hexdigest() == PIN_SHA, "prespec pin changed"
for p, m in INPUTS.items():
    assert md5(p) == m, f"md5 mismatch {p}"
pin_mtime = os.path.getmtime(PIN)
for o in ("HF", "CAD"):
    assert os.path.getmtime(f"{OUT}/C_harmonised_{o}.csv") > pin_mtime
say("inputs: prespec sha256 and 7 input md5s asserted (J7)")

# ---- analysis set: intersection of mr_keep sets ----
H = {o: pd.read_csv(f"{OUT}/C_harmonised_{o}.csv") for o in ("HF", "CAD")}
kept = {o: set(H[o].loc[H[o].mr_keep, "SNP"]) for o in H}
assert len(kept["HF"]) == 501 and len(kept["CAD"]) == 504
allsnp = set(pd.read_csv(BASE + "/data/instruments/BMI.clumped.tsv", sep="\t").SNP)
assert len(allsnp) == 521
ana = sorted(kept["HF"] & kept["CAD"])
dropped = sorted(allsnp - set(ana))
drop_why = []
for s in dropped:
    w = []
    for o in ("HF", "CAD"):
        r = H[o][H[o].SNP == s]
        w.append(f"{o}:absent" if r.empty else (f"{o}:kept" if bool(r.mr_keep.iloc[0]) else
                 f"{o}:mr_keep=FALSE(pal={bool(r.palindromic.iloc[0])},amb={bool(r.ambiguous.iloc[0])})"))
    drop_why.append((s, ";".join(w)))
say(f"analysis set: HF mr_keep 501, CAD mr_keep 504, intersection n = {len(ana)}; dropped {len(dropped)} of 521")
hf = H["HF"].set_index("SNP").loc[ana]; cad = H["CAD"].set_index("SNP").loc[ana]
assert np.allclose(hf["beta.exposure"].values, cad["beta.exposure"].values, rtol=0, atol=0)
assert (hf["effect_allele.exposure"].values == cad["effect_allele.exposure"].values).all()
bX = hf["beta.exposure"].values
d = pd.DataFrame({"rsid": ana, "bX": bX, "seX": hf["se.exposure"].values,
                  "bHF": hf["beta.outcome"].values, "seHF": hf["se.outcome"].values,
                  "bCAD": cad["beta.outcome"].values, "seCAD": cad["se.outcome"].values})

# ---- positions + MAF from Yengo (hg19) ----
yg = pd.read_csv(BASE + "/data/raw/BMI_Yengo2018_EUR.txt.gz", sep=r"\s+",
                 usecols=["CHR", "POS", "SNP", "Freq_Tested_Allele_in_HRS"])
yg = yg[yg.SNP.isin(allsnp)]
assert yg.SNP.nunique() == 521 and len(yg) == 521, "not all 521 instruments found once in Yengo"
yg = yg.set_index("SNP")
d["chr"] = yg.loc[d.rsid, "CHR"].astype(str).values
d["pos"] = yg.loc[d.rsid, "POS"].astype(int).values
f = yg.loc[d.rsid, "Freq_Tested_Allele_in_HRS"].values
d["maf"] = np.minimum(f, 1 - f)
say("positions: all 521 instruments found once in Yengo (hg19 CHR/POS); MAF from HRS frequency")

# ---- ratios, diff, noise check ----
d["ratio_HF"] = d.bHF / d.bX; d["se_ratio_HF"] = d.seHF / d.bX.abs()
d["ratio_CAD"] = d.bCAD / d.bX; d["se_ratio_CAD"] = d.seCAD / d.bX.abs()
d["diff"] = d.ratio_HF - d.ratio_CAD
d["se_diff"] = np.sqrt(d.seHF**2 + d.seCAD**2) / d.bX.abs()
d["z_diff"] = d["diff"] / d.se_diff
noise_ratio = float(np.mean(d.se_diff**2) / np.var(d["diff"], ddof=1))
w = 1 / d.se_diff**2
wmean = float(np.sum(w * d["diff"]) / np.sum(w))
Q = float(np.sum(w * (d["diff"] - wmean) ** 2)); dfQ = len(d) - 1; PQ = float(stats.chi2.sf(Q, dfQ))
label = "uninformative (sampling error dominates)" if noise_ratio >= 0.5 else "informative (noise ratio < 0.5)"
say(f"noise check (J2): mean(SE_diff^2)/var(diff) = {noise_ratio:.4f}; Cochran Q = {Q:.2f} on {dfQ} df, "
    f"P = {PQ:.3g}; weighted-mean diff = {wmean:.4f}; label: {label}")
def ivw(b, se):
    ww = 1 / se**2; return float(np.sum(ww * bX * b) / np.sum(ww * bX**2))
ivw_hf, ivw_cad = ivw(d.bHF.values, d.seHF.values), ivw(d.bCAD.values, d.seCAD.values)
say(f"intersection-set IVW: HF {ivw_hf:.6f}, CAD {ivw_cad:.6f} (shipped HF {SHIP_HF} n 501, CAD {SHIP_CAD} n 504)")

# ---- protein-coding symbols from GENCODE v25 (symbol -> gene_type set; coordinates never read) ----
types = {}
with gzip.open(INPUTS and ROOT + "/weight-loss.omics/data/transcriptome/raw/gencode.v25.annotation.gtf.gz", "rt") as fh:
    for line in fh:
        if line.startswith("#"): continue
        p = line.split("\t", 8)
        if p[2] != "gene": continue
        a = p[8]
        gn = a.split('gene_name "', 1)[1].split('"', 1)[0]
        gt = a.split('gene_type "', 1)[1].split('"', 1)[0]
        types.setdefault(gn, set()).add(gt)
pc = {g for g, t in types.items() if t == {"protein_coding"}}
amb_v25 = {g for g, t in types.items() if "protein_coding" in t and len(t) > 1}
say(f"GENCODE v25: {len(types)} symbols; {len(pc)} protein-coding-only; {len(amb_v25)} mixed (ambiguous, excluded)")

# ---- glist genes ----
gl = pd.read_csv(ROOT + "/paper 6/analysis/data/annotation/glist-hg19", sep=" ", header=None,
                 names=["chr", "start", "end", "sym"], dtype={"chr": str})
assert len(gl) == 26292
st = np.where(gl.sym.isin(pc), "pc", np.where(gl.sym.isin(amb_v25), "ambiguous",
              np.where(gl.sym.isin(types.keys()), "non_pc", "no_match")))
gl["status"] = st
say("glist rows by v25 status: " + ", ".join(f"{k} {v}" for k, v in gl.status.value_counts().items()))
gl[gl.status.isin(["ambiguous", "no_match"])][["chr", "start", "end", "sym", "status"]].to_csv(
    f"{OUT}/C_glist_excluded.csv", index=False)
glp = gl[gl.status == "pc"].reset_index(drop=True)

# ---- GTEx v8 specificity sets (J1, J9) ----
gct = ROOT + "/weight-loss.omics/signature-pivot/data/features/raw/gtex_median_tpm.gct"
with open(gct) as fh:
    assert fh.readline().strip() == "#1.2"
    assert fh.readline().strip().split("\t") == ["56200", "54"]
gx = pd.read_csv(gct, sep="\t", skiprows=2)
assert gx.shape == (56200, 56)  # Name + Description + 54 tissues
tis = list(gx.columns[2:]); assert len(tis) == 54
brain = [t for t in tis if t.startswith("Brain - ")]; assert len(brain) == 13
grp = {"adipose": ["Adipose - Subcutaneous", "Adipose - Visceral (Omentum)"],
       "heart": ["Heart - Atrial Appendage", "Heart - Left Ventricle"],
       "brain": brain, "liver": ["Liver"], "muscle": ["Muscle - Skeletal"]}
used = {t for v in grp.values() for t in v}; assert used <= set(tis) and len(used) == 19
for t in tis:
    if t not in used: grp[t] = [t]
assert len(grp) == 40
dupsym = gx.Description[gx.Description.duplicated(keep=False)]
n_dup_rows, n_dup_sym = len(dupsym), dupsym.nunique()
gx = gx[~gx.Description.isin(set(dupsym))]
gx = gx[gx.Description.isin(pc)]
gx = gx[gx[tis].max(axis=1) > 0].set_index("Description")
N = len(gx); k = math.ceil(0.10 * N)
L = np.log2(gx[tis] + 1)
G = pd.DataFrame({g: L[cols].mean(axis=1) for g, cols in grp.items()})
spec = G.mul(len(grp) / (len(grp) - 1)) - G.sum(axis=1).values[:, None] / (len(grp) - 1)  # g - mean(others)
assert np.allclose(spec["liver"], G["liver"] - G.drop(columns="liver").mean(axis=1))
sets = {}
for g in ("adipose", "heart", "brain", "liver", "muscle"):
    s = spec[g].reset_index().sort_values([g, "Description"], ascending=[False, True])
    sets[g] = set(s.Description.iloc[:k])
metab = sets["adipose"] | sets["heart"] | sets["liver"] | sets["muscle"]
brainset = sets["brain"]
say(f"GTEx v8: 56200 x 54 asserted; {n_dup_rows} rows / {n_dup_sym} duplicated symbols excluded; universe N = {N} "
    f"protein-coding genes with any TPM > 0; top 10% = {k} per set; metabolic union {len(metab)}, brain {len(brainset)}, "
    f"overlap {len(metab & brainset)}")
pd.DataFrame({"symbol": sorted(metab | brainset)}).assign(
    **{g: lambda x, g=g: x.symbol.isin(sets[g]) for g in sets}).to_csv(f"{OUT}/C_genesets.csv", index=False)

# ---- nearest protein-coding gene within 500 kb; gene density ----
near, dist, dens = [], [], []
for c, pos in zip(d.chr, d.pos):
    g = glp[glp.chr == c]
    dd = np.where((g.start <= pos) & (pos <= g.end), 0, np.minimum((g.start - pos).abs(), (g.end - pos).abs()))
    g = g.assign(dist=dd)
    ov = g[(g.end >= pos - WIN) & (g.start <= pos + WIN)]
    dens.append(ov.sym.nunique())
    g = g[g.dist <= WIN].sort_values(["dist", "start", "sym"])
    near.append(g.sym.iloc[0] if len(g) else ""); dist.append(int(g.dist.iloc[0]) if len(g) else -1)
d["nearest_gene"], d["gene_dist"], d["gene_density"] = near, dist, dens
d["in_metab"] = d.nearest_gene.isin(metab); d["in_brain"] = d.nearest_gene.isin(brainset)
d["score"] = d.in_metab.astype(int) - d.in_brain.astype(int)  # both -> 0; no gene -> 0
nogene = d.rsid[d.nearest_gene == ""].tolist()
say(f"nearest gene: {len(d) - len(nogene)} of {len(d)} variants have a protein-coding gene within 500 kb; "
    f"no gene: {', '.join(nogene) if nogene else 'none'}; {d.nearest_gene[d.nearest_gene != ''].nunique()} distinct genes")

# ---- strata (J12) ----
def split_labels(order_cols, n):
    o = d.sort_values(order_cols).index.values
    lab = np.empty(len(d), int)
    for i, part in enumerate(np.array_split(o, n)): lab[part] = i
    return lab
d["maf_q"] = split_labels(["maf", "rsid"], 5)
d["dens_t"] = split_labels(["gene_density", "rsid"], 3)
stratum = np.empty(len(d), int); sid = 0; merges = []
for t in range(3):
    runs, cur = [], []
    for q in range(5):
        cur += [q]
        if ((d.dens_t == t) & d.maf_q.isin(cur)).sum() >= 6: runs.append(cur); cur = []
    if cur: runs[-1] += cur
    for r in runs:
        if len(r) > 1: merges.append(f"density tertile {t}: MAF bins {r} merged")
        stratum[((d.dens_t == t) & d.maf_q.isin(r)).values] = sid; sid += 1
d["stratum"] = stratum
ssz = np.bincount(stratum)
say(f"strata: {sid} (sizes {ssz.min()}-{ssz.max()}); merges: {'; '.join(merges) if merges else 'none'}")

# ---- tertiles, statistic, permutation null ----
score = d.score.values
strata_idx = [np.where(stratum == s)[0] for s in range(sid)]
def S_of(lab):
    return score[lab == 2].mean() - score[lab == 0].mean()
def run(key, name):
    o = d.sort_values([key, "rsid"]).index.values
    parts = np.array_split(o, 3)
    lab = np.empty(len(d), int)
    for i, p in enumerate(parts): lab[p] = i
    sizes = [len(p) for p in parts]
    S_obs = S_of(lab)
    rng = np.random.default_rng(SEED)
    Sp = np.empty(B)
    for b in range(B):
        lp = lab.copy()
        for ix in strata_idx: lp[ix] = lab[ix][rng.permutation(len(ix))]
        Sp[b] = S_of(lp)
    p1 = (1 + np.sum(Sp >= S_obs - 1e-12)) / (B + 1)
    p2 = (1 + np.sum(np.abs(Sp) >= abs(S_obs) - 1e-12)) / (B + 1)
    rows = []
    for t in range(3):
        m = lab == t; sub = d[m]
        rows.append(dict(ranking=name, tertile=["bottom", "middle", "top"][t], N=int(m.sum()),
                         metab_only=int((sub.in_metab & ~sub.in_brain).sum()),
                         brain_only=int((sub.in_brain & ~sub.in_metab).sum()),
                         both=int((sub.in_metab & sub.in_brain).sum()),
                         neither=int((~sub.in_metab & ~sub.in_brain & (sub.nearest_gene != "")).sum()),
                         no_gene=int((sub.nearest_gene == "").sum()),
                         distinct_genes=int(sub.nearest_gene[sub.nearest_gene != ""].nunique()),
                         D=float(score[m].mean()), key_min=float(sub[key].min()), key_max=float(sub[key].max())))
    say(f"[{name}] tertile sizes bottom/middle/top {sizes} (remainder to the lower tertiles by np.array_split); "
        f"D = {[round(r['D'], 4) for r in rows]}; S = {S_obs:.4f}; P one-sided = {p1:.4f}; P two-sided "
        f"(descriptive) = {p2:.4f}; null mean {Sp.mean():.4f}, sd {Sp.std(ddof=1):.4f}")
    return lab, rows, dict(ranking=name, S=S_obs, P_one_sided=p1, P_two_sided_descriptive=p2,
                           null_mean=Sp.mean(), null_sd=Sp.std(ddof=1), B=B, seed=SEED)
lab1, rows1, res1 = run("diff", "primary_diff")
lab2, rows2, res2 = run("z_diff", "sensitivity_diff_over_se")
d["tertile_primary"] = lab1; d["tertile_sensitivity"] = lab2

# ---- outputs ----
d.to_csv(f"{OUT}/C_variants.csv", index=False)
pd.DataFrame(rows1 + rows2).to_csv(f"{OUT}/C_tertiles.csv", index=False)
summ = pd.DataFrame([res1, res2]).assign(n=len(d), noise_ratio=noise_ratio, Q=Q, Q_df=dfQ, Q_P=PQ, label=label,
                                          ivw_HF_intersection=ivw_hf, ivw_CAD_intersection=ivw_cad)
summ.to_csv(f"{OUT}/C_results.csv", index=False)
pd.DataFrame(drop_why, columns=["rsid", "reason"]).to_csv(f"{OUT}/C_dropped_snps.csv", index=False)
fig = d[["rsid", "ratio_CAD", "ratio_HF", "se_ratio_CAD", "se_ratio_HF", "se_diff"]].assign(
    weight=1 / d.se_diff**2)
fig.to_csv(f"{OUT}/C_figure_data.csv", index=False)

# ---- figure ----
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "Arial", "font.size": 9, "pdf.fonttype": 42, "axes.unicode_minus": False})
mm = 1 / 25.4
fg, ax = plt.subplots(figsize=(170 * mm, 120 * mm))
wt = fig.weight.values; sz = 3 + 60 * wt / wt.max()
ax.scatter(fig.ratio_CAD, fig.ratio_HF, s=sz, c="#4d4d4d", alpha=0.45, linewidths=0)
lo = min(fig.ratio_CAD.min(), fig.ratio_HF.min()); hi = max(fig.ratio_CAD.max(), fig.ratio_HF.max())
ax.plot([lo, hi], [lo, hi], color="#999999", lw=0.8, ls="--", zorder=0)
ax.axvline(SHIP_CAD, color="#c0392b", lw=0.8); ax.axhline(SHIP_HF, color="#c0392b", lw=0.8)
ax.annotate(f"shipped IVW (504/501 SNPs)\nintersection IVW ({len(d)} SNPs): CAD {ivw_cad:.3f}, HF {ivw_hf:.3f}",
            xy=(SHIP_CAD, SHIP_HF), xytext=(0.03, 0.96), textcoords="axes fraction", va="top", fontsize=7,
            color="#c0392b", arrowprops=dict(arrowstyle="-", color="#c0392b", lw=0.5))
ax.text(0.99, 0.01, "dashed line: identity; point area proportional to 1/SE(diff)$^2$", transform=ax.transAxes,
        ha="right", va="bottom", fontsize=7, color="#555555")
ax.set_xlabel("Per-variant BMI to CAD ratio (log odds per SD BMI)")
ax.set_ylabel("Per-variant BMI to HF ratio (log odds per SD BMI)")
ax.spines[["top", "right"]].set_visible(False)
xl, yl = ax.get_xlim(), ax.get_ylim()
outside = int(((fig.ratio_CAD < xl[0]) | (fig.ratio_CAD > xl[1]) | (fig.ratio_HF < yl[0]) | (fig.ratio_HF > yl[1])).sum())
fg.tight_layout()
fg.savefig(f"{OUT}/C_scatter.pdf", metadata={"Creator": AUTHOR, "Author": AUTHOR, "Producer": AUTHOR})
fg.savefig(f"{OUT}/C_scatter.png", dpi=300, metadata={"Author": AUTHOR, "Software": AUTHOR})
say(f"figure: C_scatter.pdf/.png, 170 mm wide, autoscaled limits x {xl[0]:.2f}..{xl[1]:.2f}, y {yl[0]:.2f}..{yl[1]:.2f}; "
    f"points outside limits: {outside}")
open(f"{OUT}/C_run_log.txt", "w").write("\n".join(log) + "\n")
