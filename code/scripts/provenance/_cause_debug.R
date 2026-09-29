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
# Debug CAUSE on one edge (CAD->HF). Save intermediates so cause() can be retried cheaply.
suppressMessages({library(data.table); library(cause)})
set.seed(42)
ROOT <- CKM_ROOT
BASE <- P4_BASE
MV <- file.path(BASE,"data/cause"); dir.create(MV,showWarnings=FALSE,recursive=TRUE)
PLINK <- file.path(ROOT,"lhcmr_eas_refs/tools/plink.exe")
PANEL <- file.path(ROOT,"paper 6/analysis/g1000_eur/g1000_eur")
NODES <- list(
 CAD=list(f="paper 6/analysis/data/outcomes/CAD_GCST90132314.h.tsv.gz", snp="rsid", ea="effect_allele", oa="other_allele", b="beta", se="standard_error", p="p_value"),
 HF =list(f="paper 6/analysis/data/outcomes/HF_GCST90728695.tsv.gz",    snp="rsid", ea="effect_allele", oa="other_allele", b="beta", se="standard_error", p="p_value"))
read_node <- function(n){
  cfg <- NODES[[n]]
  dt <- fread(cmd=sprintf('gzip -dc "%s"', file.path(ROOT,cfg$f)),
              select=c(cfg$snp,cfg$ea,cfg$oa,cfg$b,cfg$se,cfg$p), showProgress=FALSE)
  setnames(dt, c(cfg$snp,cfg$ea,cfg$oa,cfg$b,cfg$se,cfg$p), c("snp","A1","A2","beta","se","p"))
  dt <- dt[!is.na(beta)&!is.na(se)&se>0&grepl("^rs",snp)]; dt[,A1:=toupper(A1)][,A2:=toupper(A2)]
  unique(dt, by="snp")
}
xf <- file.path(MV,"dbg_X.rds")
if(file.exists(xf)){ L <- readRDS(xf); X<-L$X; params<-L$params; pruned<-L$pruned; cat("loaded cached X/params/pruned\n")
} else {
  x1 <- read_node("CAD"); x2 <- read_node("HF")
  X <- gwas_merge(x1,x2, snp_name_cols=c("snp","snp"), beta_hat_cols=c("beta","beta"),
                  se_cols=c("se","se"), A1_cols=c("A1","A1"), A2_cols=c("A2","A2"))
  cat("merged:", nrow(X), "\n"); cat("X classes:\n"); print(sapply(X, class))
  cat("any NA in X:", sum(is.na(X)), " | head:\n"); print(head(X,3))
  params <- est_cause_params(X, sample(X$snp, min(2e5,nrow(X))))
  cat("params class:", class(params), " | names:", paste(names(params),collapse=","), "\n")
  X$p1 <- 2*pnorm(-abs(X$beta_hat_1/X$seb1))
  assoc <- file.path(MV,"dbg_assoc.txt"); fwrite(data.table(SNP=X$snp,P=X$p1),assoc,sep="\t")
  pref <- file.path(MV,"dbg_clump")
  system2(PLINK, c("--bfile",shQuote(PANEL),"--clump",shQuote(assoc),"--clump-p1","1e-4",
    "--clump-r2","0.01","--clump-kb","10000","--clump-snp-field","SNP","--clump-field","P","--out",shQuote(pref)))
  cl <- fread(paste0(pref,".clumped")); pruned <- cl$SNP[grepl("^rs",cl$SNP)]
  saveRDS(list(X=X,params=params,pruned=pruned), xf)
  cat("saved intermediates. pruned:", length(pruned), "\n")
}
cat("pruned all in X$snp?:", all(pruned %in% X$snp), " n=", length(pruned), "\n")
cat("=== try cause() with traceback ===\n")
r <- tryCatch(cause(X=X, variants=pruned, param_ests=params),
              error=function(e){ cat("ERR:", conditionMessage(e),"\n"); print(sys.calls()); NULL })
if(!is.null(r)){
  saveRDS(r, file.path(MV,"cause_obj_CAD_HF.rds"))
  cat("SUCCESS. elpd:\n"); print(r$elpd)
  cat("summary:\n"); print(summary(r))
}
