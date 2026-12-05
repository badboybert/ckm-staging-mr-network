"""97_sbp_unadj_null_rate.py -- SBP-source sensitivity analysis (Paper 4, v4.8): the per-column null rate.

Spec: results/v48/sbp_unadj_PRESPEC.txt (frozen 2026-11-10), "Design" bullet "Coverage": "Rows lost and the per-column null
rate are reported." Script 95 reports the rows lost (sbp_unadj_screen.csv); no other output reported the null rate.
This script reads the three instrument files that 93 wrote and writes the share of missing
values in every column, per source. It reads no association it has not already been given and fits nothing.
Missing = empty cell, NA/NaN, or a placeholder token (NA, NaN, ., -, NULL, #N/A, TBD, None), case-insensitive.
Spec provenance: lib_spec.start() with the analysis's own ledger, as 93-96.
Out: results/v48/sbp_unadj_null_rate.csv (refuses to overwrite).
Run: python -X utf8 97_sbp_unadj_null_rate.py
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

import csv, os, sys

BASE = P4_BASE
sys.path.insert(0, os.path.join(BASE, "scripts"))
os.environ["CKM_SPEC_LEDGER"] = os.path.join(BASE, "results/v48/logs/spec_provenance_sbp_unadj.jsonl")
import lib_spec  # noqa: E402

SPEC = "results/v48/sbp_unadj_PRESPEC.txt"
WORK = os.path.join(BASE, "results/v48/sbp_unadj_work")
OUT = os.path.join(BASE, "results/v48/sbp_unadj_null_rate.csv")
COLS = ["SNP", "CHR", "BP", "A1", "A2", "beta", "se", "z", "p", "eaf_A1"]
TOKENS = {"", "na", "nan", ".", "-", "null", "#n/a", "tbd", "none"}
N_EXPECTED = 595

lib_spec.start(__file__, [SPEC], outputs=["results/v48/sbp_unadj_null_rate.csv"])
if os.path.exists(OUT):
    sys.exit(f"STOP: {OUT} exists; this script does not overwrite")

rows_out = []
for src in ("A", "B", "C"):
    path = os.path.join(WORK, f"instr_{src}.tsv")
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
        missing_cols = [c for c in COLS if c not in rd.fieldnames]
        assert not missing_cols, (src, "columns missing from the instrument file", missing_cols)
        rows = list(rd)
    assert len(rows) == N_EXPECTED, (src, len(rows), "rows; expected", N_EXPECTED)
    assert len({r["SNP"] for r in rows}) == N_EXPECTED, (src, "duplicate SNP rows")
    for c in COLS:
        n_null = sum(1 for r in rows if (r[c] or "").strip().lower() in TOKENS)
        rows_out.append({"source": src, "column": c, "n_rows": len(rows), "n_missing": n_null,
                         "null_rate": f"{n_null / len(rows):.4f}"})
    # liveness: the reader must recover a value known to be present (the first row's SNP is an rsID)
    assert rows[0]["SNP"].startswith("rs"), (src, "first SNP is not an rsID; the reader is blind")

tmp = OUT + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["source", "column", "n_rows", "n_missing", "null_rate"])
    w.writeheader()
    w.writerows(rows_out)
os.replace(tmp, OUT)
tot = sum(r["n_missing"] for r in rows_out)
print(f"wrote {OUT}: {len(rows_out)} rows (3 sources x {len(COLS)} columns); missing values in total: {tot}")
