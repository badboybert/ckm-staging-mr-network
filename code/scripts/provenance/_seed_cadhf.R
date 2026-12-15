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
suppressMessages({library(data.table); library(cause)})
MV <- file.path(P4_BASE, "data", "cause")
OUT <- file.path(P4_BASE, "results", "cause_headline.csv")
r <- readRDS(file.path(MV,"cause_obj_CAD_HF.rds")); s <- summary(r)
z <- as.numeric(s$z); pcz <- as.numeric(s$p); qc <- s$quants[[2]]
gamma_med<-qc[1,"gamma"]; gamma_lo<-qc[2,"gamma"]; gamma_hi<-qc[3,"gamma"]; eta_med<-qc[1,"eta"]; q_med<-qc[1,"q"]
gamma_sig <- !is.na(gamma_lo) && ((gamma_lo>0)==(gamma_hi>0))
verdict <- if(!is.na(pcz)&&pcz<0.05&&z<0&&gamma_sig) "CAUSAL" else if(!is.na(pcz) && pcz>0.95) "SHARING/PLEIOTROPY" else "NEITHER FAVOURED"  # 2026-12-15 review1215: a z that favours neither model is no longer labelled sharing
row <- data.table(exposure="CAD", outcome="HF", n_merged=7435154L, n_pruned=1147L,
  z_sharing_vs_causal=z, p=pcz, gamma_med=gamma_med, gamma_lo=gamma_lo, gamma_hi=gamma_hi,
  eta_med=eta_med, q_med=q_med, verdict=verdict)
fwrite(row, OUT)
cat("seeded CAD->HF:\n"); print(row)
