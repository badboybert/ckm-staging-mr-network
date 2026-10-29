# -*- coding: utf-8 -*-
"""lib_spec -- specification-note provenance for the v4.8 analysis scripts (2026-10-21, v4.8 A2f).

WHY. An independent check of the v4.8 outputs could prove spec-before-output for only some of the v4.8 analyses (by mtime or an embedded hash) and could
not for three: a spec edited with an editor tool gets a new creation time, a spec amended after the run keeps no record of what
it said when the script ran, and two specs were hashed only in a report written after the run. A spec note is the
pre-registration of an analysis; a pre-registration that can be silently rewritten, or whose state at run time is unknown, is not
one.

THE RULE: SPEC NOTES ARE APPEND-ONLY.
  A spec note (results/v48/*_SPEC.txt, *_PRESPEC*.txt, *_DEVIATIONS.txt) is only ever EXTENDED, with a dated section at the
  end ("DEVIATIONS (appended ...)", "NOTE appended ..."). Existing bytes are never rewritten, not even to correct a typo: a
  correction is a new dated paragraph that says what it corrects. Append with the shell (`cat >> spec <<EOF`), not with an
  editor tool: an editor tool rewrites the file and resets its creation time, which is exactly the evidence lost on 2026-10-21.
  The rule is enforced from the first ledger record onward (below); it cannot be enforced backwards, because before A2f nothing
  recorded what a spec said at run time.

WHAT start() DOES, at the top of every v4.8 analysis script (after its log function exists, before it reads data):
  1. hashes each spec it names (sha256 of the whole file, size, mtime) and writes one line per spec into the script's run log
     (the `log` callable the script passes; stdout when none), and one JSON record per spec into the ledger
     results/v48/logs/spec_provenance.jsonl (override: environment CKM_SPEC_LEDGER, used only by tests);
  2. REFUSES (SystemExit, nothing computed) in these cases, each with its own id:
       SPEC-MISSING  a named spec does not exist;
       SPEC-EDITED   a spec no longer starts with the bytes the ledger recorded for it (it was rewritten, not appended to);
       SPEC-NEWER    a spec is newer than an output this script would overwrite and the ledger holds no earlier record of
                     this script reading this spec (a legacy run, or a spec amended after the outputs were made, with no way
                     to know what it said when they were). A script run whose spec only grew since its last ledger record
                     is allowed: appended notes are the permitted change.
  3. The refusal for SPEC-NEWER can be overridden for ONE specific state of the spec: set CKM_SPEC_ACK to a comma list of the
     first 12+ hex characters of the sha256 of the spec as it is NOW (the prefix is printed in the refusal). The override is
     logged and recorded in the ledger as acked=true. It does not cover SPEC-EDITED and SPEC-MISSING, and a later change of the
     spec invalidates it. It exists so that the first re-run of a legacy analysis is a conscious act, not so that the rule can
     be skipped.

R scripts call the same code through the command line:  python lib_spec.py start --script NAME --spec P [--spec P ...] [--out P ...]
(prints the log lines; exit status 2 and the refusal on stderr when it refuses). One implementation, two callers.

    python lib_spec.py --self-test        scenario test on a temporary tree (no real file is read or written)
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

import glob
import hashlib
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)                                   # independent_build
LEDGER_DEFAULT = os.path.join(BASE, "results", "v48", "logs", "spec_provenance.jsonl")


def _ledger_path():
    return os.environ.get("CKM_SPEC_LEDGER") or LEDGER_DEFAULT


def _abs(p, base):
    return p if os.path.isabs(p) else os.path.join(base, p)


def _rel(p, base):
    try:
        return os.path.relpath(p, base).replace("\\", "/")
    except ValueError:
        return p.replace("\\", "/")


def _stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(t))


def _read_ledger(path):
    recs = []
    if os.path.exists(path):
        for ln in io.open(path, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                recs.append(json.loads(ln))
    return recs


def _refuse(sid, msg):
    raise SystemExit(f"lib_spec REFUSED [{sid}] {msg}")


def start(script, specs, outputs=(), log=None, base=None):
    """Record and check the spec notes `specs` for `script` (pass __file__). `outputs` are the files (or glob patterns) the
    script would overwrite. Returns the list of ledger records written; raises SystemExit on a refusal."""
    base = base or BASE
    name = os.path.basename(script)
    emit = log if callable(log) else print
    ledger = _ledger_path()
    recs = _read_ledger(ledger)
    acks = [a.strip().lower() for a in (os.environ.get("CKM_SPEC_ACK") or "").split(",") if a.strip()]
    outs = []
    for pat in outputs:
        outs += [p for p in glob.glob(_abs(pat, base)) if os.path.isfile(p)]
    new = []
    for sp in specs:
        p = _abs(sp, base)
        rel = _rel(p, base)
        if not os.path.isfile(p):
            _refuse("SPEC-MISSING", f"{name} names the spec '{rel}', which does not exist")
        data = open(p, "rb").read()
        sha = hashlib.sha256(data).hexdigest()
        mt = os.path.getmtime(p)
        mine = [r for r in recs if r["spec"] == rel]
        for r in mine:
            if len(data) < r["size"] or hashlib.sha256(data[:r["size"]]).hexdigest() != r["sha256"]:
                _refuse("SPEC-EDITED", f"{rel} no longer starts with the {r['size']} bytes recorded at {r['run_at']} "
                                      f"(sha256 {r['sha256'][:12]}, read by {r['script']}): it was rewritten, not appended to")
        seen_by_me = [r for r in mine if r["script"] == name]
        newer = sorted(os.path.basename(o) for o in outs if os.path.getmtime(o) < mt)
        acked = False
        if newer and not seen_by_me:
            acked = any(len(a) >= 12 and sha.startswith(a) for a in acks)
            if not acked:
                _refuse("SPEC-NEWER", f"{rel} (mtime {_stamp(mt)}, sha256 {sha[:12]}) is newer than {len(newer)} output(s) {name} "
                                      f"would overwrite ({', '.join(newer[:3])}{'...' if len(newer) > 3 else ''}) and the ledger has "
                                      f"no earlier record of {name} reading it. To re-run knowingly, read the spec and set "
                                      f"CKM_SPEC_ACK={sha[:12]}")
        rec = dict(run_at=_stamp(time.time()), script=name, spec=rel, size=len(data), sha256=sha, mtime=_stamp(mt),
                   n_outputs_existing=len(outs), spec_newer_than_outputs=bool(newer), acked=acked,
                   appended_since_previous_record=bool(seen_by_me))
        os.makedirs(os.path.dirname(ledger), exist_ok=True)
        with io.open(ledger, "a", encoding="utf-8") as w:
            w.write(json.dumps(rec) + "\n")
        recs.append(rec)
        new.append(rec)
        emit(f"[SPEC] {name} reads {rel} sha256={sha} size={len(data)} mtime={_stamp(mt)}"
             f"{' ACKED(CKM_SPEC_ACK)' if acked else ''}"
             f"{' (spec newer than existing outputs; only appended since this script last read it)' if newer and seen_by_me else ''}")
    return new


# ------------------------------------------------------------------ command line (R callers) and self-test
def _cli(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="lib_spec.py")
    ap.add_argument("cmd", choices=["start"])
    ap.add_argument("--script", required=True)
    ap.add_argument("--spec", action="append", required=True)
    ap.add_argument("--out", action="append", default=[])
    ap.add_argument("--base", default=None)
    a = ap.parse_args(argv)
    try:
        start(a.script, a.spec, a.out, log=print, base=a.base)
    except SystemExit as e:
        sys.stderr.write(str(e) + "\n")
        return 2
    return 0


def self_test():
    """Scenarios on a temporary tree. Each refusal must carry its own id; each permitted case must pass and log."""
    tmp = tempfile.mkdtemp(prefix="libspec_")
    os.environ["CKM_SPEC_LEDGER"] = os.path.join(tmp, "ledger.jsonl")
    os.environ.pop("CKM_SPEC_ACK", None)
    spec, out = os.path.join(tmp, "x_SPEC.txt"), os.path.join(tmp, "x.csv")
    io.open(spec, "w", encoding="utf-8", newline="\n").write("SPEC v1\n")
    res, lines = [], []

    def expect(label, want, fn):
        try:
            fn()
            got = "ok"
        except SystemExit as e:
            got = str(e).split("]")[0].split("[")[-1] if "[" in str(e) else "exit"
        res.append((label, want, got))

    def run(s="a.py"):
        return start(s, [spec], [out], log=lines.append, base=tmp)

    expect("S1 first run, no outputs", "ok", run)
    io.open(out, "w").write("1\n")
    os.utime(out, (time.time() + 5, time.time() + 5))                      # output newer than the spec
    expect("S2 spec older than output", "ok", run)
    with io.open(spec, "a", encoding="utf-8", newline="\n") as w:
        w.write("DEVIATIONS (appended)\n")
    os.utime(spec, (time.time() + 10, time.time() + 10))                   # spec now newer than the output
    expect("S3 appended since this script last read it", "ok", run)
    expect("S4 a script that never read it, spec newer than output", "SPEC-NEWER", lambda: run("b.py"))
    sha = hashlib.sha256(open(spec, "rb").read()).hexdigest()
    os.environ["CKM_SPEC_ACK"] = "deadbeefdead"
    expect("S5 ack of another state", "SPEC-NEWER", lambda: run("b.py"))
    os.environ["CKM_SPEC_ACK"] = sha[:12]
    expect("S6 ack of this state", "ok", lambda: run("b.py"))
    os.environ.pop("CKM_SPEC_ACK")
    io.open(spec, "w", encoding="utf-8", newline="\n").write("SPEC v2 (quietly changed)\nDEVIATIONS (appended)\n")
    expect("S7 body rewritten in place", "SPEC-EDITED", run)
    os.environ["CKM_SPEC_ACK"] = hashlib.sha256(open(spec, "rb").read()).hexdigest()[:12]
    expect("S8 ack does not cover SPEC-EDITED", "SPEC-EDITED", run)
    os.environ.pop("CKM_SPEC_ACK")
    os.remove(spec)
    expect("S9 spec missing", "SPEC-MISSING", run)
    log_ok = sum(1 for ln in lines if ln.startswith("[SPEC] ") and "sha256=" in ln and "mtime=" in ln)
    res.append(("S10 log lines carry sha256 and mtime", "4", str(log_ok)))
    bad = [(l, w, g) for l, w, g in res if w != g]
    for l, w, g in res:
        print(f"{'PASS' if w == g else 'FAIL'}  {l}: expected {w}, got {g}")
    return not bad


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        ok = self_test()
        print("lib_spec self-test:", "ALL PASS" if ok else "FAILED")
        sys.exit(0 if ok else 1)
    sys.exit(_cli(sys.argv[1:]))
