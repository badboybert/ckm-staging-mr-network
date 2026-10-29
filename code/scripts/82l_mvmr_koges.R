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
# 82l_mvmr_koges.R  (Paper 4 v4.8, stage A2, task S-K; workstream B, addendum 1)
# 2026-10-21 (v4.8 A2f): renamed from 82k2_mvmr_koges.R (the step id 82k2 does not match the (\d+[a-z]?)_ pattern lib_package reads). Output and log
# file names (logs/82k2*.log, 82k2_known_answer.json, 82k2_prefit_pins.json) are unchanged: they belong to the fit run of 08:12 on 2026-10-21.
#
# Fits the pinned KoGES addendum (results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt; sha256 in v4.8_planning/G0_LOG.md) exactly as
# written: K-primary = HF ~ KoGES BMI + BBJ CAD + AGEN T2D, K-S1 = univariable KoGES BMI, K-S2 = HF ~ KoGES BMI + BBJ CAD; all with
# TPMI heart failure (PheCode 428) as outcome. Spec note results/v48/mvmr_koges_hf_SPEC.txt; clarifications K-1..K-8 in
# results/v48/mvmr_eas_hf_DEVIATIONS.txt (written before this script first read a KoGES outcome beta).
#
# Logic reused from 82b_mvmr_eas.R (copied, not edited there): lm == ivw_mvmr assertion, multiplicative random effects with
# phi = max(1, residual variance), MVMR-Egger oriented on the first exposure with the same floor, conditional F (MVMR 0.4.8
# strength_mvmr + phenocov_mvmr) under gencov 0 / the estimated correlation / unit-variance / literal / common rho -0.3, 0, +0.3,
# pleiotropy_mvmr, Q-minimisation point estimates (vectorised Qtemp asserted equal to qhet_mvmr). Univariable: TwoSampleMR mr()
# exactly as script 39 (IVW, MR-Egger, weighted median; seed 20260718).
#
# Inputs : data/v48_koges/model_K_*.tsv (82k), results/v48/koges_null_corr.tsv (82kn), results/v48/koges_extract_counts.json,
#          results/v48/mvmr_eas_hf_gates.json (primary sign and CI), known-answer inputs from G0 (data/mvmr_eas/model_primary.tsv,
#          model_S1_bmi_cad.tsv, results/v48/eas_null_corr.tsv, results/v48/mvmr_eas_hf.csv, data/instruments/BMI.eas.clumped.tsv,
#          data/harmonised_crosscohort/BBJ_BMI__TPMI_HF.outcome.tsv, results/network_crosscohort_bbj_tpmi.csv).
# Outputs: fit mode  -> results/v48/mvmr_koges_hf.csv, mvmr_koges_hf_gates.json, logs/82k2.log
#          ka mode   -> logs/82k2_ka.log, logs/82k2_known_answer.json (known answers + KoGES structure; NO KoGES outcome column read)
# Usage  : Rscript 82l_mvmr_koges.R [ka|fit]
suppressMessages({library(MVMR); library(TwoSampleMR); library(jsonlite); library(digest)})
BASE <- P4_BASE
KDIR <- file.path(BASE, "data/v48_koges"); GDIR <- file.path(BASE, "data/mvmr_eas")
RES <- file.path(BASE, "results"); V48 <- file.path(RES, "v48")
args <- commandArgs(trailingOnly = TRUE)
MODE <- if (length(args) >= 1) args[1] else "fit"
stopifnot(MODE %in% c("ka", "fit"))
Z <- qnorm(0.975); UV_SEED <- 20260718L
dir.create(file.path(V48, "logs"), recursive = TRUE, showWarnings = FALSE)
LOGF <- file.path(V48, "logs", if (MODE == "ka") "82k2_ka.log" else "82k2.log")
logm <- function(...) { s <- sprintf("[%s] %s", format(Sys.time(), "%H:%M:%S"), paste0(...)); cat(s, "\n")
                        cat(s, "\n", file = LOGF, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("ASSERTION FAILED: ", msg); stop("ASSERTION FAILED: ", msg, call. = FALSE) }
fmt_t <- function(t) format(t, "%Y-%m-%d %H:%M:%OS3 %z")
quiet <- function(expr) { invisible(capture.output(v <- suppressWarnings(suppressMessages(expr)))); v }
sha_f <- function(p) digest(file = p, algo = "sha256")
T0 <- Sys.time()
logm("=== 82l_mvmr_koges.R  mode=", MODE, " ===")
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("82l_mvmr_koges.R", c("results/v48/mvmr_koges_hf_SPEC.txt", "results/v48/mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt", "results/v48/mvmr_eas_hf_DEVIATIONS.txt"), outputs = c("results/v48/mvmr_koges_hf.csv", "results/v48/mvmr_koges_hf_gates.json"), log = function(l) logm(l))

## ------------------------------------------------------------------------------------------------------------
## 0. ORDER CHECK: addendum unchanged; older than every KoGES input and every output of this task
## ------------------------------------------------------------------------------------------------------------
ADD1 <- file.path(V48, "mvmr_eas_hf_PRESPEC_ADD1_KoGES.txt")
ADD1_SHA <- "bc94a6b82bf4358397c0d7e41525560ed57ac6d03e3a04e218e93712d71c8343"
PRESPEC <- file.path(V48, "mvmr_eas_hf_PRESPEC.txt")
PRESPEC_SHA <- "4eba8fa804bccf9bb665f3cd9d5649e87ec64214627abd66748cd9bdb3e10dc9"
stopif(sha_f(ADD1) != ADD1_SHA, "addendum sha256 changed")
stopif(sha_f(PRESPEC) != PRESPEC_SHA, "primary prespecification sha256 changed")
am <- file.info(ADD1)$mtime
kin <- c(list.files(KDIR, recursive = TRUE, full.names = TRUE, all.files = TRUE, no.. = TRUE),
         file.path(V48, c("koges_extract_counts.json", "koges_mvmr_extract_SPEC.txt", "koges_null_corr.tsv",
                          "koges_null_corr_meta.json", "mvmr_koges_hf_SPEC.txt")),
         file.path(V48, "logs", c("82k.log", "82kn.log")),
         file.path(BASE, "scripts", c("82k_mvmr_koges_extract.py", "82m_null_corr_koges.py", "82l_mvmr_koges.R")))
stopif(any(!file.exists(kin)), paste("missing input(s):", paste(kin[!file.exists(kin)], collapse = "; ")))
stopif(length(kin) < 40, paste("KoGES input enumeration too small:", length(kin)))
mtk <- file.info(kin)$mtime
stopif(any(mtk <= am), paste("file(s) older than the addendum:", paste(basename(kin[mtk <= am]), collapse = "; ")))
OUTS <- file.path(V48, c("mvmr_koges_hf.csv", "mvmr_koges_hf_gates.json"))
pre <- OUTS[file.exists(OUTS)]
stopif(length(pre) && any(file.info(pre)$mtime <= am), "an existing output is older than the addendum")
order_rec <- list(checked_at = fmt_t(Sys.time()), addendum_sha256 = ADD1_SHA, addendum_mtime = fmt_t(am),
                  primary_prespec_sha256 = PRESPEC_SHA, n_inputs_checked = length(kin),
                  earliest_input = basename(kin[which.min(mtk)]), earliest_input_mtime = fmt_t(min(mtk)),
                  outputs_existing_at_start = length(pre),
                  verdict = "addendum unchanged and older than every KoGES input checked and every existing output")
logm("[ORDER] addendum sha256 ", substr(ADD1_SHA, 1, 12), "... == pinned; mtime ", fmt_t(am), " < earliest of ", length(kin),
     " inputs (", basename(kin[which.min(mtk)]), " ", fmt_t(min(mtk)), "); primary prespec unchanged; ", length(pre),
     " outputs pre-existing")

## pre-fit pins (fit mode only): spec note, DEVIATIONS, scripts and the null correlation exactly as hashed before the fit
PINS <- file.path(V48, "logs", "82k2_prefit_pins.json")
pins_rec <- NULL
if (MODE == "fit") {
  stopif(!file.exists(PINS), "pre-fit pins file missing (run ka mode, then write the pins)")
  pn <- fromJSON(PINS)
  for (f in names(pn$sha256)) {
    p <- file.path(BASE, f); stopif(!file.exists(p), paste("pinned file missing:", f))
    stopif(sha_f(p) != pn$sha256[[f]], paste("pinned file changed since the pins were written:", f))
  }
  stopif(file.info(PINS)$mtime <= am, "pins file older than the addendum")
  pins_rec <- list(pins_file = "results/v48/logs/82k2_prefit_pins.json", pins_mtime = fmt_t(file.info(PINS)$mtime),
                   n_pinned = length(pn$sha256), all_match = TRUE)
  logm("[PINS] ", length(pn$sha256), " pinned files unchanged (pins written ", fmt_t(file.info(PINS)$mtime), ")")
}

## ------------------------------------------------------------------------------------------------------------
## 1. Covariance sets (as 82b COV_SETS), from a null-correlation table with the 82n columns
## ------------------------------------------------------------------------------------------------------------
read_nc <- function(p) { nc <- read.delim(p, stringsAsFactors = FALSE); stopif(nrow(nc) < 6, paste(p, "too short")); nc }
chkPD <- function(R, what) { stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0,
                                    paste(what, "not positive definite")); R }
COV_SETS <- function(nc, expos) {
  getr <- function(a, b, set, col) {
    r <- nc[((nc$trait_a == a & nc$trait_b == b) | (nc$trait_a == b & nc$trait_b == a)) & nc$set == set, col]
    stopif(length(r) != 1 || !is.finite(r), paste("correlation", a, b, set, col, "not found exactly once")); r }
  mkR <- function(set, col) { K <- length(expos); R <- diag(K); dimnames(R) <- list(expos, expos)
    for (i in seq_len(K - 1)) for (j in (i + 1):K) R[i, j] <- R[j, i] <- getr(expos[i], expos[j], set, col)
    chkPD(R, paste(set, col)) }
  cs <- function(rho) { K <- length(expos); R <- matrix(rho, K, K); diag(R) <- 1
    dimnames(R) <- list(expos, expos); chkPD(R, paste("common rho", rho)) }
  list(est = mkR("pair_null", "r_rangecorr_infl"), unitvar = mkR("pair_null", "r_rangecorr"),
       literal = mkR("all3_null", "r_raw"), `cs-0.3` = cs(-0.3), cs0 = cs(0), `cs+0.3` = cs(0.3))
}

## ------------------------------------------------------------------------------------------------------------
## 2. Q-minimisation objective: MVMR 0.4.8 Qtemp, vectorised (copied from 82b / 17b, unchanged)
## ------------------------------------------------------------------------------------------------------------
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

## ------------------------------------------------------------------------------------------------------------
## 3. Fit functions (one code path for the known answers and for KoGES)
## ------------------------------------------------------------------------------------------------------------
G3_LABEL_TPMI <- "possible partial exposure-outcome overlap (expected negligible at F about 30)"
BASE_EST <- list(estimator = NA, pcor = "not used", b = NA, se = NA, lo = NA, hi = NA, p = NA, ci_type = NA,
                 phi = NA, se_unfloored = NA, p_unfloored = NA, B = NA, n_nonconv = NA, pct_lo = NA, pct_hi = NA,
                 halfsplit_maxdiff = NA, uv_meanF = NA, uv_Q = NA, uv_Q_p = NA)
to_df <- function(rows) do.call(rbind, lapply(rows, function(r) as.data.frame(r, stringsAsFactors = FALSE, check.names = FALSE)))

fit_mv <- function(name, d, expos, RS, outcome, role) {
  K <- length(expos)
  BX <- as.matrix(d[, paste0("bx_", expos)]); SX <- as.matrix(d[, paste0("sx_", expos)])
  colnames(BX) <- colnames(SX) <- expos; BY <- d$by; SY <- d$sy; w <- 1 / SY^2
  stopif(any(!is.finite(c(BX, SX, BY, SY))) || any(SX <= 0) || any(SY <= 0), paste(name, "non-finite or non-positive input"))
  own <- sapply(expos, function(e) sum(d[[paste0("own_", e)]] == 1))
  rin <- format_mvmr(BXGs = BX, BYG = BY, seBXGs = SX, seBYG = SY, RSID = d$SNP)
  sm <- summary(lm(BY ~ 0 + BX, weights = w)); cf <- sm$coefficients
  iv <- quiet(ivw_mvmr(rin, gencov = 0))
  stopif(max(abs(iv[, 1] - cf[, 1])) > 1e-10 || max(abs(iv[, 2] - cf[, 2])) > 1e-10, paste(name, "lm != ivw_mvmr"))
  phi_ivw <- sm$sigma^2; se_fe <- cf[, 2] / sm$sigma; se_mre <- se_fe * sqrt(max(1, phi_ivw))
  orient <- sign(BX[, 1]); orient[orient == 0] <- 1
  BXo <- BX * orient; BYo <- BY * orient
  es <- summary(lm(BYo ~ BXo, weights = w)); ec <- es$coefficients
  phi_egg <- es$sigma^2; ese_mre <- ec[, 2] / es$sigma * sqrt(max(1, phi_egg))
  F0 <- as.numeric(quiet(strength_mvmr(rin, gencov = 0))[1, ])
  FS <- lapply(RS, function(R) as.numeric(quiet(strength_mvmr(rin, gencov = phenocov_mvmr(R, SX)))[1, ]))
  stopif(max(abs(FS$cs0 - F0)) > 1e-8, paste(name, "identity phenocov F != gencov = 0 F"))
  stopif(any(!is.finite(unlist(FS))), paste(name, "non-finite conditional F"))
  pl0 <- quiet(pleiotropy_mvmr(rin, gencov = 0)); plE <- quiet(pleiotropy_mvmr(rin, gencov = phenocov_mvmr(RS$est, SX)))
  P <- list(est = RS$est, unitvar = RS$unitvar, literal = RS$literal, identity = RS$cs0,
            `cs-0.3` = RS$`cs-0.3`, `cs+0.3` = RS$`cs+0.3`)
  pk_est <- as.numeric(quiet(qhet_mvmr(rin, P$est, CI = FALSE, iterations = 50))[, 1])
  pk_I   <- as.numeric(quiet(qhet_mvmr(rin, P$identity, CI = FALSE, iterations = 50))[, 1])
  pts <- lapply(P, function(R) qtemp_fast(BX, SX, BY, SY, R))
  stopif(max(abs(pts$est$b - pk_est)) > 1e-6 || max(abs(pts$identity$b - pk_I)) > 1e-6,
         paste(name, "vectorised Qtemp does not reproduce qhet_mvmr"))
  rows <- list()
  common <- function(k) list(model = name, role = role, outcome = outcome, exposures = paste(expos, collapse = "+"),
    exposure = expos[k], nsnp = nrow(d), n_own = own[[k]],
    condF_gencov0 = F0[k], condF_est = FS$est[k], condF_unitvar = FS$unitvar[k], condF_literal = FS$literal[k],
    `condF_cs-0.3` = FS$`cs-0.3`[k], condF_cs0 = FS$cs0[k], `condF_cs+0.3` = FS$`cs+0.3`[k],
    condF_min_bounded = min(FS$`cs-0.3`[k], FS$cs0[k], FS$`cs+0.3`[k]),
    Qpleio_gencov0 = pl0$Qstat, Qpleio_gencov0_p = pl0$Qpval, Qpleio_est = plE$Qstat, Qpleio_est_p = plE$Qpval,
    label = if (expos[k] == "T2D") G3_LABEL_TPMI else "")
  emit <- function(k, ...) { r <- c(common(k), BASE_EST); v <- list(...); r[names(v)] <- v; rows[[length(rows) + 1]] <<- r }
  for (k in seq_len(K)) {
    emit(k, estimator = "MVMR-IVW", b = cf[k, 1], se = se_mre[k], lo = cf[k, 1] - Z * se_mre[k],
         hi = cf[k, 1] + Z * se_mre[k], p = 2 * pnorm(-abs(cf[k, 1] / se_mre[k])),
         ci_type = "normal, multiplicative random effects, phi = max(1, residual variance)", phi = phi_ivw,
         se_unfloored = cf[k, 2], p_unfloored = cf[k, 4])
    emit(k, estimator = paste0("MVMR-Egger (oriented on ", expos[1], ")"), b = ec[k + 1, 1], se = ese_mre[k + 1],
         lo = ec[k + 1, 1] - Z * ese_mre[k + 1], hi = ec[k + 1, 1] + Z * ese_mre[k + 1],
         p = 2 * pnorm(-abs(ec[k + 1, 1] / ese_mre[k + 1])), ci_type = "normal, same floor", phi = phi_egg,
         se_unfloored = ec[k + 1, 2], p_unfloored = ec[k + 1, 4])
    for (s in names(P)) emit(k, estimator = "Q-minimisation (qhet)", pcor = s, b = pts[[s]]$b[k], ci_type = "point only")
  }
  emit(1, exposure = "(intercept)", n_own = NA, estimator = "MVMR-Egger intercept", b = ec[1, 1], se = ese_mre[1],
       lo = ec[1, 1] - Z * ese_mre[1], hi = ec[1, 1] + Z * ese_mre[1], p = 2 * pnorm(-abs(ec[1, 1] / ese_mre[1])),
       ci_type = "normal, same floor", phi = phi_egg, se_unfloored = ec[1, 2], p_unfloored = ec[1, 4],
       condF_gencov0 = NA, condF_est = NA, condF_unitvar = NA, condF_literal = NA, `condF_cs-0.3` = NA, condF_cs0 = NA,
       `condF_cs+0.3` = NA, condF_min_bounded = NA, label = "")
  nm <- function(v) setNames(as.numeric(v), expos)
  list(rows = rows, fit = list(expos = expos, own = own, nsnp = nrow(d), b = nm(cf[, 1]), se = nm(se_mre), phi = phi_ivw,
       egg_b = nm(ec[-1, 1]), egg_int = ec[1, 1], egg_int_p = 2 * pnorm(-abs(ec[1, 1] / ese_mre[1])),
       q_est = nm(pts$est$b), F0 = nm(F0), FS = lapply(FS, nm), Qpleio_est = plE$Qstat, Qpleio_est_p = plE$Qpval))
}

fit_uv <- function(name, h, outcome, role, expo) {
  stopif(nrow(h) < 3 || any(!h$mr_keep), paste(name, "harmonised data empty or not all mr_keep"))
  set.seed(UV_SEED)
  m <- quiet(mr(h, method_list = c("mr_ivw", "mr_egger_regression", "mr_weighted_median")))
  pl <- quiet(mr_pleiotropy_test(h)); het <- quiet(mr_heterogeneity(h, method_list = "mr_ivw"))
  gv <- function(meth, col) { v <- m[m$method == meth, col]; stopif(length(v) != 1, paste(name, meth, "missing")); v }
  s <- summary(lm(h$beta.outcome ~ 0 + h$beta.exposure, weights = 1 / h$se.outcome^2))
  b_l <- s$coefficients[1, 1]; se_l <- s$coefficients[1, 2] / min(1, s$sigma)
  stopif(abs(b_l - gv("Inverse variance weighted", "b")) > 1e-10 || abs(se_l - gv("Inverse variance weighted", "se")) > 1e-10,
         paste(name, "TwoSampleMR IVW != lm with the phi floor"))
  meanF <- mean((h$beta.exposure / h$se.exposure)^2)
  base <- list(model = name, role = role, outcome = outcome, exposures = expo, exposure = expo, nsnp = nrow(h), n_own = nrow(h),
               condF_gencov0 = NA, condF_est = NA, condF_unitvar = NA, condF_literal = NA, `condF_cs-0.3` = NA, condF_cs0 = NA,
               `condF_cs+0.3` = NA, condF_min_bounded = NA, Qpleio_gencov0 = NA, Qpleio_gencov0_p = NA, Qpleio_est = NA,
               Qpleio_est_p = NA, label = "")
  rows <- list()
  emit <- function(...) { r <- c(base, BASE_EST); v <- list(...); r[names(v)] <- v; r$uv_meanF <- meanF
                          r$uv_Q <- het$Q[1]; r$uv_Q_p <- het$Q_pval[1]; rows[[length(rows) + 1]] <<- r }
  for (mm in c("Inverse variance weighted", "Weighted median", "MR Egger")) {
    b <- gv(mm, "b"); se <- gv(mm, "se")
    emit(estimator = paste0(mm, " (TwoSampleMR)"), b = b, se = se, lo = b - Z * se, hi = b + Z * se, p = gv(mm, "pval"),
         ci_type = switch(mm, "Inverse variance weighted" = "normal; SE / min(1, sigma) (multiplicative random effects floor)",
                          "Weighted median" = "normal; bootstrap SE, 1,000 draws, seed 20260718",
                          "MR Egger" = "normal CI; SE / min(1, sigma); P t-based (package)"),
         phi = if (mm == "Weighted median") NA else if (mm == "MR Egger") NA else s$sigma^2,
         B = if (mm == "Weighted median") 1000 else NA)
  }
  emit(exposure = "(intercept)", estimator = "MR Egger intercept (TwoSampleMR)", b = pl$egger_intercept[1], se = pl$se[1],
       lo = pl$egger_intercept[1] - Z * pl$se[1], hi = pl$egger_intercept[1] + Z * pl$se[1], p = pl$pval[1],
       ci_type = "normal CI; P t-based (package)")
  list(rows = rows, fit = list(nsnp = nrow(h), ivw_b = gv("Inverse variance weighted", "b"), ivw_se = gv("Inverse variance weighted", "se"),
       ivw_p = gv("Inverse variance weighted", "pval"), wm_b = gv("Weighted median", "b"), wm_se = gv("Weighted median", "se"),
       egger_b = gv("MR Egger", "b"), egger_se = gv("MR Egger", "se"), egger_intercept = pl$egger_intercept[1],
       egger_intercept_p = pl$pval[1], Q = het$Q[1], Q_p = het$Q_pval[1], meanF = meanF, phi = s$sigma^2))
}

## harmonised univariable data from a panel-aligned matrix (exposure and outcome already on the same effect allele)
h_from_matrix <- function(d, expo, n_const, phen) {
  e <- quiet(format_data(data.frame(SNP = d$SNP, beta = d[[paste0("bx_", expo)]], se = d[[paste0("sx_", expo)]],
             effect_allele = d$ea, other_allele = d$nea, eaf = d[[paste0("eaf_", expo)]], pval = d[[paste0("p_", expo)]],
             N = n_const, Phenotype = phen, stringsAsFactors = FALSE), type = "exposure", snp_col = "SNP", beta_col = "beta",
             se_col = "se", effect_allele_col = "effect_allele", other_allele_col = "other_allele", eaf_col = "eaf",
             pval_col = "pval", samplesize_col = "N", phenotype_col = "Phenotype"))
  o <- quiet(format_data(data.frame(SNP = d$SNP, beta = d$by, se = d$sy, effect_allele = d$ea, other_allele = d$nea,
             eaf = d$eaf_out, pval = d$p_out, Phenotype = "TPMI_HF", stringsAsFactors = FALSE), type = "outcome",
             snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
             other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", phenotype_col = "Phenotype"))
  h <- quiet(harmonise_data(e, o, action = 2)); h <- h[h$mr_keep, ]
  stopif(nrow(h) != nrow(d), paste("harmonise_data kept", nrow(h), "of", nrow(d), "matrix rows"))
  mm <- match(d$SNP, h$SNP)
  stopif(any(is.na(mm)) || max(abs(h$beta.outcome[mm] - d$by)) > 0 || max(abs(h$beta.exposure[mm] - d[[paste0("bx_", expo)]])) > 0,
         "harmonise_data changed an allele orientation of a panel-aligned matrix")
  h
}

## the interpretation rule of the addendum, as a pure function (mutation-tested below)
SENT_PERSIST <- "The association persisted when BMI was instrumented in a population-based East Asian GWAS without disease adjustment."
verdict_k <- function(nsnp, own_kbmi, F_est, b, lo, hi, primary_sign) {
  KG1 <- nsnp >= 50 && own_kbmi >= 15
  KG2 <- F_est >= 10
  excl <- lo > 0 || hi < 0
  v <- if (!KG1 || !KG2) "not estimable" else if (!excl) "inconclusive" else
       if (sign(b) == primary_sign) "persisted" else "opposite sign (not covered by the pinned rule)"
  list(K_G1 = KG1, K_G2 = KG2, ci_excludes_zero = excl, verdict = v,
       sentence = switch(v, persisted = SENT_PERSIST, inconclusive = "inconclusive (never evidence against the primary)",
                         `not estimable` = "not estimable: counts and F reported; the M3c caveat stays in Methods",
                         "none licensed; flag to the main session (K-4)"))
}

## ------------------------------------------------------------------------------------------------------------
## 4. KNOWN ANSWERS (G0 inputs through the identical functions) and the verdict mutation test
## ------------------------------------------------------------------------------------------------------------
num_cols <- c("nsnp", "n_own", "condF_gencov0", "condF_est", "condF_unitvar", "condF_literal", "condF_cs-0.3", "condF_cs0",
              "condF_cs+0.3", "condF_min_bounded", "Qpleio_gencov0", "Qpleio_gencov0_p", "Qpleio_est", "Qpleio_est_p",
              "b", "se", "lo", "hi", "p", "phi", "se_unfloored", "p_unfloored")
ship <- read.csv(file.path(V48, "mvmr_eas_hf.csv"), stringsAsFactors = FALSE, check.names = FALSE)
nc_g0 <- read_nc(file.path(V48, "eas_null_corr.tsv"))
ka <- list()
for (nm0 in c("primary", "S1_bmi_cad")) {
  expos <- if (nm0 == "primary") c("BMI", "CAD", "T2D") else c("BMI", "CAD")
  d0 <- read.delim(file.path(GDIR, paste0("model_", nm0, ".tsv")), stringsAsFactors = FALSE)
  f0 <- fit_mv(nm0, d0, expos, COV_SETS(nc_g0, expos), "TPMI HF (PheCode 428)", "known answer")
  mine <- to_df(f0$rows)
  n_cmp <- 0; worst <- 0
  for (i in seq_len(nrow(mine))) {
    r <- mine[i, ]
    s <- ship[ship$model == nm0 & ship$exposure == r$exposure & ship$estimator == r$estimator & ship$pcor == r$pcor, ]
    stopif(nrow(s) != 1, paste("KA", nm0, r$exposure, r$estimator, r$pcor, ": shipped row not found exactly once"))
    for (cc in num_cols) {
      a <- as.numeric(r[[cc]]); bb <- as.numeric(s[[cc]])
      stopif(is.na(a) != is.na(bb), paste("KA", nm0, r$exposure, r$estimator, r$pcor, cc, "NA pattern differs"))
      if (!is.na(a)) { dlt <- abs(a - bb) / max(1, abs(bb)); worst <- max(worst, dlt)
        stopif(dlt > 1e-8, sprintf("KA %s %s %s %s %s: mine %.12g vs shipped %.12g", nm0, r$exposure, r$estimator, r$pcor, cc, a, bb))
        n_cmp <- n_cmp + 1 }
    }
  }
  n_ship <- sum(ship$model == nm0 & !grepl("bootstrap", ship$pcor))
  stopif(nrow(mine) != n_ship, paste("KA", nm0, "row count", nrow(mine), "!= shipped non-bootstrap rows", n_ship))
  ka[[nm0]] <- list(rows = nrow(mine), values_compared = n_cmp, max_rel_diff = worst)
  logm(sprintf("[KA] G0 %s refit through fit_mv(): %d rows, %d values equal to mvmr_eas_hf.csv (max rel diff %.1e)",
               nm0, nrow(mine), n_cmp, worst))
  if (nm0 == "primary") f0_primary <- f0$fit
}
## univariable path: script 39's inputs through fit_uv() must reproduce the shipped BMI -> TPMI HF row
fmt_exp <- function(f) format_data(read.delim(f, stringsAsFactors = FALSE), type = "exposure",
  snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
  other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", samplesize_col = "N", phenotype_col = "Phenotype")
fmt_out <- function(f) format_data(read.delim(f, stringsAsFactors = FALSE), type = "outcome",
  snp_col = "SNP", beta_col = "beta", se_col = "se", effect_allele_col = "effect_allele",
  other_allele_col = "other_allele", eaf_col = "eaf", pval_col = "pval", phenotype_col = "Phenotype")
e39 <- quiet(fmt_exp(file.path(BASE, "data/instruments/BMI.eas.clumped.tsv")))
o39 <- quiet(fmt_out(file.path(BASE, "data/harmonised_crosscohort/BBJ_BMI__TPMI_HF.outcome.tsv")))
h39 <- quiet(harmonise_data(e39, o39, action = 2)); h39 <- h39[h39$mr_keep, ]
u39 <- fit_uv("KA_uv", h39, "TPMI HF", "known answer", "BMI")$fit
cc39 <- read.csv(file.path(RES, "network_crosscohort_bbj_tpmi.csv"), stringsAsFactors = FALSE)
r39 <- cc39[cc39$exposure == "BMI" & cc39$outcome == "HF", ]
stopif(nrow(r39) != 1, "shipped BMI -> HF row not found exactly once")
stopif(u39$nsnp != r39$nsnp, paste("KA uv nsnp", u39$nsnp, "!=", r39$nsnp))
for (cc in c("ivw_b", "ivw_se", "ivw_p", "egger_b", "egger_intercept", "egger_intercept_p", "wm_b", "Q", "Q_p")) {
  a <- u39[[cc]]; bb <- r39[[cc]]
  stopif(abs(a - bb) / max(1e-300, abs(bb)) > 1e-8, sprintf("KA uv %s: mine %.12g vs shipped %.12g", cc, a, bb))
}
ka$univariable <- list(nsnp = u39$nsnp, ivw_b = u39$ivw_b, ivw_se = u39$ivw_se, wm_b = u39$wm_b, egger_b = u39$egger_b,
                       compared = "ivw_b, ivw_se, ivw_p, egger_b, egger_intercept, egger_intercept_p, wm_b, Q, Q_p (rel 1e-8)")
logm(sprintf("[KA] univariable BBJ BMI -> TPMI HF through fit_uv(): nSNP %d, IVW %+.4f (SE %.4f), WM %+.4f, Egger %+.4f == network_crosscohort_bbj_tpmi.csv",
             u39$nsnp, u39$ivw_b, u39$ivw_se, u39$wm_b, u39$egger_b))
## the matrix-to-TwoSampleMR builder on a G0 matrix (exercises h_from_matrix; no shipped number to match, so only the
## IVW identity with an lm on the same rows is asserted)
d0s <- read.delim(file.path(GDIR, "model_S1_bmi_cad.tsv"), stringsAsFactors = FALSE); d0s <- d0s[d0s$own_BMI == 1, ]
h0s <- h_from_matrix(d0s, "BMI", 1L, "BBJ_BMI")
u0s <- fit_uv("KA_matrix_builder", h0s, "TPMI HF", "known answer", "BMI")$fit
l0s <- summary(lm(d0s$by ~ 0 + d0s$bx_BMI, weights = 1 / d0s$sy^2))$coefficients[1, 1]
stopif(abs(u0s$ivw_b - l0s) > 1e-12, "h_from_matrix: IVW on the harmonised frame != lm on the matrix rows")
logm(sprintf("[KA] h_from_matrix on G0 S1 own-BMI rows (%d): IVW equals lm on the matrix (%+.4f)", nrow(d0s), u0s$ivw_b))
## verdict function: real G0 primary refit, then one constructed input per outcome (each must trip its own branch)
g0g <- fromJSON(file.path(V48, "mvmr_eas_hf_gates.json"))
PRIM <- list(b = g0g$primary$bmi_b, lo = g0g$primary$bmi_lo, hi = g0g$primary$bmi_hi)
stopif(abs(PRIM$b - f0_primary$b[["BMI"]]) > 1e-10, "gates JSON primary BMI != refit")
psign <- sign(PRIM$b)
v_real <- verdict_k(f0_primary$nsnp, f0_primary$own[["BMI"]], f0_primary$FS$est[["BMI"]], f0_primary$b[["BMI"]],
                    f0_primary$b[["BMI"]] - Z * f0_primary$se[["BMI"]], f0_primary$b[["BMI"]] + Z * f0_primary$se[["BMI"]], psign)
stopif(v_real$verdict != "persisted", paste("verdict on the G0 primary refit:", v_real$verdict))
MUT <- list(list(a = list(40, 19, 20, 0.3, 0.1, 0.5), want = "not estimable", what = "K-G1 nSNP < 50"),
            list(a = list(164, 14, 20, 0.3, 0.1, 0.5), want = "not estimable", what = "K-G1 own < 15"),
            list(a = list(164, 19, 9.99, 0.3, 0.1, 0.5), want = "not estimable", what = "K-G2 F < 10"),
            list(a = list(164, 19, 20, 0.2, -0.1, 0.5), want = "inconclusive", what = "CI includes zero"),
            list(a = list(164, 19, 20, -0.3, -0.5, -0.1), want = "opposite sign (not covered by the pinned rule)", what = "opposite sign"),
            list(a = list(50, 15, 10, 0.3, 0.1, 0.5), want = "persisted", what = "boundary values pass"))
for (mu in MUT) { v <- do.call(verdict_k, c(mu$a, list(psign)))
  stopif(v$verdict != mu$want, paste("verdict mutation", mu$what, "gave", v$verdict)) }
ka$verdict <- list(g0_primary_refit = v_real$verdict, mutations_passed = length(MUT))
logm("[KA] verdict_k: G0 primary refit -> 'persisted'; ", length(MUT), "/", length(MUT), " constructed inputs hit their own branch")

## ------------------------------------------------------------------------------------------------------------
## 5. KoGES inputs: null correlation, counts, matrices (ka mode: structure only, outcome columns NOT read)
## ------------------------------------------------------------------------------------------------------------
nc_k <- read_nc(file.path(V48, "koges_null_corr.tsv"))
stopif(nrow(nc_k) != 6 || !setequal(unique(c(nc_k$trait_a, nc_k$trait_b)), c("KBMI", "CAD", "T2D")) ||
       sum(nc_k$set == "all3_null") != 3 || sum(nc_k$set == "pair_null") != 3, "koges_null_corr.tsv structure")
RK3 <- COV_SETS(nc_k, c("KBMI", "CAD", "T2D")); RK2 <- COV_SETS(nc_k, c("KBMI", "CAD"))
for (s in c("est", "unitvar", "literal"))
  logm("[COV KoGES] ", s, ": KBMI-CAD ", sprintf("%+.4f", RK3[[s]]["KBMI", "CAD"]), "  KBMI-T2D ", sprintf("%+.4f", RK3[[s]]["KBMI", "T2D"]),
       "  CAD-T2D ", sprintf("%+.4f", RK3[[s]]["CAD", "T2D"]))
CJ <- fromJSON(file.path(V48, "koges_extract_counts.json"))$models
KMOD <- list(K_primary = list(expos = c("KBMI", "CAD", "T2D"), role = "K-primary", RS = RK3),
             K_S2_kbmi_cad = list(expos = c("KBMI", "CAD"), role = "K-S2", RS = RK2),
             K_S1_univariable = list(expos = "KBMI", role = "K-S1", RS = NULL))
OUTCOLS <- c("by", "sy", "p_out", "eaf_out")
read_matrix <- function(name, with_outcome) {
  f <- file.path(KDIR, paste0("model_", name, ".tsv"))
  hdr <- strsplit(readLines(f, n = 1), "\t")[[1]]
  stopif(!all(OUTCOLS %in% hdr), paste(name, "outcome columns missing"))
  cc <- ifelse(hdr %in% OUTCOLS & !with_outcome, "NULL", NA)
  d <- read.delim(f, stringsAsFactors = FALSE, colClasses = cc)
  cj <- CJ[[name]]; M <- KMOD[[name]]
  stopif(is.null(cj), paste(name, "missing from koges_extract_counts.json"))
  stopif(nrow(d) != cj$final_rows, paste(name, "rows", nrow(d), "!=", cj$final_rows))
  stopif(anyDuplicated(d$SNP) > 0, paste(name, "duplicate SNP"))
  own <- sapply(M$expos, function(e) sum(d[[paste0("own_", e)]] == 1))
  stopif(any(own != unlist(cj$own_instruments[M$expos])), paste(name, "own-instrument counts differ from 82k"))
  BX <- as.matrix(d[, paste0("bx_", M$expos), drop = FALSE]); SX <- as.matrix(d[, paste0("sx_", M$expos), drop = FALSE])
  stopif(any(!is.finite(c(BX, SX))) || any(SX <= 0), paste(name, "non-finite or non-positive exposure input"))
  stopif(!with_outcome && any(OUTCOLS %in% names(d)), "outcome columns were read in ka mode")
  list(d = d, own = own)
}
struct <- lapply(names(KMOD), function(nm) { x <- read_matrix(nm, with_outcome = FALSE)
  logm(sprintf("[KoGES structure] %s: %d rows; own %s (outcome columns not read)", nm, nrow(x$d),
               paste(names(x$own), x$own, collapse = ", "))); list(rows = nrow(x$d), own = as.list(x$own)) })
names(struct) <- names(KMOD)

if (MODE == "ka") {
  write_json(list(order_check = order_rec, known_answers = ka, koges_structure = struct,
                  koges_cov = lapply(RK3[c("est", "unitvar", "literal")], function(R) R[upper.tri(R)]),
                  finished = fmt_t(Sys.time())),
             file.path(V48, "logs", "82k2_known_answer.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
  logm("ka mode complete: known answers passed; no KoGES outcome column was read. Next: write the pre-fit pins, then run fit mode.")
  quit(save = "no", status = 0)
}

## ------------------------------------------------------------------------------------------------------------
## 6. FIT (first read of KoGES outcome columns)
## ------------------------------------------------------------------------------------------------------------
logm("[FIT] reading KoGES outcome columns now (first read by this script)")
rows <- list(); fits <- list()
for (nm in c("K_primary", "K_S2_kbmi_cad")) {
  M <- KMOD[[nm]]; x <- read_matrix(nm, with_outcome = TRUE)
  f <- fit_mv(nm, x$d, M$expos, M$RS, "TPMI HF (PheCode 428)", M$role)
  rows <- c(rows, f$rows); fits[[nm]] <- f$fit
  logm(sprintf("  %s: KBMI %+.3f (SE %.3f, phi %.2f) | CAD %+.3f%s | Egger KBMI %+.3f | qhet(est) KBMI %+.3f | F(est) %s",
               nm, f$fit$b[["KBMI"]], f$fit$se[["KBMI"]], f$fit$phi, f$fit$b[["CAD"]],
               if ("T2D" %in% M$expos) sprintf(" | T2D %+.3f", f$fit$b[["T2D"]]) else "", f$fit$egg_b[["KBMI"]],
               f$fit$q_est[["KBMI"]], paste(sprintf("%.1f", unlist(f$fit$FS$est)), collapse = "/")))
}
x1 <- read_matrix("K_S1_univariable", with_outcome = TRUE)
h1 <- h_from_matrix(x1$d, "KBMI", 72298L, "KoGES_BMI")
u1 <- fit_uv("K_S1_univariable", h1, "TPMI HF (PheCode 428)", "K-S1", "KBMI")
rows <- c(rows, u1$rows); fits$K_S1_univariable <- u1$fit
logm(sprintf("  K_S1_univariable: nSNP %d | IVW %+.3f (SE %.3f) | WM %+.3f (SE %.3f) | Egger %+.3f, intercept %+.4f (P %.2g) | mean F %.1f",
             u1$fit$nsnp, u1$fit$ivw_b, u1$fit$ivw_se, u1$fit$wm_b, u1$fit$wm_se, u1$fit$egger_b, u1$fit$egger_intercept,
             u1$fit$egger_intercept_p, u1$fit$meanF))
res <- to_df(rows)
stopif(nrow(res) != (3 * 8 + 1) + (2 * 8 + 1) + 4, paste("result table has", nrow(res), "rows"))
write.csv(res, OUTS[1], row.names = FALSE)

## ------------------------------------------------------------------------------------------------------------
## 7. Gates and interpretation (addendum, verbatim) + sign and overlap with the G0 primary
## ------------------------------------------------------------------------------------------------------------
ci <- function(b, se) c(lo = b - Z * se, hi = b + Z * se)
overlap <- function(lo, hi) !(hi < PRIM$lo || lo > PRIM$hi)
kp <- fits$K_primary; kp_ci <- ci(kp$b[["KBMI"]], kp$se[["KBMI"]])
V <- verdict_k(kp$nsnp, kp$own[["KBMI"]], kp$FS$est[["KBMI"]], kp$b[["KBMI"]], kp_ci[["lo"]], kp_ci[["hi"]], psign)
cmpP <- function(b, lo, hi) list(b = b, lo = lo, hi = hi, same_sign_as_primary = sign(b) == psign,
                                 ci_overlaps_primary_ci = overlap(lo, hi), ci_excludes_zero = lo > 0 || hi < 0)
fF <- function(f, e) c(list(gencov0 = unname(f$F0[[e]])), lapply(f$FS, function(v) unname(v[[e]])))
ks2 <- fits$K_S2_kbmi_cad; ks2_ci <- ci(ks2$b[["KBMI"]], ks2$se[["KBMI"]])
gates <- list(
  addendum_sha256 = ADD1_SHA, order_check = order_rec, prefit_pins = pins_rec, known_answers = ka,
  units = "KoGES BMI: per SD of rank-based inverse-normal-transformed BMI (Nam 2022, PMID 36777999). Primary: per SD of BBJ BMI (disease-adjusted, rank-normalised). Comparison by sign and CI overlap only (addendum).",
  estimated_correlation = "KoGES pair_null r_rangecorr_infl (K-1; as G0 D3-1)",
  covariance = lapply(RK3[c("est", "unitvar", "literal")], function(R) list(KBMI_CAD = R["KBMI", "CAD"], KBMI_T2D = R["KBMI", "T2D"],
                                                                             CAD_T2D = R["CAD", "T2D"])),
  primary_G0 = list(b = PRIM$b, lo = PRIM$lo, hi = PRIM$hi, source = "results/v48/mvmr_eas_hf_gates.json"),
  K_G1 = list(pass = V$K_G1, nsnp = kp$nsnp, own_KBMI = unname(kp$own[["KBMI"]]), own = as.list(kp$own),
              rule = ">= 50 complete union SNPs after clumping and >= 15 own KoGES BMI instruments"),
  K_G2 = list(pass = V$K_G2, condF_KBMI_est = unname(kp$FS$est[["KBMI"]]),
              by_covariance = lapply(fF(kp, "KBMI"), function(v) v >= 10),
              rule = "conditional F for BMI >= 10 under the estimated covariance"),
  K_primary = c(list(se = unname(kp$se[["KBMI"]]), p = 2 * pnorm(-abs(kp$b[["KBMI"]] / kp$se[["KBMI"]])), phi = kp$phi,
                     condF_KBMI = fF(kp, "KBMI"), condF_CAD = fF(kp, "CAD"), condF_T2D = fF(kp, "T2D"),
                     cad = as.list(c(b = kp$b[["CAD"]], se = kp$se[["CAD"]], ci(kp$b[["CAD"]], kp$se[["CAD"]]))),
                     t2d = as.list(c(b = kp$b[["T2D"]], se = kp$se[["T2D"]], ci(kp$b[["T2D"]], kp$se[["T2D"]]))),
                     t2d_label = G3_LABEL_TPMI,
                     descriptive_not_gated = list(egger_KBMI = unname(kp$egg_b[["KBMI"]]), egger_intercept = kp$egg_int,
                                                  egger_intercept_p = kp$egg_int_p, qhet_est_KBMI = unname(kp$q_est[["KBMI"]]),
                                                  Qpleio_est = kp$Qpleio_est, Qpleio_est_p = kp$Qpleio_est_p)),
                cmpP(kp$b[["KBMI"]], kp_ci[["lo"]], kp_ci[["hi"]])),
  interpretation = list(verdict = V$verdict, sentence = V$sentence, ci_excludes_zero = V$ci_excludes_zero,
                        rule = "addendum INTERPRETATION, verbatim; opposite-sign case per K-4",
                        abstract = "unchanged by this sensitivity (addendum); reported in the Supplement regardless of result"),
  K_S2 = c(list(nsnp = ks2$nsnp, own = as.list(ks2$own), se = unname(ks2$se[["KBMI"]]), phi = ks2$phi,
                condF_KBMI = fF(ks2, "KBMI"), condF_CAD = fF(ks2, "CAD"),
                cad = as.list(c(b = ks2$b[["CAD"]], se = ks2$se[["CAD"]], ci(ks2$b[["CAD"]], ks2$se[["CAD"]])))),
           cmpP(ks2$b[["KBMI"]], ks2_ci[["lo"]], ks2_ci[["hi"]])),
  K_S1 = c(u1$fit, list(ivw = cmpP(u1$fit$ivw_b, ci(u1$fit$ivw_b, u1$fit$ivw_se)[["lo"]], ci(u1$fit$ivw_b, u1$fit$ivw_se)[["hi"]]),
                        wm = cmpP(u1$fit$wm_b, ci(u1$fit$wm_b, u1$fit$wm_se)[["lo"]], ci(u1$fit$wm_b, u1$fit$wm_se)[["hi"]]),
                        egger = cmpP(u1$fit$egger_b, ci(u1$fit$egger_b, u1$fit$egger_se)[["lo"]], ci(u1$fit$egger_b, u1$fit$egger_se)[["hi"]]))),
  overlaps = list(KoGES_TPMI = "none (Korea vs Taiwan)", AGEN_T2D_KoGES = "AGEN includes KoGES/KBA: exposure-exposure overlap, carried by the KBMI-T2D null-SNP correlation in the conditional F",
                  AGEN_TPMI = G3_LABEL_TPMI),
  finished = fmt_t(Sys.time()))
write_json(gates, OUTS[2], auto_unbox = TRUE, pretty = TRUE, digits = NA)

## end-of-run order re-check
stopif(sha_f(ADD1) != ADD1_SHA, "addendum changed during the run")
stopif(any(!file.exists(OUTS)) || any(file.info(OUTS)$mtime <= am), "an output is missing or older than the addendum")
logm(sprintf("[GATES] K-G1 %s (nSNP %d; own KBMI %d) | K-G2 %s (KBMI F est %.1f; gencov0 %.1f, unitvar %.1f, literal %.1f, cs-0.3 %.1f, cs+0.3 %.1f)",
             V$K_G1, kp$nsnp, kp$own[["KBMI"]], V$K_G2, kp$FS$est[["KBMI"]], kp$F0[["KBMI"]], kp$FS$unitvar[["KBMI"]],
             kp$FS$literal[["KBMI"]], kp$FS$`cs-0.3`[["KBMI"]], kp$FS$`cs+0.3`[["KBMI"]]))
logm(sprintf("[K-PRIMARY] KBMI %+.3f (95%% CI %+.3f to %+.3f; P %.2g) | same sign as primary %s | CI overlaps primary CI %s",
             kp$b[["KBMI"]], kp_ci[["lo"]], kp_ci[["hi"]], gates$K_primary$p, gates$K_primary$same_sign_as_primary,
             gates$K_primary$ci_overlaps_primary_ci))
logm("[VERDICT] ", V$verdict, " | ", V$sentence)
logm("Wrote mvmr_koges_hf.csv (", nrow(res), " rows) and mvmr_koges_hf_gates.json; addendum re-checked unchanged; ",
     sprintf("%.1f min", as.numeric(Sys.time() - T0, units = "mins")))
