# -*- coding: utf-8 -*-
"""Step 61b: CORRECTS the reading of step 61, and writes the margin table for the whole staging graph.

Step 61 swept prevalence over clinically plausible grids for every binary-involving staging edge and
reported zero direction flips. On its own that result is close to VACUOUS: in
TwoSampleMR::get_r_from_lor, prevalence enters only through get_population_allele_frequency (a small
nudge to the allele frequency); it does not enter the residual-variance term. Step 61 measures how
small the nudge is on each edge's own SNPs (results/steiger_prevalence_40x.csv): a 40-fold prevalence
range moves a binary side's summed r^2 by a few percent at most, and the grids actually swept move it
by less. Both figures are derived and printed at run time. So a prevalence-driven direction flip is
only possible where the two sides' r^2 are within a few percent of each other, and "zero flips" says
almost nothing about robustness by itself.

The informative quantity is the MARGIN: how far each edge sits from the flip boundary
r2_exposure == r2_outcome. This script computes it from step 61's output for the edges with a binary
endpoint, then appends step 61c's continuous-to-continuous rows (prevalence-invariant), so that
results/steiger_margin.csv covers every staging-graph edge. The merge is scripted and the coverage is
asserted against figures/data/fig1_edges.csv (2026-09-28); booleans are written as TRUE/FALSE
whichever step produced the row.

It also records a separate limitation: step 61 reads fig1_edges.csv, i.e. edges ALREADY admitted to
the staging graph (which 07_staging.py filtered on steiger_correct == TRUE), so it is one-sided - it
can only find false positives, never edges the liability scale would ADMIT that the quantitative gate
rejected.

In : results/steiger_prevalence_sweep.csv, results/steiger_prevalence_40x.csv (step 61),
     results/steiger_margin_continuous.csv (step 61c), results/steiger_lor.csv (step 10a),
     results/forward_local_edges.csv, figures/data/fig1_edges.csv
Out: results/steiger_margin.{txt,csv}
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

import csv, io, os, collections, statistics, math

BASE = P4_BASE
RES = os.path.join(BASE, "results")
FIG = os.path.join(BASE, "figures", "data")
FRAGILE = 1.5
FIELDS = ["exposure", "outcome", "cross", "direction", "r2_exp", "r2_out", "margin",
          "margin_lo", "margin_hi", "fragile"]


def read(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def tf(v):
    """One boolean spelling for the merged table: the sweep carries True/False, R writes TRUE/FALSE."""
    s = str(v).strip().upper()
    assert s in ("TRUE", "FALSE"), f"not a boolean: {v!r}"
    return s


def main():
    rows = read(os.path.join(RES, "steiger_prevalence_sweep.csv"))
    move40 = read(os.path.join(RES, "steiger_prevalence_40x.csv"))
    cont = read(os.path.join(RES, "steiger_margin_continuous.csv"))
    graph = read(os.path.join(FIG, "fig1_edges.csv"))
    net = read(os.path.join(RES, "forward_local_edges.csv"))
    lor = {(r["exposure"], r["outcome"]): r for r in read(os.path.join(RES, "steiger_lor.csv"))}

    by_edge = collections.defaultdict(list)
    for r in rows:
        by_edge[(r["exposure"], r["outcome"])].append(r)

    # How far prevalence moves a binary side's summed r^2: over the grids actually swept (from the
    # sweep itself) and over a 40-fold range (step 61's per-side measurement).
    grid_move = []
    for (e, o), rs in by_edge.items():
        for col, side in (("r2_exp", "exposure"), ("r2_out", "outcome")):
            v = [float(r[col]) for r in rs]
            grid_move.append((max(v) / min(v) - 1, f"{e}->{o} {side} side"))
    gmax = max(grid_move)
    m40 = max(move40, key=lambda r: abs(float(r["rel_change"])))
    m40_pct = 100 * abs(float(m40["rel_change"]))
    m40_lbl = f"{m40['exposure']}->{m40['outcome']} {m40['side']} side"
    # (2026-09-28) Both "at most" figures are upper bounds, so each maximum is rounded UP to the printed
    # decimal: rounded to nearest, 4.611% printed as "at most 4.6%" and 0.830% as "at most 0.8%", bounds
    # below the maxima they state. The rule is the S20 caption's (build_supp_tables.py).
    def up1(pct):
        return math.ceil(round(10 * pct, 6)) / 10
    gmax_up, m40_up = up1(100 * gmax[0]), up1(m40_pct)
    m40_med = 100 * statistics.median(float(r["rel_change"]) for r in move40)

    out_rows, L = [], []
    def out(s=""):
        L.append(s); print(s, flush=True)

    out("=== Steiger direction MARGIN for every staging-graph edge (corrects the reading of step 61) ===")
    out("")
    n_flip = sum(len({r["correct_dir"] for r in rs}) > 1 for rs in by_edge.values())
    n_wrong = sum(r["correct_dir"] != "TRUE" for r in rows)
    out(f"Step 61 found {n_flip} edge(s) whose direction call flips, and {n_wrong} wrong-direction call(s), "
        f"across {len(rows)}")
    out("edge x prevalence combinations. That test is")
    out("near-vacuous on its own: prevalence enters get_r_from_lor only through the allele-frequency")
    out(f"conversion. Across the grids actually swept it moves a binary side's summed r^2 by at most "
        f"{gmax_up:.1f}%")
    out(f"({gmax[1]}); a 40-FOLD range (0.01 vs 0.40) moves it by at most {m40_up:.1f}% ({m40_lbl};")
    out(f"median {m40_med:.1f}% over {len(move40)} binary sides). What matters is the MARGIN below.")
    out("")
    out("margin = r2_exposure / r2_outcome at base prevalence. Steiger calls the direction correct when")
    out(f"this exceeds 1. A margin of 1.05 is fragile; a margin of 10 is not. Fragile here = margin < {FRAGILE}.")
    out("")
    out(f"Edges with a binary endpoint (step 61; {len(by_edge)} edges):")
    out(f"{'edge':16s} {'cross':6s} {'r2_exp':>11s} {'r2_out':>11s} {'margin':>9s}  {'grid range of margin':>24s}")
    for (e, o), rs in sorted(by_edge.items()):
        base = next((r for r in rs if r["at_base"] == "TRUE"), rs[0])
        rx, ry = float(base["r2_exp"]), float(base["r2_out"])
        margin = rx / ry if ry else float("inf")
        margins = [float(r["r2_exp"]) / float(r["r2_out"]) for r in rs if float(r["r2_out"])]
        lo, hi = min(margins), max(margins)
        out(f"{e+'->'+o:16s} {tf(base['cross']):6s} {rx:11.6f} {ry:11.6f} {margin:9.2f}  "
            f"{f'[{lo:.2f}, {hi:.2f}]':>24s}")
        out_rows.append(dict(exposure=e, outcome=o, cross=tf(base["cross"]), direction=base["direction"],
                             r2_exp=rx, r2_out=ry, margin=round(margin, 4),
                             margin_lo=round(lo, 4), margin_hi=round(hi, 4),
                             fragile=tf(margin < FRAGILE)))
    n_bin = len(out_rows)

    # Step 61c's continuous-to-continuous rows, appended on the shared columns. Values are carried as
    # step 61c wrote them; only the boolean spelling is normalised.
    out("")
    out(f"Continuous-to-continuous edges (step 61c; {len(cont)} edges; prevalence-invariant, "
        f"so low = margin = high):")
    out(f"{'edge':16s} {'cross':6s} {'r2_exp':>11s} {'r2_out':>11s} {'margin':>9s}")
    for r in sorted(cont, key=lambda r: (r["exposure"], r["outcome"])):
        assert tf(r["prevalence_invariant"]) == "TRUE" and r["margin_lo"] == r["margin"] == r["margin_hi"], r
        out(f"{r['exposure']+'->'+r['outcome']:16s} {tf(r['cross']):6s} {float(r['r2_exp']):11.6f} "
            f"{float(r['r2_out']):11.6f} {float(r['margin']):9.2f}")
    for r in cont:
        out_rows.append({k: (tf(r[k]) if k in ("cross", "fragile") else r[k]) for k in FIELDS})

    # The table must cover exactly the staging graph: every edge once, nothing else.
    keys = [(r["exposure"], r["outcome"]) for r in out_rows]
    gkeys = {(r["exp"], r["out"]) for r in graph}
    assert len(keys) == len(set(keys)), "an edge appears twice in the margin table"
    assert set(keys) == gkeys, (f"margin table covers {len(set(keys) & gkeys)} of {len(gkeys)} staging "
                                f"edges; missing {sorted(gkeys - set(keys))}, extra {sorted(set(keys) - gkeys)}")
    for r in out_rows:
        assert r["fragile"] == tf(float(r["margin"]) < FRAGILE), r

    def smallest(rs):
        m = min(rs, key=lambda r: float(r["margin"]))
        return f"{m['exposure']}->{m['outcome']} at {float(m['margin']):.2f}x"

    def fragile(rs):
        f = [r for r in rs if r["fragile"] == "TRUE"]
        return f"{len(f)}" + (" - " + ", ".join(f"{r['exposure']}->{r['outcome']} {float(r['margin']):.2f}x "
                                                 f"({'cross-stage' if r['cross'] == 'TRUE' else 'intra-stage'})"
                                                 for r in sorted(f, key=lambda r: float(r["margin"])))
                              if f else "")

    binr, contr = out_rows[:n_bin], out_rows[n_bin:]
    crossr = [r for r in out_rows if r["cross"] == "TRUE"]
    out("")
    out(f"Edges with a binary endpoint ({len(binr)}):")
    out(f"  smallest margin: {smallest(binr)}")
    out(f"  margin < {FRAGILE}: {fragile(binr)}")
    out(f"Continuous-to-continuous edges ({len(contr)}):")
    out(f"  smallest margin: {smallest(contr)}")
    out(f"  margin < {FRAGILE}: {fragile(contr)}")
    out(f"Whole staging graph ({len(out_rows)} edges):")
    out(f"  smallest margin: {smallest(out_rows)}")
    out(f"  smallest cross-stage margin ({len(crossr)} cross-stage edges): {smallest(crossr)}")
    out(f"  margin < {FRAGILE}: {fragile(out_rows)}")

    # The limitation below names the edges it concerns, derived from the network table.
    bonf = 0.05 / len(net)
    rejected = [(r["exposure"], r["outcome"]) for r in net
                if float(r["ivw_p"]) < bonf and str(r["steiger_correct"]).upper() == "FALSE"]
    in_lor = [f"{e}->{o} (liability scale, step 10a: correct direction {tf(lor[(e, o)]['correct_dir'])})"
              for e, o in rejected if (e, o) in lor]
    out("")
    out("READ:")
    out("- The defensible claim is NOT 'we swept prevalence and nothing flipped'. It is that the")
    out(f"  liability-scale direction calls sit far from the flip boundary: among the {len(binr)} edges with a")
    out(f"  binary endpoint, the only edges prevalence can reach, the smallest margin is "
        f"{min(float(r['margin']) for r in binr):.2f}x,")
    out(f"  whereas a 40-fold prevalence range moves a binary side's summed r^2 by at most {m40_up:.1f}%.")
    out("  Prevalence mis-specification cannot reach that boundary.")
    out(f"- The {len(contr)} continuous-to-continuous edges cannot move with prevalence. They hold the smallest")
    out(f"  margins in the graph ({smallest(contr)}); {sum(r['fragile'] == 'TRUE' for r in contr)} sit below "
        f"{FRAGILE}x, of which {sum(r['fragile'] == 'TRUE' and r['cross'] == 'TRUE' for r in contr)} "
        f"cross-stage.")
    out("- LIMITATION of this table: it covers only edges ALREADY in the staging graph, which were")
    out("  filtered on the QUANTITATIVE Steiger gate, so it cannot detect an edge the liability scale")
    out("  would ADMIT that the quantitative gate rejected. That needs the liability computation on the")
    out(f"  {len(rejected)} Bonferroni-significant network edges the quantitative gate called Steiger-FALSE:")
    out(f"  {', '.join(f'{e}->{o}' for e, o in rejected)}.")
    if in_lor:
        out(f"  Already computed: {'; '.join(in_lor)}.")
    out("  Step 61d computes it for every network edge with a binary side, with and without the P floor")
    out("  (results/steiger_network_liability.csv; summary in results/steiger_margin_exact.txt, D and E).")

    io.open(os.path.join(RES, "steiger_margin.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    with io.open(os.path.join(RES, "steiger_margin.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader(); w.writerows(out_rows)
    print(f"\nwrote results/steiger_margin.{{txt,csv}} ({len(out_rows)} rows: {n_bin} from step 61, "
          f"{len(contr)} from step 61c)")


if __name__ == "__main__":
    main()
