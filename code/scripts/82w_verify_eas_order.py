"""82w order check: prespec sha256 vs G0_LOG pin; prespec mtime vs every file under results/v48, data/mvmr_eas and
the step-2/3 scripts (82*, lib_mvmr_eas.py). Excludes this independent checker's own verify_82w folders and 82w scripts."""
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
import os, hashlib, json, datetime, re, glob
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/mvmr_eas_hf_PRESPEC.txt"], outputs=["results/v48/verify_82w/order_check.json"], log=None)
ROOT = P4_ROOT
B = ROOT + "/independent_build"
PRE = B + "/results/v48/mvmr_eas_hf_PRESPEC.txt"
sha = hashlib.sha256(open(PRE, "rb").read()).hexdigest()
log = open(ROOT + "/v4.8_planning/G0_LOG.md", encoding="utf-8").read()
pinned = re.search(r"sha256: `([0-9a-f]{64})`", log).group(1)
st = os.stat(PRE)
pm = st.st_mtime_ns
files = []
for top in (B + "/results/v48", B + "/data/mvmr_eas"):
    for dp, dn, fn in os.walk(top):
        if "verify_82w" in dp.replace("\\", "/"):
            continue
        for f in fn:
            files.append(os.path.join(dp, f).replace("\\", "/"))
files += [p.replace("\\", "/") for p in glob.glob(B + "/scripts/82*") if "82w_" not in p]
files += [B + "/scripts/lib_mvmr_eas.py"]
files = [f for f in files if os.path.abspath(f) != os.path.abspath(PRE)]
before = []
for f in files:
    m = os.stat(f).st_mtime_ns
    if m <= pm:
        before.append((f, datetime.datetime.fromtimestamp(m / 1e9).isoformat()))
mts = sorted((os.stat(f).st_mtime_ns, f) for f in files)
out = dict(prespec_sha256=sha, pinned_sha256=pinned, sha_match=sha == pinned,
           prespec_mtime=datetime.datetime.fromtimestamp(pm / 1e9).isoformat(timespec="microseconds"),
           n_files_checked=len(files), n_predating=len(before), predating=before,
           earliest_other=(datetime.datetime.fromtimestamp(mts[0][0] / 1e9).isoformat(), mts[0][1]),
           latest_other=(datetime.datetime.fromtimestamp(mts[-1][0] / 1e9).isoformat(), mts[-1][1]))
if len(files) < 50:
    raise SystemExit("too few files enumerated: scope failure")
json.dump(out, open(B + "/results/v48/verify_82w/order_check.json", "w"), indent=1)
print(json.dumps(out, indent=1)[:3000])
