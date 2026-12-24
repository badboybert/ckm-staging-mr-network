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
## 94b_presso_rerun.R -- mech1221 step S, rerun (Amendment 3).
## (1) MR-PRESSO on all 26 arms of S_supp_checks_run1.csv under the SHIPPED settings of 64_mrpresso_all.R,
## (2) post hoc HF -> AF (EUR) contamination filter, (3) merge into S_supp_checks.csv with relative paths and labels.
##
## SETTINGS FIXED BEFORE ANY RESULT (re-derived from scripts/64_mrpresso_all.R, lines "NB <- 1000", "FULL_MAX <- 130",
## and its mr_presso() call):
##   MRPRESSO::mr_presso(BetaOutcome="by", BetaExposure="bx", SdOutcome="sy", SdExposure="sx", data=dfp,
##     OUTLIERtest = (n <= 130), DISTORTIONtest = (n <= 130), NbDistribution = 1000, SignifThreshold = 0.05, seed = 42)
##   n <= 130 : full (global + outlier + distortion); n > 130 : global test only.
##   No wall clock, no timing run, no projection. "<x" P strings are parsed as 64 does (.numP: x/2, flagged censored).
##   Outlier count: numeric `Outliers Indices` of the Distortion Test (0 when MR-PRESSO returns a character / NULL);
##   64's literal rule (length of that field) is also recorded as n_outliers_64rule.
##   Instruments: the 26 arms are rebuilt by EVALUATING 94a's own arm-construction block (inputs..estimators) verbatim,
##   and each arm's n is asserted equal to run 1's n_variants.
## HF -> AF FILTER RULE (fixed before any result): drop an HF instrument if Nielsen 2018 P < 5e-8 OR Steiger fails
##   (r2 = z^2/(z^2+N); fail if r2_AF > r2_HF). N_HF = per-SNP N column of data/instruments/HF.clumped.tsv;
##   N_AF = 1,030,836 (60,620 cases + 970,216 controls, Nielsen 2018, PMID 30061737). Report IVW / WM / Egger.
##
## usage: Rscript 94b_presso_rerun.R shard <k> <K>  |  hfaf  |  merge
## Writes only results/v48/mech1221/S_presso_rerun*, S_hfaf_filter*, S_supp_checks.csv (run 1 kept as S_supp_checks_run1.csv).
suppressPackageStartupMessages({ library(TwoSampleMR); library(MRPRESSO); library(data.table); library(jsonlite); library(digest) })
IB  <- P4_BASE
RES <- file.path(IB, "results/v48/mech1221"); DAT <- file.path(IB, "data")
ARGS <- commandArgs(trailingOnly = TRUE)
LOG <- file.path(RES, "S_presso_rerun.log")
RUN1 <- file.path(RES, "S_supp_checks_run1.csv"); OUT <- file.path(RES, "S_supp_checks.csv")
NIEL_CACHE <- file.path(RES, "S_nielsen_at_HF_rows.tsv")
logm <- function(...) { s <- paste0(format(Sys.time(), "%Y-%m-%d %H:%M:%S"), " [", paste(ARGS, collapse = " "), "] ", paste0(...)); cat(s, "\n"); cat(s, "\n", file = LOG, append = TRUE); flush.console() }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("STOP: ", msg); stop(msg, call. = FALSE) }
md5 <- function(f) digest(file = f, algo = "md5")
rel <- function(f) sub(paste0(IB, "/"), "", f, fixed = TRUE)
stopif(!file.exists(RUN1), "S_supp_checks_run1.csv missing (copy of the first-run CSV)")
stopif(md5(RUN1) != "47d4120ca735108819b96bbce133e9ec", "S_supp_checks_run1.csv md5 differs from the first-run CSV")
logm("[START] 94b; TwoSampleMR ", as.character(packageVersion("TwoSampleMR")), ", MRPRESSO ", as.character(packageVersion("MRPRESSO")))

## ---------------------------------------------------------------- rebuild arms with 94a's own code
Z <- qnorm(0.975); WM_SEED <- 12345L; WM_NBOOT <- 1000L; PR_SEED <- 42L; PR_MAXMIN <- 20
F94A <- file.path(IB, "scripts/94a_supp_checks.R"); src <- readLines(F94A)
a <- grep("^## -+ inputs", src); b <- grep("^## -+ known-answer gate", src)
stopif(length(a) != 1 || length(b) != 1 || b <= a, "cannot locate 94a arm-construction block")
stopif(!file.exists(NIEL_CACHE), "Nielsen cache missing; 94a block would rescan")
logm(sprintf("[ARMS] eval 94a lines %d-%d (94a md5 %s)", a, b - 1, md5(F94A)))
eval(parse(text = src[a:(b - 1)]))
ids <- vapply(ARMS, `[[`, "", "id"); nn <- vapply(ARMS, function(A) length(A$x), 1L)
R1 <- fread(RUN1)
n1 <- R1[, .(n = unique(n_variants)), by = arm_id]
stopif(nrow(n1) != 26 || !setequal(n1$arm_id, ids), "arm ids differ from run 1")
stopif(any(n1$n[match(ids, n1$arm_id)] != nn), "n per arm differs from run 1")
for (A in ARMS) { iv <- mr_ivw(A$x, A$y, A$sx, A$sy); r <- R1[arm_id == A$id & method == "IVW (MRE, phi floor 1)"]
  stopif(nrow(r) != 1 || abs(iv$b - r$beta) > 1e-10, paste("IVW differs from run 1:", A$id)) }
logm("[ARMS] 26 arms rebuilt; n and IVW b equal run 1 for every arm")

.numP <- function(v) { v <- trimws(as.character(v)); out <- suppressWarnings(as.numeric(v))
  cens <- !is.na(v) & grepl("^<", v); out[cens] <- suppressWarnings(as.numeric(sub("^<", "", v[cens]))) / 2; out }

NB <- 1000L; FULL_MAX <- 130L
run64 <- function(A) {
  n <- length(A$x); full <- n <= FULL_MAX
  dfp <- data.frame(by = A$y, bx = A$x, sy = A$sy, sx = A$sx)
  t0 <- proc.time()[["elapsed"]]
  pr <- tryCatch({ invisible(capture.output(r <- mr_presso(BetaOutcome = "by", BetaExposure = "bx", SdOutcome = "sy", SdExposure = "sx",
          data = dfp, OUTLIERtest = full, DISTORTIONtest = full, NbDistribution = NB, SignifThreshold = 0.05, seed = 42))); r },
          error = function(z) conditionMessage(z))
  el <- proc.time()[["elapsed"]] - t0
  base <- data.table(arm_id = A$id, n_variants = n, presso64_tier = if (full) "full" else "global_only", presso64_NbDistribution = NB,
    presso64_seed = 42L, presso64_SignifThreshold = 0.05, presso64_raw_b = NA_real_, presso64_raw_se = NA_real_, presso64_raw_p = NA_real_,
    presso64_corrected_b = NA_real_, presso64_corrected_se = NA_real_, presso64_corrected_p = NA_real_, presso64_global_rssobs = NA_real_,
    presso64_global_p_str = NA_character_, presso64_global_p_num = NA_real_, presso64_global_p_censored = NA,
    presso64_n_outliers = NA_integer_, presso64_n_outliers_64rule = NA_integer_, presso64_outlier_snps = NA_character_,
    presso64_distortion_p_str = NA_character_, presso64_distortion_p_num = NA_real_, presso64_status = NA_character_, presso64_elapsed_s = round(el, 1))
  if (is.character(pr)) { base$presso64_status <- paste0("error: ", pr); return(base) }
  mm <- pr$`Main MR results`
  gv <- function(k, c) { v <- mm[mm$`MR Analysis` == k, c]; if (length(v)) suppressWarnings(as.numeric(v[1])) else NA_real_ }
  base$presso64_raw_b <- gv("Raw", "Causal Estimate"); base$presso64_raw_se <- gv("Raw", "Sd"); base$presso64_raw_p <- gv("Raw", "P-value")
  base$presso64_corrected_b <- gv("Outlier-corrected", "Causal Estimate"); base$presso64_corrected_se <- gv("Outlier-corrected", "Sd")
  base$presso64_corrected_p <- gv("Outlier-corrected", "P-value")
  gt <- pr$`MR-PRESSO results`$`Global Test`
  base$presso64_global_rssobs <- gt$RSSobs; base$presso64_global_p_str <- as.character(gt$Pvalue)
  base$presso64_global_p_num <- .numP(gt$Pvalue); base$presso64_global_p_censored <- grepl("^<", trimws(as.character(gt$Pvalue)))
  if (full) {
    dt <- pr$`MR-PRESSO results`$`Distortion Test`; oi <- dt$`Outliers Indices`
    base$presso64_n_outliers_64rule <- if (is.null(oi)) NA_integer_ else length(oi)
    ok <- !is.null(oi) && is.numeric(oi)
    base$presso64_n_outliers <- if (ok) length(oi) else 0L
    if (ok) base$presso64_outlier_snps <- paste(A$snp[oi], collapse = ";")
    if (!is.null(dt$Pvalue)) { base$presso64_distortion_p_str <- as.character(dt$Pvalue); base$presso64_distortion_p_num <- .numP(dt$Pvalue) }
  }
  base$presso64_status <- "run"
  base
}

## ---------------------------------------------------------------- shard mode
if (length(ARGS) == 3 && ARGS[1] == "shard") {
  SK <- as.integer(ARGS[2]); SKK <- as.integer(ARGS[3]); stopif(SKK > 4, "at most 4 parallel processes")
  CK <- file.path(RES, sprintf("S_presso_rerun_checkpoint_%d.csv", SK))
  ord <- order(-nn, ids); mine <- ord[(seq_along(ord) - 1) %% SKK + 1 == SK]
  allck <- list.files(RES, "^S_presso_rerun_checkpoint_\\d+\\.csv$", full.names = TRUE)
  done <- unique(unlist(lapply(allck, function(f) fread(f)$arm_id)))
  logm(sprintf("[RUN] shard %d/%d: %d arms (%s); %d arm(s) already checkpointed in any shard", SK, SKK, length(mine),
               paste(ids[mine], collapse = ", "), length(done)))
  for (i in mine) { A <- ARMS[[i]]
    if (A$id %in% done) { logm("  skip ", A$id, " (checkpointed)"); next }
    logm(sprintf("  arm %s: n %d, tier %s", A$id, nn[i], if (nn[i] <= FULL_MAX) "full" else "global_only"))
    R <- run64(A); fwrite(R, CK, append = file.exists(CK))
    logm(sprintf("  done %s: %s; global P %s; outliers %s; raw %+.4f; corrected %s (%.0f s)", A$id, R$presso64_status, R$presso64_global_p_str,
                 as.character(R$presso64_n_outliers), R$presso64_raw_b,
                 if (is.na(R$presso64_corrected_b)) "NA" else sprintf("%+.4f", R$presso64_corrected_b), R$presso64_elapsed_s))
  }
  logm("[SHARD DONE] ", SK, "/", SKK); quit(save = "no")
}

## ---------------------------------------------------------------- HF -> AF filter
if (length(ARGS) == 1 && ARGS[1] == "hfaf") {
  A <- ARMS[[which(ids == "EUR_posthoc_HF_AF")]]; stopif(length(A$x) != 40, "HF->AF arm n != 40")
  N_AF <- 60620 + 970216
  NI2 <- fread(NIEL_CACHE, colClasses = list(character = c("rs_dbSNP147", "A1", "A2")))
  pAF <- vapply(seq_along(A$snp), function(j) {   # Nielsen row actually used: same rsID AND same |beta| / se
    r <- NI2[rs_dbSNP147 == A$snp[j] & abs(abs(Effect_A2) - abs(A$y[j])) < 1e-12 & abs(StdErr - A$sy[j]) < 1e-12]
    stopif(nrow(r) != 1, paste("Nielsen row not unique for", A$snp[j]))
    pv <- suppressWarnings(as.numeric(r$Pvalue)); stopif(!is.finite(pv), paste("Nielsen P not numeric for", A$snp[j], ":", r$Pvalue)); pv }, 0)
  HFI2 <- fread(F_HF, colClasses = list(character = "SNP")); nHF <- HFI2$N[match(A$snp, HFI2$SNP)]
  stopif(any(is.na(nHF)), "HF N missing")
  zHF <- A$x / A$sx; zAF <- A$y / A$sy
  r2HF <- zHF^2 / (zHF^2 + nHF); r2AF <- zAF^2 / (zAF^2 + N_AF)
  gws <- pAF < 5e-8; stf <- r2AF > r2HF; drop <- gws | stf
  S <- data.table(SNP = A$snp, beta_HF = A$x, se_HF = A$sx, N_HF = nHF, beta_AF_on_HF_allele = A$y, se_AF = A$sy, P_AF_Nielsen = pAF,
                  N_AF = N_AF, r2_HF = r2HF, r2_AF = r2AF, AF_gws = gws, steiger_fail = stf, dropped = drop)
  fwrite(S, file.path(RES, "S_hfaf_filter_snps.csv"))
  k <- !drop; x <- A$x[k]; y <- A$y[k]; sx <- A$sx[k]; sy <- A$sy[k]
  iv <- mr_ivw(x, y, sx, sy); eg <- mr_egger_regression(x, y, sx, sy)
  set.seed(WM_SEED); wm <- mr_weighted_median(x, y, sx, sy, parameters = list(nboot = WM_NBOOT))
  lab <- sprintf("post hoc; HF instruments filtered for AF association (dropped %d of 40: %d AF genome-wide significant, %d Steiger fail, %d both)",
                 sum(drop), sum(gws), sum(stf), sum(gws & stf))
  O <- data.table(method = c("IVW (MRE, phi floor 1)", "Weighted median", "MR-Egger slope (extra; oriented on this arm's exposure)"),
                  n_variants = sum(k), beta = c(iv$b, wm$b, eg$b), se = c(iv$se, wm$se, eg$se), p = c(iv$pval, wm$pval, eg$pval),
                  Q = c(iv$Q, NA, eg$Q), Q_df = c(iv$Q_df, NA, eg$Q_df), Q_p = c(iv$Q_pval, NA, eg$Q_pval),
                  egger_intercept = c(NA, NA, eg$b_i), egger_intercept_se = c(NA, NA, eg$se_i), egger_intercept_p = c(NA, NA, eg$pval_i),
                  wm_seed = c(NA, WM_SEED, NA), wm_nboot = c(NA, WM_NBOOT, NA), label = lab,
                  dropped_snps = paste(A$snp[drop], collapse = ";"), n_AF_gws_of_40 = sum(gws))
  fwrite(O, file.path(RES, "S_hfaf_filter.csv"))
  logm(sprintf("[HFAF] N_AF %d; %s; IVW %+.4f (%.4f) P %.2e; WM %+.4f (%.4f); Egger %+.4f (%.4f) int P %.3f; dropped %s",
               N_AF, lab, iv$b, iv$se, iv$pval, wm$b, wm$se, eg$b, eg$se, eg$pval_i, paste(A$snp[drop], collapse = ",")))
  quit(save = "no")
}

## ---------------------------------------------------------------- merge
stopif(!(length(ARGS) == 1 && ARGS[1] == "merge"), "usage: shard <k> <K> | hfaf | merge")
allck <- list.files(RES, "^S_presso_rerun_checkpoint_\\d+\\.csv$", full.names = TRUE)
P <- rbindlist(lapply(allck, fread), fill = TRUE)
stopif(!setequal(P$arm_id, ids) || anyDuplicated(P$arm_id) > 0, "rerun checkpoints incomplete or duplicated")
stopif(any(P$n_variants != nn[match(P$arm_id, ids)]), "rerun n differs")
H <- fread(file.path(RES, "S_hfaf_filter.csv"))
M <- copy(R1)
## run-1 MR-PRESSO columns kept as the separate first-run record
setnames(M, grep("^presso_", names(M), value = TRUE), paste0("run1_", grep("^presso_", names(M), value = TRUE)))
M[grepl("^MR-PRESSO", method), method := paste0(method, " [run 1: NbDistribution max(10000, n/0.05), 20-min rule]")]
## rerun columns at arm level
M <- merge(M, P[, !c("n_variants")], by = "arm_id", all.x = TRUE, sort = FALSE)
## MRPRESSO 1.0 warns "Outlier test unstable ... not achievable with only 1000" when n/0.05 > NbDistribution (inspected on
## EUR_m_eGFR_HF: outlier P floor 1/1000 x n = 0.065). Flag every full-tier arm where that holds (added after the run, from the warning).
M[, presso64_outlier_test_note := ifelse(presso64_tier == "full" & n_variants / 0.05 > presso64_NbDistribution,
     sprintf("outlier test unstable at NbDistribution %d (MR-PRESSO warning; outlier P resolution %d/%d): outlier count and corrected estimate not reliable",
             presso64_NbDistribution, n_variants, presso64_NbDistribution), ifelse(presso64_tier == "full", "", "global test only (n > 130)"))]
ivw <- M[method == "IVW (MRE, phi floor 1)", .(arm_id, ib = beta, ise = se)]
M <- merge(M, ivw, by = "arm_id", all.x = TRUE, sort = FALSE)
g <- function(b, ib, ise) ifelse(!is.finite(b), NA_character_, ifelse(sign(b) == sign(ib) & b >= ib - Z * ise & b <= ib + Z * ise, "agrees", "differs"))
M[, presso64_graded_estimate := ifelse(is.finite(presso64_corrected_b), "outlier-corrected", ifelse(is.finite(presso64_raw_b), "raw", NA_character_))]
M[, presso64_agreement_vs_IVW := g(ifelse(is.finite(presso64_corrected_b), presso64_corrected_b, presso64_raw_b), ib, ise)]
near0 <- function(b, ib) is.finite(b) & abs(b) <= 0.01 & abs(ib) <= 0.01
M[, presso64_agreement_vs_IVW := ifelse(presso64_agreement_vs_IVW == "differs" &
     near0(ifelse(is.finite(presso64_corrected_b), presso64_corrected_b, presso64_raw_b), ib), "differs (both near zero)", presso64_agreement_vs_IVW)]
M[, agreement_vs_IVW_run1 := agreement_vs_IVW]
M[agreement_vs_IVW == "differs" & near0(beta, ib), agreement_vs_IVW := "differs (both near zero)"]
## sample-overlap labels (per arm; sources: lib_formats_eas.py, 94a labels, PRESPEC pinning, Spracklen 2020 PMID 32499647)
ov <- c(
  EAS_a_BMI_CAD = "overlap: BBJ BMI x BBJ CAD (same biobank)",
  EAS_a_BMI_T2D = "overlap probable, unresolved: BBJ BMI x AGEN T2D (Spracklen 2020 meta-analysis; BBJ listed among its biobanks per a summary of the paper's Methods, not confirmed verbatim)",
  EAS_a_BMI_eGFR = "overlap: BBJ BMI x BBJ eGFR (same biobank)",
  EAS_a_BMI_AF = "overlap: BBJ BMI x BBJ AF (same biobank)",
  EAS_a_BMI_SBP_prefallback = "overlap: BBJ BMI x BBJ SBP (same biobank)",
  EAS_m_CAD_HF = "no shared cohort identified: BBJ CAD x TPMI HF",
  EAS_m_T2D_HF = "not assessed: AGEN T2D (includes Taiwanese cohorts) x TPMI HF",
  EAS_m_eGFR_HF = "no shared cohort identified: BBJ eGFR x TPMI HF",
  EAS_m_AF_HF = "no shared cohort identified: BBJ AF x TPMI HF",
  EAS_r_AF_BMI = "overlap: BBJ AF x BBJ BMI (same biobank)",
  EAS_r_SBP_BMI = "overlap: BBJ SBP x BBJ BMI (same biobank)")
M[, sample_overlap := ifelse(population == "EUR", "overlap: UK Biobank in both exposure and outcome GWAS", ov[arm_id])]
stopif(any(is.na(M$sample_overlap)), "overlap label missing")
## HF -> AF labels and filtered rows
nG <- H$n_AF_gws_of_40[1]
M[arm_id == "EUR_posthoc_HF_AF", label := paste0(label, sprintf("; unfiltered; driven by AF loci (%d of 40 genome-wide significant for AF)", nG))]
base <- M[arm_id == "EUR_posthoc_HF_AF" & method == "IVW (MRE, phi floor 1)"]
HR <- rbindlist(lapply(seq_len(nrow(H)), function(i) { r <- copy(base)
  for (cc in grep("^(presso64_|run1_presso_)", names(r), value = TRUE)) set(r, j = cc, value = NA)
  r[, `:=`(arm_id = "EUR_posthoc_HF_AF_filtered", method = H$method[i], n_variants = H$n_variants[i], beta = H$beta[i], se = H$se[i],
           lo = H$beta[i] - Z * H$se[i], hi = H$beta[i] + Z * H$se[i], p = H$p[i], Q = H$Q[i], Q_df = H$Q_df[i], Q_p = H$Q_p[i],
           phi_ivw = if (i == 1) H$Q[i] / H$Q_df[i] else NA_real_, egger_intercept = H$egger_intercept[i],
           egger_intercept_se = H$egger_intercept_se[i], egger_intercept_p = H$egger_intercept_p[i], wm_seed = H$wm_seed[i], wm_nboot = H$wm_nboot[i],
           label = paste0(H$label[i], "; dropped SNPs: ", H$dropped_snps[i], "; UK Biobank in HERMES 2025 and Nielsen"),
           row_note = "filter rule and per-SNP flags: S_hfaf_filter_snps.csv", agreement_vs_IVW = NA_character_, agreement_vs_IVW_run1 = NA_character_)]
  r }))
M <- rbind(M, HR, fill = TRUE)
M[, c("ib", "ise") := NULL]
## strip absolute paths everywhere
for (cc in names(M)) if (is.character(M[[cc]])) set(M, j = cc, value = gsub(paste0(IB, "/"), "", M[[cc]], fixed = TRUE))
hit <- vapply(names(M), function(cc) is.character(M[[cc]]) && any(grepl("C:/|Users/|Bert", M[[cc]])), TRUE)
stopif(any(hit), paste("absolute path survives in:", paste(names(M)[hit], collapse = ",")))
M <- M[order(match(sub("_filtered$", "", arm_id), ids), arm_id)]
fwrite(M, OUT)
logm(sprintf("[MERGE] wrote %s: %d rows, %d arms (+1 filtered HF->AF block)", rel(OUT), nrow(M), length(unique(M$arm_id))))
## summary table to the log
S <- M[method == "IVW (MRE, phi floor 1)" & arm_id %in% ids]
for (i in seq_len(nrow(S))) with(S[i], logm(sprintf("  | %s | n %d | %s | global P %s | outliers %s | raw %+.4f | corrected %s | IVW %+.4f | %s |",
  arm_id, n_variants, presso64_tier, presso64_global_p_str, ifelse(is.na(presso64_n_outliers), "-", presso64_n_outliers), presso64_raw_b,
  ifelse(is.na(presso64_corrected_b), "NA", sprintf("%+.4f", presso64_corrected_b)), beta, presso64_agreement_vs_IVW)))
