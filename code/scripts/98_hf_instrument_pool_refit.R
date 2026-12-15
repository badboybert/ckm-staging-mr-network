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
# 98_hf_instrument_pool_refit.R  (v1.2.7, 2026-12-15; post hoc)
#
# The primary European HF model (HF ~ BMI + T2D liability + CAD liability, data/mvmr/model_HF_via_CAD.tsv, 285 SNPs)
# draws its instruments from a union clump of FIVE traits (13a_mvmr_extract.py, EXPO_FOR_UNION = BMI, T2D, SBP, LDL,
# CAD) but models three. This script asks whether instruments selected only for SBP or LDL move the result:
#   primary      : the shipped model, all 285 instruments (known-answer check against mvmr_robust_v48.csv)
#   core_only    : index SNPs present in the BMI, T2D or CAD clumped lists (drops the SBP/LDL-only instruments)
#   plus_sbp     : all instruments, SBP added as a fourth exposure (bx_SBP from model_CAD_full.tsv)
#   plus_sbp_ldl : all instruments, SBP and LDL added as exposures
# Estimator: multivariable IVW exactly as 17b (lm(by ~ 0 + BX, weights = 1/sey^2)); conditional F by
# MVMR::strength_mvmr(gencov = 0) as shipped; orientation-based MVMR-Egger intercept as script 17.
# CAD's share: product method 100 * a * b_CAD / total. The difference method 100 * (total - b_BMI) / total is BMI's attenuation
# after adjustment for ALL exposures in the model (CAD's share only when CAD and T2D are the only others); both use
# a = univariable BMI->CAD and total = univariable BMI->HF from results/forward_local_edges.csv (as script 65).
# Output: results/v48/mvmr_hf_pool_refit.csv (one row per model x exposure).
suppressMessages(library(MVMR))
BASE <- P4_BASE
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("98_hf_instrument_pool_refit.R", c("results/v48/hf_pool_refit_SPEC.txt"), outputs = c("results/v48/mvmr_hf_pool_refit.csv"), log = function(l) cat(l, "\n", sep = ""))
hf   <- read.delim(file.path(BASE, "data/mvmr/model_HF_via_CAD.tsv"), stringsAsFactors = FALSE)
full <- read.delim(file.path(BASE, "data/mvmr/model_CAD_full.tsv"), stringsAsFactors = FALSE)
stopifnot(nrow(hf) == 285)
lists <- lapply(setNames(nm = c("BMI", "T2D", "SBP", "LDL", "CAD")), function(n)
  unique(read.delim(file.path(BASE, "data/instruments", paste0(n, ".clumped.tsv")), stringsAsFactors = FALSE)$SNP))
core <- hf$SNP %in% unique(c(lists$BMI, lists$T2D, lists$CAD))
sl_only <- hf$SNP[!core]
stopifnot(all(sl_only %in% c(lists$SBP, lists$LDL)))
cat(sprintf("instruments %d; SBP/LDL-only %d (SBP list %d, LDL list %d)\n", nrow(hf), length(sl_only),
            sum(sl_only %in% lists$SBP), sum(sl_only %in% lists$LDL)))

m <- merge(hf, full[, c("SNP", "bx_SBP", "se_SBP", "bx_LDL", "se_LDL", "bx_BMI", "bx_T2D")], by = "SNP",
           suffixes = c("", ".full"))
stopifnot(max(abs(m$bx_BMI - m$bx_BMI.full)) < 1e-12, max(abs(m$bx_T2D - m$bx_T2D.full)) < 1e-12)

uni <- read.csv(file.path(BASE, "results/forward_local_edges.csv"), stringsAsFactors = FALSE)
a   <- uni$ivw_b[uni$exposure == "BMI" & uni$outcome == "CAD"]
tot <- uni$ivw_b[uni$exposure == "BMI" & uni$outcome == "HF"]
stopifnot(length(a) == 1, length(tot) == 1)

models <- list(primary = list(hf, c("BMI", "T2D", "CAD")),
               core_only = list(hf[core, ], c("BMI", "T2D", "CAD")),
               plus_sbp = list(m, c("BMI", "T2D", "CAD", "SBP")),
               plus_sbp_ldl = list(m, c("BMI", "T2D", "CAD", "SBP", "LDL")))
rows <- list()
for (nm in names(models)) {
  d <- models[[nm]][[1]]; ex <- models[[nm]][[2]]
  X <- as.matrix(d[, paste0("bx_", ex)]); w <- 1 / d$sey^2
  co <- summary(lm(d$by ~ 0 + X, weights = w))$coefficients; rownames(co) <- ex
  r_in <- suppressMessages(format_mvmr(BXGs = X, BYG = d$by, seBXGs = as.matrix(d[, paste0("se_", ex)]),
                                       seBYG = d$sey, RSID = d$SNP))
  Fs <- as.numeric(suppressMessages(suppressWarnings(strength_mvmr(r_in, gencov = 0)))[1, ])
  o <- sign(X[, 1]); o[o == 0] <- 1
  eg <- summary(lm(I(d$by * o) ~ I(X * o), weights = w))$coefficients
  for (i in seq_along(ex)) rows[[length(rows) + 1]] <- data.frame(
    model = nm, n_snps = nrow(d), exposure = ex[i], b = co[i, 1], se = co[i, 2], p = 2 * pnorm(-abs(co[i, 1] / co[i, 2])),  # two-sided normal-theory, as the paper reports
    or = exp(co[i, 1]), or_lci = exp(co[i, 1] - 1.96 * co[i, 2]), or_uci = exp(co[i, 1] + 1.96 * co[i, 2]),
    cond_F = Fs[i], egger_intercept_p = eg[1, 4],
    cad_share_product_pct = 100 * a * co["CAD", 1] / tot,
    bmi_attenuation_difference_pct = 100 * (tot - co["BMI", 1]) / tot)
}
out <- do.call(rbind, rows)
# known-answer check: the shipped primary estimate
shipped <- read.csv(file.path(BASE, "results/v48/mvmr_robust_v48.csv"), stringsAsFactors = FALSE)
sb <- shipped[shipped$model == "HF_via_CAD" & shipped$outcome == "HF" & shipped$estimator == "MVMR-IVW", ]
stopifnot(nrow(sb) == 3)
for (e in c("BMI", "T2D", "CAD")) {
  pr <- out[out$model == "primary" & out$exposure == e, ]
  stopifnot(nrow(pr) == 1, abs(pr$b - sb$b[sb$exposure == e]) < 1e-6, abs(pr$se - sb$se[sb$exposure == e]) < 1e-6)
}
# (2026-12-15, V8: an always-true count assertion was removed here; the pool split is checked above by all(sl_only %in% SBP/LDL lists).)
write.csv(out, file.path(BASE, "results/v48/mvmr_hf_pool_refit.csv"), row.names = FALSE)
print(format(out, digits = 4), row.names = FALSE)
