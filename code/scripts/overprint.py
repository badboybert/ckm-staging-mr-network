# -*- coding: utf-8 -*-
"""Text-collision scans for figure PDFs: ONE implementation, imported by gate_package.py (F27b/F27c) and by
verify_rebuttal_r10.py, so the gate and the letter's check cannot drift apart.

same_line(page)   - a character that starts more than 1 pt inside the previous character of the SAME horizontal
                    text line (two labels fused into one line: the v4.5 SupplFig5 tick collision, 3.3 pt).
cross_line(page)  - two characters from DIFFERENT text lines whose boxes overlap by at least `frac` of the
                    smaller box (one label printed over another: the v4.5/v4.6 Figure 3 '0.27' over 'Egger').

Run as a script for a self-test on real artefacts:  python scripts/overprint.py --self-test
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

import sys


def _chars(page):
    """Each visible character with an INK box: its own x-extent, and baseline to cap height vertically.
    PyMuPDF's character box runs from the font's descender to its ascender, so two lines of a stacked label
    at a normal line height overlap by a quarter of a box without any ink touching."""
    for bi, b in enumerate(page.get_text("rawdict")["blocks"]):
        for li, ln in enumerate(b.get("lines", [])):
            for s in ln["spans"]:
                for c in s["chars"]:
                    if c["c"].strip():
                        x0, _y0, x1, _y1 = c["bbox"]
                        oy = c["origin"][1]
                        if abs(ln["dir"][1]) > 1e-3:          # rotated text: keep the box PyMuPDF gives
                            box = c["bbox"]
                        else:
                            box = (x0, oy - 0.70 * s["size"], x1, oy)
                        yield (bi, li), ln["dir"], dict(c, bbox=box)


def same_line(page):
    out = []
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            dx, dy = ln["dir"]
            if abs(dy) > 1e-3 or dx < 0.999:
                continue
            ch = [c for s in ln["spans"] for c in s["chars"] if c["c"].strip()]
            for a, c in zip(ch, ch[1:]):
                ax0, ay0, ax1, ay1 = a["bbox"]
                cx0, cy0, cx1, cy1 = c["bbox"]
                if cx0 < ax1 - 1.0 and min(ay1, cy1) - max(ay0, cy0) > 1.0 and cx0 > ax0:
                    out.append(f"{a['c']}{c['c']} by {ax1 - cx0:.1f} pt")
    return out


# Raised markers ink only the top of their box, so the baseline-to-cap-height model overstates them: the S1
# significance asterisks sit clear of their numbers but would read as a 1.2 pt overlap.
RAISED = set("*†‡°'\"")


def cross_line(page, min_w=0.5, min_h=0.1):
    """Pairs of characters on different text lines whose ink boxes overlap: by more than min_w pt across and
    min_h pt down. Calibrated on the shipped figures, where no two lines of normal stacked text come closer
    than 1.0 pt (so any overlap is a collision), against the v4.5 Figure 3 '0.27'/'Egger' pair (0.17 pt) and
    its panel-f tag over the rotated axis title (3.3 pt)."""
    ch = [(k, c["c"], c["bbox"]) for k, _d, c in _chars(page) if c["c"] not in RAISED]
    out = []
    ch.sort(key=lambda t: t[2][0])
    for i, (ka, ca, (ax0, ay0, ax1, ay1)) in enumerate(ch):
        for kb, cb, (bx0, by0, bx1, by1) in ch[i + 1:]:
            if bx0 >= ax1:
                break
            if kb == ka:
                continue
            w = min(ax1, bx1) - max(ax0, bx0)
            h = min(ay1, by1) - max(ay0, by0)
            if w > min_w and h > min_h:
                out.append(f"'{ca}' x '{cb}' at ({ax0:.0f},{ay0:.0f}) by {h:.2f} pt")
    return out


def below_floor(page, floor=6.0):
    """Text smaller than the house floor (typography rule, 2026-09-25: no figure text below 6 pt). Returns
    (bad, scripts). A plotmath exponent or subscript is set at 70-80% of its line ('10^-3', 'beta[EAS]'), so a
    short run (<= 4 characters) at <= 85% of a larger run on the SAME line is counted as a script, not a
    violation; `scripts` lists them so a caller can see the exemption is exercised rather than vacuous."""
    bad, scripts = [], []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            sp = [s for s in ln["spans"] if s["text"].strip()]
            top = max((s["size"] for s in sp), default=0)
            for s in sp:
                if s["size"] >= floor - 0.05:
                    continue
                t = s["text"].strip()
                rec = f"{t[:24]!r} {s['size']:.1f} pt at ({s['bbox'][0]:.0f},{s['bbox'][1]:.0f})"
                if top >= floor - 0.05 and s["size"] <= 0.85 * top and len(t) <= 4:
                    scripts.append(rec)
                else:
                    bad.append(rec)
    return bad, scripts


def scan(path):
    import fitz
    d = fitz.open(path)
    try:
        return same_line(d[0]), cross_line(d[0])
    finally:
        d.close()


if __name__ == "__main__":
    import glob, os
    root = P4_ROOT
    pk = sorted(glob.glob(os.path.join(root, "submission package v4.*")))[-1]
    for p in sorted(glob.glob(os.path.join(pk, "0[34]_*", "*.pdf"))):
        s, x = scan(p)
        print(f"{os.path.basename(p):22s} same-line {len(s):3d}  cross-line {len(x):3d}  {x[:4]}")
    if "--self-test" in sys.argv:
        # positive controls are REAL shipped artefacts, not fixtures this module wrote
        s45, _ = scan(os.path.join(root, "submission package v4.5", "04_supplementary", "SupplFig5.pdf"))
        assert s45, "self-test: same_line() no longer sees the v4.5 SupplFig5 tick collision"
        _, x45 = scan(os.path.join(root, "submission package v4.5", "03_main_figures", "Figure3.pdf"))
        assert any("'7' x 'E'" in x or "'E' x '7'" in x for x in x45), f"self-test: cross_line() misses 0.27/Egger: {x45}"
        assert any("f" in x and ")" in x for x in x45), f"self-test: cross_line() misses the panel-f tag: {x45}"
        _, xs1 = scan(os.path.join(root, "submission package v4.5", "04_supplementary", "SupplFig1.pdf"))
        assert not xs1, f"self-test: cross_line() flags the S1 asterisks, which sit clear of their numbers: {xs1}"
        print("self-test: same_line() sees the v4.5 SupplFig5 collision:", s45[:2])
        print("self-test: cross_line() sees the v4.5 Figure 3 collisions:", x45[:3])
        # below_floor(): v4.5 Figure 4 printed its panel annotations at 5.2-5.7 pt (a real violation); the
        # current package's Figure 4 keeps 4.2-4.8 pt plotmath scripts, which must be exempt, not unseen
        import fitz
        d = fitz.open(os.path.join(root, "submission package v4.5", "03_main_figures", "Figure4.pdf"))
        b45, _ = below_floor(d[0]); d.close()
        assert b45, "self-test: below_floor() misses the v4.5 Figure 4 annotations at 5.2-5.7 pt"
        d = fitz.open(os.path.join(pk, "03_main_figures", "Figure4.pdf"))
        bnow, snow = below_floor(d[0]); d.close()
        assert snow and not bnow, f"self-test: below_floor() on current Figure 4: bad={bnow[:3]} scripts={snow[:3]}"
        print("self-test: below_floor() sees the v4.5 Figure 4 annotations:", b45[:2])
        print("self-test: below_floor() exempts current Figure 4's scripts:", snow[:2])
