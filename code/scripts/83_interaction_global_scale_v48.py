# -*- coding: utf-8 -*-
"""Step 83 (v4.8, A2 task E-data item 1): refit the cross-ancestry global scale offset on current inputs.
POST HOC (see results/v48/interaction_global_scale_SPEC.txt, written before this ran).

Why: results/interaction_global_scale.csv (step 67) carries two renal rows that step 60 built from
results/zheng_ckd.txt (fixed-effect IVW, superseded by step 76's primary estimator). This script
  KA-A  rebuilds the family by step 60's own rule on current inputs and requires equality with the shipped
        ancestry_interaction_family.csv (so any second stale input is found, not assumed away);
  KA-B  re-applies step 67's fit to the SHIPPED family and requires the shipped slope 0.436049;
  NEW   rebuilds the family with the renal rows from the primary-estimator files, refits, and diffs against
        the shipped interaction_global_scale.csv; fits the zero-overlap family (BBJ instruments -> TPMI).

Writes (all under results/v48/, shipped files untouched):
  ancestry_interaction_family_v48.csv, interaction_global_scale_v48.csv, interaction_global_scale_v48_zero_overlap.csv,
  interaction_global_scale_v48_diff.csv, interaction_global_scale_v48.txt, interaction_global_scale_v48.json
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

import csv, io, os, math, re, json, statistics, sys
from scipy import stats

BASE = P4_BASE
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
os.makedirs(V48, exist_ok=True)

LABEL = "Biobank Japan within-cohort family"
NON_COMPARABLE = {"HbA1c", "eGFR"}
NEEDS_CONVERSION = {"SBP"}

_std = io.open(os.path.join(BASE, "scripts", "14_standardise.py"), encoding="utf-8").read()
_m = re.search(r"^SD_SBP\s*=\s*([\d.]+)", _std, flags=re.M)
assert _m, "could not read SD_SBP from 14_standardise.py"
SD_SBP = float(_m.group(1))
assert abs(SD_SBP - 19.3) < 1e-12


def die(msg):
    raise SystemExit("FATAL: " + msg)


def read_csv(path):
    rows = list(csv.DictReader(io.open(path, encoding="utf-8")))
    if not rows:
        die(f"empty read: {path}")
    return rows


def keyed(path):
    return {(r["exposure"], r["outcome"]): r for r in read_csv(path)}


def z_p(be, se_e, ba, se_a):
    z = (be - ba) / math.sqrt(se_e ** 2 + se_a ** 2)
    return z, 2 * stats.norm.sf(abs(z))


def assert_scale_dictionary():
    md = io.open(os.path.join(RES, "scale_dictionary.md"), encoding="utf-8").read()
    for t in NON_COMPARABLE:
        row = next((l for l in md.splitlines() if l.strip().startswith("| " + t + " ")), None)
        if row is None or "**No**" not in row:
            die(f"scale_dictionary.md no longer marks {t} non-comparable")
    sbp = next((l for l in md.splitlines() if l.strip().startswith("| SBP ")), None)
    if sbp is None or "Only after conversion" not in sbp or "19.3" not in md:
        die("scale_dictionary.md SBP rule changed")


ZHENG_RE = re.compile(
    r"^\s*(EUR|EAS)\s+(\w+)->(\w+)\s*:\s*nSNP=\s*(\d+)\s+IVW\s+b=([+-]?[\d.eE+-]+)\s+se=([\d.eE+-]+)")


def load_zheng(path):
    d = {}
    for ln in io.open(path, encoding="utf-8"):
        m = ZHENG_RE.match(ln)
        if m:
            d.setdefault((m.group(2), m.group(3)), {})[m.group(1).lower()] = (float(m.group(5)), float(m.group(6)))
    if not d:
        die("zheng_ckd.txt parsed to nothing")
    return d


def build_family(renal_mode):
    """Step 60's family rule. renal_mode: 'zheng' (shipped rule) or 'primary' (current primary-estimator files).
    Returns rows of the magnitude-eligible and sign-only parts (list of dict), per step 60."""
    EUR = keyed(os.path.join(RES, "forward_local_edges.csv"))
    EAS = keyed(os.path.join(RES, "network_eas_edges.csv"))
    common = sorted(set(EUR) & set(EAS))
    rows = []
    for exp, outc in common:
        re_, ra = EUR[(exp, outc)], EAS[(exp, outc)]
        try:
            be, se_e = float(re_["ivw_b"]), float(re_["ivw_se"])
            ba, se_a = float(ra["ivw_b"]), float(ra["ivw_se"])
        except (ValueError, KeyError):
            continue
        rows.append(dict(exposure=exp, outcome=outc, b_eur=be, se_eur=se_e, b_eas=ba, se_eas=se_a,
                         p_eur=float(re_["ivw_p"]), p_eas=float(ra["ivw_p"]), source="network",
                         magnitude_eligible=not ({exp, outc} & NON_COMPARABLE)))
    if renal_mode == "zheng":
        CKD = load_zheng(os.path.join(RES, "zheng_ckd.txt"))
        for (exp, outc), d in sorted(CKD.items()):
            if "eur" not in d or "eas" not in d:
                continue
            (be, se_e), (ba, se_a) = d["eur"], d["eas"]
            rows.append(dict(exposure=exp, outcome=outc, b_eur=be, se_eur=se_e, b_eas=ba, se_eas=se_a,
                             p_eur=float("nan"), p_eas=float("nan"), source="zheng_ckd", magnitude_eligible=True))
    elif renal_mode == "primary":
        EURCKD = keyed(os.path.join(RES, "network_ckd.csv"))
        EASCKD = {(r["exposure"], r["outcome"]): r for r in read_csv(os.path.join(RES, "renal_eas_primary.csv"))
                  if r["ancestry"] == "EAS"}
        for exp in ("BMI", "SBP"):
            e, a = EURCKD[(exp, "CKD")], EASCKD[(exp, "CKD")]
            rows.append(dict(exposure=exp, outcome="CKD", b_eur=float(e["ivw_b"]), se_eur=float(e["ivw_se"]),
                             b_eas=float(a["ivw_b"]), se_eas=float(a["ivw_se"]), p_eur=float(e["ivw_p"]),
                             p_eas=float(a["ivw_p"]), source="primary_estimator_ckd", magnitude_eligible=True))
    else:
        die("renal_mode")
    for r in rows:
        r["converted"] = r["exposure"] in NEEDS_CONVERSION
        k = SD_SBP if r["converted"] else 1.0
        r["b_eur_use"], r["se_eur_use"] = r["b_eur"] * k, r["se_eur"] * k
    return rows


def fit(rows, ba_key="b_eas", sea_key="se_eas"):
    """Step 67's inverse-variance slope through the origin + the dispersion definition of salvage_stats_C1."""
    K = len(rows)
    w = [1.0 / (r[sea_key] ** 2) for r in rows]
    num = sum(wi * r["b_eur_use"] * r[ba_key] for wi, r in zip(w, rows))
    den = sum(wi * r["b_eur_use"] ** 2 for wi, r in zip(w, rows))
    s, se_s = num / den, math.sqrt(1.0 / den)
    out = []
    for r in rows:
        zr, pr = z_p(r["b_eur_use"], r["se_eur_use"], r[ba_key], r[sea_key])
        za, pa = z_p(s * r["b_eur_use"], s * r["se_eur_use"], r[ba_key], r[sea_key])
        out.append((r, zr, pr, za, pa))
    chi2 = sum(za * za for _, _, _, za, _ in out)
    phi = chi2 / (K - 1)
    bonf = 0.05 / K
    return dict(K=K, s=s, se_s=se_s, chi2=chi2, phi=phi, fitP=float(stats.chi2.sf(chi2, K - 1)), bonf=bonf,
                n_raw=sum(1 for o in out if o[2] < bonf), n_abs=sum(1 for o in out if o[4] < bonf),
                n_abs_nom=sum(1 for o in out if o[4] < 0.05), rows=out)


def fmt_fit(f, name):
    return (f"{name}: K={f['K']}  slope {f['s']:.4f} (SE {f['se_s']:.4f})  chi2 {f['chi2']:.1f} on {f['K']-1} df  "
            f"dispersion phi {f['phi']:.2f}  fit P {f['fitP']:.1e}  Bonferroni(0.05/{f['K']}) survivors: "
            f"raw {f['n_raw']}, scale-absorbed {f['n_abs']}; nominal(absorbed) {f['n_abs_nom']}")


def edge_key(r):
    return r["exposure"] + "->" + r["outcome"]


def main():
    assert_scale_dictionary()
    L = []

    def out(t=""):
        L.append(t)
        print(t, flush=True)

    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/interaction_global_scale_SPEC.txt"], outputs=["results/v48/interaction_global_scale_v48.json", "results/v48/interaction_global_scale_v48.txt", "results/v48/ancestry_interaction_family_v48.csv"], log=out)
    out("=== Step 83 (v4.8): refit of the global EUR->EAS scale offset on current inputs  [POST HOC] ===")
    out(f"family label: {LABEL}")
    out("")

    # ------------------------------------------------------------------ KA-A: rebuild shipped family
    shipped_fam = read_csv(os.path.join(RES, "ancestry_interaction_family.csv"))
    shipped_by = {(r["exposure"], r["outcome"]): r for r in shipped_fam}
    rebuilt = build_family("zheng")
    rb_by = {(r["exposure"], r["outcome"]): r for r in rebuilt}
    if set(shipped_by) != set(rb_by):
        die(f"KA-A edge set differs: only-shipped {sorted(set(shipped_by) - set(rb_by))}, "
            f"only-rebuilt {sorted(set(rb_by) - set(shipped_by))}")
    bad = []
    for k, sr in shipped_by.items():
        rr = rb_by[k]
        for sc, rc in (("b_eur_used", "b_eur_use"), ("se_eur_used", "se_eur_use"), ("b_eas", "b_eas"),
                       ("se_eas", "se_eas")):
            if abs(float(sr[sc]) - rr[rc]) > 6e-7:
                bad.append((k, sc, float(sr[sc]), rr[rc]))
        if (sr["magnitude_eligible"] == "True") != rr["magnitude_eligible"]:
            bad.append((k, "magnitude_eligible", sr["magnitude_eligible"], rr["magnitude_eligible"]))
    out(f"KA-A  step-60 rule on current inputs vs shipped ancestry_interaction_family.csv: "
        f"{len(shipped_by)} edges, {len(bad)} cell differences")
    for b in bad:
        out(f"      DIFF {b}")
    ka_a_ok = (len(bad) == 0)

    # ------------------------------------------------------------------ KA-B: shipped family -> shipped fit
    ship_fam_rows = []
    for r in shipped_fam:
        if r["magnitude_eligible"] != "True":
            continue
        ship_fam_rows.append(dict(exposure=r["exposure"], outcome=r["outcome"], b_eur_use=float(r["b_eur_used"]),
                                  se_eur_use=float(r["se_eur_used"]), b_eas=float(r["b_eas"]),
                                  se_eas=float(r["se_eas"])))
    fB = fit(ship_fam_rows)
    shipped_scale = read_csv(os.path.join(RES, "interaction_global_scale.csv"))
    shipped_s = float(shipped_scale[0]["global_slope"])
    ka_b = (abs(fB["s"] - shipped_s) < 5e-7 and fB["K"] == 67 and len(shipped_scale) == 67
            and round(fB["phi"], 2) == 5.75)
    out(f"KA-B  step-67 fit on the SHIPPED family: slope {fB['s']:.6f} (shipped {shipped_s:.6f}), K {fB['K']}, "
        f"phi {fB['phi']:.4f}  ->  {'PASS' if ka_b else 'FAIL'}")
    out("      " + fmt_fit(fB, "shipped family"))
    if not ka_b:
        die("KA-B failed: cannot reproduce the shipped slope 0.436049 / phi 5.75")

    # ------------------------------------------------------------------ NEW: current inputs, primary renal
    cur = build_family("primary")
    fam = [r for r in cur if r["magnitude_eligible"]]
    fN = fit(fam)
    if fN["K"] != fB["K"]:
        die(f"K changed {fB['K']} -> {fN['K']}")
    out("")
    out(fmt_fit(fB, "SHIPPED   (zheng_ckd renal rows)  "))
    out(fmt_fit(fN, "CURRENT   (primary-estimator renal rows)"))
    sraw = {edge_key(o[0]) for o in fN["rows"] if o[2] < fN["bonf"]}
    sabs = {edge_key(o[0]) for o in fN["rows"] if o[4] < fN["bonf"]}
    sraw_old = {edge_key(o[0]) for o in fB["rows"] if o[2] < fB["bonf"]}
    sabs_old = {edge_key(o[0]) for o in fB["rows"] if o[4] < fB["bonf"]}
    out(f"survivors absorbed: shipped {len(sabs_old)} -> current {len(sabs)}; "
        f"entered {sorted(sabs - sabs_old)}; left {sorted(sabs_old - sabs)}")
    out(f"survivors raw     : shipped {len(sraw_old)} -> current {len(sraw)}; "
        f"entered {sorted(sraw - sraw_old)}; left {sorted(sraw_old - sraw)}")

    # per-row diff vs shipped interaction_global_scale.csv
    ship_idx = {(r["exposure"], r["outcome"]): r for r in shipped_scale}
    diff_rows = []
    for r, zr, pr, za, pa in fN["rows"]:
        k = (r["exposure"], r["outcome"])
        sr = ship_idx[k]
        d = dict(exposure=k[0], outcome=k[1],
                 b_eur_ship=float(sr["b_eur_used"]), b_eur_v48=r["b_eur_use"],
                 se_eur_ship=float(sr["se_eur_used"]), se_eur_v48=r["se_eur_use"],
                 b_eas_ship=float(sr["b_eas"]), b_eas_v48=r["b_eas"],
                 se_eas_ship=float(sr["se_eas"]), se_eas_v48=r["se_eas"],
                 z_raw_ship=float(sr["z_raw"]), z_raw_v48=zr, z_abs_ship=float(sr["z_absorbed"]), z_abs_v48=za,
                 sig_abs_ship=sr["sig_absorbed"] == "True", sig_abs_v48=pa < fN["bonf"],
                 sig_raw_ship=sr["sig_raw"] == "True", sig_raw_v48=pr < fN["bonf"])
        d["inputs_changed"] = any(abs(d[a + "_ship"] - d[a + "_v48"]) > 6e-7
                                  for a in ("b_eur", "se_eur", "b_eas", "se_eas"))
        diff_rows.append(d)
    changed_inputs = [d for d in diff_rows if d["inputs_changed"]]
    changed_sig = [d for d in diff_rows if d["sig_abs_ship"] != d["sig_abs_v48"] or d["sig_raw_ship"] != d["sig_raw_v48"]]
    out("")
    out(f"rows whose INPUT estimates differ shipped vs current: {len(changed_inputs)} -> "
        f"{[d['exposure'] + '->' + d['outcome'] for d in changed_inputs]}")
    out(f"rows whose Bonferroni status (raw or absorbed) flips: {len(changed_sig)} -> "
        f"{[d['exposure'] + '->' + d['outcome'] for d in changed_sig]}")
    for d in changed_inputs:
        out(f"   {d['exposure']}->{d['outcome']}: EUR {d['b_eur_ship']:.5f}({d['se_eur_ship']:.5f}) -> "
            f"{d['b_eur_v48']:.5f}({d['se_eur_v48']:.5f}); EAS {d['b_eas_ship']:.5f}({d['se_eas_ship']:.5f}) -> "
            f"{d['b_eas_v48']:.5f}({d['se_eas_v48']:.5f}); z_abs {d['z_abs_ship']:+.3f} -> {d['z_abs_v48']:+.3f}")

    # BMI->HF residual in the within family
    def bmihf(f, K):
        o = [x for x in f["rows"] if x[0]["exposure"] == "BMI" and x[0]["outcome"] == "HF"][0]
        return o
    for lab, f in (("shipped", fB), ("current", fN)):
        o = bmihf(f, None)
        z = o[3]
        out(f"BMI->HF within BBJ ({lab}): b_EUR {o[0]['b_eur_use']:.4f} b_EAS {o[0]['b_eas']:.4f}  z_abs {z:+.3f} "
            f"(raw P {2*stats.norm.sf(abs(z)):.2g}); phi-scaled z {z/math.sqrt(f['phi']):+.3f} "
            f"(P {2*stats.norm.sf(abs(z/math.sqrt(f['phi']))):.3f}); Bonferroni threshold {f['bonf']:.2e}")
    out("")

    # ------------------------------------------------------------------ Family B: zero-overlap
    EUR = keyed(os.path.join(RES, "forward_local_edges.csv"))
    EURCKD = keyed(os.path.join(RES, "network_ckd.csv"))
    XC = read_csv(os.path.join(RES, "network_crosscohort_bbj_tpmi.csv"))
    zrows, skipped = [], []
    for r in XC:
        e, o = r["exposure"], r["outcome"]
        if e == o or "HbA1c" in (e, o):
            skipped.append(f"{e}->{o}")
            continue
        src = (EURCKD if o == "CKD" else EUR).get((e, o))
        if src is None:
            die(f"no European comparator for zero-overlap edge {e}->{o}")
        k = SD_SBP if e in NEEDS_CONVERSION else 1.0
        zrows.append(dict(exposure=e, outcome=o, b_eur_use=float(src["ivw_b"]) * k, se_eur_use=float(src["ivw_se"]) * k,
                          b_eas=float(r["ivw_b"]), se_eas=float(r["ivw_se"]), nsnp=int(float(r["nsnp"]))))
    fZ = fit(zrows)
    out(fmt_fit(fZ, "ZERO-OVERLAP family (BBJ instruments -> TPMI)"))
    out(f"   edges excluded (self-edges and HbA1c): {skipped}")
    zr_bmihf = bmihf(fZ, None)
    zz = zr_bmihf[3]
    out(f"   BMI->HF under the zero-overlap slope: b_EAS {zr_bmihf[0]['b_eas']:.3f}, expected {fZ['s']*zr_bmihf[0]['b_eur_use']:.3f}, "
        f"z_abs {zz:+.3f}; phi-scaled z {zz/math.sqrt(fZ['phi']):+.3f} (P {2*stats.norm.sf(abs(zz/math.sqrt(fZ['phi']))):.3f})")
    out("")
    out("COMPARISON of the two slopes (both fitted with the same weights, definition and units):")
    out(f"   {LABEL}: {fN['s']:.3f} (SE {fN['se_s']:.3f}), phi {fN['phi']:.2f}, K {fN['K']}")
    out(f"   zero-overlap family               : {fZ['s']:.3f} (SE {fZ['se_s']:.3f}), phi {fZ['phi']:.2f}, K {fZ['K']}")
    out("   Neither slope fits its family (phi >> 1); each is an average over heterogeneous edges, not a scale.")

    # ------------------------------------------------------------------ write files
    fam_cols = ["exposure", "outcome", "source", "magnitude_eligible", "sbp_converted", "b_eur_used", "se_eur_used",
                "b_eas", "se_eas", "z", "p_int", "fdr", "sign_concordant", "family_size", "bonferroni_threshold"]
    # the full family (with sign-only rows) for the v48 file: reuse step 60's z/FDR logic
    allrows = cur
    elig = [r for r in allrows if r["magnitude_eligible"]]
    sign_only = [r for r in allrows if not r["magnitude_eligible"]]
    for r in elig:
        r["z"], r["p_int"] = z_p(r["b_eur_use"], r["se_eur_use"], r["b_eas"], r["se_eas"])
    ps = [r["p_int"] for r in elig]
    n = len(ps)
    order = sorted(range(n), key=lambda i: ps[i])
    adj, prev = [0.0] * n, 1.0
    for rank, i in enumerate(reversed(order), start=1):
        kk = n - rank + 1
        prev = min(prev, ps[i] * n / kk)
        adj[i] = prev
    for r, a in zip(elig, adj):
        r["fdr"] = a
    for r in sign_only:
        r["z"] = r["p_int"] = r["fdr"] = float("nan")
        r["sign_concordant"] = (r["b_eur"] > 0) == (r["b_eas"] > 0)
    K = len(elig)
    BONF = 0.05 / K
    with io.open(os.path.join(V48, "ancestry_interaction_family_v48.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(fam_cols)
        for r in sorted(allrows, key=lambda x: (not x["magnitude_eligible"], x["exposure"], x["outcome"])):
            w.writerow([r["exposure"], r["outcome"], r["source"], r["magnitude_eligible"], r["converted"],
                        f"{r['b_eur_use']:.6f}", f"{r['se_eur_use']:.6f}", f"{r['b_eas']:.6f}", f"{r['se_eas']:.6f}",
                        "" if r["z"] != r["z"] else f"{r['z']:.4f}",
                        "" if r["p_int"] != r["p_int"] else f"{r['p_int']:.6e}",
                        "" if r["fdr"] != r["fdr"] else f"{r['fdr']:.6e}", r.get("sign_concordant", ""), K,
                        f"{BONF:.6e}"])

    def write_scale(path, f, family_label):
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["exposure", "outcome", "b_eur_used", "se_eur_used", "b_eas", "se_eas", "z_raw", "p_raw",
                        "z_absorbed", "p_absorbed", "sig_raw", "sig_absorbed", "global_slope", "family_size",
                        "bonferroni", "family"])
            for r, zr, pr, za, pa in sorted(f["rows"], key=lambda x: x[2]):
                w.writerow([r["exposure"], r["outcome"], f"{r['b_eur_use']:.6f}", f"{r['se_eur_use']:.6f}",
                            f"{r['b_eas']:.6f}", f"{r['se_eas']:.6f}", f"{zr:.4f}", f"{pr:.6e}", f"{za:.4f}",
                            f"{pa:.6e}", pr < f["bonf"], pa < f["bonf"], f"{f['s']:.6f}", f["K"],
                            f"{f['bonf']:.6e}", family_label])
    write_scale(os.path.join(V48, "interaction_global_scale_v48.csv"), fN, LABEL)
    write_scale(os.path.join(V48, "interaction_global_scale_v48_zero_overlap.csv"), fZ,
                "zero-overlap family (BBJ instruments -> TPMI outcome)")
    with io.open(os.path.join(V48, "interaction_global_scale_v48_diff.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(diff_rows[0].keys()))
        w.writeheader()
        w.writerows(sorted(diff_rows, key=lambda d: (not d["inputs_changed"], d["exposure"], d["outcome"])))

    summary = dict(label=LABEL, ka_a_family_rebuild_cell_diffs=len(bad), ka_b_reproduces_shipped=ka_b,
                   shipped=dict(K=fB["K"], slope=fB["s"], se=fB["se_s"], phi=fB["phi"], chi2=fB["chi2"], fitP=fB["fitP"],
                                n_raw=fB["n_raw"], n_abs=fB["n_abs"]),
                   current=dict(K=fN["K"], slope=fN["s"], se=fN["se_s"], phi=fN["phi"], chi2=fN["chi2"], fitP=fN["fitP"],
                                n_raw=fN["n_raw"], n_abs=fN["n_abs"], n_abs_nominal=fN["n_abs_nom"]),
                   zero_overlap=dict(K=fZ["K"], slope=fZ["s"], se=fZ["se_s"], phi=fZ["phi"], chi2=fZ["chi2"],
                                     fitP=fZ["fitP"], n_raw=fZ["n_raw"], n_abs=fZ["n_abs"], skipped=skipped),
                   changed_input_rows=[d["exposure"] + "->" + d["outcome"] for d in changed_inputs],
                   changed_status_rows=[d["exposure"] + "->" + d["outcome"] for d in changed_sig])
    json.dump(summary, io.open(os.path.join(V48, "interaction_global_scale_v48.json"), "w", encoding="utf-8"),
              indent=2, default=float)
    io.open(os.path.join(V48, "interaction_global_scale_v48.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")

    # ------------------------------------------------------------------ self-checks
    print("\n--- SELF-CHECKS ---")
    checks = [
        ("KA-B: shipped slope reproduced from the shipped family", ka_b),
        ("family size unchanged (67) and equal in the three files", fN["K"] == fB["K"] == len(shipped_scale) == 67),
        ("renal rows come from the primary-estimator files (SBP->CKD EUR b x19.3 = 0.2808)",
         abs([r for r in fam if (r['exposure'], r['outcome']) == ('SBP', 'CKD')][0]['b_eur_use'] - 0.280768) < 1e-5),
        ("exactly the two renal rows differ in INPUT estimates, if KA-A passed",
         (not ka_a_ok) or sorted(d['exposure'] + '->' + d['outcome'] for d in changed_inputs) == ['BMI->CKD', 'SBP->CKD']),
        ("all slopes finite and positive", all(math.isfinite(x) and x > 0 for x in (fB['s'], fN['s'], fZ['s']))),
        ("zero-overlap family has 38 edges (the number in the plan)", fZ["K"] == 38),
    ]
    ok = True
    for name, cond in checks:
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
        ok &= bool(cond)
    print(f"ALL CHECKS PASS: {ok}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
