# -*- coding: utf-8 -*-
"""91a (mech1221 Part B gate, extraction): Pirruccello 2020 LV volumes in the European MVMR model {BMI, CAD, trait}.

Pinned prespec results/v48/mech1221_PRESPEC.txt ("Part B", "A-EUR", "Order and stop rules"); clarifications in
results/v48/mech1221_DEVIATIONS.txt block F (design entries written before this script existed).

Outputs (data/mvmr_eur_partB/): per-trait stream caches, own lists, exposure-only model matrices (NO outcome column),
HF presence KEYS only (rsid|ea|oa), correlation matrices, and partB_extract.json. 91b_partB_gate.R computes F.

HF rule: GCST90728695 is read through an explicit whitelist of three columns (rsid, effect_allele, other_allele);
the beta and standard-error columns are asserted absent from the selected index (see hf_presence, "the line").
No HF beta or SE is read, parsed or written anywhere in this script.

Run:  python -I -u 91a_partB_extract.py      (resumable; progress in data/mvmr_eur_partB/progress.log)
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

import os, sys, io, json, time, gzip, math, hashlib, zipfile, subprocess, importlib.util
from collections import Counter
import numpy as np
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                  # -I removes the script dir; add it explicitly
from lib_formats import FORMATS, ROOT, _open

BASE = os.path.join(ROOT, "paper 4/independent_build")
DATA = os.path.join(BASE, "data/mvmr_eur_partB"); os.makedirs(DATA, exist_ok=True)
RES = os.path.join(BASE, "results/v48/mech1221"); os.makedirs(RES, exist_ok=True)
NC = os.path.join(BASE, "results/v48/eur_nullcorr")
PRESPEC = os.path.join(BASE, "results/v48/mech1221_PRESPEC.txt")
DEVIATIONS = os.path.join(BASE, "results/v48/mech1221_DEVIATIONS.txt")
PIN_SHA = "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
PLINK = os.path.join(ROOT, "lhcmr_eas_refs/tools/plink.exe")
PANEL = os.path.join(ROOT, "paper 6/analysis/g1000_eur/g1000_eur")
GLIST = os.path.join(ROOT, "paper 6/analysis/data/annotation/glist-hg19")
GLIST_MD5 = "d72643c547803fba23c7f70490fbe269"
HF_GENES = ["TTN", "BAG3", "HSPB7", "ALPK3", "LMNA", "MYH6", "MYH7", "PLN"]
PIRR = os.path.join(BASE, "data/ext_1221/pirruccello2020_lv")
TRAITS = {  # name: (zip, member, accession, expected zip size from dl/get_pirr.sh)
    "LVESV": ("MRI_lvesv_filtered.zip", "MRI_lvesv_filtered.tsv", "GCST010130", 657993913),
    "LVEDV": ("MRI_lvedv_filtered.zip", "MRI_lvedv_filtered.tsv", "GCST010131", 657935519),
    "LVEF":  ("MRI_lvef_filtered.zip", "MRI_lvef_filtered.tsv", "GCST010125", 657631658),
}
PIRR_HDR = ["SNP", "CHR", "BP", "GENPOS", "ALLELE1", "ALLELE0", "A1FREQ", "INFO", "CHISQ_LINREG", "P_LINREG", "BETA",
            "SE", "CHISQ_BOLT_LMM_INF", "P_BOLT_LMM_INF", "CHISQ_BOLT_LMM", "P_BOLT_LMM", "N"]
GW = 5e-8
JOINT = {"primary": 0.01, "sensitivity": 0.001}
KB = 10000
BMI_CAD_17N = 0.133826                                    # results/v48/eur_null_corr.csv, pair BMI-CAD, mle_t1
LOGF = os.path.join(DATA, "progress.log")


def log(msg):
    s = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(s, flush=True)
    with io.open(LOGF, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def jdump(obj, path):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def jload(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _imp(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


def pal(a1, a2):
    return {a1, a2} in ({"A", "T"}, {"C", "G"})


# ------------------------------------------------------------------ own lists of BMI and CAD (as shipped)
def read_own(node):
    p = os.path.join(BASE, "data/instruments", f"{node}.clumped.tsv")
    d = {}
    with io.open(p, encoding="utf-8") as f:
        h = f.readline().rstrip("\n").split("\t")
        assert h[:7] == ["SNP", "effect_allele", "other_allele", "eaf", "beta", "se", "pval"], h
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            assert t[0].startswith("rs") and t[0] not in d, (node, t[0])
            assert float(t[6]) < GW, (node, t[0], t[6])
            d[t[0]] = float(t[6])
    return d


# ------------------------------------------------------------------ 1. stream one Pirruccello zip
def stream_trait(name, wanted, bb_idx, bb_a1, bb_a2):
    cache = os.path.join(DATA, f"stream_{name}.json")
    zpath = os.path.join(DATA, f"z_{name}.npy")
    if os.path.exists(cache) and os.path.exists(zpath):
        log(f"[stream] {name} resumed"); return jload(cache), np.load(zpath)
    zf, member, acc, size = TRAITS[name]
    path = os.path.join(PIRR, zf)
    assert os.path.getsize(path) == size, (name, os.path.getsize(path), size)
    z = np.full(len(bb_a1), np.nan); dup = np.zeros(len(bb_a1), bool)
    rows = {}                      # rsid -> list of captured records
    ncnt = Counter(); n = 0; nsig = 0; bad = 0; chr_set = Counter()
    t0 = time.time()
    with zipfile.ZipFile(path) as Z:
        names = Z.namelist()
        assert names == [member], (name, names)
        info = Z.getinfo(member)
        with Z.open(member) as raw:
            f = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
            hdr = f.readline().rstrip("\n").split("\t")
            assert hdr == PIRR_HDR, (name, hdr)
            for ln in f:
                n += 1
                if n % 2_000_000 == 0:
                    log(f"  [{name}] {n:,} rows, {nsig:,} P<5e-8, {time.time()-t0:.0f}s")
                t = ln.rstrip("\n").split("\t")
                if len(t) != 17:
                    bad += 1; continue
                ncnt[t[16]] += 1
                chr_set[t[1]] += 1
                rs = t[0]
                try:
                    p = float(t[15])
                except ValueError:
                    p = float("nan")
                sig = p < GW
                nsig += sig
                j = bb_idx.get(rs)
                if j is not None:
                    try:
                        b = float(t[10]); se = float(t[11])
                    except ValueError:
                        b = se = float("nan")
                    if se > 0 and math.isfinite(b):
                        ea, oa = t[4].upper(), t[5].upper()
                        s = 1.0 if (ea, oa) == (bb_a1[j], bb_a2[j]) else (-1.0 if (ea, oa) == (bb_a2[j], bb_a1[j]) else 0.0)
                        if s != 0.0:
                            if not np.isnan(z[j]):
                                dup[j] = True
                            z[j] = s * b / se
                if (sig and rs.startswith("rs")) or rs in wanted:
                    rows.setdefault(rs, []).append([t[1], t[2], t[4].upper(), t[5].upper(), t[7], t[10], t[11], t[15]])
    z[dup] = np.nan
    Ns = sorted((int(k), v) for k, v in ncnt.items() if k.isdigit())
    tot = sum(v for _, v in Ns); acc_ = 0; med = None
    for k, v in Ns:
        acc_ += v
        if med is None and acc_ >= tot / 2:
            med = k
    st = dict(trait=name, zip=zf, zip_size=os.path.getsize(path), zip_md5=md5(path), member=member,
              member_uncompressed=info.file_size, member_date="%04d-%02d-%02d" % info.date_time[:3], accession=acc,
              header=hdr, rows=n, malformed_rows=bad, N_min=Ns[0][0], N_median=med, N_max=Ns[-1][0],
              N_distinct=len(Ns), N_nonnumeric=sum(v for k, v in ncnt.items() if not k.isdigit()),
              chromosomes=sorted(chr_set, key=lambda c: (len(c), c)), n_P_lt_5e8=nsig,
              backbone_z_nonmissing=int(np.isfinite(z).sum()), backbone_z_dup=int(dup.sum()),
              secs=round(time.time() - t0))
    st["captured"] = rows
    np.save(zpath, z); jdump(st, cache)
    log(f"[stream] {name}: {n:,} rows, N {st['N_min']}/{med}/{st['N_max']}, {nsig:,} P<5e-8, backbone z "
        f"{st['backbone_z_nonmissing']:,} ({st['secs']}s)")
    return st, z


# ------------------------------------------------------------------ 2. BMI and CAD lookups (exposure columns only)
def lookup_exposure(node, wanted):
    cache = os.path.join(DATA, f"lookup_{node}.json")
    if os.path.exists(cache):
        d = jload(cache)
        if set(d["wanted"]) == set(wanted):
            log(f"[lookup] {node} resumed"); return d["rows"]
    cfg = FORMATS[node]; C = cfg["cols"]; path = os.path.join(ROOT, cfg["path"])
    got = {}; n = 0; t0 = time.time()
    with _open(path) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        ix = {k: hdr.index(C[k]) for k in ("snp", "ea", "oa", "beta", "se", "p")}
        for ln in f:
            n += 1
            if n % 5_000_000 == 0:
                log(f"  [{node}] {n:,} lines, {len(got):,} hits")
            t = ln.rstrip("\n").split("\t")
            if len(t) != len(hdr):
                continue
            rs = t[ix["snp"]].strip()
            if rs not in wanted:
                continue
            try:
                rec = [t[ix["ea"]].strip().upper(), t[ix["oa"]].strip().upper(), float(t[ix["beta"]]),
                       float(t[ix["se"]]), float(t[ix["p"]])]
            except ValueError:
                continue
            got.setdefault(rs, []).append(rec)
    jdump(dict(wanted=sorted(wanted), rows=got, lines=n), cache)
    log(f"[lookup] {node}: {len(got):,} of {len(wanted):,} wanted rsIDs found in {n:,} lines ({time.time()-t0:.0f}s)")
    return got


# ------------------------------------------------------------------ 3. HF presence: KEYS ONLY
def hf_presence(wanted):
    out = os.path.join(DATA, "HF_presence_keys.tsv")
    if os.path.exists(out + ".done"):
        keys = {}
        with io.open(out, encoding="utf-8") as f:
            f.readline()
            for ln in f:
                rs, ea, oa = ln.rstrip("\n").split("\t")
                keys.setdefault(rs, []).append((ea, oa))
        log("[HF] presence keys resumed"); return keys
    cfg = FORMATS["HF"]; C = cfg["cols"]; path = os.path.join(ROOT, cfg["path"])
    WHITELIST = ("snp", "ea", "oa")
    with gzip.open(path, "rt", errors="replace") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        sel = {k: hdr.index(C[k]) for k in WHITELIST}
        assert not ({hdr[i] for i in sel.values()} & {C["beta"], C["se"], "beta", "standard_error"}), "HF beta/SE selected"  # THE LINE
        isnp, iea, ioa = sel["snp"], sel["ea"], sel["oa"]
        keys = {}; n = 0
        for ln in f:
            n += 1
            t = ln.rstrip("\n").split("\t")
            if len(t) <= max(isnp, iea, ioa):
                continue
            rs = t[isnp].strip()
            if rs in wanted:
                keys.setdefault(rs, []).append((t[iea].strip().upper(), t[ioa].strip().upper()))
    with io.open(out, "w", encoding="utf-8", newline="") as w:
        w.write("rsid\tea\toa\n")
        for rs in sorted(keys):
            for ea, oa in keys[rs]:
                w.write(f"{rs}\t{ea}\t{oa}\n")
    with io.open(out + ".done", "w") as w:
        w.write(str(n))
    log(f"[HF] presence keys: {len(keys):,} of {len(wanted):,} wanted rsIDs present ({n:,} lines; keys only)")
    return keys


# ------------------------------------------------------------------ 4. panel
def read_panel(wanted):
    cache = os.path.join(DATA, "panel_wanted.json")
    if os.path.exists(cache):
        d = jload(cache)
        if set(d["wanted"]) == set(wanted):
            return d["recs"]
    recs = {}
    with io.open(PANEL + ".bim", encoding="utf-8", errors="replace") as f:
        for ln in f:
            p = ln.split()
            if len(p) >= 6 and p[1] in wanted:
                recs.setdefault(p[1], []).append([p[0], int(p[3]), p[4].upper(), p[5].upper()])
    jdump(dict(wanted=sorted(wanted), recs=recs), cache)
    log(f"[panel] {len(recs):,} of {len(wanted):,} wanted rsIDs on the EUR panel")
    return recs


def run_plink(args):
    return subprocess.run([PLINK, "--bfile", PANEL, "--memory", "2000", "--threads", "1"] + args,
                          capture_output=True, text=True, errors="replace")


def max_r2(snps, tag, kb=KB):
    d = os.path.join(DATA, "clump"); os.makedirs(d, exist_ok=True)
    ext = os.path.join(d, f"{tag}.keep.txt"); out = os.path.join(d, tag)
    with io.open(ext, "w", encoding="utf-8", newline="") as w:
        w.write("".join(s + "\n" for s in sorted(snps)))
    if os.path.exists(out + ".ld"):
        os.remove(out + ".ld")
    run_plink(["--extract", ext, "--r2", "--ld-window-kb", str(kb), "--ld-window", "99999", "--ld-window-r2", "0",
               "--out", out])
    pairs = []
    if os.path.exists(out + ".ld"):
        with io.open(out + ".ld", encoding="utf-8") as f:
            h = f.readline().split(); ia, ib, ir = h.index("SNP_A"), h.index("SNP_B"), h.index("R2")
            for ln in f:
                t = ln.split(); pairs.append((t[ia], t[ib], float(t[ir])))
    return pairs


def clump(snp_p, r2, tag, repair=True):
    """plink 1.9 --clump, p1 = p2 = 1, index ranked by P; 82a repair (no retained pair above r2)."""
    d = os.path.join(DATA, "clump"); os.makedirs(d, exist_ok=True)
    assoc = os.path.join(d, f"{tag}.assoc.txt"); out = os.path.join(d, tag)
    with io.open(assoc, "w", encoding="utf-8", newline="") as w:
        w.write("SNP\tP\n" + "".join(f"{s}\t{max(p, 1e-300):.6g}\n" for s, p in sorted(snp_p.items())))
    if os.path.exists(out + ".clumped"):
        os.remove(out + ".clumped")
    r = run_plink(["--clump", assoc, "--clump-p1", "1", "--clump-p2", "1", "--clump-r2", str(r2), "--clump-kb", str(KB),
                   "--clump-snp-field", "SNP", "--clump-field", "P", "--out", out])
    if not os.path.exists(out + ".clumped"):
        raise RuntimeError(f"clump {tag} failed\n{r.stdout[-1500:]}")
    idx = []
    with io.open(out + ".clumped", encoding="utf-8") as f:
        h = f.readline().split(); isnp = h.index("SNP")
        for ln in f:
            t = ln.split()
            if len(t) > isnp:
                idx.append(t[isnp])
    n_plink = len(idx); dropped = []
    pairs = max_r2(idx, tag)
    viol = [(a, b) for a, b, x in pairs if x > r2 + 1e-9]
    if viol and repair:
        nb = {}
        for a, b in viol:
            nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
        kept = set()
        for s in sorted(idx, key=lambda x: (snp_p[x], x)):
            if nb.get(s, set()) & kept:
                dropped.append(s)
            else:
                kept.add(s)
        idx = [s for s in idx if s in kept]
    ks = set(idx)
    mr = max([x for a, b, x in pairs if a in ks and b in ks] or [0.0])
    if repair and mr > r2 + 1e-9:
        raise RuntimeError(f"clump {tag}: retained r2 {mr}")
    return sorted(idx), dict(n_input=len(snp_p), n_index_plink=n_plink, n_index=len(idx), n_dropped_by_repair=len(dropped),
                             dropped_by_repair=dropped, max_r2_retained=mr)


def aligned(recs, a1, a2):
    """recs = list of [ea, oa, beta, se, p]; one record required; flip to panel a1 (13a)."""
    if recs is None:
        return None, "absent"
    if len(recs) != 1:
        return None, "duplicated"
    ea, oa, b, se, p = recs[0]
    if {ea, oa} != {a1, a2}:
        return None, "allele_mismatch"
    if not (se > 0 and math.isfinite(b)):
        return None, "bad_se"
    return ((b if ea == a1 else -b), se, p), "ok"


# ------------------------------------------------------------------ 5. covariance on the 17n backbone
def covariance(name, zT, bb_rs):
    M17 = _imp("m17n", "17n_null_corr_eur.py")
    M82n = _imp("m82n", "82n_null_corr_eas.py")
    summ = jload(os.path.join(NC, "summary.json"))
    assert summ["backbone"] == len(bb_rs), (summ["backbone"], len(bb_rs))
    Z = {}
    for t in ["BMI", "T2D", "LDL", "SBP", "CAD"]:
        z = np.load(os.path.join(NC, f"z_{t}.npy")); assert len(z) == len(bb_rs), t; Z[t] = z
    M = np.column_stack([Z[t] for t in ["BMI", "T2D", "LDL", "SBP", "CAD"]])
    cc = np.all(np.isfinite(M), axis=1)
    assert int(cc.sum()) == summ["complete_case"], (int(cc.sum()), summ["complete_case"])
    pr = set(x.strip() for x in io.open(os.path.join(NC, "prune.prune.in"), encoding="utf-8") if x.strip())
    k17 = cc & np.array([r in pr for r in bb_rs])
    assert int(k17.sum()) == summ["thinned"], (int(k17.sum()), summ["thinned"])
    x, y = Z["BMI"][k17], Z["CAD"][k17]
    box = (np.abs(x) < 1) & (np.abs(y) < 1)
    r17 = M17.mle_trunc(x[box], y[box], 1.0)[0]
    assert abs(r17 - BMI_CAD_17N) < 1e-3, (r17, BMI_CAD_17N)
    S = k17 & np.isfinite(zT)
    cols = {"BMI": Z["BMI"][S], "CAD": Z["CAD"][S], name: zT[S]}
    order = ["BMI", "CAD", name]
    pin = {t: float(np.mean(np.abs(cols[t]) < 1)) for t in order}
    est = {"mle_t1": np.eye(3), "rangecorr_infl": np.eye(3)}
    pairs = {}
    for i in range(3):
        for j in range(i + 1, 3):
            a, b = cols[order[i]], cols[order[j]]
            m = (np.abs(a) < 1) & (np.abs(b) < 1)
            rm = M17.mle_trunc(a[m], b[m], 1.0)[0]
            r0 = float(np.corrcoef(a[m], b[m])[0, 1])
            ca, cb = (float(norm.ppf((1 + pin[t]) / 2)) for t in (order[i], order[j]))
            rr = float(M82n.corrected(r0, M82n.trunc_corr_table(ca, cb)))
            est["mle_t1"][i, j] = est["mle_t1"][j, i] = rm
            est["rangecorr_infl"][i, j] = est["rangecorr_infl"][j, i] = rr
            pairs[f"{order[i]}-{order[j]}"] = dict(n_box=int(m.sum()), r_raw=r0, mle_t1=rm, rangecorr_infl=rr)
    ev = {k: float(np.linalg.eigvalsh(v).min()) for k, v in est.items()}
    for k, v in ev.items():
        if v <= 0:
            raise RuntimeError(f"{name} {k} matrix not positive definite (min eigen {v}); no repair (block F6)")
    return dict(order=order, n_set=int(S.sum()), n_17n_set=int(k17.sum()), bmi_cad_17n_set_mle_t1=r17,
                pin=pin, pairs=pairs, matrices={k: v.tolist() for k, v in est.items()}, min_eigen=ev)


# ------------------------------------------------------------------ main
def main():
    t00 = time.time()
    log("=== 91a_partB_extract start ===")
    assert sha256(PRESPEC) == PIN_SHA, "prespec sha256 changed"
    dev = io.open(DEVIATIONS, encoding="utf-8").read()
    assert "## Block F (Part B go/no-go gate" in dev, "block F design entries must exist before the run"
    assert md5(GLIST) == GLIST_MD5
    R = dict(prespec_sha256=PIN_SHA)

    # own lists of BMI and CAD; verify the 04_clump rule on the panel
    own = {"BMI": read_own("BMI"), "CAD": read_own("CAD")}
    for node in ("BMI", "CAD"):
        prs = max_r2(list(own[node]), f"ownchk_{node}")
        R[f"own_{node}_check"] = dict(n=len(own[node]), all_P_lt_5e8=True,
                                      max_r2_within_10000kb=max([x for _, _, x in prs] or [0.0]),
                                      n_pairs_r2_gt_0001=sum(x > 0.001 + 1e-9 for _, _, x in prs))
        # PLINK 1.9 --clump overshoots r2 slightly (82a note: 0.00125 at r2<0.001); used AS SHIPPED (design); logged (F11)
        assert R[f"own_{node}_check"]["max_r2_within_10000kb"] < 0.01, R[f"own_{node}_check"]
    log(f"[own] BMI {len(own['BMI'])}, CAD {len(own['CAD'])}: {R['own_BMI_check']} {R['own_CAD_check']}")

    # 17n backbone
    bb_rs, bb_a1, bb_a2 = [], [], []
    with io.open(os.path.join(NC, "backbone.tsv"), encoding="utf-8") as f:
        assert f.readline().rstrip("\n").split("\t") == ["SNP", "CHR", "BP", "A1", "A2"]
        for ln in f:
            t = ln.rstrip("\n").split("\t"); bb_rs.append(t[0]); bb_a1.append(t[3]); bb_a2.append(t[4])
    bb_hash = hashlib.sha256("\n".join(bb_rs).encode()).hexdigest()
    hpath = os.path.join(DATA, "backbone_hash.txt")
    if os.path.exists(hpath):
        assert io.open(hpath).read().strip() == bb_hash, "17n backbone changed since the trait z vectors were cached"
    else:
        io.open(hpath, "w").write(bb_hash)
    bb_idx = {r: i for i, r in enumerate(bb_rs)}
    R["backbone"] = dict(n=len(bb_rs), sha256_rsids=bb_hash)

    wanted0 = set(own["BMI"]) | set(own["CAD"])
    ST, ZT = {}, {}
    for name in TRAITS:
        ST[name], ZT[name] = stream_trait(name, wanted0, bb_idx, bb_a1, bb_a2)
    sig_all = set()
    for name in TRAITS:
        sig_all |= {rs for rs, v in ST[name]["captured"].items() if any(float(r[7]) < GW for r in v)}
    wanted = wanted0 | sig_all
    LK = {node: lookup_exposure(node, wanted) for node in ("BMI", "CAD")}
    HFK = hf_presence(wanted)
    PAN = read_panel(wanted)

    def panel_rec(rs):
        v = PAN.get(rs)
        if not v or len(v) != 1:
            return None
        c, bp, a1, a2 = v[0]
        if not (len(a1) == 1 and len(a2) == 1 and a1 in "ACGT" and a2 in "ACGT"):
            return None
        return c, int(bp), a1, a2

    genes = {}
    for ln in io.open(GLIST):
        t = ln.split()
        if len(t) == 4 and t[3] in HF_GENES:
            genes.setdefault(t[3], []).append((t[0].replace("chr", ""), int(t[1]), int(t[2])))
    assert set(genes) == set(HF_GENES), set(HF_GENES) - set(genes)
    R["genes"] = genes

    R["traits"] = {}
    for name in TRAITS:
        st = ST[name]; cap = st["captured"]
        T = {"identity": {k: v for k, v in st.items() if k != "captured"}}
        # own list
        sig = {rs: v for rs, v in cap.items() if any(float(r[7]) < GW for r in v)}
        dups = sorted(rs for rs, v in sig.items() if len(v) > 1)
        sig1 = {rs: v[0] for rs, v in sig.items() if len(v) == 1}
        on_panel = {rs for rs in sig1 if rs in PAN}
        # build check: hg19 BP vs panel
        agree = sum(1 for rs in on_panel if len(PAN[rs]) == 1 and PAN[rs][0][0] == sig1[rs][0]
                    and int(PAN[rs][0][1]) == int(sig1[rs][1]))
        T["identity"]["build_check"] = dict(sig_rs_unique=len(sig1), on_panel=len(on_panel), bp_agree_hg19_panel=agree,
                                            frac=agree / max(len(on_panel), 1))
        assert T["identity"]["build_check"]["frac"] > 0.98, T["identity"]["build_check"]
        idx, ci = clump({rs: float(sig1[rs][7]) for rs in sig1}, 0.001, f"own_{name}", repair=False)
        own_t = {rs: float(sig1[rs][7]) for rs in idx}
        zz = {rs: (float(sig1[rs][5]) / float(sig1[rs][6])) ** 2 for rs in own_t}
        T["own_list"] = dict(n_sig_rows=st["n_P_lt_5e8"], n_sig_rs_unique=len(sig1), n_sig_rs_duplicated=len(dups),
                             n_sig_not_on_panel=len(sig1) - len(on_panel), clump=ci, n_own=len(own_t),
                             n_weak_chisq_lt_29_72=sum(v < 29.72 for v in zz.values()),
                             min_INFO=min(float(sig1[rs][4]) for rs in own_t) if own_t else None)
        with io.open(os.path.join(DATA, f"own_{name}.tsv"), "w", encoding="utf-8", newline="") as w:
            w.write("SNP\tCHR\tBP\tALLELE1\tALLELE0\tINFO\tBETA\tSE\tP_BOLT_LMM\n")
            for rs in sorted(own_t):
                w.write(rs + "\t" + "\t".join(sig1[rs]) + "\n")
        log(f"[own] {name}: {T['own_list']}")
        own_all = {"BMI": set(own["BMI"]), "CAD": set(own["CAD"]), name: set(own_t)}
        union = set().union(*own_all.values())
        # complete cases
        steps = Counter(); H = {}
        trait_recs = {rs: [[r[2], r[3], float(r[5]), float(r[6]), float(r[7])] for r in cap[rs]] for rs in union if rs in cap}
        for rs in sorted(union):
            pr = panel_rec(rs)
            if pr is None:
                steps["panel_unresolved"] += 1; continue
            c, bp, a1, a2 = pr
            if pal(a1, a2):
                steps["palindromic"] += 1; continue
            vals = {}; ok = True
            for node, src in (("BMI", LK["BMI"]), ("CAD", LK["CAD"]), (name, trait_recs)):
                v, why = aligned(src.get(rs), a1, a2)
                if v is None:
                    steps[f"{node}_{why}"] += 1; ok = False; break
                vals[node] = v
            if not ok:
                continue
            if not any({ea, oa} == {a1, a2} for ea, oa in HFK.get(rs, [])):
                steps["HF_absent"] += 1; continue
            H[rs] = dict(chr=c, pos=bp, a1=a1, a2=a2, vals=vals)
        T["complete_case"] = dict(union=len(union), complete=len(H), dropped=dict(steps))
        log(f"[cc] {name}: union {len(union)} -> complete {len(H)} {dict(steps)}")
        order = ["BMI", "CAD", name]
        T["rules"] = {}
        for rule, r2 in JOINT.items():
            snp_p = {rs: min(H[rs]["vals"][e][2] for e in order) for rs in H}
            kept, cinfo = clump(snp_p, r2, f"joint_{name}_{rule}")
            kept.sort(key=lambda s: (int(H[s]["chr"]), H[s]["pos"]))
            ownn = {e: sum(s in own_all[e] for s in kept) for e in order}
            gw_rows = []
            for s in kept:
                if s not in own_all[name]:
                    continue
                for g, lst in genes.items():
                    for c, a, b in lst:
                        if H[s]["chr"] == c and a - 500_000 <= H[s]["pos"] <= b + 500_000:
                            gw_rows.append([s, g])
            gw_set = sorted({s for s, _ in gw_rows})
            fpath = os.path.join(DATA, f"model_{name}_{rule}.tsv")
            with io.open(fpath, "w", encoding="utf-8", newline="") as w:
                w.write("SNP\tCHR\tPOS19\tA1\tA2\t" + "\t".join(f"bx_{e}\tsx_{e}\tp_{e}" for e in ["BMI", "CAD", "T"])
                        + "\town_BMI\town_CAD\town_T\tgene_window\n")
                for s in kept:
                    h = H[s]; v = h["vals"]
                    w.write(f"{s}\t{h['chr']}\t{h['pos']}\t{h['a1']}\t{h['a2']}\t"
                            + "\t".join(f"{v[e][0]:.8g}\t{v[e][1]:.8g}\t{v[e][2]:.6g}" for e in order)
                            + "\t" + "\t".join(str(int(s in own_all[e])) for e in order)
                            + f"\t{int(s in gw_set)}\n")
            weak_final = sum(1 for s in kept if s in own_all[name] and (H[s]["vals"][name][0] / H[s]["vals"][name][1]) ** 2 < 29.72)
            T["rules"][rule] = dict(r2=r2, kb=KB, clump=cinfo, L=len(kept), K=3, own=ownn,
                                    weak_own_final=weak_final, own_T_excl_weak=ownn[name] - weak_final,
                                    gene_window_rows=gw_rows, gene_window_n=len(gw_set),
                                    file=os.path.relpath(fpath, BASE).replace("\\", "/"), sha256=sha256(fpath))
            log(f"[joint] {name} {rule}: L {len(kept)}, own {ownn}, gene-window {len(gw_set)}")
        T["covariance"] = covariance(name, ZT[name], bb_rs)
        log(f"[cov] {name}: {T['covariance']['pairs']}")
        R["traits"][name] = T
    R["secs"] = round(time.time() - t00)
    jdump(R, os.path.join(DATA, "partB_extract.json"))
    log("=== 91a done ===")


if __name__ == "__main__":
    main()
