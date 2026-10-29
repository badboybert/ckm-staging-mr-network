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
# Step 85 (v4.8, A2 task E-data item 3): weighted-median "beta = 0, P = 1" rows (X -> eGFR), reconstructed beyond the
# 4-decimal print of the Stanzick 2021 eGFR release.  POST HOC repair; specification: results/v48/forward_local_edges_wm_SPEC.txt
# (written first).  Run: Rscript 85_wm_egfr_v48.R   (resumable: per-draw checkpoint in results/v48/logs/wm_draws.csv)
suppressMessages({library(TwoSampleMR); library(jsonlite)})
BASE <- P4_BASE
INSTR <- file.path(BASE, "data/instruments"); HARM <- file.path(BASE, "data/harmonised")
RES <- file.path(BASE, "results"); V48 <- file.path(RES, "v48"); LOG <- file.path(V48, "logs")
dir.create(LOG, showWarnings = FALSE, recursive = TRUE)
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("85_wm_egfr_v48.R", c("results/v48/forward_local_edges_wm_SPEC.txt"), outputs = c("results/v48/logs/wm_draws.csv"), log = function(l) cat(l, "\n", sep = ""))
SEED0 <- 20261021L
K_TARGET <- 200L; K_SENS <- 40L; NBOOT_TARGET <- 1000L; NBOOT_SENS <- 200L

die <- function(m) stop(paste("FATAL:", m), call. = FALSE)
fmt_exp <- function(f, name) format_data(read.delim(f, stringsAsFactors = FALSE), type = "exposure",
  snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
  other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", samplesize_col = "N", phenotype_col = "Phenotype")
fmt_out <- function(f) format_data(read.delim(f, stringsAsFactors = FALSE), type = "outcome",
  snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
  other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", samplesize_col = "N", phenotype_col = "Phenotype")

ship <- read.csv(file.path(RES, "forward_local_edges.csv"), stringsAsFactors = FALSE)
eg <- ship[ship$outcome == "eGFR", ]
if (nrow(eg) == 0) die("no eGFR-outcome rows in the shipped table")
sig_js <- fromJSON(file.path(V48, "egfr_scale_v48.json"))
SIGMA <- sig_js$egfr_full_file$median
if (is.null(SIGMA) || !is.finite(SIGMA) || SIGMA < 0.1 || SIGMA > 0.4) die("sigma from script 84 missing or implausible")
cat(sprintf("sigma (residual SD of ln eGFR, script 84 full-file median) = %.4f\n", SIGMA))

run_mr <- function(e, o, nboot, methods = c("mr_ivw", "mr_egger_regression", "mr_weighted_median")) {
  h <- harmonise_data(e, o, action = 2); h <- h[h$mr_keep, ]
  par <- default_parameters(); par$nboot <- nboot
  m <- mr(h, method_list = methods, parameters = par)
  gv <- function(meth, col) { v <- m[m$method == meth, col]; if (length(v)) v[1] else NA }
  list(nsnp = nrow(h), ivw_b = gv("Inverse variance weighted", "b"), ivw_se = gv("Inverse variance weighted", "se"),
       egger_b = gv("MR Egger", "b"), wm_b = gv("Weighted median", "b"), wm_se = gv("Weighted median", "se"),
       wm_p = gv("Weighted median", "pval"))
}

# ------------------------------------------------------------------ 1. known answer on the shipped (rounded) files
cat("\n=== KA: shipped code path on the shipped rounded outcome files ===\n")
ka_ok <- TRUE
for (i in seq_len(nrow(eg))) {
  exp <- eg$exposure[i]
  e <- fmt_exp(file.path(INSTR, paste0(exp, ".clumped.tsv")), exp)
  o <- fmt_out(file.path(HARM, paste0(exp, "__eGFR.outcome.tsv")))
  set.seed(SEED0)
  r <- run_mr(e, o, nboot = 100)
  rel <- function(a, b) abs(a - b) / max(abs(b), 1e-12)
  ok <- (rel(r$ivw_b, eg$ivw_b[i]) < 1e-9) && (rel(r$ivw_se, eg$ivw_se[i]) < 1e-9) &&
        (rel(r$egger_b, eg$egger_b[i]) < 1e-9) && (abs(r$wm_b - eg$wm_b[i]) <= 1e-9 * max(abs(eg$wm_b[i]), 1e-3))
  cat(sprintf("%-6s -> eGFR  nsnp %3d  ivw %+.6f (ship %+.6f)  egger %+.6f (ship %+.6f)  wm %+.6g (ship %+.6g)  %s\n",
              exp, r$nsnp, r$ivw_b, eg$ivw_b[i], r$egger_b, eg$egger_b[i], r$wm_b, eg$wm_b[i], if (ok) "PASS" else "FAIL"))
  ka_ok <- ka_ok && ok
}
if (!ka_ok) die("known-answer failed: the shipped code path does not reproduce forward_local_edges.csv for eGFR outcomes")
zero_edges <- eg$exposure[eg$wm_b == 0]
cat("exact-zero wm_b edges (target):", paste(zero_edges, collapse = ", "), "\n")
if (!setequal(zero_edges, c("BMI", "HbA1c", "HDL", "T2D"))) die("target set differs from rows 3/37/48/103")

# ------------------------------------------------------------------ 2. reconstruction and its validation
recon <- function(o, sigma, draw_signs = TRUE) {
  f <- o$eaf.outcome; N <- o$samplesize.outcome
  if (any(is.na(f)) || any(is.na(N))) die("missing eaf or N in an eGFR outcome file")
  v <- 2 * f * (1 - f) * N
  se_hat <- sigma / sqrt(v)
  p <- pmin(pmax(o$pval.outcome, 1e-300), 1)
  z <- qnorm(p / 2, lower.tail = FALSE)
  bhat <- z * se_hat
  bp <- o$beta.outcome
  mag <- ifelse(bp != 0, pmin(pmax(bhat, pmax(abs(bp) - 5e-5, 0)), abs(bp) + 5e-5), pmin(bhat, 5e-5))
  sgn <- sign(bp)
  zr <- (bp == 0)
  if (any(zr)) sgn[zr] <- if (draw_signs) sample(c(-1, 1), sum(zr), replace = TRUE) else 1
  o$beta.outcome <- sgn * mag
  o$se.outcome <- se_hat
  list(o = o, bhat = bhat, se_hat = se_hat, n_zero = sum(zr))
}

cat("\n=== Validation of the reconstruction (pooled over all eGFR-outcome variants) ===\n")
allv <- do.call(rbind, lapply(eg$exposure, function(x) read.delim(file.path(HARM, paste0(x, "__eGFR.outcome.tsv")), stringsAsFactors = FALSE)))
allv <- allv[!duplicated(allv$SNP), ]
vv <- 2 * allv$eaf * (1 - allv$eaf) * allv$N
sehat <- SIGMA / sqrt(vv)
z <- qnorm(pmin(pmax(allv$pval, 1e-300), 1) / 2, lower.tail = FALSE)
bh <- z * sehat
nz <- allv$beta != 0
in_se <- mean(abs(allv$se - sehat) <= 5e-5 + 1e-12)
rms <- sqrt(mean((bh[nz] - abs(allv$beta[nz]))^2))
cat(sprintf("unique outcome variants %d (printed beta == 0: %d)\n", nrow(allv), sum(!nz)))
cat(sprintf("(a) printed se within +/- 5e-5 of the model se_hat: %.1f%%\n", 100 * in_se))
cat(sprintf("(b) RMS distance of unclipped |b_hat| from |b_pub| (beta != 0): %.2e  (uniform rounding error SD = 2.9e-05)\n", rms))
cat(sprintf("    share of |b_hat| inside the rounding interval: %.1f%%\n",
            100 * mean(abs(bh[nz] - abs(allv$beta[nz])) <= 5e-5)))
cat(sprintf("    among printed beta == 0: share with |b_hat| <= 5e-5: %.1f%%\n", 100 * mean(bh[!nz] <= 5e-5)))
val <- data.frame(n_variants = nrow(allv), n_zero = sum(!nz), se_within_rounding = in_se, rms_bhat_vs_pub = rms,
                  bhat_in_interval = mean(abs(bh[nz] - abs(allv$beta[nz])) <= 5e-5),
                  zero_bhat_le_5e5 = mean(bh[!nz] <= 5e-5), sigma = SIGMA)
write.csv(val, file.path(V48, "wm_egfr_reconstruction_validation.csv"), row.names = FALSE)

# ------------------------------------------------------------------ 3. draws (resumable)
dfile <- file.path(LOG, "wm_draws.csv")
done <- if (file.exists(dfile)) read.csv(dfile, stringsAsFactors = FALSE) else data.frame()
key_done <- if (nrow(done)) paste(done$exposure, done$draw) else character(0)
edges <- c(zero_edges, setdiff(eg$exposure, zero_edges))
for (ei in seq_along(edges)) {
  exp <- edges[ei]; target <- exp %in% zero_edges
  K <- if (target) K_TARGET else K_SENS; nb <- if (target) NBOOT_TARGET else NBOOT_SENS
  e <- fmt_exp(file.path(INSTR, paste0(exp, ".clumped.tsv")), exp)
  o0 <- fmt_out(file.path(HARM, paste0(exp, "__eGFR.outcome.tsv")))
  for (d in seq_len(K)) {
    if (paste(exp, d) %in% key_done) next
    set.seed(SEED0 + ei * 1000L + d)
    rc <- recon(o0, SIGMA, draw_signs = TRUE)
    r <- run_mr(e, rc$o, nboot = nb, methods = c("mr_ivw", "mr_weighted_median"))
    row <- data.frame(exposure = exp, draw = d, target = target, nsnp = r$nsnp, n_zero = rc$n_zero, ivw_b = r$ivw_b,
                      wm_b = r$wm_b, wm_se = r$wm_se, wm_p = r$wm_p, nboot = nb)
    write.table(row, dfile, sep = ",", row.names = FALSE, col.names = !file.exists(dfile), append = file.exists(dfile))
    if (d %% 20 == 0) cat(sprintf("  %-6s draw %3d / %3d\n", exp, d, K), flush = TRUE)
  }
  cat(sprintf("edge %s done\n", exp), flush = TRUE)
}
cat("\nall draws complete\n")
