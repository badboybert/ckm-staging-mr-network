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
# Case/control counts and assumed prevalences for the liability-scale Steiger test (get_r_from_lor).
# One definition, sourced by 10a_steiger.R and 61_steiger_prevalence_sweep.R (and by the deprecated
# 10_harden.R), so the two analyses cannot carry different counts (2026-09-28).
#
# Source-matched counts (2026-09-28). For every binary trait ONE GWAS file supplies both its
# instruments and its outcome rows (lib_formats.FORMATS, read by extract_sig and by
# 05_extract_outcomes.py), so a single count pair per trait is correct on either side of an edge.
# The counts enter get_r_from_lor only through the sample case fraction ncase / (ncase + ncontrol),
# which converts the sample allele frequency into a population allele frequency.
#   CAD     Aragam 2022, GCST90132314, European: 181,522 cases among 1,165,690 participants
#           (PMID 36474045), i.e. 984,168 controls, as the GWAS Catalog lists for the accession.
#   HF      Henry 2025, GCST90728695, European: 139,533 cases / 1,568,809 controls, the GWAS
#           Catalog initial sample for the accession (PMID 40038546).
#   T2D     Xue 2018, GCST006867: 62,892 cases / 596,424 controls (PMID 30054458).
#   Stroke  Mishra 2022, GCST90104539, European any stroke: 73,652 cases / 1,234,808 controls
#           (PMID 36180795); their sum is the file's constant N of 1,308,460.
#   CKD     Wuttke 2019: 41,395 cases / 439,303 controls, not re-derived; the GWAS Catalog record of
#           GCST008065 lists up to 64,164 cases / 561,055 controls. No staging-graph, headline or
#           network edge involves CKD, so these values are defined but never exercised.
# prev = assumed population prevalence for the base call; grid = prevalences swept by step 61.
STEIGER_BIN <- list(
  CAD    = list(ncase = 181522, ncontrol =  984168, prev = 0.06,
                grid = c(0.03, 0.045, 0.06, 0.08, 0.10)),
  HF     = list(ncase = 139533, ncontrol = 1568809, prev = 0.02,
                grid = c(0.01, 0.015, 0.02, 0.035, 0.05)),
  T2D    = list(ncase =  62892, ncontrol =  596424, prev = 0.10,
                grid = c(0.05, 0.075, 0.10, 0.125, 0.15)),
  Stroke = list(ncase =  73652, ncontrol = 1234808, prev = 0.05,
                grid = c(0.02, 0.035, 0.05, 0.065, 0.08)),
  CKD    = list(ncase =  41395, ncontrol =  439303, prev = 0.09,
                grid = c(0.05, 0.07, 0.09, 0.12, 0.15)))
# Totals of the published pairs, so that editing either count of an exercised pair trips a check (2026-09-28).
stopifnot(STEIGER_BIN$CAD$ncase + STEIGER_BIN$CAD$ncontrol == 1165690,
          STEIGER_BIN$HF$ncase + STEIGER_BIN$HF$ncontrol == 1708342,
          STEIGER_BIN$T2D$ncase + STEIGER_BIN$T2D$ncontrol == 659316,
          STEIGER_BIN$Stroke$ncase + STEIGER_BIN$Stroke$ncontrol == 1308460,
          all(vapply(STEIGER_BIN, function(m) any(abs(m$grid - m$prev) < 1e-12), logical(1))))
