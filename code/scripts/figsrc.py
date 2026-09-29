# -*- coding: utf-8 -*-
"""Every in-panel TEXT layer in the figure scripts, parsed from the R source: ONE implementation, imported by
gate_package.py (F27f) and verify_rebuttal_r10.py.

A text layer is a call to geom_text, geom_label, geom_text_repel, geom_label_repel, geom_richtext, rt_text, rt_annot,
or annotate("text" | "label" | "richtext"). For each one this returns the script, line, call, its size= argument
(or "(default)") and its label. The annotation rule (author, 2026-09-25) is that every such layer is size = ANNOT
(7 pt, defined in fig_setup.R); the documented exceptions live in EXCEPTIONS below, keyed by script and label.

Run as a script for a self-test on a fixture that exercises every call form, including nested parentheses, quoted
commas and commented-out calls.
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

import io
import os
import re
import sys

TEXT_CALLS = ["geom_text_repel", "geom_label_repel", "geom_richtext", "geom_text", "geom_label", "rt_text",
              "rt_annot", "annotate"]
# (script, substring of the label argument) -> the size that script may use instead of ANNOT, and why
EXCEPTIONS = {
    ("fig1.R", 'c("Stage 1","Stage 2","Stage 4")'): ("PT(10)", "stage headers: a strip-like role, 10 pt like strips"),
    ("suppfig1.R", "aes:star"): ("FS/.pt + 1.4", "significance asterisks: a symbol, not text"),
}


def _calls(code):
    pat = re.compile(r"(?<![\w.])(" + "|".join(re.escape(c) for c in TEXT_CALLS) + r")\s*\(")
    for m in pat.finditer(code):
        i, depth, q = m.end(), 1, None
        while i < len(code) and depth:
            ch = code[i]
            if q:
                if ch == "\\":
                    i += 1
                elif ch == q:
                    q = None
            elif ch in "\"'":
                q = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
        if depth:
            raise ValueError(f"unbalanced call {m.group(1)} at offset {m.start()}")
        yield m.group(1), m.start(), code[m.end():i - 1]


def _top_args(a):
    out, depth, q, cur = [], 0, None, ""
    for ch in a:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "\"'":
            q = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _strip_comments(src):
    """Blank R comments (outside strings) so a commented-out call is not counted, keeping line numbers."""
    out = []
    for line in src.split("\n"):
        q, cut = None, len(line)
        for i, ch in enumerate(line):
            if q:
                if ch == "\\":
                    continue
                if ch == q:
                    q = None
            elif ch in "\"'":
                q = ch
            elif ch == "#":
                cut = i
                break
        out.append(line[:cut])
    return "\n".join(out)


def _wrappers(code):
    """Local helpers that wrap a text geom, e.g. fig3.R's `.lab_box <- function(...) geom_label(...)`. A call to one
    is a text layer too; without this the parser was blind to every label drawn through a helper (brief audit,
    2026-09-25)."""
    out = []
    for m in re.finditer(r"([.\w]+)\s*<-\s*function\s*\([^)]*\)\s*\{?\s*(" + "|".join(re.escape(c) for c in TEXT_CALLS)
                         + r")\s*\(", code):
        out.append(m.group(1))
    return out


def text_layers(path):
    src = io.open(path, encoding="utf-8").read()
    code = _strip_comments(src)
    rows = []
    wraps = _wrappers(code)
    extra = []
    if wraps:
        # calls to the wrappers (not their definitions), parsed like any text call
        global TEXT_CALLS
        saved = TEXT_CALLS
        TEXT_CALLS = wraps
        try:
            defs = {m.start(1) for m in re.finditer(r"([.\w]+)\s*<-\s*function", code)}
            for name, pos, args in _calls(code):
                if pos in defs:
                    continue
                extra.append((name, pos, args))
        finally:
            TEXT_CALLS = saved
    for name, pos, args in sorted(list(_calls(code)) + extra, key=lambda t: t[1]):
        a = _top_args(args)
        if "..." in a:          # the body of a wrapper: its size comes from the caller, checked there
            continue
        if name == "annotate":
            kind = a[0].strip("\"' ") if a else "?"
            if kind not in ("text", "label", "richtext"):
                continue
            name = f"annotate:{kind}"
        size = next((x.split("=", 1)[1].strip() for x in a if re.match(r"size\s*=", x)), "(default)")
        lab = next((x.split("=", 1)[1].strip() for x in a if re.match(r"label\s*=", x)), "")
        if not lab:
            aes = next((x for x in a if x.startswith("aes(")), "")
            m = re.search(r"label\s*=\s*([^,)]+)", aes)
            lab = "aes:" + m.group(1).strip() if m else aes[:60]
        rows.append({"script": os.path.basename(path), "line": code[:pos].count("\n") + 1, "call": name,
                     "size": re.sub(r"\s+", " ", size), "label": re.sub(r"\s+", " ", lab)})
    return rows


def violations(rows):
    """Rows whose size is not ANNOT and not a documented exception."""
    bad = []
    for r in rows:
        if r["size"] == "ANNOT":
            continue
        exc = [v for (s, lab), v in EXCEPTIONS.items() if s == r["script"] and lab in r["label"]]
        if exc and r["size"] == exc[0][0]:
            continue
        bad.append(r)
    return bad


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        import tempfile
        fx = '''p <- ggplot() +
  geom_text(aes(x, y, label=sprintf("%.2f (F=%.0f)", b, f)), size=ANNOT) +   # a, (b)
  # annotate("text", x=1, y=2, label="commented out", size=PT(9)) +
  annotate("segment", x=0, y=0, xend=1, yend=1) +
  annotate("label", x=1, y=2, label="a, b (c)", size=PT(6)) +
  rt_annot(x=1, y=1, label=paste0("x<br>", rt_p(p, "P = ")), size=ANNOT) +
  geom_label(data=d, aes(x=x, y=y, label=lab), fill="white") +
  .box(data=d, aes(label=z), size=PT(6))
.box <- function(...) geom_label(..., fill="white")
'''
        f = os.path.join(tempfile.mkdtemp(), "fixture.R")
        io.open(f, "w", encoding="utf-8").write(fx)
        rows = text_layers(f)
        calls = [(r["call"], r["size"]) for r in rows]
        assert calls == [("geom_text", "ANNOT"), ("annotate:label", "PT(6)"), ("rt_annot", "ANNOT"),
                         ("geom_label", "(default)"), (".box", "PT(6)")], calls
        assert [r["line"] for r in rows] == [2, 5, 6, 7, 8], [r["line"] for r in rows]
        assert [r["call"] for r in violations(rows)] == ["annotate:label", "geom_label", ".box"], violations(rows)
        print("figsrc self-test: OK (5 text layers incl. a wrapper call; the wrapper body, a commented-out call and a segment ignored; 3 violations)")
    else:
        for p in sys.argv[1:]:
            for r in text_layers(p):
                print(f"{r['script']}:{r['line']} {r['call']} size={r['size']} | {r['label'][:70]}")
