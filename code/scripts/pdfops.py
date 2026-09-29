# -*- coding: utf-8 -*-
"""Which strings a PDF page draws INSIDE `[...] TJ` arrays and never with a plain `(...) Tj`.

A reader probe for TJ support is only honest if its string is reachable through a TJ array alone: a Tj-only
extractor would then miss it. Layout changes move strings between the two operators (a two-row legend key is
drawn with Tj, a one-row key with TJ), so the checks derive the probe's status from the content stream on
every run instead of assuming it. Used by verify_rebuttal_r3.py and verify_rebuttal_r10.py.

Handles cairo's output (literal strings in WinAnsi, octal escapes). Run as a script for a self-test.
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

import re
import sys

_LIT = r"\(((?:\\.|[^\\)])*)\)"


def _lit(s):
    s = re.sub(r"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]).decode("cp1252", "replace"), s)
    return s.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")


def tj_only(pdf_path, page=0):
    """Set of literal strings drawn in a TJ array on the page and in no plain Tj."""
    import fitz
    doc = fitz.open(pdf_path)
    try:
        src = b"".join(doc.xref_stream(x) for x in doc[page].get_contents()).decode("latin-1")
    finally:
        doc.close()
    tj = [_lit(p) for m in re.finditer(r"\[((?:" + _LIT + r"|[^\]\(])*)\]\s*TJ", src)
          for p in re.findall(_LIT, m.group(1))]
    plain = [_lit(m.group(1)) for m in re.finditer(_LIT + r"\s*Tj", src)]
    return {p for p in tj if p.strip() and not any(p in s for s in plain)}


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        # a real artifact: Figure 4f's annotation was confirmed TJ-only against the raw stream on 2026-09-24
        f4 = os.path.join(P4_BASE, "figures/Figure4.pdf")
        got = tj_only(f4)
        assert {"36/52", "EUR-significant"} <= got, f"self-test: expected TJ-only parts not found: {sorted(got)[:10]}"
        print("pdfops self-test: OK (Figure 4f annotation is TJ-only)")
    else:
        print(sorted(tj_only(sys.argv[1])))
