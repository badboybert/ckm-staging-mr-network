# -*- coding: utf-8 -*-
"""Order the author-date citations by first appearance across the assembled manuscript
(Introduction -> Methods -> Results -> Discussion -> Conclusions -> Declarations) and emit a Vancouver
numbered reference list (REFERENCES_NUMBERED.md) + an author-date -> number map. Vancouver strings are
read from REFERENCES_MASTER.md so numbering stays in sync with the verified bibliography.

The ordering, the unmatched/uncited scan and the entry format are lib_vancouver.py's, imported rather
than re-implemented (2026-09-28). This file used to carry its own copy over four sections, while the
.docx and the in-text numbers came from lib_vancouver over five: the two agreed only because nothing
was first cited in the Conclusions, and a reference cited in the Declarations would have been numbered
in one and reported uncited by the other."""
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

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_vancouver as VAN

FIG = VAN.FIG

master, order, amap, uncited, unmatched = VAN.scan()

# --- emit numbered list ---
out = [f"# Paper 4 — Numbered reference list (Vancouver, by order of appearance)",
       f"_Auto-generated from REFERENCES_MASTER.md + section files. {len(order)} references cited._\n"]
# Round-7 C115: refcheck.py keys on a "## References" heading, so running it against this file
# returned "0 entries parsed" - a check that could never fail. The heading makes the shipped list
# machine-checkable against PubMed, which is the point of generating it.
out.append("\n## References\n")
out += VAN.reference_list(master, order)

out.append("\n---\n## Author-date -> number map (for in-text replacement)\n")
out += [f"{key} -> [{i}]" for key, i in amap.items()]
if uncited:
    out.append("\n## Master refs NOT cited in the manuscript or its Declarations (check if needed elsewhere):")
    out += [f"- {k}" for k in uncited]
if unmatched:
    out.append("\n## In-text tokens with NO master entry (RESOLVE THESE):")
    out += [f"- {k}" for k in unmatched]

open(os.path.join(FIG, "REFERENCES_NUMBERED.md"), "w", encoding="utf-8").write("\n".join(out))
print(f"wrote REFERENCES_NUMBERED.md: {len(order)} cited, {len(uncited)} uncited, {len(unmatched)} unmatched")
print("ORDER:", ", ".join(f"{i}.{k}" for i, k in enumerate(order, 1)))
if uncited: print("UNCITED:", uncited)
if unmatched: print("UNMATCHED:", unmatched)
