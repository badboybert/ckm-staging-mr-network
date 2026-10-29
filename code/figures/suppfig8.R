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
# Supplementary Figure S8 -- Coronary artery calcium as the subclinical stage-3 tier of the staging test (old Figure 1g).
# v4.8 A3.1 (2026-10-21): the panel moved out of main Figure 1; its code, data and assertions are unchanged.
# Data: figures/data/fig1_cac_staging.csv (written by prep_newpanels.py from results/staging_cac_stage3.txt).
source(file.path(P4_BASE, "figures", "fig_setup.R"))
TICK8 <- theme(axis.text = element_text(size = 8))
D <- file.path(FIG, "data")
stat <- read.csv(file.path(D, "fig1_staging_stat.csv"), stringsAsFactors = FALSE)
getv <- function(k) stat$value[stat$metric == k][1]
perm <- read.csv(file.path(D, "fig1_permnull.csv"), stringsAsFactors = FALSE)
# The primary map's observed concordance and exact label-permutation P are read from the same statistic main Figure 1 uses, and the P is
# re-derived from the plotted null (every distinct stage-label assignment) and asserted equal, as in the version of this panel that was Figure 1g.
PERM_P <- as.numeric(getv("perm_p"))
obs <- as.numeric(getv("observed_concordance")); pp <- PERM_P
.obs_exact <- as.numeric(getv("n_forward")) / as.numeric(getv("n_cross"))
.recomp <- sum(perm$concordance >= .obs_exact - 1e-9) / nrow(perm)
if (abs(.recomp - PERM_P) > 1e-9)
  stop(sprintf("Supplementary Figure S8: stated perm P = %.5f but the plotted null yields %.5f", PERM_P, .recomp))

cac <- read.csv(file.path(D, "fig1_cac_staging.csv"), stringsAsFactors=FALSE)
cac$network <- factor(cac$network, levels=cac$network)
# Round 7b: the "no stage 3" bar is the SAME statistic main Figure 1 prints. Its P reached this panel through results/staging_cac_stage3.txt,
# which had not been re-run after the 2026-09-16 HbA1c provenance correction, so the bar printed the superseded 1.5 x 10^-3 beside 1.0 x 10^-3
# on a and b. Show the canonical value, and assert the CAC file agrees with it (that text stores 2 s.f.).
.b3 <- which(cac$network == "no stage 3")
stopifnot(length(.b3) == 1, abs(cac$concordance[.b3] - obs) < 5e-4)
if (abs(as.numeric(cac$p[.b3]) - pp) > 5e-5)
  stop(sprintf("Supplementary Figure S8: no-stage-3 P = %.5f but the canonical staging P is %.5f -- re-run scripts/55_cac_staging.py, then prep_newpanels.py",
               as.numeric(cac$p[.b3]), pp))
cac$p[.b3] <- pp
cac$lab <- ifelse(is.na(cac$p) | cac$p=="", sprintf("%.3f", cac$concordance),
                  paste0(sprintf("%.3f", cac$concordance), "<br>", rt_p(suppressWarnings(as.numeric(cac$p)), "*P* = ")))   # A3.1f: italic P, spaced sign
pg <- ggplot(cac, aes(network, concordance)) +
  geom_col(width=0.6, fill="#8DA0CB") +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey60", linewidth=0.3) +
  # A3.1f (2026-10-22): the on-panel note and the x-axis title that A3.1 added to lift the text layer over a fixed 200-character floor are gone (the legend
  # names the dashed line; the bar labels name the networks). The gate's floor is now calibrated per figure (gate F11, scripts/gate_package.py).
  rt_text(aes(label=lab), vjust=-0.2, size=ANNOT) +   # annotation rule (2026-09-25): 6 -> 7 pt
  # A3.1f: concordance is bounded at 1, so the axis runs 0 to 1 (breaks 0, 0.5, 1; the axis line is capped at the last break); the headroom above 1 is for
  # the two-line bar labels only
  scale_y_continuous(breaks=c(0, 0.5, 1)) +
  guides(y=guide_axis(cap="both")) +
  coord_cartesian(ylim=c(0,1.12)) +
  labs(x=NULL, y="Cross-stage\nconcordance") +
  theme_ckm() + TICK8
save_fig(pg, "SupplFig8", 120, 78)
