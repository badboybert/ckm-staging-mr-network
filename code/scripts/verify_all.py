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
SUITE = [
    ("gate_package.py",        "GATE PASSED"),
    ("qa_manuscript.py",       "0 FAIL"),
    ("verify_rebuttal_r2.py",  "0 FAILED"),
    ("verify_rebuttal_r3.py",  "0 FAILED"),
    ("verify_rebuttal_r4.py",  "0 FAILED"),
    ("verify_rebuttal_r5.py",  "0 FAILED"),
    ("verify_rebuttal_r6.py",  "0 FAILED"),
    ("verify_rebuttal_r7.py",  "0 FAILED"),
    ("verify_rebuttal_r8.py",  "0 FAILED"),
    ("verify_rebuttal_r9b.py", "0 FAILED"),
    ("verify_rebuttal_r10.py", "0 FAILED"),
    ("scan_claims.py",         "CLAIM SCAN CLEAN"),
    ("verify_repo.py",         "0 FAILED"),
    # LAST, and on purpose (28 September 2026): its F6 reads the run record, which run_suite() writes just before
    # the final member runs, so one pass settles every other member's result before this one is judged.
    ("verify_rebuttal_r11.py", "0 FAILED"),
]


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


def save_run(results, reads):
    """Write LASTRUN: each script run so far (pass/fail, rc, md5) and the read-set's hashes as they stand now."""
    rec = {"recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "complete": len(results) == len(SUITE), "suite": [s for s, _ in SUITE],
           "results": {r["script"]: {"ok": r["ok"], "rc": r["rc"], "md5": r["md5"]} for r in results},
           "inputs": fingerprint(reads)}
    os.makedirs(os.path.dirname(LASTRUN), exist_ok=True)
    io.open(LASTRUN, "w", encoding="utf-8").write(json.dumps(rec, indent=1))


def run_suite(reads=None):
    reads = stored_reads() if reads is None else reads
    results = []
    for i, (s, e) in enumerate(SUITE):
        if i == len(SUITE) - 1:
            save_run(results, reads)          # the final member reads this: every other member's result, this run
        results.append(run_one(s, e))
    save_run(results, reads)
    return results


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
        print(f"fast: UNCHANGED — none of the {len(m['hashes'])} files the suite reads has changed "
              f"since the green run recorded {m['recorded']}. Full pass not re-run.")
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


if __name__ == "__main__":
    a = sys.argv[1:]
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
