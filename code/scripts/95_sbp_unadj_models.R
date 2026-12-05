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
# 95_sbp_unadj_models.R -- SBP-source sensitivity analysis (Paper 4, v4.8), part 3 of 4: the CAD and stroke models.
#
# Spec: results/v48/sbp_unadj_PRESPEC.txt (frozen 2026-11-10). Implements: the known-answer gate (Run requirements), the identity
# and scale screen (i)-(iii), coverage, the SNP sets, R1 (A vs C on A-and-C), R2 (B contrasts; A, B, C on A-and-B-and-C), R3
# (conditional F for every exposure, gencov = 0 and phenocov_mvmr(R)), R5 (SBP coefficient of each source-C model), the shift
# bootstraps, the slope-alpha diagnostic with its model-based resampling interval, MVMR-Egger (oriented on BMI; the shipped
# SBP orientation also for source A in the stroke model), Q-minimisation point estimates and the per-outcome case (a)-(d).
# Engines: MVMR-IVW = lm(BY ~ 0 + BX, weights 1/seY^2), residual-scaled SE, as 13b (MVMR::ivw_mvmr) and 17b; F = MVMR::strength_mvmr;
# Q = MVMR::pleiotropy_mvmr(gencov = 0) as 13b; Egger and qtemp_fast copied from 17b. CI = b +/- 1.96 SE; P = 2 Phi(-|b/SE|).
# Inputs: data/mvmr/model_{CAD_full,Stroke_full}.tsv (shipped, read only); results/v48/sbp_unadj_work/instr_{A,B,C}.tsv and
# stats_{B,C}.json (93); results/v48/sbp_unadj_null_corr_matrices.csv (94).
# Outputs: results/v48/sbp_unadj_{screen,sets,fits,shift,alpha,egger_qhet,cases}.csv and sbp_unadj_models_summary.txt;
# bootstrap checkpoints and resample indices in results/v48/sbp_unadj_work/boot_*.rds. Nothing existing is overwritten.
# Run: Rscript 95_sbp_unadj_models.R
suppressMessages({library(MVMR); library(jsonlite)})
BASE <- P4_BASE
RES <- file.path(BASE, "results"); V48 <- file.path(RES, "v48"); WORK <- file.path(V48, "sbp_unadj_work")
MVDIR <- file.path(BASE, "data/mvmr")
Sys.setenv(CKM_SPEC_LEDGER = file.path(V48, "logs/spec_provenance_sbp_unadj.jsonl"))
LOGF <- file.path(WORK, "progress.log")
logm <- function(...) { s <- sprintf("[%s] [95] %s", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), paste0(...)); cat(s, "\n")
                        cat(s, "\n", file = LOGF, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("STOP: ", msg); stop("ASSERTION FAILED: ", msg, call. = FALSE) }
OUTN <- c(screen = "sbp_unadj_screen.csv", sets = "sbp_unadj_sets.csv", fits = "sbp_unadj_fits.csv", shift = "sbp_unadj_shift.csv",
          alpha = "sbp_unadj_alpha.csv", eq = "sbp_unadj_egger_qhet.csv", cases = "sbp_unadj_cases.csv",
          summ = "sbp_unadj_models_summary.txt")
OUTS <- file.path(V48, OUTN); names(OUTS) <- names(OUTN)
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("95_sbp_unadj_models.R", "results/v48/sbp_unadj_PRESPEC.txt", outputs = file.path("results/v48", OUTN),
           log = function(l) logm(l))
for (p in OUTS) stopif(file.exists(p), paste(basename(p), "exists; this script does not overwrite"))
B <- 2000L; SEED <- 12345L
logm("=== 95_sbp_unadj_models.R start ===")

## ---------------- shipped tables and inputs
cas  <- read.csv(file.path(RES, "mvmr_cascade.csv"), stringsAsFactors = FALSE)
rob  <- read.csv(file.path(RES, "mvmr_robust.csv"), stringsAsFactors = FALSE)
cf48 <- read.csv(file.path(V48, "condF_v48.csv"), stringsAsFactors = FALSE)
shR  <- read.csv(file.path(V48, "eur_null_corr_matrices.csv"), stringsAsFactors = FALSE)
nwR  <- read.csv(file.path(V48, "sbp_unadj_null_corr_matrices.csv"), stringsAsFactors = FALSE)
TR5 <- c("BMI", "T2D", "LDL", "SBP", "CAD")
matR <- function(m, expos) { stopif(nrow(m) != 5, "correlation matrix is not 5 x 5"); R <- as.matrix(m[, TR5]); rownames(R) <- m$trait
                             R <- R[expos, expos, drop = FALSE]; dimnames(R) <- list(expos, expos); R }
R_shipped <- function(expos) matR(shR[shR$estimator == "mle_t1", ], expos)
R_src <- function(src, expos) matR(nwR[nwR$source == src & nwR$estimator == "mle_t1", ], expos)
MODELS <- c(CAD_full = "CAD", Stroke_full = "Stroke")
D <- lapply(names(MODELS), function(m) read.delim(file.path(MVDIR, paste0("model_", m, ".tsv")), stringsAsFactors = FALSE))
names(D) <- names(MODELS)
for (m in names(MODELS)) stopif(nrow(D[[m]]) != unique(cas$nsnp[cas$model == m]), paste(m, "row count differs from mvmr_cascade nsnp"))
INS <- lapply(c(A = "A", B = "B", C = "C"), function(s) {
  d <- read.delim(file.path(WORK, paste0("instr_", s, ".tsv")), stringsAsFactors = FALSE, quote = "", colClasses = c(extra = "character"))
  stopif(anyDuplicated(d$SNP) > 0, paste("instr", s, "has duplicated SNPs")); rownames(d) <- d$SNP; d })
stB <- fromJSON(file.path(WORK, "stats_B.json")); stC <- fromJSON(file.path(WORK, "stats_C.json"))
stA <- fromJSON(file.path(WORK, "stats_A.json"))

## ---------------- engines
pN <- function(b, se) 2 * pnorm(-abs(b / se))
qtemp_fast <- function(bx, sebx, by, seby, pcor) {          # verbatim from 17b_mvmr_robust_cov.R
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
mats <- function(d, src, rows) {          # BX / BXse with the SBP columns of `src`, restricted to `rows` (SNP ids, in order)
  d <- d[match(rows, d$SNP), , drop = FALSE]
  bxc <- grep("^bx_", names(d), value = TRUE); sec <- grep("^se_", names(d), value = TRUE); ex <- sub("^bx_", "", bxc)
  BX <- as.matrix(d[, bxc, drop = FALSE]); BXse <- as.matrix(d[, sec, drop = FALSE]); colnames(BX) <- colnames(BXse) <- ex
  if (src != "A") { s <- INS[[src]][rows, ]; stopif(any(is.na(s$beta)), paste(src, "missing at a set SNP"))
                    BX[, "SBP"] <- s$beta; BXse[, "SBP"] <- s$se }
  list(BX = BX, BXse = BXse, BY = d$by, BYse = d$sey, expos = ex, snp = rows)
}
fit <- function(M, R) {
  w <- 1 / M$BYse^2
  co <- summary(lm(M$BY ~ 0 + M$BX, weights = w))$coefficients
  rin <- format_mvmr(BXGs = M$BX, BYG = M$BY, seBXGs = M$BXse, seBYG = M$BYse, RSID = M$snp)
  invisible(suppressWarnings(capture.output(F0 <- strength_mvmr(rin, gencov = 0))))
  invisible(suppressWarnings(capture.output(Fe <- strength_mvmr(rin, gencov = phenocov_mvmr(R, M$BXse)))))
  invisible(suppressWarnings(capture.output(Q <- pleiotropy_mvmr(rin, gencov = 0))))
  list(b = co[, 1], se = co[, 2], p_lm = co[, 4], F0 = as.numeric(F0[1, ]), Fe = as.numeric(Fe[1, ]),
       Q = as.numeric(Q$Qstat), Qp = as.numeric(Q$Qpval), rin = rin, n = nrow(M$BX))
}
egger <- function(M, on) {
  o <- sign(M$BX[, on]); o[o == 0] <- 1
  summary(lm(I(M$BY * o) ~ I(M$BX * o), weights = 1 / M$BYse^2))$coefficients
}
bwls <- function(X, y, w) lm.wfit(X, y, w)$coefficients

## ---------------- 1. known-answer gate: source A on the full shipped inputs
for (m in names(MODELS)) {
  d <- D[[m]]; M <- mats(d, "A", d$SNP); f <- fit(M, R_shipped(M$expos))
  sc <- cas[cas$model == m, ]; sr <- rob[rob$model == m, ]; s48 <- cf48[cf48$model == m & cf48$covariance == "est", ]
  stopif(!identical(sc$exposure, M$expos) || !identical(sr$exposure, M$expos) || !identical(s48$exposure, M$expos),
         paste(m, "exposure order differs from the shipped tables"))
  stopif(max(abs(f$b - sc$direct_b)) > 1e-8 || max(abs(f$se - sc$direct_se)) > 1e-8, paste(m, "IVW b/se do not reproduce mvmr_cascade"))
  stopif(max(abs(f$F0 - sc$cond_F)) > 1e-8, paste(m, "cond_F (gencov = 0) does not reproduce mvmr_cascade"))
  stopif(max(abs(f$Fe - s48$cond_F)) > 1e-8, paste(m, "cond_F (est) does not reproduce condF_v48.csv"))
  fN <- fit(M, R_src("A", M$expos))
  stopif(max(abs(fN$Fe - f$Fe)) > 1e-12, paste(m, "94's source-A matrix does not give the shipped est F"))
  iv <- ivw_mvmr(f$rin)
  stopif(max(abs(iv[, 1] - f$b)) > 1e-10 || max(abs(iv[, 2] - f$se)) > 1e-10, paste(m, "ivw_mvmr (13b engine) differs from lm"))
  stopif(max(abs(bwls(M$BX, M$BY, 1 / M$BYse^2) - f$b)) > 1e-10, paste(m, "lm.wfit differs from lm"))
  eg <- egger(M, 1)
  stopif(max(abs(eg[-1, 1] - sr$egger_b)) > 1e-10 || abs(eg[1, 1] - sr$egger_intercept[1]) > 1e-12, paste(m, "Egger does not reproduce mvmr_robust"))
  qf <- qtemp_fast(M$BX, M$BXse, M$BY, M$BYse, cor(M$BX))
  stopif(max(abs(qf$b - sr$qhet_b)) > 1e-6, paste(m, "qtemp_fast(cor(BX)) does not reproduce mvmr_robust qhet_b"))
  logm("[KAT] ", m, ": IVW b/se, cond_F (gencov 0 and est), 94's A matrix, ivw_mvmr, lm.wfit, Egger and qhet reproduce the shipped tables")
}

## ---------------- 2. screen (i)-(iii), before any B or C fit
scr <- list(); stops <- character()
addS <- function(src, check, value, rule, pass) { scr[[length(scr) + 1]] <<- data.frame(source = src, check = check, value = as.character(value),
                                                    rule = rule, pass = pass, stringsAsFactors = FALSE)
                                                  if (!pass) stops <<- c(stops, paste(src, check)) }
addS("B", "md5 equals a75e984f... (verified by 93 before reading)", "a75e984fe3772e470c47d387e331d664", "(i) identity", TRUE)
addS("C", "rows with n_complete_samples != 340,159", stC$n_complete_mismatch, "(i) identity: 0", stC$n_complete_mismatch == 0)
addS("C", "median ytx/AC over variants with AC > 1,000", sprintf("%.3f (n %d)", stC$ytx_over_AC_median, stC$n_ac_gt_1000),
     "(i) identity: 120-160 mmHg", stC$ytx_over_AC_median >= 120 && stC$ytx_over_AC_median <= 160)
gw <- unique(unlist(lapply(D, function(d) d$SNP[pN(d$bx_SBP, d$se_SBP) < 5e-8])))
gwCAD <- D$CAD_full$SNP[pN(D$CAD_full$bx_SBP, D$CAD_full$se_SBP) < 5e-8]
stopif(length(gw) != 70 || length(gwCAD) != 58, sprintf("screen SNP count %d (CAD %d); the spec asserts 70 (58)", length(gw), length(gwCAD)))
Aall <- do.call(rbind, lapply(D, function(d) d[, c("SNP", "bx_SBP", "se_SBP", "bx_BMI")]))
Au <- Aall[!duplicated(Aall$SNP), ]; rownames(Au) <- Au$SNP
for (s in unique(Aall$SNP[duplicated(Aall$SNP)])) {
  v <- Aall[Aall$SNP == s, ]; stopif(length(unique(v$bx_SBP)) != 1 || length(unique(v$bx_BMI)) != 1, paste(s, "differs between the two models")) }
slopeinfo <- list()
for (s in c("B", "C")) {
  g <- intersect(gw, INS[[s]]$SNP); y <- INS[[s]][g, "beta"]; sey <- INS[[s]][g, "se"]; x <- Au[g, "bx_SBP"]
  co <- summary(lm(y ~ 0 + x, weights = 1 / sey^2))$coefficients
  agree <- mean(sign(y) == sign(x))
  slopeinfo[[s]] <- c(n = length(g), b = co[1, 1], se = co[1, 2], agree = agree)
  addS(s, sprintf("weighted through-origin slope on A over %d of 70 genome-wide SBP instruments", length(g)),
       sprintf("%.4f (SE %.4f); expected %s", co[1, 1], co[1, 2], if (s == "B") "about 1 (0.9-1.05)" else "about lambda (0.8-0.95)"),
       "(ii) stop outside 0.6-1.4", co[1, 1] >= 0.6 && co[1, 1] <= 1.4)
  addS(s, "sign agreement with A on the same SNPs", sprintf("%.4f", agree), "(ii) stop below 0.90", agree >= 0.90)
  j <- intersect(INS$A$SNP, INS[[s]]$SNP); fd <- abs(INS[[s]][j, "eaf_A1"] - INS$A[j, "eaf_A1"]); fd <- fd[is.finite(fd)]
  addS(s, sprintf("share of %d joined instruments with |EAF - EAF_A| > 0.1", length(fd)), sprintf("%.4f (max %.3f)", mean(fd > 0.1), max(fd)),
       "(iii) stop above 0.05", mean(fd > 0.1) <= 0.05)
}
for (s in c("A", "B", "C")) {
  st <- list(A = stA, B = stB, C = stC)[[s]]
  addS(s, "instruments found / union (rows lost: not found, allele mismatch rows, duplicate matches, low-confidence)",
       sprintf("%d / %d (not found %d; allele-mismatch rows %d; duplicates %d; low-confidence %d)", st$instr_found,
               st$instr_found + length(st$instr_not_found), length(st$instr_not_found), st$instr_allele_mismatch,
               length(st$instr_duplicate_matches_dropped), st$instr_low_conf), "reported", TRUE)
}
screen <- do.call(rbind, scr)
print(screen, right = FALSE)
if (length(stops)) {
  write.csv(screen, file.path(WORK, "screen_STOP.csv"), row.names = FALSE)
  stopif(TRUE, paste("screen stop:", paste(stops, collapse = "; "), "-- log the cause in results/v48/sbp_unadj_DEVIATIONS.txt"))
}
logm("[screen] passed: B slope ", sprintf("%.3f", slopeinfo$B["b"]), ", C slope ", sprintf("%.3f", slopeinfo$C["b"]))

## ---------------- 3. coverage and SNP sets
sets <- list(); setrows <- list()
for (m in names(MODELS)) {
  sn <- D[[m]]$SNP
  inB <- sn %in% INS$B$SNP; inC <- sn %in% INS$C$SNP
  covC <- mean(inC); covB <- mean(inB)
  stopif(covC < 0.90, sprintf("%s: C covers %.3f of the model SNPs (< 0.90): check the join", m, covC))
  if (covB < 0.90) logm("[coverage] ", m, ": B covers only ", sprintf("%.3f", covB), "; B contrasts reported on the SNPs B covers")
  sets[[m]] <- list(AC = sn[inC], AB = sn[inB], BC = sn[inB & inC], ABC = sn[inB & inC])
  for (k in names(sets[[m]])) setrows[[paste(m, k)]] <- data.frame(model = m, set = k, n = length(sets[[m]][[k]]),
      n_model = length(sn), coverage = length(sets[[m]][[k]]) / length(sn), snps = paste(sets[[m]][[k]], collapse = ";"), stringsAsFactors = FALSE)
  logm("[sets] ", m, ": model ", length(sn), "; A&C ", sum(inC), "; A&B ", sum(inB), "; B&C = A&B&C ", sum(inB & inC))
}
setsdf <- do.call(rbind, setrows)

## ---------------- 4. fits (R1, R2, R3, R5) and Egger / Q-minimisation
FITS <- list(); fitrows <- list(); eqrows <- list()
plan <- list(full = "A", AC = c("A", "C"), AB = c("A", "B"), BC = c("A", "B", "C"))
for (m in names(MODELS)) for (k in names(plan)) for (s in plan[[k]]) {
  rows <- if (k == "full") D[[m]]$SNP else sets[[m]][[k]]
  M <- mats(D[[m]], s, rows); R <- R_src(s, M$expos); f <- fit(M, R)
  FITS[[paste(m, k, s)]] <- list(M = M, f = f)
  Fmin <- pmin(f$F0, f$Fe)
  fitrows[[paste(m, k, s)]] <- data.frame(model = m, outcome = MODELS[[m]], snp_set = if (k == "BC") "B&C (= A&B&C)" else if (k == "full") "full (shipped)" else sub("^(.)(.)$", "\\1&\\2", k),
      nsnp = f$n, source = s, exposure = M$expos, b = f$b, se = f$se, lo = f$b - 1.96 * f$se, hi = f$b + 1.96 * f$se,
      p = pN(f$b, f$se), p_lm_t = f$p_lm, F_gencov0 = f$F0, F_est = f$Fe, F_min = Fmin, Q = f$Q, Q_p = f$Qp, stringsAsFactors = FALSE)
  if (k %in% c("full", "AC")) {
    ons <- if (m == "Stroke_full" && s == "A") c("BMI", "SBP") else "BMI"
    for (on in ons) { eg <- egger(M, on)
      eqrows[[paste(m, k, s, on)]] <- data.frame(model = m, snp_set = k, nsnp = f$n, source = s,
        estimator = paste0("MVMR-Egger (oriented on ", on, if (on == M$expos[1]) ", the shipped orientation" else "", ")"),
        exposure = c("(intercept)", M$expos), b = eg[, 1], se = eg[, 2], lo = eg[, 1] - 1.96 * eg[, 2], hi = eg[, 1] + 1.96 * eg[, 2],
        p = pN(eg[, 1], eg[, 2]), stringsAsFactors = FALSE) }
    qf <- qtemp_fast(M$BX, M$BXse, M$BY, M$BYse, R)
    eqrows[[paste(m, k, s, "qhet")]] <- data.frame(model = m, snp_set = k, nsnp = f$n, source = s,
      estimator = sprintf("Q-minimisation (qhet, pcor = source %s null-SNP R; point only; optim convergence %d)", s, qf$conv),
      exposure = M$expos, b = qf$b, se = NA, lo = NA, hi = NA, p = NA, stringsAsFactors = FALSE)
  }
}
fitsdf <- do.call(rbind, fitrows); rownames(fitsdf) <- NULL
eqdf <- do.call(rbind, eqrows); rownames(eqdf) <- NULL
logm("[fits] ", nrow(fitsdf), " exposure rows from ", length(FITS), " fits")

## ---------------- 5. shift bootstraps (one resample shared by both fits of a contrast; seed 12345 per contrast)
shiftrows <- list()
contr <- list(AC = c("A", "C", "AC"), AB = c("A", "B", "AB"), BC = c("B", "C", "BC"))
for (m in names(MODELS)) for (cn in names(contr)) {
  s1 <- contr[[cn]][1]; s2 <- contr[[cn]][2]; k <- contr[[cn]][3]
  F1 <- FITS[[paste(m, k, s1)]]; F2 <- FITS[[paste(m, k, s2)]]
  kB <- which(F1$M$expos == "BMI"); kS <- which(F1$M$expos == "SBP")
  stopif(!identical(F1$M$snp, F2$M$snp), paste(m, cn, "the two fits are not on the same SNPs"))
  ck <- file.path(WORK, sprintf("boot_shift_%s_%s_B%d.rds", m, cn, B))
  if (file.exists(ck)) { bo <- readRDS(ck); logm("[boot] resumed ", basename(ck)) } else {
    n <- F1$f$n; set.seed(SEED)
    idx <- t(vapply(seq_len(B), function(r) sample.int(n, n, replace = TRUE), integer(n)))
    t1 <- t2 <- matrix(NA_real_, B, ncol(F1$M$BX))
    for (r in seq_len(B)) { i <- idx[r, ]; w <- 1 / F1$M$BYse[i]^2
      t1[r, ] <- bwls(F1$M$BX[i, , drop = FALSE], F1$M$BY[i], w); t2[r, ] <- bwls(F2$M$BX[i, , drop = FALSE], F2$M$BY[i], w) }
    bo <- list(idx = idx, t1 = t1, t2 = t2, seed = SEED, B = B, snp = F1$M$snp)
    saveRDS(bo, ck); logm("[boot] ", m, " ", cn, ": ", B, " resamples of ", n, " SNPs")
  }
  dB <- bo$t1[, kB] - bo$t2[, kB]
  stopif(any(!is.finite(dB)), paste(m, cn, "non-finite bootstrap shift"))
  q <- quantile(dB, c(0.025, 0.975), names = FALSE, type = 6)
  shiftrows[[paste(m, cn)]] <- data.frame(model = m, outcome = MODELS[[m]], contrast = paste0(s1, "-", s2),
      snp_set = if (cn == "BC") "B&C (= A&B&C)" else paste0(s1, "&", s2), nsnp = F1$f$n,
      b_BMI_1 = F1$f$b[kB], b_BMI_2 = F2$f$b[kB], shift = F1$f$b[kB] - F2$f$b[kB],
      boot_lo = q[1], boot_hi = q[2], boot_sd = sd(dB), boot_mean_shift = mean(dB), B = B, seed = SEED,
      interval = "95% resampling interval (2.5th-97.5th percentile, type 6) over SNP resamples", stringsAsFactors = FALSE)
}
shiftdf <- do.call(rbind, shiftrows); rownames(shiftdf) <- NULL

## ---------------- 6. slope-alpha diagnostic (Supplementary Results only; model-based)
U <- unique(c(sets$CAD_full$AC, sets$Stroke_full$AC))
afit <- function(snps, reg) { y <- INS$C[snps, "beta"]; w <- 1 / INS$C[snps, "se"]^2
  x1 <- if (reg == "A") Au[snps, "bx_SBP"] else INS$B[snps, "beta"]; X <- cbind(x1, Au[snps, "bx_BMI"]); bwls(X, y, w) }
aA <- afit(U, "A"); alphaA <- aA[2] / aA[1]; lamA <- aA[1]
UB <- intersect(U, INS$B$SNP); aB <- afit(UB, "B"); alphaB <- aB[2] / aB[1]; lamB <- aB[1]
logm(sprintf("[alpha] A: a (lambda) %.4f, c %.4f, alpha_A %.4f mmHg per SD BMI over %d SNPs; B: lambda_B %.4f, alpha_B %.4f over %d SNPs",
             aA[1], aA[2], alphaA, length(U), aB[1], alphaB, length(UB)))
ck <- file.path(WORK, sprintf("boot_alpha_B%d.rds", B))
corr_pt <- sapply(names(MODELS), function(m) { F1 <- FITS[[paste(m, "AC", "A")]]$f; M1 <- FITS[[paste(m, "AC", "A")]]$M
  unname(F1$b[M1$expos == "BMI"] - alphaA * F1$b[M1$expos == "SBP"]) })
if (file.exists(ck)) { ba <- readRDS(ck); logm("[boot] resumed ", basename(ck)) } else {
  nU <- length(U); set.seed(SEED)
  idx <- t(vapply(seq_len(B), function(r) sample.int(nU, nU, replace = TRUE), integer(nU)))
  out <- matrix(NA_real_, B, 1 + 3 * length(MODELS),
                dimnames = list(NULL, c("alpha", as.vector(outer(c("bBMI_A", "bSBP_A", "corrected"), names(MODELS), paste, sep = ".")))))
  for (r in seq_len(B)) {
    su <- U[idx[r, ]]; a <- afit(su, "A"); al <- a[2] / a[1]; out[r, "alpha"] <- al
    for (m in names(MODELS)) { rows <- su[su %in% sets[[m]]$AC]; M <- mats(D[[m]], "A", rows)
      bb <- bwls(M$BX, M$BY, 1 / M$BYse^2); bBMI <- bb[M$expos == "BMI"]; bSBP <- bb[M$expos == "SBP"]
      out[r, paste0(c("bBMI_A.", "bSBP_A.", "corrected."), m)] <- c(bBMI, bSBP, bBMI - al * bSBP) }
  }
  ba <- list(idx = idx, out = out, U = U, seed = SEED, B = B); saveRDS(ba, ck); logm("[boot] alpha: ", B, " resamples of ", nU, " SNPs")
}
stopif(any(!is.finite(ba$out)), "non-finite alpha bootstrap replicate")
qa <- function(v) quantile(v, c(0.025, 0.975), names = FALSE, type = 6)
alpharows <- list(data.frame(model = "(both)", quantity = "alpha_A (c/a; mmHg per SD of BMI, A's offset scale)", value = alphaA,
                             lo = qa(ba$out[, "alpha"])[1], hi = qa(ba$out[, "alpha"])[2], nsnp = length(U), stringsAsFactors = FALSE),
                  data.frame(model = "(both)", quantity = "lambda_hat (a)", value = lamA, lo = NA, hi = NA, nsnp = length(U), stringsAsFactors = FALSE),
                  data.frame(model = "(both)", quantity = "alpha_B (B in place of A)", value = alphaB, lo = NA, hi = NA, nsnp = length(UB), stringsAsFactors = FALSE),
                  data.frame(model = "(both)", quantity = "lambda_hat_B", value = lamB, lo = NA, hi = NA, nsnp = length(UB), stringsAsFactors = FALSE))
for (m in names(MODELS)) {
  FA <- FITS[[paste(m, "AC", "A")]]; FC <- FITS[[paste(m, "AC", "C")]]; ex <- FA$M$expos
  q <- qa(ba$out[, paste0("corrected.", m)])
  alpharows[[length(alpharows) + 1]] <- data.frame(model = m, quantity = "corrected BMI coefficient (model-based resampling interval; no coverage claimed)",
      value = corr_pt[[m]], lo = q[1], hi = q[2], nsnp = FA$f$n, stringsAsFactors = FALSE)
  alpharows[[length(alpharows) + 1]] <- data.frame(model = m, quantity = "prediction: corrected BMI minus b_BMI(C)", value = corr_pt[[m]] - FC$f$b[ex == "BMI"],
      lo = NA, hi = NA, nsnp = FA$f$n, stringsAsFactors = FALSE)
  alpharows[[length(alpharows) + 1]] <- data.frame(model = m, quantity = "prediction: b_SBP(C) / (b_SBP(A) / lambda_hat)",
      value = FC$f$b[ex == "SBP"] / (FA$f$b[ex == "SBP"] / lamA), lo = NA, hi = NA, nsnp = FA$f$n, stringsAsFactors = FALSE)
}
alphadf <- do.call(rbind, alpharows); rownames(alphadf) <- NULL

## ---------------- 7. per-outcome case (a)-(d) on the source-C model, and the R5 data check
caserows <- list()
for (m in names(MODELS)) {
  FC <- FITS[[paste(m, "AC", "C")]]; ex <- FC$M$expos; Fmin <- pmin(FC$f$F0, FC$f$Fe)
  kB <- which(ex == "BMI"); kS <- which(ex == "SBP"); lo <- FC$f$b[kB] - 1.96 * FC$f$se[kB]; hi <- FC$f$b[kB] + 1.96 * FC$f$se[kB]
  weak <- ex[Fmin < 10]
  case <- if (length(weak)) "a" else if (lo > 0) "b" else if (hi < 0) "d" else "c"
  sLo <- FC$f$b[kS] - 1.96 * FC$f$se[kS]; sHi <- FC$f$b[kS] + 1.96 * FC$f$se[kS]
  caserows[[m]] <- data.frame(model = m, outcome = MODELS[[m]], case = case,
      weak_exposures = if (length(weak)) paste(sprintf("%s (F_min %.2f)", weak, Fmin[Fmin < 10]), collapse = "; ") else "",
      F_min_all = paste(sprintf("%s %.2f", ex, Fmin), collapse = "; "),
      b_BMI_C = FC$f$b[kB], lo_BMI_C = lo, hi_BMI_C = hi,
      R5_b_SBP_C = FC$f$b[kS], R5_lo = sLo, R5_hi = sHi, R5_datacheck_trigger = sHi < 0, stringsAsFactors = FALSE)
  logm(sprintf("[case] %s: case (%s); F_min %s; b_BMI(C) %.4f (%.4f to %.4f); R5 b_SBP(C) %.5f (%.5f to %.5f)%s", m, case,
               caserows[[m]]$F_min_all, FC$f$b[kB], lo, hi, FC$f$b[kS], sLo, sHi, if (sHi < 0) "  DATA CHECK TRIGGERED" else ""))
}
casedf <- do.call(rbind, caserows); rownames(casedf) <- NULL

## ---------------- 8. write (tmp then rename; nothing existing overwritten)
wr <- function(df, key) { tmp <- paste0(OUTS[[key]], ".tmp"); write.csv(df, tmp, row.names = FALSE); file.rename(tmp, OUTS[[key]]) }
wr(screen, "screen"); wr(setsdf, "sets"); wr(fitsdf, "fits"); wr(shiftdf, "shift"); wr(alphadf, "alpha"); wr(eqdf, "eq"); wr(casedf, "cases")
tmp <- paste0(OUTS[["summ"]], ".tmp"); sink(tmp)
cat("SBP-source sensitivity analysis: CAD and stroke models (95_sbp_unadj_models.R)\n")
cat("Spec results/v48/sbp_unadj_PRESPEC.txt (frozen 2026-11-10). A = Evangelou (BMI-adjusted), B = Xu 2024 (BMI-adjusted),\n")
cat("C = Neale field 4080 raw (no BMI adjustment). CI = b +/- 1.96 SE; P = 2 Phi(-|b/SE|).\n\n== Screen ==\n"); print(screen, right = FALSE)
cat("\n== Sets ==\n"); print(setsdf[, 1:5], row.names = FALSE)
cat("\n== R1/R2/R3/R5 fits ==\n"); print(fitsdf[, c("model", "snp_set", "nsnp", "source", "exposure", "b", "lo", "hi", "p", "F_gencov0", "F_est", "F_min")], row.names = FALSE, digits = 4)
cat("\n== Shift in BMI's coefficient ==\n"); print(shiftdf[, c("model", "contrast", "snp_set", "nsnp", "b_BMI_1", "b_BMI_2", "shift", "boot_lo", "boot_hi", "boot_sd")], row.names = FALSE, digits = 4)
cat("\n== Slope-alpha diagnostic (Supplementary Results only) ==\n"); print(alphadf, row.names = FALSE, digits = 4)
cat("\n== MVMR-Egger and Q-minimisation ==\n"); print(eqdf[, c("model", "snp_set", "source", "estimator", "exposure", "b", "lo", "hi", "p")], row.names = FALSE, digits = 4)
cat("\n== Case per outcome ==\n"); print(casedf, row.names = FALSE, digits = 4)
sink(); file.rename(tmp, OUTS[["summ"]])
logm("=== 95 done: wrote ", paste(OUTN, collapse = ", "), " ===")
