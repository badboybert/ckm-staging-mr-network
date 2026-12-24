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
# 90b_mech_eas.R  (Paper 4, mech1221 Part A-EAS, stage 1)
# Pinned prespec results/v48/mech1221_PRESPEC.txt; clarifications results/v48/mech1221_DEVIATIONS.txt.
# Mode "gates": reads ONLY the exposure-only matrix (data/mvmr_eas_mech1221/final_exposures_only.tsv) and computes
#   conditional F under gencov = 0, the estimated correlation (pair_null r_rangecorr_infl, parent D3-1) and the
#   bounded set (DEVIATIONS A5). No outcome column exists in that file.
# Mode "fit": only after the gate files exist. MVMR-IVW (multiplicative random effects, phi = max(1, resid var)),
#   MVMR-Egger (oriented on BMI, same floor), Q-minimisation points; T and a_m (DEVIATIONS A8); AF Steiger and
#   gene-window refits (A11).
# Usage: Rscript 90b_mech_eas.R gates|fit
suppressMessages({library(MVMR); library(jsonlite); library(digest)})
BASE <- P4_BASE
MV <- file.path(BASE, "data/mvmr_eas_mech1221"); RES <- file.path(BASE, "results/v48/mech1221")
PRESPEC <- file.path(BASE, "results/v48/mech1221_PRESPEC.txt")
PIN_SHA <- "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
Z <- qnorm(0.975)
mode <- commandArgs(trailingOnly = TRUE)[1]
stopif <- function(cond, msg) if (isTRUE(cond)) stop("ASSERTION FAILED: ", msg, call. = FALSE)
LOGF <- file.path(RES, "logs", paste0("90b_", mode, ".log"))
logm <- function(...) { s <- sprintf("[%s] %s", format(Sys.time(), "%H:%M:%S"), paste0(...)); cat(s, "\n"); cat(s, "\n", file = LOGF, append = TRUE) }
quiet <- function(expr) { invisible(capture.output(v <- suppressWarnings(suppressMessages(expr)))); v }
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespec sha256 changed")
pm <- file.info(PRESPEC)$mtime
CJ <- fromJSON(file.path(RES, "A_EAS_extract_counts.json"))
FM <- CJ$final_model; expos <- FM$exposures; K <- length(expos)
stopif(!identical(expos[1:3], c("BMI", "CAD", "T2D")), "exposure order")

nc <- read.delim(file.path(RES, "eas6_null_corr.tsv"), stringsAsFactors = FALSE)
getr <- function(a, b) { r <- nc$r_rangecorr_infl[(nc$trait_a == a & nc$trait_b == b) | (nc$trait_a == b & nc$trait_b == a)]
  stopif(length(r) != 1 || !is.finite(r), paste("corr", a, b)); r }
chkPD <- function(R, w) { stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0, paste(w, "not PD")); R }
est <- diag(K); dimnames(est) <- list(expos, expos)
for (i in seq_len(K - 1)) for (j in (i + 1):K) est[i, j] <- est[j, i] <- getr(expos[i], expos[j])
cs <- function(rho) { R <- matrix(rho, K, K); diag(R) <- 1; dimnames(R) <- list(expos, expos); chkPD(R, paste("rho", rho)) }
rho_minus <- if (K >= 5) -1 / (K - 1) + 0.01 else -0.3               # DEVIATIONS A5
COV <- list(est = chkPD(est, "est"), cs_minus = cs(rho_minus), cs0 = cs(0), cs_plus = cs(0.3))

if (mode == "gates") {
  d <- read.delim(file.path(MV, "final_exposures_only.tsv"), stringsAsFactors = FALSE)
  stopif(any(c("by", "sy", "p_out", "eaf_out") %in% names(d)), "outcome column present in the gate input")
  stopif(nrow(d) != FM$rows, "row count != 90a")
  BX <- as.matrix(d[, paste0("bx_", expos)]); SX <- as.matrix(d[, paste0("sx_", expos)])
  stopif(any(!is.finite(c(BX, SX))), "non-finite exposure input")
  rin <- format_mvmr(BXGs = BX, BYG = rep(0, nrow(d)), seBXGs = SX, seBYG = rep(1, nrow(d)), RSID = d$SNP)  # placeholder outcome: strength_mvmr does not use it
  F0 <- as.numeric(quiet(strength_mvmr(rin, gencov = 0))[1, ])
  FS <- lapply(COV, function(R) as.numeric(quiet(strength_mvmr(rin, gencov = phenocov_mvmr(R, SX)))[1, ]))
  stopif(max(abs(FS$cs0 - F0)) > 1e-8, "identity phenocov F != gencov0 F")
  own <- sapply(expos, function(e) sum(d[[paste0("own_", e)]] == 1))
  tab <- data.frame(exposure = expos, n_own = own, F_gencov0 = F0, F_est = FS$est, F_cs_minus = FS$cs_minus,
                    F_cs_plus = FS$cs_plus, stringsAsFactors = FALSE)
  tab$F_min <- pmin(tab$F_gencov0, tab$F_est, tab$F_cs_minus, tab$F_cs_plus)
  tab$G1_own_ge15 <- tab$n_own >= 15; tab$F_min_ge10 <- tab$F_min >= 10
  write.csv(tab, file.path(RES, "A_EAS_gates.csv"), row.names = FALSE)
  write_json(list(model = FM$tag, nsnp = nrow(d), rho_minus = rho_minus, est_matrix = est,
                  min_eigen_est = min(eigen(est, only.values = TRUE)$values), table = tab),
             file.path(RES, "A_EAS_gates.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
  print(tab); logm("gates written; no outcome column read")
  quit(save = "no")
}

## ---------------------------------------------------------------- fit
stopif(mode != "fit", "mode must be gates or fit")
gf <- file.path(RES, c("A_EAS_gates.csv", "A_EAS_gates.json", "A_EAS_gates.md"))
stopif(any(!file.exists(gf)), "gate files missing: run gates and write the gate report first")
stopif(any(file.info(gf)$mtime <= pm), "a gate file is older than the prespec")
logm("[ORDER] gate files exist (", paste(format(file.info(gf)$mtime, "%H:%M:%S"), collapse = ", "), "); first outcome read now")
GT <- read.csv(file.path(RES, "A_EAS_gates.csv"), stringsAsFactors = FALSE)
d0 <- read.delim(file.path(BASE, FM$file), stringsAsFactors = FALSE)
stopif(nrow(d0) != FM$rows || digest(file = file.path(BASE, FM$file), algo = "sha256") != FM$sha256, "final matrix changed since 90a")

fit_mv <- function(d, tag) {
  BX <- as.matrix(d[, paste0("bx_", expos)]); SX <- as.matrix(d[, paste0("sx_", expos)]); colnames(BX) <- expos
  BY <- d$by; SY <- d$sy; w <- 1 / SY^2
  sm <- summary(lm(BY ~ 0 + BX, weights = w)); cf <- sm$coefficients
  rin <- format_mvmr(BXGs = BX, BYG = BY, seBXGs = SX, seBYG = SY, RSID = d$SNP)
  iv <- quiet(ivw_mvmr(rin, gencov = 0))
  stopif(max(abs(iv[, 1] - cf[, 1])) > 1e-10, paste(tag, "lm != ivw_mvmr"))
  phi <- sm$sigma^2; se <- cf[, 2] / sm$sigma * sqrt(max(1, phi))
  out <- data.frame(variant = tag, exposure = expos, estimator = "MVMR-IVW", b = cf[, 1], se = se, lo = cf[, 1] - Z * se,
                    hi = cf[, 1] + Z * se, p = 2 * pnorm(-abs(cf[, 1] / se)), nsnp = nrow(d), phi = phi, stringsAsFactors = FALSE)
  o <- sign(BX[, 1]); o[o == 0] <- 1
  es <- summary(lm(I(BY * o) ~ I(BX * o), weights = w)); ec <- es$coefficients
  ese <- ec[, 2] / es$sigma * sqrt(max(1, es$sigma^2))
  out <- rbind(out, data.frame(variant = tag, exposure = c("(intercept)", expos), estimator = "MVMR-Egger (oriented on BMI)",
                               b = ec[, 1], se = ese, lo = ec[, 1] - Z * ese, hi = ec[, 1] + Z * ese, p = 2 * pnorm(-abs(ec[, 1] / ese)),
                               nsnp = nrow(d), phi = es$sigma^2, stringsAsFactors = FALSE))
  for (s in c("est", "cs0")) {
    q <- as.numeric(quiet(qhet_mvmr(rin, COV[[s]], CI = FALSE, iterations = 50))[, 1])
    out <- rbind(out, data.frame(variant = tag, exposure = expos, estimator = paste0("Q-minimisation (", s, ")"), b = q, se = NA,
                                 lo = NA, hi = NA, p = NA, nsnp = nrow(d), phi = NA, stringsAsFactors = FALSE))
  }
  pl <- quiet(pleiotropy_mvmr(rin, gencov = phenocov_mvmr(COV$est, SX)))
  ## T and a_m over the BMI own instruments of this matrix (DEVIATIONS A8)
  ob <- d[d$own_BMI == 1, ]
  uni <- function(y, x, sy, what) { s <- summary(lm(y ~ 0 + x, weights = 1 / sy^2)); b <- s$coefficients[1, 1]
    se <- s$coefficients[1, 2] / s$sigma * sqrt(max(1, s$sigma^2))
    data.frame(variant = tag, exposure = what, estimator = "univariable IVW (BMI own instruments)", b = b, se = se,
               lo = b - Z * se, hi = b + Z * se, p = 2 * pnorm(-abs(b / se)), nsnp = nrow(ob), phi = s$sigma^2, stringsAsFactors = FALSE) }
  out <- rbind(out, uni(ob$by, ob$bx_BMI, ob$sy, "T: BMI->HF"))
  for (m in expos[-1]) out <- rbind(out, uni(ob[[paste0("bx_", m)]], ob$bx_BMI, ob[[paste0("sx_", m)]], paste0("a: BMI->", m)))
  attr(out, "Qpleio") <- c(Q = pl$Qstat, p = pl$Qpval)
  logm(sprintf("  %s: nSNP %d, BMI d %+.3f (SE %.3f), T %+.3f, phi %.2f", tag, nrow(d), cf[1, 1], se[1],
               out$b[out$exposure == "T: BMI->HF"], phi))
  out
}
R <- fit_mv(d0, "primary")
Qp <- attr(R, "Qpleio")
sens <- list()
if ("AF" %in% expos) {
  af <- d0[d0$own_AF == 1, ]
  r_exp <- TwoSampleMR::get_r_from_lor(af$bx_AF, af$eaf_AF, 9826, 140446, 0.02)
  r_out <- TwoSampleMR::get_r_from_lor(af$by, af$eaf_out, 8497, 312910, 0.02)
  fail <- af$SNP[!(r_exp^2 > r_out^2) | !is.finite(r_exp) | !is.finite(r_out)]
  sens$steiger <- list(n_af_own = nrow(af), removed = fail)
  R <- rbind(R, fit_mv(d0[!d0$SNP %in% fail, ], "AF Steiger-filtered"))
  dg <- read.delim(file.path(MV, "final_genewindow_excl.tsv"), stringsAsFactors = FALSE)
  sens$genewindow <- list(removed = setdiff(d0$SNP, dg$SNP), n_af_own_left = sum(dg$own_AF == 1))
  if (nrow(dg) < nrow(d0)) R <- rbind(R, fit_mv(dg, "AF gene-window excluded")) else sens$genewindow$note <- "no AF instrument in a window: identical to primary"
}
rownames(R) <- NULL
write.csv(R, file.path(RES, "A_EAS_fit.csv"), row.names = FALSE)
write_json(list(model = FM$tag, exposures = expos, Qpleio_est = as.list(Qp), sensitivities = sens,
                G3_T2D_label = "possible partial exposure-outcome overlap (expected negligible at F about 30)"),
           file.path(RES, "A_EAS_fit.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespec changed during the run")
logm("wrote A_EAS_fit.csv (", nrow(R), " rows) and A_EAS_fit.json")
