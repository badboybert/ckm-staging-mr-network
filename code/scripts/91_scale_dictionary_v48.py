# -*- coding: utf-8 -*-
"""Step 91 (v4.8, A2 task E-data item 2; was numbered 87 until 2026-10-21 (v4.8 A2f), when 87 was found to be also used by 87_subtype_cad_share.py): write results/v48/scale_dictionary_v48.md.
Corrected European eGFR labels (ln(eGFR), not per-SD), measured residual SDs for every continuous trait (script 84), and the
eGFR conversion table. Specification: results/v48/egfr_scale_SPEC.txt (Amendments 1 and 2). POST HOC, descriptive.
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

import csv, io, json, os

BASE = P4_BASE
RES = os.path.join(BASE, "results"); V48 = os.path.join(RES, "v48")
j = json.load(io.open(os.path.join(V48, "egfr_scale_v48.json"), encoding="utf-8"))
SIG = j["egfr_full_file"]["median"]
inst = j["instruments"]
if not (0.15 < SIG < 0.25) or not j["checks_passed"]:
    raise SystemExit("FATAL: script 84 output missing or failed its checks")
ship = io.open(os.path.join(RES, "scale_dictionary.md"), encoding="utf-8").read()
assert "log(eGFR) per-SD" in ship, "the shipped dictionary no longer carries the label this file corrects"

edges = list(csv.DictReader(io.open(os.path.join(RES, "edges_standardised.csv"), encoding="utf-8")))
x2e = [r for r in edges if r["outcome"] == "eGFR"]
e2x = [r for r in edges if r["exposure"] == "eGFR"]
if len(x2e) != 9 or len(e2x) != 10:
    raise SystemExit(f"FATAL: expected 9 + 10 eGFR edges, found {len(x2e)} + {len(e2x)}")


def s(k, d=3):
    return f"{inst[k]['median']:.{d}f}" if k in inst else "n/a"


L = []
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/egfr_scale_SPEC.txt"], outputs=["results/v48/scale_dictionary_v48.md"], log=None)
w = L.append
w("# Scale dictionary, v4.8 corrections (2026-10-21)")
w("")
w("Supersedes `results/scale_dictionary.md` for the eGFR row and adds a measured residual SD for each continuous trait. The shipped file is untouched.")
w("Residual SD = median over the clumped instruments of se x sqrt(2 f (1 - f) N) (script 84, `results/v48/egfr_scale_v48.json`); a trait analysed per SD gives about 1.")
w("")
w("| Trait | EUR source / scale | measured SD (EUR) | EAS source / scale | measured SD (EAS) | Comparable? |")
w("|---|---|---|---|---|---|")
w(f"| BMI | Yengo 2018, per SD | {s('BMI')} | BBJ Akiyama 2017, rank-inverse-normal (RINT) per SD | {s('BMI.eas')} | **Yes** (both per SD) |")
w(f"| SBP | Evangelou 2018, **per mmHg** | {s('SBP',1)} mmHg | BBJ Kanai 2018, RINT per SD | {s('SBP.eas')} | **Only after conversion**: x SD_SBP = 19.3 mmHg (the measured SD, {s('SBP',1)} mmHg, is {100*(1-inst['SBP']['median']/19.3):.1f}% below 19.3, so a converted EUR effect is about {100*(19.3/inst['SBP']['median']-1):.1f}% too large) |")
w(f"| LDL / HDL / TC / TG | GLGC 2021, per SD | {s('LDL')} / {s('HDL')} / {s('TC')} / {s('TG')} | BBJ Kanai 2018, RINT per SD | {s('LDL.eas')} / {s('HDL.eas')} / {s('TC.eas')} / {s('TG.eas')} | **Yes** (both per SD; EUR measured SD about 1.09, an N or standardisation offset of about 9%, not a unit change) |")
w(f"| HbA1c | Chen 2021 (MAGIC), %-HbA1c units | not checkable: the instrument file has no allele frequency | BBJ Kanai 2018, RINT per SD | {s('HbA1c.eas')} | **No** (unchanged) |")
w(f"| **eGFR** | Stanzick 2021 (CKDGen + UK Biobank): **natural-log eGFR (creatinine, CKD-EPI), effect per allele on the ln scale** | **{SIG:.3f}** (residual SD of ln eGFR; full-file median over {j['egfr_full_file']['n_common']/1e6:.2f} million common variants; instruments {s('eGFR')}) | BBJ Kanai 2018, RINT per SD | {s('eGFR.eas')} | **No** (verdict unchanged; see conversion below) |")
w("| T2D (as exposure) | Xue 2018, log-OR | n/a (binary) | AGEN Spracklen 2020, log-OR | n/a | **Yes** (both log-OR) |")
w("| CAD / HF / Stroke / CKD (outcomes) | observed-scale log-OR | n/a | observed-scale log-OR | n/a | **Yes** (both log-OR; outcome definitions differ, see S1) |")
w("")
w("## What changes")
w("")
w("1. **European eGFR is ln(eGFR), not per SD.** Stanzick 2021 states that winsorised eGFRcrea (15-200 mL/min/1.73 m2) was natural-log transformed; the residual SD of the phenotype measured here is "
  f"{SIG:.3f}, five times smaller than a per-SD trait would give. An allele effect of 0.001 is a 0.1% change in eGFR.")
w("2. **Where the shipped files say \"per-SD\" for the European eGFR side, read \"ln(eGFR)\":** `edges_standardised.csv` rows 11, 21, 31, 41, 51, 62, 72, 82, 92 (X -> eGFR; the `out_units` cell says per-SD) and rows 93-102 (eGFR -> X; `exp_units_eur` says per-SD (log)); "
  "`scale_dictionary.md` line 13 (\"log(eGFR) per-SD\"); `14_standardise.py` (`EXP_UNITS`, `out_units`).")
w("   - X -> eGFR (European outcome): the estimate is the change in ln(eGFR) per unit of X; x 100 is approximately the percentage change in eGFR.")
w("   - eGFR -> X (European exposure): the estimate is per 1 unit of ln(eGFR), a 2.7-fold change in eGFR, not per SD; one phenotype SD is about "
  f"{SIG:.2f} ln units.")
w("3. **The East Asian side is rank-inverse-normal per SD** (measured SD "
  f"{s('eGFR.eas')}), unchanged.")
w("4. The comparability verdict for eGFR (sign only) is left as it was. It is, however, no longer a unit mismatch that cannot be converted: "
  f"multiplying a European per-ln-unit exposure effect by {SIG:.3f} (or dividing a European outcome effect by {SIG:.3f}) gives an approximate per-SD value. "
  "The two sides still differ in transformation (ln versus rank-inverse-normal) and in sample (Stanzick includes UK Biobank), so this is an approximation; "
  "whether to print converted eGFR magnitudes is the author's decision.")
w("")
w("## Conversion table (descriptive, post hoc; arithmetic on shipped estimates)")
w("")
w("European outcome eGFR (X -> eGFR): European b is the change in ln(eGFR) per SD of X; divided by sigma it is per SD of the phenotype.")
w("")
w("| edge | EUR b (ln eGFR per SD of X) | EUR b / sigma (phenotype SD) | EAS b (RINT SD) | EUR P | EAS P |")
w("|---|---|---|---|---|---|")
for r in x2e:
    b = float(r["EUR_b_perSD"]); a = float(r["EAS_b_perSD"])
    w(f"| {r['edge']} | {b:+.4f} | {b/SIG:+.3f} | {a:+.3f} | {r['EUR_p']} | {r['EAS_p']} |")
w("")
w("European exposure eGFR (eGFR -> X): European b is per ln unit; multiplied by sigma it is per phenotype SD.")
w("")
w("| edge | EUR b (per ln unit) | EUR b x sigma (per phenotype SD) | EAS b (per RINT SD) | EUR P | EAS P |")
w("|---|---|---|---|---|---|")
for r in e2x:
    b = float(r["EUR_b"]); a = float(r["EAS_b"])
    w(f"| {r['edge']} | {b:+.4f} | {b*SIG:+.4f} | {a:+.4f} | {r['EUR_p']} | {r['EAS_p']} |")
w("")
w("Binary outcomes (CAD, HF, Stroke, T2D) are log-OR on both sides; for those rows the per-SD conversion applies to the eGFR exposure only.")
w("")
w(f"Provenance: sigma = {SIG:.4f} from `scripts/84_egfr_scale_v48.py` (log `results/v48/logs/84_egfr_scale_v48.log`); first-run estimator discarded, see `egfr_scale_SPEC.txt` Amendment 1. Trait definition from the Stanzick 2021 Methods (PMID 34272381, doi 10.1038/s41467-021-24491-0), read on PMC8285412.")
io.open(os.path.join(V48, "scale_dictionary_v48.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("wrote scale_dictionary_v48.md;", len(x2e), "X->eGFR and", len(e2x), "eGFR->X rows; sigma", round(SIG, 4))
