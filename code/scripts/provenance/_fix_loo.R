# --- portable roots -----------------------------------------------------------------------------
# Injected by the deposit builder (not in this deposit); see the Python header. Set CKM_P4_BASE to override.
P4_BASE <- Sys.getenv("CKM_P4_BASE")
if (!nzchar(P4_BASE)) {
  .args <- commandArgs(trailingOnly = FALSE)
  .self <- sub("^--file=", "", .args[grep("^--file=", .args)])
  .here <- if (length(.self)) dirname(.self[1]) else "."
  P4_BASE <- normalizePath(file.path(.here, "..", ".."), winslash = "/", mustWork = FALSE)
}
P4_ROOT <- Sys.getenv("CKM_P4_ROOT"); if (!nzchar(P4_ROOT)) P4_ROOT <- dirname(P4_BASE)
CKM_ROOT <- Sys.getenv("CKM_ROOT");   if (!nzchar(CKM_ROOT)) CKM_ROOT <- dirname(P4_ROOT)
SHARED_LIB <- Sys.getenv("CKM_SHARED_LIB")
if (!nzchar(SHARED_LIB)) SHARED_LIB <- file.path(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------
options(repos=c(CRAN="https://cloud.r-project.org"))
# CAUSE 1.2.0's in_sample_elpd_loo expects the older loo::loo_compare matrix layout.
tryCatch(remotes::install_version("loo", version="2.4.1", upgrade="never"),
         error=function(e) cat("loo downgrade fail:", conditionMessage(e), "\n"))
suppressMessages({library(data.table); library(cause)})
cat("loo version now:", as.character(packageVersion("loo")), "\n")
MV <- file.path(P4_BASE, "data", "cause")
L <- readRDS(file.path(MV,"dbg_X.rds")); X<-L$X; params<-L$params; pruned<-L$pruned
X$p1 <- NULL
r <- tryCatch(cause(X=X, variants=pruned, param_ests=params),
              error=function(e){ cat("STILL FAILS:", conditionMessage(e), "\n"); NULL })
if(!is.null(r)){
  saveRDS(r, file.path(MV,"cause_obj_CAD_HF.rds"))
  cat("\n=== SUCCESS — r$elpd ===\n"); print(r$elpd)
  s <- summary(r)
  cat("=== summary(r)$p / z ===\n"); print(s$p); print(s$z)
  cat("=== summary(r)$quants ===\n"); print(s$quants)
  cat("=== str(s) ===\n"); print(str(s))
}
