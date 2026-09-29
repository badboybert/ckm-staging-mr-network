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
# Step 81 (round 10): how much does the shipped CAD->HF CAUSE z depend on the random seed?
# The shipped fit (scripts/_fix_loo.R, deposited under code/scripts/provenance) called cause() without
# set.seed, and cause()'s ELPD comparison draws random numbers, so the reported z (-9.10) is one draw.
# This refits the SAME cached inputs (data/cause/dbg_X.rds: merged X, nuisance parameters, pruned variants)
# under five fixed seeds and records the spread the Methods quote. It does not replace the shipped value.
# Out: results/cause_cadhf_seed_spread.csv
suppressMessages({library(data.table); library(cause)})
BASE <- P4_BASE
MV <- file.path(BASE, "data/cause")
L <- readRDS(file.path(MV, "dbg_X.rds")); X <- L$X; params <- L$params; pruned <- L$pruned
X$p1 <- NULL
shipped <- as.numeric(summary(readRDS(file.path(MV, "cause_obj_CAD_HF.rds")))$z)
rows <- list(data.table(seed = NA_integer_, z = shipped, source = "shipped (unseeded)"))
for (s in c(1L, 7L, 42L, 99L, 2024L)) {
  set.seed(s)
  r <- cause(X = X, variants = pruned, param_ests = params)
  rows[[length(rows) + 1]] <- data.table(seed = s, z = as.numeric(summary(r)$z), source = "refit")
  cat(sprintf("seed %5d  z = %.4f\n", s, tail(rows, 1)[[1]]$z))
}
out <- rbindlist(rows)
fwrite(out, file.path(BASE, "results", "cause_cadhf_seed_spread.csv"))
z <- out[source == "refit"]$z
cat(sprintf("shipped %.4f | refits n=%d min %.3f max %.3f mean %.3f sd %.3f\n",
            shipped, length(z), min(z), max(z), mean(z), sd(z)))
