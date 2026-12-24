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
## 94a_supp_checks.R -- mech1221 step S: pre-specified Supplement checks (WM, MR-PRESSO, bidirectional BMI-AF / BMI-SBP)
## plus post hoc HF -> AF (EUR). Design notes: working notes (not deposited).
## Design entries D1-D11 are at the head of results/v48/mech1221/S_supp_checks.md (written before any estimate).
## Writes only results/v48/mech1221/S_*. Resumable: per-arm blocks in S_supp_checks_checkpoint.csv.
suppressPackageStartupMessages({ library(TwoSampleMR); library(MRPRESSO); library(data.table); library(jsonlite); library(digest) })
IB  <- P4_BASE
RES <- file.path(IB, "results/v48/mech1221"); DAT <- file.path(IB, "data")
ARGS <- commandArgs(trailingOnly = TRUE)
LOG <- file.path(RES, if (length(ARGS) >= 2) sprintf("S_supp_checks_shard%s.log", ARGS[2]) else "S_supp_checks.log")
OUT <- file.path(RES, "S_supp_checks.csv"); NIEL_CACHE <- file.path(RES, "S_nielsen_at_HF_rows.tsv")
Z <- qnorm(0.975); WM_SEED <- 12345L; WM_NBOOT <- 1000L; PR_SEED <- 42L; PR_MAXMIN <- 20
logm <- function(...) { s <- paste0(format(Sys.time(), "%Y-%m-%d %H:%M:%S"), " ", paste0(...)); cat(s, "\n"); cat(s, "\n", file = LOG, append = TRUE) }
stopif <- function(cond, msg) if (isTRUE(cond)) { logm("STOP: ", msg); stop(msg, call. = FALSE) }
stopif(file.exists(OUT), "S_supp_checks.csv already exists; refusing to overwrite")
md5 <- function(f) digest(file = f, algo = "md5")
rel <- function(f) sub(paste0(IB, "/"), "", f, fixed = TRUE)
logm("[START] 94a_supp_checks.R; TwoSampleMR ", as.character(packageVersion("TwoSampleMR")), ", MRPRESSO ", as.character(packageVersion("MRPRESSO")))

## ------------------------------------------------------------------ inputs
F_EAS5 <- file.path(DAT, "mvmr_eas_mech1221/model_m_BMI_CAD_T2D_eGFR_AF.tsv")
F_EAS6 <- file.path(DAT, "mvmr_eas_mech1221/model_m_BMI_CAD_T2D_SBP_eGFR_AF.tsv")
F_EURP <- file.path(DAT, "mvmr_eur_mech1221/fit_primary.tsv")
F_EURN <- file.path(DAT, "mvmr_eur_mech1221/fit_neale.tsv")
rd <- function(f) as.data.frame(fread(f, sep = "\t", colClasses = list(character = c("SNP"))))
EAS5 <- rd(F_EAS5); EAS6 <- rd(F_EAS6); EURP <- rd(F_EURP); EURN <- rd(F_EURN)
logm("[ROWS] EAS5 ", nrow(EAS5), ", EAS6 ", nrow(EAS6), ", EURP ", nrow(EURP), ", EURN ", nrow(EURN))
stopif(nrow(EAS5) != 224 || nrow(EURP) != 602 || nrow(EURN) != 602 || nrow(EAS6) != 236, "matrix row counts differ from the audit")
stopif(!identical(EURP$SNP, EURN$SNP), "fit_primary and fit_neale rows differ")
AEAS <- read.csv(file.path(RES, "A_EAS_fit.csv"), stringsAsFactors = FALSE)
AEUR <- read.csv(file.path(RES, "A_EUR_fit.csv"), stringsAsFactors = FALSE)

## ------------------------------------------------------------------ arm constructors
## an arm = list(id, pop, type, expo, outc, x, sx, y, sy, snp, file, cols, label, units, allele, ncand, note, gate)
fwd <- function(pop, id, type, d, file, xn, yn, own, expo, outc, label, units, gate = NULL) {
  r <- d[d[[own]] == 1, ]
  x <- r[[paste0("bx_", xn)]]; sx <- r[[paste0("sx_", xn)]]
  y <- if (yn == "HF") r$by else r[[paste0("bx_", yn)]]; sy <- if (yn == "HF") r$sy else r[[paste0("sx_", yn)]]
  ok <- is.finite(x) & is.finite(sx) & is.finite(y) & is.finite(sy) & sx > 0 & sy > 0
  list(id = id, pop = pop, type = type, expo = expo, outc = outc, x = x[ok], sx = sx[ok], y = y[ok], sy = sy[ok], snp = r$SNP[ok],
       file = file, cols = sprintf("x=%s/%s; y=%s/%s; rows %s==1", paste0("bx_", xn), paste0("sx_", xn),
                                   if (yn == "HF") "by" else paste0("bx_", yn), if (yn == "HF") "sy" else paste0("sx_", yn), own),
       label = label, units = units, allele = "matrix rows pre-aligned to panel/backbone A1 (90a/92m_a); no re-alignment",
       ncand = nrow(r), note = sprintf("%d own rows, %d non-finite dropped", nrow(r), sum(!ok)), gate = gate)
}
pal <- function(a, b) paste0(a, b) %in% c("AT", "TA", "CG", "GC")
## generic harmonisation for the arms built outside the matrices (D4-D6)
harm <- function(ex, oc) {   # ex/oc: data.frame(SNP, ea, oa, b, se); oc may hold several rows per SNP
  ex$ea <- toupper(ex$ea); ex$oa <- toupper(ex$oa); oc$ea <- toupper(oc$ea); oc$oa <- toupper(oc$oa)
  n0 <- nrow(ex); isp <- pal(ex$ea, ex$oa); ex <- ex[!isp, ]
  cnt <- table(oc$SNP); nm <- sum(!ex$SNP %in% names(cnt)); nmulti <- sum(ex$SNP %in% names(cnt)[cnt > 1])
  ex <- ex[ex$SNP %in% names(cnt)[cnt == 1], ]; o <- oc[match(ex$SNP, oc$SNP), ]
  same <- o$ea == ex$ea & o$oa == ex$oa; flip <- o$ea == ex$oa & o$oa == ex$ea
  keep <- same | flip; nmis <- sum(!keep)
  y <- ifelse(flip, -o$b, o$b)[keep]
  list(snp = ex$SNP[keep], x = ex$b[keep], sx = ex$se[keep], y = y, sy = o$se[keep],
       note = sprintf("%d candidates; dropped: %d palindromic, %d absent from outcome, %d multi-row, %d allele-set mismatch; %d flipped; %d used",
                      n0, sum(isp), nm, nmulti, nmis, sum(flip[keep]), sum(keep)), ncand = n0,
       allele = "allele set {ea,oa} equal required; outcome flipped to the exposure effect allele; palindromic dropped (D5)")
}

## ------------------------------------------------------------------ estimators
grade <- function(b, ivw_b, ivw_se) if (!is.finite(b)) NA_character_ else
  if (sign(b) == sign(ivw_b) && b >= ivw_b - Z * ivw_se && b <= ivw_b + Z * ivw_se) "agrees" else "differs"
run_presso <- function(x, sx, y, sy) {
  n <- length(x); NB <- as.integer(max(10000, ceiling(n / 0.05))); full <- n <= 130
  tier <- if (full) "full (global + outlier + distortion; n <= 130)" else "global only (n > 130; shipped tiering)"
  base <- list(NB = NB, tier = tier, gp_str = NA_character_, gp = NA_real_, nout = NA_integer_, raw = c(NA, NA, NA), cor = c(NA, NA, NA),
               status = NA_character_)
  if (n < 4) { base$status <- sprintf("not run (n = %d variants; too few for MR-PRESSO)", n); return(base) }
  df <- data.frame(bx = x, by = y, sx = sx, sy = sy)
  cl <- function(nb) mr_presso(BetaOutcome = "by", BetaExposure = "bx", SdOutcome = "sy", SdExposure = "sx", data = df,
                               OUTLIERtest = full, DISTORTIONtest = full, SignifThreshold = 0.05, NbDistribution = nb, seed = PR_SEED)
  NBt <- as.integer(max(200, ceiling(n / 0.05)))
  t0 <- proc.time()[["elapsed"]]
  e <- tryCatch({ invisible(capture.output(cl(NBt))); NULL }, error = function(e) conditionMessage(e))
  tt <- proc.time()[["elapsed"]] - t0
  if (!is.null(e)) { base$status <- paste0("not run (MR-PRESSO error at timing run: ", e, ")"); return(base) }
  proj <- tt * NB / NBt / 60
  logm(sprintf("    [PRESSO] n %d, timing %.1f s at NbDistribution %d -> projected %.1f min at %d", n, tt, NBt, proj, NB))
  if (proj > PR_MAXMIN) { base$status <- sprintf("not run (projected %.1f min > %d at NbDistribution %d; timing %.1f s at %d)", proj, PR_MAXMIN, NB, tt, NBt); return(base) }
  ## hard wall clock (v2 item 4): the timing projection can UNDER-estimate, because at the small timing NbDistribution the
  ## empirical outlier P cannot reach significance, so the (costly) distortion test is skipped in the timing run
  t0 <- proc.time()[["elapsed"]]
  res <- tryCatch({ setTimeLimit(elapsed = PR_MAXMIN * 60, transient = TRUE); on.exit(setTimeLimit(elapsed = Inf), add = TRUE)
                    invisible(capture.output(r <- cl(NB))); setTimeLimit(elapsed = Inf); r },
                  error = function(e) { setTimeLimit(elapsed = Inf); conditionMessage(e) })
  if (is.character(res)) {
    base$status <- if (grepl("time limit|elapsed", res, ignore.case = TRUE))
      sprintf("not run (exceeded the %d-min wall clock at NbDistribution %d; timing projection had been %.1f min)", PR_MAXMIN, NB, proj) else
      paste0("not run (MR-PRESSO error: ", res, ")")
    return(base)
  }
  mm <- res$`Main MR results`; gt <- res$`MR-PRESSO results`$`Global Test`$Pvalue
  base$gp_str <- as.character(gt); base$gp <- suppressWarnings(as.numeric(sub("^<", "", as.character(gt))))
  base$raw <- as.numeric(mm[1, c("Causal Estimate", "Sd", "P-value")])
  base$cor <- suppressWarnings(as.numeric(mm[2, c("Causal Estimate", "Sd", "P-value")]))
  if (full) {
    oi <- res$`MR-PRESSO results`$`Distortion Test`$`Outliers Indices`
    base$nout <- if (is.null(oi) || is.character(oi)) 0L else length(oi)
    if (base$nout == 0L) base$cor <- c(NA, NA, NA)
  }
  base$status <- sprintf("run (%.1f min)", (proc.time()[["elapsed"]] - t0) / 60)
  base
}
row0 <- function(A, method, b, se, p) data.frame(
  population = A$pop, arm_id = A$id, arm_type = A$type, exposure = A$expo, outcome = A$outc, n_variants = length(A$x), method = method,
  beta = b, se = se, lo = b - Z * se, hi = b + Z * se, p = p, agreement_vs_IVW = NA_character_, phi_ivw = NA_real_, Q = NA_real_, Q_df = NA_real_, Q_p = NA_real_,
  egger_intercept = NA_real_, egger_intercept_se = NA_real_, egger_intercept_p = NA_real_, wm_seed = NA_integer_, wm_nboot = NA_integer_,
  presso_seed = NA_integer_, presso_NbDistribution = NA_integer_, presso_tier = NA_character_, presso_global_p_str = NA_character_,
  presso_global_p = NA_real_, presso_n_outliers = NA_integer_, presso_status = NA_character_, units = A$units, label = A$label,
  rows_file = rel(A$file), rows_file_md5 = paste(vapply(strsplit(A$file, ";", fixed = TRUE)[[1]], function(f) md5(trimws(f)), ""), collapse = ";"),
  beta_se_columns = A$cols, allele_check = A$allele, n_candidates = A$ncand, row_note = A$note, gate_ref_b = NA_real_,
  gate_absdiff_b = NA_real_, gate_absdiff_se = NA_real_, stringsAsFactors = FALSE)
fit_arm <- function(A) {
  iv <- mr_ivw(A$x, A$y, A$sx, A$sy)
  out <- row0(A, "IVW (MRE, phi floor 1)", iv$b, iv$se, iv$pval)
  out$phi_ivw <- (iv$Q / iv$Q_df); out$Q <- iv$Q; out$Q_df <- iv$Q_df; out$Q_p <- iv$Q_pval
  if (!is.null(A$gate)) { out$gate_ref_b <- A$gate[1]; out$gate_absdiff_b <- abs(iv$b - A$gate[1]); out$gate_absdiff_se <- abs(iv$se - A$gate[2]) }
  if (length(A$x) >= 3) {
    eg <- mr_egger_regression(A$x, A$y, A$sx, A$sy)
    r <- row0(A, "MR-Egger slope (extra; oriented on this arm's exposure)", eg$b, eg$se, eg$pval)
    r$egger_intercept <- eg$b_i; r$egger_intercept_se <- eg$se_i; r$egger_intercept_p <- eg$pval_i; r$Q <- eg$Q; r$Q_df <- eg$Q_df; r$Q_p <- eg$Q_pval
    out <- rbind(out, r)
    set.seed(WM_SEED); wm <- mr_weighted_median(A$x, A$y, A$sx, A$sy, parameters = list(nboot = WM_NBOOT))
    r <- row0(A, "Weighted median", wm$b, wm$se, wm$pval); r$wm_seed <- WM_SEED; r$wm_nboot <- WM_NBOOT
    out <- rbind(out, r)
  }
  pr <- run_presso(A$x, A$sx, A$y, A$sy)
  for (k in c("raw", "cor")) {
    v <- pr[[k]]; r <- row0(A, if (k == "raw") "MR-PRESSO raw" else "MR-PRESSO outlier-corrected", v[1], v[2], v[3])
    r$presso_seed <- PR_SEED; r$presso_NbDistribution <- pr$NB; r$presso_tier <- pr$tier; r$presso_global_p_str <- pr$gp_str
    r$presso_global_p <- pr$gp; r$presso_n_outliers <- pr$nout
    r$presso_status <- if (k == "cor" && !grepl("^full", pr$tier)) "not run (n > 130; shipped tiering)" else
      if (k == "cor" && grepl("^run", pr$status) && identical(pr$nout, 0L)) "no outlier found: corrected estimate NA" else pr$status
    out <- rbind(out, r)
  }
  ## agreement (D9): PRESSO graded on corrected if it exists, else raw
  for (i in seq_len(nrow(out))[-1]) out$agreement_vs_IVW[i] <- grade(out$beta[i], iv$b, iv$se)
  ic <- which(out$method == "MR-PRESSO outlier-corrected"); ir <- which(out$method == "MR-PRESSO raw")
  if (is.finite(out$beta[ic])) out$agreement_vs_IVW[ir] <- paste0(out$agreement_vs_IVW[ir], " (not graded: corrected estimate exists)")
  out
}

## ------------------------------------------------------------------ arms
u <- list(BMI = "per SD BMI", bin = "per unit log-odds", SBPe = "mmHg (Evangelou)", SBPn = "mmHg raw-field scale (Neale 4080)",
          eGFRe = "ln eGFR", SBPa = "per SD (RINT, BBJ)", eGFRa = "per SD (RINT, BBJ)")
UNC <- "univariable comparator; NOT b_m (the MVMR coefficient)"; COL <- "BMI-adjusted GWAS: collider-biased, not interpretable (DEVIATIONS H1)"
gref <- function(tab, variant, m) { r <- tab[tab$variant == variant & tab$exposure == paste0("a: BMI->", m), ]; stopif(nrow(r) != 1, paste("no anchor", variant, m)); c(r$b, r$se, r$nsnp) }
ARMS <- list()
## EAS forward a (gate)
for (m in c("CAD", "T2D", "eGFR", "AF")) {
  lab <- if (m == "AF") "BBJ BMI x BBJ AF: near-total sample overlap" else ""
  ARMS[[length(ARMS) + 1]] <- fwd("EAS", paste0("EAS_a_BMI_", m), "forward BMI->m", EAS5, F_EAS5, "BMI", m, "own_BMI", "BMI", m, lab,
                                  paste(u$BMI, "->", if (m == "eGFR") u$eGFRa else u$bin), gref(AEAS, "primary", m))
}
ARMS[[length(ARMS) + 1]] <- fwd("EAS", "EAS_a_BMI_SBP_prefallback", "forward BMI->m (bidirectional item)", EAS6, F_EAS6, "BMI", "SBP", "own_BMI", "BMI", "SBP",
                                "6-exposure pre-fallback matrix (SBP dropped from the model, B1): NOT a pathway estimate, no known-answer anchor; BBJ BMI x BBJ SBP: near-total sample overlap",
                                paste(u$BMI, "->", u$SBPa))
for (m in c("CAD", "T2D", "eGFR", "AF"))
  ARMS[[length(ARMS) + 1]] <- fwd("EAS", paste0("EAS_m_", m, "_HF"), "forward m->HF", EAS5, F_EAS5, m, "HF", paste0("own_", m), m, "HF (TPMI PheCode 428)", UNC,
                                  paste(if (m == "eGFR") u$eGFRa else u$bin, "->", u$bin))
## EUR forward a (gate)
for (m in c("CAD", "T2D", "SBP", "eGFR", "AF")) {
  lab <- c(CAD = "", T2D = "", SBP = COL, eGFR = "", AF = "UK Biobank in Yengo BMI and Nielsen AF")[[m]]
  ARMS[[length(ARMS) + 1]] <- fwd("EUR", paste0("EUR_a_BMI_", if (m == "SBP") "SBP_Evangelou" else m), "forward BMI->m", EURP, F_EURP, "BMI", m, "own_BMI", "BMI",
                                  if (m == "SBP") "SBP (Evangelou)" else m, lab,
                                  paste(u$BMI, "->", c(CAD = u$bin, T2D = u$bin, SBP = u$SBPe, eGFR = u$eGFRe, AF = u$bin)[[m]]), gref(AEUR, "primary", m))
}
ARMS[[length(ARMS) + 1]] <- fwd("EUR", "EUR_a_BMI_SBP_Neale", "forward BMI->m", EURN, F_EURN, "BMI", "SBP", "own_BMI", "BMI", "SBP (Neale 4080)",
                                "UK Biobank in Yengo BMI and Neale SBP", paste(u$BMI, "->", u$SBPn), gref(AEUR, "neale", "SBP"))
for (m in c("CAD", "T2D", "SBP", "eGFR", "AF"))
  ARMS[[length(ARMS) + 1]] <- fwd("EUR", paste0("EUR_m_", if (m == "SBP") "SBP_Evangelou" else m, "_HF"), "forward m->HF", EURP, F_EURP, m, "HF", paste0("own_", m),
                                  if (m == "SBP") "SBP (Evangelou)" else m, "HF (HERMES 2025 GCST90728695)", if (m == "SBP") paste(UNC, COL, sep = "; ") else UNC,
                                  paste(c(CAD = u$bin, T2D = u$bin, SBP = u$SBPe, eGFR = u$eGFRe, AF = u$bin)[[m]], "->", u$bin))
ARMS[[length(ARMS) + 1]] <- fwd("EUR", "EUR_m_SBP_Neale_HF", "forward m->HF", EURN, F_EURN, "SBP", "HF", "own_SBP", "SBP (Neale 4080)", "HF (HERMES 2025 GCST90728695)",
                                paste(UNC, "Neale betas at Evangelou-selected own SNPs (H11); UK Biobank in Neale and HERMES 2025", sep = "; "), paste(u$SBPn, "->", u$bin))
## EUR SBP -> BMI (Neale betas at Evangelou-selected SNPs; matrix rows, H11)
ARMS[[length(ARMS) + 1]] <- fwd("EUR", "EUR_r_SBP_Neale_BMI", "reverse m->BMI", EURN, F_EURN, "SBP", "BMI", "own_SBP", "SBP (Neale 4080)", "BMI",
                                "Neale betas at Evangelou-selected own SNPs (H11): selection from a BMI-adjusted GWAS; UK Biobank in Neale and Yengo (about 64%, F18)",
                                paste(u$SBPn, "->", u$BMI))

## EAS reverse arms (D4)
RB <- fread(file.path(DAT, "mvmr_eas_mech1221/raw_BMI.tsv"), colClasses = list(character = "rsid"))
ocB <- data.frame(SNP = RB$rsid, ea = RB$ea, oa = RB$oa, b = RB$beta, se = RB$se, stringsAsFactors = FALSE)
for (tr in c("AF", "SBP")) {
  f <- if (tr == "AF") file.path(DAT, "mvmr_eas_mech1221/AF.eas.clumped.tsv") else file.path(DAT, "instruments/SBP.eas.clumped.tsv")
  E <- fread(f, colClasses = list(character = "SNP"))
  h <- harm(data.frame(SNP = E$SNP, ea = E$effect_allele, oa = E$other_allele, b = E$beta, se = E$se, stringsAsFactors = FALSE), ocB)
  ARMS[[length(ARMS) + 1]] <- list(id = paste0("EAS_r_", tr, "_BMI"), pop = "EAS", type = "reverse m->BMI", expo = tr, outc = "BMI",
    x = h$x, sx = h$sx, y = h$y, sy = h$sy, snp = h$snp, file = paste0(f, ";", file.path(DAT, "mvmr_eas_mech1221/raw_BMI.tsv")),
    cols = "x=beta/se (full own list, effect_allele/other_allele); y=raw_BMI beta/se (ea/oa)", label = paste0("BBJ ", tr, " x BBJ BMI: near-total sample overlap"),
    units = paste(if (tr == "AF") u$bin else u$SBPa, "->", u$BMI), allele = h$allele, ncand = h$ncand, note = h$note, gate = NULL)
}
## EUR AF -> BMI (D4)
F_SAF <- file.path(DAT, "mvmr_eur_mech1221/stream_AF.json"); F_LB <- file.path(DAT, "mvmr_eur_mech1221/lookup_BMI.json")
F_OWNAF <- file.path(DAT, "mvmr_eur_mech1221/clump/own_AF.clumped")
SAF <- fromJSON(F_SAF, simplifyVector = FALSE)$sig
sigd <- rbindlist(lapply(SAF, function(v) rbindlist(lapply(v, function(r) data.table(A1 = r[[1]], A2 = r[[2]], b = as.numeric(r[[4]]), se = as.numeric(r[[5]]), rs = r[[8]])))))
own <- fread(F_OWNAF)$SNP
## orientation assertion (H6): rs2200733 T allele has a positive AF effect
o1 <- sigd[rs == "rs2200733"]; stopif(nrow(o1) != 1, "rs2200733 not unique in Nielsen sig rows")
stopif(!((o1$A2 == "T" && o1$b > 0) || (o1$A1 == "T" && o1$b < 0)), "Nielsen orientation assertion failed")
logm(sprintf("[ORIENT] rs2200733 A1 %s A2 %s Effect_A2 %+.4f: T allele positive -- PASS", o1$A1, o1$A2, o1$b))
ex <- sigd[match(own, sigd$rs)]; stopif(any(is.na(ex$rs)) || anyDuplicated(sigd$rs[sigd$rs %in% own]) > 0, "own_AF SNPs not uniquely in Nielsen sig rows")
LB <- fromJSON(F_LB, simplifyVector = FALSE)$rows
ocL <- rbindlist(lapply(intersect(own, names(LB)), function(s) rbindlist(lapply(LB[[s]], function(r) data.table(SNP = s, ea = r[[1]], oa = r[[2]], b = as.numeric(r[[3]]), se = as.numeric(r[[4]]))))))
h <- harm(data.frame(SNP = ex$rs, ea = ex$A2, oa = ex$A1, b = ex$b, se = ex$se, stringsAsFactors = FALSE), as.data.frame(ocL))
ARMS[[length(ARMS) + 1]] <- list(id = "EUR_r_AF_BMI", pop = "EUR", type = "reverse m->BMI", expo = "AF (Nielsen 2018)", outc = "BMI (Yengo 2018)",
  x = h$x, sx = h$sx, y = h$y, sy = h$sy, snp = h$snp, file = paste(F_OWNAF, F_SAF, F_LB, sep = ";"),
  cols = "x=stream_AF.json sig[pos] Effect_A2/StdErr (effect allele A2, Nielsen cols 8/9); y=lookup_BMI.json rows[rsid] beta/se (ea/oa); SNPs = own_AF.clumped SNP",
  label = "UK Biobank in Nielsen AF and Yengo BMI; Yengo lookup is HapMap3-based, no proxies", units = paste(u$bin, "->", u$BMI),
  allele = h$allele, ncand = h$ncand, note = h$note, gate = NULL)

## EUR HF -> AF, post hoc (D6). Nielsen rows at the HF SNPs, cached (resumable).
F_HF <- file.path(DAT, "instruments/HF.clumped.tsv"); F_NIEL <- file.path(DAT, "ext_1221/nielsen2018_af/nielsen-thorolfsdottir-willer-NG2018-AFib-gwas-summary-statistics.tbl.gz")
HFI <- fread(F_HF, colClasses = list(character = "SNP"))
if (!file.exists(NIEL_CACHE)) {
  logm("[NIELSEN] scanning raw file for ", nrow(HFI), " HF SNPs (md5 check first)")
  stopif(md5(F_NIEL) != "48f00733f264133438a8147deea0ddf4", "Nielsen md5 differs from H6")
  pat <- paste0("\t(", paste(HFI$SNP, collapse = "|"), ")\t")
  con <- gzfile(F_NIEL, "r"); hdr <- readLines(con, n = 1); hits <- character(0); n <- 0
  stopif(hdr != "MarkerName\trs_dbSNP147\tCHR\tPOS_GRCh37\tA1\tA2\tFreq_A2\tEffect_A2\tStdErr\tPvalue", "Nielsen header changed")
  repeat { L <- readLines(con, n = 1e6); if (!length(L)) break; n <- n + length(L); hits <- c(hits, L[grepl(pat, L, perl = TRUE)])
    if (n %% 5e6 == 0) logm(sprintf("  [NIELSEN] %d rows, %d hits", n, length(hits))) }
  close(con); logm(sprintf("[NIELSEN] %d rows read, %d hit lines", n, length(hits)))
  stopif(n != 34740186, "Nielsen row count differs from stream_AF.json rows")
  writeLines(c(hdr, hits), NIEL_CACHE)
}
NI <- fread(NIEL_CACHE, colClasses = list(character = c("rs_dbSNP147", "A1", "A2")))
nmulti <- sum(grepl(";", NI$rs_dbSNP147)); NI <- NI[!grepl(";", rs_dbSNP147)]
h <- harm(data.frame(SNP = HFI$SNP, ea = HFI$effect_allele, oa = HFI$other_allele, b = HFI$beta, se = HFI$se, stringsAsFactors = FALSE),
          data.frame(SNP = NI$rs_dbSNP147, ea = NI$A2, oa = NI$A1, b = NI$Effect_A2, se = NI$StdErr, stringsAsFactors = FALSE))
ARMS[[length(ARMS) + 1]] <- list(id = "EUR_posthoc_HF_AF", pop = "EUR", type = "post hoc, not in the prespec: HF->AF", expo = "HF (HERMES 2025 GCST90728695)",
  outc = "AF (Nielsen 2018)", x = h$x, sx = h$sx, y = h$y, sy = h$sy, snp = h$snp, file = paste(F_HF, NIEL_CACHE, sep = ";"),
  cols = "x=HF.clumped.tsv beta/se (effect_allele/other_allele); y=Nielsen Effect_A2/StdErr (effect allele A2), rows keyed by rs_dbSNP147",
  label = paste0("post hoc, not in the prespec; key rsID + allele set (departure from H6 position key); ", nmulti, " multi-ID Nielsen lines excluded; UK Biobank in HERMES 2025 and Nielsen"),
  units = paste(u$bin, "->", u$bin), allele = h$allele, ncand = h$ncand, note = h$note, gate = NULL)

## ------------------------------------------------------------------ known-answer gate (D2), before any new estimator
logm("[GATE] IVW over BMI own rows vs A_*_fit.csv a: BMI->m")
for (A in ARMS) if (!is.null(A$gate)) {
  iv <- mr_ivw(A$x, A$y, A$sx, A$sy)
  db <- abs(iv$b - A$gate[1]); ds <- abs(iv$se - A$gate[2])
  logm(sprintf("  %-26s n %d (anchor %d)  b %.12f vs %.12f |db| %.2e |dse| %.2e", A$id, length(A$x), A$gate[3], iv$b, A$gate[1], db, ds))
  stopif(length(A$x) != A$gate[3] || db > 1e-10 || ds > 1e-10, paste("KNOWN-ANSWER GATE FAILED:", A$id))
}
logm("[GATE] PASS for all ", sum(vapply(ARMS, function(A) !is.null(A$gate), TRUE)), " anchored arms")

## ------------------------------------------------------------------ run arms, checkpointed per shard
## usage: Rscript 94a_supp_checks.R shard <k> <K>   (arms ordered by n, assigned round-robin; k in 1..K)
##        Rscript 94a_supp_checks.R merge           (checks every arm has a block, writes S_supp_checks.csv)
ids <- vapply(ARMS, `[[`, "", "id"); ord <- order(vapply(ARMS, function(A) length(A$x), 1L))
CKS <- file.path(RES, sprintf("S_supp_checks_checkpoint_%d.csv", 1:20))
if (length(ARGS) >= 1 && ARGS[1] == "merge") {
  ALL <- rbindlist(lapply(CKS[file.exists(CKS)], fread))
  stopif(!setequal(unique(ALL$arm_id), ids) || anyDuplicated(ALL[, paste(arm_id, method)]) > 0, "checkpoints incomplete or duplicated")
  ALL <- ALL[order(match(arm_id, ids))]
  fwrite(ALL, OUT); logm("[DONE] wrote ", rel(OUT), " (", nrow(ALL), " rows, ", length(ids), " arms)"); quit(save = "no")
}
stopif(length(ARGS) != 3 || ARGS[1] != "shard", "usage: shard <k> <K> | merge")
SK <- as.integer(ARGS[2]); SKK <- as.integer(ARGS[3]); CK <- CKS[SK]
mine <- ord[(seq_along(ord) - 1) %% SKK + 1 == SK]
done <- if (file.exists(CK)) unique(fread(CK)$arm_id) else character(0)
logm("[RUN] shard ", SK, "/", SKK, ": ", length(mine), " arms (", paste(ids[mine], collapse = ", "), "); ", length(done), " already checkpointed")
for (i in mine) { A <- ARMS[[i]]
  if (A$id %in% done) { logm("  skip ", A$id, " (checkpointed)"); next }
  logm(sprintf("  arm %s: n %d (%s)", A$id, length(A$x), A$note))
  R <- fit_arm(A)
  fwrite(R, CK, append = file.exists(CK))
  logm(sprintf("  done %s: IVW %+.4f (%.4f); WM %+.4f [%s]; PRESSO %s", A$id, R$beta[1], R$se[1],
               R$beta[R$method == "Weighted median"][1], R$agreement_vs_IVW[R$method == "Weighted median"][1], R$presso_status[R$method == "MR-PRESSO raw"]))
}
logm("[SHARD DONE] ", SK, "/", SKK)
