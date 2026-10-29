# -*- coding: utf-8 -*-
"""Step 85b (v4.8, A2 task E-data item 3): assemble results/v48/forward_local_edges_v48.csv from the reconstructed
weighted-median draws written by 85_wm_egfr_v48.R. Specification: results/v48/forward_local_edges_wm_SPEC.txt.

Only wm_b and wm_p of the four exact-zero rows (BMI, HbA1c, HDL, T2D -> eGFR) change; the script asserts that every
other byte of the shipped file is identical. Also writes the sensitivity table for all eGFR-outcome edges.

2026-10-21 (v4.8 A2f): the four cells are NOT written as reconstructed estimates any more. The reconstruction is a median over
random sign draws of a quantity whose sign is not identifiable in the source (4-decimal rounding), so a value such as 1.56e-05 / P 0.986
printed in the shipped schema would read as an estimate. wm_b and wm_p of those four rows are NA, and a last column `wm_note`
carries "rounded source; sign not identifiable" on them (empty on every other row). The shipped file has no wm_se column, so none
is written. The reconstructed medians, ranges and sign shares stay in forward_local_edges_v48_wm_detail.csv/.txt, labelled recon_*.
Every other cell of the 132 rows is asserted equal to the shipped file, and every unchanged row byte-equal to its shipped line plus
the empty note field.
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

import csv, io, os, json, math
import numpy as np
from scipy import stats

BASE = P4_BASE
RES = os.path.join(BASE, "results"); V48 = os.path.join(RES, "v48")
SHIP = os.path.join(RES, "forward_local_edges.csv")
TARGET = ["BMI", "HbA1c", "HDL", "T2D"]
K_TARGET, K_SENS = 200, 40
NOTE_COL, NOTE_TXT = "wm_note", "rounded source; sign not identifiable"      # 2026-10-21 (v4.8 A2f)


def die(m):
    raise SystemExit("FATAL: " + m)


def split_raw(line):
    """Split one CSV line on commas outside double quotes, keeping the raw tokens."""
    toks, cur, inq = [], [], False
    for ch in line:
        if ch == '"':
            inq = not inq
            cur.append(ch)
        elif ch == "," and not inq:
            toks.append("".join(cur)); cur = []
        else:
            cur.append(ch)
    toks.append("".join(cur))
    return toks


def main():
    import re
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/forward_local_edges_wm_SPEC.txt"], outputs=["results/v48/forward_local_edges_v48.csv", "results/v48/forward_local_edges_v48_wm_detail.csv", "results/v48/forward_local_edges_v48_wm_detail.txt"], log=None)
    raw = open(SHIP, "rb").read()
    text = raw.decode("utf-8")
    # the shipped file has MIXED line endings (CRLF and LF); keep each line's own ending
    parts = [m for m in re.findall(r"[^\r\n]*(?:\r\n|\n|\r|$)", text) if m != ""]
    bodies = [re.sub(r"(\r\n|\n|\r)$", "", x) for x in parts]
    ends = [x[len(y):] for x, y in zip(parts, bodies)]
    assert "".join(y + e for y, e in zip(bodies, ends)) == text
    lines = bodies
    header = next(csv.reader([lines[0]]))
    iexp, iout, iwb, iwp, iivw = (header.index(c) for c in ("exposure", "outcome", "wm_b", "wm_p", "ivw_b"))
    d = __import__("pandas").read_csv(os.path.join(V48, "logs", "wm_draws.csv"))
    if d.empty:
        die("no draws")
    # completeness: every edge has its full set of draws, no duplicates
    for e, g in d.groupby("exposure"):
        want = K_TARGET if e in TARGET else K_SENS
        if len(g) != want or g.draw.nunique() != want:
            die(f"edge {e}: {len(g)} draws, expected {want}")
    summ = {}
    for e, g in d.groupby("exposure"):
        b, se = g.wm_b.to_numpy(), g.wm_se.to_numpy()
        bm, sm = float(np.median(b)), float(np.median(se))
        summ[e] = dict(n_draws=len(g), n_zero_betas=int(g.n_zero.iloc[0]), recon_wm_b=bm, recon_wm_se=sm,
                       recon_wm_p=float(2 * stats.norm.sf(abs(bm / sm))), wm_b_lo=float(np.percentile(b, 2.5)),
                       wm_b_hi=float(np.percentile(b, 97.5)), share_positive=float(np.mean(b > 0)),
                       recon_ivw_b=float(g.ivw_b.median()), nboot=int(g.nboot.iloc[0]))
    out_lines, changed = [], []
    for i, ln in enumerate(lines):
        if i == 0:
            out_lines.append(ln + f',"{NOTE_COL}"'); continue
        f = next(csv.reader([ln]))
        if f[iout] == "eGFR" and f[iexp] in TARGET:
            if not (float(f[iwb]) == 0.0 and float(f[iwp]) == 1.0):
                die(f"row {i+1} is not an exact-zero row")
            s = summ[f[iexp]]
            toks = split_raw(ln)
            if len(toks) != len(header):
                die("raw tokenisation mismatch")
            # 2026-10-21 (v4.8 A2f): NA, not the reconstructed median (see the docstring); s[] still feeds the detail table
            toks[iwb] = "NA"; toks[iwp] = "NA"
            out_lines.append(",".join(toks) + f',"{NOTE_TXT}"')
            changed.append((i + 1, f[iexp]))
        else:
            out_lines.append(ln + ',""')
    if sorted(c[1] for c in changed) != sorted(TARGET):
        die(f"changed rows {changed}")
    new_text = "".join(y + e for y, e in zip(out_lines, ends))
    out_path = os.path.join(V48, "forward_local_edges_v48.csv")
    open(out_path, "wb").write(new_text.encode("utf-8"))

    # ---- assertion: everything else identical (byte level for unchanged lines, cell level for changed ones)
    new_raw = open(out_path, "rb").read()
    new_text2 = new_raw.decode("utf-8")
    parts2 = [m for m in re.findall(r"[^\r\n]*(?:\r\n|\n|\r|$)", new_text2) if m != ""]
    new_lines = [re.sub(r"(\r\n|\n|\r)$", "", x) for x in parts2]
    ends2 = [x[len(y):] for x, y in zip(parts2, new_lines)]
    assert ends2 == ends, "line endings changed"
    assert len(new_lines) == len(lines)
    ndiff_cells = 0
    n_flagged = 0
    for i, (a, b) in enumerate(zip(lines, new_lines)):
        if i == 0:
            assert b == a + f',"{NOTE_COL}"', "header changed other than by the added note column"
            continue
        if b == a + ',""':
            continue                                    # shipped line, byte for byte, plus an empty note
        fa, fb = next(csv.reader([a])), next(csv.reader([b]))
        assert len(fb) == len(fa) + 1 and fb[-1] == NOTE_TXT, f"row {i+1}: not a flagged row"
        n_flagged += 1
        for j, (x, y) in enumerate(zip(fa, fb[:-1])):
            if x != y:
                assert j in (iwb, iwp) and (i + 1) in [c[0] for c in changed], f"unexpected diff row {i+1} col {header[j]}"
                assert y == "NA", f"row {i+1} col {header[j]}: {y!r} is not NA"
                ndiff_cells += 1
    assert ndiff_cells == 8, ndiff_cells
    assert n_flagged == len(TARGET) == 4, n_flagged
    assert next(csv.reader([new_lines[0]]))[:-1] == header and next(csv.reader([new_lines[0]]))[-1] == NOTE_COL
    print(f"forward_local_edges_v48.csv written; rows changed {changed}; cells changed {ndiff_cells} (only wm_b, wm_p, now NA); {n_flagged} rows flagged in {NOTE_COL}")

    # ---- sensitivity / detail table for every eGFR-outcome edge
    ship_rows = {(r["exposure"], r["outcome"]): r for r in csv.DictReader(io.open(SHIP, encoding="utf-8"))}
    detail = []
    for e, s in sorted(summ.items()):
        r = ship_rows[(e, "eGFR")]
        detail.append(dict(exposure=e, outcome="eGFR", target_exact_zero_row=e in TARGET,
                           shipped_wm_b=float(r["wm_b"]), shipped_wm_p=float(r["wm_p"]), shipped_ivw_b=float(r["ivw_b"]),
                           shipped_ivw_se=float(r["ivw_se"]), **s))
    with io.open(os.path.join(V48, "forward_local_edges_v48_wm_detail.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(detail[0].keys())); w.writeheader(); w.writerows(detail)
    L = ["=== weighted median for X -> eGFR edges: shipped (4-decimal source) vs reconstructed ===",
         f"{'edge':14s} {'zero betas':>10s} {'shipped WM':>11s} {'recon WM (median)':>18s} {'2.5-97.5% over sign draws':>26s} {'SE':>8s} {'P':>6s}  IVW shipped -> recon"]
    for x in detail:
        L.append(f"{x['exposure']+'->eGFR':14s} {x['n_zero_betas']:>10d} {x['shipped_wm_b']:+11.5f} {x['recon_wm_b']:+18.5f} "
                 f"[{x['wm_b_lo']:+.5f},{x['wm_b_hi']:+.5f}] {x['recon_wm_se']:8.5f} {x['recon_wm_p']:6.3f}  "
                 f"{x['shipped_ivw_b']:+.5f} -> {x['recon_ivw_b']:+.5f}" + ("   <- exact-zero row" if x["target_exact_zero_row"] else ""))
    tg = [x for x in detail if x["target_exact_zero_row"]]
    ot = [x for x in detail if not x["target_exact_zero_row"]]
    max_tg_b = max(abs(x["recon_wm_b"]) for x in tg)
    se_rng = (min(x["recon_wm_se"] for x in tg), max(x["recon_wm_se"] for x in tg))
    p_rng = (min(x["recon_wm_p"] for x in tg), max(x["recon_wm_p"] for x in tg))
    max_ot = max(abs(x["recon_wm_b"] - x["shipped_wm_b"]) for x in ot)
    max_ivw = max(abs(x["recon_ivw_b"] - x["shipped_ivw_b"]) / x["shipped_ivw_se"] for x in detail)
    L.append("")
    L.append(f"Reading: the four exact zeros were a tie on a plateau of literal-zero betas in the 4-decimal Stanzick release;")
    L.append(f"reconstructed, the weighted median is close to zero (largest |b| {max_tg_b:.5f}, SE {se_rng[0]:.5f}-{se_rng[1]:.5f},")
    L.append(f"P {p_rng[0]:.2f}-{p_rng[1]:.2f}) and its SIGN cannot be recovered, because P is two-sided and the printed beta is 0 for those")
    L.append(f"variants. The other eGFR-outcome weighted medians move by at most {max_ot:.5f}; no IVW estimate moves by more than")
    L.append(f"{max_ivw:.2f} of its standard error.")
    io.open(os.path.join(V48, "forward_local_edges_v48_wm_detail.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
