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
# 96_sbp_unadj_bmi_sbp.R -- SBP-source sensitivity analysis (Paper 4, v4.8), part 4 of 4: R4, BMI -> SBP with source C.
#
# Spec: results/v48/sbp_unadj_PRESPEC.txt (frozen 2026-11-10). R4: BMI -> SBP under C (IVW, MR-Egger, weighted median over the
# 452 strict instruments that C covers), beside source A refitted on the same SNPs and beside the shipped -0.52, as a result.
# Data check (never a gate on the conclusions): an IVW estimate below zero with a CI excluding zero prompts a search for an
# allele, unit or file error. Coverage: C must cover at least 90% of the 452, or the run stops and the join is checked.
# Engines: TwoSampleMR as scripts 63 (IVW: mr_ivw) and 75 (Egger, weighted median, intercept, Q), unchanged; harmonise_data
# action = 2. set.seed(12345) before each mr() call (the weighted-median SE is bootstrapped). CI = b +/- 1.96 SE;
# P = 2 Phi(-|b/SE|) (TwoSampleMR's own P is also kept).
# Known-answer gate: source A on the shipped inputs reproduces results/sbp_strict_mr.csv (strict_nsnp, strict_b, strict_se, 1e-10)
# and results/sbp_strict_pleiotropy.csv (egger_b, egger_intercept, wm_b, Q, 1e-10) for BMI.
# Out: results/v48/sbp_unadj_bmi_sbp.csv; results/v48/sbp_unadj_work/BMI__SBP_C.outcome.tsv (the C outcome rows used).
# Run: Rscript 96_sbp_unadj_bmi_sbp.R
suppressMessages({library(TwoSampleMR)})
BASE <- P4_BASE
INSTR <- file.path(BASE, "data/instruments"); HARM <- file.path(BASE, "data/harmonised")
RES <- file.path(BASE, "results"); V48 <- file.path(RES, "v48"); WORK <- file.path(V48, "sbp_unadj_work")
Sys.setenv(CKM_SPEC_LEDGER = file.path(V48, "logs/spec_provenance_sbp_unadj.jsonl"))
LOGF <- file.path(WORK, "progress.log")
logm <- function(...) { s <- sprintf("[%s] [96] %s", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), paste0(...)); cat(s, "\n")
                        cat(s, "\n", file = LOGF, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("STOP: ", msg); stop("ASSERTION FAILED: ", msg, call. = FALSE) }
OUT <- file.path(V48, "sbp_unadj_bmi_sbp.csv"); OUTC <- file.path(WORK, "BMI__SBP_C.outcome.tsv")
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("96_sbp_unadj_bmi_sbp.R", "results/v48/sbp_unadj_PRESPEC.txt", outputs = c("results/v48/sbp_unadj_bmi_sbp.csv"),
           log = function(l) logm(l))
for (p in c(OUT, OUTC)) stopif(file.exists(p), paste(basename(p), "exists; this script does not overwrite"))
SEED <- 12345L; N_C <- 340159L
logm("=== 96_sbp_unadj_bmi_sbp.R start ===")

fmt_exp <- function(f) format_data(read.delim(f, stringsAsFactors=FALSE), type="exposure",
  snp_col="SNP", beta_col="beta", se_col="se", effect_allele_col="effect_allele",
  other_allele_col="other_allele", eaf_col="eaf", pval_col="pval", samplesize_col="N", phenotype_col="Phenotype")
fmt_out_df <- function(d) format_data(d, type="outcome",
  snp_col="SNP", beta_col="beta", se_col="se", effect_allele_col="effect_allele",
  other_allele_col="other_allele", eaf_col="eaf", pval_col="pval", samplesize_col="N", phenotype_col="Phenotype")
pN <- function(b, se) 2 * pnorm(-abs(b / se))
run_mr <- function(h, label) {
  set.seed(SEED)
  m <- mr(h, method_list = c("mr_ivw", "mr_egger_regression", "mr_weighted_median"))
  pl <- mr_pleiotropy_test(h); q <- mr_heterogeneity(h, method_list = c("mr_ivw"))
  rows <- data.frame(source = label, method = m$method, nsnp = m$nsnp, b = m$b, se = m$se, lo = m$b - 1.96 * m$se,
                     hi = m$b + 1.96 * m$se, p = pN(m$b, m$se), p_twosamplemr = m$pval, stringsAsFactors = FALSE)
  rbind(rows, data.frame(source = label, method = c("MR-Egger intercept", "Cochran Q (IVW)"), nsnp = m$nsnp[1],
                         b = c(pl$egger_intercept, q$Q[1]), se = c(pl$se, NA), lo = c(pl$egger_intercept - 1.96 * pl$se, NA),
                         hi = c(pl$egger_intercept + 1.96 * pl$se, NA), p = c(pN(pl$egger_intercept, pl$se), q$Q_pval[1]),
                         p_twosamplemr = c(pl$pval, q$Q_pval[1]), stringsAsFactors = FALSE))
}

## ---------------- known-answer gate: source A on the shipped inputs
e <- fmt_exp(file.path(INSTR, "BMI.clumped.tsv"))
strictA <- read.delim(file.path(HARM, "BMI__SBP.strict.outcome.tsv"), stringsAsFactors = FALSE)
hA <- harmonise_data(e, fmt_out_df(strictA), action = 2); hA <- hA[hA$mr_keep, ]
kA <- run_mr(hA, "A (shipped inputs)")
s63 <- read.csv(file.path(RES, "sbp_strict_mr.csv"), stringsAsFactors = FALSE); s63 <- s63[s63$exposure == "BMI", ]
s75 <- read.csv(file.path(RES, "sbp_strict_pleiotropy.csv"), stringsAsFactors = FALSE); s75 <- s75[s75$exposure == "BMI", ]
g <- function(meth, col) kA[kA$method == meth, col]
stopif(nrow(s63) != 1 || nrow(s75) != 1, "BMI row missing from the shipped tables")
stopif(nrow(hA) != s63$strict_nsnp, sprintf("A: %d harmonised SNPs, shipped strict_nsnp %d", nrow(hA), s63$strict_nsnp))
stopif(abs(g("Inverse variance weighted", "b") - s63$strict_b) > 1e-10 || abs(g("Inverse variance weighted", "se") - s63$strict_se) > 1e-10,
       "A IVW does not reproduce sbp_strict_mr.csv")
stopif(abs(g("MR Egger", "b") - s75$egger_b) > 1e-10 || abs(g("MR-Egger intercept", "b") - s75$egger_intercept) > 1e-10 ||
       abs(g("Weighted median", "b") - s75$wm_b) > 1e-10 || abs(g("Cochran Q (IVW)", "b") - s75$Q) > 1e-8,
       "A Egger / intercept / weighted median / Q do not reproduce sbp_strict_pleiotropy.csv")
logm(sprintf("[KAT] A on the shipped inputs: %d SNPs, IVW %.6f (SE %.6f), Egger, intercept, weighted median and Q reproduce 63 and 75",
             nrow(hA), g("Inverse variance weighted", "b"), g("Inverse variance weighted", "se")))
S452 <- hA$SNP

## ---------------- source C outcome rows (aligned to the panel A1 by 93)
C <- read.delim(file.path(WORK, "instr_C.tsv"), stringsAsFactors = FALSE, quote = "", colClasses = c(extra = "character"))
C <- C[C$SNP %in% S452, ]
oc <- data.frame(SNP = C$SNP, effect_allele = C$A1, other_allele = C$A2, eaf = C$eaf_A1, beta = C$beta, se = C$se, pval = C$p,
                 N = N_C, Phenotype = "SBP", stringsAsFactors = FALSE)
write.table(oc, OUTC, sep = "\t", quote = FALSE, row.names = FALSE)
hC <- harmonise_data(e, fmt_out_df(oc), action = 2); hC <- hC[hC$mr_keep, ]
cov <- nrow(hC) / length(S452)
logm(sprintf("[coverage] C covers %d of the %d instruments after harmonisation (%.3f); %d C rows at those SNPs", nrow(hC), length(S452), cov, nrow(oc)))
stopif(cov < 0.90, "C covers fewer than 90% of the 452 BMI instruments: check the join")

## ---------------- R4
hA2 <- harmonise_data(e, fmt_out_df(strictA[strictA$SNP %in% hC$SNP, ]), action = 2); hA2 <- hA2[hA2$mr_keep, ]
stopif(!setequal(hA2$SNP, hC$SNP), "A and C are not fitted on the same SNPs")
rA2 <- run_mr(hA2, "A (on the SNPs C covers)"); rC <- run_mr(hC, "C (no BMI adjustment)")
res <- rbind(kA, rA2, rC)
ivC <- rC[rC$method == "Inverse variance weighted", ]
trig <- ivC$b < 0 && ivC$hi < 0
res$datacheck_trigger <- ifelse(res$source == "C (no BMI adjustment)" & res$method == "Inverse variance weighted", trig, NA)
res$shipped_reference <- "BMI -> SBP shipped: -0.52 mmHg per SD (P = 0.041), Table S2"
tmp <- paste0(OUT, ".tmp"); write.csv(res, tmp, row.names = FALSE); file.rename(tmp, OUT)
print(res[, c("source", "method", "nsnp", "b", "lo", "hi", "p")], row.names = FALSE, digits = 4)
logm(sprintf("[R4] C IVW %.4f (%.4f to %.4f), P %.3g over %d SNPs; A on the same SNPs %.4f; data check %s", ivC$b, ivC$lo, ivC$hi, ivC$p,
             ivC$nsnp, rA2$b[rA2$method == "Inverse variance weighted"], if (trig) "TRIGGERED" else "not triggered"))
logm("=== 96 done ===")
