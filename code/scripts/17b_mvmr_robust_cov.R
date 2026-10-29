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
# 17b_mvmr_robust_cov.R  (v4.8 gate G0, step 4: decision D25 + rule A3, European covariance fix)
#
# Re-runs the shipped MVMR robustness layer (script 17) and the conditional F (script 13b) on the SAME
# harmonised inputs (data/mvmr/model_{CAD_BMI_T2D,CAD_full,HF_via_CAD,Stroke_full}.tsv, built by 13a), with
# the sampling-correlation matrix that MVMR::qhet_mvmr and MVMR::phenocov_mvmr expect, instead of the
# cor(BX) that script 17 line 31 passed. Instrument sets are unchanged.
#
#  Q-minimisation (qhet) is run with pcor =
#    est      : null-SNP sampling correlation, truncated-MLE at |z|<1 (17n_null_corr_eur.py, "mle_t1")  [primary]
#    identity : no sampling correlation
#    cs-0.3 / cs+0.3 : bounded PSD set, common off-diagonal rho (rho = 0 is the identity)
#  each with a nonparametric bootstrap over SNPs (B replicates; percentile and BCa 95% CIs, as qhet_mvmr's own
#  CI=TRUE path computes them, but kept at full precision). Point estimates are also shown for the shipped
#  cor(BX) (known-answer check) and for the literal |z|<1-in-all-five Pearson matrix ("naive_all5").
#  The qhet objective is MVMR 0.4.8's own (Qtemp inside qhet_mvmr), re-coded with a vectorised quadratic form
#  for speed; the script asserts it reproduces qhet_mvmr() to 1e-6 before using it.
#  Conditional F (strength_mvmr) under gencov = 0 (shipped) and gencov = phenocov_mvmr(R, seBX) for each R above.
#  MVMR-IVW and the orientation-based MVMR-Egger do not depend on pcor; they are recomputed exactly as script 17
#  did and asserted equal to the shipped mvmr_robust.csv, then reported with 95% CIs.
#
# Usage: Rscript 17b_mvmr_robust_cov.R [B=2000] [outdir=results/v48] [matrix_csv=results/v48/eur_null_corr_matrices.csv]
# Resumable: each (model, pcor) bootstrap is checkpointed as an .rds in <outdir>/eur_qhet_boot/.
suppressMessages({library(MVMR); library(boot); library(parallel)})
BASE  <- P4_BASE
MVDIR <- file.path(BASE, "data/mvmr"); RES <- file.path(BASE, "results")
args  <- commandArgs(trailingOnly = TRUE)
B      <- if (length(args) >= 1) as.integer(args[1]) else 2000L
OUTDIR <- if (length(args) >= 2) args[2] else file.path(RES, "v48")
MATCSV <- if (length(args) >= 3) args[3] else file.path(RES, "v48/eur_null_corr_matrices.csv")
SEED   <- 20261020L
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("17b_mvmr_robust_cov.R", c("results/v48/mvmr_eas_hf_PRESPEC.txt"), outputs = c("results/v48/mvmr_robust_v48.csv"), log = function(l) cat(l, "\n", sep = ""))
NCORES <- 8L
CKDIR  <- file.path(OUTDIR, "eur_qhet_boot"); dir.create(CKDIR, recursive = TRUE, showWarnings = FALSE)
LOGF   <- file.path(OUTDIR, "mvmr_robust_v48.log")
logm <- function(...) { s <- sprintf("[%s] %s", format(Sys.time(), "%H:%M:%S"), paste0(...)); cat(s, "\n")
                        cat(s, "\n", file = LOGF, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) stop("ASSERTION FAILED: ", msg, call. = FALSE)

MODELS <- c(CAD_BMI_T2D = "CAD", CAD_full = "CAD", HF_via_CAD = "HF", Stroke_full = "Stroke")
NSNP_SHIPPED <- c(CAD_BMI_T2D = 287, CAD_full = 286, HF_via_CAD = 285, Stroke_full = 315)
shipped_rob <- read.csv(file.path(RES, "mvmr_robust.csv"), stringsAsFactors = FALSE)
shipped_cas <- read.csv(file.path(RES, "mvmr_cascade.csv"), stringsAsFactors = FALSE)
stopif(nrow(shipped_rob) != 12 || nrow(shipped_cas) != 12, "shipped tables do not have 12 rows")
logm("=== 17b_mvmr_robust_cov.R  B=", B, "  outdir=", OUTDIR, " ===")

## ---------------- sampling-correlation matrices from 17n ----------------
mats <- read.csv(MATCSV, stringsAsFactors = FALSE)
getR <- function(estimator, traits) {
  m <- mats[mats$estimator == estimator, ]
  stopif(nrow(m) != 5, paste("matrix", estimator, "missing or not 5x5"))
  R <- as.matrix(m[, c("BMI", "T2D", "LDL", "SBP", "CAD")]); rownames(R) <- m$trait
  R <- R[traits, traits, drop = FALSE]
  stopif(any(abs(diag(R) - 1) > 1e-9), "matrix diagonal is not 1")
  stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0, paste("matrix", estimator, "not PD"))
  R
}
cs <- function(rho, K) { R <- matrix(rho, K, K); diag(R) <- 1
  stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0, "common-rho matrix not PD"); R }

## ---------------- qhet objective: MVMR 0.4.8 Qtemp, vectorised ----------------
qtemp_fast <- function(bx, sebx, by, seby, pcor) {
  L <- nrow(bx); K <- ncol(bx); s2y <- seby^2
  quadf <- function(b) { M <- sweep(sebx, 2, b, `*`); rowSums((M %*% pcor) * M) }
  Qb <- function(b, tau2) { w <- s2y + quadf(b) + tau2; sum((by - bx %*% b)^2 / w) }
  PL <- function(tau2) { bc <- stats::optim(rep(0, K), function(b) Qb(b, tau2))
                         w <- s2y + quadf(bc$par) + tau2
                         (sum((by - bx %*% bc$par)^2 / w) - (L - 2))^2 }
  tau <- stats::optimize(PL, interval = c(-10, 10))$minimum
  fit <- stats::optim(rep(0, K), function(b) Qb(b, tau))
  w <- s2y + quadf(fit$par) + tau
  list(b = fit$par, tau2 = tau, conv = fit$convergence, Q = fit$value, minw = min(w))
}
## diagnostic only: the same estimator with the heterogeneity term solved exactly (tau2 >= 0, Q = L - 2)
qtemp_solved <- function(bx, sebx, by, seby, pcor) {
  L <- nrow(bx); K <- ncol(bx); s2y <- seby^2
  quadf <- function(b) { M <- sweep(sebx, 2, b, `*`); rowSums((M %*% pcor) * M) }
  Qb <- function(b, tau2) { w <- s2y + quadf(b) + tau2; sum((by - bx %*% b)^2 / w) }
  b0 <- qr.solve(bx / seby, by / seby)
  Qmin <- function(tau2) { o <- stats::optim(b0, function(b) Qb(b, tau2), method = "BFGS",
                                             control = list(reltol = 1e-12, maxit = 1000)); o }
  g <- function(lt) Qmin(exp(lt))$value - (L - 2)
  q0 <- Qmin(0)$value
  tau <- if (q0 <= L - 2) 0 else exp(stats::uniroot(g, c(log(1e-12), log(1)), tol = 1e-10)$root)
  o <- Qmin(tau)
  list(b = o$par, tau2 = tau, conv = o$convergence, Q = o$value)
}

cl <- NULL
get_cl <- function() { if (is.null(cl)) { cl <<- makePSOCKcluster(NCORES) }; cl }

boot_qhet <- function(name, setting, bx, sebx, by, seby, pcor) {
  ck <- file.path(CKDIR, sprintf("%s__%s__B%d.rds", name, setting, B))
  if (file.exists(ck)) { logm("  [boot] resumed ", basename(ck)); return(readRDS(ck)) }
  K <- ncol(bx); qf <- qtemp_fast
  stat <- function(d, i) { f <- qf(bx[i, , drop = FALSE], sebx[i, , drop = FALSE], by[i], seby[i], pcor)
                           c(f$b, f$conv, f$tau2) }
  set.seed(SEED)                     # same resamples for every pcor setting of a model (common random numbers)
  t0 <- Sys.time()
  bo <- boot(data = data.frame(id = seq_len(nrow(bx))), statistic = stat, R = B,
             parallel = "snow", ncpus = NCORES, cl = get_cl())
  logm(sprintf("  [boot] %s %s: B=%d in %.1f min; non-converged fits %d", name, setting, B,
               as.numeric(Sys.time() - t0, units = "mins"), sum(bo$t[, K + 1] != 0)))
  saveRDS(bo, ck)
  bo
}

summ_boot <- function(bo, k) {
  tk <- bo$t[, k]; stopif(any(!is.finite(tk)), "non-finite bootstrap replicate")
  pct <- quantile(tk, c(0.025, 0.975), names = FALSE, type = 6)
  bca <- tryCatch(boot.ci(bo, type = "bca", index = k)$bca[4:5], error = function(e) c(NA, NA))
  h <- floor(length(tk) / 2)
  p1 <- quantile(tk[1:h], c(0.025, 0.975), names = FALSE, type = 6)
  p2 <- quantile(tk[(h + 1):length(tk)], c(0.025, 0.975), names = FALSE, type = 6)
  c(b = bo$t0[k], se = sd(tk), pct_lo = pct[1], pct_hi = pct[2], bca_lo = bca[1], bca_hi = bca[2],
    halfsplit_maxdiff = max(abs(p1 - p2)), p_boot_two_sided = min(1, 2 * min(mean(tk <= 0), mean(tk >= 0))))
}

long <- list(); fl <- list(); cmp <- list(); diag_rows <- list()
for (name in names(MODELS)) {
  outc <- MODELS[[name]]
  d <- read.delim(file.path(MVDIR, paste0("model_", name, ".tsv")), stringsAsFactors = FALSE)
  stopif(nrow(d) != NSNP_SHIPPED[[name]], paste(name, "nSNP", nrow(d), "!= shipped", NSNP_SHIPPED[[name]]))
  bx_cols <- grep("^bx_", names(d), value = TRUE); se_cols <- grep("^se_", names(d), value = TRUE)
  expos <- sub("^bx_", "", bx_cols); stopif(!identical(expos, sub("^se_", "", se_cols)), "bx/se column order")
  K <- length(expos)
  BX <- as.matrix(d[, bx_cols]); BXse <- as.matrix(d[, se_cols]); BY <- d$by; BYse <- d$sey; w <- 1 / BYse^2
  stopif(any(!is.finite(BX)) || any(!is.finite(BXse)) || any(!is.finite(BY)) || any(!is.finite(BYse)), "non-finite input")
  logm("--- ", name, ": ", outc, " ~ ", paste(expos, collapse = " + "), "  (nSNP=", nrow(d), ")")

  ## IVW and MVMR-Egger, exactly as script 17
  ivws <- summary(lm(BY ~ 0 + BX, weights = w))$coefficients
  orient <- sign(BX[, 1]); orient[orient == 0] <- 1
  eggs <- summary(lm(I(BY * orient) ~ I(BX * orient), weights = w))$coefficients
  sr <- shipped_rob[shipped_rob$model == name, ]; sc <- shipped_cas[shipped_cas$model == name, ]
  stopif(!identical(sr$exposure, expos) || !identical(sc$exposure, expos), paste(name, "exposure order vs shipped"))
  stopif(max(abs(ivws[, 1] - sr$ivw_b)) > 1e-10, paste(name, "IVW b does not reproduce shipped"))
  stopif(max(abs(eggs[-1, 1] - sr$egger_b)) > 1e-10, paste(name, "Egger b does not reproduce shipped"))
  stopif(abs(eggs[1, 1] - sr$egger_intercept[1]) > 1e-12, paste(name, "Egger intercept does not reproduce shipped"))
  stopif(max(abs(ivws[, 1] - sc$direct_b)) > 1e-10 || max(abs(ivws[, 2] - sc$direct_se)) > 1e-10,
         paste(name, "IVW does not reproduce mvmr_cascade direct_b/se"))

  rin <- format_mvmr(BXGs = BX, BYG = BY, seBXGs = BXse, seBYG = BYse, RSID = d$SNP)
  ## pcor settings
  P <- list(est = getR("mle_t1", expos), identity = diag(K), `cs-0.3` = cs(-0.3, K), `cs+0.3` = cs(0.3, K),
            naive_all5 = getR("naive_all5", expos), inv_unitvar = getR("inv_unitvar", expos), corBX_shipped = cor(BX))
  for (s in names(P)) dimnames(P[[s]]) <- list(expos, expos)

  ## known-answer: package qhet with cor(BX) reproduces shipped qhet_b; vectorised Qtemp reproduces the package
  pk_cor <- suppressWarnings(qhet_mvmr(rin, P$corBX_shipped, CI = FALSE, iterations = 50))[, 1]
  stopif(max(abs(pk_cor - sr$qhet_b)) > 1e-8, paste(name, "qhet_mvmr(cor(BX)) does not reproduce shipped qhet_b"))
  pk_I <- suppressWarnings(qhet_mvmr(rin, P$identity, CI = FALSE, iterations = 50))[, 1]
  f_cor <- qtemp_fast(BX, BXse, BY, BYse, P$corBX_shipped); f_I <- qtemp_fast(BX, BXse, BY, BYse, P$identity)
  stopif(max(abs(f_cor$b - pk_cor)) > 1e-6 || max(abs(f_I$b - pk_I)) > 1e-6,
         paste(name, "vectorised Qtemp does not reproduce qhet_mvmr"))
  logm("  [KAT] IVW/Egger/qhet(cor(BX)) reproduce shipped; vectorised Qtemp == qhet_mvmr (max diff ",
       signif(max(abs(f_cor$b - pk_cor), abs(f_I$b - pk_I)), 2), ")")

  ## conditional F
  invisible(suppressWarnings(capture.output(x0 <- strength_mvmr(rin, gencov = 0))))
  F0 <- as.numeric(x0[1, ])
  stopif(max(abs(F0 - sc$cond_F)) > 1e-8, paste(name, "strength_mvmr(gencov=0) does not reproduce shipped cond_F"))
  Fset <- list(gencov0 = F0)
  for (s in c("identity", "est", "cs-0.3", "cs+0.3", "naive_all5", "inv_unitvar")) {
    invisible(capture.output(x <- strength_mvmr(rin, gencov = phenocov_mvmr(P[[s]], BXse))))
    Fset[[s]] <- as.numeric(x[1, ])
  }
  stopif(max(abs(Fset$identity - F0)) > 1e-8, paste(name, "identity phenocov F != gencov=0 F"))
  for (s in names(Fset)) for (k in seq_len(K))
    fl[[paste(name, s, k)]] <- data.frame(model = name, outcome = outc, exposure = expos[k], nsnp = nrow(d),
      covariance = s, cond_F = Fset[[s]][k], shipped_cond_F = sc$cond_F[k], stringsAsFactors = FALSE)

  ## point estimates for every pcor setting (+ exact-tau diagnostic)
  pts <- lapply(P, function(R) qtemp_fast(BX, BXse, BY, BYse, R))
  for (s in names(P)) {
    sv <- qtemp_solved(BX, BXse, BY, BYse, P[[s]])
    diag_rows[[paste(name, s)]] <- data.frame(model = name, pcor = s, exposure = expos, b_pkg = pts[[s]]$b,
      tau2_pkg = pts[[s]]$tau2, Q_pkg = pts[[s]]$Q, conv_pkg = pts[[s]]$conv, minw_pkg = pts[[s]]$minw,
      b_tau_solved = sv$b, tau2_solved = sv$tau2, Q_solved = sv$Q, target_Q = nrow(d) - 2, stringsAsFactors = FALSE)
  }

  ## IVW / Egger rows
  for (k in seq_len(K)) {
    long[[paste(name, "ivw", k)]] <- data.frame(model = name, outcome = outc, exposure = expos[k], nsnp = nrow(d),
      estimator = "MVMR-IVW", pcor = "not used", b = ivws[k, 1], se = ivws[k, 2], lo = ivws[k, 1] - 1.96 * ivws[k, 2],
      hi = ivws[k, 1] + 1.96 * ivws[k, 2], ci = "normal (lm SE, as shipped)", p = ivws[k, 4], B = NA, n_nonconv = NA,
      halfsplit_maxdiff = NA, stringsAsFactors = FALSE)
    long[[paste(name, "egg", k)]] <- data.frame(model = name, outcome = outc, exposure = expos[k], nsnp = nrow(d),
      estimator = "MVMR-Egger (oriented on first exposure)", pcor = "not used", b = eggs[k + 1, 1], se = eggs[k + 1, 2],
      lo = eggs[k + 1, 1] - 1.96 * eggs[k + 1, 2], hi = eggs[k + 1, 1] + 1.96 * eggs[k + 1, 2],
      ci = "normal (lm SE, as shipped)", p = eggs[k + 1, 4], B = NA, n_nonconv = NA, halfsplit_maxdiff = NA,
      stringsAsFactors = FALSE)
  }
  long[[paste(name, "eggint")]] <- data.frame(model = name, outcome = outc, exposure = "(intercept)", nsnp = nrow(d),
    estimator = "MVMR-Egger intercept", pcor = "not used", b = eggs[1, 1], se = eggs[1, 2], lo = eggs[1, 1] - 1.96 * eggs[1, 2],
    hi = eggs[1, 1] + 1.96 * eggs[1, 2], ci = "normal (lm SE, as shipped)", p = eggs[1, 4], B = NA, n_nonconv = NA,
    halfsplit_maxdiff = NA, stringsAsFactors = FALSE)
  for (s in c("corBX_shipped", "naive_all5", "inv_unitvar")) for (k in seq_len(K))
    long[[paste(name, s, k)]] <- data.frame(model = name, outcome = outc, exposure = expos[k], nsnp = nrow(d),
      estimator = "Q-minimisation (qhet)", pcor = s, b = pts[[s]]$b[k], se = NA, lo = NA, hi = NA, ci = "point only",
      p = NA, B = NA, n_nonconv = NA, halfsplit_maxdiff = NA, stringsAsFactors = FALSE)

  ## bootstrap for the four reported settings
  for (s in c("est", "identity", "cs-0.3", "cs+0.3")) {
    bo <- boot_qhet(name, s, BX, BXse, BY, BYse, P[[s]])
    stopif(max(abs(bo$t0[1:K] - pts[[s]]$b)) > 1e-10, paste(name, s, "boot t0 != point estimate"))
    nnc <- sum(bo$t[, K + 1] != 0)
    for (k in seq_len(K)) {
      sb <- summ_boot(bo, k)
      long[[paste(name, s, k)]] <- data.frame(model = name, outcome = outc, exposure = expos[k], nsnp = nrow(d),
        estimator = "Q-minimisation (qhet)", pcor = s, b = sb[["b"]], se = sb[["se"]], lo = sb[["bca_lo"]], hi = sb[["bca_hi"]],
        ci = sprintf("BCa bootstrap (percentile %.4f to %.4f)", sb[["pct_lo"]], sb[["pct_hi"]]), p = sb[["p_boot_two_sided"]],
        B = B, n_nonconv = nnc, halfsplit_maxdiff = sb[["halfsplit_maxdiff"]], stringsAsFactors = FALSE)
    }
  }
  cmp[[name]] <- list(expos = expos, sr = sr, sc = sc)
}
if (!is.null(cl)) stopCluster(cl)

res <- do.call(rbind, long); rownames(res) <- NULL
Fres <- do.call(rbind, fl); rownames(Fres) <- NULL
dg <- do.call(rbind, diag_rows); rownames(dg) <- NULL
write.csv(res, file.path(OUTDIR, "mvmr_robust_v48.csv"), row.names = FALSE)
write.csv(Fres, file.path(OUTDIR, "condF_v48.csv"), row.names = FALSE)
write.csv(dg, file.path(OUTDIR, "qhet_tau_diagnostic_v48.csv"), row.names = FALSE)

## side-by-side with the shipped tables
g <- function(m, e, est, pc, col) { v <- res[res$model == m & res$exposure == e & res$estimator == est & res$pcor == pc, col]
  stopif(length(v) != 1, paste("lookup", m, e, est, pc, col)); v }
gF <- function(m, e, s) { v <- Fres$cond_F[Fres$model == m & Fres$exposure == e & Fres$covariance == s]
  stopif(length(v) != 1, paste("F lookup", m, e, s)); v }
side <- list()
for (name in names(MODELS)) {
  cc <- cmp[[name]]
  for (k in seq_along(cc$expos)) {
    e <- cc$expos[k]; IV <- "MVMR-IVW"; EG <- "MVMR-Egger (oriented on first exposure)"; QH <- "Q-minimisation (qhet)"
    signs <- sign(c(g(name, e, IV, "not used", "b"), g(name, e, EG, "not used", "b"),
                    sapply(c("est", "identity", "cs-0.3", "cs+0.3"), function(s) g(name, e, QH, s, "b"))))
    excl0 <- function(est, pc) { lo <- g(name, e, est, pc, "lo"); hi <- g(name, e, est, pc, "hi"); lo > 0 || hi < 0 }
    side[[paste(name, e)]] <- data.frame(model = name, outcome = MODELS[[name]], exposure = e,
      ivw_b = g(name, e, IV, "not used", "b"), ivw_lo = g(name, e, IV, "not used", "lo"), ivw_hi = g(name, e, IV, "not used", "hi"),
      egger_b = g(name, e, EG, "not used", "b"), egger_lo = g(name, e, EG, "not used", "lo"), egger_hi = g(name, e, EG, "not used", "hi"),
      qhet_shipped_corBX = cc$sr$qhet_b[k],
      qhet_est_b = g(name, e, QH, "est", "b"), qhet_est_lo = g(name, e, QH, "est", "lo"), qhet_est_hi = g(name, e, QH, "est", "hi"),
      qhet_identity_b = g(name, e, QH, "identity", "b"), qhet_identity_lo = g(name, e, QH, "identity", "lo"), qhet_identity_hi = g(name, e, QH, "identity", "hi"),
      qhet_csm03_b = g(name, e, QH, "cs-0.3", "b"), qhet_csm03_lo = g(name, e, QH, "cs-0.3", "lo"), qhet_csm03_hi = g(name, e, QH, "cs-0.3", "hi"),
      qhet_csp03_b = g(name, e, QH, "cs+0.3", "b"), qhet_csp03_lo = g(name, e, QH, "cs+0.3", "lo"), qhet_csp03_hi = g(name, e, QH, "cs+0.3", "hi"),
      same_sign_all = length(unique(signs)) == 1,
      ivw_excl0 = excl0(IV, "not used"), egger_excl0 = excl0(EG, "not used"), qhet_est_excl0 = excl0(QH, "est"),
      qhet_bounded_excl0_all = all(sapply(c("est", "identity", "cs-0.3", "cs+0.3"), function(s) excl0(QH, s))),
      qhet_bounded_excl0_none = !any(sapply(c("est", "identity", "cs-0.3", "cs+0.3"), function(s) excl0(QH, s))),
      condF_shipped = cc$sc$cond_F[k], condF_gencov0 = gF(name, e, "gencov0"), condF_est = gF(name, e, "est"),
      condF_csm03 = gF(name, e, "cs-0.3"), condF_csp03 = gF(name, e, "cs+0.3"),
      condF_min_bounded = min(gF(name, e, "est"), gF(name, e, "gencov0"), gF(name, e, "cs-0.3"), gF(name, e, "cs+0.3")),
      stringsAsFactors = FALSE)
  }
}
sd_ <- do.call(rbind, side); rownames(sd_) <- NULL
stopif(nrow(sd_) != 12, "side-by-side does not have 12 rows")
write.csv(sd_, file.path(OUTDIR, "mvmr_robust_v48_vs_shipped.csv"), row.names = FALSE)
logm("Wrote mvmr_robust_v48.csv (", nrow(res), " rows), condF_v48.csv (", nrow(Fres), " rows), ",
     "mvmr_robust_v48_vs_shipped.csv (12 rows), qhet_tau_diagnostic_v48.csv (", nrow(dg), " rows)")
print(sd_[, c("model", "exposure", "ivw_b", "egger_b", "qhet_shipped_corBX", "qhet_est_b", "qhet_est_lo", "qhet_est_hi",
              "same_sign_all", "condF_shipped", "condF_est", "condF_min_bounded")], digits = 4)
