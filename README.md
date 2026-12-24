# Pathways linking body mass index to heart failure beyond coronary disease in European and East Asian populations: a multivariable Mendelian randomisation study

Analysis code and frozen derived data for the manuscript above, prepared for *eBioMedicine*.

The study estimates how much of the genetic association of body mass index (BMI) with heart failure (HF) is carried by
coronary artery disease, atrial fibrillation, type 2 diabetes and kidney function in European and East Asian populations,
by multivariable Mendelian randomisation with product-of-coefficients mediation for route shares (see "The pathway models"
below). The supporting analyses estimate all **132** non-self directed relationships among 12
cardiovascular–kidney–metabolic (CKM) traits by summary-data Mendelian randomisation,
test whether the resulting graph is concordant with the American Heart Association CKM staging
order, estimate each upstream exposure's association conditional on the other modelled traits by
multivariable MR, with formal mediation analysis,
and evaluate directional portability in two East Asian hospital biobanks and one population cohort.
**58** edges pass the network-wide Bonferroni threshold and
**54**
survive Steiger gating.

## What is and is not here

**Here:** every analysis, figure and table script, and every *derived* file they read — the edge
tables, the null distributions, the mediation and portability outputs, the per-panel source data
(`source_data/`, listed in its `SOURCE_DATA_MANIFEST.md`), and the Supplementary Tables workbook. Analysis steps 30 and 30b are not part of this release. Where other scripts would print, tabulate or plot the Taiwan Biobank waist comparator that those steps built and fitted, that code is switched off (`INCLUDE_TWB` in `code/scripts/lib_package.py`); the figure theme (`code/figures/fig_setup.R`) also keeps an unused colour and shape for it. The comparator's values are not reproducible from this release and are not reported.

**Not here: raw GWAS summary statistics.** They are third-party data and are not redistributed.
European statistics are available from their original consortia and the GWAS Catalog under the
accessions listed in the manuscript Methods; the TPMI and KoGES statistics are
available under their respective controlled-access procedures. The upstream extraction and clumping
steps therefore cannot be re-run from this deposit alone, and neither can the steps that read per-SNP
matrices built from those statistics (the multivariable MR fits, including the UK-Biobank-free refit in
steps 80-80b and the SBP-source refits in steps 93-97, CAUSE, and the Supplementary Tables workbook build). The display items and the analyses that
read only the derived tables in `code/results` can.

## Layout

```
code/scripts/    the numbered analysis pipeline (01–99) plus the build, QA and gate scripts
                 (the builder that assembled this deposit is not included)
code/figures/    the figure renderers (fig1–fig4 for Figures 1–4; fig_pathways for Figure 5; fig5 and
                 fig6 for Supplementary Figures S6–S7; suppfig1–suppfig5 and suppfig8–suppfig10 for
                 Supplementary Figures S1–S5 and S8–S10; graphical_abstract, drawn for an earlier
                 submission and not part of the eBioMedicine manuscript), the scripts that prepare their panel data
                 (prep_*.py and suppfig6_staging_null.py) and the locked shared theme
code/results/    derived analysis outputs the figures and tables read
source_data/     the per-panel source data of the figures and tables (see SOURCE_DATA_MANIFEST.md)
supplementary_tables/  Supplementary Tables S1–S26 (35 worksheets)
renv.lock        pinned R package versions
```

## Running it

Paths resolve from the environment, falling back to each script's own location, so no configuration
is needed to regenerate the display items — with two exceptions: `suppfig3.R` re-harmonises per-SNP
instrument and outcome files (`data/instruments`, `data/harmonised`) that are GWAS extracts and are
not redistributed, and `graphical_abstract.R` checks its printed value against the manuscript
abstract, which is not part of this deposit:

```bash
export CKM_P4_BASE="$(pwd)/code"      # Windows: set CKM_P4_BASE=%CD%\code
pip install -r requirements.txt
Rscript -e 'renv::restore()'          # or install the packages in R_packages.txt
Rscript code/figures/fig1.R           # …fig2.R–fig6.R, suppfig1.R, suppfig2.R, suppfig4.R, suppfig5.R, suppfig8.R–suppfig10.R
python code/figures/prep_fig_pathways.py && Rscript code/figures/fig_pathways.R   # Figure 5
```

Set `CKM_ROOT` as well only if you intend to re-run the upstream analysis steps, which start from the raw summary
statistics. The steps written before the portable roots (the scripts that name `paper 4/independent_build`, directly or
through `lib_formats.py`, `lib_formats_eas.py` or `lib_mvmr_eas.py`) read and write
their working folder as `paper 4/independent_build/` under `CKM_ROOT` rather than as `code/`, and some of them read inputs
from other folders under `CKM_ROOT` that are not in this deposit (for example the 1000 Genomes European reference panel,
`paper 6/analysis/g1000_eur/`). To run them from a clone, make that working folder a link to `code/`, so that every step
reads and writes the same files:

```bash
mkdir -p "ckm/paper 4" && ln -s "$(pwd)/code" "ckm/paper 4/independent_build"
export CKM_ROOT="$(pwd)/ckm"
```

On Windows, make a junction from `cmd` instead: by default, Git Bash's `ln -s` copies the folder rather than linking it, and
the steps would then write into the copy.

```bat
mkdir "ckm\paper 4"
mklink /J "ckm\paper 4\independent_build" "%CD%\code"
set CKM_ROOT=%CD%\ckm
```

## The East Asian conditional model: plan, deviations and results for the prespecified criteria

The multivariable model of heart failure in TPMI on Biobank Japan BMI, Biobank Japan CAD and AGEN T2D was specified in a dated file (20 October 2026) before its conditional estimates were computed, after the univariable East Asian estimates and the conditional instrument strengths under candidate clumping rules were known,
and its KoGES addendum was written after the primary result was known but before any KoGES BMI–heart-failure estimate was computed (21 October 2026). The records below ship exactly as written; they are
append-only, so the hashes let a reader confirm that the deposited files are the ones described here.

- `code/results/v48/mvmr_eas_hf_PRESPEC.txt` (sha256 `4eba8fa804bccf9bb665f3cd9d5649e87ec64214627abd66748cd9bdb3e10dc9`): the prespecification of the East Asian conditional model (estimand, instruments, prespecified criteria, rules for describing the result), written before any conditional estimate was computed, after the univariable East Asian estimates and the conditional instrument strengths under candidate clumping rules were known.
- `code/results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt` (sha256 `bc94a6b82bf4358397c0d7e41525560ed57ac6d03e3a04e218e93712d71c8343`): its addendum: the same model with BMI instrumented in the population-based KoGES GWAS, written before any KoGES BMI–heart-failure estimate was computed.
- `code/results/v48/mvmr_eas_hf_DEVIATIONS.txt` (sha256 `beb222f588d28c9c7d14d53d207d4df71b07e19fffbcf5702e71ac0990461bcd`): the dated log of clarifications and deviations, one of which (the truncation correction of the sampling correlation between exposures) was fixed before the fit.
- `code/results/v48/mvmr_eas_hf_gates.json` (sha256 `c17a18fc6a39ff2fc82a8f3816c10c17edcf036f3a5af2824719ad3ac48c5eb7`): the results for the prespecified criteria of the primary and supportive fits: instrument counts, the conditional-instrument-strength and precision criteria, the estimated correlation, and the outcome of each interpretation rule.
- `code/results/v48/mvmr_koges_hf_gates.json` (sha256 `7cde2bbe53d5a3f39bce12f14c273d82a79df8ece761cac28224aa76d5a5515c`): the same records for the KoGES fits.

Two post hoc analyses were added on 15 December 2026; they are not part of the plan above:

- `code/results/v48/mvmr_hf_pool_refit.csv` (sha256 `17f3e83ca6ec305662ca7602dbbfb18565be98aacff720f707f2651f3d794c03`): the output of code/scripts/98_hf_instrument_pool_refit.R (Supplementary Table S3c); the script and code/scripts/lib_refit_numbers.py read the clumped instrument lists and the MVMR input tables (data/instruments/, data/mvmr/), which are built from the source GWAS by the deposited extraction steps and are not deposited themselves.
- `code/results/v48/hf_pool_refit_SPEC.txt` (sha256 `0f3a218614a8b747bdf1159083e0d9a5b1f4eced8e0cbd89875d49acbbd016c5`): its spec note, written after the analysis was first run (the deposited copy differs from the source note only in the wording of its date line).
- `code/results/v48/cause_verdict_threeway_SPEC.txt` (sha256 `11741cf05016fa0bfa04d4f909aebc685dd7e35e582f71f76e097e4a0f578252`): the spec note of code/scripts/99_cause_verdict_threeway.py, which relabels two CAUSE verdicts without re-running CAUSE (the deposited copy differs from the source note only in the wording of its date line).

## The SBP-source sensitivity analysis: plan, deviations, outputs and run ledger

The CAD and stroke multivariable models were refitted with SNP–SBP associations from three sources (Supplementary Methods 13
and Supplementary Results 2): A, the BMI-adjusted European statistics of the main analysis; B, a BMI-adjusted UK Biobank GWAS
(Xu et al. 2024); and C, the Neale Lab round 2 UK Biobank GWAS of field 4080, without BMI adjustment. All three are public.
Source A is fetched by `code/scripts/02_download.sh`, and B and C by `code/scripts/02d_download_sbp_unadj.sh`, which checks each file's
exact size, the published md5 where there is one, and gzip integrity. Steps 93-97 then run in order. Besides the
derived files under `code/data/` that the upstream steps write (not redistributed; see "Running it"), they read files that are
not in this deposit. Step 93 reads the variant file of the 1000 Genomes European reference panel
(`paper 6/analysis/g1000_eur/g1000_eur.bim` under `CKM_ROOT`). Steps 93 and 94 read the null-variant files that
`code/scripts/17n_null_corr_eur.py` writes (`code/results/v48/eur_nullcorr/`), and step 94 checks its source-A matrix against
that script's `code/results/v48/eur_null_corr_matrices.csv`. That script and step 13a, which writes the model files
`code/data/mvmr/model_*.tsv` that steps 93 and 95 read, are among the steps that use the working folder under
`CKM_ROOT` (see "Running it"): with that folder linked to `code/`, their outputs land where steps 93-95 read them.
Use that layout to re-run them, because they also read their inputs from that folder. Because step 94 loads `17n_null_corr_eur.py` to reuse two of
its functions, a run of step 94 creates the folder `eur_nullcorr/` under that working folder if it is absent. Step 95 also reads `code/results/v48/condF_v48.csv`, the conditional F-statistics that step 17b writes there; this
deposit ships that file there (Figure 5's preparation step also reads it), identical to the copy `source_data/condF_v48.csv`,
so a re-run of step 95 needs no copy.

Steps 94-97 refuse to overwrite an output that exists. Before re-running them, move aside the deposited result files
listed below, except the plan (`sbp_unadj_PRESPEC.txt`), which every step reads, and the deviations log (`sbp_unadj_DEVIATIONS.txt`). Step 96
also refuses while its working file `code/results/v48/sbp_unadj_work/BMI__SBP_C.outcome.tsv`, written by its first run, exists; move
that aside too.
`95_sbp_unadj_models.R` resumes its bootstraps from checkpoints (`boot_*.rds` in `code/results/v48/sbp_unadj_work/`) without
checking that they came from the current inputs, so delete those files before any re-run of that step; the same folder holds
the outputs of step 93, which steps 94-97 read.

The plan was frozen on 10 November 2026, before associations at the target SNPs were examined or the models fitted; later
clarifications are logged in the deviations file. The deposited plan differs from the frozen file in four places in its
opening status note, where a local file path and the name of the tool used for the plan's audits are replaced by neutral
wording; its design, estimands and rules are unchanged. The frozen file's sha256, which the run ledger records for every run,
is `75c71a4875e1b8f20d16850766c0dabc28ce4b75070376a42afbc9eb1f91afde`; the hash listed below is that of the deposited copy. The deviations log's deposited copy likewise
differs from the source log in 19 places, where the paths of working scripts and of a download log that are not
deposited, and the labels of working check steps, findings and a decision option, are replaced by neutral wording, and in
one place, where a script's path is corrected to where it lies under `code/`; its dated entries are otherwise unchanged. The other
files ship exactly as written.

The run ledger is the record of the original runs, not an input. The steps write their ledger to `code/results/v48/logs/spec_provenance_sbp_unadj.jsonl`, so
a re-run starts a new ledger there, which records the deposited plan's sha256. Do not copy the shipped ledger to that path:
it records the frozen file's sha256, and every step would refuse to run (SPEC-EDITED), because the deposited plan differs
from the frozen file.

- `code/results/v48/sbp_unadj_PRESPEC.txt` (sha256 `01638880a6f5584446973179dc1fa4369cc18a330253033b1bbfa73f716d976f`): the analysis plan (the deposited copy differs from the frozen file only as stated above).
- `code/results/v48/sbp_unadj_DEVIATIONS.txt` (sha256 `436fd1c2a6d5bbcdc522083a8975661dd4fe82e71f06ddd1b841f27e036f3d7d`): the dated, append-only log of clarifications and deviations after the plan was frozen (the deposited copy differs from the source log only as stated above).
- `code/results/v48/sbp_unadj_screen.csv` (sha256 `a2666811edb35f2fdd85cbbeb8e37d6720d608ee13089dc1770c57fcb6d0af34`): the checks made on each source before any model was fitted (rows lost, identity, scale, sign agreement and allele frequencies), each with its prespecified rule and result.
- `code/results/v48/sbp_unadj_sets.csv` (sha256 `53613cb0a0eb01283294d2105e21c9666ec4b5ca3765e3aed5eaec0d3b0f1833`): the variant set each comparison was fitted on, with its size and its coverage of the model's instruments.
- `code/results/v48/sbp_unadj_null_corr_matrices.csv` (sha256 `6a17a08e95b6a5eaf99a6be1ff987b3fcfe703b669716a3f3c3c8565b3413491`): the correlation between exposures estimated from null variants, with each source's SBP statistics.
- `code/results/v48/sbp_unadj_null_corr_pairs.csv` (sha256 `4408056787170946c4657dd178eb71d5af31b71abfd159eab6c7163ce9ae66f0`): the inputs of those matrices: for each pair, the number of null variants used, the estimate and the fitted standard deviations.
- `code/results/v48/sbp_unadj_fits.csv` (sha256 `6f1bfc15245163d9ba9ea1cf7aba634405b830773598f0a34cb038fa47eea6bd`): the multivariable fits for each model, variant set and source: coefficients, conditional F-statistics and heterogeneity.
- `code/results/v48/sbp_unadj_shift.csv` (sha256 `bdd6741fed28a4067a9b810ebd53c9d7a7249302d6c0c681d12c0c4776d712fa`): the reported quantity: the change in BMI's coefficient between sources, with its bootstrap interval.
- `code/results/v48/sbp_unadj_cases.csv` (sha256 `474063f74e9afe93977d843bdc9a2753dc1242c3c1b313f798e04df8c9d867c8`): for each model, the reporting case its conditional F-statistics select, and the estimates that case reports.
- `code/results/v48/sbp_unadj_alpha.csv` (sha256 `ec9ade736cc9518ff378c2d297c14a52d1212333caec8a473dbd4eaedd730b27`): the model-based diagnostic of the BMI-associated component of the difference between SBP sources, with its model-based resampling interval.
- `code/results/v48/sbp_unadj_egger_qhet.csv` (sha256 `dff8cb85f33d3fae6df6761521171f0dd68a55778779bf54bdc82bc5da30b9c8`): the robust estimators, MVMR-Egger and Q-minimisation, for each model on the full variant set with source A and on the A&C set with sources A and C.
- `code/results/v48/sbp_unadj_models_summary.txt` (sha256 `f43dd347ab44b4b677380803c6ad7745b17388b57676e4e092cbb054a714c8e4`): the printed summary of the model step.
- `code/results/v48/sbp_unadj_bmi_sbp.csv` (sha256 `da4aa490103c3b75fbd7b4b4d6f772262541a8b75862f2e0a3a2d50ca4bad70c`): the BMI→SBP estimates with source C beside source A (inverse-variance weighted, MR-Egger and weighted median).
- `code/results/v48/sbp_unadj_null_rate.csv` (sha256 `d8778f59065d316636a562cd64f3cebe30fbec913c59b092d7bc98e0f7bc49d1`): the share of missing values in every column of each source's extracted instrument file.
- `code/results/v48/spec_provenance_sbp_unadj.jsonl` (sha256 `bf4340f1ce2df19901784a62d7c738385dc8e684c959bdd2baaa2a2e0aadd1e4`): the run ledger: one line per run of a step that passed the plan check, including a run that then stopped because an output existed, with the time of the run and the size and sha256 of the plan it read.

## The pathway models: plan, deviations, scripts and outputs

The pathway models (Figure 5; Supplementary Tables S24-S26) were specified after the primary European and East Asian
results were known. The plan was fixed on 21 December 2026, before any new model was fitted, and every departure from it is
recorded with its date in the deviations log: `code/results/v48/mech1221_PRESPEC.txt` and
`code/results/v48/mech1221_DEVIATIONS.txt`. In these two records and in `code/results/v48/mech1221/S_supp_checks.md` the
deposited copies replace working labels (of check steps, design notes and the people who ran them) by neutral wording
("independent check", "the analysis", "design") and the names and paths of working notes by "working notes (not
deposited)"; their dated entries are otherwise unchanged. The plan was pinned on 2026-12-21 with
sha256 `a2bf04dc1f736808499d1062ff7bbe46bd4977cf5b9f3d2469b90a088663918e`. The deposited copy differs from it in wording only, so its sha256 is `4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8`, and the
deposited scripts that check the plan (`90a_mech_eas_extract.py`, `90b_mech_eas.R`, `90c_mech_eas_shares.py`, `91a_partB_extract.py`, `91b_partB_gate.R`, `92m_a_mech_eur_extract.py`, `92m_b_mech_eur.R`, `92m_c_mech_eur_shares.py`, `92p_partC_ratios.py`) pin that value instead; the
working scripts pin the original. The substitutions in the deposited plan (the original wording is not reproduced):

- "working notes (not deposited)" (1 place): replaces a path or file name of working notes
- "An independent check examines" (1 place): replaces the label of a check step
- "independent" (1 place): replaces the name of the checking tool
- "the analysis" (1 place): replaces the label of the working session
- "Additional items" (1 place): replaces a heading naming review items

The outputs
are in `code/results/v48/mech1221/`. The scripts, in `code/scripts/`, in run order:

- `90a_mech_eas_extract.py`: the East Asian model of HF on BMI, CAD, T2D, SBP, eGFR and AF: instrument pool, complete-case
  matrices and sampling correlations.
- `90b_mech_eas.R`: conditional instrument strength of the East Asian model, then its fit.
- `90c_mech_eas_shares.py`: the East Asian report on the prespecified criteria and the mediator shares (`A_EAS_gates.md`,
  `A_EAS_shares.csv`, `A_EAS_results.md`).
- `90d_fstat_sanderson.py`: conditional F-statistics by the Sanderson, Spiller and Bowden (2021) formula for every model
  (`A_EAS_gates_sanderson.csv`, `A_EAS_shares_sanderson.csv`), with the package-convention values kept beside them.
- `91a_partB_extract.py`, `91b_partB_gate.R`: the go/no-go check of left-ventricular volume traits in the European model
  (`B_gate.csv`, `B_gate.json`).
- `92m_a_mech_eur_extract.py`, `92m_b_mech_eur.R`, `92m_c_mech_eur_shares.py`: the European mediator model: extraction,
  conditional strength and fit, the report on the criteria and the shares (`A_EUR_*`).
- `92m_d_qmin_refit.py`: a converged refit of the Q-minimisation sign check for both models (`QMIN_refit.csv`).
- `92p_partC_harmonise.R`, `92p_partC_ratios.py`: the exploratory variant-level comparison of the BMI-HF and BMI-CAD ratios
  (`C_*`; `C_variants.csv`, `C_dropped_snps.csv` and `S_hfaf_filter_snps.csv` hold per-variant rows from the public
  European GWAS).
- `94a_supp_checks.R`, `94b_presso_rerun.R`, `94c_presso_10k.R`, `94d_label_fixes.py`: the supplementary checks (weighted
  median, MR-PRESSO, bidirectional BMI-AF and BMI-SBP, HF-AF) (`S_*`).
- `build_supp_tables_mech.py`: appends Supplementary Tables S24-S26 to the workbook.

The extraction steps read summary statistics that are not redistributed, and their intermediate matrices are not deposited,
so the steps up to each fit need the source files. Figure 5 is drawn in two steps: `code/figures/prep_fig_pathways.py`
reads the `mech1221` tables and writes the panel table `code/figures/data/fig_pathways.tsv`, which is not deposited (no
`.tsv` file is); then `code/figures/fig_pathways.R` draws the figure from it. Run the preparation step first. It checks the
CAD share it draws against the authors' manifest of reported numbers and the number of valid correlation patterns against
the Methods; neither source is in this deposit, so the deposited copy reads those values from
`code/figures/data/fig_pathways_facts.json`, which holds only them, and the checks run unchanged.

## Provenance and checks

Numbers in the manuscript are not typed; they are derived from these files and asserted at build
time. `code/scripts/gate_package.py` runs Gates A–F over the submission package — cross-file
identity, numbers against source, the rendered figure text layers, cross-representation agreement
between every `.md`/`.docx` twin, and the spelling, typography and callout rules. Each gate has been
mutation-tested: an injected defect must make it fail with the message it names. These checks read
the manuscript and the submission package, which are not part of this deposit (and `gate_package.py`
imports shared PDF/prose readers from the authors' toolkit), so they are included for inspection
rather than to be run from a clone. The same holds for the eBioMedicine package: `code/scripts/gate_ebiom.py` runs the
manuscript-level gates EB-1 to EB-33, with its mutation ladder `gate_ebiom_mutations.py`, and
`code/scripts/gate_package_ebiom.py` runs the package-level gates GP-1 to GP-17 (copy map, folder inventory, appendix
PDF, README and privacy) over the package that `build_package_ebiom.py` and `build_appendix_pdf.py` assemble.

Labels such as "R10" or "round 7" in some file headers and comments refer to the authors' revision
rounds of the manuscript before submission.

## Citation

Please cite the manuscript. This deposit is archived on Zenodo under the concept DOI
[10.5281/zenodo.22813026](https://doi.org/10.5281/zenodo.22813026), which always resolves to the latest
version; the manuscript cites release v1.3. Source: https://github.com/badboybert/ckm-staging-mr-network

## Licence

MIT for the code; CC BY 4.0 for the frozen derived data files in `source_data/`, `code/results/`, `code/figures/data/`, `code/figures/suppfig_data/` and `supplementary_tables/`. See `LICENSE`.
