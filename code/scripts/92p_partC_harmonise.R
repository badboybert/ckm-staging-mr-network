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
# Part C (mech1221; exploratory, Supplement): harmonise the shipped European BMI instruments against the
# shipped HF and CAD outcome rows exactly as scripts/06_mr.R:29 (harmonise_data(action = 2) + mr_keep), and
# assert that the IVW reproduces the shipped values (results/forward_local_edges.csv; = mrpresso_all_edges.csv
# "global_only" raw_b) to 1e-6 before writing anything.
# Run: Rscript 92p_partC_harmonise.R
suppressMessages({library(TwoSampleMR)})
BASE <- P4_BASE
INSTR <- file.path(BASE, "data/instruments"); HARM <- file.path(BASE, "data/harmonised")
OUT <- file.path(BASE, "results/v48/mech1221"); dir.create(OUT, showWarnings = FALSE, recursive = TRUE)

# identical to 06_mr.R fmt_exp / fmt_out
fmt <- function(f, type) format_data(read.delim(f, stringsAsFactors = FALSE), type = type,
  snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
  other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", samplesize_col = "N",
  phenotype_col = "Phenotype")

shipped <- read.csv(file.path(BASE, "results/forward_local_edges.csv"), stringsAsFactors = FALSE)
e <- fmt(file.path(INSTR, "BMI.clumped.tsv"), "exposure")
stopifnot(nrow(e) == 521)
for (out in c("HF", "CAD")) {
  o <- fmt(file.path(HARM, paste0("BMI__", out, ".outcome.tsv")), "outcome")
  h <- harmonise_data(e, o, action = 2)
  cat(sprintf("%s: outcome rows %d, harmonised %d, mr_keep %d\n", out, nrow(o), nrow(h), sum(h$mr_keep)))
  hk <- h[h$mr_keep, ]
  m <- mr(hk, method_list = "mr_ivw")
  s <- shipped[shipped$exposure == "BMI" & shipped$outcome == out, ]
  stopifnot(nrow(s) == 1)
  cat(sprintf("%s: IVW b %.9f (shipped %.9f), n %d (shipped %d)\n", out, m$b, s$ivw_b, m$nsnp, s$nsnp))
  stopifnot(abs(m$b - s$ivw_b) < 1e-6, m$nsnp == s$nsnp)
  keep <- h[, c("SNP", "effect_allele.exposure", "other_allele.exposure", "eaf.exposure", "beta.exposure",
                "se.exposure", "beta.outcome", "se.outcome", "eaf.outcome", "palindromic", "ambiguous",
                "mr_keep")]
  write.csv(keep, file.path(OUT, paste0("C_harmonised_", out, ".csv")), row.names = FALSE)
}
cat("IVW reproduction asserted for HF and CAD; wrote C_harmonised_{HF,CAD}.csv\n")
