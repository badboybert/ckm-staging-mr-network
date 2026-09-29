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
# Step 80b (R10 section 3): refit the headline HF_via_CAD MVMR against UK-Biobank-free heart-failure outcomes.
# Pre-specified in results/mvmr_hf_noukb_PRESPEC.txt. Consumes data/mvmr_noukb/model_HF_via_CAD__*.tsv
# (written by 80_mvmr_hf_noukb_extract.py). Estimators exactly as 13b_mvmr.R (MVMR-IVW, conditional F and
# pleiotropy Q at gencov = 0) and 17_mvmr_robust.R (MVMR-Egger oriented by the first exposure).
# Deterministic: no resampling. Out: results/mvmr_hf_noukb.csv
suppressMessages({library(MVMR)})
BASE  <- P4_BASE
MVDIR <- file.path(BASE, "data/mvmr_noukb"); RES <- file.path(BASE, "results")

fits <- c(HERMESnoUKB = "model_HF_via_CAD__HERMESnoUKB.tsv",
          primary_on_HERMESnoUKB = "model_HF_via_CAD__primary_on_HERMESnoUKB.tsv",
          FinnGen = "model_HF_via_CAD__FinnGen.tsv",
          primary_on_FinnGen = "model_HF_via_CAD__primary_on_FinnGen.tsv")
rows <- list()
for (fit in names(fits)) {
  d <- read.delim(file.path(MVDIR, fits[[fit]]), stringsAsFactors = FALSE)
  bx_cols <- grep("^bx_", names(d), value = TRUE); se_cols <- grep("^se_", names(d), value = TRUE)
  expos <- sub("^bx_", "", bx_cols)
  BX <- as.matrix(d[, bx_cols, drop = FALSE]); BXse <- as.matrix(d[, se_cols, drop = FALSE])
  rin <- format_mvmr(BXGs = BX, BYG = d$by, seBXGs = BXse, seBYG = d$sey, RSID = d$SNP)
  est <- ivw_mvmr(rin)
  Fst <- tryCatch(strength_mvmr(rin, gencov = 0), error = function(z) NULL)
  Qpl <- tryCatch(pleiotropy_mvmr(rin, gencov = 0), error = function(z) NULL)
  w <- 1 / d$sey^2
  orient <- sign(BX[, 1]); orient[orient == 0] <- 1
  egg <- summary(lm(I(d$by * orient) ~ I(BX * orient), weights = w))$coefficients
  cat(sprintf("\n=== %s : HF ~ %s  (nSNP=%d)  Egger intercept %+.4f p=%.3g ===\n",
              fit, paste(expos, collapse = " + "), nrow(d), egg[1, 1], egg[1, 4]))
  for (i in seq_along(expos)) {
    cat(sprintf("  %-4s direct b=%+.4f se=%.4f p=%.3g | Egger b=%+.4f p=%.3g | condF=%.1f\n",
                expos[i], est[i, 1], est[i, 2], est[i, 4], egg[i + 1, 1], egg[i + 1, 4],
                if (is.null(Fst)) NA else as.numeric(Fst[1, i])))
    rows[[paste(fit, expos[i])]] <- data.frame(
      fit = fit, outcome = "HF", exposure = expos[i], nsnp = nrow(d),
      direct_b = est[i, 1], direct_se = est[i, 2], direct_p = est[i, 4],
      egger_b = egg[i + 1, 1], egger_p = egg[i + 1, 4],
      egger_intercept = egg[1, 1], egger_intercept_p = egg[1, 4],
      cond_F = if (is.null(Fst)) NA else as.numeric(Fst[1, i]),
      Q = if (is.null(Qpl)) NA else as.numeric(Qpl$Qstat),
      Q_p = if (is.null(Qpl)) NA else as.numeric(Qpl$Qpval), stringsAsFactors = FALSE)
  }
}
res <- do.call(rbind, rows)
write.csv(res, file.path(RES, "mvmr_hf_noukb.csv"), row.names = FALSE)
cat("\nWrote mvmr_hf_noukb.csv with", nrow(res), "rows\n")
