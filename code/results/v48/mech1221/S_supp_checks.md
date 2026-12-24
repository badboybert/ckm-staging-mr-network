# S: pre-specified Supplement checks for the pathway models (mech1221, step S)

Design notes and their audit: working notes (not deposited). Script: `IB/scripts/94a_supp_checks.R`. Results are NOT usable until an independent check
re-checks them (prespec order rule). No share, label, gate, figure or Q-min value is read from or written to; a WM or
MR-PRESSO difference is a sensitivity and never changes a pathway label.

## Design entries (written 2026-12-22 BEFORE any estimate was computed)
D1 Rows. Forward arms use the final pathway matrix rows, no re-clump: EAS `data/mvmr_eas_mech1221/model_m_BMI_CAD_T2D_eGFR_AF.tsv`
   (TPMI PheCode 428 outcome in `by`/`sy`); EUR `data/mvmr_eur_mech1221/fit_primary.tsv` (Evangelou SBP) and `fit_neale.tsv`
   (Neale 4080 SBP; HERMES 2025 GCST90728695 outcome in `by`/`sy`). BMI -> m: rows own_BMI == 1, x = bx_BMI/sx_BMI,
   y = bx_m/sx_m. m -> HF: rows own_m == 1, x = bx_m/sx_m, y = by/sy. Matrix alleles are already on the panel/backbone
   A1 (90a/92m_a); no re-alignment. EAS BMI -> SBP uses the 6-exposure pre-fallback matrix
   `model_m_BMI_CAD_T2D_SBP_eGFR_AF.tsv` (SBP was dropped from the model, B1): NOT a pathway estimate, no known-answer anchor.
D2 Known-answer gate (stop on failure): TwoSampleMR::mr_ivw over each BMI -> m arm must reproduce the "a: BMI->m" row of
   A_EAS_fit.csv (variant primary) / A_EUR_fit.csv (primary; neale for Neale SBP) to 1e-10 in b and se.
D3 The m -> HF IVW is a univariable comparator; it is NOT b_m and is never compared with b_m.
D4 Reverse arms. EAS AF -> BMI: `data/mvmr_eas_mech1221/AF.eas.clumped.tsv` x BBJ BMI `raw_BMI.tsv`; EAS SBP -> BMI:
   `data/instruments/SBP.eas.clumped.tsv` x `raw_BMI.tsv`. Join on rsID, exactly one BMI row, allele set equal, flipped to
   the exposure effect allele. EUR AF -> BMI: SNPs of `clump/own_AF.clumped` with Nielsen 2018 Effect_A2/StdErr (effect
   allele A2) from `stream_AF.json` `sig` (the H6-parsed rows; rsID = rs_dbSNP147 single-ID), x Yengo BMI from
   `lookup_BMI.json` (rsID; no proxies). EUR SBP -> BMI: `fit_neale.tsv` rows own_SBP == 1 (Evangelou-selected SNPs, H11),
   x = Neale bx_SBP, y = Yengo bx_BMI; labelled "selection from a BMI-adjusted GWAS". Evangelou SBP -> BMI is not reported.
D5 Palindromic SNPs (A/T, C/G) are DROPPED in every arm built outside the matrices (reverse arms, HF -> AF), and counted:
   Nielsen Freq_A2 is mostly NA so frequency-based inference is not uniformly available; one rule for all such arms.
D6 HF -> AF (post hoc, NOT in the prespec), EUR only: HF instruments = `data/instruments/HF.clumped.tsv` (the shipped
   06_mr.R HF list, GCST90728695); AF outcome = Nielsen 2018 rows read from the raw .tbl.gz by rs_dbSNP147 (single-ID rows
   only, exactly one row per SNP, allele set equal to the HF allele set). DEPARTURE from H6: key is rsID + allele set, not
   CHR:POS + panel allele set (HF.clumped.tsv carries no position). UK Biobank overlap (HERMES 2025, Nielsen) disclosed.
   EAS HF -> AF is not run: `data/instruments/HF.tpmi.sig.tsv` has no genome-wide-significant row.
D7 Estimators: TwoSampleMR::mr_ivw (multiplicative random effects, phi floored at 1; reports Q, Q_df, Q_p),
   mr_egger_regression (internally oriented so each arm's own exposure effect is positive; an extra, not a prespec item),
   mr_weighted_median (nboot 1000) with set.seed(12345) immediately before each call. CI = b +/- 1.96 se.
D8 MR-PRESSO: MRPRESSO::mr_presso, seed = 42, SignifThreshold = 0.05, NbDistribution = max(10000, ceiling(n/0.05)).
   Tier: n <= 130 OUTLIERtest + DISTORTIONtest; n > 130 global test only (outlier-corrected estimate and count "not run
   (n > 130; shipped tiering)"). Runtime guard: each arm is first timed with the same call at NbDistribution 200 (result
   discarded); if the linear projection to the fixed NbDistribution exceeds 20 minutes the arm is "not run (projected X
   min > 20)". Outlier count = length of Distortion Test$`Outliers Indices` (0 when MR-PRESSO reports none); corrected
   estimate NA when no outlier. A "<x" global P is kept as a string and also parsed to x (an upper bound).
D9 Agreement rule (v2 item 5): per arm, an estimator "agrees" with IVW if it has the same sign AND its point estimate lies
   inside IVW's 95% CI; else "differs". For MR-PRESSO the outlier-corrected estimate is graded when it exists, else the
   raw MR-PRESSO estimate. Evangelou-SBP arms are graded but labelled "BMI-adjusted GWAS: collider-biased, not interpretable".
D10 Units: BMI per SD; CAD, T2D, AF, HF per unit log-odds; EUR SBP (Evangelou and Neale) mmHg (Neale: raw-field scale);
   EAS SBP and eGFR per SD of a rank-inverse-normal trait (A12); EUR eGFR ln scale. No cross-population size comparison of
   SBP or eGFR. EAS arms using two BBJ traits (BMI-AF, BMI-SBP) carry near-total sample overlap; EUR arms pairing Yengo,
   Nielsen, Neale or HERMES 2025 share UK Biobank.
D11 Checkpointing: one row block per arm appended to `S_supp_checks_checkpoint.csv`; a re-run skips finished arms.
   Progress log `S_supp_checks.log`. The final CSV is written only when every arm has a block.

### Implementation amendments (after launch, before any result was read beyond progress lines)
D8a The first run showed the D8 timing projection UNDER-estimates: at the small timing NbDistribution the empirical outlier
    P cannot reach significance, so the costly distortion test is skipped in the timing run (an n = 17 arm projected at
    9.7 min was still running after 18 min). Added a hard 20-min wall clock (setTimeLimit) on the full MR-PRESSO call;
    an arm that hits it is "not run (exceeded the 20-min wall clock ...)". The projection screen is kept as an early exit.
D11a Arms run in 5 parallel shards (Rscript 94a_supp_checks.R shard k 5; arms ordered by n, round-robin), each with its own
    checkpoint `S_supp_checks_checkpoint_k.csv` and log `S_supp_checks_shard<k>.log`; `merge` writes the CSV. Timings and
    the 20-min rule therefore apply under 5 concurrent workers (contention lengthens runs). One arm (EAS_r_AF_BMI,
    MR-PRESSO 11.6 min) was completed and checkpointed under the pre-D8a code and kept; it ran inside the limit.

## Results (one line per arm; agreement rule D9; generated from S_supp_checks.csv by 94a merge, 26 arms, 130 rows)
Known-answer gate: PASS, all 10 anchored BMI -> m arms reproduce A_*_fit.csv a: BMI->m to < 2.3e-15 (b and se); log S_supp_checks_shard*.log.

- EAS_a_BMI_CAD (BMI -> CAD; n 40; per SD BMI -> per unit log-odds): IVW +0.3007 [+0.1130, +0.4883], Q_p 4.7e-08 | WM +0.3038 agrees | Egger +0.3979 (intercept P 0.71) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 20.9 min > 20 at NbDistribution 10000; timing 100.5 s at 800) | label: 
- EAS_a_BMI_T2D (BMI -> T2D; n 40; per SD BMI -> per unit log-odds): IVW +0.5725 [+0.1291, +1.0160], Q_p 2.5e-234 | WM +0.8712 agrees | Egger +2.1377 (intercept P 0.0095) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 20.5 min > 20 at NbDistribution 10000; timing 98.6 s at 800) | label: 
- EAS_a_BMI_eGFR (BMI -> eGFR; n 40; per SD BMI -> per SD (RINT, BBJ)): IVW -0.0750 [-0.1435, -0.0065], Q_p 1.9e-06 | WM -0.0890 agrees | Egger -0.0183 (intercept P 0.54) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 21.1 min > 20 at NbDistribution 10000; timing 101.4 s at 800) | label: 
- EAS_a_BMI_AF (BMI -> AF; n 40; per SD BMI -> per unit log-odds): IVW +0.3618 [+0.1239, +0.5997], Q_p 0.00075 | WM +0.2581 agrees | Egger +0.2232 (intercept P 0.67) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 21.0 min > 20 at NbDistribution 10000; timing 101.0 s at 800) | label: BBJ BMI x BBJ AF: near-total sample overlap
- EAS_a_BMI_SBP_prefallback (BMI -> SBP; n 40; per SD BMI -> per SD (RINT, BBJ)): IVW +0.2334 [+0.1655, +0.3013], Q_p 7.7e-06 | WM +0.2048 agrees | Egger +0.1503 (intercept P 0.37) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 21.0 min > 20 at NbDistribution 10000; timing 100.7 s at 800) | label: 6-exposure pre-fallback matrix (SBP dropped from the model, B1): NOT a pathway estimate, no known-answer anchor; BBJ BMI x BBJ SBP: near-total sample overlap
- EAS_m_CAD_HF (CAD -> HF (TPMI PheCode 428); n 30; per unit log-odds -> per unit log-odds): IVW +0.0936 [+0.0054, +0.1819], Q_p 0.18 | WM +0.1283 agrees | Egger -0.0528 (intercept P 0.3) differs | PRESSO raw 0.0936, global P 0.1844, outliers 0, corrected NA  | run (15.9 min) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EAS_m_T2D_HF (T2D -> HF (TPMI PheCode 428); n 93; per unit log-odds -> per unit log-odds): IVW -0.0405 [-0.0925, +0.0115], Q_p 0.45 | WM -0.0949 differs | Egger -0.0644 (intercept P 0.6) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 50.9 min > 20 at NbDistribution 10000; timing 567.5 s at 1860) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EAS_m_eGFR_HF (eGFR -> HF (TPMI PheCode 428); n 44; per SD (RINT, BBJ) -> per unit log-odds): IVW +0.0181 [-0.1823, +0.2185], Q_p 0.059 | WM -0.0303 differs | Egger +0.0355 (intercept P 0.96) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 22.4 min > 20 at NbDistribution 10000; timing 118.2 s at 880) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EAS_m_AF_HF (AF -> HF (TPMI PheCode 428); n 19; per unit log-odds -> per unit log-odds): IVW +0.1174 [+0.0695, +0.1653], Q_p 0.67 | WM +0.1175 agrees | Egger +0.1425 (intercept P 0.48) agrees | PRESSO raw 0.1174, global P 0.7612, outliers 0, corrected NA  | run (10.7 min) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EUR_a_BMI_CAD (BMI -> CAD; n 288; per SD BMI -> per unit log-odds): IVW +0.4113 [+0.3546, +0.4680], Q_p 5.2e-28 | WM +0.4048 agrees | Egger +0.4289 (intercept P 0.79) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 173.6 min > 20 at NbDistribution 10000; timing 6000.8 s at 5760) | label: 
- EUR_a_BMI_T2D (BMI -> T2D; n 288; per SD BMI -> per unit log-odds): IVW +1.1314 [+1.0397, +1.2232], Q_p 3.6e-39 | WM +1.1168 agrees | Egger +1.1247 (intercept P 0.95) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 173.2 min > 20 at NbDistribution 10000; timing 5987.5 s at 5760) | label: 
- EUR_a_BMI_SBP_Evangelou (BMI -> SBP (Evangelou); n 288; per SD BMI -> mmHg (Evangelou)): IVW -0.2267 [-0.7027, +0.2493], Q_p 2.2e-110 | WM +0.1237 differs | Egger -0.3548 (intercept P 0.82) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 171.3 min > 20 at NbDistribution 10000; timing 5919.1 s at 5760) | label: BMI-adjusted GWAS: collider-biased, not interpretable (DEVIATIONS H1)
- EUR_a_BMI_eGFR (BMI -> eGFR; n 288; per SD BMI -> ln eGFR): IVW -0.0058 [-0.0107, -0.0010], Q_p 3.3e-165 | WM -0.0009 differs | Egger +0.0066 (intercept P 0.026) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 173.4 min > 20 at NbDistribution 10000; timing 5991.6 s at 5760) | label: 
- EUR_a_BMI_AF (BMI -> AF; n 288; per SD BMI -> per unit log-odds): IVW +0.3361 [+0.2713, +0.4009], Q_p 8.4e-10 | WM +0.3178 agrees | Egger +0.4191 (intercept P 0.27) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 173.1 min > 20 at NbDistribution 10000; timing 5981.2 s at 5760) | label: UK Biobank in Yengo BMI and Nielsen AF
- EUR_a_BMI_SBP_Neale (BMI -> SBP (Neale 4080); n 288; per SD BMI -> mmHg raw-field scale (Neale 4080)): IVW +2.4780 [+1.9345, +3.0214], Q_p 1.3e-49 | WM +2.6687 agrees | Egger +2.2003 (intercept P 0.66) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 153.8 min > 20 at NbDistribution 10000; timing 5314.4 s at 5760) | label: UK Biobank in Yengo BMI and Neale SBP
- EUR_m_CAD_HF (CAD -> HF (HERMES 2025 GCST90728695); n 26; per unit log-odds -> per unit log-odds): IVW +0.2243 [+0.1819, +0.2666], Q_p 0.059 | WM +0.2311 agrees | Egger +0.2096 (intercept P 0.67) agrees | PRESSO raw 0.2243, global P 0.1057, outliers 0, corrected NA  | run (13.7 min) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EUR_m_T2D_HF (T2D -> HF (HERMES 2025 GCST90728695); n 40; per unit log-odds -> per unit log-odds): IVW +0.0371 [+0.0031, +0.0712], Q_p 2.9e-06 | WM +0.0070 agrees | Egger -0.0141 (intercept P 0.27) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 22.3 min > 20 at NbDistribution 10000; timing 107.1 s at 800) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EUR_m_SBP_Evangelou_HF (SBP (Evangelou) -> HF (HERMES 2025 GCST90728695); n 88; mmHg (Evangelou) -> per unit log-odds): IVW +0.0197 [+0.0131, +0.0263], Q_p 2.1e-24 | WM +0.0171 agrees | Egger +0.0102 (intercept P 0.23) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 52.2 min > 20 at NbDistribution 10000; timing 550.7 s at 1760) | label: univariable comparator; NOT b_m (the MVMR coefficient); BMI-adjusted GWAS: collider-biased, not interpretable (DEVIATIONS H1)
- EUR_m_eGFR_HF (eGFR -> HF (HERMES 2025 GCST90728695); n 65; ln eGFR -> per unit log-odds): IVW +0.1581 [-0.4232, +0.7393], Q_p 1.3e-10 | WM +0.2329 agrees | Egger +1.4955 (intercept P 0.024) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 35.3 min > 20 at NbDistribution 10000; timing 275.0 s at 1300) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EUR_m_AF_HF (AF -> HF (HERMES 2025 GCST90728695); n 23; per unit log-odds -> per unit log-odds): IVW +0.1372 [+0.0922, +0.1821], Q_p 0.00035 | WM +0.1391 agrees | Egger +0.1565 (intercept P 0.74) agrees | PRESSO raw 0.1372, global P 9e-04, outliers 1, corrected 0.1442 agrees | run (12.7 min) | label: univariable comparator; NOT b_m (the MVMR coefficient)
- EUR_m_SBP_Neale_HF (SBP (Neale 4080) -> HF (HERMES 2025 GCST90728695); n 88; mmHg raw-field scale (Neale 4080) -> per unit log-odds): IVW +0.0232 [+0.0158, +0.0307], Q_p 3.4e-23 | WM +0.0215 agrees | Egger +0.0163 (intercept P 0.43) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 49.9 min > 20 at NbDistribution 10000; timing 526.8 s at 1760) | label: univariable comparator; NOT b_m (the MVMR coefficient); Neale betas at Evangelou-selected own SNPs (H11); UK Biobank in Neale and HERMES 2025
- EUR_r_SBP_Neale_BMI (SBP (Neale 4080) -> BMI; n 88; mmHg raw-field scale (Neale 4080) -> per SD BMI): IVW +0.0017 [-0.0019, +0.0054], Q_p 1.3e-67 | WM -0.0012 differs | Egger +0.0013 (intercept P 0.92) agrees | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 48.6 min > 20 at NbDistribution 10000; timing 512.8 s at 1760) | label: Neale betas at Evangelou-selected own SNPs (H11): selection from a BMI-adjusted GWAS; UK Biobank in Neale and Yengo (about 64%, F18)
- EAS_r_AF_BMI (AF -> BMI; n 21; per unit log-odds -> per SD BMI): IVW +0.0004 [-0.0113, +0.0121], Q_p 0.1 | WM -0.0014 differs | Egger +0.0028 (intercept P 0.79) agrees | PRESSO raw 4e-04, global P 0.1628, outliers 0, corrected NA  | run (11.6 min) | label: BBJ AF x BBJ BMI: near-total sample overlap
- EAS_r_SBP_BMI (SBP -> BMI; n 17; per SD (RINT, BBJ) -> per SD BMI): IVW +0.1009 [-0.0255, +0.2273], Q_p 1.6e-09 | WM +0.2048 agrees | Egger +0.1676 (intercept P 0.76) agrees | PRESSO raw 0.1009, global P <1e-04, outliers 2, corrected 0.1823 agrees | run (10.0 min) | label: BBJ SBP x BBJ BMI: near-total sample overlap
- EUR_r_AF_BMI (AF (Nielsen 2018) -> BMI (Yengo 2018); n 35; per unit log-odds -> per SD BMI): IVW -0.0049 [-0.0249, +0.0151], Q_p 5.4e-17 | WM -0.0086 agrees | Egger -0.0447 (intercept P 0.086) differs | PRESSO raw -0.0049, global P <1e-04, outliers 4, corrected -0.0113 agrees | run (19.2 min) | label: UK Biobank in Nielsen AF and Yengo BMI; Yengo lookup is HapMap3-based, no proxies
- EUR_posthoc_HF_AF (HF (HERMES 2025 GCST90728695) -> AF (Nielsen 2018); n 40; per unit log-odds -> per unit log-odds): IVW +0.9533 [+0.5575, +1.3490], Q_p 1.4e-294 | WM +0.5397 differs | Egger +2.1622 (intercept P 0.038) differs | PRESSO raw NA, global P , outliers NA, corrected NA  | not run (projected 21.3 min > 20 at NbDistribution 10000; timing 102.2 s at 800) | label: post hoc, not in the prespec; key rsID + allele set (departure from H6 position key); 0 multi-ID Nielsen lines excluded; UK Biobank in HERMES 2025 and Nielsen

## Not run / text items
- EAS HF -> AF: not run; data/instruments/HF.tpmi.sig.tsv is header only (no East Asian HF instrument list).
- Evangelou SBP -> BMI: not reported (BMI-adjusted exposure GWAS, audit B3). No genome-wide Neale SBP own list built (needs author approval).
- Prespec Supplement items 3 and 4 (EAS CAD conditional F; non-collapsibility caveat): handled in the manuscript text, not computed here. Item 3 must carry Sanderson F 10.18 (Block E), not the superseded prespec wording.
- noUKB / FinnGen outcome sensitivities: not part of this step.

## Proposed deviations (for DEVIATIONS block L; nothing written to mech1221_DEVIATIONS.txt)
- L1 HF -> AF (EUR) run post hoc, not in the prespec; Nielsen rows keyed by rsID + allele set, not CHR:POS + panel allele set (H6), because HF.clumped.tsv has no position; 1 multi-ID line excluded per the label column.
- L2 Palindromic SNPs dropped in every arm built outside the matrices (reverse arms, HF -> AF); counts in row_note.
- L3 EUR AF -> BMI uses 35 of 114 own_AF SNPs (14 palindromic, 65 absent from the HapMap3-based Yengo lookup; no proxies).
- L4 MR-PRESSO time rule: timing projection plus a hard 20-min wall clock (D8a); runs made under 5 concurrent workers (D11a), so several n = 40 arms were projected at 20.5-22.4 min and not run; a serial rerun of those arms with the same settings may fit inside 20 min. Arms finished by the first sharded launch (before D8a) were kept; all ran in under 20 min.
- L5 EAS BMI -> SBP uses the 6-exposure pre-fallback matrix (no anchor). EAS CAD and eGFR are also BBJ (lib_formats_eas.py), so EAS BMI -> CAD and BMI -> eGFR share BBJ samples too; this is not in their label column.
- L6 Agreement uses the v2 two-level rule (agrees/differs), not the audit M3 three-level rule (v2 overrides).


## Amendment 3 (rerun), 2026-12-22
Written after the first-run results and after the independent check report working notes (not deposited).
Script `scripts/94b_presso_rerun.R` (modes `shard k 4`, `hfaf`, `merge`). Earlier text above is kept unchanged; where it is
wrong it is superseded here. The first-run CSV is kept byte-identical as `S_supp_checks_run1.csv` (md5 47d4120ca735108819b96bbce133e9ec);
`S_supp_checks.csv` is now the merged file. Nothing was written to mech1221_DEVIATIONS.txt or to any manuscript file.

### A3.1 MR-PRESSO rerun on all 26 arms under the shipped settings
Settings were fixed in the 94b header before any rerun result, re-derived from `scripts/64_mrpresso_all.R`
(`NB <- 1000`, `FULL_MAX <- 130`, and its `mr_presso()` call): NbDistribution 1000, seed 42, SignifThreshold 0.05;
OUTLIERtest and DISTORTIONtest only when n <= 130, otherwise the global test only. There was no wall clock, no timing run
and no projection. Four parallel processes (round-robin by n, descending), one checkpoint row per arm in
`S_presso_rerun_checkpoint_<k>.csv`, progress in `S_presso_rerun.log`; all 26 arms finished (20:47 to 21:37).
Instruments: 94b evaluates 94a's own arm-construction block (94a lines 19-238, md5 d87d75dc020741464bdcad66424f98c8) and asserts,
for every arm, n equal to run 1's n_variants and IVW b equal to run 1 to 1e-10 (log line "[ARMS] 26 arms rebuilt").
A "<0.001" P is parsed as 64's `.numP` does (0.0005, flagged `presso64_global_p_censored`); the string is kept.
The 7 arms run in run 1 were rerun as well; their run-1 values stay in the `run1_presso_*` columns and in the method rows
tagged "[run 1: NbDistribution max(10000, n/0.05), 20-min rule]".

| arm | n | tier | global P | outliers | raw | corrected | corrected or raw vs IVW |
|---|---|---|---|---|---|---|---|
| EAS_a_BMI_CAD | 40 | full | <0.001 | 3 | +0.3007 | +0.3980 | agrees |
| EAS_a_BMI_T2D | 40 | full | <0.001 | 11 | +0.5725 | +0.7023 | agrees |
| EAS_a_BMI_eGFR | 40 | full | <0.001 | 3 | -0.0750 | -0.0646 | agrees |
| EAS_a_BMI_AF | 40 | full | <0.001 | 1 | +0.3618 | +0.3211 | agrees |
| EAS_a_BMI_SBP_prefallback | 40 | full | <0.001 | 3 | +0.2334 | +0.2271 | agrees |
| EAS_m_CAD_HF | 30 | full | 0.172 | 0 | +0.0936 | NA | agrees |
| EAS_m_T2D_HF | 93 | full* | 0.479 | 0* | -0.0405 | NA | agrees |
| EAS_m_eGFR_HF | 44 | full | 0.073 | 0 | +0.0181 | NA | agrees |
| EAS_m_AF_HF | 19 | full | 0.784 | 0 | +0.1174 | NA | agrees |
| EUR_a_BMI_CAD | 288 | global only | <0.001 | - | +0.4113 | - | agrees |
| EUR_a_BMI_T2D | 288 | global only | <0.001 | - | +1.1314 | - | agrees |
| EUR_a_BMI_SBP_Evangelou | 288 | global only | <0.001 | - | -0.2267 | - | agrees (collider arm, not interpretable) |
| EUR_a_BMI_eGFR | 288 | global only | <0.001 | - | -0.0058 | - | agrees |
| EUR_a_BMI_AF | 288 | global only | <0.001 | - | +0.3361 | - | agrees |
| EUR_a_BMI_SBP_Neale | 288 | global only | <0.001 | - | +2.4780 | - | agrees |
| EUR_m_CAD_HF | 26 | full | 0.108 | 0 | +0.2243 | NA | agrees |
| EUR_m_T2D_HF | 40 | full | <0.001 | 2 | +0.0371 | +0.0235 | agrees |
| EUR_m_SBP_Evangelou_HF | 88 | full* | <0.001 | 8* | +0.0197 | +0.0190* | agrees (collider arm) |
| EUR_m_eGFR_HF | 65 | full* | <0.001 | 0* | +0.1581 | NA* | agrees |
| EUR_m_AF_HF | 23 | full | <0.001 | 2 | +0.1372 | +0.1350 | agrees |
| EUR_m_SBP_Neale_HF | 88 | full* | <0.001 | 8* | +0.0232 | +0.0231* | agrees |
| EUR_r_SBP_Neale_BMI | 88 | full* | <0.001 | 14* | +0.0017 | +0.0015* | agrees |
| EAS_r_AF_BMI | 21 | full | 0.169 | 0 | +0.0004 | NA | agrees |
| EAS_r_SBP_BMI | 17 | full | <0.001 | 2 | +0.1009 | +0.1823 | agrees |
| EUR_r_AF_BMI | 35 | full | <0.001 | 4 | -0.0049 | -0.0110 | agrees |
| EUR_posthoc_HF_AF | 40 | full | <0.001 | 12 | +0.9533 | +0.7166 | agrees (unfiltered; see A3.2) |

\* Outlier test unstable at the shipped NbDistribution. For n > 50 under NbDistribution 1000 the outlier P resolution is n/1000,
above 0.05, and MRPRESSO 1.0 warns "Outlier test unstable ... not achievable with only 1000" (seen when EUR_m_eGFR_HF was
re-run by hand to inspect its output). For these 5 arms the outlier count and corrected estimate are not reliable; the global test is
unaffected. Column `presso64_outlier_test_note`. The same condition holds for the shipped 64 sweep's full-tier edges with
n 110-128 (`results/mrpresso_all_edges.csv`), which also used NbDistribution 1000.
Run 1 vs rerun on the 7 arms that run 1 completed: the global-P side of 0.05 is unchanged in all 7. EUR_m_AF_HF now has 2 outliers
(run 1: 1; corrected +0.1350 vs +0.1442). The other 6 have the same outlier count.
Not reproduced: the independent check's sign flip in EUR eGFR -> HF (its own re-implementation, NB 10,000: +0.158 -> -0.183, 3 outliers). Under
the shipped settings MR-PRESSO cannot flag outliers in this n = 65 arm, so the rerun neither confirms nor refutes that flip.
64's outlier count is `length(Outliers Indices)`, which returns 1 when MR-PRESSO returns the string "No significant outliers"
(EUR_m_eGFR_HF: `presso64_n_outliers_64rule` 1 vs 0). 94b counts only numeric indices. No edge in the shipped
`mrpresso_all_edges.csv` is affected, because every full-tier edge there has 2 or more outliers.

### A3.2 HF -> AF (EUR, post hoc): contamination filter (rule fixed in the 94b header before the estimate)
Drop an HF instrument if Nielsen 2018 P < 5e-8, OR if it fails Steiger (r2 = z^2/(z^2+N); fail if r2_AF > r2_HF).
N_HF is the per-SNP N column of `data/instruments/HF.clumped.tsv`. N_AF = 1,030,836 (60,620 cases + 970,216 controls, Nielsen 2018,
PMID 30061737, DOI 10.1038/s41588-018-0171-3). The Nielsen row is the one 94a used (same rsID, |beta| and se).
Per-SNP flags are in `S_hfaf_filter_snps.csv` and the estimates in `S_hfaf_filter.csv`.
- Dropped: 9 of 40. All 9 are AF genome-wide significant; 8 of the 9 also fail Steiger (rs3176326 passes Steiger). The SNPs are rs149288352,
  rs74853338, rs4642101, rs4833443, rs11098193, rs9313620, rs3176326, rs11773884 and rs2952144. rs4833443's Nielsen P (8.51e-371) underflows
  to 0 in R, which still counts as < 5e-8.
- Filtered (n 31), labelled "post hoc; HF instruments filtered for AF association": IVW +0.4050 (+0.2918 to +0.5181), P 2.3e-12,
  Q_p 8.4e-05. WM +0.4394 (+0.3128 to +0.5659). Egger +0.6875 (+0.3146 to +1.0602), intercept P 0.13.
- The unfiltered rows now carry "unfiltered; driven by AF loci (9 of 40 genome-wide significant for AF)": IVW +0.9533. In CSV
  arm `EUR_posthoc_HF_AF_filtered`, the filtered rows have no MR-PRESSO values.

### A3.3 Corrections to earlier text (each re-checked against code or logs)
- ~~L1 "1 multi-ID line excluded per the label column"~~ is FALSE. `S_nielsen_at_HF_rows.tsv` has 47 data lines for 46 HF SNPs and
  0 lines with ';' in rs_dbSNP147. The extra line is a tri-allelic duplicate, rs11064260 (12:6685269 T/A and T/C). That SNP is A/T in
  HF.clumped.tsv, so it is dropped as palindromic before the multi-row check. 94a's scan regex `\t(rs...)\t` cannot match a ';'-joined
  field, so its `nmulti` count cannot be non-zero. The label's "0 multi-ID Nielsen lines excluded" is literally true but carries no information.
- ~~D11a "One arm (EAS_r_AF_BMI) ... completed under the pre-D8a code"~~ should read THREE arms, from the shard logs before the 15:10:18
  edit of 94a (mtime): EAS_r_SBP_BMI (shard 1, done 15:06:52), EAS_m_AF_HF (shard 2, 15:07:34) and EAS_r_AF_BMI (shard 3, 15:08:38). On
  restart, shards 1-3 each log "1 already checkpointed". All three are superseded by the A3.1 rerun.
- ~~D8 "timed ... at NbDistribution 200"~~: the code (94a `run_presso`) uses `max(200, ceiling(n/0.05))`, i.e. 20n (800 at n 40,
  5,760 at n 288). The six n = 288 global-only timing runs took 5,314-6,001 s each, and their global tests were discarded.
- ~~D8a "an n = 17 arm projected at 9.7 min was still running after 18 min"~~ is not supported by the logs. Shard 1's n = 17 arm
  was projected at 9.7 min and finished in 10.0 min (shard1.log lines 18-19). The only unfinished n = 17 run is the earlier unsharded
  process, projected at 7.3 min (`S_supp_checks.log`), which has no completion line. The wall clock itself never fired.
- D11 names `S_supp_checks_checkpoint.csv`; that file never existed (the files are `_1`..`_5`).

### A3.4 Additional proposed deviations (for block L; nothing written to mech1221_DEVIATIONS.txt)
- L7 MR-PRESSO settings. Run 1 used NbDistribution max(10000, n/0.05) with a 20-min rule, which left 19 of 26 arms not run. The
  rerun uses the shipped 64 settings (1000; full tier n <= 130), so every arm has one setting. At n > 50 that setting makes the
  outlier test unstable (A3.1, 5 arms).
- L8 EUR SBP -> BMI instruments are the joint-clumped matrix rows. These are the 88 own_SBP rows of `fit_neale.tsv`, from 455 own
  SBP SNPs in `clump/ownchk_SBP.keep.txt`. The joint pool ranks each SNP by its minimum own P across exposures (92m_a `build()`), so SBP
  SNPs in LD with stronger BMI or other instruments are removed. That may bias the reverse test toward the null. Unquantified: it needs
  Neale at all 455.
- L9 The AF instrument sets differ by direction. Forward AF -> HF uses the matrix own_AF rows (EUR 23, EAS 19). Reverse AF -> BMI uses
  the full own lists (EUR 114 candidates in own_AF.clumped with 35 used; EAS 34 candidates with 21 used).
- L10 Three run-1 MR-PRESSO arms ran on pre-edit 94a code (A3.3). All three are superseded by the rerun.
- L11 rs6665642 (own_AF, EUR AF -> BMI) is a three-allele site in Nielsen 2018. The raw file has 1:154802139_C/G (Freq_A2 0.0004,
  P 0.85) and 1:154802139_C/T (T/C, P 3.1e-08); `stream_AF.json` sig holds only the T/C row, which 94a uses. Raw rows are saved in
  `S_rs6665642_nielsen_rows.tsv`.
- L12 D5 drops rs4746140 (C/G) from HF -> AF, as it drops every palindromic SNP (6 of 46).

### A3.5 Labels
- New column `sample_overlap` on every row. EUR: "UK Biobank in both exposure and outcome GWAS" on all EUR arms. Yengo BMI, Aragam CAD,
  Mahajan T2D, Evangelou SBP, Stanzick eGFR, Nielsen AF, Neale SBP and HERMES 2025 HF each include UK Biobank. The per-source UK Biobank
  inclusion was not re-read from each paper in this step.
- EAS BBJ x BBJ arms (BMI, CAD, eGFR, AF and SBP are all BBJ; `lib_formats_eas.py`, PRESPEC pinning) are labelled "same biobank".
- AGEN T2D (Spracklen 2020, PMID 32499647, DOI 10.1038/s41586-020-2263-3): UNRESOLVED. A fetch of the PMC full text returned only a
  model-generated summary of the Methods, stating "23 GWAS, including three biobanks, CKB, KBA, and BBJ". This was not confirmed verbatim,
  and BBJ's case/control numbers are in Supplementary Tables 1-2, which were not read. EAS_a_BMI_T2D is labelled "overlap probable, unresolved".
  EAS T2D -> HF (TPMI) is labelled "not assessed". The other EAS m -> HF arms (BBJ x TPMI) are labelled "no shared cohort identified".
- Agreement: "differs" rows where both the estimate and IVW lie within +/-0.01 of zero now read "differs (both near zero)" (4 rows:
  EUR_a_BMI_eGFR WM and Egger, EUR_r_SBP_Neale_BMI WM, EAS_r_AF_BMI WM). The original value is in `agreement_vs_IVW_run1`.
  The independent check's other two sign-only cases (EAS_m_eGFR_HF WM -0.030, EUR_a_BMI_SBP_Evangelou WM +0.124) fall outside +/-0.01 and stay "differs".

### A3.6 CSV
`S_supp_checks.csv`: 133 rows. These are the 130 run-1 rows plus 3 filtered HF -> AF rows. New columns are `presso64_*` (arm level),
`presso64_agreement_vs_IVW`, `presso64_outlier_test_note`, `sample_overlap` and `agreement_vs_IVW_run1`. The run-1 MR-PRESSO columns
are renamed `run1_presso_*`. Absolute paths are stripped from every character column, and merge stops if any "C:/", "Users/" or
a user name survives (0 found).

## Amendment 4 (10k rerun), 2026-12-23
Written after Amendment 3 and after the independent check report working notes (not deposited).
Author decision of 2026-12-22: rerun MR-PRESSO in R (MRPRESSO 1.0) at 10,000 draws for the outlier-tier arms, and report an
outlier-corrected estimate only where it is stable. Script `scripts/94c_presso_10k.R` (modes `shard k 4`, `merge`). Earlier text is kept
unchanged; where it is wrong it is superseded here. Nothing was written to mech1221_DEVIATIONS.txt or to any manuscript file.

### A4.1 Settings and stability rule (fixed in the 94c header before any 10k result)
- Arms: every arm with n <= 130 (64's FULL_MAX, so the outlier and distortion tests run) AND 94b global P < 0.05. That is 14 arms; the
  script asserts the count. EAS_m_eGFR_HF (94b global P 0.073; borderline per the independent check) is not among them.
- `mr_presso(..., OUTLIERtest = TRUE, DISTORTIONtest = TRUE, NbDistribution = 10000, SignifThreshold = 0.05, seed = 42)`.
  At NbDistribution 10,000 the outlier-P step is n/10,000 (at most 0.0088 here), and MRPRESSO raised no warning on any arm.
- Instruments: 94a's arm-construction block evaluated verbatim, as in 94b. For all 26 arms, n, IVW b and IVW se are asserted equal to
  `S_supp_checks_run2.csv` (log line "[ARMS] 26 arms rebuilt").
- Stability rule: the 10k corrected estimate is reported as "stable" only if the 10k outlier SNP set equals the independent check's NB 100,000 set
  (`set_NB1e5` in working notes (not deposited), 3 seeds, the independent check's own numpy implementation) for that arm. Otherwise
  the arm is "Monte-Carlo unstable": no corrected estimate in the reporting columns, and the number is kept in `presso10k_audit_corrected_*`.
  The w4 file is a reference for this rule only; no w4 number is reported as a result.
- Run: 4 parallel processes, one checkpoint row per arm in `S_presso10k_checkpoint_<k>.csv`, progress in `S_presso10k.log`. All 14 arms
  finished (22:52 to 00:39), with no STOP and no error. There was no wall clock.

### A4.2 Per-arm result (10k)
"10k = NB1e5" means the 10k outlier set equals the NB 100,000 set. "94b = NB1e5" is the same test for the Amendment 3 set at NbDistribution 1,000.
Agreement uses the binding rule (same sign and inside the IVW 95% CI) on the reported corrected estimate.

| arm | n | 10k global P | 10k outliers | 10k = NB1e5 | 94b = NB1e5 (94b count) | corrected (SE), reported | IVW (SE) | agreement |
|---|---|---|---|---|---|---|---|---|
| EAS_a_BMI_CAD | 40 | <1e-04 | 3 | yes | yes (3) | +0.3980 (0.0747) | +0.3007 (0.0957) | agrees |
| EAS_a_BMI_T2D | 40 | <1e-04 | 11 | yes | yes (11) | +0.7023 (0.0824) | +0.5725 (0.2263) | agrees |
| EAS_a_BMI_eGFR | 40 | <1e-04 | 4 | yes | no (3) | -0.0540 (0.0274) | -0.0750 (0.0349) | agrees |
| EAS_a_BMI_AF | 40 | 0.001 | 1 | yes | yes (1) | +0.3211 (0.1106) | +0.3618 (0.1214) | agrees |
| EAS_a_BMI_SBP_prefallback | 40 | <1e-04 | 1 | yes | no (3) | +0.2449 (0.0330) | +0.2334 (0.0347) | agrees |
| EUR_m_T2D_HF | 40 | <1e-04 | 1 | yes | no (2) | +0.0311 (0.0164) | +0.0371 (0.0174) | agrees |
| EUR_m_SBP_Evangelou_HF | 88 | <1e-04 | 8 | yes | yes (8) | +0.0190 (0.0028) | +0.0197 (0.0034) | agrees (collider arm) |
| EUR_m_eGFR_HF | 65 | <1e-04 | 3 | yes | no (0) | -0.1827 (0.2784) | +0.1581 (0.2966) | **differs** (sign) |
| EUR_m_AF_HF | 23 | 9e-04 | 1 | yes | no (2) | +0.1442 (0.0208) | +0.1372 (0.0229) | agrees |
| EUR_m_SBP_Neale_HF | 88 | <1e-04 | 6 | yes | no (8) | +0.0244 (0.0033) | +0.0232 (0.0038) | agrees |
| EUR_r_SBP_Neale_BMI | 88 | <1e-04 | 14 | **no** | no (14) | Monte-Carlo unstable (audit +0.0016, SE 0.0015) | +0.0017 (0.0018) | - |
| EAS_r_SBP_BMI | 17 | <1e-04 | 2 | yes | yes (2) | +0.1823 (0.0318) | +0.1009 (0.0645) | agrees |
| EUR_r_AF_BMI | 35 | <1e-04 | 4 | yes | no (4, other SNPs) | -0.0113 (0.0068) | -0.0049 (0.0102) | agrees |
| EUR_posthoc_HF_AF | 40 | <1e-04 | 12 | yes | yes (12) | +0.7166 (0.0700) | +0.9533 (0.2019) | agrees (unfiltered; A3.2, A4.3e) |

- 13 of 14 arms are stable. EUR_r_SBP_Neale_BMI is Monte-Carlo unstable: at 10k it flags 14 SNPs, with rs4595370, rs6445583 and
  rs9302885 added and rs2291434 missing relative to the 12-SNP NB 100,000 set. Its corrected estimate is not reported. Raw and audit values
  are both near zero, so no conclusion depends on it.
- The 10k global-test side of 0.05 matches 94b on all 14 arms.
- In 8 of the 14 arms, the 94b (NbDistribution 1,000) set differs from the stable set. For those arms the Amendment 3 outlier counts and
  corrected estimates are superseded by this table.
- Outlier test not run (global P >= 0.05): EAS_m_CAD_HF, EAS_m_T2D_HF, EAS_m_eGFR_HF, EAS_m_AF_HF, EUR_m_CAD_HF and EAS_r_AF_BMI (6 arms).
  The A3.1 table printed "0" (EAS_m_T2D_HF "0*") for these. The correct entry is "not run (global P >= 0.05)", not "0 outliers".
  In the CSV, `presso64_n_outliers` is now NA on these 30 rows (6 arms x 5 method rows), not 0. `presso_outlier_test_report` states
  "not run (global P >= 0.05)" there, and it states the reason on every other arm too (n > 130; global test only; filtered post hoc arm).
- Where the outlier test ran but flagged nothing, raw MR-PRESSO b equals IVW b, so "agrees" carries no information there (independent check m3).
  No arm in the table above is in that position.

### A4.3 Corrections to Amendment 3, each checked here against code or output
(a) **A3.1 footnote and "cannot flag outliers in this n = 65 arm" are wrong.** In MRPRESSO 1.0 (`deparse(mr_presso)`), the per-SNP outlier
  P is the share of null draws exceeding the observed value, multiplied by n and capped at 1. A SNP is flagged if that P is <= SignifThreshold,
  and the check runs before the "<x" string replacement. A SNP with zero exceedances therefore has P = 0 and is flagged. At 1,000 draws and
  n > 50, the attainable P values are 0, n/1000, 2n/1000, and so on. The test is coarse, not impossible: a SNP is flagged only if no null draw
  exceeds it. The 94b rerun itself flagged 8, 8 and 14 outliers in its three n = 88 arms. The MRPRESSO warning says only that the
  threshold "is not achievable" at that precision. The other Amendment 3 statements stand: at 1,000 draws the outlier test is unstable, and
  the global test is unaffected.
(b) **The A3.1 asterisks marked the wrong arms.** Five arms carried an asterisk.
  - EAS_m_T2D_HF: its outlier test never ran (global P 0.479), so its "0*" means "not run".
  - EUR_m_SBP_Evangelou_HF: its 94b set already equals the stable set.
  - EUR_m_eGFR_HF, EUR_m_SBP_Neale_HF and EUR_r_SBP_Neale_BMI: correctly flagged.
  - Missed: five arms with n <= 50 and no asterisk whose 94b set differs from the stable set. These are EAS_a_BMI_eGFR,
    EAS_a_BMI_SBP_prefallback, EUR_m_T2D_HF, EUR_m_AF_HF and EUR_r_AF_BMI.

  The n > 50 rule is not the right criterion. The 10k table (A4.2) replaces the asterisk and `presso64_outlier_test_note` as the
  reported outlier result.
(c) **EUR AF -> HF.** The stable answer is 1 outlier (rs7529220) with corrected +0.1442 (SE 0.0208). The 10k run reproduces it, and it
  equals run 1 (NbDistribution 10,000: 1 outlier, +0.144211, SE 0.020779). The Amendment 3 rerun value, 2 outliers and +0.1350, was a noisy
  NbDistribution-1,000 draw. A3.1's "EUR_m_AF_HF now has 2 outliers (run 1: 1; corrected +0.1350 vs +0.1442)" is superseded. Run 1 had
  the right answer.
(d) **EUR eGFR -> HF.** At 10k the outlier set is {rs9932625, rs12940987, rs11657044}, which equals the stable set. The corrected
  b is -0.1827 (SE 0.2784, P 0.51), against IVW +0.1581 (SE 0.2966). Under the binding rule this "differs" by sign. The first independent check's
  sign flip is therefore reproduced in R at a valid NbDistribution. A3.1's "neither confirms nor refutes" is superseded. Both estimates are
  null, so the substance is not at stake.
(e) **HF -> AF (EUR, post hoc) wording.** Each number below was re-derived from `S_hfaf_filter_snps.csv`, with my IVW reproducing 94b's
  +0.405008 (0.057721) as a liveness check, and from `data/raw/BMI_Yengo2018_EUR.txt.gz`.
  - A3.2 heading: read "AF genome-wide / Steiger filter", not "contamination filter".
  - Unfiltered rows: read "inflated by AF loci", not "driven by AF loci". The estimate falls from +0.9533 to +0.4050 after the filter, but
    it does not vanish.
  - The filtered estimate (IVW +0.4050, n 31) is NOT evidence that HF causes AF. Of the 31 kept SNPs, 16 still have Nielsen AF P < 0.05
    (1.55 expected under no association) and 8 have P < 1e-3. The estimate depends on the cut:

    | dropped if AF P below | n | IVW (SE) | Egger slope |
    |---|---|---|---|
    | 1e-3 | 23 | +0.2569 (0.0589) | -0.0973 |
    | 0.01 | 21 | +0.2204 (0.0596) | -0.0096 |
    | 0.05 | 15 | +0.1088 (0.0614) | -0.0915 |

  - Two kept SNPs are BMI loci in Yengo 2018: rs7193144 (P printed as 0.0e+00 in the file) and rs591088 (P 1.6e-08). Only 8 of the 31
    kept SNPs are present in that HapMap3-based file. BMI is an upstream cause of AF, so shared-risk-factor pleiotropy remains, and a
    genome-wide-significance cut cannot remove it.
  - The `label` cells in `S_supp_checks.csv` still carry the 94b wording ("driven by AF loci"; "filtered for AF association"), because
    94c does not edit run2 cells. This text supersedes them.
(f) **Proposed deviation (for block L): the "differs (both near zero)" relabel.** A3.5 relabelled 4 `agreement_vs_IVW` cells using a
  +/-0.01 band. This band was not part of the design's agreement rule (same sign and inside the IVW CI), which v2 amendment 5 fixed.
  The band is also scale-dependent: it means different things on ln eGFR, mmHg and SD scales. It is a post hoc change to the agreement
  rule and is proposed here as a deviation, not adopted. The original values are in `agreement_vs_IVW_run1`.
(g) **Steiger scale.** The 94b filter uses observed-scale r2 = z^2/(z^2+N) with total N for both binary traits. The prespec's convention
  for this layer (`mech1221_PRESPEC.txt` line 88) is the liability scale with prevalence 0.02. Re-derived here with the Lee 2011
  observed-to-liability conversion (AF sample case fraction 60,620/1,030,836; HF case fraction ASSUMED, because HERMES case counts were not
  re-read):
  - With an HF case fraction of 0.05, no extra SNP fails.
  - With 0.08 or 0.10, rs113744930 also fails. Dropping it moves IVW from +0.4050 to +0.3893 (SE 0.0566, n 30). This is minor.

### A4.4 Independent check claims checked and found inexact
- "Replace '0' with 'not run (global P >= 0.05)' ... (7 arms)": the count is **6** (A4.2). `presso64_n_outliers_64rule` is NA on exactly
  these 6 arms.
- "four arms with n <= 50 have no asterisk but carry an unstable count or corrected estimate": the count is **five** (A4.3b).
- Every other independent check claim used above was confirmed: the M2 count of 8 arms with 94b set != stable set, M3, the M4 numbers, and the
  MRPRESSO P arithmetic of M1.

### A4.5 Files
- `S_supp_checks_run2.csv` is the byte copy of the Amendment 3 merged CSV, made before this merge (md5 a7b6c3cf1fc70476ce324cee0c5e9199).
- `S_supp_checks.csv` (md5 32c1613929445b4ff603c41617d75776) has 133 rows and 94 columns. The new columns are `presso10k_*` and
  `presso_outlier_test_report`, and all 94b columns are kept. 94c asserts that every run2 cell is unchanged, with one exception:
  `presso64_n_outliers` 0 -> NA on the 30 not-run rows. An independent pandas check found the same, 30 changed cells, all in that column.
  No absolute local path anywhere (0 matches for "C:/", "C:\", "Users/", a user name in the written file).
- `S_supp_checks_run1.csv` and `S_supp_checks_checkpoint_1..5.csv`: the absolute prefix of the independent_build folder was stripped, so
  paths are now relative to independent_build. This was the **only change** to those files; line counts were unchanged.
  - Replacements: run1 25, checkpoint 1-4: 5/10/5/5, checkpoint 5: 0.
  - New md5s: run1 d1cf2e1d796a7d9f02946ac2b8e18057 (was 47d4120ca735108819b96bbce133e9ec); checkpoint_1 2fd90d52...; checkpoint_2 e1a5b6a9...;
    checkpoint_3 6fa3a56d...; checkpoint_4 dbcd1345...; checkpoint_5 unchanged.
  - Consequence: 94b's run-1 md5 guard (47d4120c...) now refuses to re-run 94b. Its outputs are unaffected.
