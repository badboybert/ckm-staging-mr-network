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
# 82b_mvmr_eas.R  (Paper 4 v4.8, gate G0 step 3; workstream B, decision D22)
#
# East Asian conditional heart-failure model, fitted as the pinned prespecification says
# (results/v48/mvmr_eas_hf_PRESPEC.txt; sha256 pinned in v4.8_planning/G0_LOG.md). Clarifications D3-1..D3-6 in
# results/v48/mvmr_eas_hf_DEVIATIONS.txt were written before this script first read an outcome beta.
#
# Inputs : data/mvmr_eas/model_*.tsv (82a), results/v48/eas_null_corr.tsv (82n), results/v48/g0_extract_counts.json,
#          results/v48/g0_known_answer.json, results/network_crosscohort_bbj_tpmi.csv (univariable BMI->TPMI HF),
#          data/mvmr/model_HF_via_CAD.tsv + results/mvmr_cascade.csv (European comparator, read only).
# Methods: MVMR 0.4.8 format_mvmr / ivw_mvmr / strength_mvmr / pleiotropy_mvmr / qhet_mvmr / phenocov_mvmr.
#          IVW SE: multiplicative random effects, phi = max(1, residual variance). ivw_mvmr has no floor, so the floor
#          is applied here after asserting the unfloored lm fit equals ivw_mvmr. MVMR-Egger exactly as script 17
#          (oriented on BMI, the first exposure), same floor. Q-minimisation: the qhet objective re-coded as in 17b
#          (vectorised, asserted equal to qhet_mvmr), BCa bootstrap over SNPs (D3-2).
# Outputs: <outdir>/mvmr_eas_hf.csv, mvmr_eas_hf_gates.json, mvmr_eas_hf_qhet_diag.csv, g0_order_check.json,
#          logs/82b.log; bootstrap checkpoints <outdir>/eas_qhet_boot/*.rds (a rerun resumes from them).
# Usage  : Rscript 82b_mvmr_eas.R [B=2000] [outdir=results/v48]
suppressMessages({library(MVMR); library(boot); library(parallel); library(jsonlite); library(digest)})
BASE <- P4_BASE
MDIR <- file.path(BASE, "data/mvmr_eas"); RES <- file.path(BASE, "results"); V48 <- file.path(RES, "v48")
args <- commandArgs(trailingOnly = TRUE)
B      <- if (length(args) >= 1) as.integer(args[1]) else 2000L
OUTDIR <- if (length(args) >= 2) args[2] else V48
SEED <- 20261020L; NCORES <- 8L; Z <- qnorm(0.975)
dir.create(file.path(OUTDIR, "logs"), recursive = TRUE, showWarnings = FALSE)
CKDIR <- file.path(OUTDIR, "eas_qhet_boot"); dir.create(CKDIR, recursive = TRUE, showWarnings = FALSE)
LOGF <- file.path(OUTDIR, "logs", "82b.log")
logm <- function(...) { s <- sprintf("[%s] %s", format(Sys.time(), "%H:%M:%S"), paste0(...)); cat(s, "\n")
                        cat(s, "\n", file = LOGF, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) stop("ASSERTION FAILED: ", msg, call. = FALSE)
fmt_t <- function(t) format(t, "%Y-%m-%d %H:%M:%OS3 %z")
logm("=== 82b_mvmr_eas.R  B=", B, "  outdir=", OUTDIR, " ===")
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("82b_mvmr_eas.R", c("results/v48/mvmr_eas_hf_PRESPEC.txt", "results/v48/mvmr_eas_hf_DEVIATIONS.txt"), outputs = c("results/v48/mvmr_eas_hf.csv", "results/v48/mvmr_eas_hf_gates.json", "results/v48/mvmr_eas_hf_qhet_diag.csv"), log = function(l) logm(l))

## ------------------------------------------------------------------------------------------------------------
## 0. ORDER CHECK, before any outcome beta is read: the prespecification is unchanged and older than every
##    step-2 output and every step-3 output that already exists.
## ------------------------------------------------------------------------------------------------------------
PRESPEC <- file.path(V48, "mvmr_eas_hf_PRESPEC.txt")
PIN_SHA <- "4eba8fa804bccf9bb665f3cd9d5649e87ec64214627abd66748cd9bdb3e10dc9"
sha <- digest(file = PRESPEC, algo = "sha256")
stopif(sha != PIN_SHA, paste("prespecification sha256 changed:", sha))
pm <- file.info(PRESPEC)$mtime
step2 <- c(list.files(MDIR, recursive = TRUE, full.names = TRUE, all.files = TRUE, no.. = TRUE),
           file.path(V48, c("eas_null_corr.tsv", "eas_null_corr_meta.json", "mvmr_eas_hf_DEVIATIONS.txt",
                            "g0_extract_counts.json", "g0_known_answer.json", "g0_verify_matrices.json",
                            "g0_verify_nullcorr.json")),
           file.path(V48, "logs", c("82n.log", "82a.log", "82a_verify.log", "82n_verify.log")),
           file.path(BASE, "scripts", c("82n_null_corr_eas.py", "82a_mvmr_eas_extract.py", "lib_mvmr_eas.py",
                                        "82a_known_answer.py", "82a_known_answer.R", "82a_verify_matrices.py",
                                        "82n_verify_z.py")))
step2 <- step2[!grepl("eas_qhet_boot", step2)]
stopif(any(!file.exists(step2)), paste("missing step-2 file(s):", paste(step2[!file.exists(step2)], collapse = "; ")))
stopif(length(step2) < 60, paste("step-2 file enumeration too small:", length(step2)))
mt2 <- file.info(step2)$mtime
stopif(any(mt2 <= pm), paste("step-2 output older than the prespecification:", paste(step2[mt2 <= pm], collapse = "; ")))
step3_names <- c("mvmr_eas_hf.csv", "mvmr_eas_hf_gates.json", "mvmr_eas_hf_qhet_diag.csv", "mvmr_eas_hf_mediation.txt",
                 "mvmr_eas_hf_mediation.csv")
step3 <- c(file.path(OUTDIR, step3_names), list.files(CKDIR, full.names = TRUE))
step3 <- step3[file.exists(step3)]
mt3 <- if (length(step3)) file.info(step3)$mtime else as.POSIXct(character(0))
stopif(length(step3) && any(mt3 <= pm), "an existing step-3 output is older than the prespecification")
dev_mt <- file.info(file.path(V48, "mvmr_eas_hf_DEVIATIONS.txt"))$mtime
order_rec <- list(checked_at = fmt_t(Sys.time()), prespec_sha256 = sha, prespec_sha256_pinned = PIN_SHA,
                  prespec_mtime = fmt_t(pm), n_step2_files_checked = length(step2),
                  earliest_step2_file = basename(step2[which.min(mt2)]), earliest_step2_mtime = fmt_t(min(mt2)),
                  latest_step2_file = basename(step2[which.max(mt2)]), latest_step2_mtime = fmt_t(max(mt2)),
                  deviations_file_mtime = fmt_t(dev_mt),
                  n_step3_outputs_existing_at_start = length(step3),
                  verdict = "prespecification unchanged and older than every step-2 output and every existing step-3 output")
write_json(order_rec, file.path(OUTDIR, "g0_order_check.json"), auto_unbox = TRUE, pretty = TRUE)
logm("[ORDER] prespec sha256 ", substr(sha, 1, 12), "... == pinned; prespec mtime ", fmt_t(pm), " < earliest of ",
     length(step2), " step-2 files (", basename(step2[which.min(mt2)]), " ", fmt_t(min(mt2)), "); ",
     length(step3), " step-3 outputs pre-existing, all newer. DEVIATIONS mtime ", fmt_t(dev_mt),
     ". Outcome betas not yet read.")

## ------------------------------------------------------------------------------------------------------------
## 1. Sampling-correlation matrices (82n), D3-1
## ------------------------------------------------------------------------------------------------------------
nc <- read.delim(file.path(V48, "eas_null_corr.tsv"), stringsAsFactors = FALSE)
stopif(nrow(nc) < 20, "eas_null_corr.tsv too short")
getr <- function(a, b, set, col) {
  r <- nc[((nc$trait_a == a & nc$trait_b == b) | (nc$trait_a == b & nc$trait_b == a)) & nc$set == set, col]
  stopif(length(r) != 1 || !is.finite(r), paste("correlation", a, b, set, col, "not found exactly once"))
  r }
chkPD <- function(R, what) { stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0,
                                    paste(what, "not positive definite")); R }
mkR <- function(expos, set, col) { K <- length(expos); R <- diag(K); dimnames(R) <- list(expos, expos)
  for (i in seq_len(K - 1)) for (j in (i + 1):K) R[i, j] <- R[j, i] <- getr(expos[i], expos[j], set, col)
  chkPD(R, paste(set, col)) }
cs <- function(rho, expos) { K <- length(expos); R <- matrix(rho, K, K); diag(R) <- 1
  dimnames(R) <- list(expos, expos); chkPD(R, paste("common rho", rho)) }
COV_SETS <- function(expos) list(est = mkR(expos, "pair_null", "r_rangecorr_infl"),
                                 unitvar = mkR(expos, "pair_null", "r_rangecorr"),
                                 literal = mkR(expos, "all3_null", "r_raw"),
                                 `cs-0.3` = cs(-0.3, expos), cs0 = cs(0, expos), `cs+0.3` = cs(0.3, expos))
R3 <- COV_SETS(c("BMI", "CAD", "T2D"))
for (s in c("est", "unitvar", "literal"))
  logm("[COV] ", s, ": BMI-CAD ", sprintf("%+.4f", R3[[s]]["BMI", "CAD"]), "  BMI-T2D ", sprintf("%+.4f", R3[[s]]["BMI", "T2D"]),
       "  CAD-T2D ", sprintf("%+.4f", R3[[s]]["CAD", "T2D"]))

## ------------------------------------------------------------------------------------------------------------
## 2. Q-minimisation objective: MVMR 0.4.8 Qtemp, vectorised (copied from 17b_mvmr_robust_cov.R, unchanged)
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
qtemp_solved <- function(bx, sebx, by, seby, pcor) {   # diagnostic: heterogeneity term solved exactly (17b)
  L <- nrow(bx); K <- ncol(bx); s2y <- seby^2
  quadf <- function(b) { M <- sweep(sebx, 2, b, `*`); rowSums((M %*% pcor) * M) }
  Qb <- function(b, tau2) { w <- s2y + quadf(b) + tau2; sum((by - bx %*% b)^2 / w) }
  b0 <- qr.solve(bx / seby, by / seby)
  Qmin <- function(tau2) stats::optim(b0, function(b) Qb(b, tau2), method = "BFGS",
                                      control = list(reltol = 1e-12, maxit = 1000))
  g <- function(lt) Qmin(exp(lt))$value - (L - 2)
  q0 <- Qmin(0)$value
  tau <- if (q0 <= L - 2) 0 else exp(stats::uniroot(g, c(log(1e-12), log(1)), tol = 1e-10)$root)
  o <- Qmin(tau)
  list(b = o$par, tau2 = tau, conv = o$convergence, Q = o$value)
}
cl <- NULL
get_cl <- function() { if (is.null(cl)) cl <<- makePSOCKcluster(NCORES); cl }
boot_qhet <- function(name, setting, bx, sebx, by, seby, pcor) {
  ck <- file.path(CKDIR, sprintf("%s__qhet_%s__B%d.rds", name, setting, B))
  if (file.exists(ck)) { logm("  [boot] resumed ", basename(ck)); return(readRDS(ck)) }
  K <- ncol(bx); qf <- qtemp_fast
  stat <- function(d, i) { f <- qf(bx[i, , drop = FALSE], sebx[i, , drop = FALSE], by[i], seby[i], pcor)
                           c(f$b, f$conv, f$tau2) }
  set.seed(SEED); t0 <- Sys.time()
  bo <- boot(data = data.frame(id = seq_len(nrow(bx))), statistic = stat, R = B,
             parallel = "snow", ncpus = NCORES, cl = get_cl())
  logm(sprintf("  [boot] %s qhet %s: B=%d in %.1f min; non-converged fits %d", name, setting, B,
               as.numeric(Sys.time() - t0, units = "mins"), sum(bo$t[, K + 1] != 0)))
  saveRDS(bo, ck); bo
}
boot_egger <- function(name, bxo, byo, w) {
  ck <- file.path(CKDIR, sprintf("%s__egger__B%d.rds", name, B))
  if (file.exists(ck)) { logm("  [boot] resumed ", basename(ck)); return(readRDS(ck)) }
  stat <- function(d, i) coef(lm(byo[i] ~ bxo[i, , drop = FALSE], weights = w[i]))
  set.seed(SEED)                                       # same resamples as the qhet bootstrap (D3-3)
  bo <- boot(data = data.frame(id = seq_len(nrow(bxo))), statistic = stat, R = B)
  saveRDS(bo, ck); bo
}
summ_boot <- function(bo, k) {
  tk <- bo$t[, k]; stopif(any(!is.finite(tk)), "non-finite bootstrap replicate")
  pct <- quantile(tk, c(0.025, 0.975), names = FALSE, type = 6)
  bca <- tryCatch(boot.ci(bo, type = "bca", index = k)$bca[4:5], error = function(e) c(NA, NA))
  h <- floor(length(tk) / 2)
  p1 <- quantile(tk[1:h], c(0.025, 0.975), names = FALSE, type = 6)
  p2 <- quantile(tk[(h + 1):length(tk)], c(0.025, 0.975), names = FALSE, type = 6)
  c(b = unname(bo$t0[k]), se = sd(tk), pct_lo = pct[1], pct_hi = pct[2], bca_lo = bca[1], bca_hi = bca[2],
    halfsplit_maxdiff = max(abs(p1 - p2)), p_boot_two_sided = min(1, 2 * min(mean(tk <= 0), mean(tk >= 0))))
}
quiet <- function(expr) { invisible(capture.output(v <- suppressWarnings(suppressMessages(expr)))); v }

## ------------------------------------------------------------------------------------------------------------
## 3. Models (definitions from 82a; counts asserted against g0_extract_counts.json)
## ------------------------------------------------------------------------------------------------------------
CJ <- fromJSON(file.path(V48, "g0_extract_counts.json"))$models
MODELS <- list(
  primary          = list(outcome = "TPMI HF (PheCode 428)", expos = c("BMI", "CAD", "T2D"), role = "primary"),
  S1_bmi_cad       = list(outcome = "TPMI HF (PheCode 428)", expos = c("BMI", "CAD"), role = "S1"),
  S2_enzan_primary = list(outcome = "Enzan 2025 BBJ HF",     expos = c("BMI", "CAD", "T2D"), role = "S2 (primary model)"),
  S2_enzan_S1      = list(outcome = "Enzan 2025 BBJ HF",     expos = c("BMI", "CAD"), role = "S2 (S1 model)"),
  S4_noT2Dsig_bmi  = list(outcome = "TPMI HF (PheCode 428)", expos = c("BMI", "CAD", "T2D"), role = "S4"),
  S5_pool5         = list(outcome = "TPMI HF (PheCode 428)", expos = c("BMI", "CAD", "T2D"), role = "S5"),
  S6_strict_clump  = list(outcome = "TPMI HF (PheCode 428)", expos = c("BMI", "CAD", "T2D"), role = "S6"))
BOOT_MODELS <- c("primary")
BOOT_SETS <- c("est", "identity", "cs-0.3", "cs+0.3")
G3_LABEL_TPMI <- "possible partial exposure-outcome overlap (expected negligible at F about 30)"
G3_LABEL_ENZAN <- "overlapping sample: Enzan BBJ HF shares participants with the BBJ exposures and with BBJ in AGEN"

rows <- list(); diag_rows <- list(); fits <- list()
for (name in names(MODELS)) {
  M <- MODELS[[name]]; expos <- M$expos; K <- length(expos)
  cj <- CJ[[name]]; stopif(is.null(cj), paste("model", name, "missing from g0_extract_counts.json"))
  d <- read.delim(file.path(MDIR, paste0("model_", name, ".tsv")), stringsAsFactors = FALSE)
  stopif(nrow(d) != cj$final_rows, paste(name, "rows", nrow(d), "!= step-2", cj$final_rows))
  stopif(anyDuplicated(d$SNP) > 0, paste(name, "duplicate SNP"))
  own <- sapply(expos, function(e) sum(d[[paste0("own_", e)]] == 1))
  stopif(any(own != unlist(cj$own_instruments[expos])), paste(name, "own-instrument counts differ from step 2"))
  BX <- as.matrix(d[, paste0("bx_", expos)]); SX <- as.matrix(d[, paste0("sx_", expos)])
  colnames(BX) <- colnames(SX) <- expos; BY <- d$by; SY <- d$sy; w <- 1 / SY^2
  stopif(any(!is.finite(c(BX, SX, BY, SY))) || any(SX <= 0) || any(SY <= 0), paste(name, "non-finite or non-positive input"))
  logm("--- ", name, ": ", M$outcome, " ~ ", paste(expos, collapse = " + "), "  (nSNP=", nrow(d), "; own ",
       paste(expos, own, sep = " ", collapse = ", "), ")")
  rin <- format_mvmr(BXGs = BX, BYG = BY, seBXGs = SX, seBYG = SY, RSID = d$SNP)

  ## IVW: unfloored lm == ivw_mvmr, then the multiplicative random-effects floor
  sm <- summary(lm(BY ~ 0 + BX, weights = w)); cf <- sm$coefficients
  iv <- quiet(ivw_mvmr(rin, gencov = 0))
  stopif(max(abs(iv[, 1] - cf[, 1])) > 1e-10 || max(abs(iv[, 2] - cf[, 2])) > 1e-10, paste(name, "lm != ivw_mvmr"))
  phi_ivw <- sm$sigma^2; se_fe <- cf[, 2] / sm$sigma; se_mre <- se_fe * sqrt(max(1, phi_ivw))
  ## MVMR-Egger exactly as script 17 (orient by the first exposure), same floor
  orient <- sign(BX[, 1]); orient[orient == 0] <- 1
  BXo <- BX * orient; BYo <- BY * orient
  es <- summary(lm(BYo ~ BXo, weights = w)); ec <- es$coefficients
  phi_egg <- es$sigma^2; ese_mre <- ec[, 2] / es$sigma * sqrt(max(1, phi_egg))

  ## Conditional F under gencov = 0, the estimated correlation, the alternatives, and the bounded set
  RS <- COV_SETS(expos)
  F0 <- as.numeric(quiet(strength_mvmr(rin, gencov = 0))[1, ])
  FS <- lapply(RS, function(R) as.numeric(quiet(strength_mvmr(rin, gencov = phenocov_mvmr(R, SX)))[1, ]))
  stopif(max(abs(FS$cs0 - F0)) > 1e-8, paste(name, "identity phenocov F != gencov = 0 F"))
  stopif(any(!is.finite(unlist(FS))), paste(name, "non-finite conditional F"))
  pl0 <- quiet(pleiotropy_mvmr(rin, gencov = 0)); plE <- quiet(pleiotropy_mvmr(rin, gencov = phenocov_mvmr(RS$est, SX)))

  ## Q-minimisation: package == vectorised objective, then point estimates for every setting
  P <- list(est = RS$est, unitvar = RS$unitvar, literal = RS$literal, identity = RS$cs0,
            `cs-0.3` = RS$`cs-0.3`, `cs+0.3` = RS$`cs+0.3`)
  pk_est <- as.numeric(quiet(qhet_mvmr(rin, P$est, CI = FALSE, iterations = 50))[, 1])
  pk_I   <- as.numeric(quiet(qhet_mvmr(rin, P$identity, CI = FALSE, iterations = 50))[, 1])
  pts <- lapply(P, function(R) qtemp_fast(BX, SX, BY, SY, R))
  stopif(max(abs(pts$est$b - pk_est)) > 1e-6 || max(abs(pts$identity$b - pk_I)) > 1e-6,
         paste(name, "vectorised Qtemp does not reproduce qhet_mvmr"))
  logm("  [KAT] lm == ivw_mvmr; identity F == gencov0 F; vectorised Qtemp == qhet_mvmr (max diff ",
       signif(max(abs(pts$est$b - pk_est), abs(pts$identity$b - pk_I)), 2), ")")
  for (s in names(P)) {
    sv <- qtemp_solved(BX, SX, BY, SY, P[[s]])
    diag_rows[[paste(name, s)]] <- data.frame(model = name, pcor = s, exposure = expos, b_pkg = pts[[s]]$b,
      tau2_pkg = pts[[s]]$tau2, conv_pkg = pts[[s]]$conv, minw_pkg = pts[[s]]$minw, b_tau_solved = sv$b,
      tau2_solved = sv$tau2, abs_diff = abs(pts[[s]]$b - sv$b), stringsAsFactors = FALSE)
  }

  ## per-exposure common columns
  common <- function(k) list(model = name, role = M$role, outcome = M$outcome, exposures = paste(expos, collapse = "+"),
    exposure = expos[k], nsnp = nrow(d), n_own = own[[k]],
    condF_gencov0 = F0[k], condF_est = FS$est[k], condF_unitvar = FS$unitvar[k], condF_literal = FS$literal[k],
    `condF_cs-0.3` = FS$`cs-0.3`[k], condF_cs0 = FS$cs0[k], `condF_cs+0.3` = FS$`cs+0.3`[k],
    condF_min_bounded = min(FS$`cs-0.3`[k], FS$cs0[k], FS$`cs+0.3`[k]),
    Qpleio_gencov0 = pl0$Qstat, Qpleio_gencov0_p = pl0$Qpval, Qpleio_est = plE$Qstat, Qpleio_est_p = plE$Qpval,
    label = if (expos[k] == "T2D") (if (grepl("Enzan", M$outcome)) G3_LABEL_ENZAN else G3_LABEL_TPMI) else
            (if (grepl("Enzan", M$outcome)) G3_LABEL_ENZAN else ""))
  base_est <- list(estimator = NA, pcor = "not used", b = NA, se = NA, lo = NA, hi = NA, p = NA, ci_type = NA,
                   phi = NA, se_unfloored = NA, p_unfloored = NA, B = NA, n_nonconv = NA, pct_lo = NA, pct_hi = NA,
                   halfsplit_maxdiff = NA)
  emit <- function(k, ...) { r <- c(common(k), base_est); v <- list(...); r[names(v)] <- v; rows[[length(rows) + 1]] <<- r }
  for (k in seq_len(K)) {
    emit(k, estimator = "MVMR-IVW", b = cf[k, 1], se = se_mre[k], lo = cf[k, 1] - Z * se_mre[k],
         hi = cf[k, 1] + Z * se_mre[k], p = 2 * pnorm(-abs(cf[k, 1] / se_mre[k])),
         ci_type = "normal, multiplicative random effects, phi = max(1, residual variance)", phi = phi_ivw,
         se_unfloored = cf[k, 2], p_unfloored = cf[k, 4])
    emit(k, estimator = "MVMR-Egger (oriented on BMI)", b = ec[k + 1, 1], se = ese_mre[k + 1],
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

  ## bootstrap for the primary model
  if (name %in% BOOT_MODELS) {
    for (s in BOOT_SETS) {
      bo <- boot_qhet(name, s, BX, SX, BY, SY, P[[s]])
      stopif(max(abs(bo$t0[1:K] - pts[[s]]$b)) > 1e-10, paste(name, s, "boot t0 != point estimate"))
      nnc <- sum(bo$t[, K + 1] != 0)
      for (k in seq_len(K)) {
        sb <- summ_boot(bo, k)
        emit(k, estimator = "Q-minimisation (qhet)", pcor = paste0(s, " [bootstrap]"), b = sb[["b"]], se = sb[["se"]],
             lo = sb[["bca_lo"]], hi = sb[["bca_hi"]], p = sb[["p_boot_two_sided"]], ci_type = "BCa bootstrap over SNPs",
             B = B, n_nonconv = nnc, pct_lo = sb[["pct_lo"]], pct_hi = sb[["pct_hi"]],
             halfsplit_maxdiff = sb[["halfsplit_maxdiff"]])
      }
    }
    be <- boot_egger(name, BXo, BYo, w)
    stopif(max(abs(be$t0 - ec[, 1])) > 1e-10, paste(name, "Egger boot t0 != fit"))
    for (k in seq_len(K)) {
      sb <- summ_boot(be, k + 1)
      emit(k, estimator = "MVMR-Egger (oriented on BMI)", pcor = "not used [bootstrap]", b = sb[["b"]], se = sb[["se"]],
           lo = sb[["pct_lo"]], hi = sb[["pct_hi"]], p = sb[["p_boot_two_sided"]], ci_type = "percentile bootstrap over SNPs",
           B = B, pct_lo = sb[["pct_lo"]], pct_hi = sb[["pct_hi"]], halfsplit_maxdiff = sb[["halfsplit_maxdiff"]])
    }
  }
  nm <- function(v) setNames(as.numeric(v), expos)
  fits[[name]] <- list(expos = expos, own = own, nsnp = nrow(d), b = nm(cf[, 1]), se = nm(se_mre), phi = phi_ivw,
                       egg_b = nm(ec[-1, 1]), egg_se = nm(ese_mre[-1]), egg_int = ec[1, 1],
                       egg_int_p = 2 * pnorm(-abs(ec[1, 1] / ese_mre[1])), phi_egg = phi_egg,
                       q_est = nm(pts$est$b), F0 = nm(F0), FS = lapply(FS, nm),
                       Qpleio_est = plE$Qstat, Qpleio_est_p = plE$Qpval)
  logm(sprintf("  BMI %+.3f (SE %.3f, phi %.2f) | CAD %+.3f | Egger BMI %+.3f, intercept %+.4f | qhet(est) BMI %+.3f | F(est) %s",
               cf[1, 1], se_mre[1], phi_ivw, cf[2, 1], ec[2, 1], ec[1, 1], pts$est$b[1],
               paste(sprintf("%.1f", FS$est), collapse = "/")))
}
if (!is.null(cl)) stopCluster(cl)

res <- do.call(rbind, lapply(rows, function(r) as.data.frame(r, stringsAsFactors = FALSE, check.names = FALSE)))
stopif(nrow(res) < 7 * 2 * 8, "result table unexpectedly short")
write.csv(res, file.path(OUTDIR, "mvmr_eas_hf.csv"), row.names = FALSE)
dg <- do.call(rbind, diag_rows); rownames(dg) <- NULL
write.csv(dg, file.path(OUTDIR, "mvmr_eas_hf_qhet_diag.csv"), row.names = FALSE)

## ------------------------------------------------------------------------------------------------------------
## 4. Descriptives that need other files: univariable total, European comparator
## ------------------------------------------------------------------------------------------------------------
cc <- read.csv(file.path(RES, "network_crosscohort_bbj_tpmi.csv"), stringsAsFactors = FALSE)
tot <- cc[cc$exposure == "BMI" & cc$outcome == "HF", ]
stopif(nrow(tot) != 1, "BMI->HF total not found exactly once")
stopif(round(tot$ivw_b, 3) != 0.487 || round(tot$ivw_se, 3) != 0.100, "BMI->HF total != prespecified +0.487 (0.100)")
ka <- fromJSON(file.path(V48, "g0_known_answer.json"))
stopif(abs(ka$shipped$b - tot$ivw_b) > 1e-9, "g0_known_answer shipped total != network_crosscohort_bbj_tpmi.csv")
pr <- fits$primary
stopif(!identical(pr$expos, c("BMI", "CAD", "T2D")), "primary exposure order")
ratio <- pr$b[["BMI"]] / tot$ivw_b
ratio_nopal <- pr$b[["BMI"]] / ka$panel_aligned_nopal$b

de <- read.delim(file.path(BASE, "data/mvmr/model_HF_via_CAD.tsv"), stringsAsFactors = FALSE)
stopif(nrow(de) != 285, paste("European HF_via_CAD matrix has", nrow(de), "rows, expected 285"))
BXe <- as.matrix(de[, c("bx_BMI", "bx_T2D", "bx_CAD")])
sme <- summary(lm(de$by ~ 0 + BXe, weights = 1 / de$sey^2)); ce <- sme$coefficients
sc <- read.csv(file.path(RES, "mvmr_cascade.csv"), stringsAsFactors = FALSE)
ref <- sc[sc$model == "HF_via_CAD" & sc$exposure == "BMI", ]
stopif(nrow(ref) != 1 || abs(ce[1, 1] - ref$direct_b) > 1e-10 || abs(ce[1, 2] - ref$direct_se) > 1e-10,
       "European HF_via_CAD BMI does not reproduce mvmr_cascade.csv")
phi_eur <- sme$sigma^2; se_eur <- ce[1, 2] / sme$sigma * sqrt(max(1, phi_eur))
s5 <- fits$S5_pool5
dif <- s5$b[["BMI"]] - ce[1, 1]; se_dif <- sqrt(s5$se[["BMI"]]^2 + se_eur^2)
logm(sprintf("[EUR] HF_via_CAD BMI %+.4f (lm SE %.4f, phi %.2f, floored SE %.4f) reproduces mvmr_cascade.csv; EAS S5 - EUR %+.3f (95%% CI %+.3f to %+.3f)",
             ce[1, 1], ce[1, 2], phi_eur, se_eur, dif, dif - Z * se_dif, dif + Z * se_dif))

## ------------------------------------------------------------------------------------------------------------
## 5. Gates and interpretation rules, exactly as the prespecification writes them
## ------------------------------------------------------------------------------------------------------------
gate <- function(f) {
  stopif(f$expos[1] != "BMI" || f$expos[2] != "CAD", "BMI must be exposure 1 and CAD exposure 2")
  hw <- Z * f$se[["BMI"]]; lo <- f$b[["BMI"]] - hw; hi <- f$b[["BMI"]] + hw
  list(nsnp = f$nsnp, own = as.list(f$own), G1 = f$nsnp >= 50 && all(f$own >= 15),
       condF_BMI = lapply(c(list(gencov0 = f$F0[["BMI"]]), lapply(f$FS, function(v) v[["BMI"]])), unname),
       condF_CAD = lapply(c(list(gencov0 = f$F0[["CAD"]]), lapply(f$FS, function(v) v[["CAD"]])), unname),
       condF_T2D = if ("T2D" %in% f$expos) lapply(c(list(gencov0 = f$F0[["T2D"]]), lapply(f$FS, function(v) v[["T2D"]])), unname) else NULL,
       G2 = f$FS$est[["BMI"]] >= 10,
       G2_by_covariance = lapply(c(list(gencov0 = f$F0[["BMI"]] >= 10), lapply(f$FS, function(v) v[["BMI"]] >= 10)), unname),
       bmi_b = f$b[["BMI"]], bmi_se = f$se[["BMI"]], bmi_lo = lo, bmi_hi = hi, bmi_p = 2 * pnorm(-abs(f$b[["BMI"]] / f$se[["BMI"]])),
       halfwidth = hw, G4 = hw <= 0.25, ci_excludes_zero = lo > 0 || hi < 0, phi = f$phi,
       egger_bmi = f$egg_b[["BMI"]], egger_int = f$egg_int, egger_int_p = f$egg_int_p, qhet_est_bmi = f$q_est[["BMI"]],
       signs_agree = sign(f$egg_b[["BMI"]]) == sign(f$b[["BMI"]]) && sign(f$q_est[["BMI"]]) == sign(f$b[["BMI"]]),
       cad_b = f$b[["CAD"]], cad_se = f$se[["CAD"]], cad_lo = f$b[["CAD"]] - Z * f$se[["CAD"]], cad_hi = f$b[["CAD"]] + Z * f$se[["CAD"]],
       t2d_b = if ("T2D" %in% f$expos) f$b[["T2D"]] else NULL, t2d_se = if ("T2D" %in% f$expos) f$se[["T2D"]] else NULL,
       t2d_lo = if ("T2D" %in% f$expos) f$b[["T2D"]] - Z * f$se[["T2D"]] else NULL,
       t2d_hi = if ("T2D" %in% f$expos) f$b[["T2D"]] + Z * f$se[["T2D"]] else NULL,
       Qpleio_est = f$Qpleio_est, Qpleio_est_p = f$Qpleio_est_p)
}
GT <- lapply(fits, gate)
g <- GT$primary
cadF_est <- g$condF_CAD$est
qb <- res[res$model == "primary" & res$exposure == "BMI" & res$pcor == "est [bootstrap]", ]
qc <- res[res$model == "primary" & res$exposure == "CAD" & res$pcor == "est [bootstrap]", ]
stopif(nrow(qb) != 1 || nrow(qc) != 1, "primary bootstrap Q-minimisation rows missing")
verdict <- if (!g$G1 || !g$G2) "not estimable" else if (!g$G4 || !g$ci_excludes_zero) "inconclusive" else "persisted"
cad_clause <- if (verdict != "persisted") "not applicable" else
  if (cadF_est >= 10 && g$signs_agree) "CAD-independent licensed" else
  if (cadF_est < 10) "conditional on a weakly instrumented CAD liability (Q-minimisation has primacy for this claim)" else
  "CAD-independent NOT licensed (MVMR-Egger or Q-minimisation disagrees in sign)"
SENT <- c(persisted = "BMI's association with HF persisted after conditioning on CAD and T2D liability in an East Asian cross-cohort design",
          inconclusive = "inconclusive", `not estimable` = "not estimable")
gates <- list(
  prespec_sha256 = sha, order_check = order_rec, B = B, seed_bootstrap = SEED,
  estimated_correlation = "pair_null r_rangecorr_infl (D3-1)",
  primary = g,
  G1 = list(pass = g$G1, rule = ">= 50 complete union SNPs after clumping and >= 15 own instruments per exposure"),
  G2 = list(pass = g$G2, condF_BMI_est = g$condF_BMI$est, by_covariance = g$G2_by_covariance,
            rule = "conditional F for BMI >= 10 under the estimated covariance"),
  G3 = list(outcome = "label applied", label = G3_LABEL_TPMI, condF_T2D_est = g$condF_T2D$est,
            basis = "step 1 (g0_docs.md): TWT2D and TaiChi-G, 1,951 cases / 1,662 controls, 0.83% of AGEN participants, 2.5% of cases; TWT2D ethics sites NTUH and Chia-Yi Christian Hospital are TPMI partner hospitals",
            rule = "documentary; model choice does not change"),
  G4 = list(pass = g$G4, halfwidth = g$halfwidth, rule = "primary 95% CI half-width <= 0.25 log-odds"),
  interpretation = list(verdict = verdict, sentence = SENT[[verdict]], cad_clause = cad_clause,
                        cad_condF_est = cadF_est, signs_agree = g$signs_agree,
                        qhet_est_bootstrap_bmi = list(b = qb$b, lo = qb$lo, hi = qb$hi),
                        qhet_est_bootstrap_cad = list(b = qc$b, lo = qc$lo, hi = qc$hi)),
  ratio_conditional_to_total = list(ratio = ratio, total_b = tot$ivw_b, total_se = tot$ivw_se, total_nsnp = tot$nsnp,
                                    ratio_vs_palindrome_free_total = ratio_nopal, palindrome_free_total = ka$panel_aligned_nopal$b),
  eur_comparison = list(eas_S5_b = s5$b[["BMI"]], eas_S5_se = s5$se[["BMI"]], eur_b = ce[1, 1], eur_se_floored = se_eur,
                        eur_phi = phi_eur, eur_nsnp = nrow(de), difference = dif, difference_se = se_dif,
                        difference_lo = dif - Z * se_dif, difference_hi = dif + Z * se_dif,
                        note = "descriptive; no equivalence or 'similar to Europe' claim (prespecification)"),
  supportive = GT[names(GT) != "primary"])
write_json(gates, file.path(OUTDIR, "mvmr_eas_hf_gates.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)

## end-of-run order re-check: prespecification unchanged, every step-3 output newer than it
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespecification changed during the run")
outs <- c(file.path(OUTDIR, c("mvmr_eas_hf.csv", "mvmr_eas_hf_gates.json", "mvmr_eas_hf_qhet_diag.csv")),
          list.files(CKDIR, full.names = TRUE))
stopif(any(!file.exists(outs)) || any(file.info(outs)$mtime <= pm), "a step-3 output is missing or older than the prespecification")
logm(sprintf("[GATES] G1 %s (nSNP %d; own %s) | G2 %s (BMI F est %.1f) | G4 %s (half-width %.3f) | CI %s zero",
             g$G1, g$nsnp, paste(unlist(g$own), collapse = "/"), g$G2, g$condF_BMI$est, g$G4, g$halfwidth,
             ifelse(g$ci_excludes_zero, "excludes", "includes")))
logm("[VERDICT] ", verdict, " | CAD clause: ", cad_clause, " (CAD F est ", sprintf("%.1f", cadF_est), ")")
logm(sprintf("[PRIMARY] BMI %+.3f (95%% CI %+.3f to %+.3f; P %.2g) | ratio to total %.2f", g$bmi_b, g$bmi_lo, g$bmi_hi, g$bmi_p, ratio))
logm("Wrote mvmr_eas_hf.csv (", nrow(res), " rows), mvmr_eas_hf_gates.json, mvmr_eas_hf_qhet_diag.csv (", nrow(dg),
     " rows); prespecification re-checked unchanged; ", length(outs), " step-3 outputs newer than it")
