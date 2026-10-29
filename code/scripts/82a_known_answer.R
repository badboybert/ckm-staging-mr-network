# --- portable roots -----------------------------------------------------------------------------
# Injected by the deposit builder (not in this deposit); see the Python header. Set CKM_P4_BASE to override.
P4_BASE <- Sys.getenv("CKM_P4_BASE")
if (!nzchar(P4_BASE)) {
  .args <- commandArgs(trailingOnly = FALSE)
  .self <- sub("^--file=", "", .args[grep("^--file=", .args)])
  .here <- if (length(.self)) dirname(.self[1]) else "."
  P4_BASE <- normalizePath(file.path(.here, ".."), winslash = "/", mustWork = FALSE)
}
P4_ROOT <- Sys.getenv("CKM_P4_ROOT"); if (!nzchar(P4_ROOT)) P4_ROOT <- dirname(P4_BASE)
CKM_ROOT <- Sys.getenv("CKM_ROOT");   if (!nzchar(CKM_ROOT)) CKM_ROOT <- dirname(P4_ROOT)
SHARED_LIB <- Sys.getenv("CKM_SHARED_LIB")
if (!nzchar(SHARED_LIB)) SHARED_LIB <- file.path(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------
# 82a known-answer check (v4.8 gate G0), R half.
# Univariable BMI -> TPMI HF IVW from the BMI-instrument TPMI rows that 82a_known_answer.py wrote
# (extracted by 82a from the FULL TPMI GWAS), run through the SAME code path as the shipped script 39
# (format_data + harmonise_data(action=2) + mr_ivw). Must reproduce the shipped +0.487 (SE 0.100), 59 SNPs.
# This is the shipped univariable estimate, not a conditional estimate. Run AFTER 82a (matrices are fixed).
suppressMessages(library(TwoSampleMR))
BASE <- P4_BASE
KA   <- file.path(BASE, "data/mvmr_eas/known_answer")
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("82a_known_answer.R", c("results/v48/mvmr_eas_hf_PRESPEC.txt"), outputs = character(), log = function(l) cat(l, "\n", sep = ""))
fmt_exp <- function(f) format_data(read.delim(f, stringsAsFactors=FALSE), type="exposure",
  snp_col="SNP", beta_col="beta", se_col="se", effect_allele_col="effect_allele",
  other_allele_col="other_allele", eaf_col="eaf", pval_col="pval", samplesize_col="N", phenotype_col="Phenotype")
fmt_out <- function(f) format_data(read.delim(f, stringsAsFactors=FALSE), type="outcome",
  snp_col="SNP", beta_col="beta", se_col="se", effect_allele_col="effect_allele",
  other_allele_col="other_allele", eaf_col="eaf", pval_col="pval", phenotype_col="Phenotype")
run <- function(outf) {
  e <- fmt_exp(file.path(BASE, "data/instruments/BMI.eas.clumped.tsv"))
  o <- fmt_out(outf)
  h <- harmonise_data(e, o, action=2); h <- h[h$mr_keep, ]
  m <- mr(h, method_list="mr_ivw")
  het <- mr_heterogeneity(h, method_list="mr_ivw")
  list(h=h, nsnp=m$nsnp, b=m$b, se=m$se, Q=het$Q)
}
mine <- run(file.path(KA, "BBJ_BMI__TPMI_HF.mine.tsv"))
ship <- run(file.path(BASE, "data/harmonised_crosscohort/BBJ_BMI__TPMI_HF.outcome.tsv"))
csv  <- read.csv(file.path(BASE, "results/network_crosscohort_bbj_tpmi.csv"), stringsAsFactors=FALSE)
row  <- csv[csv$exposure=="BMI" & csv$outcome=="HF", ]
stopifnot(nrow(row) == 1)
cat(sprintf("shipped CSV   : nsnp=%d b=%.6f se=%.6f Q=%.4f\n", row$nsnp, row$ivw_b, row$ivw_se, row$Q))
cat(sprintf("shipped rows  : nsnp=%d b=%.6f se=%.6f Q=%.4f\n", ship$nsnp, ship$b, ship$se, ship$Q))
cat(sprintf("82a rows      : nsnp=%d b=%.6f se=%.6f Q=%.4f\n", mine$nsnp, mine$b, mine$se, mine$Q))
stopifnot(mine$nsnp == row$nsnp, abs(mine$b - row$ivw_b) < 1e-9, abs(mine$se - row$ivw_se) < 1e-9,
          abs(ship$b - row$ivw_b) < 1e-9)
cat("KNOWN-ANSWER PASS: BMI -> TPMI HF reproduced from the 82a extraction (", mine$nsnp, "SNPs ).\n")
hh <- mine$h
write.table(data.frame(SNP=hh$SNP, bx=hh$beta.exposure, sx=hh$se.exposure, by=hh$beta.outcome, sy=hh$se.outcome),
            file.path(KA, "R_harmonised_bmi_tpmi.tsv"), sep="\t", quote=FALSE, row.names=FALSE)
