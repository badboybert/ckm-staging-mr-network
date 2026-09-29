# Provenance helpers

Working scripts outside the numbered pipeline that produced a shipped result. They are deposited because together they produced a result the manuscript reports (the CAD->HF CAUSE fit); they are not steps to re-run in order. The shipped CAD->HF CAUSE fit (`_fix_loo.R`) called cause() without set.seed, so its z-score reproduces to Monte-Carlo precision only; `code/scripts/81_cause_cadhf_seed_spread.R` refits it under five seeds and records the spread. Run order: `_cause_debug.R` (builds and caches the merged inputs), `_fix_loo.R` (fits, under loo 2.4.1), `_seed_cadhf.R` (writes a one-row results/cause_headline.csv seeded with the CAD->HF fit; `code/scripts/15_cause.R` then appends the remaining edges). Run them from this folder with CKM_P4_BASE unset or pointing at `code/`; the first step also needs the raw CAD and HF GWAS, PLINK and the 1000 Genomes European panel under CKM_ROOT, which are not deposited.

- `_cause_debug.R` - CAUSE fit for CAD->HF with the nuisance-parameter and pruning settings used
- `_fix_loo.R` - CAD->HF CAUSE refit used for the shipped object
- `_seed_cadhf.R` - writes a one-row results/cause_headline.csv seeded with the CAD->HF fit from that object; 15_cause.R then appends the remaining edges
