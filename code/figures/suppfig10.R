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
# Supplementary Figure S10 -- Staging concordance by cohort and European versus East Asian effect sizes.
# v4.8 A3.4 (2026-10-23): the old main Figure 4a (staging concordance by cohort), 4b (each cohort's own label-permutation null) and 4c (EUR-EAS effect scatter, comparable-scale
# edges, with the fitted scaling line) moved here unchanged except that the scaling slope is the v48 refit. Companion to main Figures 1 and 4.
# Panels: a staging concordance by cohort, b each cohort's observed value against its own exact null, c European versus Biobank Japan effect sizes.
source(file.path(P4_BASE, "figures", "fig_setup.R"))
suppressMessages(library(dplyr))
# Round-7 C089: the panels printed raw P values (P=0.001515) while the legend and the Results print
# 1.0 x 10^-3. Round 7b: every P on this figure now goes through rt_p() in fig_setup.R (rich text);
# the unicode formatter it replaces printed a superscript minus Arial does not have.
D    <- file.path(FIG, "data")
DD6  <- file.path(FIG, "suppfig_data")
ee   <- rd("eur_vs_eas_comparison.csv")

# ---------------------------------------------------------------- 4a. 3-cohort staging concordance
stat132 <- read.csv(file.path(D, "fig1_staging_stat.csv"), stringsAsFactors=FALSE)
getv <- function(k) as.numeric(stat132$value[stat132$metric==k])
obs6 <- read.csv(file.path(DD6, "suppfig6_observed.csv"), stringsAsFactors=FALSE)
eas  <- obs6[obs6$cohort %in% c("BBJ","TPMI"), c("cohort","concordance","perm_p")]
st <- rbind(data.frame(cohort="EUR", concordance=getv("observed_concordance"), perm_p=getv("perm_p")), eas)
# EUR staging P must equal the canonical value from fig1_staging_stat.csv (now the EXACT enumerated
# 2/1980 = 1.0e-3), and it must equal the value in suppfig6_observed.csv (same statistic, two files).
stopifnot(abs(st$perm_p[st$cohort=="EUR"] - as.numeric(stat132$value[stat132$metric=="perm_p"])) < 1e-9)
stopifnot(abs(st$perm_p[st$cohort=="EUR"] - obs6$perm_p[obs6$cohort=="EUR"]) < 1e-9)
st$cohort <- factor(st$cohort, levels=c("EUR","BBJ","TPMI"))
# Round 10 (internal review 2.2): "beyond chance" named no null. Europe exceeds its EXACT label-permutation
# null but NOT the degree-preserving rewiring null (Figure 1f), so the key names the null it tests.
st$sig <- ifelse(st$perm_p < 0.05, "exceeds label-permutation null", "not significant")
# A3.6 (2026-10-23): ONE colour encoding across the panels. A hue names a COHORT (a and b: EUR, BBJ, TPMI, as COHORT_COL everywhere in the paper); significance is carried by the
# FILL (solid for a value that exceeds its null, a light tint with the cohort's own outline for one that does not) and never by a hue. Panel a used a dark green for 'exceeds the
# null' and panel c the Biobank Japan green for 'P < 0.05 in both': one green with two meanings, and the green of the BBJ line in b a third. Panel c compares two cohorts per
# point, so it names no cohort and uses neutral ink only.
COH3 <- c(EUR=COHORT_COL[["EUR"]], BBJ=COHORT_COL[["BBJ"]], TPMI=COHORT_COL[["TPMI"]])
p_stage <- ggplot(st, aes(cohort, concordance, fill=cohort, colour=cohort)) +
  geom_col(aes(alpha=sig), width=0.5, linewidth=0.5) +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey60", linewidth=0.3) +
  # Round 7c: no masking box -- in the gap between two bars it notched both. The label sits above the
  # dashed line in its own space to the right of the TPMI bar. Round 10: the line is the MEAN of the
  # label-permutation null (0.50 for every cohort), not "chance" in general; two short lines fit the
  # ~25 pt gap beside the TPMI bar where a one-line "label-permutation mean" (84 pt) could not.
  # A3.4f (2026-10-23): the label overprinted the TPMI bar's right edge; the expansions are 1.1 on the left (was 1.0) and 1.2 on the right (was 0.85), the bars are 0.5 wide (was 0.62) and panel a is 1.1 wide in the layout (was 0.95), which keeps the bar spacing
  # at or above its old pixel size, so the BBJ label still clears the TPMI bar, the EUR label clears the y axis, and the two lines of the label (about 0.77 of a bar spacing wide) start 0.2 to the right of the bar.
  annotate("text", x=4.17, y=0.515, hjust=1, vjust=0, label="null\nmean", lineheight=0.85,
           size=ANNOT, colour="grey55") +
  scale_x_discrete(expand=ggplot2::expansion(add=c(1.1, 1.2))) +
  rt_text(aes(label=paste0(sprintf("%.3f", concordance), "<br>", rt_p(perm_p, "*P* = "))),
          vjust=-0.2, size=ANNOT) +
  # Layout pass (2026-09-24): the keys are collected into one strip at the foot, so each block is titled
  # with the panel it explains (this green is not panel c's green).
  scale_fill_manual(values=COH3, guide="none") + scale_colour_manual(values=COH3, guide="none") +
  scale_alpha_manual(values=c("exceeds label-permutation null"=1, "not significant"=0.22), name="a") +
  guides(alpha=guide_legend(nrow=2, override.aes=list(fill="grey25", colour="grey25"))) +
  scale_y_continuous(breaks=c(0, 0.3, 0.6, 0.9)) +   # A3.4: no 1.2 tick (concordance <= 1), which sat under the panel tag in this layout
  labs(x=NULL, y="Cross-stage concordance") +
  coord_cartesian(ylim=c(0,1.15)) + theme_ckm(legend="bottom")

# ---------------------------------------------------------------- 4b. each cohort's own permutation null
nulls6 <- rbind(
  data.frame(cohort="EUR",  concordance=read.csv(file.path(D,"fig1_permnull.csv"))$concordance),
  data.frame(cohort="BBJ",  concordance=read.csv(file.path(DD6,"suppfig6_null_BBJ.csv"))$concordance),
  data.frame(cohort="TPMI", concordance=read.csv(file.path(DD6,"suppfig6_null_TPMI.csv"))$concordance))
nulls6$cohort <- factor(nulls6$cohort, levels=c("EUR","BBJ","TPMI"))
ob <- st; ob$lab <- paste0(sprintf("obs=%.3f", ob$concordance), "<br>", rt_p(ob$perm_p, "*P* = "))
# the plotted EUR null must reproduce the printed EUR P (self-check, mirrors fig1.R)
p_emp <- mean(nulls6$concordance[nulls6$cohort=="EUR"] >= ob$concordance[ob$cohort=="EUR"])
stopifnot(abs(p_emp - ob$perm_p[ob$cohort=="EUR"]) < 1e-9)
# A3.6 (2026-10-23): the observed value is a MARKER above the tallest bar (as in Figure 1c), not a line through the facet. The TPMI observed line, at 1.000, was drawn over the
# null's bar at 1.0 and hid it (the same defect class as Figure 1c's observed segment); the marker sits at OBS_Y, above every bar of every facet, and a guard at the end of this
# script reads the rendered PDF to prove it (prep_fig2.py --guard-s10).
OBS_Y <- 5.15
ob$ymark <- OBS_Y
p_null <- ggplot(nulls6, aes(concordance)) +
  geom_histogram(aes(y=after_stat(density)), bins=34, fill="grey82", colour="white", linewidth=0.12) +
  geom_point(data=ob, aes(x=concordance, y=ymark, colour=cohort, fill=cohort), shape=25, size=2.2, stroke=0.3) +
  # Typography pass (2026-09-25): obs/P labels were FS/.pt-1.6 = 5.45 pt; no text below 6 pt.
  # Annotation rule (2026-09-25): at 7 pt the BBJ label, left of its line, ran onto the 0.49 and 0.55 bars; it now
  # sits right of its line (threshold 0.6 -> 0.8), over the low right tail. EUR and TPMI stay left of theirs.
  rt_text(data=ob, aes(x=ifelse(concordance>0.8, concordance-0.10, concordance+0.10), y=Inf,
                       label=lab, colour=cohort),
          hjust=ifelse(ob$concordance>0.8,1,0), vjust=1.2, size=ANNOT, show.legend=FALSE) +   # A3.4f: vjust stays 1.2 so every label's advance box lies inside its facet (0.95 put the EUR box 0.6 pt above the facet's top edge)
  facet_wrap(~cohort, ncol=1, strip.position="right") +
  scale_colour_manual(values=COH3, guide="none") + scale_fill_manual(values=COH3, guide="none") +
  labs(x="Cross-stage concordance", y="Null density") +
  scale_x_continuous(breaks=c(0, 0.5, 1)) +   # A3.4f: with the upper limit at 1.17 the default breaks added a tick at 1.2, a concordance that cannot occur; five labelled ticks touched in the narrower panel, so three
  scale_y_continuous(breaks=c(0, 2, 4)) +   # round 7d: five ticks per strip overprinted
  # A3.4: ylim 0-5.4 gave headroom so the longer italic P label sits above the tallest bars; A3.4f: 0-6.6, because the EUR label's 'P =' touched the 0.50 bar's top.
  # Round 10: the lower limit was 0.1, which clipped 10.7% of the TPMI null's mass off the panel.
  # A3.4f (2026-10-23): the BBJ label ('obs=0.727', right of its line at 0.727) ran 1.2 pt past the facet's right edge (x = 1.04) and its last digit was cut by the
  # panel clip (V6's finding; gate F49 now reads every figure PDF for text the figure hides). The upper limit is 1.17: the label's advance box (ink plus side bearings) then lies wholly inside the facet too, 3 pt from its edge.
  coord_cartesian(xlim=c(-0.02, 1.33), ylim=c(0, 6.6)) + theme_ckm() +
  # Layout pass (2026-09-24): strips read top-to-bottom (-90) instead of horizontally; the horizontal
  # 'TPMI' strip set a ~26 pt right-hand column that the histograms now get back.
  theme(strip.text.y=element_text(angle=-90))

# ---------------------------------------------------------------- 4c. EUR vs EAS effect scatter
# NON-COMPARABLE TRAITS EXCLUDED, on EITHER side of the edge. The E5 scale dictionary (Supp Table S15)
# marks SBP (EUR per-mmHg vs EAS per-SD), HbA1c (EUR %-units vs EAS rank-inverse-normal) and eGFR
# (EUR log-eGFR per-SD vs EAS RINT) as magnitude-non-comparable -> "sign only". An identity line is
# meaningless for any edge touching one of them. This is the SAME exclusion rule the Methods state for
# the comparable-scale effect correlation; it previously dropped only SBP-as-exposure.
# The fitted EUR->EAS global scale offset, read from the file that estimates it (script 67), so this
# panel and Supplementary Figure S6e cannot print different slopes.
# 2026-10-23 (v4.8 A3.4): the slope is the Biobank Japan within-cohort family refit of v4.8 (results/v48/interaction_global_scale_v48.csv: 67 edges, 0.435), no longer the
# v4.7 file (0.436); figures/prep_fig4.py asserts the CSV against its JSON and against the legend (0.435, K = 67, dispersion 5.7).
.gs <- read.csv(file.path(BASE, "results", "v48", "interaction_global_scale_v48.csv"), stringsAsFactors=FALSE)
GLOBAL_SLOPE <- unique(.gs$global_slope)
stopifnot(length(GLOBAL_SLOPE) == 1, is.finite(GLOBAL_SLOPE), nrow(.gs) == 67, unique(.gs$family) == "Biobank Japan within-cohort family")

NONCOMP <- c("SBP", "HbA1c", "eGFR")
.touches <- function(edges, traits) {
  parts <- strsplit(edges, "->", fixed=TRUE)
  vapply(parts, function(p) any(p %in% traits), logical(1))
}
sc <- ee[!.touches(ee$edge, NONCOMP), ]
stopifnot(!any(.touches(sc$edge, NONCOMP)))
# 2026-09-28: the two classes are named by what both_sig encodes (scripts/13c_eur_eas_comparison.py: nominal
# P < 0.05 in BOTH ancestries). The second class holds edges significant in Europeans only, in East Asians only, or
# in neither, so it is keyed "P < 0.05 in one or neither". Explicit levels keep the key order (both first).
.BOTH <- c("P < 0.05 in both", "P < 0.05 in one or neither")
.BOTH_LAB <- setNames(sub("^P ", "*P* ", .BOTH), .BOTH)
sc$both <- factor(ifelse(as.character(sc$both_sig) %in% c("TRUE","True","true"), .BOTH[1], .BOTH[2]), levels=.BOTH)
stopifnot(!anyNA(sc$both), as.character(sc$both_sig) %in% c("TRUE","True","true","FALSE","False","false"))
# 2026-09-28: grey rows are drawn first, so no grey triangle covers a green circle (points are painted in row order).
sc <- sc[order(sc$both == .BOTH[1]), ]
labpts <- sc[sc$edge %in% c("LDL->CAD","TC->CAD","BMI->HF","BMI->Stroke","T2D->CAD","BMI->T2D","TG->CAD"), ]
# Round 10: the labels are PINNED. ggrepel lays out at draw time with the device's font metrics, so the
# ragg PNG and the cairo PDF got different layouts: the PNG was clean while the PDF printed "TG->CAD" and
# "BMI->HF" fused together with the fitted line through them. Fixed coordinates give one layout in both
# files; each position was chosen clear of the identity line, the fitted line and every point, and was
# checked by viewing BOTH renders. Segments are drawn under the points, so each leader ends at its dot.
# Annotation rule (2026-09-25): at 7 pt the BMI->HF and BMI->T2D boxes covered the edges of points (the one at
# (0.91, 0.62), and BMI->T2D's own), and no BMI->HF position fits its box between that point and the fitted line.
# The points are therefore drawn AFTER the labels (as in Figure 3e), and BMI->HF drops to ly 0.50 (was 0.52) so its
# text clears the point above by ~3 pt and its box clears the fitted line.
.lab <- data.frame(
  edge = c("TC->CAD", "LDL->CAD", "BMI->HF", "TG->CAD", "BMI->Stroke", "T2D->CAD", "BMI->T2D"),
  lx   = c(0.30,      0.46,       0.62,      0.62,      -0.02,         0.12,       0.99),
  ly   = c(0.64,      0.80,       0.50,      0.12,       0.30,        -0.33,      -0.27),
  hj   = c(1,         1,          0,         0,          1,            1,          1),
  stringsAsFactors = FALSE)
stopifnot(setequal(.lab$edge, labpts$edge))
.lab <- merge(.lab, labpts[, c("edge", "EUR_b", "EAS_b")], by = "edge")
.lab$disp <- disp_edge(.lab$edge)
p_scatter <- ggplot(sc, aes(EUR_b, EAS_b)) +
  geom_hline(yintercept=0, linewidth=0.25, colour="grey80") + geom_vline(xintercept=0, linewidth=0.25, colour="grey80") +
  geom_abline(slope=1, intercept=0, linetype="dashed", colour="grey75", linewidth=0.3) +
  # The global EUR->EAS scale offset fitted in Supplementary Figure S6e. Drawing it here stops the
  # identity line reading as the expectation: it is not, and the paper says so.
  geom_abline(slope=GLOBAL_SLOPE, intercept=0, linetype="solid", colour=POS_COL, linewidth=0.45) +
  geom_segment(data=.lab, aes(x=lx, y=ly, xend=EUR_b, yend=EAS_b), colour="grey45", linewidth=0.2,
               inherit.aes=FALSE) +
  # Typography pass (2026-09-25): edge labels, offset note and formula were FS/.pt-1.5 = 5.73 pt and the
  # comparable-scale note FS/.pt-1.7 = 5.16 pt; all now 6 pt (the beta subscripts scale with their base).
  # Annotation rule (2026-09-25): now 7 pt (ANNOT).
  # Final check (2026-09-25): the zero lines ran through "T2D→CAD"; labels sit on borderless white boxes, as in
  # Figures 2c, 3d and 3e, so a reference line stops behind the text.
  geom_label(data=.lab, aes(x=lx, y=ly, label=disp, hjust=hj), size=ANNOT, colour="grey25",
             fill="white", border.colour=NA, label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt"),
             inherit.aes=FALSE) +
  geom_point(aes(colour=both, shape=both), size=1.9) +   # after the labels, so no white box covers a point
  # A3.4f: the P of the key is italic (ggtext markdown labels; the same labels on the colour and the shape scale so the two keys merge).
  # A3.6: neutral ink (no cohort hue: each point compares two cohorts); the two classes differ in tone and in shape.
  scale_colour_manual(values=setNames(c("grey20", "grey62"), .BOTH), name="c", labels=.BOTH_LAB) +
  # Redundant encoding (2026-09-28): the two classes also differ in SHAPE (circle / triangle), so they separate in
  # grayscale. Shape, not filled vs open: five edges of the "one or neither" class are significant in East Asians
  # only, and the figure reads open marks as non-significant. Same name as the colour scale, so the two keys merge.
  scale_shape_manual(values=setNames(c(19, 17), .BOTH), name="c", labels=.BOTH_LAB) +
  labs(x="EUR MR estimate", y="EAS (BBJ) MR estimate") +
  # Round 7b: at (-0.45, 0.9) this printed over the fitted-offset formula. It now rides the identity
  # line in the empty upper right, where no comparable-scale point falls.
  annotate("text", x=0.72, y=0.88, label="y = x", colour="grey55", size=ANNOT, angle=44) +
  # Round 4 (T2-7): the solid line was visible but not self-identifying. The label is BUILT from
  # GLOBAL_SLOPE, never typed, so it cannot drift from the line it names or from Supplementary
  # Figure S6e, which reports the same fit. Gate F13 asserts the number reaches SupplFig10.pdf.
  # It is placed in the EMPTY upper-left quadrant, NOT riding the line: an angled label on the line
  # ran straight through the TG->CAD / BMI->HF labels and the central point cloud (checked in the PNG).
  # plotmath, not "beta_EAS", so the panel prints a real subscript rather than a variable name.
  # Round-7 C029: at 170 mm the two-line note reached the TC->CAD point label. It moves to the
  # empty lower-right quadrant, where no comparable-scale edge falls.
  # Final check (2026-09-25): the x = 0 line ran through "global" and the EUR subscript; white boxes, as above.
  # Annotation rule (2026-09-25): the "solid line: fitted global offset" line and the comparable-scale note are
  # removed (legend c carries both); the formula, in the solid line's colour, stays as its key. At 7 pt it reached
  # "LDL→CAD" at y = 0.86, so it takes the removed line's place (y = 0.985).
  annotate("label", x=-0.53, y=0.985, hjust=0, colour=POS_COL, size=ANNOT, parse=TRUE,
           label=sprintf("beta[EAS] == %.3f ~ \"\u00d7\" ~ beta[EUR]", GLOBAL_SLOPE), fill="white", border.colour=NA,
           label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt")) +
  # Layout pass (2026-09-24): two rows, like the a and d keys, so the three keys collected into one
  # bottom band fit the page width (one row ran the band past the right edge).
  guides(colour=guide_legend(nrow=2)) +
  coord_cartesian(xlim=c(-0.55,1.05), ylim=c(-0.55,1.05)) + theme_ckm(legend="bottom")


# ---------------------------------------------------------------- assemble: one row, a | b | c
# tag order = a staging, b nulls, c scatter. The keys of a and c are collected into one band at the foot (as in the old Figure 4).
# A3.4f (2026-10-23): panel a's y-axis title was not in the PDF. free(p_stage, type = "space", side = "l") let the axis title hang outside the canvas, where the page
# crops it, so the old 4a's 'Cross-stage concordance' was lost (V6's finding). The plain panel keeps its title and the layout absorbs its width.
sf10 <- (p_stage | p_null | p_scatter) +
  plot_layout(widths=c(1.1, 1, 1.3), guides="collect") +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold"))) &
  theme(legend.position="bottom", legend.box="horizontal", legend.title.position="left",
        legend.title=element_text(face="bold", size=8, vjust=0.5, margin=margin(r=4)),
        legend.text=ggtext::element_markdown(size=8),
        axis.text=element_text(size=8))
save_fig(sf10, "SupplFig10", 170, 88)
# ---------------------------------------------------------------- guard: no null bar hidden under an observed value, and one hue per meaning
# prep_fig2.py --guard-s10 reads the rendered PDF's vector layer: in each of the three facets of panel b the observed marker lies above the tallest grey null bar and nothing in a
# cohort colour overlaps a null bar; a hue of COHORT_COL is not used in panel c; fewer than three facets or markers is a blind reader and fails.
.py_exe <- Sys.which("python")
if (!nzchar(.py_exe)) stop("S10 guard: python not found on the PATH")
.g <- suppressWarnings(system2(.py_exe, c("-X", "utf8", shQuote(file.path(FIG, "prep_fig2.py")), "--guard-s10", shQuote(file.path(FIG, "SupplFig10.pdf"))), stdout = TRUE, stderr = TRUE))
cat(.g, sep = "\n")
if (!is.null(attr(.g, "status")) && attr(.g, "status") != 0) stop("S10 guard FAILED: an observed value hides a null bar or a hue is reused (see the lines above)")
