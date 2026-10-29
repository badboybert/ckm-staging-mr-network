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
# 04b_clump_v48.R - 2026-10-21 (v4.8 stage A2, task E-plink)
# Same clumping call as 04_clump.R / ieugwasr::ld_clump_local (r2 0.001, 10,000 kb, p1 = 1, 1000G EUR panel) but
#   (a) reads/writes under data/v48_whr/instruments (the shipped data/instruments files are not touched),
#   (b) passes --memory 2000 --threads 1 to PLINK (ieugwasr passes neither),
#   (c) refuses to run while another plink.exe is alive, and deletes any previous clumped file first (forced fresh clump).
# Usage: Rscript 04b_clump_v48.R WHR_unadj
BASE  <- P4_BASE
PLINK <- file.path(CKM_ROOT, "lhcmr_eas_refs", "tools", "plink.exe")
BFILE <- file.path(CKM_ROOT, "paper 6", "analysis", "g1000_eur", "g1000_eur")
IDIR  <- file.path(BASE, "data/v48_whr/instruments")
node  <- commandArgs(trailingOnly = TRUE)[1]; stopifnot(!is.na(node))
# 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.R -> lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
# ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
source(file.path(BASE, "scripts", "lib_spec.R"))
spec_start("04b_clump_v48.R", c("results/v48/whr_unadj_SPEC.txt"), outputs = file.path("data/v48_whr/instruments", paste0(node, ".clumped.tsv")), log = function(l) cat(l, "\n", sep = ""))

busy <- system2("tasklist", c("/FI", "IMAGENAME eq plink.exe", "/NH"), stdout = TRUE)
if (any(grepl("plink.exe", busy, fixed = TRUE))) stop("another plink.exe is running; wait")

f <- file.path(IDIR, paste0(node, ".sig.tsv")); stopifnot(file.exists(f))
d <- read.delim(f, stringsAsFactors = FALSE)
d <- d[is.finite(as.numeric(d$pval)), ]
outf <- file.path(IDIR, paste0(node, ".clumped.tsv"))
if (file.exists(outf)) file.remove(outf)

fn <- tempfile()
write.table(data.frame(SNP = d$SNP, P = as.numeric(d$pval)), file = fn, row.names = FALSE, col.names = TRUE, quote = FALSE)
cmd <- paste0(shQuote(PLINK, type = "cmd"), " --bfile ", shQuote(BFILE, type = "cmd"), " --memory 2000 --threads 1",
              " --clump ", shQuote(fn, type = "cmd"), " --clump-p1 1 --clump-r2 0.001 --clump-kb 10000",
              " --out ", shQuote(fn, type = "cmd"))
cat(cmd, "\n")
rc <- system(cmd)
if (rc != 0 || !file.exists(paste0(fn, ".clumped"))) stop("PLINK clump failed, rc=", rc)
res <- read.table(paste0(fn, ".clumped"), header = TRUE)
file.copy(paste0(fn, ".log"), file.path(BASE, "results/v48/whr_unadj", paste0("clump_", node, ".plink.log")), overwrite = TRUE)
unlink(paste0(fn, "*"))
out <- d[d$SNP %in% res$SNP, ]
write.table(out, outf, sep = "\t", row.names = FALSE, quote = FALSE)
cat(sprintf("[clump v48] %-10s %6d sig -> %4d independent instruments -> %s\n", node, nrow(d), nrow(out), basename(outf)))
