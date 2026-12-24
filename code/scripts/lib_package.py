# -*- coding: utf-8 -*-
"""Shared constants and checks for the submission package and the public deposit (2026-09-28).

One home for facts that more than one script needs, so that the copies cannot drift apart:

  UPLOAD_NAMES      package file -> the name it is uploaded under as an Additional file. The README
                    upload table, the author to-do list and gate F24's expectation map all read it.
  INCLUDE_TWB       whether the Taiwan Biobank waist comparator (analysis steps 30 and 30b) belongs to
                    the deposit and the package README. False = this version does not include it.
  twb_switch_mismatches()    every other INCLUDE_TWB literal in the build tree agrees with this one.
  PER_VARIANT_CONFIRMED, per_variant_controlled()
                    the per-variant files from controlled-access cohorts that may be deposited, and the
                    one test of what such a file is; build_repo.py and verify_repo.py both use them.
  check_additional_files()   gate F24: the Declarations inventory, the upload map, the README upload
                    table and the physical files agree, and each physical file's own heading matches
                    the title the inventory gives it.
  check_deposit_ids()        gate F35: every surface cites the Zenodo concept DOI and nothing else, and
                    every journal-facing surface that cites it names the release that
                    manifest/DEPOSIT.json says the manuscript cites.

The two check functions return failure strings rather than exiting, so gate_package.py reports them
with everything else and a test can call them on synthetic inputs.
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
import os
import re
import subprocess

# 2026-12-23 (P3a, audit M10): the ONE name of the built supplementary workbook that every script reads. The released v4.11 /
# v1.2.7 workbook (manuscript/Supplementary_Tables.xlsx) is the identity reference of build_supp_tables_mech.py only; the
# package and the gates read the S1-S26 workbook it writes. The PACKAGE-side file name is P3b's (copy maps).
SUPP_TABLES_NAME = "Supplementary_Tables_mech.xlsx"
SUPP_TABLES_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manuscript", SUPP_TABLES_NAME)
import sys

# ------------------------------------------------------------------ figure text
# 2026-10-21 (v4.8 A3.0). The figures print every negative number with a true minus, U+2212 (fig_setup.R, fmt_minus). A
# retired value or a number read from a source file is written with the ASCII hyphen-minus: "4.5e-04", "-0.436". Matched
# against figure text as it is drawn, the first is missed (an absence check goes blind) and the second is not found (a
# presence check fails on a correct panel). Every gate that reads a number out of a figure's text layer reads it through
# this one mapping. It maps U+2212 only: en dashes (ranges), hyphens in words and the superscript minus are left alone.
# 2026-10-21 (v4.8 A3.0f, V2's VM2): a retired value printed with the figure dash U+2012 ("4.5e<U+2012>04") was missed by Gate E, which
# looked only for U+2212 and the ASCII hyphen. The mapping now covers every character that can stand in a minus sign: U+2212 true minus,
# U+2010 hyphen, U+2011 non-breaking hyphen, U+2012 figure dash, U+FE63 small hyphen-minus, U+FF0D fullwidth hyphen-minus. NEVER U+2013 or
# U+2014: the en dash marks ranges ("0.44-1.00") and the em dash a break, so mapping them would turn a range into a negative. The soft
# hyphen U+00AD is not mapped here (rung M1a pins it as untouched); F47 does look for it in a sign position (see SIGN_DASHES), and does so for U+2013 as well (A3.0g), which is NEVER mapped here.
MINUS = "\u2212"
MINUS_LIKE = "\u2212\u2010\u2011\u2012\ufe63\uff0d"
_MINUS_LIKE_TABLE = {ord(c): "-" for c in MINUS_LIKE}


def minus_to_hyphen(text):
    """Figure text with each minus-like character (MINUS_LIKE) written as the ASCII hyphen-minus; the character count is unchanged."""
    return (text or "").translate(_MINUS_LIKE_TABLE)


# 2026-10-21 (v4.8 A3.0f, F47; proposed by I1, V2's VM1). The figures draw every negative number with U+2212. Nothing asserted it: a renderer
# that bypassed fmt_minus() would print "-0.31" and only incidental checks (Gate B's md5 of the changed file, F33b's font test) would react,
# none naming the sign. check_figure_minus() reads each figure PDF through the shared reader (pdftext.pdf_text, PyMuPDF's page.get_text, which
# joins the two runs of a negative: each is drawn as the sign in one font subset and the digits in another, and get_texttrace does NOT join
# them) and fails on a dash standing where a sign stands. SIGN_DASHES = the six characters of the brief (U+002D, U+2010, U+2011, U+2012,
# U+FE63, U+FF0D) PLUS U+00AD (kept as harmless) PLUS U+2013 (2026-10-21, v4.8 A3.0g, VF's optional item 6: an en dash used as a minus).
# Why U+00AD is in the set (CORRECTED 2026-10-21, A3.0g; the A3.0f note was wrong): it is NOT what an embedded-Arial hyphen reads back as.
# VF read the 72 pre-A3.0 cairo/Arial hyphen negatives (the real defect: PLAN/scratch/a30/before, fonts ArialMT) with PyMuPDF, pdfminer.six
# and pypdf and got U+002D from all three (scratch/a30f/vf/logs/vf_before_hyphen.log). The U+00AD came from PyMuPDF's own insert_text when
# the ladder drew a hyphen with an embedded font into a copy, i.e. an artefact of the test fixture. The set keeps U+00AD because a soft
# hyphen in a sign position is wrong either way. U+2013 is added to this set ONLY, never to MINUS_LIKE/minus_to_hyphen (which must keep
# an en-dash range a range). Today's 12 renders have no en dash in a sign position (probe 2026-10-21, 0 hits; 6 en dashes in all, none
# before a digit). The look-behind keeps ranges safe: '1.42-1.61' (en dash) has a digit before the dash, '5 - 10' has a space after it.
# The pattern needs a digit, or ".digit", straight
# after the dash and no word character or point straight before it, so "S1-S7", "10-fold", "1e-04" and a range "0.44-1.00" are not signs.
# The check does NOT count today's U+2212 (A3.1+ redraws change it): it asserts only the absence of the wrong characters, and that the reader
# was able to see the figure at all (a blind reader finds no wrong dash). Three guards, each calibrated on the 12 shipped renders on 2026-10-21
# (PyMuPDF 389-1,249 characters per page, pdfminer.six 478-1,414, pypdf 386-1,244; PyMuPDF / pdfminer.six 0.77-0.98; every alphabetic word of
# four or more letters that pdfminer.six finds, 4 to 52 per figure, is also in PyMuPDF's text: 100%):
#   band     characters per page within FIG_TEXT_BAND (floor 150 on 2026-10-21, 50 from A3.1f: see the note at its definition; ceiling 3500): about 2.6x below and 2.8x above the observed range, so an empty reader
#            and a flooded one (font tables read as text) both fail, and a redraw with twice the labels still passes;
#   ratio    PyMuPDF's length / pdfminer.six's within FIG_TEXT_RATIO = (0.6, 1.25), the two APIs being independent readers of the same file;
#   known    at least FIG_KNOWN_MIN alphabetic words of 4+ letters are found by the second reader and at least FIG_KNOWN_FRAC of them are in the
#            first reader's text: the strings "known to be on the figure" are the ones an independent reader sees, so a reader that returns
#            plausible-length junk is caught even inside the band.
SIGN_DASHES = "-\u2010\u2011\u2012\u2013\ufe63\uff0d\u00ad"
# 2026-10-21 (v4.8 A3.1, residue of A3.0g; found by VF rung f3 / C1): an en dash straight after a closing "%", ")" or "]" is a RANGE, not a negative:
# "16%<U+2013>25%", "(0.44)<U+2013>(1.00)" and "25]<U+2013>30" must not trip F47, while "<U+2013>0.31" after a space or "(" still must. The exemption is
# for U+2013 only (the character a range is typed with); a hyphen or any other dash after ")" still counts as a sign.
EN_DASH = chr(0x2013)                                   # written as chr() so that no non-ASCII character stands in the pattern
SIGN_POSITION_RX = re.compile(r"(?<![\w.])[" + SIGN_DASHES.replace(EN_DASH, "") + r"](?=\.?\d)|(?<![\w.%)\]])" + EN_DASH + r"(?=\.?\d)")
# 2026-10-22 (v4.8 A3.1f): the floor was 150, set 2.6x below the smallest of the 12 renders then measured (389). Supplementary Figure S8 is a one-panel figure
# that reads 129 characters per page (pdfminer.six agrees: the ratio guard below passes), so the same rule, 2.6x below the smallest render now measured, gives 50.
# The floor is only the empty-reader tripwire (a rasterised or empty figure reads 0); what makes a read trustworthy is the second-reader ratio and the known-word
# guards below, which are relative to each figure and unchanged.
FIG_TEXT_BAND = (50, 3500)
FIG_TEXT_RATIO = (0.6, 1.25)
FIG_KNOWN_MIN, FIG_KNOWN_FRAC = 3, 0.9
_FIG_WORD_RX = re.compile(r"[A-Za-z]{4,}")


def _pdf_page_count(path):
    import fitz
    with fitz.open(path) as d:
        return max(d.page_count, 1)


def _second_reader(path):
    """The second, independent reader: pdfminer.six (not PyMuPDF). Raises if it is not installed: a check that cannot read must not pass."""
    from pdfminer.high_level import extract_text
    return extract_text(path)


def check_figure_minus(paths, reader, second_reader=None, pages_of=None, min_files=12):
    """Gate F47. `paths` the figure PDFs (main, supplementary, graphical abstract), `reader(path) -> text` the shared reader. Returns failure
    strings: a dash in a sign position (naming the file, the character and the context), or a reader guard failure (band, ratio, known words)
    that leaves that figure UNCHECKED. Never a pass on an unreadable figure. `second_reader` and `pages_of` default to pdfminer.six and PyMuPDF."""
    P = "GATE F [F47 figure minus sign]"
    second_reader = second_reader or _second_reader
    pages_of = pages_of or _pdf_page_count
    fails = []
    if len(paths) < min_files:
        fails.append(f"{P} only {len(paths)} figure PDFs were given (need {min_files}+): the scope is short; UNCHECKED")
    for path in paths:
        name = os.path.basename(path)
        try:
            text = reader(path)
        except Exception as e:                                             # noqa: BLE001 - an unreadable figure is a failure, not a pass
            fails.append(f"{P} {name}: the reader raised {type(e).__name__}: {str(e)[:120]}; UNCHECKED")
            continue
        text = text or ""
        n = pages_of(path)
        cpp = len(text) / n
        guard = []
        if not FIG_TEXT_BAND[0] <= cpp <= FIG_TEXT_BAND[1]:
            guard.append(f"{cpp:.0f} characters per page is outside {FIG_TEXT_BAND[0]}-{FIG_TEXT_BAND[1]} ({'blind' if cpp < FIG_TEXT_BAND[0] else 'flooded'} reader)")
        try:
            other = second_reader(path) or ""
        except Exception as e:                                             # noqa: BLE001
            other = ""
            guard.append(f"the second reader raised {type(e).__name__}: {str(e)[:120]}")
        if other:
            r = len(text) / max(len(other), 1)
            if not FIG_TEXT_RATIO[0] <= r <= FIG_TEXT_RATIO[1]:
                guard.append(f"the reader returned {r:.2f} of the second reader's length (need {FIG_TEXT_RATIO[0]}-{FIG_TEXT_RATIO[1]})")
            known = set(_FIG_WORD_RX.findall(other))
            if len(known) < FIG_KNOWN_MIN:
                guard.append(f"the second reader found only {len(known)} words of 4+ letters (need {FIG_KNOWN_MIN}+): no known string to recover")
            else:
                got = sum(1 for w in known if w in text) / len(known)
                if got < FIG_KNOWN_FRAC:
                    miss = sorted(w for w in known if w not in text)[:4]
                    guard.append(f"the reader recovered {got:.0%} of the {len(known)} words the second reader sees (need {FIG_KNOWN_FRAC:.0%}); missing {miss}")
        elif not any("second reader raised" in g for g in guard):
            guard.append("the second reader returned no text")
        if guard:
            fails.append(f"{P} {name}: reader guard failed, the sign scan below it proves nothing: " + "; ".join(guard))
        for m in list(SIGN_POSITION_RX.finditer(text))[:5]:
            ctx = text[max(0, m.start() - 12): m.end() + 8].replace("\n", " ")
            fails.append(f"{P} {name}: a number is printed as negative with U+{ord(m.group(0)):04X} instead of the true minus U+2212: ...{ctx}... "
                         f"(use fmt_minus() / fmt_axis() from fig_setup.R)")
    return fails


# ------------------------------------------------------------------ text cut by a clip path (2026-10-23, v4.8 A3.4f, gate F49)
# Supplementary Figure S10b printed 'obs=0.727' with its last digit cut at the facet boundary. The text layer held the whole string, so every text-layer gate
# passed (F11, F33b, F42, F47 and the legend comparisons read characters, not what the page shows) and so did the PNG twin's reader, because the PNG is rasterised
# from the PDF and carries the same cut. check_text_clipped() reads each figure's VECTOR layer twice with PyMuPDF: as drawn, and as a text-only copy made from the
# same PDF (every clip operator 'W n' of the page content streams rewritten to a no-op, every piece of line art removed by a page-wide redaction that keeps text). For
# every visible text span it compares the pixels inside the span's box at CLIP_DPI: a pixel that is the span's own colour in the text-only copy and is not the
# drawn figure's is ink the figure hides, whether a clip path cuts it or later artwork (the white strip beside the facet) paints over it. A span hiding
# CLIP_MIN_PX or more such pixels is a failure naming the string.
# The S10b case needed both halves: removing only the clip operators left the digit cut, because the facet's strip background (drawn after the panel) covers the overflow.
# Why ink and not "span box inside clip rectangle": the clip stack at a text span cannot be recovered from PyMuPDF's lists (clip items carry no sequence number, so
# a clip and a span in the same gap of the paint order cannot be ordered), and a span's box is the font's advance box, which exceeds its ink by the side bearings.
# Reader guards: the number of clip operators the rewrite finds must equal the number of clip items PyMuPDF's own interpreter reports (get_drawings(extended=True)),
# the text-only copy must show as many visible spans as the figure, a figure with no visible text span is UNCHECKED, and fewer than min_files figures is a scope failure.
# Tolerance: a glyph may lose up to CLIP_GLYPH_FRAC (1.2% since A3.7) of its ink.
# History (corrected 2026-10-23, v4.8 A3.6). A3.4f set the tolerance to 10% because the g and p of the Figure 1c legend ('Degree-preserving null') lost 7.5% of their ink, and called that a
# benign nick of cairo's text-box clip. It was not: the descenders were painted over by the NEXT layout region (panel d's white background began at the legend's box edge, because panel c's
# bottom margin was 0). A gate whose tolerance is set to pass a real defect is calibrated to the defect. fig1.R now leaves 3 pt below the legend and the loss is gone.
# Calibration on the CLEAN renders only (the 15 shipped figure PDFs at 600 dpi, after that fix, measured 2026-10-23 with the tolerance at zero; spans with fewer than CLIP_MIN_PX hidden pixels are not listed at all):
#   the largest loss anywhere is 3.2%, the 'i' and 'p' of 'adiposity' in Figure 1a, whose descender tip touches the white outline of the BMI box beneath it (16 pixels at 600 dpi);
#   the next is 0.7% (the '>=' in Supplementary Figure S1); every other glyph loses fewer than 3 pixels.
# The two defects this gate exists for lose 7.5% (the Figure 1c legend before the fix) and 16% (the S10b digit before its fix). 5% sat between 3.2% and 7.5%: 1.8 points above the worst clean
# glyph, 2.5 points below the smaller defect. The group P rungs of tools/mutate_a30.py keep the 7.5% case as a mutant (the Figure 1 PDF of 2026-10-23, before the fix) and require F49 to name it.
# RE-CALIBRATED 2026-10-23 (v4.8 A3.7). V8 showed that a tolerance of 5% was set ABOVE a real defect: the 3.2% collision of 'adiposity' with the BMI box was a real, visible near-touch, and a
# 3% cut passed. That collision was fixed (fig1.R sets the Figure 1a stage descriptions 1.1 units, 1 pt, higher), and the tolerance was set again on the clean renders only:
#   the 15 shipped figure PDFs, measured with the tolerance at zero (spans with fewer than CLIP_MIN_PX hidden pixels are not listed), now hold ONE glyph that loses ink: the '>=' of
#   Supplementary Figure S1, 0.7% (4 pixels at 600 dpi). Nothing else loses as many as 3 pixels, and the 'adiposity' glyphs of Figure 1a lose none.
#   CLIP_GLYPH_FRAC = 1.2% is 0.5 points above the worst clean glyph. Hand-made cuts that must trip, by exact id (tools/mutate_a30.py group R): the real 3.2% collision of A3.6 (the pre-fix Figure 1),
#   a white box over the 'g' of the Figure 1c legend tuned to about 3% and one tuned to 1.5 x the tolerance (1.8%), and the 7.5% and 16% defects above.

CLIP_DPI = 600
CLIP_MIN_PX = 3
CLIP_GLYPH_FRAC = 0.012       # a glyph that loses this share of its ink or more is cut; calibration above (A3.7: was 0.05)
_CLIP_OP_RX = re.compile(rb"\bW\*?[ \t\r\n]+n\b")
_CLIP_NEAR_TEXT = 90          # sum over R, G, B of |pixel - span colour| for a pixel to count as the span's own colour
_CLIP_HIDDEN = 240            # sum over R, G, B of |drawn pixel - span colour| above which the drawn figure no longer shows the span's colour there


def clip_free_copy(path):
    """-> (fitz.Document with every clip operator made a no-op, number of operators rewritten). Page content streams and Form XObjects only."""
    import fitz
    doc = fitz.open(path)
    xrefs = set()
    for pno in range(doc.page_count):
        xrefs.update(doc[pno].get_contents())
    xrefs.update(x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "Subtype")[1] == "/Form")
    n = 0
    for x in sorted(xrefs):
        s = doc.xref_stream(x)
        s2, k = _CLIP_OP_RX.subn(b"n", s)
        if k:
            doc.update_stream(x, s2)
            n += k
    return doc, n


def _clip_items_seen(path):
    import fitz
    with fitz.open(path) as d:
        return sum(1 for pg in d for it in pg.get_drawings(extended=True) if it["type"] == "clip")


def _visible_spans(page):
    return [(s, "".join(chr(c[0]) for c in s["chars"])) for s in page.get_texttrace()
            if s.get("type") != 3 and "".join(chr(c[0]) for c in s["chars"]).strip()]


def text_only_copy(path):
    """-> (fitz.Document of the figure with every clip operator a no-op and every piece of line art removed, so only its text is drawn; clip operators rewritten)."""
    import fitz
    doc, n = clip_free_copy(path)
    for pg in doc:
        pg.add_redact_annot(pg.rect)
        pg.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=fitz.PDF_REDACT_TEXT_NONE)
    data = doc.tobytes()
    doc.close()
    return fitz.open("pdf", data), n


def _hidden_masks(dl0, dl1, box, mat, col):
    """(solid, hidden) boolean arrays over `box`: solid = the span's own colour, fully opaque, in the text-only render dl1; hidden = solid there and not the span's colour in the drawn figure dl0."""
    import fitz
    import numpy as np
    a = dl0.get_pixmap(matrix=mat, clip=box, alpha=False)
    b = dl1.get_pixmap(matrix=mat, clip=box, alpha=True)
    A = np.frombuffer(a.samples, dtype=np.uint8).reshape(a.height, a.width, 3).astype(int)
    B = np.frombuffer(b.samples, dtype=np.uint8).reshape(b.height, b.width, 4).astype(int)
    solid = (B[..., 3] >= 250) & (np.abs(B[..., :3] - col).sum(-1) <= _CLIP_NEAR_TEXT)
    return solid, solid & (np.abs(A - col).sum(-1) >= _CLIP_HIDDEN)


def clipped_text_ink(path, dpi=CLIP_DPI):
    """-> (spans_examined, [(page, text, bbox, hidden_pixels, worst_character, its_hidden_share), ...] for every visible text span with a glyph that loses CLIP_GLYPH_FRAC
    of its ink, clips_rewritten, spans_in_text_only_copy).
    The text-only copy is rendered with a transparent background, so a solid (opaque) pixel in it is ink of some span and white text on a white page is not
    mistaken for background. A solid pixel of the span's own colour that the figure as drawn does not show there is hidden ink; a span with fewer than
    CLIP_MIN_PX hidden pixels is passed at once, and for the others each glyph's hidden share of its own ink is measured (a descender tip that touches the next object loses a few per cent: see
    the calibration)."""
    import fitz
    import numpy as np
    only, n_clips = text_only_copy(path)
    mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    examined, lost, spans_only = 0, [], 0
    with fitz.open(path) as drawn:
        for pno in range(drawn.page_count):
            pg0, pg1 = drawn[pno], only[pno]
            spans = _visible_spans(pg0)
            examined += len(spans)
            spans_only += len(_visible_spans(pg1))
            dl0, dl1 = pg0.get_displaylist(), pg1.get_displaylist()
            for s, text in spans:
                col = np.array([round(v * 255) for v in s["color"]])
                _, hid = _hidden_masks(dl0, dl1, fitz.Rect(s["bbox"]) + (-1, -1, 1, 1), mat, col)
                px = int(hid.sum())
                if px < CLIP_MIN_PX:
                    continue
                worst = ("", 0.0)
                for c in s["chars"]:
                    if not chr(c[0]).strip():
                        continue
                    solid, hid_c = _hidden_masks(dl0, dl1, fitz.Rect(c[3]) + (-1, -1, 1, 1), mat, col)
                    if solid.sum() and hid_c.sum() >= CLIP_MIN_PX:
                        share = float(hid_c.sum()) / float(solid.sum())
                        if share > worst[1]:
                            worst = (chr(c[0]), share)
                if worst[1] >= CLIP_GLYPH_FRAC:
                    lost.append((pno + 1, text, tuple(round(v, 1) for v in s["bbox"]), px, worst[0], round(worst[1], 3)))
    only.close()
    return examined, lost, n_clips, spans_only


def check_text_clipped(paths, min_files=12):
    """Gate F49. `paths` the figure PDFs. Returns failure strings: a text span that loses ink to a clip path (naming the file, the string and its box), or a reader
    guard failure that leaves a figure UNCHECKED (the clip operators found differ from the clip items PyMuPDF sees; no visible text span; unreadable file)."""
    P = "GATE F [F49 text cut by a clip path]"
    fails = []
    if len(paths) < min_files:
        fails.append(f"{P} only {len(paths)} figure PDFs were given (need {min_files}+): the scope is short; UNCHECKED")
    for path in paths:
        name = os.path.basename(path)
        try:
            examined, lost, n_clips, n_only = clipped_text_ink(path)
            seen = _clip_items_seen(path)
        except Exception as e:                                             # noqa: BLE001 - an unreadable figure is a failure, not a pass
            fails.append(f"{P} {name}: the reader raised {type(e).__name__}: {str(e)[:120]}; UNCHECKED")
            continue
        if seen != n_clips:
            fails.append(f"{P} {name}: the clip reader rewrote {n_clips} clip operators but PyMuPDF's interpreter reports {seen} clip items; blind reader, UNCHECKED")
        if examined == 0:
            fails.append(f"{P} {name}: no visible text span was found (a rasterised or empty figure); UNCHECKED")
        elif n_only != examined:
            fails.append(f"{P} {name}: the text-only copy shows {n_only} text spans but the figure has {examined}; the reference render lost text, UNCHECKED")
        for pg, text, bb, px, ch, share in lost[:5]:
            fails.append(f"{P} {name}: '{text}' (page {pg}, box x {bb[0]}-{bb[2]} pt, y {bb[1]}-{bb[3]} pt) has its glyph '{ch}' cut: {share:.0%} of its ink is hidden "
                         f"({px} pixels of the span at {CLIP_DPI} dpi) by the clip path of its panel or by artwork drawn over it; move the label inside the panel or widen the panel limits")
    return fails


# ------------------------------------------------------------------ non-breaking statistics tokens (2026-10-23, v4.8 A3.6)
# A 'P = 0.27', 'ρ = 0' or '1 × 10⁻³' typed with ordinary spaces can break across two lines in Word (an independent check of A3.3 found 5 such split tokens on pp. 60-63 of the manuscript
# and 29 plain-space tokens; verify_word W9 now reads every one from Word's layout). nbsp_stat_tokens() puts U+00A0 around the comparator of every P / ρ expression and
# around the '×' of every '<number> × 10<exponent>' expression, and leaves everything else alone. It is the ONE implementation: the generators of TABLES.md and of the Research
# Insights table call it when they write, so a token a generator composes can never be typed with plain spaces again. It is idempotent.
_NB = "\u00a0"
# A3.7 (2026-10-23): the same for the other statistic tokens ('z = +0.07', 'q = 0.03', 'F = 30', 'I² = 0.97', 'χ² = 4.1'; italic *z* / *q* / *F* too). V8 found z, I² and q tokens typed with
# plain spaces and split in Word (Table 1 row 6 among them). A bare z, q or F counts only when no letter or asterisk precedes it, so 'HF = 3' or 'Sq = 1' is not a token.
_NB_CMP_RX = re.compile(r"(\*[PzqF]\*|(?<![A-Za-z*])[PzqF](?![A-Za-z])|(?:\*I\*|I)²|(?:\*χ\*|χ)²|ρ)([ \u00a0]*)([=<>≤≥])([ \u00a0]*)(?=[−\-+]?\d)")
_NB_X10_RX = re.compile(r"(\d)([ \u00a0]*)×([ \u00a0]*)(?=10(?:<sup>|[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]))")


def nbsp_stat_tokens(text):
    """`text` with a non-breaking space around the comparator of every P / ρ / z / q / F / I² / χ² expression and around the × of every '<number> × 10<exponent>' expression."""
    # only an EXISTING space is replaced: 'P=0.3' (no space to break) is left as typed, so no space is ever added to a text
    text = _NB_CMP_RX.sub(lambda m: m.group(1) + (_NB if m.group(2) else "") + m.group(3) + (_NB if m.group(4) else ""), text)
    return _NB_X10_RX.sub(lambda m: m.group(1) + (_NB if m.group(2) else "") + "×" + (_NB if m.group(3) else ""), text)


def plain_space_stat_tokens(text):
    """The P / ρ / z / q / F / I² / χ² / '× 10' expressions of `text` that still carry an ordinary space around their comparator or ×: [(token, context)]. Zero spaces ('P=0.3') cannot break and are not listed."""
    out = []
    for rx in (_NB_CMP_RX, _NB_X10_RX):
        for m in rx.finditer(text):
            if " " in m.group(0):
                out.append((m.group(0) + text[m.end(): m.end() + 10], text[max(0, m.start() - 20): m.start()]))
    return out


# ------------------------------------------------------------------ normal-theory P of a multivariable-IVW estimate (2026-10-25, v4.8 A5.1, author default 1 = decision D9)
# D9: every multivariable-IVW estimate whose interval is beta +/- 1.96 SE carries the two-sided NORMAL-theory P of z = beta / SE, the convention of the interval beside it (and of the univariable IVW
# P). The source files record a t-based P (df = nsnp - k) for the same fits; that stays the recorded source value and no reader-facing surface prints it. Bootstrap, permutation and Monte-Carlo
# P values follow their own procedures and are not touched (D9: "not a universal rule"). This is the ONE implementation: the workbook builder (S3, S3b, S12b) and the manuscript checks call it;
# a P is derived from b and se, never typed. lib_v48_facts.q1 derives Q1's p_normal by the same formula (tools/mutate_a30.py group V asserts the two agree to the last digit).
import math as _math

NORMAL_Z975 = 1.96


def p_normal_from_z(z):
    """Two-sided normal-theory P of a z statistic."""
    return _math.erfc(abs(float(z)) / _math.sqrt(2))


def mvmr_ivw_normal_p(b, se, lo=None, hi=None, z975=NORMAL_Z975, tol=1e-6, what="a multivariable-IVW estimate"):
    """The normal-theory P of b / se for a multivariable-IVW estimate. When its interval is given (lo, hi), the interval must BE b -/+ z975 * se (to `tol`): a t-based or bootstrap interval is a
    different convention, and printing a normal P beside it would be the incoherence D9 removes, so the call refuses (ValueError) instead of converting it."""
    b, se = float(b), float(se)
    if not se > 0:
        raise ValueError(f"{what}: standard error {se!r} is not positive")
    if lo is not None and hi is not None and (abs(float(lo) - (b - z975 * se)) > tol or abs(float(hi) - (b + z975 * se)) > tol):
        raise ValueError(f"{what}: the interval ({lo}, {hi}) is not beta -/+ {z975} SE ({b - z975 * se:.6f}, {b + z975 * se:.6f}); the normal-theory P is for a normal interval only")
    return p_normal_from_z(b / se)


# ---- gate F52 (2026-10-25, v4.8 A5.1): the workbook prints the normal-theory P beside every multivariable-IVW estimate it tabulates
# The sheets S3 (Direct), S3b (IVW), S9 (Direct) and the S12 refit block (P) each print a multivariable-IVW beta; the P beside it must be the normal-theory P of beta / SE (mvmr_ivw_normal_p), to a
# relative 1e-6, whether the SE is printed in the sheet (S3, S9, S12) or looked up in the analysis file by exposure and beta (S3b prints no SE). A t-based P beside a normal interval is the
# incoherence D9 removes. Blind-reader guards: each table must be found and hold at least the given number of rows, and the SE lookup must be unique.
MVMR_P_TABLES = (
    # (sheet prefix, beta header, SE header or None, P header, minimum rows)
    ("S3_", "Direct \u03b2", "Direct SE", "Direct P", 10),
    ("S3b_", "IVW \u03b2", None, "IVW P", 10),
    ("S9_", "Direct \u03b2", "Direct SE", "Direct P", 15),
    ("S12_", "Direct \u03b2 (MVMR-IVW)", "SE", "P", 12),
)


def check_mvmr_normal_p(workbook_path, robust_csv_rows, tables=MVMR_P_TABLES, rel=1e-6):
    """Failure strings for the workbook's multivariable-IVW P values. robust_csv_rows: the rows of results/v48/mvmr_robust_v48.csv (dicts), used for the SE of S3b."""
    import openpyxl
    fails = []
    ivw = [r for r in robust_csv_rows if r["estimator"] == "MVMR-IVW"]
    wb = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        for prefix, hb, hs, hp, min_rows in tables:
            sheets = [ws for ws in wb.worksheets if ws.title.startswith(prefix)]
            if len(sheets) != 1:
                fails.append(f"GATE F [D9 workbook P] {prefix}: {len(sheets)} sheets start with it, expected 1 (blind reader)")
                continue
            rows = list(sheets[0].iter_rows(values_only=True))
            n_checked = 0
            for hi, row in enumerate(rows):
                cells = [c for c in row]
                if hb not in cells or hp not in cells or (hs is not None and hs not in cells):
                    continue
                jb, jp = cells.index(hb), cells.index(hp)
                js = cells.index(hs) if hs is not None else None
                for r in rows[hi + 1:]:
                    if r[0] is None or not isinstance(r[jb], (int, float)):
                        break
                    b, p = float(r[jb]), r[jp]
                    if js is not None:
                        se = float(r[js])
                    else:
                        hit = [x for x in ivw if abs(float(x["b"]) - b) < 1e-9]
                        if len(hit) != 1:
                            fails.append(f"GATE F [D9 workbook P] {sheets[0].title}: beta {b!r} matches {len(hit)} multivariable-IVW rows of the analysis file, expected 1")
                            continue
                        se = float(hit[0]["se"])
                    want = p_normal_from_z(b / se)
                    n_checked += 1
                    if isinstance(p, str):
                        ok = p.startswith("<") and want < 1e-299
                    else:
                        ok = abs(float(p) - want) <= rel * want
                    if not ok:
                        fails.append(f"GATE F [D9 workbook P] {sheets[0].title}: P {p!r} beside beta {b:.4f} (SE {se:.4f}) is not the normal-theory P {want:.3e}")
            if n_checked < min_rows:
                fails.append(f"GATE F [D9 workbook P] {sheets[0].title}: only {n_checked} multivariable-IVW rows were found, expected at least {min_rows} (blind reader)")
    finally:
        wb.close()
    return fails


# ------------------------------------------------------------------ internal workflow labels in shipped data (2026-10-23, v4.8 A3.4f, gate F50)
# figures/data/fig4_comparators.csv shipped in Source_Data and in the deposit with 'read by X1', 'B6 re-read' and 'gate F41' in its cells, and the workbook's Contents row and the S13b
# caption said 'formerly a panel of the former main Figure 4'. Those are notes between the people and agents who built a version, not a journal-facing description of the data.
# check_internal_labels() reads every Source_Data CSV and every string cell of the workbook and names each label it finds.
# The agent ids are the ones this workflow uses (X1, B1-B7, V1-V7, L1-L5); a spreadsheet cell address that looks like one must be written 'cell L9' (the pattern skips 'cell ', 'row '
# and 'column ' before an id), and I1, I2 and G1 are not in the list because 'I2' is the heterogeneity statistic a column header carries.
INTERNAL_LABEL_PATTERNS = {
    "agent id": re.compile(r"(?<!cell )(?<!row )(?<!column )(?<![\w.-])(?:X1|B[1-7]|V[1-7]|L[1-5])(?![\w.-])"),
    "gate id": re.compile(r"\b[Gg]ate F\d+[a-z]?\b"),
    "formerly": re.compile(r"\bformerly\b|\bformer main Figure\b"),
    "step id": re.compile(r"\bA[0-9]\.\d+[a-z]?\b"),
    "scratch path": re.compile(r"scratch/"),
    "read by": re.compile(r"\bread by [A-Z]\d\b|\b[A-Z]\d re-read\b|\bre-read by\b"),
    # A3.6 (2026-10-23): fig4_comparators.csv shipped an inference in a cell that should state what a source says ('the outcome is probably that BBJ dataset (inference, not stated by Li)',
    # 'Probably the same BBJ outcome dataset as Li 2024'). A data cell states what the source prints; what we conclude from it belongs in the manuscript.
    "inference": re.compile(r"\b[Pp]robabl[ey]\b|\(inference\b"),
}


def internal_labels(text):
    """-> [(pattern name, the label, 40 characters of context either side)] for every internal workflow label in `text`."""
    out = []
    for name, rx in INTERNAL_LABEL_PATTERNS.items():
        for m in rx.finditer(text):
            out.append((name, m.group(0), text[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")))
    return out


def check_internal_labels(items, min_items=30):
    """Gate F50. `items` is {name: text} for every Source_Data CSV and for the workbook (one item per sheet, its string cells joined by newlines). Returns failure strings, one per
    label found, and a scope failure when fewer than min_items items were given (a reader that opened nothing finds nothing)."""
    P = "GATE F [F50 internal labels in shipped data]"
    fails = []
    if len(items) < min_items:
        fails.append(f"{P} only {len(items)} Source_Data files and workbook sheets were read (need {min_items}+): the scope is short; UNCHECKED")
    for name in sorted(items):
        shown = {}
        found = internal_labels(items[name])
        if name.startswith("Supplementary_Tables.xlsx/"):                  # A3.7: a workbook cell is read by people; Source_Data CSVs keep their analysis-file tokens
            found = found + workbook_id_labels(items[name])
        for kind, label, ctx in found:
            shown[kind] = shown.get(kind, 0) + 1
            if shown[kind] <= 3:                                           # up to three per kind, so a file with many agent ids still names its gate id
                fails.append(f"{P} {name}: {kind} '{label}' in a journal-facing data file: ...{ctx}...")
    return fails


# ------------------------------------------------------------------ A3.7 (2026-10-24): workbook-only internal ids, the East Asian MVMR table number, the retired 'direction, not magnitude' rule
# The workbook is read as a table by reviewers, so a cell must not carry an analysis-file token. The Source_Data CSVs are machine-readable copies and legitimately keep them
# ('est', 'cs-0.3', 'qhet'), so these patterns apply to the workbook items of gate F50 only (check_internal_labels, items named 'Supplementary_Tables.xlsx/...').
WORKBOOK_ID_PATTERNS = {
    "analysis-file token": re.compile(r"\bqhet\b|\bunitvar\b|\bgencov0\b|\bcs[-+]0\.3\b|\bcorBX_shipped\b|\bnaive_all5\b|\binv_unitvar\b|\bcondF_(?!v48\b)\w+|\bpcor\b"),
    "prespecification model id": re.compile(r"\bS[1-6]_(?:bmi_cad|enzan_primary|enzan_S1|noT2Dsig_bmi|pool5|strict_clump)\b"),
    # A4 (F1, 2026-10-24): the European multivariable models' analysis ids. S3 and S3b printed them in their Model column until the reader labels of build_supp_tables._EUR_MODEL replaced them (V9, minor).
    # Word-bounded, so 'ApoB_CAD_full' (S9's own label) is not read as 'CAD_full'.
    "model code name": re.compile(r"\b(?:CAD_BMI_T2D|HF_via_CAD|Stroke_full|CAD_full)\b"),
}


def workbook_id_labels(text):
    """-> [(pattern name, the token, context)] for every analysis-file token in the text of one workbook sheet."""
    out = []
    for name, rx in WORKBOOK_ID_PATTERNS.items():
        for m in rx.finditer(text):
            out.append((name, m.group(0), text[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")))
    return out


# The supplementary table that holds the prespecified East Asian multivariable fits. ONE constant: build_supp_tables.py names the sheet from it, build_tables.py (Table 1 row 2)
# calls it, and build_supp_tables asserts it is the next number after the last existing sheet, so the numbering stays 1..N (gate F37 [range basis]).
EAS_MVMR_TABLE = 23
EAS_MVMR_CALLOUT = f"Supplementary Table S{EAS_MVMR_TABLE}"

# The retired reading rule for the heart-failure subtype edges (author decision, A3.2): subtype edges are compared by the between-subtype tests, not 'read on direction, not magnitude'.
# Gate F51 fails on any surviving form of it in a workbook cell or a manuscript source. The pattern allows any run of whitespace (NBSP included) and an optional comma.
# A4 (F1, 2026-10-24; V9's minor finding): the literal phrases missed 'read on direction and not on magnitude' and 'interpreted for direction only, not magnitude'. The last alternative is a PROXIMITY
# pattern: 'direction(s)' ... 'not' (or 'rather than', 'instead of') ... 'magnitude(s)' inside one clause (no full stop, semicolon, colon, question or exclamation mark between them; at most 60 characters
# before the negation and 40 after it). Two sentences of the real texts match it and are allowed by name below, each with a dated reason; any other match fails.
RETIRED_DIRECTION_RULE_RX = re.compile(r"\bdirections?[\s ]*,?[\s ]*(?:not|rather[\s ]+than)[\s ]+magnitudes?\b"
                                       r"|\bread[\s ]+as[\s ]+directions[\s ]+rather[\s ]+than[\s ]+magnitudes\b"
                                       r"|\bdirections?\b[^.;:!?]{0,60}?\b(?:not|rather[\s ]+than|instead[\s ]+of)\b[^.;:!?]{0,40}?\bmagnitudes?\b", re.I)
# {matched clause, lower case, whitespace collapsed: why it is allowed}. A match is looked up by its own text, so the allowance is as narrow as the sentence: a changed word is a new match.
RETIRED_DIRECTION_ALLOWED = {
    # 2026-10-24 (A4f, author decision D8): the allowance for S17's "direction and range, not a firm magnitude" was REMOVED. The note now states the actual estimator disagreement
    # (build_supp_tables.py, S17), and the old sentence, restored anywhere, fails this gate.
    # 2026-10-25 (v4.8 A5.1): the one remaining allowance (METHODS.md, "only the direction is interpreted, not the magnitude difference", the rule for HbA1c and eGFR) is REMOVED too. The rewritten Methods
    # (W2 block 13) say it once, in the scale paragraph ("read on sign only"), and no surface carries the phrase; an allowance nothing uses is a hole, so the table is empty and the clause fails everywhere.
}


def _f51_key(t):
    return " ".join(t.replace("\u00a0", " ").split()).lower()


def retired_direction_rule(items):
    """Gate F51. `items` is {name: text}. Returns failure strings, one per occurrence of the retired rule, and a scope failure when `items` is empty or holds no workbook sheet."""
    P = "GATE F [F51 retired rule 'direction, not magnitude']"
    fails = []
    if not items:
        return [f"{P} nothing was read; UNCHECKED"]
    if not any(k.startswith("Supplementary_Tables.xlsx/") for k in items):
        fails.append(f"{P} no workbook sheet was read; UNCHECKED")
    for name in sorted(items):
        for m in RETIRED_DIRECTION_RULE_RX.finditer(items[name]):
            if _f51_key(m.group(0)) in RETIRED_DIRECTION_ALLOWED:
                continue
            fails.append(f"{P} {name}: '{m.group(0)}': ...{items[name][max(0, m.start() - 40): m.end() + 40]!r}...")
    return fails


# ------------------------------------------------------------------ deposit requirements (2026-10-21, v4.8 A3.0g)
# build_repo.py derives requirements.txt from the imports of the deposited code. Two defects found by VF: (1) the old pattern read prose in
# docstrings ("from a seeded RNG", "from stringent null SNPs", "from the SAME exposure ...") as imports, which is where the junk names
# 'a', 'stringent' and 'the' came from; a from-line is an import only when it reads "from X import". (2) an import name the builder could not
# resolve to an installed distribution was dropped with a printed line, so pdfminer (needed by gate F47, lib_package._second_reader) vanished
# from the staged requirements.txt and a deposited gate would report F47 UNCHECKED. dropped_import_problems() makes a dropped name that is a
# real module outside the standard library a build failure unless it is on an explicit allow-list of the shared toolkit that the deposit
# does not ship (the README says gate_package.py "imports shared PDF/prose readers from the authors' toolkit").
IMPORT_RX = re.compile(r"^\s*(?:import\s+|from\s+(?=[\w.]+\s+import\b))([A-Za-z_][\w.]*)", re.M)
SHARED_LIB_DIR = SHARED_LIB
SHARED_LIB_ALLOW = {"docxcheck": "verify_word.py's Word read-back helper, in the authors' shared toolkit (SHARED_LIB_DIR); the deposit does not ship it"}


def import_names(text):
    """Top-level module names imported by `text` (an import line, or a 'from X import' line; prose that starts with 'from' is not one)."""
    return {m.group(1).split(".")[0] for m in IMPORT_RX.finditer(text)}


def dropped_import_problems(unresolved, allow=None, shared_dir=SHARED_LIB_DIR, find_spec=None):
    """Failure strings for the names build_repo dropped from requirements.txt: a name that importlib can find (outside the standard library; the
    deposit's own modules are never in the list) is a failure unless it is in `allow` AND lives in `shared_dir`. Names importlib cannot find
    (a docstring word) are fine."""
    import importlib.util
    allow = SHARED_LIB_ALLOW if allow is None else allow
    find_spec = find_spec or importlib.util.find_spec
    out = []
    for n in unresolved:
        try:
            spec = find_spec(n)
        except (ImportError, ValueError, AttributeError):
            spec = None
        if spec is None:
            continue
        where = (getattr(spec, "origin", None) or "").replace("\\", "/")
        if n in allow and where.lower().startswith(shared_dir.lower()):
            continue
        out.append(f"'{n}' is dropped from requirements.txt but importlib finds it at {where or '(namespace)'}"
                   + (": it is on the allow-list but not in the shared toolkit folder" if n in allow else
                      ": map it to its distribution in build_repo.PIP, or allow-list it if it is a shared-toolkit module the deposit does not ship"))
    return out


# ------------------------------------------------------------------ Additional files
# The package keeps its descriptive file names; these are the names the files are given at upload.
UPLOAD_NAMES = {
    "02_cover_declarations/STROBE_MR_CHECKLIST.docx": "Additional file 1.docx",
    "04_supplementary/SUPPLEMENTARY_INFORMATION.docx": "Additional file 2.docx",
    "04_supplementary/Supplementary_Tables.xlsx": "Additional file 3.xlsx",
    "04_supplementary/Source_Data.zip": "Additional file 4.zip",
}


def _upload_number(name):
    m = re.fullmatch(r"Additional file (\d+)\.[A-Za-z0-9]+", name)
    if not m:
        raise ValueError(f"upload name {name!r} is not of the form 'Additional file N.ext'")
    return int(m.group(1))


# number -> package path, DERIVED from UPLOAD_NAMES so the two cannot disagree
ADDITIONAL_FILES = {_upload_number(v): k for k, v in UPLOAD_NAMES.items()}
assert sorted(ADDITIONAL_FILES) == list(range(1, len(UPLOAD_NAMES) + 1)), \
    f"upload names are not numbered 1..N: {sorted(ADDITIONAL_FILES)}"
for _path, _name in UPLOAD_NAMES.items():
    assert os.path.splitext(_path)[1].lower() == os.path.splitext(_name)[1].lower(), \
        f"{_path} would be uploaded as {_name}: the extensions differ"


def additional_file_number(path):
    """Additional-file number of a package path (e.g. 3 for the workbook)."""
    return _upload_number(UPLOAD_NAMES[path])


def upload_row(path):
    """The README upload-table row for one Additional file. Built here and nowhere else, so the
    README generator and gate F24 compare the same string."""
    return f"| Additional file {additional_file_number(path)} | `{path}` | `{UPLOAD_NAMES[path]}` |"


_INV_RX = re.compile(r"^\|\s*Additional file (\d+)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$",
                     re.M)


def parse_inventory(decl_text):
    """Rows of the Declarations 'Additional files' table: [{n, fmt, title, desc}]."""
    return [dict(n=int(m.group(1)), fmt=m.group(2), title=m.group(3), desc=m.group(4))
            for m in _INV_RX.finditer(decl_text or "")]


def _words(s):
    """Casefolded word set with every dash variant (U+2010-U+2015, U+2212) folded to '-'."""
    s = re.sub(r"[‐-―−]", "-", s or "").casefold()
    return set(re.findall(r"[\w-]+", s))


def physical_heading(path):
    """What the physical file says it is, read from its CONTENT and never from UPLOAD_NAMES (2026-09-28):
      .docx  the first Heading-1 paragraph;
      .xlsx  cell A1 of the 'Contents' sheet plus the span of its S-numbered sheets ('S1–S22');
      .zip   the first '# ' heading of the one markdown file at the archive root.
    Raises when the file has no such heading, so an unreadable file cannot pass as a match."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        import zipfile
        from xml.etree import ElementTree as ET
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(path) as z:
            body = ET.fromstring(z.read("word/document.xml"))
            styles = ET.fromstring(z.read("word/styles.xml"))
        h1 = {s.get(w + "styleId") for s in styles.iter(w + "style")
              if (s.find(w + "name") is not None and s.find(w + "name").get(w + "val", "").lower() == "heading 1")}
        for p in body.iter(w + "p"):
            ps = p.find(f"{w}pPr/{w}pStyle")
            if ps is not None and ps.get(w + "val") in h1:
                txt = "".join(t.text or "" for t in p.iter(w + "t")).strip()
                if txt:
                    return txt
        raise ValueError(f"{os.path.basename(path)}: no Heading-1 paragraph")
    if ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            a1 = next(wb["Contents"].iter_rows(min_row=1, max_row=1, max_col=1, values_only=True))[0]
            nums = sorted({int(m.group(1)) for n in wb.sheetnames for m in [re.match(r"S(\d+)[a-z]?_", n)] if m})
        finally:
            wb.close()
        if not isinstance(a1, str) or not nums:
            raise ValueError(f"{os.path.basename(path)}: no Contents title or no S-numbered sheet")
        return f"{a1} S{nums[0]}–S{nums[-1]}"
    if ext == ".zip":
        import zipfile
        with zipfile.ZipFile(path) as z:
            mds = [n for n in z.namelist() if n.lower().endswith(".md") and "/" not in n]
            if len(mds) != 1:
                raise ValueError(f"{os.path.basename(path)}: {len(mds)} markdown files at the root, expected 1")
            m = re.search(r"^#\s+(.+)$", z.read(mds[0]).decode("utf-8"), flags=re.M)
        if not m:
            raise ValueError(f"{os.path.basename(path)}: {mds[0]} has no '# ' heading")
        return m.group(1).strip()
    raise ValueError(f"{os.path.basename(path)}: no identity reader for {ext}")


def check_additional_files(decl_text, readme_text, pkg_dir, reader_texts):
    """Gate F24. Each declared Additional file is ONE physical upload, numbered from 1, declared in
    extension form ('.docx') that matches the physical file, uploaded under 'Additional file N.ext',
    and listed with that upload name in the README upload table. The file the map sends as
    Additional file N must BE the file the inventory declares as N: every word of the inventory title
    must appear in the heading read from the physical file's content (two .docx files share an
    extension, so the extension alone cannot tell a swapped map). The text may cite only declared
    Additional files."""
    fails = []
    rows = parse_inventory(decl_text)
    if len(rows) < 3:
        return [f"GATE F [scope] only {len(rows)} Additional-file rows parsed from DECLARATIONS.md"]
    nums = [r["n"] for r in rows]
    if nums != list(range(1, len(nums) + 1)):
        fails.append(f"GATE F [additional files] not numbered sequentially from 1: {nums}")
    if nums != sorted(ADDITIONAL_FILES):
        fails.append(f"GATE F [additional files] the inventory declares {nums} but the upload map "
                     f"holds {sorted(ADDITIONAL_FILES)}")
    readme_flat = readme_text or ""
    for r in rows:
        path = ADDITIONAL_FILES.get(r["n"])
        if path is None:
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared but has no "
                         f"known physical upload")
            continue
        _phys = os.path.join(pkg_dir, *path.split("/"))
        if not os.path.exists(_phys):
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared but {path} "
                         f"is not in the package")
        else:
            try:
                _head = physical_heading(_phys)
            except Exception as exc:                                  # noqa: BLE001 -- reported, not hidden
                fails.append(f"GATE F [additional files] Additional file {r['n']}: could not read the "
                             f"identity of {path} ({exc})")
            else:
                _miss = sorted(_words(r["title"]) - _words(_head))
                if not _words(r["title"]) or _miss:
                    fails.append(f"GATE F [additional files] the upload map sends {path} as Additional "
                                 f"file {r['n']}, but its heading {_head!r} does not match the declared "
                                 f"title {r['title']!r} (missing {_miss})")
        ext = os.path.splitext(path)[1].lower()
        if not r["fmt"].startswith("."):
            fails.append(f"GATE F [additional files] Additional file {r['n']} gives its format as "
                         f"{r['fmt']!r}; the inventory states the file extension, e.g. '{ext}'")
        elif r["fmt"].lower() != ext:
            fails.append(f"GATE F [additional files] Additional file {r['n']} is declared {r['fmt']} but "
                         f"the physical upload is {ext}")
        if UPLOAD_NAMES[path] != f"Additional file {r['n']}{ext}":
            fails.append(f"GATE F [additional files] {path} is uploaded as {UPLOAD_NAMES[path]}, which "
                         f"is not 'Additional file {r['n']}{ext}'")
        if upload_row(path) not in readme_flat:
            fails.append(f"GATE F [additional files] README_SUBMISSION.md does not map {path} to "
                         f"{UPLOAD_NAMES[path]} in its upload table")
    cited = {int(x) for t in reader_texts for x in re.findall(r"Additional files? (\d+)", t)}
    if cited - set(nums):
        fails.append(f"GATE F [additional files] the text cites Additional file(s) "
                     f"{sorted(cited - set(nums))} which the inventory does not declare")
    return fails


# ------------------------------------------------------------------ deposit identifiers
def semver(s):
    """'v1.2.4' -> (1, 2, 4); None if the string is not a release tag of that form."""
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", (s or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


# The journal-facing folders. README_SUBMISSION.md and _author_todo/ are internal and legitimately
# name the previous release when they describe what is still to be done.
JOURNAL_FACING = ("01_manuscript/", "02_cover_declarations/", "03_main_figures/", "04_supplementary/",
                  "05_source_data/")
# The reference list cites the deposit as a bibliographic entry (concept DOI, no version); the text
# that cites that entry carries the release label.
BIBLIOGRAPHY = ("01_manuscript/REFERENCES_NUMBERED.md",)
# The surfaces that state code availability. Each must cite the concept DOI (and therefore, by the
# rule below, name the cited release).
# 2026-12-13 (v126/nhan1213, release v1.2.7): 01_manuscript/METHODS.md left this tuple. The author removed the Methods
# code-availability sentence (second Methods map, section 5: the Declarations give the archive and its DOI in full).
DOI_SURFACES = ("01_manuscript/CKM_Paper4_manuscript.docx",
                "02_cover_declarations/DECLARATIONS.md", "02_cover_declarations/DECLARATIONS.docx",
                "02_cover_declarations/STROBE_MR_CHECKLIST.md", "02_cover_declarations/STROBE_MR_CHECKLIST.docx",
                "02_cover_declarations/COVER_LETTER.md", "02_cover_declarations/COVER_LETTER.docx")
# Any release-shaped label ("v1.2.3", however introduced), and the words that mark a label as naming the
# deposit rather than a software version (2026-09-28).
_VTOKEN_RX = re.compile(r"(?<![\w.])[vV](\d+\.\d+\.\d+)(?![\w.]*\d)")
_DEPOSIT_CONTEXT_RX = re.compile(r"zenodo|release|deposit|archiv|github|repositor|\btag\b|\bdoi\b", re.I)
# A link to a Zenodo record page, in any of the forms Zenodo serves.
_ZREC_RX = re.compile(r"zenodo\.org/(?:records?|deposit|uploads)/(\d+)", re.I)


def check_deposit_ids(surfaces, dep):
    """Gate F35 over {package-relative path: text}. dep is manifest/DEPOSIT.json."""
    fails = []
    concept, vdoi, repo = dep["concept_doi"], dep["version_doi"], dep["repository_url"]
    cited, released = dep.get("cited_version"), dep.get("version")
    s_cited, s_rel = semver(cited), semver(released)
    # The VERSION records under the concept record (re-derived from the Zenodo API into DEPOSIT.json).
    # A link to any of them pins one release, exactly as a version DOI does.
    vrec = dict(dep.get("released_version_records") or {})
    if not vrec:
        fails.append("GATE F [deposit ids] manifest/DEPOSIT.json has no released_version_records; links "
                     "to a Zenodo version record cannot be checked")
    else:
        if vrec.get(released) != vdoi.rsplit(".", 1)[-1]:
            fails.append(f"GATE F [deposit ids] released_version_records[{released!r}] is "
                         f"{vrec.get(released)!r}, but version_doi {vdoi} is record {vdoi.rsplit('.', 1)[-1]}")
        if any(semver(v) is None for v in vrec) or max(vrec, key=lambda v: semver(v) or (0,)) != released:
            fails.append(f"GATE F [deposit ids] released_version_records {sorted(vrec)} do not end at the "
                         f"latest released version {released}")
    version_ids = set(vrec.values()) | {vdoi.rsplit(".", 1)[-1]}
    known_versions = set(vrec) | ({released} if released else set())
    if s_cited is None:
        fails.append(f"GATE F [deposit ids] manifest/DEPOSIT.json cited_version {cited!r} is not a "
                     f"release tag of the form vX.Y.Z")
    if s_rel is None:
        fails.append(f"GATE F [deposit ids] manifest/DEPOSIT.json version {released!r} is not a "
                     f"release tag of the form vX.Y.Z")
    if s_cited and s_rel and s_cited < s_rel:
        fails.append(f"GATE F [deposit ids] cited_version {cited} is older than the latest released "
                     f"version {released}; the statements would name an older archive")
    seen_doi = 0
    for k, txt in surfaces.items():
        flat = " ".join((txt or "").split())
        if "prior to publication" in flat:
            fails.append(f"GATE F [deposit ids] {k} still ships the interim 'prior to publication' "
                         f"placeholder")
        if vdoi in flat:
            fails.append(f"GATE F [deposit ids] {k} cites the VERSION DOI {vdoi}; cite the concept DOI "
                         f"{concept}")
        for m in re.finditer(r"10\.5281/zenodo\.(\d+)", flat):
            seen_doi += 1
            if m.group(0) != concept:
                fails.append(f"GATE F [deposit ids] {k} cites {m.group(0)}, which is not this deposit's "
                             f"concept DOI {concept}")
        for m in re.finditer(r"https?://github\.com/[\w.-]+/[\w.-]+", flat):
            if m.group(0).rstrip(".") != repo:
                fails.append(f"GATE F [deposit ids] {k} links {m.group(0)}; the deposit is {repo}")
        for m in _ZREC_RX.finditer(flat):
            if m.group(1) in version_ids:
                fails.append(f"GATE F [deposit ids] {k} links the Zenodo VERSION record {m.group(1)}; cite "
                             f"the concept DOI {concept}")
        if not k.startswith(JOURNAL_FACING):
            continue
        # Every release-shaped label on a journal-facing surface: a released deposit version other than
        # the cited one fails wherever it stands; any other label fails when the words around it are
        # about the deposit (so "R package v0.9.0" in a Methods sentence is not mistaken for it).
        for m in _VTOKEN_RX.finditer(flat):
            tok = "v" + m.group(1)
            if tok == cited:
                continue
            ctx = flat[max(0, m.start() - 80):m.end() + 40]
            if tok in known_versions or _DEPOSIT_CONTEXT_RX.search(ctx):
                lab = "release " + tok if re.search(r"release\s*$", flat[max(0, m.start() - 12):m.start()], re.I) else tok
                fails.append(f"GATE F [deposit ids] {k} names {lab} ('... {' '.join(ctx.split())} ...'); "
                             f"manifest/DEPOSIT.json cited_version is {cited}")
        if (concept in flat and k not in BIBLIOGRAPHY and cited
                and not re.search(rf"\brelease\s+{re.escape(cited)}\b", flat, re.I)):
            fails.append(f"GATE F [deposit ids] {k} cites the concept DOI but does not name release "
                         f"{cited}")
    for k in DOI_SURFACES:
        if k not in surfaces:
            fails.append(f"GATE F [deposit ids] {k} was not read; the code-availability rule cannot run")
        elif concept not in " ".join((surfaces[k] or "").split()):
            fails.append(f"GATE F [deposit ids] {k} does not cite the concept DOI {concept}")
    if seen_doi == 0:
        fails.append("GATE F [deposit ids] no shipped surface cites the Zenodo DOI; the "
                     "code-availability statement was removed rather than filled")
    return fails


def check_deposit_status(todo, readme, dep):
    """Gate F35b (2026-10-21, v4.8 A1d): the AUTHOR_TODO deposit item and the README sentence about it must say what
    manifest/DEPOSIT.json says -- released (version >= cited_version) or not -- and name the package the release archives.
    v4.7 shipped the NOT-released instructions ("tag exactly v1.2.4 ... publish a GitHub Release") for 9 days after
    v1.2.4 was published, because the item was typed against a stale DEPOSIT.json and nothing compared the two.
    Returns a list of failure strings. `todo` and `readme` are the shipped texts, `dep` is manifest/DEPOSIT.json."""
    fails = []
    flat_todo = " ".join((todo or "").split())
    flat_readme = " ".join((readme or "").split())
    cited, released, archived = dep.get("cited_version"), dep.get("version"), dep.get("version_archives_package")
    s_c, s_r = semver(cited), semver(released)
    if s_c is None or s_r is None:
        return [f"GATE F [deposit status] cited_version {cited!r} or version {released!r} is not a vX.Y.Z tag"]
    m = re.search(r"- \[[ x]\] \*\*Deposit release\.\*\*(.*?)(?=- \[[ x]\] \*\*|\Z)", flat_todo)
    if not m:
        return ["GATE F [deposit status] AUTHOR_TODO has no 'Deposit release' item; the status check cannot run"]
    item = m.group(1)
    pkg = re.match(r"# Submission package (v[\d.]+)", (readme or "").lstrip())
    pkg = pkg.group(1) if pkg else None
    is_released = s_r >= s_c
    if is_released:
        for need in (f"Release {cited} is recorded in manifest/DEPOSIT.json as the latest",
                     f"concept DOI {dep['concept_doi']}"):
            if need not in item:
                fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is released (latest {released}), but "
                             f"the AUTHOR_TODO deposit item lacks '{need}'")
        for bad in ("publish a GitHub Release", "tag exactly", "was not released", "Only then commit"):
            if bad in item:
                fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is released, but the AUTHOR_TODO "
                             f"deposit item still carries the unreleased instruction '{bad}'")
        if "that release is published" not in flat_readme or "is the open deposit item above" in flat_readme:
            fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is released, but README_SUBMISSION does "
                         f"not say 'that release is published' (or still calls publishing the open item)")
        if archived and pkg and archived != pkg and f"package {archived}" not in item:
            fails.append(f"GATE F [deposit status] release {cited} archives package {archived}, not {pkg}, and the "
                         f"AUTHOR_TODO deposit item does not say so")
    else:
        for need in (f"Release {released} archives the code of package {archived}",
                     f"publish a GitHub Release for that tag", f"tag exactly {cited}"):
            if need not in item:
                fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is NOT yet released (latest "
                             f"{released}), but the AUTHOR_TODO deposit item lacks '{need}'")
        if "is recorded in manifest/DEPOSIT.json as the latest" in item:
            fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is NOT yet released, but the AUTHOR_TODO "
                         f"deposit item says it is recorded as the latest release")
        if "publishing that release is the open deposit item above" not in flat_readme:
            fails.append(f"GATE F [deposit status] DEPOSIT.json says {cited} is NOT yet released, but README_SUBMISSION "
                         f"does not name its publication as the open deposit item")
    return fails


# ------------------------------------------------------------------ what the deposited release holds
# 2026-10-21 (v4.8 A1e). README_SUBMISSION.md said the cited release "holds all of" the numbered analysis scripts, a
# sentence typed once and true of the tree of its day. Release v1.2.4 stops at step 81 while the v4.8 tree has the G0
# steps 82a-82w and the earlier 17b/17n, so the sentence was false for as long as the cited release was the published one.
# The statement is now DERIVED: the numbered scripts of the build tree minus those the release's own git tree holds.
def release_missing_scripts(repo_dir, tag, scripts_dir, excluded=()):
    """([numbered script files of scripts_dir that the release `tag` of repo_dir does not hold], files held).

    Read with `git ls-tree` (changes nothing). `excluded` are scripts that are not deposited by design (the Taiwan Biobank
    comparator while INCLUDE_TWB is False). RAISES when the tag cannot be read or its script folder is implausibly small:
    an unreadable tree would otherwise read as 'nothing is missing'."""
    r = subprocess.run(["git", "--no-optional-locks", "-C", repo_dir, "ls-tree", "-r", "--name-only", tag],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"git ls-tree {tag} failed: {(r.stderr or '').strip()[:200]}")
    held = {os.path.basename(x) for x in r.stdout.splitlines() if x.startswith("code/scripts/")}
    if len(held) < 50:
        raise RuntimeError(f"release {tag} holds only {len(held)} files under code/scripts; the tree was not read")
    built = sorted(f for f in os.listdir(scripts_dir)
                   if re.match(r"\d", f) and os.path.isfile(os.path.join(scripts_dir, f)) and f not in excluded)
    return [f for f in built if f not in held], len(held)


def _step_key(step):
    m = re.fullmatch(r"(\d+)([a-z]?)", step)
    return (int(m.group(1)), m.group(2))


# 2026-10-21 (v4.8 A2f). A numbered script whose name does not start with <digits><one optional lower-case letter>_ (82k2_, 82kn_,
# 82k3_ did not) made scripts_not_in_release raise AttributeError inside gate_package.py, which stopped the gate at that line and
# skipped every check after it. A name the reader cannot parse is now a NAMED gate failure (check_script_names, gate id
# "F [script names]"), and the two readers below raise a ValueError that names the file instead of crashing on None.group.
STEP_ID_RE = re.compile(r"(\d+[a-z]?)_")


def step_id(name):
    """The step id of a numbered script file name (`82a` for 82a_known_answer.py), or None when the name has none."""
    m = STEP_ID_RE.match(name)
    return m.group(1) if m else None


def unparsable_script_names(names):
    """The file names that begin with a digit (so the deposit and the README treat them as numbered scripts) but carry no step id."""
    return sorted(f for f in names if re.match(r"\d", f) and step_id(f) is None)


def check_script_names(scripts_dir, excluded=()):
    """Gate F [script names]: every numbered script file in scripts_dir has a step id the README and release readers can parse.
    Returns failure strings (the folder is read in full, not only the files a release lacks)."""
    if not os.path.isdir(scripts_dir):
        return [f"GATE F [script names] scripts folder not found: {scripts_dir}"]
    names = [f for f in os.listdir(scripts_dir) if os.path.isfile(os.path.join(scripts_dir, f)) and f not in excluded]
    if not any(re.match(r"\d", f) for f in names):
        return [f"GATE F [script names] no numbered script was found in {scripts_dir}; the check read nothing"]
    return [f"GATE F [script names] '{f}' has no step id the package readers can parse (a numbered script must start "
            f"<digits><optional one lower-case letter>_, e.g. 82a_, 85b_, 90_)" for f in unparsable_script_names(names)]


# 2026-10-21 (v4.8 A3.0) F35f. F35d checks that a step id PARSES; nothing checked that it is UNIQUE. Four unrelated analyses of
# v4.8 took ids another analysis already held (85, 86, 87, 88 each existed twice); A2f renamed them by hand. A step id may now be
# shared only by the files of a REGISTERED family, listed here by their exact file names. The registry can only shrink: an entry whose
# files no longer share the id, or that names a file which is gone, is reported stale and must be edited out. Adding a family or a
# member is an author decision made in this file, never a side effect of dropping a script into scripts/.
# Scope, derived from what the existing readers read (scripts_not_in_release, release_missing_scripts, check_script_names, the README
# clause, build_repo): the numbered files of the scripts folder only. figures/ and tools/ hold no step-numbered file.
SHARED_STEP_ID_FAMILIES = {
    # shipped before v4.8: a Python or R twin, or an extract/analysis/summary split, of one analysis
    "04": ("04_clump.R", "04_clump_eas.R"),
    "05": ("05_extract_outcomes.py", "05_extract_outcomes_eas.py"),
    "06": ("06_mr.R", "06_mr_eas.R"),
    "16": ("16_reverse_mr.R", "16_reverse_outcomes.py"),
    "35": ("35_sensitivity_noukb_extract.py", "35_sensitivity_noukb_mr.R", "35_sensitivity_staging_net.py",
           "35_sensitivity_summary.py"),
    "76": ("76_renal_contrast.py", "76_renal_eas_extract.py", "76_renal_eas_mr.R"),
    # v4.8, recorded in working_notes/G0_LOG.md as intentional families of one analysis
    "82a": ("82a_known_answer.R", "82a_known_answer.py", "82a_mvmr_eas_extract.py", "82a_verify_matrices.py"),
    "82n": ("82n_null_corr_eas.py", "82n_verify_z.py"),
    "82w": ("82w_verify_eas_boot.py", "82w_verify_eas_checks.py", "82w_verify_eas_extra.py", "82w_verify_eas_extract.py",
            "82w_verify_eas_fit.py", "82w_verify_eas_ld.py", "82w_verify_eas_order.py"),
}


def check_step_id_collisions(scripts_dir, families=None, min_ids=60):
    """Gate F35f [step id collision]: a step id held by more than one numbered file belongs to a registered family and to no one else.
    Returns failure strings, each naming the files. `families` defaults to SHARED_STEP_ID_FAMILIES (tests pass their own).
    A reader that found fewer than `min_ids` distinct ids fails (it would be a blind one; the tree has 124)."""
    fam = SHARED_STEP_ID_FAMILIES if families is None else families
    if not os.path.isdir(scripts_dir):
        return [f"GATE F [F35f step id collision] scripts folder not found: {scripts_dir}"]
    by_id = {}
    for f in sorted(os.listdir(scripts_dir)):
        if os.path.isfile(os.path.join(scripts_dir, f)) and step_id(f):
            by_id.setdefault(step_id(f), []).append(f)
    out = []
    if len(by_id) < min_ids:
        out.append(f"GATE F [F35f step id collision] only {len(by_id)} distinct step ids were read in {scripts_dir} "
                   f"(expected at least {min_ids}): the check read too little")
    for sid, files in sorted(by_id.items()):
        if len(files) < 2:
            continue
        if sid not in fam:
            out.append(f"GATE F [F35f step id collision] step id '{sid}' is held by {len(files)} files, {files[0]} and "
                       f"{' and '.join(files[1:])}, and is not a registered family: give the newer analysis its own free id "
                       f"(or, if they are one analysis, register the family in lib_package.SHARED_STEP_ID_FAMILIES)")
            continue
        new = [f for f in files if f not in fam[sid]]
        if new:
            old = [f for f in fam[sid] if f in files]
            out.append(f"GATE F [F35f step id collision] {' and '.join(new)} joins the registered family '{sid}' "
                       f"({', '.join(old) or 'no registered file is present'}): a new member needs its own free id, or an "
                       f"author decision recorded in lib_package.SHARED_STEP_ID_FAMILIES")
    for sid, names in sorted(fam.items()):
        files = by_id.get(sid, [])
        wrong = [n for n in names if step_id(n) != sid]
        gone = [n for n in names if n not in files]
        if wrong:
            out.append(f"GATE F [F35f step id collision] registered family '{sid}' lists {wrong}, whose step id is not '{sid}'")
        elif len(files) < 2:
            out.append(f"GATE F [F35f step id collision] registered family '{sid}' is stale: {len(files)} file(s) now hold the id "
                       f"({files or 'none'}); remove it from lib_package.SHARED_STEP_ID_FAMILIES")
        elif gone:
            out.append(f"GATE F [F35f step id collision] registered family '{sid}' is stale: it names {gone}, which is not in the "
                       f"scripts folder; remove it from lib_package.SHARED_STEP_ID_FAMILIES")
    return out


# 2026-10-21 (v4.8 A3.0) Source data. build_submission_v1 derives Source_Data from the .csv names the figure scripts read and looked
# each name up in SEARCH_DIRS in order, so a second copy of a name in a later folder was shadowed without a word. v4.8 adds
# results/v48, where new outputs live beside the shipped ones, so a name can now sit in two folders. The resolver REFUSES such a
# name (it never picks one), and refuses a file a later step superseded even when it is the only copy. Entries are paths relative to
# the build tree; the file stays on disk as the record of the earlier run (PLAN/G0_LOG.md: renal_prior_comparison_v48.* replaced them).
SUPERSEDED_SOURCE_FILES = ("results/v48/renal_prior_comparison.csv", "results/v48/renal_prior_comparison.txt")


def resolve_source_files(wanted, search_dirs, base, superseded=SUPERSEDED_SOURCE_FILES):
    """Find each wanted file name in search_dirs. Returns (resolved {name: path relative to base}, unresolved [names], refused [messages]).
    A name found in more than one folder, or only as a superseded file, is REFUSED: it appears in `refused` and not in `resolved`."""
    resolved, unresolved, refused = {}, [], []
    for f in wanted:
        hits = [os.path.join(d, f) for d in search_dirs if os.path.exists(os.path.join(d, f))]
        rels = [os.path.relpath(h, base).replace("\\", "/") for h in hits]
        if len(hits) > 1:
            refused.append(f"source-data file '{f}' exists in {len(hits)} search folders ({' and '.join(rels)}); "
                           f"the first would silently win: rename the newer output or remove the stale copy")
        elif hits and rels[0] in superseded:
            refused.append(f"source-data file '{f}' resolves to {rels[0]}, which a later step superseded: read the newer output")
        elif hits:
            resolved[f] = rels[0]
        else:
            unresolved.append(f)
    return resolved, unresolved, refused


# 2026-10-21 (v4.8 A3.0f, V2 majors 1 and 2). The builder and Gate B1b each had their own folder list, so the first renderer that named a
# results/v48 output built a package that Gate B then refused; and F44(b) tested that the builder's SOURCE TEXT held certain strings, which a
# builder that ignored its own refusals still satisfied (rung VB3: a refused file silently left Source_Data, every gate green). Now ONE folder
# constant, ONE reader of the renderers, ONE resolver, and an OUTCOME check: the names the renderers read (plus the table-only list), the names
# SOURCE_DATA_MANIFEST.md lists, the files in 05_source_data and the entries of Source_Data.zip are the same set.
# 2026-10-26 (v4.8 A5.1rf, M2): results/v48/whr_unadj is searched too. It holds the unadjusted-WHR re-run that Supplementary Table S18 now prints and that the Results cite; its CSV is named in
# TABLE_ONLY_SOURCE_FILES (below). Every basename in the folder was checked against the other four folders (scratch/a51rf/b13/collision_check.log: 0 collisions), and the resolver still refuses a name found in two folders.
SOURCE_DATA_FOLDERS = ("results", "results/v48", "results/v48/whr_unadj", "figures/suppfig_data", "figures/data")     # relative to the build tree, searched together
# Files that back Supplementary TABLES and are read by no renderer. Round 8 (queue A3): renal_interaction.csv holds the six kidney
# ancestry-interaction tests the Abstract, Results, Discussion, Table 1 and the Figure 4 legend quote. Without it the only shipped
# interaction numbers were the Biobank Japan arm, which the text does not lean on.
# 2026-10-24 (v4.8 A3.7): mvmr_eas_hf_mediation.csv backs the East Asian multivariable table (the product-method CAD share its note quotes, 3.7%, -0.8 to 11.3%, not estimable) and is named in that
# sheet's Contents row, but no renderer reads it, so it reached neither Source_Data nor the deposit. Listed here so that a reader who follows the Contents row finds the file.
# 2026-10-26 (v4.8 A5.1rf, M2): network_whr_unadj_v48.csv backs the unadjusted-WHR block of Supplementary Table S18 (the +0.265, 338-instrument estimate of the Results); no renderer reads it.
TABLE_ONLY_SOURCE_FILES = ["edges_standardised.csv", "koges_triangulation.csv", "steiger_lor.csv",
                           "network_eas_meta_fixed.csv", "network_eas_meta_random.csv",
                           "renal_interaction.csv", "mvmr_eas_hf_mediation.csv", "network_whr_unadj_v48.csv"]
_SD_MANIFEST = "SOURCE_DATA_MANIFEST.md"


def source_search_dirs(base):
    """The Source_Data search folders of the build tree `base`, in order (SOURCE_DATA_FOLDERS)."""
    return [os.path.join(base, *f.split("/")) for f in SOURCE_DATA_FOLDERS]


def scripts_reading(fig_dir):
    """(reads {renderer file: [csv names it quotes]}, render_out {renderer file: the figure file stem it writes, or None}) for the renderers in
    `fig_dir`. Panel data also comes from the Python preparation scripts, not only the .R renderers: Figure 4b's permutation nulls are
    generated by suppfig6_staging_null.py from the EAS and TPMI network files, and scanning only *.R silently dropped those two source files.
    A renderer is RETIRED if the file it writes is not on disk (suppfig6.R: its panel a duplicated main Figure 1b and its 3-cohort panel became
    Figure 4b, so including it minted a manifest row for a figure the package does not ship). That used to be the arithmetic test
    `suppfig<N>.R where N > supp_figures`, which SILENTLY CHANGED MEANING on 2026-07-25 when the supplementary count rose from 5 to 7;
    deriving the output name from the script's own save_fig() call cannot drift with a count. Moved here from build_submission_v1.py
    (2026-10-21, v4.8 A3.0f) so the builder and gate F44 read the renderers with one function."""
    reads, render_out = {}, {}
    cand = (sorted(glob.glob(os.path.join(fig_dir, "fig[1-9].R"))) +
            sorted(glob.glob(os.path.join(fig_dir, "suppfig[1-9].R"))) + sorted(glob.glob(os.path.join(fig_dir, "suppfig[1-9][0-9].R"))) +      # A3.4: S10 and later (the single-digit glob alone never saw suppfig10.R, so its data never reached Source_Data and gate F44 could not notice)
            sorted(glob.glob(os.path.join(fig_dir, "*.py"))))
    for p in cand:
        b = os.path.basename(p)
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = fh.read()
        out = re.search(r'save_fig\([^,]+,\s*"([A-Za-z0-9]+)"', t)
        if out and not os.path.exists(os.path.join(fig_dir, out.group(1) + ".pdf")):
            continue
        render_out[b] = out.group(1) if out else None
        reads[b] = sorted(set(re.findall(r"[\"']([A-Za-z0-9_\-]+\.csv)[\"']", t)))
    return reads, render_out


def wanted_source_files(reads):
    """Every csv name that must reach Source_Data: the names the renderers read plus TABLE_ONLY_SOURCE_FILES, sorted."""
    return sorted({f for fs in reads.values() for f in fs} | set(TABLE_ONLY_SOURCE_FILES))


def check_source_data_set(base, pkg, min_wanted=30):
    """Gate F44 (b), an OUTCOME check. `base` is the build tree, `pkg` the package folder. The wanted set (wanted_source_files over the
    renderers in base/figures), the names SOURCE_DATA_MANIFEST.md lists, the files of 05_source_data and the entries of
    04_supplementary/Source_Data.zip must be the same set; every difference is a failure naming the file. The wanted names must also
    resolve (one folder each, none superseded). Returns failure strings."""
    P = "GATE F [F44 source data]"
    reads, _ = scripts_reading(os.path.join(base, "figures"))
    wanted = wanted_source_files(reads)
    fails = []
    if len(wanted) < min_wanted:
        fails.append(f"{P} only {len(wanted)} source-data names were read from the renderers (the shipped tree needs {min_wanted}+): the reader is blind; UNCHECKED")
    _, unresolved, refused = resolve_source_files(wanted, source_search_dirs(base), base)
    fails += [f"{P} {m}" for m in refused]
    fails += [f"{P} source-data file '{n}' is read by a renderer or listed for the tables and exists in no search folder" for n in unresolved]
    sd = os.path.join(pkg, "05_source_data")
    man_p, zip_p = os.path.join(sd, _SD_MANIFEST), os.path.join(pkg, "04_supplementary", "Source_Data.zip")
    sets = {}
    if os.path.isdir(sd):
        sets["05_source_data"] = {f for f in os.listdir(sd) if f != _SD_MANIFEST}
    else:
        fails.append(f"{P} {sd} is missing")
    if os.path.exists(man_p):
        with open(man_p, encoding="utf-8") as fh:
            sets[_SD_MANIFEST] = set(re.findall(r"`([A-Za-z0-9_\-]+\.csv)`", fh.read()))
    else:
        fails.append(f"{P} 05_source_data/{_SD_MANIFEST} is missing")
    if os.path.exists(zip_p):
        import zipfile
        with zipfile.ZipFile(zip_p) as z:
            names = z.namelist()
            members = {n: hashlib.md5(z.read(n)).hexdigest() for n in set(names)}
        if len(names) != len(set(names)):
            fails.append(f"{P} Source_Data.zip lists a name twice: {sorted({n for n in names if names.count(n) > 1})[:3]}")
        sets["Source_Data.zip"] = {n for n in names if n != _SD_MANIFEST}
        # 2026-10-21 (v4.8 A3.0g, VF rung b2): the sets above compare NAMES; a member with stale bytes passed. Each member must also be
        # the same bytes as the file of 05_source_data of that name (the manifest is a member too and is compared the same way).
        for n in sorted(members):
            f_ = os.path.join(sd, n)
            if os.path.isfile(f_) and hashlib.md5(open(f_, "rb").read()).hexdigest() != members[n]:
                fails.append(f"{P} Source_Data.zip member {n} is not the same bytes as 05_source_data/{n} (stale member)")
    else:
        fails.append(f"{P} 04_supplementary/Source_Data.zip is missing")
    want = set(wanted)
    for label, s in sets.items():
        for f in sorted(want - s)[:10]:
            fails.append(f"{P} {f} is read by a renderer or listed for the tables, and is missing from {label}")
        for f in sorted(s - want)[:10]:
            fails.append(f"{P} {f} is in {label} and is neither read by a renderer nor listed for the tables")
        if len(want ^ s) > 10:
            fails.append(f"{P} {label} differs from the wanted set in {len(want ^ s)} names (first 10 reported per direction)")
    return fails


# ------------------------------------------------------------------ Supplementary Results and Supplementary References
# 2026-10-21 (v4.8 A3.0, decision D21: the supplement carries its own reference list). figures/SUPPL_RESULTS.md holds sections
# '## Supplementary Results N | Title'; figures/SUPPL_REFERENCES.md holds the numbered entries. The builder renders both into the two
# shipped twins (SUPPLEMENTARY_INFORMATION.md and .docx) from one string each; a file with no section / no entry emits nothing, not
# an empty heading. Citations inside the supplement are written [S1], [S2], numbered by first citation in document order
# (Methods, Results, Figure legends, Tables note); the main manuscript keeps its own [n] list. Checks F45 (results) and F46 (references).
SUPPL_NOT_ABBREVIATIONS = {"UK", "DNA", "PRESSO", "CAUSE", "MEGASTROKE"}   # method and consortium names, not abbreviations to define
SUPP_CITE_RE = re.compile(r"\[(S\d+(?:\s*[,;–-]\s*S?\d+)*)\]")
_SUPP_ENTRY_RE = re.compile(r"^\s*(\d{1,3})[.)]\s+(.*\S)\s*$")
_SUPP_ID_RE = re.compile(r"\bPMID:?\s*\d{4,9}\b|\bdoi:\s*10\.\d{4,9}/\S+|https?://(?:dx\.)?doi\.org/10\.\d{4,9}/\S+", re.I)
_SUPP_BOUNDARY_RE = re.compile(r"^(?:#{1,6}\s|\*\*Supplementary Figure S\d+ \|)", re.M)


def supp_sections(text, kind="Results"):
    """[(number, heading, body)] of the '## Supplementary <kind> N | Title' sections of a markdown text. A body ends at the next
    heading or at the first Supplementary Figure legend, whichever comes first."""
    out = []
    for m in re.finditer(rf"^## Supplementary {kind} (\d+) \|[^\n]*", text, re.M):
        nxt = _SUPP_BOUNDARY_RE.search(text, m.end())
        out.append((int(m.group(1)), m.group(0), text[m.end(): nxt.start() if nxt else len(text)].strip()))
    return out


def plain_md(s):
    """Markdown emphasis removed and whitespace collapsed, the way the .docx reads back."""
    s = re.sub(r"\*\*|\*|\^|`", "", s)
    s = re.sub(r"(?<![\w`])_([^_`\n]+)_(?![\w])", r"\1", s)
    return " ".join(s.replace(" ", " ").split())


def last_sentence(body):
    """Plain text of the last sentence of the last prose paragraph of a section body ('' if there is none)."""
    paras = [p for p in re.split(r"\n\s*\n", body) if p.strip() and not p.lstrip().startswith("|")]
    if not paras:
        return ""
    t = plain_md(re.sub(r"^\s*[-*]\s+", "", paras[-1]))
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\[(“\"])", t)
    return parts[-1]


# 2026-10-21 (v4.8 A3.0f, V2). F45 compared only the LAST sentence of each Supplementary Results section across the source, the .md and the
# .docx, and F8 only counted the Supplementary Methods sections, so a middle paragraph that vanished from one twin passed (rung VC2: a
# digit-free middle paragraph deleted from the built .docx, no gate fired). md_blocks() is the ONE rule for how markdown becomes paragraphs; the
# builder's render_md() renders from it and the gate compares through it. check_section_twins() then compares EVERY paragraph of each section,
# as plain text, in order, across the source, the shipped .md and the .docx read back.
# What is normalised, and only that (it is what the builder itself does): comments and whole-line italic notes are removed by clean_md before
# the source is compared; hard-wrapped lines of one paragraph are joined with one space (md_blocks); inline emphasis markers ** * _ ^ and
# backticks are dropped and whitespace collapsed (plain_md, applied to all three twins alike); a pipe table becomes a Word table, so its CELLS
# are compared as a set of texts, not in paragraph order (docx_text lists tables after the paragraphs); a bullet line stays one paragraph with
# its "- " (render_md does not strip it); an address block (a block whose lines carry an address cue) is one paragraph of its lines joined.
_ADDRESS_CUES = ("on behalf of all authors", "Email:", "Correspondence:", "To the Editors",
                 "ORCID ", "Additional affiliations:")


def is_address_block(buf):
    """An address/signature block: short lines, at least one carrying an address cue, and no line long enough to be prose. Kept deliberately
    narrow so ordinary wrapped paragraphs still join."""
    if any(len(x) > 120 for x in buf):
        return False
    return sum(any(c in x for c in _ADDRESS_CUES) for x in buf) >= 1


def md_blocks(md):
    """[(kind, payload)] for already-cleaned markdown (clean_md applied): ("table", [rows]), ("h2", text), ("h1", text), ("address", [lines]) or
    ("para", text), in order. Hard-wrapped continuation lines are joined into one paragraph, bullets stay one per line, a horizontal rule is
    dropped. This is the grouping build_submission_v1.render_md used inline; it lives here so the gate reads the same rule."""
    lines = md.split("\n")
    i, out = 0, []

    def is_break(s):
        return (not s) or s.startswith(("#", "|", "- ", "* ")) or set(s.strip()) <= set("-*_ ")
    while i < len(lines):
        s = lines[i].rstrip()
        if not s:
            i += 1
            continue
        if s.lstrip().startswith("|"):
            tbl = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            out.append(("table", tbl))
            continue
        if s.startswith("## "):
            out.append(("h2", s[3:].strip()))
            i += 1
            continue
        if s.startswith("# "):
            out.append(("h1", s[2:].strip()))
            i += 1
            continue
        if set(s.strip()) <= set("-") and len(s.strip()) >= 3:      # horizontal rule
            i += 1
            continue
        buf = [s]
        i += 1
        if not s.startswith(("- ", "* ")):                          # bullets stay one per line
            while i < len(lines) and not is_break(lines[i].rstrip()):
                buf.append(lines[i].strip())
                i += 1
        if len(buf) > 1 and is_address_block(buf):
            out.append(("address", buf))
        else:
            out.append(("para", " ".join(buf)))
    return out


def section_texts(body):
    """(paragraphs, cells): the plain-text paragraphs of a section body in order, and the plain-text cells of its tables (a list)."""
    paras, cells = [], []
    for kind, payload in md_blocks(body):
        if kind == "para":
            paras.append(plain_md(payload))
        elif kind == "address":
            paras.append(plain_md(" ".join(payload)))
        elif kind == "table":
            for row in payload:
                cs = [c.strip() for c in row.strip().strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cs):
                    continue
                cells += [plain_md(c) for c in cs]
    return paras, cells


_DOCX_BOUNDARY_RX = re.compile(r"^(?:Supplementary (?:Methods|Results|Figures|Tables|References|Information)\b|Supplementary Figure S\d+ \|)")


def _diff_paragraphs(P, label, twin, exp, got):
    if exp == got:
        return []
    k = next((i for i, (a, b) in enumerate(zip(exp, got)) if a != b), min(len(exp), len(got)))
    # 2026-10-21 (v4.8 A3.0g, VF rungs e1/e2): quoting the first 60 characters printed two identical snippets for a one-word change in the
    # middle of a paragraph. Quote about 30 characters either side of the FIRST differing character, in both texts.
    if k < len(exp) and k < len(got):
        j = next((i for i, (a, b) in enumerate(zip(exp[k], got[k])) if a != b), min(len(exp[k]), len(got[k])))
        want = ("..." if j > 30 else "") + exp[k][max(0, j - 30): j + 30] + ("..." if len(exp[k]) > j + 30 else "")
        have = ("..." if j > 30 else "") + got[k][max(0, j - 30): j + 30] + ("..." if len(got[k]) > j + 30 else "")
    else:
        want = exp[k][:60] + "..." if k < len(exp) else "(nothing)"
        have = got[k][:60] + "..." if k < len(got) else "(nothing)"
    return [f"{P} {label}, paragraph {k + 1} of {len(exp)}: the {twin} carries {len(got)} paragraph{'' if len(got) == 1 else 's'} against {len(exp)} in the source, and paragraph "
            f"{k + 1} is not the source text (source '{want}', {twin} '{have}')"]


def check_section_twins(P, kind, src, md, docx):
    """Every paragraph of every '## Supplementary <kind> N | Title' section of the source `src`, as plain text and in order, is the same in the
    shipped .md `md` and in the .docx text `docx` (python-docx paragraphs, then table cells). Also each table cell. `P` is the failure prefix
    that carries the gate id. A section missing from a twin, an extra paragraph, a deleted middle paragraph and an altered one each fail,
    naming the section and the paragraph. Returns failure strings."""
    fails = []
    md_secs = {n: b for n, _, b in supp_sections(md, kind)}
    lines = [t for t in (plain_md(l) for l in docx.split("\n")) if t]
    for n, head, body in supp_sections(src, kind):
        label = f"Supplementary {kind} {n}"
        paras, cells = section_texts(body)
        if n not in md_secs:
            fails.append(f"{P} {label} is not in the .md twin")
        else:
            m_paras, m_cells = section_texts(md_secs[n])
            fails += _diff_paragraphs(P, label, ".md", paras, m_paras)
            if m_cells != cells:
                fails.append(f"{P} {label}: the table cells of the .md differ from the source")
        h = plain_md(head[3:])
        at = [i for i, l in enumerate(lines) if l == h]
        if len(at) != 1:
            fails.append(f"{P} the heading '{h[:60]}' occurs {len(at)}x in the .docx; the section cannot be compared")
            continue
        j, got = at[0] + 1, []
        while j < len(lines) and not _DOCX_BOUNDARY_RX.match(lines[j]):
            got.append(lines[j])
            j += 1
        got = got[: len(paras) + 20]                    # a section that runs on is reported by the difference, not by its whole length
        fails += _diff_paragraphs(P, label, ".docx", paras, got)
        if cells:
            from collections import Counter
            miss = Counter(cells) - Counter(lines)
            if miss:
                fails.append(f"{P} {label}: {sum(miss.values())} table cell(s) of the source are not in the .docx, first '{next(iter(miss))[:50]}'")
    return fails


def supp_cites(text):
    """The supplement reference numbers cited in `text` as [S1], [S1, S3] or [S2–S4], in order of occurrence (repeats kept)."""
    out = []
    for m in SUPP_CITE_RE.finditer(text):
        for part in re.split(r"\s*[,;]\s*", m.group(1)):
            r = re.fullmatch(r"S?(\d+)\s*[–-]\s*S?(\d+)", part)
            out += list(range(int(r.group(1)), int(r.group(2)) + 1)) if r else [int(re.sub(r"\D", "", part))]
    return out


def parse_supp_references(text):
    """([(n, entry text)], [problems]) from the text after the '## References' heading of SUPPL_REFERENCES.md (comments and
    whole-line italic notes already removed). A line that is neither an entry nor blank is a problem, never silently dropped."""
    m = re.search(r"^## References\s*$", text, re.M)
    if not m:
        return [], ["no '## References' heading"]
    nxt = re.search(r"^#{1,6}\s", text[m.end():], re.M)
    block = text[m.end(): m.end() + nxt.start()] if nxt else text[m.end():]
    entries, problems = [], []
    for ln in block.split("\n"):
        if not ln.strip():
            continue
        e = _SUPP_ENTRY_RE.match(ln)
        if e:
            entries.append((int(e.group(1)), e.group(2)))
        else:
            problems.append(f"unparsed line in the reference block: {ln.strip()[:70]}")
    return entries, problems


def _looks_abbreviated(tok, not_abbrev):
    """An abbreviation has two or more capitals (T2D, HbA1c, eGFR). Not counted: item labels (S1, S3a, C1), accession numbers
    (GCST006624), and words that begin with a capitalised syllable (FinnGen, DerSimonian, TwoSampleMR: names, not abbreviations)."""
    if len(tok) < 2 or tok in not_abbrev or re.fullmatch(r"S\d+[A-Za-z]?|[A-Z]\d+[a-z]?", tok) or re.fullmatch(r"[A-Z]{2,}\d{4,}", tok):
        return False
    if re.match(r"[A-Z][a-z]{2,}", tok):
        return False
    return sum(c.isupper() for c in tok) >= 2


def check_supp_results(src, md, docx, not_abbrev=SUPPL_NOT_ABBREVIATIONS):
    """Gate F45. `src` is SUPPL_RESULTS.md as shipped (comments and italic notes removed), `md` the shipped
    SUPPLEMENTARY_INFORMATION.md, `docx` its text read back. Returns failure strings."""
    P = "GATE F [F45 supplementary results]"
    fails, sec = [], supp_sections(src, "Results")
    ids = [n for n, _, _ in sec]
    n = len(ids)
    if ids != list(range(1, n + 1)):
        fails.append(f"{P} the source sections are numbered {ids}, not 1..{n}")
    n_md = len(re.findall(r"^## Supplementary Results \d+ \|", md, re.M))
    n_dx = len(re.findall(r"^Supplementary Results \d+ \|", docx, re.M))
    if n_md != n or n_dx != n:
        fails.append(f"{P} the source has {n} sections, the shipped .md {n_md}, the shipped .docx {n_dx}: the twins disagree")
    h_md = len(re.findall(r"^# Supplementary Results\s*$", md, re.M))
    h_dx = len(re.findall(r"^Supplementary Results\s*$", docx, re.M))
    if (h_md, h_dx) != ((1, 1) if n else (0, 0)):
        fails.append(f"{P} the heading 'Supplementary Results' occurs {h_md}x in the .md and {h_dx}x in the .docx; "
                     f"expected {'once in each' if n else 'in neither (no section: no empty heading)'}")
    if not n:
        return fails
    # position: after the last Supplementary Methods section, before the first Supplementary Figure legend
    i_m = [m.start() for m in re.finditer(r"^## Supplementary Methods \d+ \|", md, re.M)]
    i_r = [m.start() for m in re.finditer(r"^## Supplementary Results 1 \|", md, re.M)]
    i_f = [m.start() for m in re.finditer(r"^\*\*Supplementary Figure S1 \|", md, re.M)]
    if not (i_m and i_r and i_f and i_m[-1] < i_r[0] < i_f[0]):
        fails.append(f"{P} the .md does not place Supplementary Results after Supplementary Methods and before the figure legends")
    j_m = [m.start() for m in re.finditer(r"^Supplementary Methods \d+ \|", docx, re.M)]
    j_r = [m.start() for m in re.finditer(r"^Supplementary Results 1 \|", docx, re.M)]
    j_f = [m.start() for m in re.finditer(r"^Supplementary Figure S1 \|", docx, re.M)]
    if not (j_m and j_r and j_f and j_m[-1] < j_r[0] < j_f[0]):
        fails.append(f"{P} the .docx does not place Supplementary Results after Supplementary Methods and before the figure legends")
    # truncation: every section ends in a terminal stop, and its last sentence is read back from BOTH twins
    flat_md, flat_dx = plain_md(md), plain_md(docx)
    for k, head, body in sec:
        ls = last_sentence(body)
        if not ls or ls[-1] not in ".!?":
            fails.append(f"{P} Supplementary Results {k} ends mid-sentence: '...{ls[-55:]}'")
        elif ls not in flat_md or ls not in flat_dx:
            fails.append(f"{P} the last sentence of Supplementary Results {k} ('...{ls[-50:]}') is not read back from "
                         f"{'the .md' if ls not in flat_md else 'the .docx'}: the section is truncated or altered in a twin")
    # abbreviations: each one used in Supplementary Results is defined, in the supplement, no later than its first use there
    a = re.search(r"^# Supplementary Results\s*$", md, re.M) or re.search(r"^## Supplementary Results 1 \|", md, re.M)
    b = _SUPP_BOUNDARY_RE.search(md, a.end() + 1) if a else None
    while b and md[b.start():].startswith("## Supplementary Results"):
        b = _SUPP_BOUNDARY_RE.search(md, b.end())
    if a:
        region = md[a.start(): b.start() if b else len(md)]
        seen = []
        for m in re.finditer(r"\b[A-Za-z][A-Za-z0-9]*\b", region):
            tok = m.group(0)
            if _looks_abbreviated(tok, not_abbrev) and tok not in seen:
                seen.append(tok)
                dm = re.search(rf"\(\s*{re.escape(tok)}\s*[),;]", md)
                # 2026-10-26 (v4.8 A5.1rf, m5): the bare next() raised StopIteration when the abbreviation occurs only inside its own "(ABBR)" definition. It now has a default and a named failure.
                use = next((u.start() for u in re.finditer(rf"\b{re.escape(tok)}\b", region)
                            if not (dm and a.start() + u.start() == dm.start() + 1)), None)
                if use is None:
                    fails.append(f"{P} '{tok}' occurs in Supplementary Results only as its own definition '({tok})' and is never used: use it or delete the abbreviation")
                elif not dm or dm.start() > a.start() + use:
                    fails.append(f"{P} '{tok}' is used in Supplementary Results and is not defined, as 'term ({tok})', earlier in the "
                                 f"supplement (a self-contained supplement defines it itself)")
    return fails


def check_supp_references(src, md, docx):
    """Gate F46. `src` is SUPPL_REFERENCES.md as shipped, `md` / `docx` the shipped supplement twins. The pattern, number and
    identifier checks run on the source and on both twins; the registry check (refcheck) is run_refcheck(). Returns failure strings."""
    P = "GATE F [F46 supplementary references]"
    entries, problems = parse_supp_references(src)
    fails = [f"{P} source: {p}" for p in problems]
    N = len(entries)
    if [n for n, _ in entries] != list(range(1, N + 1)):
        fails.append(f"{P} the entries are numbered {[n for n, _ in entries][:12]}, not contiguous 1..{N}")
    for n, body in entries:
        if not _SUPP_ID_RE.search(body):
            fails.append(f"{P} entry {n} has neither a PMID nor a DOI: '{body[:60]}...'")
    pos_md = [m.start() for m in re.finditer(r"^## Supplementary References\s*$", md, re.M)]
    pos_dx = [m.start() for m in re.finditer(r"^Supplementary References\s*$", docx, re.M)]
    if (len(pos_md), len(pos_dx)) != ((1, 1) if N else (0, 0)):
        fails.append(f"{P} the heading 'Supplementary References' occurs {len(pos_md)}x in the .md and {len(pos_dx)}x in the .docx; "
                     f"expected {'once in each' if N else 'in neither (no entry: no empty heading)'}")
    cut_md, cut_dx = (pos_md[0] if pos_md else len(md)), (pos_dx[0] if pos_dx else len(docx))
    seqs = {}
    for name, body in (("md", md[:cut_md]), ("docx", docx[:cut_dx])):
        seq = supp_cites(body)
        seqs[name] = seq
        first = list(dict.fromkeys(seq))
        bad = sorted(c for c in set(seq) if not 1 <= c <= N)
        if bad:
            fails.append(f"{P} the {name} twin cites [S{bad[0]}] but the list has {N} entr{'y' if N == 1 else 'ies'}")
        unc = sorted(set(range(1, N + 1)) - set(seq))
        if unc:
            fails.append(f"{P} entry {unc[0]} is never cited in the {name} twin ({len(unc)} uncited)")
        if first != list(range(1, len(first) + 1)):
            fails.append(f"{P} the {name} twin does not number references by first citation: first citations are {first[:10]}")
    if seqs["md"] != seqs["docx"]:
        fails.append(f"{P} the citations read back from the .docx ({seqs['docx'][:8]}...) differ from those of the .md ({seqs['md'][:8]}...)")
    for name, tail in (("md", md[cut_md:]), ("docx", docx[cut_dx:])):
        flat, at = plain_md(tail), 0
        for n, body in entries:
            want = plain_md(f"[S{n}] {body}")
            k = flat.find(want, at)
            if k < 0:
                fails.append(f"{P} entry {n} is not read back, in order, from the {name} twin")
                break
            at = k + len(want)
    return fails


def run_refcheck(path, cmd=None):
    """Gate F46 registry check: refcheck.py --check <path>. `cmd` (a list) replaces the command for tests only. Returns failure strings;
    an unreachable registry is a failure, never a pass."""
    cmd = cmd or [sys.executable, os.path.join(os.path.expanduser("~"), ".claude", "lib", "refcheck.py"), "--check", path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0 or "CLEAN" not in out:
        tail = " | ".join(l.strip() for l in out.splitlines() if l.strip())[-300:]
        return [f"GATE F [F46 supplementary references] refcheck.py --check {os.path.basename(path)} did not report CLEAN (rc {r.returncode}): {tail}"]
    return []


# 2026-10-21 (v4.8 A2f) F35e. "Specification notes are append-only and every analysis script logs their sha256" (scripts/lib_spec.py)
# is a rule for the v4.8 scripts and every later one, so the gate asserts it: each numbered script of step 82 or later, and the
# v4.8 scripts of earlier step numbers listed below, contains the lib_spec call, and every results/v48 spec note that call names
# exists. A script added next week without the call is a gate failure, not a silent omission.
V48_SPEC_EXTRA_STEPS = ("04b", "17b", "17n", "70b", "71b")
V48_SPEC_FROM_STEP = 82
_SPEC_CALL_RE = {".py": re.compile(r"^[ \t]*lib_spec\.start\(__file__, (.*)$", re.M),
                 ".R": re.compile(r"^[ \t]*spec_start\(\"([^\"]+)\", (.*)$", re.M)}


def requires_spec_call(name):
    sid = step_id(name)
    return sid is not None and (int(re.match(r"\d+", sid).group()) >= V48_SPEC_FROM_STEP or sid in V48_SPEC_EXTRA_STEPS)


def check_spec_calls(scripts_dir, min_checked=30, build_root=None):
    """Gate F [spec provenance]: every script that requires it calls lib_spec.start / spec_start, and the spec notes named exist.
    Returns failure strings. A reader that checked fewer than `min_checked` scripts fails (it would be a blind one)."""
    build = build_root or os.path.dirname(os.path.abspath(scripts_dir))   # the tree holding results/v48 (tests pass the real one)
    fails, n = [], 0
    for f in sorted(os.listdir(scripts_dir)):
        ext = os.path.splitext(f)[1]
        if ext not in _SPEC_CALL_RE or not requires_spec_call(f):
            continue
        n += 1
        txt = open(os.path.join(scripts_dir, f), encoding="utf-8", errors="replace").read()
        m = _SPEC_CALL_RE[ext].search(txt)
        if not m or (ext == ".R" and m.group(1) != f):
            fails.append(f"GATE F [spec provenance] '{f}' does not call lib_spec.start / spec_start with its own file name at the start of the run")
            continue
        for q in re.findall(r"[\"']([^\"']+\.txt)[\"']", m.group(m.lastindex)):
            if q.startswith("results/v48/") and not os.path.isfile(os.path.join(build, q)):
                fails.append(f"GATE F [spec provenance] '{f}' names the spec note '{q}', which does not exist")
    if n < min_checked:
        fails.append(f"GATE F [spec provenance] only {n} script(s) required the call in {scripts_dir} (expected at least {min_checked}): "
                     f"the check read too little")
    return fails


def scripts_not_in_release(missing):
    """The README clause naming the numbered script files the cited release does not hold ('' when none are missing)."""
    if not missing:
        return ""
    bad = unparsable_script_names(missing)
    if bad:
        raise ValueError(f"GATE F [script names] script file(s) without a parsable step id: {bad}")
    steps = sorted({step_id(f) for f in missing}, key=_step_key)
    named = steps[0] if len(steps) == 1 else ", ".join(steps[:-1]) + " and " + steps[-1]
    return (f", and the {len(missing)} script files of analysis steps {named}, which this tree gained after that release "
            f"(they enter the deposit with the next release)")


_COVERAGE_MARK = "which this tree gained after that release"


def check_release_coverage(readme, dep, missing):
    """Gate F35c: README_SUBMISSION's account of what the cited release holds follows the release's own tree.
    When the cited release is the published one (version >= cited_version) and the build tree has numbered scripts the
    release lacks, the README must carry the clause scripts_not_in_release(missing); in every other case it must not carry
    a clause of that kind. Returns failure strings."""
    s_c, s_r = semver(dep.get("cited_version")), semver(dep.get("version"))
    if s_c is None or s_r is None:
        return ["GATE F [deposit coverage] cited_version or version in DEPOSIT.json is not a vX.Y.Z tag"]
    # 2026-10-21 (v4.8 A2f): a script name without a step id is reported by name, never as a crash (see STEP_ID_RE above).
    _bad = unparsable_script_names(missing)
    if _bad:
        return [f"GATE F [script names] '{f}' has no step id the package readers can parse, so the release-coverage "
                f"statement cannot be derived" for f in _bad]
    flat = " ".join((readme or "").split())
    want = " ".join(scripts_not_in_release(missing if s_r >= s_c else []).split())
    fails = []
    if want and want not in flat:
        fails.append(f"GATE F [deposit coverage] release {dep['version']} is the cited, published one and lacks "
                     f"{len(missing)} numbered script file(s) the tree has ({missing[:3]}...), but README_SUBMISSION "
                     f"does not say so (expected: '{want[:90]}...')")
    if not want and _COVERAGE_MARK in flat:
        fails.append("GATE F [deposit coverage] README_SUBMISSION says the tree gained scripts after the cited release, "
                     "but the release's tree holds every numbered script (or the release is not yet published)")
    return fails


# ------------------------------------------------------------------ controlled-access per-variant data
# A per-variant file derived from a controlled-access cohort (TPMI, Taiwan Biobank, KoGES, Biobank Japan)
# is deposited only when listed here: file name -> who confirmed that the cohort's terms allow
# redistribution, when, and on what basis. build_repo.py refuses any other; verify_repo.py fails on any
# other (2026-09-28). Both find such files with per_variant_controlled() below, so they apply the same
# list with the same detection.
PER_VARIANT_CONFIRMED = {
    "koges_dm_bmi_persnp_wald.csv":
        "the same nine per-SNP Wald ratios and SEs, at 3 dp, as the v4.6 source data, already public in "
        "deposit v1.2.3; deposit confirmed by the corresponding author (2026-09-28)",
}
CONTROLLED_COHORT_RX = re.compile(r"tpmi|taiwan|koges|biobank[ _]japan", re.I)
PER_VARIANT_COL_RX = re.compile(r"^(snp|rsid|variant|marker)$", re.I)


def per_variant_controlled(path):
    """True when a .csv/.tsv file has a per-variant column in its header (SNP, rsid, variant, marker) and
    names a controlled-access cohort in its file name or anywhere in its body (2026-09-28). The file name
    counts because koges_dm_bmi_persnp_wald.csv holds only rsIDs and ratios. Other file types: False."""
    import csv
    import io
    if not path.lower().endswith((".csv", ".tsv")):
        return False
    with io.open(path, encoding="utf-8", errors="replace", newline="") as fh:
        text = fh.read()
    hdr = next(csv.reader(io.StringIO(text)), [])
    return (any(PER_VARIANT_COL_RX.match(h.strip()) for h in hdr)
            and bool(CONTROLLED_COHORT_RX.search(os.path.basename(path)) or CONTROLLED_COHORT_RX.search(text)))


# ------------------------------------------------------------------ Taiwan Biobank comparator
# False leaves the Taiwan Biobank waist comparator out of this version: out of the deposit and the package
# README (see build_repo.py and build_submission_v1.py for exactly what it controls). True restores it.
# The figure, workbook and summary builders import INCLUDE_TWB from here; twb_switch_mismatches() makes
# every builder refuse if any of them defines a value that disagrees with this one.
INCLUDE_TWB = False
TWB_ONLY_SCRIPTS = ("30_koges_dm_to_twb_waist.py", "30b_twb_edge_mr.R")
# The comparator's edge label as it appears in derived data (text summary, panel CSV, workbook).
TWB_EDGE_RX = re.compile(r"KoGES[-_ ]?DM\s*(?:->|→)\s*TWB[-_ ]?Waist", re.I)
# Any mention of the cohort in derived data: its abbreviation as a label, or its name.
# (2026-09-28) The name allows any run of whitespace (line breaks and non-breaking spaces included),
# underscores, hyphens and dashes (ASCII, soft, U+2010/U+2011, en, em), zero-width characters, a byte-order
# mark or Markdown emphasis ('*') between the two words: the pattern allowed one space, '_' or '-', so a
# hard-wrapped "Taiwan\nBiobank" or an NBSP hid a mention.
TWB_ANY_RX = re.compile(r"(?<![A-Za-z])TWB(?![a-z])"
                        r"|Taiwan[\s_*\-\u00ad\u2010\u2011\u2013\u2014\u200b-\u200d\u2060\ufeff]*Biobank", re.I)
_TWB_DEF_RX = re.compile(r"^[ \t]*INCLUDE_TWB[ \t]*(?:=|<-)[ \t]*(\S+)", re.M)


def twb_switch_mismatches(base):
    """Every INCLUDE_TWB definition in the build tree's scripts/ and figures/ (other than this file) must
    be this module's value, as a literal or imported from here. Found by scanning, not from a list, so a
    new site is covered too. Returns problem strings; empty means the switch is consistent."""
    import glob
    want, probs, sites = INCLUDE_TWB, [], 0
    for p in sorted(glob.glob(os.path.join(base, "scripts", "*.py")) + glob.glob(os.path.join(base, "scripts", "*.R"))
                    + glob.glob(os.path.join(base, "figures", "*.py")) + glob.glob(os.path.join(base, "figures", "*.R"))):
        if os.path.basename(p) == "lib_package.py" or os.path.basename(p).startswith("_"):
            continue
        with open(p, encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        for m in _TWB_DEF_RX.finditer(src):
            sites += 1
            rhs = m.group(1).rstrip(";")
            rel = os.path.relpath(p, base).replace("\\", "/")
            if rhs.endswith(".INCLUDE_TWB") or rhs.endswith("$INCLUDE_TWB"):
                continue                                         # read from this module
            val = {"True": True, "TRUE": True, "False": False, "FALSE": False}.get(rhs)
            if val is None:
                probs.append(f"{rel}: INCLUDE_TWB is set from {rhs!r}, which is neither a literal nor "
                             f"lib_package.INCLUDE_TWB")
            elif val != want:
                probs.append(f"{rel}: INCLUDE_TWB = {rhs}, but lib_package.INCLUDE_TWB = {want}")
    return probs


# ------------------------------------------------------------------ the graphical abstract against the manuscript (2026-10-23, v4.8 A3.6 built, A3.7 INSTALLED AND WIRED INTO gate_package.py F22)
# Gate F22 of v4.7 asserted that GraphicalAbstract.pdf prints the BMI->HF direct effect +0.42 of results/mvmr_cascade.csv and that the Abstract states it. The v4.8 graphical abstract prints
# conditional odds ratios, a CAD share and the staging bounds instead, so that rung described a retired picture. check_ga_v48() replaces it (A3.7: gate_package.py F22 calls it with body_text set).
# The author asked on 2026-10-23 for the picture to be installed in A3.7 rather than at A5. The Abstract does not state OR 1.51 or OR 1.72 until A5 writes them, so the Abstract-agreement half
# of F22 (F22b) is NOT called by the gate today (A5 BLOCKER, recorded in gate_package.py above F22); the agreement F22 enforces now is with the MANUSCRIPT BODY (F22b-body).
#   F22a truth      each string the picture must print is re-derived HERE from the pinned CANONICAL_FACTS "v48" block (not read from the picture's own strings file) and must be
#                   in the PDF text layer; any decimal, ratio, per-cent or per-cent-range token that is neither one of those strings' tokens nor an axis tick fails, so a stray '+0.41', '+0.42',
#                   '1.52' or '21%' fails (the original defect: a lossy 3-decimal copy printing +0.41 against +0.42 everywhere else).
#   F22a-pos        POSITION (A3.7, V8's major finding: a picture that put the European and East Asian odds ratios in each other's panels passed F22a, which read presence only). Every
#                   required string lies inside its own panel's x-range and below its panel heading, read from the PDF span boxes (PyMuPDF): panel x-ranges run from one heading's left
#                   edge to the next heading's, found by the headings' own text. A4 (F1, 2026-10-24; V9's minor finding): a Y BOUND as well. Each required string must end above the caption rule (the
#                   one long horizontal stroke that separates the panels from the caption strip), so an odds ratio moved into the caption under its own panel fails. The picture has no drawn
#                   panel box, so the caption rule is the lower edge of every panel; it is found in the vector layer and a picture without one is UNCHECKED, never clean.
#   F22b-body       the picture and the manuscript BODY agree: every number the picture prints stands, at the same precision, in Table 1, the figure legends or Results (GA_BODY_FILES).
#                   Truth against the canonical value is F22a's job and agreement with the body is this one's; a number can be in the body and wrong (Lumbers' CAD-only OR is 1.52).
#   F22b        (NOT CALLED YET; A5 blocker) the odds ratios the panels print (Europe, East Asia) must be stated in the Abstract, as 'OR 1.51 (95% CI 1.42-1.61)' or '1.51 (1.42-1.61)'.
#                   check_ga_v48(..., abstract_agreement=True) is the A5 form and is what the A3.6 rungs of group Q still run on the frozen scratch picture.
#   F22c title      the title the picture prints (its largest-size text) equals the part of FRONT_MATTER's title before the colon, and FRONT_MATTER's title equals the Abstract's.
#   F22d size       no text of the picture is below 7 pt (the author's annotation rule, 2026-09-25; F27d's 6-pt floor and F27f's 7/8/10/12 scale scan both exclude this picture).
# The reader must not be blind or flooded: the text layer is bounded in length and must recover two strings that are known to be in the picture.
GA_TICKS = ("0.5", "0.75", "1.0")
GA_TEXT_BAND = (300, 2500)
GA_PROBES = ("European data", "CKM stage order")
_GA_TOKEN_RX = re.compile(r"\d+/\d+|\d+\.\d+|\d+(?:[\u2013-]\d+)?%")        # a ratio, a decimal, a per cent, or a per-cent range ('16-25%') as ONE token
GA_BODY_FILES = ("TABLES.md", "FIGURE_LEGENDS.md", "RESULTS.md")          # the manuscript body F22b reads: Table 1, the figure legends, Results
GA_RULE_MIN_FRAC = 0.8                                                    # F22a-pos y bound: the caption rule is a horizontal stroke at least this share of the page wide (the installed picture's is 95%)
GA_RULE_TOL = 0.5                                                         # pt a required string's bottom edge may lie below the rule (0 on every clean string: the lowest ends 10 pt above it)
GA_MIN_PT = 7.0                                                           # no text of the picture below this size (F22d); a 0.06 pt rounding allowance is applied
# 2026-10-28 (v4.8 A5.3 step 0): panel b's heading is now "East Asian conditional model" (author decision 3 removed "prespecified"); the anchor follows it.
GA_PANELS = (("a", "European data", ("a4", "a5", "a6", "a6b")), ("b", "East Asian conditional model", ("b4", "b5")), ("c", "CKM stage order", ("c4", "c5")))   # (panel, heading text, required ids in it)
_GA_EN = "\u2013"


def _ga_norm(t):
    return " ".join((t or "").replace("\u00a0", " ").split())


def ga_required(base):
    """{id: string} the graphical abstract must print, derived from the v48 block of manifest/CANONICAL_FACTS.json (full precision, formatted here)."""
    import json
    v = json.load(open(os.path.join(base, "manifest", "CANONICAL_FACTS.json"), encoding="utf-8"))["v48"]
    d = lambda q, k: (v[q]["derived"][k]["v"] if isinstance(v[q]["derived"][k], dict) else v[q]["derived"][k])
    val = lambda q, k: v[q]["values"][k]["v"]
    orci = lambda q: f"{d(q, 'or'):.2f} ({d(q, 'or_lo'):.2f}{_GA_EN}{d(q, 'or_hi'):.2f})"
    pt, lo, hi = (val("Q2", k) for k in ("point", "lo95", "hi95"))
    return {"a4": "OR " + orci("Q1"), "a5": f"{pt:.0f}% ({lo:.0f}{_GA_EN}{hi:.0f}%) attributed to CAD", "a6": f"about {100 - pt:.0f}% not attributed to CAD", "a6b": "in this model",
            "b4": "OR " + orci("Q3"), "b5": orci("Q4"),
            "c4": f"same connections per trait: {val('Q7', 'primary.C_min_dec'):.3f}{_GA_EN}{val('Q7', 'primary.C_max_dec'):.3f}",
            "c5": f"observed: {int(val('Q7', 'primary.obs_forward'))}/{int(val('Q7', 'primary.obs_cross'))} = {val('Q7', 'primary.obs_concordance'):.3f}"}


def ga_title_from_pdf(pdf):
    """The title the picture prints: its largest-size text spans, in reading order, joined (PyMuPDF)."""
    import fitz
    spans = [s for b in fitz.open(pdf)[0].get_text("dict")["blocks"] if b.get("type") == 0 for l in b["lines"] for s in l["spans"] if s["text"].strip()]
    if not spans:
        return ""
    top = max(s["size"] for s in spans)
    return _ga_norm(" ".join(s["text"] for s in spans if abs(s["size"] - top) < 0.05))


def ga_text(pdf):
    import fitz
    return _ga_norm("\n".join(p.get_text() for p in fitz.open(pdf)))


def ga_title_of(md, front=True):
    """The title as authored: FRONT_MATTER's '## Title' block (bold, hard-wrapped) or ABSTRACT's '**Title:**' line, whitespace-joined; '' when absent."""
    if front:
        m = re.search(r"^## Title\s*\n(.*?)\n\s*\n", md, flags=re.S | re.M)
        return _ga_norm(m.group(1).replace("**", "")) if m else ""
    m = re.search(r"^\*\*Title:\*\*\s*(.+)$", md, flags=re.M)
    return _ga_norm(m.group(1)) if m else ""


def ga_or_regex(orstr):
    """'OR 1.51 (1.42-1.61)' -> a regex for the Abstract's 'OR 1.51 (95% CI 1.42-1.61)' or the bare '1.51 (1.42-1.61)'."""
    m = re.search(r"([\d.]+) \(([\d.]+)\u2013([\d.]+)\)", orstr)
    return re.compile(rf"{re.escape(m.group(1))} \((?:95% CI )?{re.escape(m.group(2))}[\u2013-]{re.escape(m.group(3))}\)")


def ga_numbers(text):
    """The number tokens of `text` (ratios, decimals, per cents, per-cent ranges), in order."""
    return _GA_TOKEN_RX.findall(_ga_norm(text))


def ga_body_missing(text, body):
    """The number tokens of `text` that do not stand, as whole tokens, in `body` (compared after NBSP normalisation; a token is not found inside a longer number)."""
    b = _ga_norm(body)
    return [t for t in ga_numbers(text) if not re.search(r"(?<![\d.])" + re.escape(t) + r"(?!\d)", b)]


def ga_small_text(pdf, min_pt=GA_MIN_PT):
    """[(text, size)] of every text span of the picture below `min_pt` (a 0.06 pt allowance for the rounding of sizes)."""
    import fitz
    return [(s["text"].strip(), round(s["size"], 2)) for b in fitz.open(pdf)[0].get_text("dict")["blocks"] if b.get("type") == 0
            for l in b["lines"] for s in l["spans"] if s["text"].strip() and s["size"] < min_pt - 0.06]


def ga_positions(pdf, req):
    """F22a-pos. -> failure strings: every required string of each panel (GA_PANELS) must be found exactly once and lie inside its own panel's x-range (from its heading's left edge
    to the next heading's) and below its heading. Headings are found by their own text (the topmost occurrence: 'European data' also occurs in the caption)."""
    import fitz
    pg = fitz.open(pdf)[0]
    out, heads = [], {}
    for pid, htxt, _ in GA_PANELS:
        hits = pg.search_for(htxt)
        if not hits:
            return [f"GATE F [F22a-pos graphical abstract] panel {pid}'s heading {htxt!r} is not found in the picture, so no string can be placed - treat as UNCHECKED"]
        heads[pid] = min(hits, key=lambda r: r.y0)
    rules = [d["rect"] for d in pg.get_drawings() if d["rect"].height < 1.5 and d["rect"].width > GA_RULE_MIN_FRAC * pg.rect.width]
    if not rules:
        return [f"GATE F [F22a-pos graphical abstract] no caption rule (a horizontal stroke wider than {GA_RULE_MIN_FRAC:.0%} of the page) is found in the picture's vector layer, so no string can be bounded from below - treat as UNCHECKED"]
    rule_y = max(r.y1 for r in rules)
    order = sorted(heads, key=lambda k: heads[k].x0)
    lo = {k: heads[k].x0 - 1.0 for k in heads}
    hi = {k: (heads[order[i + 1]].x0 - 1.0 if i + 1 < len(order) else pg.rect.x1) for i, k in enumerate(order)}
    for pid, htxt, ids in GA_PANELS:
        for i in ids:
            hits = pg.search_for(req[i])
            if len(hits) != 1:
                out.append(f"GATE F [F22a-pos graphical abstract] {i} {req[i]!r} is found {len(hits)} times in the picture (expected once), so its panel cannot be checked")
                continue
            r = hits[0]
            if r.x0 < lo[pid] or r.x1 > hi[pid]:
                out.append(f"GATE F [F22a-pos graphical abstract] {i} {req[i]!r} lies at x {r.x0:.0f}-{r.x1:.0f} pt, outside panel {pid}'s x-range {lo[pid]:.0f}-{hi[pid]:.0f} pt (heading {htxt!r})")
            elif r.y0 < heads[pid].y1 - 1.0:
                out.append(f"GATE F [F22a-pos graphical abstract] {i} {req[i]!r} lies at y {r.y0:.0f} pt, not below panel {pid}'s heading (its bottom edge is {heads[pid].y1:.0f} pt)")
            elif r.y1 > rule_y + GA_RULE_TOL:
                out.append(f"GATE F [F22a-pos graphical abstract] {i} {req[i]!r} ends at y {r.y1:.1f} pt, below the caption rule at y {rule_y:.1f} pt: it is in the caption strip, not in panel {pid}")
    return out


def check_ga_v48(pdf, abstract_text, front_text, base, body_text=None, abstract_agreement=True):
    """Gate F22 (v4.8 form): -> failure strings (empty when the picture is true and carries FRONT_MATTER's title).
    With body_text=None (the A3.6 form, kept for the frozen scratch picture of group Q) it also asserts F22b, agreement with the Abstract. With body_text set (A3.7, what gate_package.py calls)
    it adds F22a-pos, F22b-body (agreement with the manuscript body) and F22d (size floor), and F22b only when abstract_agreement is True (A5)."""
    out = []
    text = ga_text(pdf)
    if not GA_TEXT_BAND[0] <= len(text) <= GA_TEXT_BAND[1] or not all(p in text for p in GA_PROBES):
        return [f"GATE F [F22 graphical abstract] the text layer is not a trustworthy read of the picture ({len(text)} characters; band {GA_TEXT_BAND}; probes {[p for p in GA_PROBES if p not in text]} missing) - treat as UNCHECKED"]
    req = ga_required(base)
    for k, s in req.items():
        if s not in text:
            out.append(f"GATE F [F22a graphical abstract] does not print {k} {s!r}, which the pinned v48 facts give")
    ok_tokens = {t for s in req.values() for t in _GA_TOKEN_RX.findall(s)} | set(GA_TICKS)
    stray = sorted({t for t in _GA_TOKEN_RX.findall(text)} - ok_tokens)
    if stray:
        out.append(f"GATE F [F22a graphical abstract] prints number(s) the facts do not give and that are not axis ticks: {stray}")
    ab = _ga_norm(abstract_text)
    if abstract_agreement:
        for k in ("a4", "b4"):
            if not ga_or_regex(req[k]).search(ab):
                out.append(f"GATE F [F22b graphical abstract] the Abstract does not state the odds ratio printed in panel {k[0]} ({req[k]}), so the picture and the manuscript cannot both be right")
    if body_text is not None:
        out += ga_positions(pdf, req)
        for t in sorted({t for t in ga_body_missing(text, body_text)} - set(GA_TICKS)):
            out.append(f"GATE F [F22b-body graphical abstract] the picture prints {t!r}, which is not in the manuscript body ({', '.join(GA_BODY_FILES)}), so the picture and the manuscript cannot both be right")
        small = ga_small_text(pdf)
        if small:
            out.append(f"GATE F [F22d graphical abstract] {len(small)} text span(s) below {GA_MIN_PT:g} pt, the author's annotation rule; first: {small[0][0][:40]!r} at {small[0][1]} pt")
    ft, at = ga_title_of(front_text, True), ga_title_of(abstract_text, False)
    shown = ga_title_from_pdf(pdf)
    if not ft or ft != at:
        out.append(f"GATE F [F22c graphical abstract] FRONT_MATTER's title and the Abstract's differ ({ft!r} vs {at!r})")
    elif shown != ft.split(":")[0].strip():
        out.append(f"GATE F [F22c graphical abstract] the picture's title {shown!r} is not the part of the manuscript's title before the colon ({ft.split(':')[0].strip()!r})")
    return out
