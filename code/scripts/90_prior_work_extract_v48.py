# -*- coding: utf-8 -*-
"""Step 90 (v4.8, A2 task E-data items 4-6; was numbered 86 until 2026-10-21 (v4.8 A2f), when 86 was found to be also used by 86_eas_hf_table.py): documentary extraction. POST HOC documentation; specification in
results/v48/prior_work_extract_SPEC.txt (written first). Run with PYTHONUTF8=1; reads downloaded files from
v4.8_planning/scratch/a2_edata and lit_C6 only as data.

Writes results/v48/renal_priors_extracted.csv, source_attribution_v48.json and source_attribution_v48.txt.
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

import csv, io, os, re, json, math, gzip, hashlib, statistics, zipfile
import openpyxl
from scipy import stats

ROOT = CKM_ROOT
BASE = os.path.join(ROOT, "paper 4/independent_build")
V48 = os.path.join(BASE, "results", "v48")
PL = os.path.join(ROOT, "paper 4/v4.8_planning/scratch")
ZHENG = os.path.join(PL, "lit_C6/supp_zheng/File008.xlsx")
SAKAUE = os.path.join(PL, "a2_edata/sakaue2021_MOESM3.xlsx")
SPR_S2 = os.path.join(PL, "g0_docs/spr_S2.tsv")
PHEWEB_CAD = os.path.join(PL, "a2_edata/pheweb_CAD.html")
PHEWEB_DL = os.path.join(PL, "a2_edata/pheweb_downloads.html")
TPMI_PHEWEB = os.path.join(PL, "a2_edata/tpmi_585.3.html")
CLARKE_S1 = os.path.join(PL, "a2_edata/clarke/x/hyp-80-566-s001.pdf.txt")
BBJ_CAD = os.path.join(ROOT, "paper 3.eas/analysis/data/eas_outcomes/BBJ_CAD.txt.gz")
TPMI_585 = os.path.join(BASE, "data/uploads/tpmi/585.3.saige.txt.gz")
KOGES_INS = os.path.join(BASE, "data/instruments/KoGES_BMI.eas.clumped.tsv")

L = []


def out(t=""):
    L.append(t)
    print(t, flush=True)

# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
import lib_spec
lib_spec.start(__file__, ["results/v48/prior_work_extract_SPEC.txt"], outputs=["results/v48/renal_priors_extracted.csv", "results/v48/source_attribution_v48.json", "results/v48/source_attribution_v48.txt"], log=out)


def die(m):
    raise SystemExit("FATAL: " + m)


def ok(name, cond):
    out(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    if not cond:
        die("check failed: " + name)


def text_of(path):
    s = io.open(path, encoding="utf-8", errors="replace").read()
    i = s.find("<body")
    t = re.sub(r"<script.*?</script>", "", s[i if i >= 0 else 0:], flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t)


summary = {}

# ============================================================================== ITEM 4a  BBJ CAD
out("=== ITEM 4a: Biobank Japan coronary artery disease file ===")
md5 = hashlib.md5(open(BBJ_CAD, "rb").read(), usedforsecurity=False).hexdigest() if os.path.getsize(BBJ_CAD) < 3e8 else None
if md5 is None:  # 1.5 GB: stream in blocks
    h = hashlib.md5(usedforsecurity=False)
    with open(BBJ_CAD, "rb") as f:
        for blk in iter(lambda: f.read(1 << 24), b""):
            h.update(blk)
    md5 = h.hexdigest()
with gzip.open(BBJ_CAD, "rt", encoding="utf-8") as f:
    hdr = f.readline().rstrip("\n").split("\t")
    ns = set()
    for _ in range(2000):
        ns.add(f.readline().rstrip("\n").split("\t")[hdr.index("N")])
file_N = int(float(next(iter(ns)))) if len(ns) == 1 else None
out(f"local file: md5 {md5}; per-SNP N (first 2,000 rows) {sorted(ns)}; columns include AF.Cases/AF.Controls (SAIGE)")
t_cad = text_of(PHEWEB_CAD)
m = re.search(r"CAD: Coronary artery disease (\d+) cases, (\d+) controls Category: ([^ ]+ [^ ]+) Citation: (.*?) Download", t_cad)
if not m:
    die("could not parse PheWeb.JP CAD page")
pw_cases, pw_ctrl = int(m.group(1)), int(m.group(2))
pw_cite = m.group(4)
raw_dl = io.open(PHEWEB_DL, encoding="utf-8", errors="replace").read()
md = re.search(r"Coronary artery disease</td>\s*<td>BBJ</td>\s*<td>([\d,]+)</td>\s*<td>([\d,]+)</td>\s*<td>([\d,]+)</td>\s*<td>\s*<a\s+href=\"([^\"]+)\"", raw_dl)
if not md:
    die("could not parse the PheWeb.JP Downloads row")
dl_N, dl_cases, dl_ctrl = (int(md.group(i).replace(",", "")) for i in (1, 2, 3))
dl_file = md.group(4)
out(f"PheWeb.JP phenotype page: CAD {pw_cases:,} cases / {pw_ctrl:,} controls; citation field: {pw_cite}")
out(f"PheWeb.JP Downloads table: BBJ N {dl_N:,}, cases {dl_cases:,}, controls {dl_ctrl:,}; NBDC file {dl_file}")
ok("local per-SNP N equals PheWeb.JP cases + controls", file_N == pw_cases + pw_ctrl == dl_N)
ok("md5 equals the md5 recorded by G0 (93fec56d62ab2e371e0fade6a71b4fff)", md5 == "93fec56d62ab2e371e0fade6a71b4fff")

wbS = openpyxl.load_workbook(SAKAUE, read_only=True, data_only=True)
s2 = list(wbS["S. Table 2"].iter_rows(values_only=True))
tr = {r[0]: (r[1], r[2]) for r in s2[6:] if r[0] and isinstance(r[1], (int, float))}
cad_like = [k for k in tr if re.search(r"(?i)coronary|^cad$|ischemic_heart", k)]
cardiac = {k: tr[k] for k in ("Angina", "UAP", "SAP", "MI", "CHF", "IS") if k in tr}
ckd_row = tr.get("Chronic_Renal_Failure")
t1 = [r for r in wbS["S. Table 1"].iter_rows(values_only=True)]
ckd_def = [r for r in t1 if r[1] == "Chronic_Renal_Failure"]
out(f"Sakaue 2021 Supplementary Table 2: {len(tr)} disease/biomarker traits with case counts; CAD-like trait names: {cad_like or 'NONE'}")
out(f"  cardiac rows: {cardiac}")
out(f"  Chronic_Renal_Failure: {ckd_row} (definition row {ckd_def[0] if ckd_def else None})")
ok("the atlas has no CAD trait", not cad_like)
ok("no atlas trait has 32,512 cases", all(v[0] != 32512 for v in tr.values()))
ok("atlas CKD row equals S1's 2,117 / 174,345", ckd_row == (2117, 174345))
summary["bbj_cad"] = dict(md5=md5, file_N=file_N, pheweb_cases=pw_cases, pheweb_controls=pw_ctrl, nbdc_file=dl_file,
                          pheweb_citation_field=pw_cite, in_sakaue_atlas=False, sakaue_cardiac=cardiac,
                          sakaue_ckd=ckd_row)

# ============================================================================== ITEM 4b  TPMI 585.3
out("")
out("=== ITEM 4b: TPMI PheCode 585.3 ===")
with gzip.open(TPMI_585, "rt", encoding="utf-8") as f:
    h = f.readline().rstrip("\n").split("\t")
    r1 = f.readline().rstrip("\n").split("\t")
nc, nn = int(float(r1[h.index("N_case")])), int(float(r1[h.index("N_ctrl")]))
t_t = text_of(TPMI_PHEWEB)
mt = re.search(r"585\.3: ([^0-9]+?) (\d+) cases, (\d+) controls", t_t)
out(f"SAIGE header: N_case {nc:,}, N_ctrl {nn:,}; PheWeb page: '{mt.group(1)}' {int(mt.group(2)):,} cases / {int(mt.group(3)):,} controls")
ok("SAIGE header equals the PheWeb page", (nc, nn) == (int(mt.group(2)), int(mt.group(3))))
summary["tpmi_585_3"] = dict(label=mt.group(1).strip(), cases=nc, controls=nn, total=nc + nn)

# ============================================================================== ITEM 4c  AGEN Taiwanese cohorts
out("")
out("=== ITEM 4c: Taiwanese cohorts inside the AGEN T2D meta-analysis (Spracklen 2020 Supplementary Table 2) ===")
rows = [ln.rstrip("\n").split("\t") for ln in io.open(SPR_S2, encoding="utf-8")]
studies, cur = [], None
for r in rows:
    r += [""] * (12 - len(r))
    if r[3] == "Case" and r[0]:
        cur = dict(name=r[0], country=r[2], neff=r[4], cases=r[5])
        studies.append(cur)
    elif r[3] == "Control" and cur is not None and "controls" not in cur:
        cur["controls"] = r[5]
num = lambda s: int(str(s).replace(",", "")) if str(s).replace(",", "").strip().isdigit() else None
for s in studies:
    s["cases_n"], s["controls_n"], s["neff_n"] = num(s["cases"]), num(s.get("controls", "")), num(s["neff"])
use = [s for s in studies if "Nat Comms 2016" not in s["name"] and s["cases_n"] is not None and s["controls_n"] is not None]
tot_c = sum(s["cases_n"] for s in use); tot_n = sum(s["controls_n"] for s in use); tot_e = sum(s["neff_n"] for s in use)
out(f"parsed {len(studies)} case/control sets; {len(use)} after removing the two BBJ 2016 sets (as the workbook total does)")
out(f"totals: cases {tot_c:,}, controls {tot_n:,}, participants {tot_c+tot_n:,}, Neff {tot_e:,}")
ok("known answer: 77,418 cases / 356,122 controls / 433,540 participants", (tot_c, tot_n, tot_c + tot_n) == (77418, 356122, 433540))
ok("known answer: Neff 211,793 (within 1: workbook rounding)", abs(tot_e - 211793) <= 1)
tw = [s for s in use if s["country"] == "Taiwan"]
out("Taiwanese sets: " + "; ".join(f"{s['name']}: {s['cases_n']:,} cases / {s['controls_n']:,} controls / Neff {s['neff_n']:,}" for s in tw))
tw_c = sum(s["cases_n"] for s in tw); tw_n = sum(s["controls_n"] for s in tw); tw_e = sum(s["neff_n"] for s in tw)
sh = dict(cases=tw_c / tot_c, participants=(tw_c + tw_n) / (tot_c + tot_n), neff=tw_e / tot_e)
out(f"Taiwan total: {tw_c:,} cases, {tw_n:,} controls ({tw_c+tw_n:,} participants), Neff {tw_e:,}")
out(f"shares of AGEN: cases {100*sh['cases']:.2f}%, participants {100*sh['participants']:.2f}%, Neff {100*sh['neff']:.2f}%")
FAMILIES = {re.sub(r"\s*\(\d+\)", "", s["name"]).strip() for s in use}
out(f"distinct study families (names without the (n) suffix, BBJ 2016 removed): {len(FAMILIES)}")
S1_SPR = os.path.join(PL, "g0_docs/spr_S1.tsv")
s1rows = [ln.split(chr(9)) for ln in io.open(S1_SPR, encoding="utf-8")][2:]
s1_acr = [r[0].strip() for r in s1rows if len(r) > 3 and r[0].strip() and re.fullmatch(r"[A-Za-z0-9 /()\-]+", r[0].strip()) and r[3].strip().isdigit()]
s1_no2016 = [a for a in s1_acr if "Comm" not in a]
out(f"Spracklen Supplementary Table 1 study rows with a genotyped count: {len(s1_acr)}; without the BBJ Nat Commun 2016 set: {len(s1_no2016)}")
ok("Table S1 gives 24 study rows, 23 without the BBJ 2016 set (the analysed BMI-unadjusted meta-analysis)", (len(s1_acr), len(s1_no2016)) == (24, 23))
ok("Taiwan cases equal 1,951", tw_c == 1951)
summary["agen_taiwan"] = dict(sets=[(s['name'], s['cases_n'], s['controls_n'], s['neff_n']) for s in tw], cases=tw_c,
                              controls=tw_n, participants=tw_c + tw_n, neff=tw_e, totals=dict(cases=tot_c, controls=tot_n, neff=tot_e),
                              share_cases=sh["cases"], share_participants=sh["participants"], share_neff=sh["neff"],
                              study_families=len(FAMILIES), s1_study_rows=len(s1_acr), s1_rows_without_bbj2016=len(s1_no2016))

# ============================================================================== ITEM 5  Zheng 2021
out("")
out("=== ITEM 5: Zheng 2021 supplement -> renal_priors_extracted.csv ===")
wb = openpyxl.load_workbook(ZHENG, read_only=True, data_only=True)
# S4 outcome table
s4 = list(wb["TableS4.Outcome-info"].iter_rows(values_only=True))
s4h = s4[1]
OUTMAP = {}
CONS = {"UKBB": "UKBB", "HUNT": "HUNT study", "CKDGen": "CKDGen", "CKB": "China Kadoorie Biobank",
        "J-Kidney-Biobank/ToMMo": "J-Kidney-Biobank/ToMMo", "BBJ": "BioBank Japan"}
for r in s4[2:]:
    if not r[0] or r[0].startswith("Diabetic"):
        continue
    trait = "CKD" if r[0].startswith("Chronic") else "eGFR"
    for k, v in CONS.items():
        if r[6] == v:
            OUTMAP[(trait, k)] = dict(definition=r[1], population=r[2], cases=r[3], controls=r[4], n=r[5], consortium=r[6], pmid=r[7])
ok("S4 outcome map covers 10 outcome datasets", len(OUTMAP) == 10)
# S1 instrument sources
s1 = list(wb["TableS1.Reported-risk-factors"].iter_rows(values_only=True))
INS = {}
for r in s1[3:]:
    if r[1]:
        INS[r[1]] = dict(eur=dict(pmid=r[3], n=r[4], unit=r[5], nsnp=r[6], consortium=r[8]),
                         eas=dict(pmid=r[9], n=r[10], unit=r[11], nsnp=r[12], consortium=r[14]))
EXPO = {"Systolic blood pressure": "SBP", "Diastolic blood pressure": "DBP", "Pulse pressure": "PP",
        "Hypertension": "Hypertension", "Body mass index": "BMI", "Type 2 diabetes": "T2D"}
S1NAME = {"Hypertension": "Hypertension", "Type 2 diabetes": "Type 2 diabetes mellitus"}


def unit_of(expo, anc):
    s1n = S1NAME.get(expo, expo)
    u = INS[s1n]["eas" if anc == "East Asian" else "eur"]["unit"]
    if u == "SD":
        return "per 1 SD of the exposure (Table S1 Unit = SD)"
    return ("binary exposure: Table S1 Unit blank; Figure 2 legend says OR per doubling of the odds; "
            "supplement does not state whether b is per log-odds or per doubling")


def instr_of(expo, anc, sheet):
    if sheet == "S16A":
        return ("China Kadoorie Biobank blood-pressure GWAS (100,641 participants; hypertension 40,318 cases / 60,323 controls), "
                "as described in the Zheng 2021 Results; not in Table S1")
    if sheet == "S16B":
        return "European instruments (Table S1 European GWAS) replicated in East Asian data at P<0.001 or P<0.01 (inclusion model column)"
    s1n = S1NAME.get(expo, expo)
    d = INS[s1n]["eas" if anc == "East Asian" else "eur"]
    return f"{d['consortium']} (PMID/link {str(d['pmid'])[:40]}; N {d['n']}; {d['nsnp']} SNPs in Table S1)"


SHEETS = [("S7", "TableS7.MR-UKBB", "European", 3), ("S8", "TableS8.MR-CKDGen", "European", 3),
          ("S9", "TableS9.MR-HUNT", "European", 3), ("S10", "TableS10.MR-BBJ", "East Asian", 3),
          ("S11", "TableS11.MR-JKB-ToMMo", "East Asian", 3), ("S12", "TableS12.MR-CKB", "East Asian", 3),
          ("S16", "TableS16.BP-HDL-sensitivity-MR", "East Asian", 4)]
OUTLAB = {"CKD-UKBB": ("CKD", "UKBB"), "eGFR-UKBB": ("eGFR", "UKBB"), "CKD-HUNT": ("CKD", "HUNT"), "eGFR-HUNT": ("eGFR", "HUNT"),
          "CKD-CKDGen": ("CKD", "CKDGen"), "eGFR-CKDGen": ("eGFR", "CKDGen"), "CKD-BBJ": ("CKD", "BBJ"),
          "eGFR-BBJ": ("eGFR", "BBJ"), "CKD-J-Kidney-Biobank/ToMMo": ("CKD", "J-Kidney-Biobank/ToMMo"),
          "CKD-CKB": ("CKD", "CKB")}
OUTLAB_LC = {k.lower(): v for k, v in OUTLAB.items()}
fnum = lambda x: float(x) if isinstance(x, (int, float)) else None
recs = []
n_rows_seen = 0
for tag, sname, anc, off in SHEETS:
    rws = list(wb[sname].iter_rows(values_only=True))
    sec = None
    for i, r in enumerate(rws, 1):
        if r[0] and str(r[0]).startswith("Table S"):
            sec = str(r[0]).split(".")[0].strip()      # e.g. 'Table S10A'
            continue
        if r[0] in ("Exposure", None) or r[1] is None:
            continue
        name = str(r[0]).strip()
        base = name.replace("-CKB", "")
        if base not in EXPO:
            continue
        if sname.startswith("TableS16") and sec in ("Table S16C",):
            continue
        n_rows_seen += 1
        olab = OUTLAB_LC.get(str(r[1]).strip().lower())
        if olab is None:
            die(f"unmapped outcome {r[1]!r} at {sname} row {i}")
        oi = OUTMAP[olab]
        sheet_tag = ("S16A" if sec == "Table S16A" else "S16B") if tag == "S16" else tag
        model = r[3] if tag == "S16" else ""
        b, se, p, nsnp = fnum(r[off + 1]), fnum(r[off + 2]), fnum(r[off + 3]), r[off]
        gi = lambda k: r[k] if k < len(r) else None
        o_, l_, u_ = fnum(gi(off + 10)), fnum(gi(off + 11)), fnum(gi(off + 12))
        recs.append(dict(
            study="Zheng 2021 (Int J Epidemiol 50:1995; doi 10.1093/ije/dyab203)", ancestry=anc,
            table=f"{sec if sec else sname} row {i}" if tag != "S16" else f"{sec} row {i}",
            exposure=EXPO[base], exposure_unit=unit_of(base, anc if tag != "S16" else "East Asian") if sheet_tag not in ("S16A",) else
            ("per 1 SD (CKB-derived instruments; unit not restated for S16)" if base != "Hypertension" else
             "binary exposure; unit not stated for S16"),
            instrument_source=instr_of(base, anc, sheet_tag), instrument_inclusion=model or "",
            outcome="eGFR" if olab[0] == "eGFR" else "CKD", outcome_cohort=oi["consortium"],
            outcome_definition=oi["definition"] if olab[0] == "CKD" else "eGFR (continuous; outcome unit not stated in the supplement)",
            cases=oi["cases"] if olab[0] == "CKD" else "", controls_or_n=oi["controls"] if olab[0] == "CKD" else oi["n"],
            method=r[2], n_snp=nsnp, beta=b, se=se, p=p, OR=o_, OR_lo=l_, OR_hi=u_,
            estimate_type="MR (as printed)", derived="no"))
out(f"Zheng rows extracted: {len(recs)} (from {n_rows_seen} matching sheet rows)")
if not recs:
    die("empty Zheng extraction")
# known answers
ka = [r for r in recs if r["table"] == "Table S10A row 30"]
ok("known answer: S10A row 30 is Systolic BP -> CKD-BBJ IVW b 0.2442 / SE 0.1121 / P 0.0294 / OR 1.277",
   len(ka) == 1 and ka[0]["exposure"] == "SBP" and ka[0]["method"] == "Inverse variance weighted"
   and abs(ka[0]["beta"] - 0.2442) < 5e-5 and abs(ka[0]["se"] - 0.1121) < 5e-5 and abs(ka[0]["p"] - 0.0294) < 5e-5
   and abs(ka[0]["OR"] - 1.277) < 5e-4)
bad = 0
nivw = 0
ln2 = math.log(2)
scale_hits = {"exp(b)": 0, "exp(b*ln2)": 0}
for r in recs:
    r["or_scale"] = ""
    if r["method"] == "Inverse variance weighted" and r["OR"] is not None and r["beta"] is not None:
        nivw += 1
        matched = None
        for lab, k in (("exp(b)", 1.0), ("exp(b*ln2)", ln2)):
            ci = (math.exp(k * (r["beta"] - 1.96 * r["se"])), math.exp(k * (r["beta"] + 1.96 * r["se"])))
            if abs(r["OR"] - math.exp(k * r["beta"])) <= 0.01 * r["OR"] and abs(ci[0] - r["OR_lo"]) <= 0.01 * r["OR_lo"]                     and abs(ci[1] - r["OR_hi"]) <= 0.01 * r["OR_hi"]:
                matched = lab
                break
        if matched is None:
            bad += 1
            out(f"   inconsistent printed OR: {r['table']} {r['exposure']}->{r['outcome']}/{r['outcome_cohort']} b {r['beta']:.4f} se {r['se']:.4f} OR {r['OR']:.4f}")
        else:
            r["or_scale"] = matched
            scale_hits[matched] += 1
ln2_rows = [r for r in recs if r["or_scale"] == "exp(b*ln2)"]
out(f"printed-OR scale: {scale_hits}; rows printed as exp(b*ln2) (OR per doubling of the odds while b is per unit): "
    + "; ".join(sorted({f"{r['table'].split(' row')[0]} {r['exposure']}" for r in ln2_rows})))
ok(f"every IVW row with an OR satisfies OR = exp(b) or exp(b ln2), with the interval to match, within 1% ({nivw} rows, {bad} failures)", bad == 0)
summary["zheng_or_scale"] = dict(counts=scale_hits, ln2_rows=sorted({f"{r['table'].split(' row')[0]} {r['exposure']} -> {r['outcome_cohort']}" for r in ln2_rows}))
ok("no row has a missing beta, SE or P", all(r["beta"] is not None and r["se"] is not None and r["p"] is not None for r in recs
                                             if r["method"] != "Wald ratio" or r["se"] is not None))

# ============================================================================== Clarke 2023
out("")
out("=== Clarke 2023 (China Kadoorie Biobank; Hypertension 80:566; doi 10.1161/HYPERTENSIONAHA.122.20120; PMID 36601918) ===")
SD_CLARKE = 21.3   # Table S5, genetic population representative subset (mean 133.9, SD 21.3 mmHg)
ct = io.open(CLARKE_S1, encoding="utf-8").read()
ok("Table S5 states SBP SD 21.3 in the genetic subset", "133.9 (21.3)" in ct.replace("\n", " "))
# Figure 5 values (non-vascular outcomes), read from the published figure image hyp-80-566-g005.jpg by eye on 2026-10-21;
# the same numbers could not be taken from a table: Table S9 gives strata only.
CLARKE = [
    ("genetic: all", 1598, 1.11, 0.96, 1.28, "genetic (Prentice-Cox / Wald-type), HR per 10 mmHg higher GRS-SBP"),
    ("genetic: no prior incident CVD", 806, 1.05, 0.87, 1.27, "genetic (Prentice-Cox / Wald-type), HR per 10 mmHg higher GRS-SBP"),
    ("observational: all", 6146, 1.28, 1.25, 1.31, "observational Cox, HR per 10 mmHg higher usual SBP"),
    ("observational: no prior incident CVD", 3730, 1.23, 1.19, 1.26, "observational Cox, HR per 10 mmHg higher usual SBP"),
]
for lab, ev, hr, lo, hi, typ in CLARKE:
    b = math.log(hr); se = (math.log(hi) - math.log(lo)) / (2 * 1.959964)
    p = 2 * stats.norm.sf(abs(b / se))
    gen = lab.startswith("genetic")
    rec = dict(study="Clarke 2023 (Hypertension 80:566; doi 10.1161/HYPERTENSIONAHA.122.20120; PMID 36601918)",
               ancestry="East Asian", table="Figure 5 (non-vascular outcomes), read from the figure image; Table S9 has strata only",
               exposure="SBP (GRS-SBP, 460 Evangelou 2018 variants)" if gen else "SBP (measured, usual)",
               exposure_unit="per 10 mmHg (log HR); " + ("per-SD columns below use SD 21.3 mmHg (Table S5)" if gen else "usual SBP"),
               instrument_source="460 European-ancestry SBP variants (Evangelou 2018 ICBP), weights from the European meta-analysis; 86,060 genotyped participants" if gen else "n/a (observational)",
               instrument_inclusion="", outcome="CKD", outcome_cohort="China Kadoorie Biobank",
               outcome_definition="Chronic kidney disease: ICD-10 E10.2, E11.2, E12.2, E13.2, E14.2, I12.0, I12.9, I13.0-I13.2, I13.9, M10.3, M32.1, N02-N05, N08.3, N11-N13, N15, N18-19, N25-N26, N27.1, N27.9, O10.2, O10.3, R94.4, T86.1, Z94.0 (Table S2); first event",
               cases=ev, controls_or_n="case-cohort (genetic: 86,060 genotyped; observational: 412,141 without prior CVD)",
               method=typ, n_snp=460 if gen else "", beta=b, se=se, p=p, OR=hr, OR_lo=lo, OR_hi=hi,
               estimate_type="hazard ratio (log HR per 10 mmHg), derived b/SE from the printed HR and interval", derived="b, SE, P derived from the printed HR and 95% CI")
    recs.append(rec)
    if gen:
        sdk = SD_CLARKE / 10.0
        r2 = dict(rec)
        r2.update(table=rec["table"] + "; per-SD conversion", exposure_unit="per 1 SD (21.3 mmHg) = per-10-mmHg log HR x 2.13; DERIVED, post hoc",
                  beta=b * sdk, se=se * sdk, p=p, OR=math.exp(b * sdk), OR_lo=math.exp((b - 1.959964 * se) * sdk),
                  OR_hi=math.exp((b + 1.959964 * se) * sdk), method=typ + " -> per SD",
                  derived="per-SD conversion of the printed HR (post hoc; linear in log HR); P unchanged")
        recs.append(r2)
# Table S9 kidney strata: events must sum to the figure's 1,598 or the discrepancy is reported
i0 = ct.find("Table S9: Distribution of non-vascular", 4000)
kd = ct.find("Kidney disease", i0)
cp = ct.find("COPD", kd)
toks = [t.strip() for t in ct[kd:cp].split("\n") if t.strip()]
gen_events = []
j = 0
while j < len(toks):
    if re.fullmatch(r"(<110|\d{3}-\d{3}|180\+)", toks[j]):
        blk = toks[j:j + 9]
        if len(blk) == 9 and re.fullmatch(r"[\d,]+", blk[5]):
            gen_events.append(int(blk[5].replace(",", "")))
        j += 9
    else:
        j += 1
out(f"Table S9 kidney-disease strata parsed: {len(gen_events)} strata, genetic events {gen_events}, sum {sum(gen_events):,}")
summary["clarke_s9_genetic_event_sum"] = sum(gen_events)
summary["clarke_figure5_genetic_events"] = 1598
if sum(gen_events) != 1598:
    out(f"  NOTE: the strata sum ({sum(gen_events):,}) differs from the 1,598 genetic events printed in Figure 5; unresolved, reported as is")

# S13B SBP evidence grading (Zheng's own validation table)
s13 = list(wb["TableS13.Validation-MR-evidence"].iter_rows(values_only=True))
s13b = [r for r in s13 if r[1] == "Systolic blood pressure"]
summary["zheng_s13_sbp_rows"] = [tuple(str(x) for x in r[:14]) for r in s13b]
out("Zheng Table S13 SBP rows (overall evaluation, MR strength, directionality, BBJ / JKB-ToMMo / CKB direction): ")
for r in s13b:
    out("   " + " | ".join(str(x).replace("\n", " ") for x in r[:14] if x is not None))

fields = ["study", "ancestry", "table", "outcome_cohort", "exposure", "exposure_unit", "instrument_source", "instrument_inclusion",
          "outcome", "outcome_definition", "cases", "controls_or_n", "method", "n_snp", "beta", "se", "p", "OR", "OR_lo", "OR_hi",
          "estimate_type", "derived", "or_scale"]
with io.open(os.path.join(V48, "renal_priors_extracted.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in recs:
        w.writerow(r)
out(f"wrote renal_priors_extracted.csv: {len(recs)} rows")
# a compact view of the IVW BP rows in East Asian CKD outcomes
out("")
out("East Asian IVW estimates, main instrument set (Zheng S10-S12) and the zero-overlap TPMI estimate for comparison:")
for r in recs:
    if r["study"].startswith("Zheng") and r["ancestry"] == "East Asian" and r["method"] == "Inverse variance weighted" \
            and r["table"].startswith(("Table S10", "Table S11", "Table S12")) and r["exposure"] in ("SBP", "DBP", "PP", "Hypertension"):
        out(f"   {r['exposure']:12s} -> {r['outcome']:4s} {r['outcome_cohort']:24s} cases {str(r['cases']):>6s} nSNP {str(r['n_snp']):>3s} "
            f"b {r['beta']:+.4f} SE {r['se']:.4f} P {r['p']:.3g}  OR {r['OR'] if r['OR'] else float('nan'):.3f}  [{r['table']}]")

# ---- amendment 1: descriptive z-tests of this build's SBP->CKD estimates against the extracted East Asian priors
out("")
out("SBP -> CKD: this build vs extracted East Asian priors (per SD; descriptive z-tests, post hoc, no multiplicity correction):")
rc = {r["source"]: r for r in csv.DictReader(io.open(os.path.join(BASE, "results", "renal_contrast.csv"), encoding="utf-8")) if r["exposure"] == "SBP"}
ours = {k: (float(rc[k]["b_perSD"]), float(rc[k]["se_perSD"])) for k in ("EAS_ZERO", "EAS_TPMI", "EAS_BBJ")}
priors = {}
for r in recs:
    if r["study"].startswith("Zheng") and r["method"] == "Inverse variance weighted" and r["exposure"] == "SBP" and r["outcome"] == "CKD"             and r["table"].startswith(("Table S10A", "Table S11", "Table S12")):
        priors["Zheng " + r["outcome_cohort"]] = (r["beta"], r["se"])
cl = [r for r in recs if r["study"].startswith("Clarke") and "per-SD conversion" in r["table"] and r["cases"] == 1598]
priors["Clarke CKB (per-SD conversion)"] = (cl[0]["beta"], cl[0]["se"])
zs = [priors[k] for k in priors if k.startswith("Zheng")]
w = [1 / s_ ** 2 for _, s_ in zs]
pool = (sum(wi * b_ for wi, (b_, _) in zip(w, zs)) / sum(w), math.sqrt(1 / sum(w)))
priors["Zheng three-cohort fixed-effect pool"] = pool
het = []
for ok_, (bo, so) in ours.items():
    for pk, (bp, sp) in priors.items():
        z_ = (bo - bp) / math.hypot(so, sp)
        het.append(dict(ours=ok_, prior=pk, b_ours=bo, se_ours=so, b_prior=bp, se_prior=sp, z=z_, p=2 * stats.norm.sf(abs(z_))))
        out(f"   {ok_:9s} {bo:+.3f} ({so:.3f}) vs {pk:38s} {bp:+.3f} ({sp:.3f})  z {z_:+.2f}  P {2*stats.norm.sf(abs(z_)):.3f}")
summary["sbp_ckd_heterogeneity"] = het
with io.open(os.path.join(V48, "renal_priors_vs_build_sbp_ckd.csv"), "w", encoding="utf-8", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(het[0].keys())); wr.writeheader(); wr.writerows(het)

# European T2D->CKD comparison (plan: explain +0.02 vs +0.11)
out("")
out("European T2D -> CKD in Zheng (IVW; unit as printed) against this build's CKDGen estimate (+0.0184, SE 0.0176, network_ckd.csv):")
for r in recs:
    if r["study"].startswith("Zheng") and r["ancestry"] == "European" and r["exposure"] == "T2D" and r["outcome"] == "CKD" \
            and r["method"] == "Inverse variance weighted":
        out(f"   {r['outcome_cohort']:8s} cases {str(r['cases']):>7s}  b {r['beta']:+.4f} (SE {r['se']:.4f}) P {r['p']:.3g}   [{r['table']}]")

# ============================================================================== ITEM 6 KoGES BMI
out("")
out("=== ITEM 6: KoGES BMI GWAS (source pages + one corroboration) ===")
sig = []
with io.open(KOGES_INS, encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        try:
            eaf, se, N = float(r["eaf"]), float(r["se"]), float(r["N"])
        except ValueError:
            continue
        if 0.01 <= eaf <= 0.99:
            sig.append(se * math.sqrt(2 * eaf * (1 - eaf) * N))
if not sig:
    die("no usable KoGES BMI instruments")
q = statistics.quantiles(sig, n=4)
out(f"KoGES BMI instruments (N = 72,298 as assigned by 28_koges_extract.py): {len(sig)} variants; residual SD median {statistics.median(sig):.3f} (IQR {q[0]:.3f}-{q[2]:.3f})")
ok("residual SD is near 1 (rank-based inverse-normal scale)", 0.85 <= statistics.median(sig) <= 1.2)
summary["koges_bmi"] = dict(n_variants=len(sig), sigma_median=statistics.median(sig), pheweb_samples=72282, total=72298,
                            covariates="top 10 principal components, age, sex, assessment details (cohort and year of examination) [SAIGE step 1; PheWeb About and Nam 2022 Methods]",
                            transform="rank-based inverse-normal transformation of quantitative traits [Nam 2022 Methods]",
                            no_medication_info="the paper states KoGES has no medication information", citation="Nam K, Kim J, Lee S. Cell Genomics 2022;2(10):100189; doi 10.1016/j.xgen.2022.100189; PMID 36777999")
io.open(os.path.join(V48, "source_attribution_v48.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
json.dump(summary, io.open(os.path.join(V48, "source_attribution_v48.json"), "w", encoding="utf-8"), indent=2, default=str)
print("\nALL CHECKS PASS")
