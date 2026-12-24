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
# 92m_b_mech_eur.R  (Paper 4, mech1221 Part A-EUR)
# Pinned prespec results/v48/mech1221_PRESPEC.txt; DEVIATIONS blocks D, E, G, H.
# Mode "gates": reads ONLY the exposure-only matrices written by 92m_a extract (no outcome column exists; asserted).
#   Conditional F for every exposure under {gencov 0, est mle_t1, est rangecorr_infl, rho-, rho 0, rho +0.3}:
#   F_pkg = Q/L (MVMR 0.4.8) and F_sanderson = Q/(L-K+1) (block E). rho- = -0.3 if PD, else -1/(K-1)+0.01 (A5, H13).
# Mode "fit": only after A_EUR_gates.{csv,json,md} AND A_EUR_outcomes.json exist. MVMR-IVW (multiplicative random
#   effects, phi floor 1), MVMR-Egger oriented on BMI, Q-minimisation points; T and a_m over BMI own rows (A8);
#   AF Steiger (liability scale, prevalence 0.02 both) and AF gene-window refits on the primary model.
# Usage: Rscript 92m_b_mech_eur.R gates|fit
suppressMessages({library(MVMR); library(jsonlite); library(digest)})
BASE <- P4_BASE
DATA <- file.path(BASE, "data/mvmr_eur_mech1221"); RES <- file.path(BASE, "results/v48/mech1221")
PRESPEC <- file.path(BASE, "results/v48/mech1221_PRESPEC.txt")
PIN_SHA <- "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
Z <- qnorm(0.975)
mode <- commandArgs(trailingOnly = TRUE)[1]
stopif <- function(cond, msg) if (isTRUE(cond)) stop("ASSERTION FAILED: ", msg, call. = FALSE)
dir.create(file.path(RES, "logs"), showWarnings = FALSE)
LOGF <- file.path(RES, "logs", paste0("92m_b_", mode, ".log"))
logm <- function(...) { s <- sprintf("[%s] %s", format(Sys.time(), "%H:%M:%S"), paste0(...)); cat(s, "\n"); cat(s, "\n", file = LOGF, append = TRUE) }
quiet <- function(expr) { invisible(capture.output(v <- suppressWarnings(suppressMessages(expr)))); v }
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespec sha256 changed")
pm <- file.info(PRESPEC)$mtime
X <- fromJSON(file.path(RES, "A_EUR_extract.json"), simplifyVector = TRUE)
expos <- X$final_model$exposures; K <- length(expos)
stopif(!identical(expos[1:3], c("BMI", "CAD", "T2D")), "exposure order")
chkPD <- function(R, w) { stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0, paste(w, "not PD")); R }
isPD <- function(R) min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) > 0
cs <- function(rho) { R <- matrix(rho, K, K); diag(R) <- 1; R }
rho_minus <- if (isPD(cs(-0.3))) -0.3 else -1 / (K - 1) + 0.01
covset <- function(cv) {
  M1 <- matrix(unlist(cv$matrices$mle_t1), K, K, byrow = TRUE); M2 <- matrix(unlist(cv$matrices$rangecorr_infl), K, K, byrow = TRUE)
  stopif(!identical(unlist(cv$order), expos), "covariance order")
  list(est_mle_t1 = chkPD(M1, "mle_t1"), est_rangecorr_infl = chkPD(M2, "rangecorr_infl"),
       rho_minus = chkPD(cs(rho_minus), "rho-"), rho_0 = chkPD(cs(0), "rho0"), rho_p0.3 = chkPD(cs(0.3), "rho+0.3"))
}
COVS <- list(primary = covset(X$covariance$primary), r2_0.001 = covset(X$covariance$primary))
if (!is.null(X$covariance$neale)) COVS$neale <- covset(X$covariance$neale)
rdm <- function(f) read.delim(file.path(BASE, f), stringsAsFactors = FALSE, colClasses = c(SNP = "character", CHR = "character"))

if (mode == "gates") {
  rows <- list(); det <- list()
  for (m in names(X$models)) {
    M <- X$models[[m]]; COV <- COVS[[m]]
    stopif(digest(file = file.path(BASE, M$file), algo = "sha256") != M$sha256, paste(m, "matrix changed since 92m_a"))
    d <- rdm(M$file)
    stopif(any(c("by", "sy", "sey", "beta_out", "se_out", "eaf_out", "ncase_out") %in% names(d)), "outcome column present in the gate input")  # SEPARATION ASSERTION
    stopif(nrow(d) != M$L, "row count != 92m_a L")
    BX <- as.matrix(d[, paste0("bx_", expos)]); SX <- as.matrix(d[, paste0("sx_", expos)])
    stopif(any(!is.finite(c(BX, SX))), "non-finite exposure input")
    rin <- format_mvmr(BXGs = BX, BYG = rep(0, nrow(d)), seBXGs = SX, seBYG = rep(1, nrow(d)), RSID = d$SNP)  # placeholder outcome
    F0 <- as.numeric(quiet(strength_mvmr(rin, gencov = 0))[1, ])
    FS <- lapply(COV, function(R) as.numeric(quiet(strength_mvmr(rin, gencov = phenocov_mvmr(R, SX)))[1, ]))
    stopif(max(abs(FS$rho_0 - F0)) > 1e-8, "rho = 0 phenocov F != gencov0 F")
    FS <- c(list(gencov0 = F0), FS); L <- nrow(d); fac <- L / (L - K + 1)
    own <- sapply(expos, function(e) sum(d[[paste0("own_", e)]] == 1))
    tab <- data.frame(model = m, exposure = expos, n_own = own, L = L, K = K, stringsAsFactors = FALSE)
    for (nm in names(FS)) { tab[[paste0("F_", nm, "_pkg")]] <- FS[[nm]]; tab[[paste0("F_", nm, "_sanderson")]] <- FS[[nm]] * fac }
    pk <- sapply(FS, identity); if (is.null(dim(pk))) pk <- matrix(pk, nrow = K)
    tab$F_min_pkg <- apply(pk, 1, min); tab$F_min_sanderson <- tab$F_min_pkg * fac
    tab$F_min_option <- names(FS)[apply(pk, 1, which.min)]
    tab$G1_own_ge15 <- tab$n_own >= 15; tab$G1_L_ge50 <- L >= 50; tab$F_min_sanderson_ge10 <- tab$F_min_sanderson >= 10
    tab$decisive <- m == "primary" | (m == "neale" & tab$exposure == "SBP")
    tab$L_noUKB <- M$L_noUKB; tab$L_FinnGen <- M$L_FinnGen; tab$gene_window_rows <- length(M$gene_window_rows) / max(1, 1)
    rows[[m]] <- tab
  }
  tab <- do.call(rbind, rows); rownames(tab) <- NULL
  write.csv(tab, file.path(RES, "A_EUR_gates.csv"), row.names = FALSE)
  write_json(list(prespec_sha256 = PIN_SHA, K = K, rho_minus = rho_minus, exposures = expos, table = tab,
                  min_eigen = lapply(COVS, function(C) sapply(C, function(R) min(eigen(R, only.values = TRUE)$values)))),
             file.path(RES, "A_EUR_gates.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
  print(tab[, c("model", "exposure", "n_own", "L", "F_min_pkg", "F_min_sanderson", "F_min_option", "G1_own_ge15")])
  logm("gates written; no outcome column read")
  quit(save = "no")
}

## ---------------------------------------------------------------- fit
stopif(mode != "fit", "mode must be gates or fit")
gf <- file.path(RES, c("A_EUR_gates.csv", "A_EUR_gates.json", "A_EUR_gates.md"))
stopif(any(!file.exists(gf)), "gate files missing")
stopif(any(file.info(gf)$mtime <= pm), "a gate file is older than the prespec")
OJ <- fromJSON(file.path(RES, "A_EUR_outcomes.json"), simplifyVector = TRUE)
logm("[ORDER] gate files ", paste(format(file.info(gf)$mtime, "%H:%M:%S"), collapse = ", "), "; outcome read ", OJ$first_outcome_read)

fit_mv <- function(d, tag, COV) {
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
  for (s in c("est_mle_t1", "rho_0")) {
    q <- as.numeric(quiet(qhet_mvmr(rin, COV[[s]], CI = FALSE, iterations = 50))[, 1])
    out <- rbind(out, data.frame(variant = tag, exposure = expos, estimator = paste0("Q-minimisation (", s, ")"), b = q, se = NA,
                                 lo = NA, hi = NA, p = NA, nsnp = nrow(d), phi = NA, stringsAsFactors = FALSE))
  }
  ob <- d[d$own_BMI == 1, ]
  uni <- function(y, x, sy, what) { s <- summary(lm(y ~ 0 + x, weights = 1 / sy^2)); b <- s$coefficients[1, 1]
    se <- s$coefficients[1, 2] / s$sigma * sqrt(max(1, s$sigma^2))
    data.frame(variant = tag, exposure = what, estimator = "univariable IVW (BMI own instruments)", b = b, se = se,
               lo = b - Z * se, hi = b + Z * se, p = 2 * pnorm(-abs(b / se)), nsnp = nrow(ob), phi = s$sigma^2, stringsAsFactors = FALSE) }
  out <- rbind(out, uni(ob$by, ob$bx_BMI, ob$sy, "T: BMI->HF"))
  for (m in expos[-1]) out <- rbind(out, uni(ob[[paste0("bx_", m)]], ob$bx_BMI, ob[[paste0("sx_", m)]], paste0("a: BMI->", m)))
  logm(sprintf("  %s: L %d, BMI own %d, d %+.3f (SE %.3f), T %+.3f, phi %.2f", tag, nrow(d), nrow(ob), cf[1, 1], se[1],
               out$b[out$exposure == "T: BMI->HF"], phi))
  out
}
R <- NULL; sens <- list(); Ls <- list()
for (v in names(OJ$variants)) {
  V <- OJ$variants[[v]]; d <- rdm(V$file); stopif(nrow(d) != V$L, paste(v, "L"))
  if (v == "primary") stopif(nrow(d) != X$models$primary$L, "primary fit L != gate L")   # design step 6
  Ls[[v]] <- list(L = nrow(d), gate_L = V$gate_L, dropped_at_beta_read = V$dropped_at_beta_read)
  R <- rbind(R, fit_mv(d, v, COVS[[V$model]]))
  if (v == "primary" && "AF" %in% expos) {
    af <- d[d$own_AF == 1, ]
    r_exp <- TwoSampleMR::get_r_from_lor(af$bx_AF, af$eaf_AF, X$af_cases_controls[1], X$af_cases_controls[2], 0.02)
    r_out <- TwoSampleMR::get_r_from_lor(af$by, af$eaf_out, af$ncase_out, af$ntot_out - af$ncase_out, 0.02)
    fail <- af$SNP[!(r_exp^2 > r_out^2) | !is.finite(r_exp) | !is.finite(r_out)]
    sens$steiger <- list(n_af_own = nrow(af), removed = fail, n_nonfinite = sum(!is.finite(r_exp) | !is.finite(r_out)))
    if (length(fail)) R <- rbind(R, fit_mv(d[!d$SNP %in% fail, ], "AF Steiger-filtered", COVS$primary)) else sens$steiger$note <- "no AF instrument removed: identical to primary"
    gwr <- d$SNP[d$gene_window == 1]
    sens$genewindow <- list(removed = gwr)
    if (length(gwr)) R <- rbind(R, fit_mv(d[d$gene_window == 0, ], "AF gene-window excluded", COVS$primary)) else sens$genewindow$note <- "no AF instrument in a window: identical to primary"
  }
}
rownames(R) <- NULL
write.csv(R, file.path(RES, "A_EUR_fit.csv"), row.names = FALSE)
write_json(list(exposures = expos, sensitivities = sens, L = Ls), file.path(RES, "A_EUR_fit.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespec changed during the run")
logm("wrote A_EUR_fit.csv (", nrow(R), " rows) and A_EUR_fit.json")
