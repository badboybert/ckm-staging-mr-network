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
# SupplFig2 — Canonical-recovery forest: the pipeline reproduces established causal estimates.
# Source: results/forward_local_edges.csv (IVW beta, 95% CI = beta +/- 1.96*SE).
# Positive controls (LDL->CAD ~+0.5, BMI->CAD, BMI->T2D, HbA1c->T2D, SBP->Stroke),
# supporting canonical edges, and the negative control (HDL->CAD; marginal inverse = confounded).
source(file.path(P4_BASE, "figures", "fig_setup.R"))

raw <- rd("forward_local_edges.csv")

spec <- data.frame(
  exp  = c("LDL","BMI","HbA1c","BMI","SBP","TC","TG","BMI","SBP","HDL"),
  out  = c("CAD","T2D","T2D","CAD","Stroke","CAD","CAD","HF","CAD","CAD"),
# 2026-07-26: "Negative control" -> "Correlated-marker control". HDL->CAD is not a null
# control; it is a CONFOUNDED correlated marker whose marginal inverse estimate is expected,
# and round 2 replaced the bare label on Figure 3 and in the workbook. This panel kept it,
# because every PDF checker in the project read only `(...) Tj` and this legend is drawn with
# `[...] TJ` arrays - it was invisible, not overlooked.
  role = c("Positive control","Positive control","Positive control","Positive control","Positive control",
           "Canonical","Canonical","Canonical","Canonical","Correlated-marker control"),
  # Round 7b: "X causal" read as this study asserting causality; these are the CANONICAL
             # expectations the pipeline is checked against, so they say "established".
             expect = c("LDL established (statin / PCSK9 RCTs)","Adiposity established (strong)",
             "Glycaemia definitional","Adiposity established","BP established (per mmHg)",
             "Atherogenic cholesterol established","TG-rich lipoprotein established",
             "Adiposity established","BP established (per mmHg)",
             # Round 5 (M2). Two defects in one label. "Non-causal … confounded" asserts more than
             # the design gives — MVMR shows attenuation under conditioning, not non-causality, and
             # the manuscript says so. And "Fig 6" is a stale main-figure reference: the 2026-07-25
             # migration moved main Figure 6 to Supplementary Figure S7, but the rewrite only ever
             # touched .md sources, so this literal inside a RENDERER survived — and Gate F21, which
             # catches dangling main-figure callouts, reads text surfaces and not PDF text layers.
             "Marginal inverse association attenuates\nafter multivariable conditioning\n(Supplementary Figure S7)"),
  stringsAsFactors = FALSE)

d <- do.call(rbind, lapply(seq_len(nrow(spec)), function(i){
  r <- raw[raw$exposure==spec$exp[i] & raw$outcome==spec$out[i], ]
  data.frame(edge=sprintf("%s → %s", spec$exp[i], spec$out[i]), role=spec$role[i], expect=spec$expect[i],
             b=r$ivw_b[1], lo=r$ivw_b[1]-1.96*r$ivw_se[1], hi=r$ivw_b[1]+1.96*r$ivw_se[1],
             p=r$ivw_p[1], nsnp=r$nsnp[1], stringsAsFactors=FALSE)
}))
# top-to-bottom order: positive controls, canonical, negative control (numeric y for clean annotation)
d$role  <- factor(d$role, levels=c("Positive control","Canonical","Correlated-marker control"))
d$ypos  <- rev(seq_len(nrow(d)))   # first row at top
ROLE_COL <- c("Positive control"="#2E7D32", "Canonical"="#0072B2", "Correlated-marker control"="#D55E00")

# DERIVE from the committed edge table (was hardcoded 0.05/111, the superseded denominator).
BONF <- 0.05/nrow(read.csv(file.path(RES, "forward_local_edges.csv")))
# Layout pass (2026-09-24): the text column was drawn INSIDE the data range, so xlim ran to 3.15 to hold
# it: the forest used 41% of the panel, ticks 2 and 3 had no data, and the x title sat ~92 pt off the
# forest. The panel now ends at 1.3 and the column is drawn in the right plot margin (clip="off", the
# 136-pt margin below); XT is still in data units, so a change to xlim or that margin moves the column.
XT <- 1.42   # left edge of the expectation-text column (right plot margin; panel edge ~1.39)
# Annotation rule (2026-09-25): XT was 1.47. At 7 pt the column's longest line ("Marginal inverse association
# attenuates") ended 0.3 pt from the page edge, so the column moves 0.05 units (~7 pt) left, back to the ~7.6 pt
# right margin it had at 6.6 pt. The divider (XT-0.04) stays ~20 pt clear of the widest CI (HbA1c → T2D, 1.25).
# Fix (2026-09-25): at XT-0.04 = 1.38 the divider moved inside the panel edge (1.3875) and stood over the end of
# the x axis; at XT-0.02 = 1.40 it sits just outside the panel again, between the axis end and the column.
YTOP <- max(d$ypos)

sf2 <- ggplot(d, aes(b, ypos, colour=role)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  # Layout pass (2026-09-24): x was XT-0.08; y was 0.4, lowered with the HDL block (vjust 0.75 below) so the
  # divider still runs to the block's last line.
  annotate("segment", x=XT-0.02, xend=XT-0.02, y=0.2, yend=YTOP+0.6, linewidth=0.3, colour="grey85") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.55, orientation="y") +
  geom_point(aes(shape=ifelse(p<BONF,"sig","ns")), size=2.3, fill="white", stroke=0.7) +
  # Layout pass (2026-09-24): a label centred on an estimate near zero is crossed by the zero line (both SBP
  # rows, 0.03); those labels start at the estimate instead.
  # Annotation rule (2026-09-25): the value labels, the expectation column and its header are all ANNOT (7 pt);
  # they were 6.9, 6.6 and 7.4 pt.
# 2026-10-21 (v4.8 A3.0): negatives print with a true minus (fmt_minus, fig_setup.R); the digits are unchanged.
  geom_text(aes(label=fmt_minus(sprintf("%.2f", b)), hjust=ifelse(abs(b) < 0.1, -0.1, 0.5)), vjust=-0.95,
            size=ANNOT, colour="black") +
  # Layout pass (2026-09-24): the three-line HDL block was centred on its row and nearly touched the SBP → CAD
  # line above, reading as its continuation; vjust 0.75 drops it ~5 pt so its first line sits on the row.
  geom_text(aes(x=XT, label=expect, vjust=ifelse(grepl("\n", expect), 0.75, 0.5)), hjust=0,
            size=ANNOT, colour="grey20", lineheight=0.9) +
  annotate("text", x=XT, y=YTOP+0.85, label="Canonical expectation", hjust=0, fontface=2,
           size=ANNOT, colour="grey30") +
  scale_colour_manual(values=ROLE_COL, name=NULL) +
  scale_shape_manual(values=c(sig=16, ns=1), guide="none") +
  # Layout pass (2026-09-24): was add=c(0.6, 1.1). The header annotation at YTOP+0.85 already trains the
  # y range, so the extra 1.1 rows above it left a ~25-pt empty band under the legend. The divider (y=0.2)
  # trains the bottom, so 0.3 here puts the axis 0.5 row below the old 0.4 end, room for the lowered HDL block.
  scale_y_continuous(breaks=d$ypos, labels=d$edge, expand=expansion(add=c(0.3, 0.35))) +
  labs(x="IVW MR estimate (per-SD / per-unit exposure; log-OR disease outcome)", y=NULL,
       title="Pipeline recovers canonical MR estimates and controls") +
  coord_cartesian(xlim=c(-0.45, 1.3), clip="off") +   # Layout pass (2026-09-24): was 3.15 (see XT)
  theme_ckm(legend="top") +
  theme(legend.position="top", plot.margin=margin(11,136,4,4)) +   # Layout pass (2026-09-24): right 8 -> 136 holds the text column
  # Typography pass (2026-09-25): tick labels (edge names and x values) 10 -> 8 pt, the house size for axis
  # ticks. The axis title and the legend stay at the theme's 10 pt.
  theme(axis.text=element_text(size=8))

save_fig(sf2, "SupplFig2", 170, 103)
cat("SF2 done:", nrow(d), "edges (", sum(d$p<BONF), "Bonferroni-sig )\n")
