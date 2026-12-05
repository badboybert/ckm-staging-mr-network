# -*- coding: utf-8 -*-
"""One command, one line — the whole session-start verification pass for CKM Paper 4.

WHY THIS EXISTS
---------------
The session-start pass was seven commands and seven blocks of output. Measured, it is only ~23 s of
wall clock (Paper 4 has no slow gates; Paper 3's equivalent was ~7 min, which is why THAT project
needed a 391-file fingerprint tool). So the cost here was never time — it was CONTEXT and attention
at the exact moment the session should be starting work.

This collapses it: green prints ONE line, red prints everything. There is also a `--fast` mode that
short-circuits when nothing the suite reads has changed since the last recorded green run.

WHAT MAKES --fast SAFE
----------------------
A fast path that says "unchanged" when something DID change is worse than no fast path. Two rules,
both learned the hard way on paper 3:

  * THE SCOPE IS DERIVED, NEVER HAND-LISTED. `--discover` runs the real suite under
    sys.addaudithook('open') and records the true read-set. A hand-written list omits the input
    nobody thought of, and that omission is invisible.
  * THE READ-SET LIVES INSIDE THE MANIFEST. Deleting a sidecar cannot silently shrink what a later
    --check watches, and a missing, corrupt or empty manifest FAILS CLOSED into the full suite.

--fast never reports green on its own authority. It reports "nothing changed since the last green
run", which is a different and weaker claim, and it says so.

USAGE
-----
    python scripts/verify_all.py              # full pass, one-line summary   (~23 s)
    python scripts/verify_all.py --fast       # short-circuit if unchanged    (~1 s)
    python scripts/verify_all.py --record     # full pass, then store the fingerprint
    python scripts/verify_all.py --discover   # re-derive the read-set (after adding a gate)
    python scripts/verify_all.py --self-test  # prove --fast actually notices a change
    python scripts/verify_all.py --history    # re-hash the sealed v4.7 letters/verifiers/inputs/package (v4.8 A1a)
                                              # and the sealed v4.8 package and zip (H10-H12, 2026-11-11)

2026-10-21 (v4.8 A1e): the history guard is no longer a command someone must remember. Every full pass runs
check_history() FIRST and fails the pass on any H failure, and --fast runs it too (0.4 s of hashing) before it may
say UNCHANGED, so an edit to the sealed v4.7 package or letters cannot stay green under either.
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

import hashlib, io, json, os, re, subprocess, sys, time

# The red path prints each failing gate's output, which carries '\u2717'. Under cp950 that
# raised UnicodeEncodeError and the failed-check list never printed - so the suite could not
# say WHICH gate failed. The green path is pure ASCII, which is why this was never exercised.
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCR = os.path.join(BASE, "scripts")
MANIFEST = os.path.join(BASE, "manifest", "VERIFY_FINGERPRINT.json")
# 28 September 2026 (round 11): every full pass, green or red, writes a record of what it ran. A letter's "N / N
# green" row was checked only for the suite's SIZE, so it read true while two members were red. The record gives
# each script's pass/fail and md5, and the hashes of the read-set as the run found it, so a check can require the
# claimed green run to describe the current scripts and inputs (verify_rebuttal_r11.py F6).
LASTRUN = os.path.join(BASE, "manifest", "VERIFY_LASTRUN.json")

# The suite, with the result line each gate must print when it passes. The EXPECTED string is part
# of the check: a gate that dies before printing, or prints a different tally, is not green.
# 2026-10-21 (v4.8 A1d): the singular internal word for a checking script is reworded to 'check script' in five places (the
# deposit's vocabulary check, verify_repo.py, scans every deposited file that is not a SUITE/HISTORY member, and this
# one is deposited). No logic changed; the plural 'verifiers' (a seal-manifest key) is not matched and is left.
# 2026-10-20 (v4.8 A1a): verify_rebuttal_r2..r11 left SUITE for HISTORY below (policy P1, v4.8_planning/reports/
# build_impact.md 3.4). They answer v4.7 and were never meant to describe v4.8; re-pointing ten of them at a changed
# package converts history into maintenance. The v4.8 check script (r12) joins SUITE LAST, taking over r11's old role: the
# run record is saved just before the final member runs (run_suite), so one pass settles every other member's result
# before the last is judged.
SUITE = [
    ("gate_package.py",        "GATE PASSED"),
    ("qa_manuscript.py",       "0 FAIL"),
    ("scan_claims.py",         "CLAIM SCAN CLEAN"),
    ("verify_repo.py",         "0 FAILED"),
    # 2026-10-20 (v4.8 A1b): the Word-rendered checks (Abstract word count by Word's own count, Research Insights on page 4
    # with no row split, one-page title page and cover letter). They lived only in verify_rebuttal_r7.py, which A1a sealed,
    # so sealing silently dropped them (v4.8_planning/reports/refute_feasibility.md FZ-09). The measures are the shared
    # docxcheck.py's; verify_word.py judges the live package (PKG_VERSION). It needs Word and fails, never skips, without it.
    # ~65 s (Word's first PDF export in a session costs ~50 s). The v4.8 check script (r12) must still be appended AFTER this
    # entry: the run record is saved just before the final member runs, and r12 reads it.
    ("verify_word.py",         "0 FAILED"),
]

# 2026-10-20 (v4.8 A1a): the sealed v4.7 verifiers. They are NOT run by a normal pass: they read live v4.7 inputs that
# v4.8 changes on purpose (CANONICAL_FACTS, the package, DEPOSIT.json) and would go red for the right reasons. They
# are frozen instead, and `--history` re-hashes the freeze (letters, verifiers, frozen inputs, the v4.7 package).
# Same (script, token) shape as SUITE on purpose: verify_repo.py derives its jargon-exempt checker set from the
# union of both lists, by regex over this file, so each entry must stay a ("name.py", "token") tuple at column 4.
HISTORY = [
    ("verify_rebuttal_r2.py",  "0 FAILED"),
    ("verify_rebuttal_r3.py",  "0 FAILED"),
    ("verify_rebuttal_r4.py",  "0 FAILED"),
    ("verify_rebuttal_r5.py",  "0 FAILED"),
    ("verify_rebuttal_r6.py",  "0 FAILED"),
    ("verify_rebuttal_r7.py",  "0 FAILED"),
    ("verify_rebuttal_r8.py",  "0 FAILED"),
    ("verify_rebuttal_r9b.py", "0 FAILED"),
    ("verify_rebuttal_r10.py", "0 FAILED"),
    ("verify_rebuttal_r11.py", "0 FAILED"),
]
SEAL_DIR = os.path.join(BASE, "history", "v4.7_seal")
# 2026-10-21 (v4.8 A1e): the seal manifest is itself PINNED. check_history() re-hashed everything the manifest lists but
# nothing pinned the manifest, so deleting a letter's entry from the manifest and then editing that letter stayed green
# (the independent check's probe A6). md5 of history/v4.7_seal/SEAL_MANIFEST.json as sealed on 2026-10-20. Changing the
# seal on purpose means changing this constant AND the same constant in reconcile_letters.py (H9 requires they agree).
SEAL_MD5 = "e12ae7e19771a872685625d749c5792d"
# 2026-11-11 (cut v4.8 -> v4.9, release v1.2.6): the shipped v4.8 record is sealed too (history/v4.8_seal, written
# once by its make_seal.py). check_history() re-hashes it as H10-H12, and SEAL48_MD5 pins that seal manifest as SEAL_MD5
# pins v4.7's. Changing the v4.8 seal on purpose means changing this constant.
SEAL48_MD5 = "defeece54ceef661499cecfa5faad910"
HISTORY_ROW = "history (H1-H12)"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def expects(out, expect):
    """Does `out` carry the pass token?

    A plain `expect in out` is wrong when the token starts with a digit: "0 FAILED" is a substring of
    "10 FAILED", "20 FAILED", "30 FAILED"... and qa_manuscript.py returns 0 whatever it finds, so that
    substring was the only thing standing between a ten-failure run and a green suite. Anchor the
    token so a digit may not precede it.
    """
    return re.search(r"(?<![0-9])" + re.escape(expect), out) is not None


def run_one(script, expect):
    t0 = time.time()
    # Round 10: the child inherits the cp950 console codepage unless told otherwise, and a gate whose RED
    # path prints a check mark then dies with UnicodeEncodeError before naming the failed check.
    r = subprocess.run([sys.executable, os.path.join(SCR, script)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = (r.stdout or "") + (r.stderr or "")
    return {"script": script, "rc": r.returncode, "ok": r.returncode == 0 and expects(out, expect),
            "secs": round(time.time() - t0, 1), "out": out, "md5": md5(os.path.join(SCR, script))}


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def stored_reads():
    """The read-set of the last --record/--discover, whatever suite it was recorded for (empty if none)."""
    try:
        return list(json.load(io.open(MANIFEST, encoding="utf-8")).get("reads") or [])
    except Exception:
        return []


def save_run(results, reads, hist=None):
    """Write LASTRUN: each script run so far (pass/fail, rc, md5) and the read-set's hashes as they stand now.
    `results` holds the SUITE members only; the history guard's row (v4.8 A1e) is recorded beside them, not among them,
    so "complete" still means "every SUITE member ran"."""
    rec = {"recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "complete": len(results) == len(SUITE), "suite": [s for s, _ in SUITE],
           "results": {r["script"]: {"ok": r["ok"], "rc": r["rc"], "md5": r["md5"]} for r in results},
           "inputs": fingerprint(reads)}
    if hist is not None:
        rec["history"] = {"ok": hist["ok"], "rc": hist["rc"]}
    os.makedirs(os.path.dirname(LASTRUN), exist_ok=True)
    io.open(LASTRUN, "w", encoding="utf-8").write(json.dumps(rec, indent=1))


def history_result():
    """check_history() folded into one row shaped like run_one()'s. 2026-10-21 (v4.8 A1e).

    FAIL CLOSED twice: a check_history that raises is a failed row, not a skipped one, and a run that returns FEWER
    results than there are history checks is not green either (a guard that silently checked less would read as a pass).
    """
    t0 = time.time()
    try:
        res = check_history()
    except Exception as e:                                                       # noqa: BLE001 - reported, never silent
        res = [("H0", False, f"check_history raised {type(e).__name__}: {str(e)[:160]}")]
    bad = [c for c, ok, _d in res if not ok]
    out = "\n".join(("  ok   " if ok else "  FAIL ") + c + ("" if ok else f"  [{d}]") for c, ok, d in res)
    complete = len(res) == len(HISTORY_IDS)
    if not bad and not complete:
        out += f"\n  FAIL H0  [only {len(res)} of the {len(HISTORY_IDS)} history checks ran]"
    ok = not bad and complete
    return {"script": HISTORY_ROW, "rc": 0 if ok else 1, "ok": ok, "secs": round(time.time() - t0, 1), "out": out,
            "md5": md5(os.path.abspath(__file__))}


def run_suite(reads=None):
    """The history guard first (2026-10-21, v4.8 A1e), then the SUITE. The guard's row is results[0]. A red guard does
    not stop the SUITE: the pass reports everything that is red, and fails."""
    reads = stored_reads() if reads is None else reads
    hist = history_result()
    results = []
    for i, (s, e) in enumerate(SUITE):
        if i == len(SUITE) - 1:
            save_run(results, reads, hist)    # the final member reads this: every other member's result, this run
        results.append(run_one(s, e))
    save_run(results, reads, hist)
    return [hist] + results


def report(results, header):
    bad = [r for r in results if not r["ok"]]
    secs = sum(r["secs"] for r in results)
    if not bad:
        print(f"{header}: {len(results)}/{len(results)} green in {secs:.0f}s "
              f"({', '.join(r['script'].replace('.py', '') for r in results)})")
        return 0
    print(f"{header}: {len(results) - len(bad)}/{len(results)} green, {len(bad)} FAILED in {secs:.0f}s\n")
    for r in bad:
        print("=" * 96)
        print(f"FAILED: {r['script']}  (rc={r['rc']})")
        tail = [l for l in r["out"].split("\n") if l.strip()]
        for l in tail[-40:]:
            print("   " + l)
    return 1


# ---------------------------------------------------------------- read-set discovery
def discover():
    """Run each gate under an open() audit hook and record every file it actually reads."""
    hook = os.path.join(SCR, "_discover_hook.py")
    io.open(hook, "w", encoding="utf-8").write(
        "import sys, os, json, runpy\n"
        "SEEN=set()\n"
        "def _h(ev, a):\n"
        "    if ev in ('open','exec','compile') and a and isinstance(a[0], str):\n"
        "        SEEN.add(os.path.abspath(a[0]))\n"
        "sys.addaudithook(_h)\n"
        "tgt=sys.argv[1]; out=sys.argv[2]; sys.argv=[tgt]\n"
        "try: runpy.run_path(tgt, run_name='__main__')\n"
        "except SystemExit: pass\n"
        "except Exception: pass\n"
        # An `import` does not raise a plain `open` audit event, so the shared checkers in
        # ~/.claude/lib were invisible to the first version of this hook and the fast path would
        # have reported UNCHANGED after an edit to pdftext.py or prosecheck.py — a checker change
        # that alters what the suite SEES. Sweep the loaded modules at exit: still derived from the
        # real run, never hand-listed.
        "for _m in list(sys.modules.values()):\n"
        "    _f = getattr(_m, '__file__', None)\n"
        "    if isinstance(_f, str) and _f.endswith('.py'):\n"
        "        SEEN.add(os.path.abspath(_f))\n"
        "json.dump(sorted(SEEN), open(out,'w'))\n")
    seen = set()
    try:
        for script, _ in SUITE:
            tmp = os.path.join(SCR, "_reads.json")
            # Round 8: without an explicit encoding this decodes the child's stdout with the
            # system codepage (cp950 here), and any script that prints an em dash kills the reader
            # thread - the discovery run then loses that script's read-set silently.
            subprocess.run([sys.executable, hook, os.path.join(SCR, script), tmp],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
            if os.path.exists(tmp):
                seen |= set(json.load(open(tmp)))
                os.remove(tmp)
    finally:
        if os.path.exists(hook):
            os.remove(hook)
    # Keep what belongs to this project and the shared checkers; drop the interpreter's own reads.
    keep = []
    for p in seen:
        q = p.replace("\\", "/")
        if "site-packages" in q or "/Lib/" in q or "__pycache__" in q or q.endswith(".pyc"):
            continue
        if not os.path.isfile(p):
            continue
        if q.startswith(BASE.replace("\\", "/")) or "/.claude/lib" in q \
                or "/paper 4/" in q or "/paper 4\\" in p:
            keep.append(p)
    return sorted(set(keep))


def fingerprint(reads):
    # The record must not contain the record. A gate opens VERIFY_FINGERPRINT.json, so it lands in
    # the discovered read-set; writing the file then changes it, and the next --fast sees it as
    # changed and falls through to a full pass every time. The fast path could never say UNCHANGED.
    # The same holds for the run record, which verify_rebuttal_r11.py opens and every full pass rewrites.
    return {p: sha(p) for p in reads
            if os.path.isfile(p) and os.path.abspath(p) not in (os.path.abspath(MANIFEST), os.path.abspath(LASTRUN))}


def cmd_record(reads=None):
    results = run_suite(reads)
    rc = report(results, "full pass")
    if rc:
        print("\nNOT RECORDED — the fingerprint only ever describes a GREEN run.")
        return rc
    if reads is None:
        prev = load_manifest()
        reads = list(prev["reads"]) if prev else discover()
        # Round 10: a reused read-set describes the PREVIOUS package. After a version bump it watches none
        # of the new package's files, so --fast would report UNCHANGED while the shipped files moved.
        _pv = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"',
                        io.open(os.path.join(SCR, "build_submission_v1.py"), encoding="utf-8").read(), re.M).group(1)
        if not any(f"submission package {_pv}" in p.replace("\\", "/") for p in reads):
            print(f"NOT RECORDED - the stored read-set does not cover submission package {_pv}; "
                  f"run --discover to re-derive it")
            return 1
    fp = fingerprint(reads)
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    json.dump({"recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "suite": [s for s, _ in SUITE],
               "results": {r["script"]: r["secs"] for r in results},
               "reads": sorted(fp), "hashes": fp},
              io.open(MANIFEST, "w", encoding="utf-8"), indent=1)
    print(f"recorded: {len(fp)} files fingerprinted -> manifest/VERIFY_FINGERPRINT.json")
    return 0


def load_manifest():
    """Fail CLOSED: a missing, corrupt or empty manifest yields None, which forces the full suite."""
    try:
        m = json.load(io.open(MANIFEST, encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(m, dict) or not m.get("reads") or not m.get("hashes"):
        return None
    if list(m["suite"]) != [s for s, _ in SUITE]:
        return None                      # the suite itself changed; the record does not describe it
    return m


def cmd_fast():
    m = load_manifest()
    if m is None:
        print("fast: no usable fingerprint (missing, corrupt, or the suite changed) — running full pass")
        return report(run_suite(), "full pass")
    changed, gone = [], []
    for p, h in m["hashes"].items():
        if os.path.abspath(p) in (os.path.abspath(MANIFEST), os.path.abspath(LASTRUN)):
            continue          # an older record may still list itself (or the run record); ignore that entry
        if not os.path.isfile(p):
            gone.append(p)
        elif sha(p) != h:
            changed.append(p)
    if not changed and not gone:
        # 2026-10-21 (v4.8 A1e): "nothing the suite reads has changed" is not enough. The sealed v4.7 package, letters and
        # check scripts are not in the suite's read-set, so an edit there left this path green. The history guard is
        # 0.4 s of hashing; it runs before UNCHANGED may be printed, and a red guard fails the pass.
        hr = history_result()
        if not hr["ok"]:
            print(hr["out"])
            print("fast: the HISTORY guard FAILED (a sealed record changed); the tree is NOT reported as current")
            return 1
        print(f"fast: UNCHANGED — none of the {len(m['hashes'])} files the suite reads has changed "
              f"since the green run recorded {m['recorded']}. Full pass not re-run. History guard {HISTORY_IDS[0]}-{HISTORY_IDS[-1]} verified.")
        return 0
    for p in (changed + gone)[:8]:
        print(f"  {'deleted' if p in gone else 'changed'}: {os.path.relpath(p, BASE)}")
    print(f"fast: {len(changed)} changed, {len(gone)} deleted — running the full pass\n")
    return report(run_suite(), "full pass")


def cmd_self_test():
    """Prove --fast NOTICES a change, and prove it reports UNCHANGED when there is none.

    A fast path is only ever seen saying 'unchanged'. That is precisely the state in which it is
    indistinguishable from a fast path that is broken, so both directions are asserted.
    """
    fails = []
    # Counted, not kept. Every assertion site calls ran() exactly once, so the printed tally cannot
    # drift from the number of checks that actually ran - which is what a hand-maintained constant
    # did twice (it read 4/4 over five sites, and its own comment listed six).
    ran = []
    m = load_manifest()
    if m is None:
        return print("self-test: no manifest to test against — run --record first") or 1
    # positive control: an untouched tree must report UNCHANGED
    r = subprocess.run([sys.executable, __file__, "--fast"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    ran.append("positive control")
    if "UNCHANGED" not in (r.stdout or ""):
        fails.append("positive control: an untouched tree did not report UNCHANGED")
    # mutation: touching ONE watched file must stop it reporting UNCHANGED
    victim = next((p for p in m["hashes"] if p.endswith(".md") and os.path.isfile(p)), None)
    ran.extend(["mutation detected", "change named"])
    if not victim:
        fails.append("no watched .md to mutate — cannot test detection")
    else:
        orig = io.open(victim, "rb").read()
        try:
            io.open(victim, "ab").write(b"\n<!-- fingerprint self-test -->\n")
            r = subprocess.run([sys.executable, __file__, "--fast"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            out = (r.stdout or "")
            if "UNCHANGED" in out:
                fails.append(f"MUTATION NOT DETECTED: {os.path.relpath(victim, BASE)} was modified "
                             f"and --fast still reported UNCHANGED")
            elif "changed:" not in out:
                fails.append("a change was detected but not named — the report is unusable")
        finally:
            io.open(victim, "wb").write(orig)
    # the read-set must be non-trivial and must include the package and the gate sources
    reads = " ".join(m["reads"]).replace("\\", "/")
    ran.append("read-set size")
    if len(m["hashes"]) < 60:
        fails.append(f"read-set is only {len(m['hashes'])} files — too small to be the real scope")
    _bsv = io.open(os.path.join(BASE, "scripts", "build_submission_v1.py"), encoding="utf-8").read()
    _pv = re.search(r'^PKG_VERSION\s*=\s*"([^"]+)"', _bsv, flags=re.M).group(1)   # round 7b: derived, was "v4.3"
    ran.append("package in read-set")
    if f"submission package {_pv}" not in reads:
        fails.append("read-set does not include the shipped package")
    # The shared checkers decide what the suite can SEE. An edit to pdftext.py or prosecheck.py
    # changes every PDF- and prose-based verdict, and the first version of the discovery hook missed
    # them entirely because an import raises no plain `open` event. Assert they are watched.
    ran.append("shared checkers in read-set")
    if "/.claude/lib" not in reads:
        fails.append("read-set does not include the shared checkers in ~/.claude/lib — editing "
                     "pdftext.py or prosecheck.py would go unnoticed by --fast")
    ran.append("gate sources in read-set")
    if "scripts/gate_package.py" not in reads and "scripts\\gate_package.py" not in " ".join(m["reads"]):
        fails.append("read-set does not include the gate sources — editing a gate would go unnoticed")
    if fails:
        print("SELF-TEST FAILED:")
        for f in fails:
            print("  x", f)
        return 1
    # The count is DERIVED. It read "4/4" while five assertions ran — a self-test that misreports
    # its own size is the first thing that stops being true when a check is added.
    print(f"verify_all self-test: {len(ran)}/{len(ran)} OK (untouched -> UNCHANGED; a "
          f"mutation IS detected and named; read-set is {len(m['hashes'])} files covering the "
          f"package, the generators, the gate sources and the shared checkers)")
    return 0


# ---------------------------------------------------------------- --history (2026-10-20, v4.8 A1a)
def check_history(base=BASE, pkg_root=None, seal_dir=None, history=None, suite=None, seal48_dir=None):
    """Re-hash the v4.7 seal. Returns [(id, ok, detail)].

    The seal (history/v4.7_seal/SEAL_MANIFEST.json, written once by make_seal.py) records the md5 of every
    R1-R11 letter (.md and .docx), every verify_rebuttal_r*.py and *_mutations.py, six frozen inputs, and the v4.7
    package manifest. A sealed file that changed, vanished, or was replaced fails here, so a v4.8 edit can no longer
    quietly rewrite the history it was built on. Files that are NOT in the seal (the active v4.8 letter, its
    check script) are listed but never failed: they are the live work. H10-H12 (2026-11-11) re-hash the sealed v4.8
    record (history/v4.8_seal): its package manifest, the package against it, and its upload zip.

    Parameters exist so the mutation harness can run the real check against a temp mirror; defaults are the tree.
    """
    pkg_root = pkg_root or os.path.dirname(base)
    seal_dir = seal_dir or os.path.join(base, "history", "v4.7_seal")
    history = [s for s, _ in HISTORY] if history is None else list(history)
    suite = [s for s, _ in SUITE] if suite is None else list(suite)
    out = []

    def add(cid, ok, detail=""):
        out.append((cid, bool(ok), detail))

    def fmd5(p):
        h = hashlib.md5()
        with open(p, "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()

    # H1 - FAIL CLOSED. A missing or empty seal must not read as "nothing to check".
    # 2026-10-21 (v4.8 A1e): ...and a seal that is not THE seal must not either. The manifest's own md5 is pinned
    # (SEAL_MD5), so editing a letter and deleting its entry from the manifest no longer passes.
    try:
        _sp = os.path.join(seal_dir, "SEAL_MANIFEST.json")
        seal = json.load(io.open(_sp, encoding="utf-8"))
        need = ("letters", "verifiers", "frozen_inputs", "package")
        miss = [k for k in need if not seal.get(k)]
        if fmd5(_sp) != SEAL_MD5:
            miss.append(f"md5 {fmd5(_sp)} is not the pinned SEAL_MD5 {SEAL_MD5}")
    except Exception as e:
        seal, miss = None, [f"unreadable: {type(e).__name__}"]
    add("H1", seal is not None and not miss, f"seal manifest missing/empty/changed: {miss}")
    if seal is None or miss:
        return out

    def drift(files, where):
        bad = []
        for name, want in sorted(files.items()):
            p = os.path.join(where, name)
            if not os.path.isfile(p):
                bad.append(f"{name}: MISSING")
            elif fmd5(p) != want:
                bad.append(f"{name}: md5 changed")
        return bad

    # H2 - the letters. H3 - the verifiers and ladders. H4 - the frozen copies of the v4.7 manifests.
    bad = drift(seal["letters"], base)
    # 2026-10-21 (v4.8 A1e): a letter numbered R1-R11 that the seal does not list is a failure, not "active work": only
    # R12 and later may be unsealed. (R9b counts as 9.)
    _late = [n for n in sorted(os.listdir(base))
             if (_m := re.fullmatch(r"RESPONSE_TO_INTERNAL_REVIEW_R(\d+)[a-z]?\.(md|docx)", n))
             and int(_m.group(1)) <= 11 and n not in seal["letters"]]
    add("H2", not bad and not _late, f"{len(bad)} sealed letter file(s): {bad[:4]}; unsealed R1-R11 letter file(s): {_late[:4]}")
    bad = drift(seal["verifiers"], os.path.join(base, "scripts"))
    _lates = [n for n in sorted(os.listdir(os.path.join(base, "scripts")))
              if (_m := re.fullmatch(r"verify_rebuttal_r(\d+)[a-z]?(_mutations)?\.py", n))
              and int(_m.group(1)) <= 11 and n not in seal["verifiers"]]
    add("H3", not bad and not _lates,
        f"{len(bad)} sealed check-script file(s): {bad[:4]}; unsealed R1-R11 check script(s): {_lates[:4]}")
    bad = drift({n: v["md5"] for n, v in seal["frozen_inputs"].items()}, seal_dir)
    add("H4", not bad, f"{len(bad)} frozen input(s): {bad[:4]}")

    # H5 - the v4.7 package manifest; H6 - the package itself against that manifest (content AND the file set).
    # 2026-11-11 (cut v4.8 -> v4.9): the body is pkg_record(), shared with H10/H11 (the sealed v4.8 record), so the two
    # package checks cannot drift apart. H5/H6 test exactly what they tested before.
    def pkg_record(pk):
        """(manifest ok, differences, listed set) for one sealed package record."""
        pdir = os.path.join(pkg_root, pk["dir"])
        pm = os.path.join(pdir, "MANIFEST_checksums.txt")
        man_ok = os.path.isfile(pm) and fmd5(pm) == pk["manifest_md5"]
        bad, listed = [], set()
        if os.path.isfile(pm):
            for ln in io.open(pm, encoding="utf-8"):
                if not ln.strip() or ln.startswith("#"):
                    continue
                h, sz, rel = ln.rstrip("\n").split(None, 2)
                listed.add(rel)
                f = os.path.join(pdir, rel)
                if not os.path.isfile(f):
                    bad.append(f"{rel}: MISSING")
                elif fmd5(f) != h or os.path.getsize(f) != int(sz):
                    bad.append(f"{rel}: differs from the manifest")
            ondisk = {os.path.relpath(os.path.join(d, f), pdir).replace("\\", "/")
                      for d, _, fs in os.walk(pdir) for f in fs} - {"MANIFEST_checksums.txt"}
            bad += [f"{r}: NOT in the manifest" for r in sorted(ondisk - listed)]
        return man_ok, bad, listed

    pk = seal["package"]
    man_ok, bad, listed = pkg_record(pk)
    add("H5", man_ok, "the v4.7 package's MANIFEST_checksums.txt is missing or changed")
    add("H6", not bad and len(listed) == pk["files_listed"],
        f"v4.7 package: {len(bad)} difference(s) {bad[:4]}; {len(listed)} listed vs {pk['files_listed']} sealed")

    # H7 - the v4.7 zip, when the seal recorded one.
    if pk.get("zip_md5"):
        z = os.path.join(pkg_root, pk["zip"])
        add("H7", os.path.isfile(z) and fmd5(z) == pk["zip_md5"], f"{pk['zip']} is missing or changed")
    else:
        add("H7", True, "")

    # H8 - HISTORY and the seal describe the same check scripts, and nothing is in both lists. A check script added to
    # HISTORY without being sealed, or dropped from HISTORY, or left in SUITE as well, would otherwise be invisible.
    sealed_main = {v for v in seal["verifiers"] if not v.endswith("_mutations.py")}
    both = sorted(set(history) & set(suite))
    add("H8", set(history) == sealed_main and not both,
        f"HISTORY vs seal: only in HISTORY {sorted(set(history) - sealed_main)}, only in seal "
        f"{sorted(sealed_main - set(history))}; in both SUITE and HISTORY {both}")

    # H9 - 2026-10-21 (v4.8 A1e). reconcile_letters.py pins the same seal md5. Two hand-typed copies of one fact drift,
    # so the pair is compared here; a missing or unreadable copy fails (fail closed), it is not skipped.
    try:
        _rl = io.open(os.path.join(base, "scripts", "reconcile_letters.py"), encoding="utf-8").read()
        _pin = re.findall(r'^SEAL_MD5\s*=\s*"([0-9a-f]{32})"', _rl, re.M)
    except Exception as e:
        _pin = [f"unreadable: {type(e).__name__}"]
    add("H9", _pin == [SEAL_MD5], f"reconcile_letters.py pins {_pin}, verify_all.py pins {SEAL_MD5}")

    # H10-H12 - 2026-11-11 (cut v4.8 -> v4.9). The shipped v4.8 record: H10 its package manifest, H11 the package folder
    # against that manifest (content, the file set and the sealed count), H12 its upload zip. The seal manifest is pinned
    # (SEAL48_MD5); a missing, unreadable or changed seal fails all three (fail closed), it is never skipped.
    seal48_dir = seal48_dir or os.path.join(base, "history", "v4.8_seal")
    _sp48 = os.path.join(seal48_dir, "SEAL_MANIFEST.json")
    try:
        pk48 = json.load(io.open(_sp48, encoding="utf-8"))["package"]
        why48 = [] if fmd5(_sp48) == SEAL48_MD5 else [f"md5 {fmd5(_sp48)} is not the pinned SEAL48_MD5 {SEAL48_MD5}"]
        why48 += [f"no {k}" for k in ("dir", "manifest_md5", "files_listed", "zip", "zip_md5") if not pk48.get(k)]
    except Exception as e:                                                       # noqa: BLE001 - becomes H10-H12
        pk48, why48 = None, [f"unreadable: {type(e).__name__}"]
    if pk48 is None or why48:
        for cid in ("H10", "H11", "H12"):
            add(cid, False, f"v4.8 seal manifest missing/empty/changed: {why48}")
        return out
    man_ok, bad, listed = pkg_record(pk48)
    add("H10", man_ok, "the v4.8 package's MANIFEST_checksums.txt is missing or changed")
    add("H11", not bad and len(listed) == pk48["files_listed"],
        f"v4.8 package: {len(bad)} difference(s) {bad[:4]}; {len(listed)} listed vs {pk48['files_listed']} sealed")
    z48 = os.path.join(pkg_root, pk48["zip"])
    add("H12", os.path.isfile(z48) and fmd5(z48) == pk48["zip_md5"], f"{pk48['zip']} is missing or changed")
    return out


HISTORY_IDS = [f"H{i}" for i in range(1, 13)]   # 2026-11-11: H10-H12, the sealed v4.8 record
assert HISTORY_ROW == f"history ({HISTORY_IDS[0]}-{HISTORY_IDS[-1]})", HISTORY_ROW


def cmd_history():
    res = check_history()
    for cid, ok, detail in res:
        print(("  ok   " if ok else "  FAIL ") + cid + ("" if ok else f"  [{detail}]"))
    n_bad = sum(1 for _, ok, _d in res if not ok)
    # Unsealed files are the live v4.8 work: say so, so an unexpected one is visible, never fail on them.
    try:
        seal = json.load(io.open(os.path.join(SEAL_DIR, "SEAL_MANIFEST.json"), encoding="utf-8"))
        loose = sorted(n for n in os.listdir(BASE)
                       if re.fullmatch(r"RESPONSE_TO_INTERNAL_REVIEW_R\w+\.(md|docx)", n) and n not in seal["letters"])
        loose += sorted(n for n in os.listdir(SCR)
                        if re.fullmatch(r"verify_rebuttal_r\w+\.py", n) and n not in seal["verifiers"])
        print(f"unsealed (active, not checked here): {loose or 'none'}")
    except Exception:
        pass
    print(f"HISTORY RESULT: {len(res) - n_bad} verified, {n_bad} FAILED")
    return 1 if n_bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--history" in a:
        sys.exit(cmd_history())
    if "--self-test" in a:
        sys.exit(cmd_self_test())
    if "--discover" in a:
        rs = discover()
        print(f"discovered read-set: {len(rs)} files")
        sys.exit(cmd_record(rs))
    if "--record" in a:
        sys.exit(cmd_record())
    if "--fast" in a:
        sys.exit(cmd_fast())
    sys.exit(report(run_suite(), "full pass"))
