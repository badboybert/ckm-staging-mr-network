"""94d: label fixes after the independent check on the 10k MR-PRESSO rerun.
No estimate changes. Edits only text/label cells; saves a byte copy first; asserts every other cell is unchanged.
  M2  HF->AF label wording: 'driven by AF loci' -> 'inflated by AF loci; not evidence that HF causes AF';
      'HF instruments filtered for AF association' -> 'HF instruments, AF genome-wide/Steiger filter'.
  m2  new column presso64_superseded flags the 1,000-draw presso64_* values as superseded by presso10k_*.
  m3  agreement_vs_IVW: the 4 'differs (both near zero)' cells revert to the prespecified rule value ('differs');
      the +/-0.01 band is not adopted (A4.3f).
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

import hashlib, shutil, sys
from pathlib import Path
import pandas as pd

D = Path(__file__).resolve().parent.parent / "results" / "v48" / "mech1221"
REPL = [("unfiltered; driven by AF loci", "unfiltered; inflated by AF loci, not evidence that HF causes AF"),
        ("HF instruments filtered for AF association", "HF instruments, AF genome-wide/Steiger filter (not evidence that HF causes AF)")]

def md5(p): return hashlib.md5(p.read_bytes()).hexdigest()

def fix(name, extra):
    p = D / name
    bak = D / name.replace(".csv", "_pre94d.csv")
    if bak.exists():
        sys.exit(f"refuse: {bak.name} exists (94d already ran)")
    shutil.copy2(p, bak)
    old = pd.read_csv(p, dtype=str, keep_default_na=False)
    new = old.copy()
    n = 0
    for old_s, new_s in REPL:
        hit = new["label"].str.contains(old_s, regex=False)
        n += int(hit.sum())
        new.loc[hit, "label"] = new.loc[hit, "label"].str.replace(old_s, new_s, regex=False)
    extra(new)
    # assert only intended cells changed
    assert list(new.columns[:len(old.columns)]) == list(old.columns)
    for c in old.columns:
        diff = old[c] != new[c]
        if c == "label":
            assert diff.sum() == n, (c, diff.sum(), n)
        elif c == "agreement_vs_IVW":
            assert (old.loc[diff, c] == "differs (both near zero)").all() and (new.loc[diff, c] == "differs").all()
        else:
            assert not diff.any(), c
    new.to_csv(p, index=False)
    print(name, "label cells changed:", n, "md5", md5(p))
    return n

def extra_supp(df):
    m = df["agreement_vs_IVW"] == "differs (both near zero)"
    assert m.sum() == 4, m.sum()
    assert (df.loc[m, "agreement_vs_IVW_run1"] == "differs").all()
    df.loc[m, "agreement_vs_IVW"] = "differs"
    assert "presso64_superseded" not in df.columns
    df["presso64_superseded"] = "superseded by presso10k_* (1,000 draws Monte-Carlo coarse; kept for audit)"

n1 = fix("S_supp_checks.csv", extra_supp)
n2 = fix("S_hfaf_filter.csv", lambda df: None)
assert n1 >= 2 and n2 >= 1
for f in ["S_supp_checks.csv", "S_hfaf_filter.csv"]:
    t = (D / f).read_text(encoding="utf-8")
    assert "driven by AF loci" not in t and "filtered for AF association" not in t
    assert "not evidence that HF causes AF" in t
print("ok")
