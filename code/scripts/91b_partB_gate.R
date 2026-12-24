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
# 91b_partB_gate.R  (Paper 4, mech1221 Part B go/no-go gate)
# Pinned prespec results/v48/mech1221_PRESPEC.txt; DEVIATIONS blocks D, E and F.
# Reads ONLY the exposure-only matrices written by 91a (data/mvmr_eur_partB/model_<trait>_<rule>.tsv) and
# partB_extract.json. No outcome column exists in those files; no HF beta or SE is read.
# Conditional F: MVMR 0.4.8 strength_mvmr (package, Q/L) and Sanderson 2021 Eq. 7, Q/(L-K+1) (block E).
# Covariance set: gencov = 0; estimated (17n mle_t1); estimated (82n rangecorr_infl); rho in {-0.3, 0, +0.3}.
# Gate (block F7): PRIMARY rule decides; pass iff own_T >= 10 AND F_min_sanderson >= 10. LVEF: correlate only.
# Usage: Rscript 91b_partB_gate.R
suppressMessages({library(MVMR); library(jsonlite); library(digest)})
BASE <- P4_BASE
DATA <- file.path(BASE, "data/mvmr_eur_partB"); RES <- file.path(BASE, "results/v48/mech1221")
PRESPEC <- file.path(BASE, "results/v48/mech1221_PRESPEC.txt")
PIN_SHA <- "4015906740858951104b2628c7e7dd5d38790568a374b8d509d1b34240d2e4b8"
stopif <- function(cond, msg) if (isTRUE(cond)) stop("ASSERTION FAILED: ", msg, call. = FALSE)
quiet <- function(expr) { invisible(capture.output(v <- suppressWarnings(suppressMessages(expr)))); v }
stopif(digest(file = PRESPEC, algo = "sha256") != PIN_SHA, "prespec sha256 changed")
X <- fromJSON(file.path(DATA, "partB_extract.json"), simplifyVector = TRUE)
K <- 3
chkPD <- function(R, w) { stopif(min(eigen(R, symmetric = TRUE, only.values = TRUE)$values) <= 0, paste(w, "not PD")); R }
cs <- function(rho) { R <- matrix(rho, K, K); diag(R) <- 1; chkPD(R, paste("rho", rho)) }

Fset <- function(d, COV) {
  BX <- as.matrix(d[, c("bx_BMI", "bx_CAD", "bx_T")]); SX <- as.matrix(d[, c("sx_BMI", "sx_CAD", "sx_T")])
  stopif(any(!is.finite(c(BX, SX))), "non-finite exposure input")
  rin <- format_mvmr(BXGs = BX, BYG = rep(0, nrow(d)), seBXGs = SX, seBYG = rep(1, nrow(d)), RSID = d$SNP)  # placeholder outcome; strength_mvmr ignores it
  F0 <- as.numeric(quiet(strength_mvmr(rin, gencov = 0))[1, ])
  FS <- lapply(COV, function(R) as.numeric(quiet(strength_mvmr(rin, gencov = phenocov_mvmr(R, SX)))[1, ]))
  stopif(max(abs(FS$rho_0 - F0)) > 1e-8, "rho = 0 phenocov F != gencov0 F (90b assertion)")
  c(list(gencov0 = F0), FS)   # each: F_pkg for BMI, CAD, trait
}

rows <- list(); full <- list()
for (tr in names(X$traits)) {
  T <- X$traits[[tr]]
  role <- if (tr == "LVEF") "correlate_only" else "primary"
  M1 <- matrix(unlist(T$covariance$matrices$mle_t1), 3, 3, byrow = TRUE)
  M2 <- matrix(unlist(T$covariance$matrices$rangecorr_infl), 3, 3, byrow = TRUE)
  COV <- list(est_mle_t1 = chkPD(M1, "mle_t1"), est_rangecorr_infl = chkPD(M2, "rangecorr_infl"),
              rho_m0.3 = cs(-0.3), rho_0 = cs(0), rho_p0.3 = cs(0.3))
  for (rule in names(T$rules)) {
    Ru <- T$rules[[rule]]
    f <- file.path(BASE, Ru$file)
    stopif(digest(file = f, algo = "sha256") != Ru$sha256, paste(f, "changed since 91a"))
    d <- read.delim(f, stringsAsFactors = FALSE)
    stopif(any(grepl("^(by|sy|sey|beta_out|se_out|p_out|bY|seY)$", names(d))), "outcome column present")
    stopif(nrow(d) != Ru$L, "row count != 91a L")
    L <- nrow(d); own_T <- sum(d$own_T == 1)
    stopif(own_T != Ru$own[[tr]], "own count != 91a")
    one <- function(dd, tag) {
      Ld <- nrow(dd); FS <- Fset(dd, COV)
      fac <- Ld / (Ld - K + 1)
      Ft_pkg <- sapply(FS, `[`, 3); Ft_san <- Ft_pkg * fac
      list(L = Ld, F_trait_pkg = as.list(Ft_pkg), F_trait_sanderson = as.list(Ft_san),
           F_BMI_sanderson_min = min(sapply(FS, `[`, 1)) * fac, F_CAD_sanderson_min = min(sapply(FS, `[`, 2)) * fac,
           F_min_pkg = min(Ft_pkg), F_min_sanderson = min(Ft_san), argmin = names(Ft_san)[which.min(Ft_san)])
    }
    A <- one(d, "all")
    dg <- d[d$gene_window == 0, ]
    stopif(nrow(d) - nrow(dg) != Ru$gene_window_n, "gene-window count != 91a")
    G <- one(dg, "gene_window_removed")
    pass_own <- own_T >= 10; pass_F <- A$F_min_sanderson >= 10
    gate <- if (role == "correlate_only") "correlate (no gate decision)" else if (pass_own && pass_F) "PASS" else "FAIL"
    r <- data.frame(trait = tr, role = role, clump_rule = rule, joint_r2 = Ru$r2, decisive = (rule == "primary" && role == "primary"),
                    own_T = own_T, own_BMI = Ru$own$BMI, own_CAD = Ru$own$CAD, L = L, K = K,
                    stringsAsFactors = FALSE)
    for (nm in names(A$F_trait_pkg)) { r[[paste0("F_", nm, "_pkg")]] <- A$F_trait_pkg[[nm]]; r[[paste0("F_", nm, "_sanderson")]] <- A$F_trait_sanderson[[nm]] }
    r$F_min_pkg <- A$F_min_pkg; r$F_min_sanderson <- A$F_min_sanderson; r$F_min_option <- A$argmin
    r$pass_own_ge10 <- pass_own; r$pass_Fmin_ge10 <- pass_F; r$gate <- gate
    r$F_BMI_min_sanderson <- A$F_BMI_sanderson_min; r$F_CAD_min_sanderson <- A$F_CAD_sanderson_min
    r$weak_own_list <- T$own_list$n_weak_chisq_lt_29_72; r$own_list_n <- T$own_list$n_own
    r$weak_own_final <- Ru$weak_own_final; r$own_T_excl_weak <- Ru$own_T_excl_weak
    r$gw_n_removed <- Ru$gene_window_n; r$gw_L <- G$L; r$gw_own_T <- sum(dg$own_T == 1); r$gw_F_min_sanderson <- G$F_min_sanderson
    rows[[length(rows) + 1]] <- r
    full[[paste(tr, rule)]] <- list(all = A, gene_window_removed = G, clump = Ru$clump, own = Ru$own,
                                    gene_window_rows = Ru$gene_window_rows)
  }
}
tab <- do.call(rbind, rows)
write.csv(tab, file.path(RES, "B_gate.csv"), row.names = FALSE)
covariates <- list(
  source = "Pirruccello 2020, Nat Commun, PMID 32382064, PMC7206184, doi 10.1038/s41467-020-15823-7",
  covariates_quote = "\"adjusted for the first five principal components of ancestry, sex, year of birth, age at the time of MRI, and the MRI scanner's unique identifier\" (Methods, Genome-wide association study)",
  transform = "rank-based inverse normal-transformed values (Methods, Genome-wide association study): BETA is per SD, not mL",
  body_size_adjustment = "none for the non-indexed LVEDV/LVESV/LVEF GWAS (BSA enters only the indexed traits, Methods Eq. 3); no collider flag",
  exclusions_quote = "\"1237 individuals with incident or prevalent heart failure, DCM, hypertrophic cardiomyopathy, or coronary artery disease prior to the date of cardiac MRI were excluded\" (Methods, Cardiac MRI sample selection)",
  exclusion_notes = c("HF/cardiomyopathy exclusion: possible selection towards the null (prespec Part B)",
                      "CAD exclusion as well: the trait GWAS is selected on an exposure of the model (CAD); disclosed",
                      "415 mistracings rejected; 1605 failed genotype QC; LVEDV/LVESV bias-corrected for the vD13A software"),
  sample = "36,041 UK Biobank participants, predominantly European ancestry (European-inlier sensitivity N = 32,755 is not the downloaded file)")
write_json(list(prespec_sha256 = PIN_SHA, K = K, table = tab, detail = full, identity = lapply(X$traits, function(t) t$identity),
                own_list = lapply(X$traits, function(t) t$own_list), complete_case = lapply(X$traits, function(t) t$complete_case),
                covariance = lapply(X$traits, function(t) t$covariance), own_BMI_check = X$own_BMI_check,
                own_CAD_check = X$own_CAD_check, covariates_exclusions = covariates),
           file.path(RES, "B_gate.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
print(tab[, c("trait", "clump_rule", "own_T", "L", "F_min_sanderson", "F_min_option", "gate", "gw_n_removed", "gw_F_min_sanderson")])
cat("gate files written; no outcome column read\n")
