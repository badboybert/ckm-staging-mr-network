# Adiposity-centred causal architecture of cardiovascular–kidney–metabolic traits: a cross-ancestry Mendelian randomization study of coronary disease and heart failure

Analysis code and frozen derived data for the manuscript above (submitted to *Cardiovascular
Diabetology*).

The study estimates all **132** non-self directed relationships among 12
cardiovascular–kidney–metabolic (CKM) traits by summary-data Mendelian randomization,
tests whether the resulting graph is concordant with the American Heart Association CKM staging
order, adjudicates cascade versus common-driver mechanism by multivariable MR and formal mediation,
and evaluates directional portability in two East Asian hospital biobanks and one population cohort.
**58** edges pass the network-wide Bonferroni threshold and
**54**
survive Steiger gating.

## What is and is not here

**Here:** every analysis, figure and table script, and every *derived* file they read — the edge
tables, the null distributions, the mediation and portability outputs, the per-figure source data
shipped as Additional file 4, and the Supplementary Tables workbook. Analysis steps 30 and 30b are not part of this release. Where other scripts would print, tabulate or plot the Taiwan Biobank waist comparator that those steps built and fitted, that code is switched off (`INCLUDE_TWB` in `code/scripts/lib_package.py`); the figure theme (`code/figures/fig_setup.R`) also keeps an unused colour and shape for it. The comparator's values are not reproducible from this release and are not reported.

**Not here: raw GWAS summary statistics.** They are third-party data and are not redistributed.
European statistics are available from their original consortia and the GWAS Catalog under the
accessions listed in the manuscript Methods; the TPMI and KoGES statistics are
available under their respective controlled-access procedures. The upstream extraction and clumping
steps therefore cannot be re-run from this deposit alone, and neither can the steps that read per-SNP
matrices built from those statistics (the multivariable MR fits, including the UK-Biobank-free refit in
steps 80-80b, CAUSE, and the Supplementary Tables workbook build). The display items and the analyses that
read only the derived tables in `code/results` can.

## Layout

```
code/scripts/    the numbered analysis pipeline (01–81) plus the build, QA and gate scripts
                 (the builder that assembled this deposit is not included)
code/figures/    the figure renderers (fig1–fig4 for Figures 1–4; fig5 and fig6 for Supplementary
                 Figures S6–S7; suppfig1–suppfig5; graphical_abstract) and the locked shared theme
code/results/    derived analysis outputs the figures and tables read
source_data/     the per-panel source data shipped with the manuscript as Additional file 4
supplementary_tables/  Supplementary Tables S1–S22 (29 worksheets)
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
Rscript code/figures/fig1.R           # …fig2.R–fig6.R, suppfig1.R, suppfig2.R, suppfig4.R, suppfig5.R
```

Set `CKM_ROOT` as well only if you have obtained the raw summary statistics and intend to re-run the
upstream extraction steps.

## Provenance and checks

Numbers in the manuscript are not typed; they are derived from these files and asserted at build
time. `code/scripts/gate_package.py` runs Gates A–F over the submission package — cross-file
identity, numbers against source, the rendered figure text layers, cross-representation agreement
between every `.md`/`.docx` twin, and the spelling, typography and callout rules. Each gate has been
mutation-tested: an injected defect must make it fail with the message it names. These checks read
the manuscript and the submission package, which are not part of this deposit (and `gate_package.py`
imports shared PDF/prose readers from the authors' toolkit), so they are included for inspection
rather than to be run from a clone.

Labels such as "R10" or "round 7" in some file headers and comments refer to the authors' internal
reviews of the manuscript before submission.

## Citation

Please cite the manuscript. This deposit is archived on Zenodo under the concept DOI
[10.5281/zenodo.22813026](https://doi.org/10.5281/zenodo.22813026), which always resolves to the latest
version; the manuscript cites release v1.2.4. Source: https://github.com/badboybert/ckm-staging-mr-network

## Licence

MIT for the code; CC BY 4.0 for the frozen derived data files in `source_data/`, `code/results/`, `code/figures/data/`, `code/figures/suppfig_data/` and `supplementary_tables/`. See `LICENSE`.
