# -*- coding: utf-8 -*-
"""Verify the public deposit at `paper 4/repo/` — independently of the script that built it.

The build script's own assertions prove that IT thinks the deposit is sound. This one reads the
deposit as an outsider would: nothing is imported from build_repo.py, every expectation is
re-derived from the shipped submission package or from the manuscript's canonical facts, and the
load-bearing check is not a string scan but an actual RENDER — a figure is regenerated from the
deposit alone, with the working tree's absolute paths gone, and its output compared to the shipped
figure. A deposit that passes a grep and cannot run is the failure mode this exists to catch.

Run:  PYTHONIOENCODING=utf-8 python scripts/verify_repo.py
      python scripts/verify_repo.py --release     (online; after the cited release is published)

--release is a separate, network-dependent check of the PUBLISHED archive and is never part of the
default run. Before the release exists it prints "NOT RUN (pre-release: ...)" and exits 0 having
asserted nothing; once the tag or the Zenodo version exists, every assertion applies and any failure
exits 1. If GitHub rate-limits the requests it prints "NOT RUN (GitHub API rate limit ...)" and exits 2;
set GITHUB_TOKEN to authenticate (sent to GitHub hosts only).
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

import ast, glob, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = P4_ROOT
BASE = os.path.join(ROOT, "independent_build")
# The deposit folder; overridable only so a test can point the checks at a scratch copy (2026-09-28).
REPO = os.environ.get("CKM_REPO_OVERRIDE") or os.path.join(ROOT, "repo")
_bsv = io.open(os.path.join(BASE, "scripts", "build_submission_v1.py"), encoding="utf-8").read()
PKG = os.path.join(ROOT, "submission package " +
                   re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1))
F = json.load(open(os.path.join(BASE, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))
# 2026-12-24 (release v1.3): the eBioMedicine package (v5.0) keeps the workbook in 06_deposit_copy/ and ships no 05_source_data.
# The expected source_data/ set is derived from the build tree with the resolver build_repo.py uses (lib_package), so the
# deposit is compared with the current files both ways (same names, same bytes), not with a copy frozen in a package.
PKG_XLSX = os.path.join(PKG, "06_deposit_copy", "Supplementary_Tables_S1-S26.xlsx")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_package as _LPsd
_SD_EXPECTED, _sd_unres, _sd_ref = _LPsd.resolve_source_files(_LPsd.wanted_source_files(_LPsd.scripts_reading(os.path.join(BASE, "figures"))[0]),
                                                              _LPsd.source_search_dirs(BASE), BASE)

OK, BAD = [], []
def chk(label, cond, detail=""):
    (OK if cond else BAD).append(label)
    print(("  ok   " if cond else "  ✗ FAIL "), label, "" if cond else f" [{detail}]")

def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ==================================== --release (2026-09-28) ====================================
# The manuscript names release <cited_version> of the deposit (manifest/DEPOSIT.json) under the Zenodo
# CONCEPT DOI, which resolves to whatever was released last. Whether that release exists, and holds what
# the statements say it holds, can only be checked online after the authors publish it. This mode does
# that and nothing else.
_RELEASE_FILES = ("code/scripts/80_mvmr_hf_noukb_extract.py", "code/scripts/80b_mvmr_hf_noukb.R",
                  "code/scripts/80c_mediation_noukb.py", "code/scripts/81_cause_cadhf_seed_spread.R",
                  "code/results/mvmr_hf_noukb_PRESPEC.txt", "code/results/mvmr_hf_noukb_DEVIATIONS.txt",
                  # 2026-11-11: release v1.2.6 adds the SBP-source sensitivity analysis (build_repo.py SBP_DOWNLOAD, SBP_STEPS, SBP_WHAT);
                  # the default run checks that every file listed here is in the deposit.
                  "code/scripts/02d_download_sbp_unadj.sh", "code/scripts/93_sbp_unadj_extract.py",
                  "code/scripts/94_sbp_unadj_nullcorr.py", "code/scripts/95_sbp_unadj_models.R", "code/scripts/96_sbp_unadj_bmi_sbp.R",
                  "code/scripts/97_sbp_unadj_null_rate.py", "code/results/v48/sbp_unadj_PRESPEC.txt",
                  "code/results/v48/sbp_unadj_DEVIATIONS.txt", "code/results/v48/spec_provenance_sbp_unadj.jsonl",
                  "code/results/v48/sbp_unadj_screen.csv", "code/results/v48/sbp_unadj_sets.csv",
                  "code/results/v48/sbp_unadj_null_corr_matrices.csv", "code/results/v48/sbp_unadj_null_corr_pairs.csv",
                  "code/results/v48/sbp_unadj_fits.csv", "code/results/v48/sbp_unadj_shift.csv",
                  "code/results/v48/sbp_unadj_cases.csv", "code/results/v48/sbp_unadj_alpha.csv",
                  "code/results/v48/sbp_unadj_egger_qhet.csv", "code/results/v48/sbp_unadj_models_summary.txt",
                  "code/results/v48/sbp_unadj_bmi_sbp.csv", "code/results/v48/sbp_unadj_null_rate.csv")


class RateLimited(Exception):
    """GitHub refused the request for its API rate limit: nothing can be concluded about the release."""


def _http_json(url, raw=False):
    import urllib.error
    import urllib.parse
    import urllib.request
    host = urllib.parse.urlparse(url).hostname or ""
    github = host == "github.com" or host.endswith(".github.com") or host == "raw.githubusercontent.com"
    headers = {"User-Agent": "verify-repo (ckm-staging-mr-network)",
               "Accept": "application/vnd.github+json" if github else "application/json"}
    # An unauthenticated client gets 60 GitHub API calls an hour per address. GITHUB_TOKEN, when set, is
    # sent to GitHub hosts only (2026-09-28).
    if github and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return r.status, (body if raw else json.loads(body.decode("utf-8")))
    except urllib.error.HTTPError as e:
        if github and e.code in (403, 429):
            try:
                _b = e.read().decode("utf-8", errors="replace").lower()
            except Exception:                                          # noqa: BLE001
                _b = ""
            if e.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in _b or e.code == 429:
                raise RateLimited(f"HTTP {e.code} from {host}; X-RateLimit-Remaining="
                                  f"{e.headers.get('X-RateLimit-Remaining')}, reset at epoch "
                                  f"{e.headers.get('X-RateLimit-Reset')}")
        return e.code, None


def contents_sheet_files(xlsx_path):
    """File names the workbook's Contents sheet gives as sources (column C). Handles the shorthand
    'network_eas_meta_fixed.csv / _random.csv' (a suffix sharing the previous file's stem)."""
    import openpyxl
    wb = openpyxl.load_workbook(xlsx_path, read_only=True)
    ws = wb["Contents"]
    names = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        cell = row[2] if len(row) > 2 else None
        if not isinstance(cell, str):
            continue
        prev = None
        for part in [x.strip() for x in cell.split("/")]:
            for tok in re.findall(r"[\w.-]+\.(?:csv|txt|md|py|R|sh)\b", part):
                if tok.startswith("_") and prev:
                    tok = prev.rsplit("_", 1)[0] + tok
                names.append(tok)
                prev = tok
    wb.close()
    return names


def contents_files_absent(named, paths, source_data):
    """The Contents-sheet files the tag does not hold where the deposit puts them, as sorted (name, expected path) pairs.
    A file the package ships in 05_source_data (Additional file 4) is deposited at source_data/<name>, a script at
    code/scripts/<name>, and any other file at code/results/<name>. `source_data` is the set of file names in the PACKAGE's
    05_source_data, so the rule is read from the shipped package, not from build_repo.py.
    2026-10-29 (after release v1.2.5): the rule knew only code/scripts/ and code/results/, so the seven v4.8 source-data files
    the workbook names (deposited at source_data/) read as absent from a tag that holds all 47 named files."""
    def where(n):
        if n in source_data:
            return f"source_data/{n}"
        return f"code/scripts/{n}" if n.endswith((".py", ".R", ".sh")) else f"code/results/{n}"
    # 2026-11-12 (review1112 1b): a results file may also sit in code/results/v48/, where the deposit puts the v4.8 SBP-source tables the
    # Contents sheet now names for S3; a file in neither place is still reported at its code/results/ location.
    def held(n):
        return where(n) in paths or (where(n).startswith("code/results/") and f"code/results/v48/{n}" in paths)
    return sorted({(n, where(n)) for n in named if not held(n)})


def release_check():
    """Exit code: 0 = verified, or NOT RUN because the release does not exist yet; 1 = a check failed or a
    service could not be queried; 2 = NOT RUN because GitHub rate-limited the requests."""
    try:
        return _release_check()
    except RateLimited as exc:
        print("\n" + "=" * 92)
        print(f"NOT RUN (GitHub API rate limit; retry later or set GITHUB_TOKEN): {exc}")
        if OK or BAD:
            print(f"The run stopped part-way ({len(OK)} checks had passed and {len(BAD)} had failed); "
                  f"none of it is a verdict on the release.")
        print("=" * 92)
        return 2


def _release_check():
    dep = json.load(open(os.path.join(BASE, "manifest", "DEPOSIT.json"), encoding="utf-8"))
    # CKM_RELEASE_AS points the check at an EXISTING release, to prove that each assertion runs and can
    # fail; the default is the release the manuscript cites.
    cited = os.environ.get("CKM_RELEASE_AS") or dep["cited_version"]
    m = re.fullmatch(r"https://github\.com/([^/]+)/([^/]+?)/?", dep["repository_url"])
    owner, name = m.group(1), m.group(2)
    rec = dep["concept_doi"].rsplit(".", 1)[1]
    gh = f"https://api.github.com/repos/{owner}/{name}"
    print(f"verify_repo --release: release {cited} of {dep['repository_url']} under Zenodo concept record {rec}\n")
    try:
        st_tag, refs = _http_json(f"{gh}/git/matching-refs/tags/{cited}")
        hits, page = [], 1
        while True:
            st_z, zen = _http_json(f"https://zenodo.org/api/records?q=conceptrecid:{rec}&all_versions=true"
                                   f"&size=25&page={page}")
            if st_z != 200 or not zen:
                raise RuntimeError(f"Zenodo search returned HTTP {st_z}")
            hits += zen["hits"]["hits"]
            if len(hits) >= zen["hits"]["total"] or not zen["hits"]["hits"]:
                break
            page += 1
    except RateLimited:
        raise
    except Exception as exc:                                     # noqa: BLE001
        print(f"  ✗ FAILED: could not query GitHub/Zenodo ({exc}); nothing was checked")
        return 1
    if st_tag != 200 or refs is None:
        print(f"  ✗ FAILED: GitHub tag lookup returned HTTP {st_tag}; nothing was checked")
        return 1
    has_tag = any(r.get("ref") == f"refs/tags/{cited}" for r in refs)
    by_version = {h["metadata"].get("version"): h for h in hits}
    last = [h for h in hits
            if any(v.get("is_last") for v in h["metadata"].get("relations", {}).get("version", []))]
    newest = max(hits, key=lambda h: h["created"]) if hits else None
    if not has_tag and cited not in by_version:
        print("=" * 92)
        print(f"NOT RUN (pre-release: GitHub has no tag {cited}, and the latest Zenodo version under concept "
              f"record {rec} is {newest['metadata'].get('version') if newest else 'none'})")
        print("Nothing was asserted. Run this again after the tag is pushed and its GitHub Release is published.")
        print("=" * 92)
        return 0

    # ---- Zenodo ------------------------------------------------------------------------------------
    chk(f"Zenodo marks exactly one version as the latest under concept record {rec}", len(last) == 1,
        f"{len(last)} marked latest")
    latest = last[0] if len(last) == 1 else newest
    chk(f"the latest Zenodo version is {cited}", latest is not None and latest["metadata"].get("version") == cited
        and latest is newest, f"latest={latest and latest['metadata'].get('version')} "
                              f"newest={newest and newest['metadata'].get('version')}")
    _rel = [r.get("identifier") for r in (latest or {}).get("metadata", {}).get("related_identifiers", [])
            if r.get("relation") == "isSupplementTo"]
    chk(f"its related identifier points at {dep['repository_url']}/tree/{cited}",
        f"{dep['repository_url']}/tree/{cited}" in _rel, str(_rel))
    chk("it sits under the concept DOI the manuscript cites",
        latest is not None and latest.get("conceptdoi") == dep["concept_doi"], latest and latest.get("conceptdoi"))
    _mt = re.search(r"\|\s*\*\*[^*]+\*\*\s*\|\s*[^.|]+\.\s*(.+?) \[Software\]\. Zenodo;[^|]*\|[^|]*\|\s*"
                    + re.escape(dep["concept_doi"]) + r"\s*\|",
                    io.open(os.path.join(BASE, "figures", "REFERENCES_MASTER.md"), encoding="utf-8").read())
    chk("the Zenodo record title is the title the reference list cites",
        _mt is not None and latest is not None and latest["metadata"].get("title") == _mt.group(1),
        f"record={latest and latest['metadata'].get('title')!r} reference={_mt and _mt.group(1)!r}")

    # ---- GitHub: the Release and the tag's tree ----------------------------------------------------
    chk(f"GitHub has the tag {cited}", has_tag)
    st_r, relobj = _http_json(f"{gh}/releases/tags/{cited}")
    chk(f"a published GitHub Release exists for {cited} (publishing it is what creates the Zenodo version)",
        st_r == 200 and relobj is not None and not relobj.get("draft"), f"HTTP {st_r}")
    st_c, com = _http_json(f"{gh}/commits/{cited}")
    tag_tree = com["commit"]["tree"]["sha"] if st_c == 200 and com else None
    local = subprocess.run(["git", "--no-optional-locks", "-C", REPO, "rev-parse", "HEAD^{tree}"],
                           capture_output=True, text=True).stdout.strip()
    chk("the tag's tree equals the committed deposit (local HEAD)", tag_tree is not None and tag_tree == local,
        f"tag tree {tag_tree}, local HEAD tree {local}")
    _dirty = subprocess.run(["git", "--no-optional-locks", "-C", REPO, "status", "--porcelain"],
                            capture_output=True, text=True).stdout.split("\n")
    _dirty = [l for l in _dirty if l.strip()]
    chk("the deposit folder has nothing uncommitted, so the committed deposit is the one built",
        not _dirty, f"{len(_dirty)} entries, e.g. {_dirty[:3]}")
    paths = set()
    if tag_tree:
        st_t, tree = _http_json(f"{gh}/git/trees/{tag_tree}?recursive=1")
        if st_t == 200 and tree and not tree.get("truncated"):
            paths = {t["path"] for t in tree["tree"] if t.get("type") == "blob"}
    chk(f"the tag's file listing was read ({len(paths)} files)", len(paths) > 200, f"{len(paths)} files")
    _miss = [p for p in _RELEASE_FILES if p not in paths]
    chk(f"the tag holds all {len(_RELEASE_FILES)} files of _RELEASE_FILES (the heart-failure refit and the SBP-source analysis)",
        not _miss, f"missing: {_miss}")
    # every file the workbook's Contents sheet names. The workbook read is the one the PACKAGE ships (the
    # journal's Additional file), and the tag must carry that same workbook byte for byte.
    _pkg_x = PKG_XLSX
    named = contents_sheet_files(_pkg_x) if os.path.exists(_pkg_x) else []
    chk(f"the package workbook's Contents sheet was read ({len(named)} source files named)", len(named) >= 20,
        f"{_pkg_x} exists: {os.path.exists(_pkg_x)}; {len(named)} names")
    st_x, blob = _http_json(f"https://raw.githubusercontent.com/{owner}/{name}/{cited}/supplementary_tables/"
                            f"Supplementary_Tables_S1-S26.xlsx", raw=True)
    chk("the tag's workbook is the one the package ships (md5)",
        st_x == 200 and blob is not None and os.path.exists(_pkg_x)
        and hashlib.md5(blob).hexdigest() == md5(_pkg_x), f"HTTP {st_x}")
    # 2026-10-29: the folder each named file is checked in is read from the package (contents_files_absent); the count and the
    # whole list are printed (the list used to stop at six). A file the package ships as source data is checked at source_data/
    # only: the deposit also keeps a code/results/ copy of some of them (25 of 32 at v1.2.5), and this check does not look for it.
    _sd = set(_SD_EXPECTED)
    _absent = contents_files_absent(named, paths, _sd)
    chk(f"every file the workbook Contents sheet names is in the tag ({len(set(named))} files: the {len(set(named) & _sd)} the "
        f"package ships as source data checked at source_data/, the others at code/scripts/ or code/results/)",
        named and not _absent, f"{len(_absent)} absent: {_absent}")

    print("\n" + "=" * 92)
    print(f"RELEASE RESULT ({cited}): {len(OK)} verified, {len(BAD)} FAILED")
    for b in BAD:
        print("  x", b)
    print("=" * 92)
    return 1 if BAD else 0


if "--release" in sys.argv[1:]:
    sys.exit(release_check())

ALL = [p for p in glob.glob(os.path.join(REPO, "**", "*"), recursive=True)
       if os.path.isfile(p) and ".git" + os.sep not in p]
rel = lambda p: os.path.relpath(p, REPO).replace("\\", "/")
print(f"verify_repo — {len(ALL)} files under {REPO}\n")

# ---- 1. nothing private, nothing third-party ----------------------------------------------------
leaks = [rel(p) for p in ALL if not p.lower().endswith((".xlsx", ".png", ".pdf", ".gz"))
         and re.search(r"[A-Za-z]:[\\/]Users[\\/]", io.open(p, encoding="utf-8", errors="replace").read())]
chk("no absolute local path anywhere in the deposit", not leaks, leaks[:5])
sums = [rel(p) for p in ALL if re.search(r"\.(tsv|vcf|bgen|bed|bim|fam)(\.gz)?$", p, re.I)]
chk("no raw summary-statistic file reached the deposit", not sums, sums[:5])
# Round 8 (queue A4): a backup carries superseded numbers under the archived DOI, and the
# response letter told the author to commit everything untracked under code/figures/data.
baks = [rel(p) for p in ALL if re.search(r"\.bak\b|\.orig\b|~$", os.path.basename(p), re.I)]
# Round 8b (adversarial). Gate A of gate_package.py bans workflow IDs and verification jargon - but
# it runs over the SUBMISSION PACKAGE, and nothing had ever run it over the DEPOSIT, which is the
# artifact the Methods cite for Code availability. Five tracked files shipped internal verdicts,
# including an agent ID and three PARTIALLY_REFUTED verdicts, inside two archived releases. The
# gate's own pattern list is imported here rather than copied, so extending one extends both, plus
# two patterns this artifact needs that the package never did.
import importlib.util as _ilu
_gp_spec = _ilu.spec_from_file_location("_gp", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                            "gate_package.py"))


def _deposit_jargon_patterns():
    """Gate A's STRICT_ALL, read from gate_package.py's source without executing it."""
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate_package.py"),
                  encoding="utf-8").read()
    blk = re.search(r"^STRICT_ALL = \[(.*?)^\]", src, re.S | re.M)
    assert blk, "gate_package.py no longer defines STRICT_ALL - this gate is now blind"
    pats = re.findall(r'\(r"((?:[^"\\]|\\.)*)",\s*"([^"]+)"', blk.group(1))
    assert len(pats) >= 5, f"only {len(pats)} Gate A patterns parsed; expected the full list"
    out = [(p, why) for p, why in pats if "local absolute path" not in why]
    # Two the deposit needs and the package never did: it ships analysis OUTPUTS, where a verdict
    # token and an agent id can appear without any of Gate A's other markers beside them.
    # NOTE the left boundary. `\bREFUTED\b` does NOT match PARTIALLY_REFUTED - "_" is a word
    # character, so there is no boundary before the R - and that is the exact token this gate exists
    # for. The lookbehind treats "_" as a separator instead. Do not "simplify" it back to \b.
    out += [(r"(?<![A-Za-z0-9])REFUTED\b", "verifier verdict"),
            (r"\bagent [0-9a-f]{6,}\b", "agent ID")]
    return out


# ... and what git TRACKS, because a committed backup is already published and a working-tree scan
# cannot see one that the current build no longer writes (steiger_margin.pre_merge.bak.csv was in
# commit cc9cb07 exactly that way).
_tracked = subprocess.run(["git", "--no-optional-locks", "-C", REPO, "ls-files"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
baks += [f for f in _tracked if re.search(r"\.bak\b|\.orig\b|~$", os.path.basename(f), re.I)]
chk("no backup/superseded file reached the deposit (on disk or tracked)", not baks, sorted(set(baks))[:5])
chk("no raw-data directory was copied", not os.path.isdir(os.path.join(REPO, "code", "data"))
    and not os.path.isdir(os.path.join(REPO, "data")))
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lib_package as _LP
# The per-variant test and the list of confirmed files are lib_package's (2026-09-28), the same ones
# build_repo.py applies, so the builder and this check cannot disagree about which files need a
# confirmation. The test reads the file NAME as well as the body; a confirmed file is listed by name.
_pv = [p for p in ALL if _LP.per_variant_controlled(p)]
risky = [rel(p) for p in _pv if os.path.basename(p) not in _LP.PER_VARIANT_CONFIRMED]
chk(f"no per-variant file from a controlled-access cohort, unless the authors confirmed it "
    f"({len(_pv) - len(risky)} confirmed)", not risky, risky[:5])

# Round 8b (adversarial): Gate A ran over the submission package and never over the DEPOSIT, so five
# tracked files published a workflow ID, an agent ID and three PARTIALLY_REFUTED verdicts - inside
# two archived releases. The package gate's own patterns are read from its source (so extending it
# extends this) and run over every text-bearing file here.
_JARGON = _deposit_jargon_patterns()
# The two method-vocabulary patterns are exempt for the scripts the suite RUNS: a checker that
# searches for the word "adversarial" necessarily contains it, and the repository publishes its QA
# tooling deliberately. The exempt set is DERIVED from verify_all.py's SUITE (plus each entry's
# _mutations sibling), so nothing can be excused by being added to a list by hand.
_va = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_all.py"),
              encoding="utf-8").read()
_suite_blk = re.search(r"^SUITE = \[(.*?)^\]", _va, re.S | re.M)
assert _suite_blk, "verify_all.py no longer defines SUITE - the exempt set cannot be derived"
# 2026-10-20 (v4.8 A1a): verify_rebuttal_r2..r11 moved from SUITE to HISTORY (sealed v4.7 verifiers). The deposit
# still carries them, and each still has to SPELL OUT the vocabulary it searches for, so the exempt set is now
# SUITE + HISTORY. The floor counts both: SUITE alone is four scripts after the seal, and the old SUITE-only floor of
# 9 would have aborted this check. Not weakened - the same 9 is asserted over the union (15 today: 5 SUITE + 10 HISTORY,
# counted 2026-10-21; it was written as 14 before the Word-measure member joined SUITE).
# 2026-10-21 (v4.8 A1e): the HISTORY half is DERIVED FROM THE SEAL, not from the list alone. HISTORY is a hand-edited
# tuple; listing any deposited script in it exempted that script from the vocabulary scan (the independent check's probe
# B2 planted jargon in lib_callouts.py and listed it). A HISTORY name now exempts a script only if the seal's
# `verifiers` section (history/v4.7_seal/SEAL_MANIFEST.json, pinned by verify_all.py H1) also lists it, so listing a
# non-checker in HISTORY exempts nothing (and verify_all.py --history H8 fails on the mismatch as well).
_hist_blk = re.search(r"^HISTORY = \[(.*?)^\]", _va, re.S | re.M)
assert _hist_blk, "verify_all.py no longer defines HISTORY - the sealed verifiers' exemption cannot be derived"
_seal_verifiers = set(json.load(io.open(os.path.join(BASE, "history", "v4.7_seal", "SEAL_MANIFEST.json"),
                                        encoding="utf-8"))["verifiers"])
_hist_listed = set(re.findall(r'\("([A-Za-z0-9_]+\.py)"', _hist_blk.group(1)))
_CHECKERS = set(re.findall(r'\("([A-Za-z0-9_]+\.py)"', _suite_blk.group(1))) | (_hist_listed & _seal_verifiers)
assert len(_CHECKERS) >= 9, f"only {len(_CHECKERS)} suite + history scripts parsed"
_CHECKERS |= {c.replace(".py", "_mutations.py") for c in _CHECKERS}
# Exempt for suite scripts: the vocabulary a checker must SPELL OUT to search for it. Never
# exempt: identifiers (workflow id, agent id, milestone), which no checker needs to contain and
# which carry no scientific content. The self-test proves an identifier in a checker still fails.
_SELF_NAMEABLE = {"verification jargon", "verifier verdict"}
# 2026-10-24 (v4.8 A4f, author decision D4): the East Asian prespecification, its KoGES addendum, the deviations log and the two gate records are deposited AS PINNED RECORDS, exactly as written
# (they are append-only and date-stamped; editing them to remove working vocabulary would falsify the chronology the author asked to be shown). They name the verification step of their own
# analysis ('verifier'), which the scan below refuses everywhere else. The exemption is by NAME, for the 'verification jargon' class only, and only under code/results/v48/: a verifier verdict, an
# identifier, or jargon in any other file (or in a file of that folder with another name) still fails. Rung U.5 (tools/mutate_a30.py) plants each case.
# 2026-11-11 (release v1.2.6): the SBP-source analysis's plan and deviations log are NOT pinned records. By the author's decision their
# deposited copies carry build_repo.py's neutral substitutions (SBP_PLAN_SUBS, SBP_DEV_SUBS), so the scan covers them like any other file,
# and section 2 checks each copy against its source.
_PINNED_RECORDS = {"code/results/v48/mvmr_eas_hf_PRESPEC.txt", "code/results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt", "code/results/v48/mvmr_eas_hf_DEVIATIONS.txt",
                   "code/results/v48/mvmr_eas_hf_gates.json", "code/results/v48/mvmr_koges_hf_gates.json"}
# 2026-12-24 (release v1.3): gate_package_ebiom.py, the v5.0 package gate, is not in verify_all.py's suite, but its own
# pattern list must spell out the vocabulary it refuses. In that file ONLY, and for the 'verification jargon' class ONLY,
# a line that is wholly one pattern-list entry, (r"<regex>", "<label>"), is not scanned; any other line still fails.
_PATTERN_LIST_FILES = {"gate_package_ebiom.py"}
_PATTERN_ENTRY = re.compile(r'^\s*\(r"(?:[^"\\]|\\.)*",\s*"[^"]+"\),?\s*$', re.M)
_leaks = []
for _p in ALL:
    if os.path.splitext(_p)[1].lower() not in (".py", ".r", ".sh", ".txt", ".csv", ".md", ".json", ".yml"):
        continue
    try:
        _txt = io.open(_p, encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    _is_checker = os.path.basename(_p) in _CHECKERS
    _is_record = rel(_p) in _PINNED_RECORDS
    for _pat, _why in _JARGON:
        if _is_checker and _why in _SELF_NAMEABLE:
            continue
        if _is_record and _why == "verification jargon":
            continue
        _scan = (_PATTERN_ENTRY.sub("", _txt) if os.path.basename(_p) in _PATTERN_LIST_FILES and _why == "verification jargon"
                 else _txt)
        _m = re.search(_pat, _scan, re.I | re.M)
        if _m:
            _leaks.append(f"{rel(_p)}: {_why} ({_m.group(0)[:40]!r})")
chk(f"no internal verification vocabulary in the deposit ({len(_JARGON)} patterns over "
    f"{len(ALL)} files)", not _leaks, _leaks[:5])

# ---- 2. it is complete, and identical to what the journal gets ----------------------------------
for d, n_min in (("code/scripts", 100), ("code/figures", 14), ("code/results", 90),
                 ("source_data", 45)):
    n = len(glob.glob(os.path.join(REPO, d, "*")))
    chk(f"{d} holds {n} files (>= {n_min})", n >= n_min, n)
diffs = []
for _n, _rel in sorted(_SD_EXPECTED.items()):
    p = os.path.join(BASE, _rel)
    q = os.path.join(REPO, "source_data", _n)
    if not os.path.exists(q) or md5(p) != md5(q):
        diffs.append(_n)
_sd_extra = sorted(set(os.listdir(os.path.join(REPO, "source_data"))) - set(_SD_EXPECTED) - {"SOURCE_DATA_MANIFEST.md"})
# 2026-12-24 (release v1.3, O7): the folder's own manifest names exactly the files the folder holds.
_sd_man = os.path.join(REPO, "source_data", "SOURCE_DATA_MANIFEST.md")
_sd_named = set(re.findall(r"^\| `([^`]+)` \|", io.open(_sd_man, encoding="utf-8").read(), re.M)) if os.path.isfile(_sd_man) else set()
chk(f"source_data/SOURCE_DATA_MANIFEST.md lists exactly the {len(_SD_EXPECTED)} source-data files", _sd_named == set(_SD_EXPECTED),
    f"exists {os.path.isfile(_sd_man)}; missing {sorted(set(_SD_EXPECTED) - _sd_named)[:5]}; extra {sorted(_sd_named - set(_SD_EXPECTED))[:5]}")
chk(f"source_data/ is exactly the {len(_SD_EXPECTED)} source-data files derived from the build tree, md5-identical (none missing, none extra)",
    len(_SD_EXPECTED) >= 45 and not diffs and not _sd_extra and not _sd_ref, f"differ/missing {diffs[:5]}; extra {_sd_extra[:5]}; refused {_sd_ref[:2]}")
# 2026-11-11: what the --release check will require of the published tree must be in the deposit now.
_rel_missing = [p for p in _RELEASE_FILES if not os.path.isfile(os.path.join(REPO, *p.split("/")))]
chk(f"every one of the {len(_RELEASE_FILES)} files the --release check requires is in the deposit", not _rel_missing, _rel_missing[:5])
# 2026-11-11 (release v1.2.6): the SBP plan's deposited copy is the frozen plan with build_repo.py's substitutions (SBP_PLAN_SUBS, not
# repeated here, so this public file does not carry what they removed). Checked from the files themselves: the same number of lines, at
# least one changed line and every changed line before the plan's first section heading (its opening status note), and the deposited
# run ledger records the frozen plan's sha256 for every run.
_sp_src = os.path.join(BASE, "results", "v48", "sbp_unadj_PRESPEC.txt")
_sp_dep = os.path.join(REPO, "code", "results", "v48", "sbp_unadj_PRESPEC.txt")
_sp_led = os.path.join(REPO, "code", "results", "v48", "spec_provenance_sbp_unadj.jsonl")
if all(os.path.isfile(_p) for _p in (_sp_src, _sp_dep, _sp_led)):
    _pa = io.open(_sp_src, encoding="utf-8", newline="").read().split("\n")
    _pb = io.open(_sp_dep, encoding="utf-8", newline="").read().split("\n")
    _phead = next((i for i, l in enumerate(_pa) if l.startswith("## ")), None)
    _pchg = [i for i, (x, y) in enumerate(zip(_pa, _pb)) if x != y]
    _pfrozen = hashlib.sha256(open(_sp_src, "rb").read()).hexdigest()
    _prows = [json.loads(l) for l in io.open(_sp_led, encoding="utf-8") if l.strip()]
    chk("the deposited SBP plan is the frozen plan with changes only in its opening status note, and the deposited run ledger "
        "records the frozen plan's sha256 for every run",
        len(_pa) == len(_pb) and _phead is not None and bool(_pchg) and max(_pchg) < _phead
        and bool(_prows) and all(r.get("sha256") == _pfrozen for r in _prows),
        f"lines {len(_pa)} vs {len(_pb)}; changed {[i + 1 for i in _pchg][:6]}; first heading at line "
        f"{None if _phead is None else _phead + 1}; ledger rows {len(_prows)}")
else:
    chk("the SBP plan, its deposited copy and the deposited run ledger exist", False,
        [p for p in (_sp_src, _sp_dep, _sp_led) if not os.path.isfile(p)])
# 2026-11-11 (release v1.2.6): the SBP records' deposited copies are DERIVED from build_repo.py's substitution lists, read with ast
# from the build tree (build_repo.py is not deposited, so this public file does not carry what they removed): each copy must equal its
# source with exactly those substitutions applied (for the deviations log, SBP_DEV_SUBS and then SBP_DEV_PATHS, which gives a
# script's path as it is under code/). The SBP files the --release check requires must be exactly the ones build_repo.py
# deposits, so the two lists cannot drift apart.
def _build_repo_names(names):
    _out = {}
    for _node in ast.parse(io.open(os.path.join(BASE, "scripts", "build_repo.py"), encoding="utf-8").read()).body:
        if isinstance(_node, ast.Assign) and len(_node.targets) == 1 and isinstance(_node.targets[0], ast.Name) \
                and _node.targets[0].id in names:
            _v = _node.value.args[-1] if isinstance(_node.value, ast.Call) else _node.value   # SBP_LEDGER = os.path.join(..., "<file>")
            _out[_node.targets[0].id] = ast.literal_eval(_v)
    return _out
if os.path.isfile(os.path.join(BASE, "scripts", "build_repo.py")):
    _BR = _build_repo_names({"SBP_DOWNLOAD", "SBP_STEPS", "SBP_WHAT", "SBP_LEDGER", "SBP_PLAN", "SBP_DEV", "SBP_PLAN_SUBS", "SBP_DEV_SUBS",
                              "SBP_DEV_PATHS"})
    chk("build_repo.py defines the nine SBP deposit lists this check reads", len(_BR) == 9, sorted(_BR))
    if len(_BR) == 9:
        _sbp_release = ({f"code/scripts/{_n}" for _n in (_BR["SBP_DOWNLOAD"],) + tuple(_BR["SBP_STEPS"])}
                        | {f"code/results/v48/{_n}" for _n in list(_BR["SBP_WHAT"]) + [_BR["SBP_LEDGER"]]})
        _rel_sbp = {_p for _p in _RELEASE_FILES if "sbp_unadj" in _p}
        chk(f"the {len(_rel_sbp)} SBP files the --release check requires are exactly the ones build_repo.py deposits",
            _rel_sbp == _sbp_release, sorted(_rel_sbp ^ _sbp_release)[:5])
        for _cp_name, _cp_subs in ((_BR["SBP_PLAN"], _BR["SBP_PLAN_SUBS"]), (_BR["SBP_DEV"], _BR["SBP_DEV_SUBS"] + _BR["SBP_DEV_PATHS"])):
            _cp_src = io.open(os.path.join(BASE, "results", "v48", _cp_name), encoding="utf-8", newline="").read()
            _cp_dep = io.open(os.path.join(REPO, "code", "results", "v48", _cp_name), encoding="utf-8", newline="").read()
            _cp_once = sum(_cp_src.count(_o) != 1 for _o, _ in _cp_subs)
            _cp_exp = _cp_src
            for _o, _n in _cp_subs:
                _cp_exp = _cp_exp.replace(_o, _n, 1)
            chk(f"the deposited {_cp_name} is its source with exactly build_repo.py's {len(_cp_subs)} substitutions and nothing else",
                _cp_once == 0 and _cp_dep == _cp_exp and _cp_dep != _cp_src,
                f"{_cp_once} substitution source(s) not found exactly once; copy {'equals' if _cp_dep == _cp_exp else 'differs from'} the derivation")
        # 2026-12-16: the two post hoc spec notes are deposited the same way (POSTHOC_SUBS).
        _ph_subs = _build_repo_names({"POSTHOC_SUBS"}).get("POSTHOC_SUBS", {})
        chk("build_repo.py records the substitutions of the two post hoc spec notes", len(_ph_subs) == 2, sorted(_ph_subs))
        for _cp_name, _cp_subs in sorted(_ph_subs.items()):
            _cp_src = open(os.path.join(BASE, "results", "v48", _cp_name), "rb").read()
            _cp_exp = _cp_src
            for _o, _n in _cp_subs:
                _cp_exp = _cp_exp.replace(_o.encode("utf-8"), _n.encode("utf-8"))
            chk(f"the deposited {_cp_name} is its source with exactly the recorded substitution(s)",
                _cp_exp != _cp_src and open(os.path.join(REPO, "code", "results", "v48", _cp_name), "rb").read() == _cp_exp)
        # third fix round: a corrected path in the deposited deviations log must name a file in THIS deposit, not the build tree.
        _dp_miss = [_n.split()[-1] for _, _n in _BR["SBP_DEV_PATHS"]
                    if not os.path.isfile(os.path.join(REPO, "code", *_n.split()[-1].split("/")))]
        chk(f"each of the {len(_BR['SBP_DEV_PATHS'])} corrected path(s) in the deposited {_BR['SBP_DEV']} names a file in the deposit under code/",
            bool(_BR["SBP_DEV_PATHS"]) and not _dp_miss, _dp_miss)
else:
    chk("build_repo.py is present (the SBP copies are derived from it; run this check in the build tree)", False)
chk("the Supplementary Tables workbook is md5-identical to the shipped one",
    md5(PKG_XLSX)
    == md5(os.path.join(REPO, "supplementary_tables", "Supplementary_Tables_S1-S26.xlsx")))

# 2026-12-24 (release v1.3, O1/O2): the copies build_repo.py rewords (V13_SUBS) hold none of the working terms; a reworded
# analysis record equals its source with exactly those rules applied; and the terms in V13_GONE_ALL occur in no deposited file.
_V13 = _build_repo_names({"V13_RULES", "V13_GONE", "V13_SUBS", "V13_GONE_ALL"}) if os.path.isfile(os.path.join(BASE, "scripts", "build_repo.py")) else {}
chk("build_repo.py defines the four v1.3 rewording tables this check reads", len(_V13) == 4, sorted(_V13))
if len(_V13) == 4:
    _v13_left, _v13_rec = [], []
    for _rel, _grp in _V13["V13_SUBS"].items():
        _dp = os.path.join(REPO, *_rel.split("/"))
        _dt = io.open(_dp, encoding="utf-8", newline="").read() if os.path.isfile(_dp) else None
        if _dt is None or re.search(_V13["V13_GONE"][_grp], _dt):
            _v13_left.append(_rel)
        if _grp == "record" and _dt is not None:
            _src = os.path.join(BASE, "results", *_rel.split("/")[2:])
            _exp = io.open(_src, encoding="utf-8", newline="").read()
            for _rx, _new in _V13["V13_RULES"][_grp]:
                _exp = re.sub(_rx, _new, _exp)
            if _exp != _dt or _exp == io.open(_src, encoding="utf-8", newline="").read():
                _v13_rec.append(_rel)
    chk(f"each of the {len(_V13['V13_SUBS'])} reworded v1.3 copies is present and holds none of its working terms", not _v13_left, _v13_left)
    chk("each reworded analysis record equals its source with exactly the recorded rules applied (and was reworded)", not _v13_rec, _v13_rec)
    _v13_all = []
    for _p in ALL:
        if os.path.splitext(_p)[1].lower() in (".py", ".r", ".sh", ".txt", ".csv", ".md", ".json", ".yml", ".cff"):
            _m = re.search(_V13["V13_GONE_ALL"], io.open(_p, encoding="utf-8", errors="replace").read())
            if _m:
                _v13_all.append(f"{rel(_p)}: {_m.group(0)}")
    # Round 5 (2026-12-24): every deposited script that pins the pathway plan pins the DEPOSITED plan's sha256, no deposited script
    # carries the original's (the run records keep it, as records of the runs), and the README's original sha256 is the working plan's.
    _dp_sha = hashlib.sha256(open(os.path.join(REPO, "code", "results", "v48", "mech1221_PRESPEC.txt"), "rb").read()).hexdigest()
    _wp_sha = hashlib.sha256(open(os.path.join(BASE, "results", "v48", "mech1221_PRESPEC.txt"), "rb").read()).hexdigest()
    _pins, _pin_bad, _orig_left = {}, [], []
    for _p in ALL:
        if os.path.splitext(_p)[1].lower() not in (".py", ".r", ".txt", ".md", ".json", ".csv"):
            continue
        _t = io.open(_p, encoding="utf-8", errors="replace").read()
        if "mech1221_PRESPEC" in _t and re.search(r"PIN_SHA\s*(?:=|<-)", _t):
            _pins[rel(_p)] = set(re.findall(r'PIN_SHA\s*(?:=|<-)\s*"([0-9a-f]{64})"', _t))
            if _pins[rel(_p)] != {_dp_sha}:
                _pin_bad.append(rel(_p))
        # the run records (A_*/B_* .json) keep the sha256 of the plan their runs checked; no SCRIPT may still pin it
        if _wp_sha in _t and os.path.splitext(_p)[1].lower() in (".py", ".r"):
            _orig_left.append(rel(_p))
    chk(f"every deposited script that pins the pathway plan ({len(_pins)}) pins the deposited plan's sha256, and no deposited script carries the original's",
        {"code/scripts/90c_mech_eas_shares.py", "code/scripts/92m_c_mech_eur_shares.py"} <= set(_pins) and not _pin_bad and not _orig_left,
        f"bad {_pin_bad}; original sha in {_orig_left}; found {sorted(_pins)}")
    _rm = re.search(r"The plan was pinned on \S+ with\s+sha256 `([0-9a-f]{64})`", io.open(os.path.join(REPO, "README.md"), encoding="utf-8").read())
    chk("the README's original plan sha256 is the working plan's", bool(_rm) and _rm.group(1) == _wp_sha, _rm.group(1) if _rm else "not found")
    # M2 (2026-12-24): the deposited facts file equals its canonical sources.
    _ff = os.path.join(REPO, "code", "figures", "data", "fig_pathways_facts.json")
    _fd = json.load(io.open(_ff, encoding="utf-8")) if os.path.isfile(_ff) else {}
    _q2c = F["v48"]["Q2"]["values"]
    _ms = re.search(r"they were excluded rather than replaced, leaving (\d+)\.",
                    " ".join(io.open(os.path.join(BASE, "figures", "METHODS.md"), encoding="utf-8").read().split()))
    chk("code/figures/data/fig_pathways_facts.json equals CANONICAL_FACTS v48 Q2 (point, lo95, hi95) and the Methods valid-pattern sentence",
        bool(_fd) and _fd.get("Q2_values") == {_k: {"v": _q2c[_k]["v"]} for _k in ("point", "lo95", "hi95")}
        and _ms is not None and _fd.get("methods_sentence") == _ms.group(0), _fd)
    chk(f"no deposited text file names a working-note path or a check-tool label ({_V13['V13_GONE_ALL']})", not _v13_all, _v13_all[:6])

# ---- 3. it still parses ---------------------------------------------------------------------------
bad = []
for p in glob.glob(os.path.join(REPO, "code", "**", "*.py"), recursive=True):
    try:
        ast.parse(io.open(p, encoding="utf-8").read())
    except SyntaxError as e:
        bad.append(f"{os.path.basename(p)}:{e.lineno}")
chk("every Python file in the deposit parses", not bad, bad[:5])
rs = glob.glob(os.path.join(REPO, "code", "**", "*.R"), recursive=True)
if shutil.which("Rscript"):
    # The file list goes to R in a file (2026-09-28): on a long command line Rscript stops with "command
    # line too long" and parses nothing, which an empty FAIL list reported as a pass. R counts what it parsed.
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write("\n".join(rs) + "\n")
        lst = fh.name
    with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False, encoding="utf-8") as fh:
        fh.write('n <- 0L\nfor (f in readLines(commandArgs(TRUE)[1], encoding = "UTF-8")) { n <- n + 1L\n'
                 '  tryCatch(invisible(parse(f)), error=function(e) cat("FAIL", basename(f), "\\n")) }\n'
                 'cat("PARSED", n, "\\n")\n')
        t = fh.name
    out = subprocess.run(["Rscript", "--vanilla", t, lst], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    os.remove(t)
    os.remove(lst)
    bad_r = [l for l in (out.stdout or "").split("\n") if l.startswith("FAIL")]
    _parsed = re.search(r"^PARSED (\d+)", out.stdout or "", flags=re.M)
    chk(f"every one of the {len(rs)} R files in the deposit parses",
        out.returncode == 0 and _parsed is not None and int(_parsed.group(1)) == len(rs) > 0 and not bad_r,
        f"exit {out.returncode}; parsed {_parsed.group(1) if _parsed else 'none'} of {len(rs)}; {bad_r[:5]}; "
        f"{(out.stderr or '').strip()[-200:]}")
else:
    chk("R parse check ran", False, "Rscript not on PATH — this check did NOT run")

# ---- 4. the metadata says what the manuscript says -----------------------------------------------
_front = io.open(os.path.join(BASE, "figures", "FRONT_MATTER.md"), encoding="utf-8").read()
TITLE = " ".join(re.search(r"##\s*Title\s*\n\*\*(.+?)\*\*", _front, flags=re.S).group(1).split())
zen = json.load(open(os.path.join(REPO, ".zenodo.json"), encoding="utf-8"))
readme = io.open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
chk("the Zenodo title is the manuscript's canonical title", TITLE in zen["title"])
chk("the README title is the manuscript's canonical title", readme.startswith("# " + TITLE))
chk("the Zenodo record names the corresponding author with an ORCID",
    any(c.get("orcid") == "0000-0002-2218-7115" for c in zen["creators"]))
# 2026-09-28: the record's licence is the CODE licence (MIT); the data licence (CC BY 4.0) is stated in
# LICENSE, the record notes and the README, and must cover EVERY folder of derived data the deposit holds,
# found here by walking the deposit rather than by reading the builder's list.
_lic = io.open(os.path.join(REPO, "LICENSE"), encoding="utf-8").read()
_cc_clause = _lic.split("---", 1)[1] if "---" in _lic else ""
# Every folder holding a data file, found by walking the deposit (2026-09-28): any file below the top level
# that is not code, a figure render or a README. A new data folder is therefore covered without anyone
# listing it here.
_DATA_EXT = (".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".md", ".rds", ".rda", ".rdata", ".parquet",
             ".gz", ".zip")
_data_dirs = sorted({os.path.dirname(rel(p)) + "/" for p in ALL
                     if "/" in rel(p) and p.lower().endswith(_DATA_EXT)
                     and os.path.basename(p).lower() != "readme.md"})
_lic_sec = re.search(r"^## Licence[ \t]*\n(.*?)(?=^## |\Z)", readme, flags=re.M | re.S)


def _lic_named(d):
    """A data folder is covered when it, or a data folder above it, is named in all three places."""
    parts = d.rstrip("/").split("/")
    for a in ("/".join(parts[:i]) + "/" for i in range(len(parts), 0, -1)):
        if a in _data_dirs and f"`{a}`" in _cc_clause and a in zen.get("notes", "") \
                and _lic_sec is not None and f"`{a}`" in _lic_sec.group(1):
            return True
    return False


chk(f"the licence pair is declared (MIT code in LICENSE and the Zenodo record; CC BY 4.0 data)",
    zen["license"] == "mit" and _lic.startswith("MIT License") and "CC BY 4.0" in _cc_clause
    and "CC BY 4.0" in zen.get("notes", "") and "MIT" in zen.get("notes", ""),
    f"record licence {zen.get('license')!r}; LICENSE has a '---' data clause: {bool(_cc_clause)}")
chk("the README has a '## Licence' section", _lic_sec is not None)
chk(f"the CC BY 4.0 clause, the record notes and the README Licence section name every deposited data "
    f"folder ({len(_data_dirs)})",
    len(_data_dirs) >= 5 and all(_lic_named(d) for d in _data_dirs),
    f"folders {_data_dirs}; not covered: {[d for d in _data_dirs if not _lic_named(d)]}")
chk("the README states that raw summary statistics are NOT redistributed",
    "not redistributed" in readme and "controlled-access" in readme)
# Co-authors are now supplied in .zenodo.json (2026-08-14), so the only pre-release item the deposit
# still discloses is the Zenodo DOI, which cannot exist until the release is archived; it lives in the
# README. The old check also required AUTHOR-SUPPLIED inside .zenodo.json, which was satisfied only by
# the co-author placeholder that has legitimately been filled.
# 2026-09-17: v1.2.0 is archived, so "the DOI cannot exist yet" is no longer true and the old check
# (README must still say AUTHOR-SUPPLIED) would now ENFORCE a stale placeholder. Repointed to the
# truth: the README cites the CONCEPT DOI from manifest/DEPOSIT.json, and never the version DOI.
_DEP = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                   "manifest", "DEPOSIT.json"), encoding="utf-8"))
chk("the deposit README cites the Zenodo CONCEPT DOI, not the version DOI",
    _DEP["concept_doi"] in readme and _DEP["version_doi"] not in readme
    and "AUTHOR-SUPPLIED" not in readme)
for pat, want in ((r"\*\*(\d+)\*\* non-self directed", F["network_edges_total"]),
                  (r"\*\*(\d+)\*\*\s*\n?edges pass", F["edges_passing_bonferroni"])):
    m = re.search(pat, readme)
    chk(f"the README figure {want} is derived, not typed", m and int(m.group(1)) == want,
        f"README={m and m.group(1)}")

# ---- 5. THE LOAD-BEARING CHECK: it actually runs -------------------------------------------------
# A grep proves the strings are gone. Only a render proves the rewrite works. suppfig2.R is chosen
# because it reads results/ and writes a figure, needs no TwoSampleMR and no raw data.
if shutil.which("Rscript"):
    env = dict(os.environ, CKM_P4_BASE=os.path.join(REPO, "code").replace("\\", "/"))
    out = subprocess.run(["Rscript", "--vanilla", os.path.join(REPO, "code", "figures", "suppfig2.R")],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                         cwd=os.path.join(REPO, "code", "figures"))
    made = os.path.join(REPO, "code", "figures", "SupplFig2.png")
    ran = out.returncode == 0 and os.path.exists(made)
    chk("a figure RENDERS from the deposit alone, with CKM_P4_BASE set", ran,
        (out.stderr or "")[-300:])
    if ran:
        shipped = os.path.join(BASE, "figures", "SupplFig2.png")   # v5.0 ships the supplementary figures inside the appendix PDF
        chk("the deposit's render is the same size as the shipped figure (within 2%)",
            abs(os.path.getsize(made) - os.path.getsize(shipped)) / os.path.getsize(shipped) < 0.02,
            f"{os.path.getsize(made)} vs {os.path.getsize(shipped)}")
        for f in glob.glob(os.path.join(REPO, "code", "figures", "SupplFig2.*")):
            os.remove(f)                       # rendered outputs are not tracked
else:
    chk("render smoke test ran", False, "Rscript not on PATH — this check did NOT run")

# ---- 6. WHAT A CLONE ACTUALLY GETS (round 7c) ----------------------------------------------------
# The render above runs in the WORKING TREE, which holds files git never tracks. An unanchored "data/"
# in .gitignore had excluded code/figures/data/ -- the panel data Figures 1-4 and S7 read -- so the
# public deposit could not render them while this check stayed green. Two assertions close that:
# nothing under the deposit's content folders may be ignored, and a figure that reads code/figures/data
# must render from a tree holding ONLY what a clone gets (tracked + committable files).
if shutil.which("git"):
    _st = subprocess.run(["git", "-C", REPO, "status", "--ignored", "--porcelain"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    _hidden = [l[3:] for l in _st.splitlines() if l.startswith("!! ")
               and l[3:].startswith(("code/", "source_data/", "supplementary_tables/"))]
    chk("no deposit content is git-ignored (a clone would silently lack it)", not _hidden, str(_hidden[:5]))

    # Round 8b (review). Un-ignored is not the same as committed. The panel data was invisible to
    # git for two releases because .gitignore carried an unanchored "data/"; with that fixed the
    # files are still UNTRACKED, so `git commit -a` would omit them and the next archive would have
    # the same hole. Every deposit file must be IN the commit, so any untracked one is named here.
    _untracked = subprocess.run(
        ["git", "--no-optional-locks", "-C", REPO, "ls-files", "--others", "--exclude-standard"],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
    chk(f"every deposit file is staged or tracked ({len(_untracked)} untracked)", not _untracked,
        "run `git -C repo add -A` | " + " ".join(sorted(_untracked)[:4]))
    _files = [f for f in subprocess.run(["git", "-C", REPO, "ls-files", "-co", "--exclude-standard"],
                                        capture_output=True, text=True, encoding="utf-8",
                                        errors="replace").stdout.splitlines() if f.strip()]
    chk("the clone file list is non-trivial", len(_files) > 200, f"{len(_files)} files")
    if shutil.which("Rscript") and len(_files) > 200:
        _tmp = tempfile.mkdtemp(prefix="p4clone_")
        try:
            # A tracked file the build no longer writes makes copy2 raise, which ended this check as
            # a traceback rather than a verdict. Missing paths are collected and reported instead.
            _gone = []
            for f in _files:
                _src = os.path.join(REPO, f)
                if not os.path.isfile(_src):
                    _gone.append(f)
                    continue
                _dst = os.path.join(_tmp, f)
                os.makedirs(os.path.dirname(_dst), exist_ok=True)
                shutil.copy2(_src, _dst)
            chk("every file git tracks still exists in the deposit", not _gone, str(_gone[:5]))
            _env = dict(os.environ, CKM_P4_BASE=os.path.join(_tmp, "code").replace("\\", "/"))
            _out = subprocess.run(["Rscript", "--vanilla", os.path.join(_tmp, "code", "figures", "fig1.R")],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  env=_env, cwd=os.path.join(_tmp, "code", "figures"))
            chk("Figure 1 renders from a CLONE-EQUIVALENT tree (it reads code/figures/data)",
                _out.returncode == 0 and os.path.exists(os.path.join(_tmp, "code", "figures", "Figure1.png")),
                (_out.stderr or "")[-300:])
        finally:
            shutil.rmtree(_tmp, ignore_errors=True)
else:
    chk("git available for the clone check", False, "git not on PATH — the clone check did NOT run")

# ---- 7. THE DEPOSIT IS NOT OLDER THAN ITS SOURCES (round 10 final audit, m-14) --------------------------
# A build-tree script edited after build_repo.py last ran is deposited in its OLD form, and every check above
# stays green, because each reads the deposit as it is. The r7 mutation ladder was retargeted at 17:20 while
# the staged deposit still carried the 16:47 copy. Two assertions: no source is newer than its deposited copy,
# and the git index holds what the working tree holds (a file rebuilt but not re-staged is the same hole).
_pairs = []
for _sd, _dd, _pats in ((os.path.join(BASE, "scripts"), "code/scripts", (".py", ".R", ".sh")),
                        (os.path.join(BASE, "figures"), "code/figures", (".R", ".py")),
                        (os.path.join(BASE, "results"), "code/results", None)):
    for _n in os.listdir(_sd):
        _s = os.path.join(_sd, _n)
        _d = os.path.join(REPO, *_dd.split("/"), _n)
        if os.path.isfile(_s) and os.path.isfile(_d) and (_pats is None or _n.endswith(_pats)):
            _pairs.append((_s, _d))
for _n in os.listdir(os.path.join(REPO, "code", "scripts", "provenance")):
    _s = os.path.join(BASE, "scripts", _n)
    if os.path.isfile(_s):
        _pairs.append((_s, os.path.join(REPO, "code", "scripts", "provenance", _n)))
_stale = [os.path.relpath(_d, REPO).replace("\\", "/") for _s, _d in _pairs
          if os.path.getmtime(_s) > os.path.getmtime(_d) + 1]
# 1 October 2026: once the release the manuscript cites is published (its tag points at the deposit's HEAD), the
# deposit is frozen and cannot be rebuilt. A verification script (verify_*.py) checks the package but builds none of
# it, so one edited after the release is listed here rather than failed; any other newer source still fails, because
# the released code must be the code that built the package.
_cited = json.load(open(os.path.join(BASE, "manifest", "DEPOSIT.json"), encoding="utf-8"))["cited_version"]
_released = bool(shutil.which("git")) and _cited in subprocess.run(
    ["git", "--no-optional-locks", "-C", REPO, "tag", "--points-at", "HEAD"],
    capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
# 2026-10-09 (author decision): two packaging scripts were edited after v1.2.4 for a text-only typography fix and no
# new release: build_manuscript_docx.py (space before the Table 1 legend) and qa_manuscript.py (reads U+00A0 as a
# space). Named here, not matched by pattern, so any other post-release script edit still fails.
_POST_RELEASE_TYPO = {"build_manuscript_docx.py", "qa_manuscript.py"}
_drift = [r for r in _stale if _released and (re.fullmatch(r"verify_\w*\.py", r.rsplit("/", 1)[-1])
                                              or r.rsplit("/", 1)[-1] in _POST_RELEASE_TYPO)]
_stale = [r for r in _stale if r not in _drift]
chk(f"no build-tree source is newer than its deposited copy ({len(_pairs)} pairs)",
    len(_pairs) > 200 and not _stale,        # 285 pairs on 2026-09-24; the floor only catches a blind scan
    f"{len(_pairs)} pairs; stale: {_stale[:5]} - re-run build_repo.py")
if _drift:
    print(f"  info: release {_cited} is published; {len(_drift)} script(s) edited after it, not "
          f"redeposited: {[r.rsplit('/', 1)[-1] for r in _drift]}")
if shutil.which("git"):
    _unstaged = subprocess.run(["git", "--no-optional-locks", "-C", REPO, "diff", "--name-only"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
    chk("the git index holds what the deposit folder holds (nothing rebuilt but not re-staged)",
        not _unstaged, "run `git -C repo add -A` | " + " ".join(_unstaged[:4]))

# 2026-10-29 (after release v1.2.5): the --release location rule for the files the workbook's Contents sheet names, tested on
# fixtures in the default (offline) run, so a wrong rule shows before a release does. The first --release run of v1.2.5 failed
# on a correct tag because the rule knew only code/results/. Cases: all present; one missing; a source-data file found only
# at code/results/; a results file found only at source_data/; a script found only at code/results/.
_fx_paths = {"code/results/a.csv", "source_data/b.csv", "code/scripts/c.py", "code/results/d.csv", "code/results/f.R"}
_fx = {
    "control": contents_files_absent(["a.csv", "b.csv", "c.py", "b.csv"], _fx_paths, {"b.csv"}),
    "missing": contents_files_absent(["a.csv", "e.csv"], _fx_paths, {"b.csv"}),
    "source data only at code/results": contents_files_absent(["d.csv"], _fx_paths, {"d.csv"}),
    "results file only at source_data": contents_files_absent(["b.csv"], _fx_paths, set()),
    "script only at code/results": contents_files_absent(["f.R"], _fx_paths, set()),
    "results file in code/results/v48": contents_files_absent(["g.csv"], _fx_paths | {"code/results/v48/g.csv"}, set()),
    "script only at code/results/v48": contents_files_absent(["h.py"], _fx_paths | {"code/results/v48/h.py"}, set()),
}
chk("the --release Contents-sheet location rule (fixtures): clean when every file is where the deposit puts it, and names "
    "a missing file and each misplaced one",
    _fx == {"control": [], "missing": [("e.csv", "code/results/e.csv")],
            "source data only at code/results": [("d.csv", "source_data/d.csv")],
            "results file only at source_data": [("b.csv", "code/results/b.csv")],
            "script only at code/results": [("f.R", "code/scripts/f.R")],
            "results file in code/results/v48": [], "script only at code/results/v48": [("h.py", "code/scripts/h.py")]}, str(_fx))

print("\n" + "=" * 92)
print(f"RESULT: {len(OK)} verified, {len(BAD)} FAILED")
for b in BAD:
    print("  x", b)
print("=" * 92)
sys.exit(1 if BAD else 0)
