"""Numbers added in the 15 December 2026 revision (review1215), each DERIVED from the file that produces it and required to appear
exactly once, as printed, on its surface. Added after the independent check V7 found that a wrong range ('15-18%') passed every gate
because no gate read these numbers. Called by qa_manuscript.py (section 8b). 2026-12-15 (V8): the Discussion no longer prints the +SBP model's BMI OR or the SBP OR (biased by BMI-adjusted SBP associations); Table 1's refit cell is now read.

Sources: results/v48/mvmr_hf_pool_refit.csv (scripts/98_hf_instrument_pool_refit.R), data/mvmr/union_clump.clumped and
data/instruments/<trait>.clumped.tsv (the instrument pool), results/mediation_covariance_sensitivity.csv (the covariance sweep),
results/steiger_lor.csv (Steiger), and lib_prior_work's recorded Lumbers values (the CAD-only attenuation)."""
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

import csv
import io
import math
import os
import re

BASE = P4_BASE


def _rd(fig_dir, name):
    return io.open(os.path.join(fig_dir, name), encoding="utf-8").read().replace("\u00a0", " ")


def _f2(x):
    return f"{x:.2f}"


def expected(base=BASE, fig_dir=None):
    """{label: (file, exact string)} built from the source files only."""
    rows = list(csv.DictReader(io.open(os.path.join(base, "results", "v48", "mvmr_hf_pool_refit.csv"), encoding="utf-8")))
    R = {(r["model"], r["exposure"]): r for r in rows}
    n = {m: int(R[(m, "BMI")]["n_snps"]) for m in ("primary", "core_only", "plus_sbp", "plus_sbp_ldl")}
    nsl = n["primary"] - n["core_only"]
    # the clumps behind the SBP/LDL-only index variants that also hold BMI, T2D or CAD list members
    lists = {t: {r["SNP"] for r in csv.DictReader(io.open(os.path.join(base, "data", "instruments", f"{t}.clumped.tsv"), encoding="utf-8"), delimiter="\t")}
             for t in ("BMI", "T2D", "CAD")}
    core = set().union(*lists.values())
    clump = {}
    for ln in io.open(os.path.join(base, "data", "mvmr", "union_clump.clumped"), encoding="utf-8"):
        f = ln.split()
        if len(f) > 11 and f[2].startswith("rs"):
            clump[f[2]] = {re.sub(r"\(\d+\)", "", x) for x in f[11].split(",") if x != "NONE"}
    hf = {r["SNP"] for r in csv.DictReader(io.open(os.path.join(base, "data", "mvmr", "model_HF_via_CAD.tsv"), encoding="utf-8"), delimiter="\t")}
    only = [s for s in hf if s not in core]
    assert len(only) == nsl, (len(only), nsl)
    mixed = sum(1 for s in only if clump[s] & core)
    co = R[("core_only", "BMI")]
    sweep = [r for r in csv.DictReader(io.open(os.path.join(base, "results", "mediation_covariance_sensitivity.csv"), encoding="utf-8")) if r["exposure"] == "T2D"]
    lo, hi = min(float(r["pm_product_lo"]) for r in sweep), max(float(r["pm_product_hi"]) for r in sweep)
    st = {(r["exposure"], r["outcome"]): float(r["steiger_p"]) for r in csv.DictReader(io.open(os.path.join(base, "results", "steiger_lor.csv"), encoding="utf-8"))}
    m, e = f"{st[('HF', 'CAD')]:.1e}".split("e")
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    assert st[("CAD", "HF")] == 0.0  # printed as P < 10^-300 (below double precision)
    import lib_prior_work as PW
    # 2026-12-15 (review1215 step 2): read the comparator from the figures folder under test, not the real one,
    # so a mutated comparator in a copied folder reaches this gate.
    src = PW.load_sources(fig_dir or os.path.join(base, "figures"))
    lu, ladj = src["Lumbers"]["unadjusted"], src["Lumbers"]["value"]
    att = 100 * (1 - math.log(ladj) / math.log(lu))
    return {
        "R pool count": ("RESULTS.md", f"Of the {n['primary']} instruments, {nsl} had index variants selected only for SBP or LDL cholesterol"),
        "R refit OR": ("RESULTS.md", f"In a post hoc refit without them, BMI's conditional odds ratio was {_f2(float(co['or']))} (95% CI {_f2(float(co['or_lci']))}–{_f2(float(co['or_uci']))}; {n['core_only']} instruments)."),
        "T1 refit": ("TABLES.md", f"Post hoc: without the {nsl} instruments whose index variants were selected only for SBP or LDL cholesterol, OR {_f2(float(co['or']))} ({_f2(float(co['or_lci']))}–{_f2(float(co['or_uci']))})"),
        "R CAD share": ("RESULTS.md", f"CAD's estimated contribution was {round(float(co['cad_share_product_pct'])):d}% in the refit without the instruments selected only for SBP or LDL cholesterol (Supplementary Table S3c)."),
        # the caveats on the refits that add SBP (V9 n1): fixed sentences, required verbatim so that deleting or softening one fails
        "R caveat": ("RESULTS.md", "but they use BMI-adjusted SBP associations, which can bias BMI's coefficient."),
        "M caveat": ("METHODS.md", "the latter with BMI-adjusted SBP associations, so it checks the instrument pool and not BMI's adjusted coefficient."),
        "D caveat": ("DISCUSSION.md", "so they check the instrument pool and do not measure how much of BMI's association runs through blood pressure"),
        "SM caveat": ("SUPPL_METHODS.md", "so those two models test the instrument pool, not BMI's adjusted effect or CAD's contribution."),
        "R Steiger": ("RESULTS.md", f"(CAD instruments, *P* < 10⁻³⁰⁰; HF instruments, *P* = {float(m):.1f} × 10{str(int(e)).translate(sup)};"),
        "M pool count": ("METHODS.md", f"so {nsl} of them had index variants selected only for SBP or LDL cholesterol"),
        "SM pool": ("SUPPL_METHODS.md", f"{nsl} index variants appeared only in the SBP or LDL cholesterol lists (other variants in {mixed} of those {nsl} clumps"),
        "SM counts": ("SUPPL_METHODS.md", f"without those {nsl} variants ({n['core_only']} instruments)"),
        "SM n SBP": ("SUPPL_METHODS.md", f"({n['plus_sbp_ldl']} instruments; one variant lacked"),
        "D Lumbers": ("DISCUSSION.md", f"lowered BMI's odds ratio from {_f2(lu)} to {_f2(ladj)}, about {round(att):d}% of the association on the log-odds scale"),
        "SR sweep": ("SUPPL_RESULTS.md", f"the limits spanned {round(lo):d}–{round(hi):d}%"),
    }


def check_refit_numbers(fig_dir, base=BASE):
    """[(ok, message)]: one result per derived string; it must occur exactly once in its file."""
    try:
        exp = expected(base, fig_dir)
    except Exception as e:  # a source that cannot be read fails the gate, never passes it
        return [(False, f"review1215 numbers: the source files could not be read -- {e!r}")]
    out, bad = [], []
    cache = {}
    for label, (f, s) in exp.items():
        t = cache.setdefault(f, _rd(fig_dir, f))
        if t.count(s) != 1:
            bad.append(f"{label} ({f}: {t.count(s)}x '{s[:90]}')")
    out.append((not bad, f"review1215 numbers: {len(exp)} strings (derived from the refit, clump, sweep, Steiger and Lumbers sources, and four fixed caveats) each appear "
                         f"exactly once on their surface" + (" -- MISSING/CHANGED " + "; ".join(bad) if bad else "")))
    # 2026-12-15 (V10 m3): the retired reading must not come back. The models that add SBP (BMI-adjusted SBP data) test the
    # instrument pool only, so no main-text surface may print their BMI odds ratio, SBP's odds ratio per 10 mmHg, or 'persisted (OR'.
    try:
        rows = {(r["model"], r["exposure"]): r for r in csv.DictReader(io.open(os.path.join(base, "results", "v48", "mvmr_hf_pool_refit.csv"), encoding="utf-8"))}
        banned = {_f2(float(rows[(m, "BMI")]["or"])) for m in ("plus_sbp", "plus_sbp_ldl")}
        banned.add(_f2(math.exp(10 * float(rows[("plus_sbp", "SBP")]["b"]))))
        banned.add("persisted (OR")
    except Exception as e:
        return out + [(False, f"review1215 retired readings: the refit file could not be read -- {e!r}")]
    hits = []
    for f in ("ABSTRACT.md", "RESULTS.md", "DISCUSSION.md", "CONCLUSIONS.md", "TABLES.md", "RESEARCH_INSIGHTS.md", "FIGURE_LEGENDS.md"):
        t = cache.setdefault(f, _rd(fig_dir, f))
        hits += [f"{f}: '{x}'" for x in sorted(banned) if x in t]
    out.append((not hits, f"review1215 retired readings: no main-text surface prints {sorted(banned)}" + (" -- FOUND " + "; ".join(hits) if hits else "")))
    return out
