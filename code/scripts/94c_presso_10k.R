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
## 94c_presso_10k.R -- mech1221 step S, Amendment 4: MR-PRESSO at NbDistribution 10,000 on the outlier-tier arms.
## Author decision 2026-12-22: rerun MR-PRESSO in R (MRPRESSO package) at 10,000 draws for the outlier-tier arms, and report an
## outlier-corrected estimate only where it is stable.
##
## FIXED BEFORE ANY RESULT
##   Arms: every arm of S_supp_checks_run2.csv (= the 94b merged CSV, md5 pinned below) with n <= 130 (64's FULL_MAX, outlier and
##     distortion tests run) AND 94b global P < 0.05 (presso64_global_p_num). Expected 14 arms.
##   MRPRESSO::mr_presso(BetaOutcome="by", BetaExposure="bx", SdOutcome="sy", SdExposure="sx", data=dfp,
##     OUTLIERtest = TRUE, DISTORTIONtest = TRUE, NbDistribution = 10000, SignifThreshold = 0.05, seed = 42)
##   Instruments: 94a's own arm-construction block evaluated verbatim (as 94b does); n and IVW b asserted equal to run2 per arm.
##   Stability rule: the 10k outlier-corrected estimate is reported ("stable") only if the 10k outlier SNP set equals the
##     NB 100,000 set (set_NB1e5) of the independent check's w4_presso_stable.csv for that arm. Otherwise "Monte-Carlo unstable":
##     no corrected estimate in the reporting columns; the number is kept in presso10k_audit_corrected_*.
##   Arms whose global P >= 0.05 report the outlier test as "not run (global P >= 0.05)", never "0 outliers".
##   No wall clock, no timing run, no projection.
##
## usage: Rscript 94c_presso_10k.R shard <k> <K>  |  merge
## Writes only results/v48/mech1221/S_presso10k*, and (merge) S_supp_checks.csv. S_supp_checks_run2.csv is the pre-merge copy.
suppressPackageStartupMessages({ library(TwoSampleMR); library(MRPRESSO); library(data.table); library(jsonlite); library(digest) })
IB  <- P4_BASE
RES <- file.path(IB, "results/v48/mech1221"); DAT <- file.path(IB, "data")
ARGS <- commandArgs(trailingOnly = TRUE)
LOG <- file.path(RES, "S_presso10k.log")
RUN2 <- file.path(RES, "S_supp_checks_run2.csv"); OUT <- file.path(RES, "S_supp_checks.csv")
W4 <- file.path(IB, "working_notes/w4_presso_stable.csv")
NIEL_CACHE <- file.path(RES, "S_nielsen_at_HF_rows.tsv")
logm <- function(...) { s <- paste0(format(Sys.time(), "%Y-%m-%d %H:%M:%S"), " [", paste(ARGS, collapse = " "), "] ", paste0(...)); cat(s, "\n"); cat(s, "\n", file = LOG, append = TRUE); flush.console() }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("STOP: ", msg); stop(msg, call. = FALSE) }
md5 <- function(f) digest(file = f, algo = "md5")
stopif(!file.exists(RUN2), "S_supp_checks_run2.csv missing")
stopif(md5(RUN2) != "a7b6c3cf1fc70476ce324cee0c5e9199", "S_supp_checks_run2.csv md5 differs from the 94b merged CSV")
logm("[START] 94c; TwoSampleMR ", as.character(packageVersion("TwoSampleMR")), ", MRPRESSO ", as.character(packageVersion("MRPRESSO")))

## ---------------------------------------------------------------- rebuild arms with 94a's own code (as 94b)
Z <- qnorm(0.975); WM_SEED <- 12345L; WM_NBOOT <- 1000L; PR_SEED <- 42L; PR_MAXMIN <- 20
F94A <- file.path(IB, "scripts/94a_supp_checks.R"); src <- readLines(F94A)
a <- grep("^## -+ inputs", src); b <- grep("^## -+ known-answer gate", src)
stopif(length(a) != 1 || length(b) != 1 || b <= a, "cannot locate 94a arm-construction block")
stopif(!file.exists(NIEL_CACHE), "Nielsen cache missing; 94a block would rescan")
logm(sprintf("[ARMS] eval 94a lines %d-%d (94a md5 %s)", a, b - 1, md5(F94A)))
eval(parse(text = src[a:(b - 1)]))
ids <- vapply(ARMS, `[[`, "", "id"); nn <- vapply(ARMS, function(A) length(A$x), 1L)
R2 <- fread(RUN2)
r2a <- R2[method == "IVW (MRE, phi floor 1)" & arm_id %in% ids]
stopif(nrow(r2a) != 26 || !setequal(r2a$arm_id, ids), "arm ids differ from run2")
stopif(any(r2a$n_variants[match(ids, r2a$arm_id)] != nn), "n per arm differs from run2")
for (A in ARMS) { iv <- mr_ivw(A$x, A$y, A$sx, A$sy); r <- r2a[arm_id == A$id]
  stopif(abs(iv$b - r$beta) > 1e-10 || abs(iv$se - r$se) > 1e-10, paste("IVW differs from run2:", A$id)) }
logm("[ARMS] 26 arms rebuilt; n, IVW b and IVW se equal run2 for every arm")

SEL <- r2a[presso64_tier == "full" & n_variants <= 130 & presso64_global_p_num < 0.05, arm_id]
stopif(length(SEL) != 14, paste("expected 14 outlier-tier arms, got", length(SEL)))
logm("[SELECT] ", length(SEL), " arms (n <= 130, 94b global P < 0.05): ", paste(SEL, collapse = ", "))

.numP <- function(v) { v <- trimws(as.character(v)); out <- suppressWarnings(as.numeric(v))
  cens <- !is.na(v) & grepl("^<", v); out[cens] <- suppressWarnings(as.numeric(sub("^<", "", v[cens]))) / 2; out }

NB <- 10000L
run10k <- function(A) {
  n <- length(A$x); dfp <- data.frame(by = A$y, bx = A$x, sy = A$sy, sx = A$sx); warns <- character(0)
  t0 <- proc.time()[["elapsed"]]
  pr <- tryCatch(withCallingHandlers({ invisible(capture.output(r <- mr_presso(BetaOutcome = "by", BetaExposure = "bx", SdOutcome = "sy",
          SdExposure = "sx", data = dfp, OUTLIERtest = TRUE, DISTORTIONtest = TRUE, NbDistribution = NB, SignifThreshold = 0.05, seed = 42))); r },
          warning = function(w) { warns <<- c(warns, conditionMessage(w)); invokeRestart("muffleWarning") }),
          error = function(z) conditionMessage(z))
  el <- proc.time()[["elapsed"]] - t0
  base <- data.table(arm_id = A$id, n_variants = n, presso10k_NbDistribution = NB, presso10k_seed = 42L, presso10k_SignifThreshold = 0.05,
    presso10k_raw_b = NA_real_, presso10k_raw_se = NA_real_, presso10k_raw_p = NA_real_,
    presso10k_audit_corrected_b = NA_real_, presso10k_audit_corrected_se = NA_real_, presso10k_audit_corrected_p = NA_real_,
    presso10k_global_rssobs = NA_real_, presso10k_global_p_str = NA_character_, presso10k_global_p_num = NA_real_,
    presso10k_outlier_test_ran = NA, presso10k_n_outliers = NA_integer_, presso10k_outlier_snps = NA_character_,
    presso10k_distortion_p_str = NA_character_, presso10k_distortion_p_num = NA_real_,
    presso10k_warnings = NA_character_, presso10k_status = NA_character_, presso10k_elapsed_s = round(el, 1))
  if (length(warns)) base$presso10k_warnings <- paste(unique(warns), collapse = " | ")
  if (is.character(pr)) { base$presso10k_status <- paste0("error: ", pr); return(base) }
  mm <- pr$`Main MR results`
  gv <- function(k, c) { v <- mm[mm$`MR Analysis` == k, c]; if (length(v)) suppressWarnings(as.numeric(v[1])) else NA_real_ }
  base$presso10k_raw_b <- gv("Raw", "Causal Estimate"); base$presso10k_raw_se <- gv("Raw", "Sd"); base$presso10k_raw_p <- gv("Raw", "P-value")
  base$presso10k_audit_corrected_b <- gv("Outlier-corrected", "Causal Estimate"); base$presso10k_audit_corrected_se <- gv("Outlier-corrected", "Sd")
  base$presso10k_audit_corrected_p <- gv("Outlier-corrected", "P-value")
  gt <- pr$`MR-PRESSO results`$`Global Test`
  base$presso10k_global_rssobs <- gt$RSSobs; base$presso10k_global_p_str <- as.character(gt$Pvalue); base$presso10k_global_p_num <- .numP(gt$Pvalue)
  ## MRPRESSO runs the outlier test only when the global P < SignifThreshold; then `Outlier Test` exists
  base$presso10k_outlier_test_ran <- !is.null(pr$`MR-PRESSO results`$`Outlier Test`)
  if (isTRUE(base$presso10k_outlier_test_ran)) {
    dt <- pr$`MR-PRESSO results`$`Distortion Test`; oi <- dt$`Outliers Indices`
    ok <- !is.null(oi) && is.numeric(oi)
    base$presso10k_n_outliers <- if (ok) length(oi) else 0L
    base$presso10k_outlier_snps <- if (ok) paste(sort(A$snp[oi]), collapse = ";") else ""
    if (!is.null(dt$Pvalue)) { base$presso10k_distortion_p_str <- as.character(dt$Pvalue); base$presso10k_distortion_p_num <- .numP(dt$Pvalue) }
  }
  base$presso10k_status <- "run"
  base
}

## ---------------------------------------------------------------- shard mode
if (length(ARGS) == 3 && ARGS[1] == "shard") {
  SK <- as.integer(ARGS[2]); SKK <- as.integer(ARGS[3]); stopif(SKK > 4, "at most 4 parallel processes")
  CK <- file.path(RES, sprintf("S_presso10k_checkpoint_%d.csv", SK))
  si <- match(SEL, ids); ord <- si[order(-nn[si], ids[si])]; mine <- ord[(seq_along(ord) - 1) %% SKK + 1 == SK]
  allck <- list.files(RES, "^S_presso10k_checkpoint_\\d+\\.csv$", full.names = TRUE)
  done <- unique(unlist(lapply(allck, function(f) fread(f)$arm_id)))
  logm(sprintf("[RUN] shard %d/%d: %d arms (%s); %d arm(s) already checkpointed in any shard", SK, SKK, length(mine),
               paste(ids[mine], collapse = ", "), length(done)))
  for (i in mine) { A <- ARMS[[i]]
    if (A$id %in% done) { logm("  skip ", A$id, " (checkpointed)"); next }
    logm(sprintf("  arm %s: n %d", A$id, nn[i]))
    R <- run10k(A); fwrite(R, CK, append = file.exists(CK))
    logm(sprintf("  done %s: %s; global P %s; outlier test ran %s; outliers %s {%s}; raw %+.4f; corrected %s (%.0f s)%s", A$id, R$presso10k_status,
                 R$presso10k_global_p_str, R$presso10k_outlier_test_ran, as.character(R$presso10k_n_outliers), R$presso10k_outlier_snps, R$presso10k_raw_b,
                 if (is.na(R$presso10k_audit_corrected_b)) "NA" else sprintf("%+.4f", R$presso10k_audit_corrected_b), R$presso10k_elapsed_s,
                 if (is.na(R$presso10k_warnings)) "" else paste0("; WARN ", R$presso10k_warnings)))
  }
  logm("[SHARD DONE] ", SK, "/", SKK); quit(save = "no")
}

## ---------------------------------------------------------------- merge
stopif(!(length(ARGS) == 1 && ARGS[1] == "merge"), "usage: shard <k> <K> | merge")
allck <- list.files(RES, "^S_presso10k_checkpoint_\\d+\\.csv$", full.names = TRUE)
P <- rbindlist(lapply(allck, fread, colClasses = list(character = c("presso10k_outlier_snps", "presso10k_global_p_str",
  "presso10k_distortion_p_str", "presso10k_warnings", "presso10k_status"))), fill = TRUE)
stopif(!setequal(P$arm_id, SEL) || anyDuplicated(P$arm_id) > 0, "10k checkpoints incomplete or duplicated")
stopif(any(P$presso10k_status != "run"), "a 10k arm did not run")
stopif(any(P$n_variants != nn[match(P$arm_id, ids)]), "10k n differs")
P[is.na(presso10k_outlier_snps), presso10k_outlier_snps := ""]
W <- fread(W4, colClasses = list(character = c("arm", "set_NB1e5")))
stopif(!all(SEL %in% W$arm), "w4 stable set missing for a selected arm")
srt <- function(s) vapply(strsplit(ifelse(is.na(s), "", s), ";", fixed = TRUE), function(v) paste(sort(v[nzchar(v)]), collapse = ";"), "")
P[, presso10k_stable_set_NB1e5 := srt(W$set_NB1e5[match(arm_id, W$arm)])]
P[, presso10k_set_matches_NB1e5 := isTRUE(presso10k_outlier_test_ran) & srt(presso10k_outlier_snps) == presso10k_stable_set_NB1e5, by = arm_id]
P[, presso10k_stability := ifelse(!presso10k_outlier_test_ran, "not run (global P >= 0.05 at NbDistribution 10000)",
                             ifelse(presso10k_set_matches_NB1e5, "stable", "Monte-Carlo unstable"))]
st <- P$presso10k_stability == "stable"
P[, `:=`(presso10k_corrected_b = ifelse(st, presso10k_audit_corrected_b, NA_real_), presso10k_corrected_se = ifelse(st, presso10k_audit_corrected_se, NA_real_),
         presso10k_corrected_p = ifelse(st, presso10k_audit_corrected_p, NA_real_))]

M <- copy(R2)
M <- merge(M, P[, !c("n_variants")], by = "arm_id", all.x = TRUE, sort = FALSE)
ivw <- M[method == "IVW (MRE, phi floor 1)", .(arm_id, ib = beta, ise = se)]
M <- merge(M, ivw, by = "arm_id", all.x = TRUE, sort = FALSE)
## binding agreement rule (same sign and inside the IVW 95% CI), applied to the REPORTED corrected estimate only
M[, presso10k_corrected_agreement_vs_IVW := ifelse(!is.finite(presso10k_corrected_b), NA_character_,
     ifelse(sign(presso10k_corrected_b) == sign(ib) & presso10k_corrected_b >= ib - Z * ise & presso10k_corrected_b <= ib + Z * ise, "agrees", "differs"))]
## one reporting column for the outlier test on every arm
M[, presso_outlier_test_report := fifelse(arm_id %in% SEL, paste0("NbDistribution 10000: ", presso10k_stability),
     fifelse(grepl("_filtered$", arm_id), "not run (post hoc filtered arm; MR-PRESSO not run)",
     fifelse(presso64_tier == "global_only", "not run (n > 130; global test only)",
     fifelse(presso64_global_p_num >= 0.05, "not run (global P >= 0.05)", NA_character_))))]
stopif(any(is.na(M$presso_outlier_test_report)), "an arm has no outlier-test report")
## 94b's presso64_n_outliers wrote 0 where the outlier test never ran (global P >= 0.05): set NA there (the only change to a 94b column)
fix <- M$presso64_tier %in% "full" & M$presso64_global_p_num >= 0.05
logm(sprintf("[MERGE] presso64_n_outliers 0 -> NA on %d rows (%d arms, global P >= 0.05): %s", sum(fix), length(unique(M$arm_id[fix])),
             paste(unique(M$arm_id[fix]), collapse = ", ")))
stopif(any(M$presso64_n_outliers[fix] != 0), "expected 0 in presso64_n_outliers where global P >= 0.05")
M[fix, presso64_n_outliers := NA_integer_]
M[, c("ib", "ise") := NULL]
## run2 cells unchanged except the declared presso64_n_outliers cells
ord2 <- match(paste(R2$arm_id, R2$method), paste(M$arm_id, M$method)); stopif(anyNA(ord2) || nrow(M) != nrow(R2), "row set differs from run2")
for (cc in names(R2)) { x <- M[[cc]][ord2]; y <- R2[[cc]]; d <- !((is.na(x) & is.na(y)) | (!is.na(x) & !is.na(y) & x == y))
  if (cc == "presso64_n_outliers") stopif(any(d & !fix[ord2]), "undeclared change in presso64_n_outliers") else stopif(any(d), paste("run2 column changed:", cc)) }
## no absolute local path anywhere
for (cc in names(M)) if (is.character(M[[cc]])) set(M, j = cc, value = gsub(paste0(IB, "/"), "", M[[cc]], fixed = TRUE))
hit <- vapply(names(M), function(cc) any(grepl("C:/|C:\\\\|Users/|Users\\\\|Bert", as.character(M[[cc]]))), TRUE)
stopif(any(hit), paste("absolute path survives in:", paste(names(M)[hit], collapse = ",")))
M <- M[order(match(sub("_filtered$", "", arm_id), ids), arm_id)]
fwrite(M, OUT)
txt <- readLines(OUT); stopif(any(grepl("C:/|C:\\\\|Users/|Users\\\\|Bert", txt)), "absolute path in written CSV")
logm(sprintf("[MERGE] wrote S_supp_checks.csv: %d rows, %d columns (md5 %s)", nrow(M), ncol(M), md5(OUT)))
S <- M[method == "IVW (MRE, phi floor 1)" & arm_id %in% SEL]
for (i in seq_len(nrow(S))) with(S[i], logm(sprintf("  | %s | n %d | 10k global P %s | outliers %d {%s} | NB1e5 set {%s} | %s | audit corrected %s (%s) | reported %s | IVW %+.4f (%.4f) | %s |",
  arm_id, n_variants, presso10k_global_p_str, presso10k_n_outliers, presso10k_outlier_snps, presso10k_stable_set_NB1e5, presso10k_stability,
  sprintf("%+.4f", presso10k_audit_corrected_b), sprintf("%.4f", presso10k_audit_corrected_se),
  ifelse(is.na(presso10k_corrected_b), "-", sprintf("%+.4f (%.4f) P %.2g", presso10k_corrected_b, presso10k_corrected_se, presso10k_corrected_p)),
  beta, se, ifelse(is.na(presso10k_corrected_agreement_vs_IVW), "-", presso10k_corrected_agreement_vs_IVW))))
