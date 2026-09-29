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
# Figure 4 — Suggestive, not definitive, portability to East Asians; staging exceeds its label-permutation null only in EUR.
# a 3-cohort staging concordance · b each cohort's own permutation null · c EUR-vs-EAS effect scatter
# d forward-cascade replication incl. ZERO-OVERLAP BBJ->TPMI · e SBP/BMI -> CKD across four kidney outcomes
# f H3 dependence-robust portability (edge- vs node-block bootstrap)
#
# 2026-07-22 REVISION (132-edge rewrite):
#   - panel a NO LONGER hardcodes the staging table. EUR is read from data/fig1_staging_stat.csv (the
#     132-edge network: 0.926, exact P = 2/1,980 = 1.0e-3 since the 2026-09-16 HbA1c provenance
#     correction; 3/1,980 = 1.5e-3 before it); the previous literal P=0.0018 was the SUPERSEDED 111-edge value.
#     BBJ/TPMI are read from suppfig_data/suppfig6_observed.csv (EAS networks, unaffected by EUR completion).
#   - panel b EUR null now uses the 132-edge null vector (data/fig1_permnull.csv); BBJ/TPMI keep their own.
#   - panel f REPLACES the retired node-netflow/Kendall-tau panel. Kendall tau=0.49 and the 44/65 binomial
#     assumed edge independence and are NO LONGER claimed in the Results; H3's node-block bootstrap is the
#     dependence-robust statistic and it INCLUDES chance. Data: data/fig4_portability*.csv (H3).
#   - panel d adds the zero-overlap BBJ-exposure -> TPMI-outcome series (answers the C5 overlap concern).
source(file.path(P4_BASE, "figures", "fig_setup.R"))
suppressMessages(library(dplyr))
# Round-7 C089: the panels printed raw P values (P=0.001515) while the legend and the Results print
# 1.0 x 10^-3. Round 7b: every P on this figure now goes through rt_p() in fig_setup.R (rich text);
# the unicode formatter it replaces printed a superscript minus Arial does not have.
D    <- file.path(FIG, "data")
DD6  <- file.path(FIG, "suppfig_data")
ee   <- rd("eur_vs_eas_comparison.csv"); tb <- rd("tpmi_bbj_eur_comparison.csv")
xc   <- rd("network_crosscohort_bbj_tpmi.csv")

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
p_stage <- ggplot(st, aes(cohort, concordance, fill=sig)) +
  geom_col(width=0.62) +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey60", linewidth=0.3) +
  # Round 7c: no masking box -- in the gap between two bars it notched both. The label sits above the
  # dashed line in its own space to the right of the TPMI bar. Round 10: the line is the MEAN of the
  # label-permutation null (0.50 for every cohort), not "chance" in general; two short lines fit the
  # ~25 pt gap beside the TPMI bar where a one-line "label-permutation mean" (84 pt) could not.
  annotate("text", x=3.83, y=0.515, hjust=1, vjust=0, label="null\nmean", lineheight=0.85,
           size=ANNOT, colour="grey55") +
  scale_x_discrete(expand=ggplot2::expansion(add=c(0.6, 0.85))) +
  rt_text(aes(label=paste0(sprintf("%.3f", concordance), "<br>", rt_p(perm_p))),
          vjust=-0.2, size=ANNOT) +
  # Layout pass (2026-09-24): the keys are collected into one strip at the foot, so each block is titled
  # with the panel it explains (this green is not panel c's green).
  scale_fill_manual(values=c("exceeds label-permutation null"="#2E7D32","not significant"=NULL_COL),
                    name="a") +
  guides(fill=guide_legend(nrow=2)) +
  labs(x=NULL, y="Cross-stage concordance") +
  coord_cartesian(ylim=c(0,1.15)) + theme_ckm(legend="bottom")

# ---------------------------------------------------------------- 4b. each cohort's own permutation null
nulls6 <- rbind(
  data.frame(cohort="EUR",  concordance=read.csv(file.path(D,"fig1_permnull.csv"))$concordance),
  data.frame(cohort="BBJ",  concordance=read.csv(file.path(DD6,"suppfig6_null_BBJ.csv"))$concordance),
  data.frame(cohort="TPMI", concordance=read.csv(file.path(DD6,"suppfig6_null_TPMI.csv"))$concordance))
nulls6$cohort <- factor(nulls6$cohort, levels=c("EUR","BBJ","TPMI"))
ob <- st; ob$lab <- paste0(sprintf("obs=%.3f", ob$concordance), "<br>", rt_p(ob$perm_p))
# the plotted EUR null must reproduce the printed EUR P (self-check, mirrors fig1.R)
p_emp <- mean(nulls6$concordance[nulls6$cohort=="EUR"] >= ob$concordance[ob$cohort=="EUR"])
stopifnot(abs(p_emp - ob$perm_p[ob$cohort=="EUR"]) < 1e-9)
COH3 <- c(EUR=COHORT_COL[["EUR"]], BBJ=COHORT_COL[["BBJ"]], TPMI=COHORT_COL[["TPMI"]])
p_null <- ggplot(nulls6, aes(concordance)) +
  geom_histogram(aes(y=after_stat(density)), bins=34, fill="grey82", colour="white", linewidth=0.12) +
  geom_vline(data=ob, aes(xintercept=concordance, colour=cohort), linewidth=0.7) +
  # Typography pass (2026-09-25): obs/P labels were FS/.pt-1.6 = 5.45 pt; no text below 6 pt.
  # Annotation rule (2026-09-25): at 7 pt the BBJ label, left of its line, ran onto the 0.49 and 0.55 bars; it now
  # sits right of its line (threshold 0.6 -> 0.8), over the low right tail. EUR and TPMI stay left of theirs.
  rt_text(data=ob, aes(x=ifelse(concordance>0.8, concordance-0.02, concordance+0.02), y=Inf,
                       label=lab, colour=cohort),
          hjust=ifelse(ob$concordance>0.8,1,0), vjust=1.2, size=ANNOT, show.legend=FALSE) +
  facet_wrap(~cohort, ncol=1, strip.position="right") +
  scale_colour_manual(values=COH3, guide="none") +
  labs(x="Cross-stage concordance", y="Null density") +
  scale_y_continuous(breaks=c(0, 2, 4)) +   # round 7d: five ticks per strip overprinted
  # Round 10: the lower limit was 0.1, which clipped 10.7% of the TPMI null's mass off the panel.
  coord_cartesian(xlim=c(-0.02, 1.04)) + theme_ckm() +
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
.gs <- read.csv(file.path(BASE, "results", "interaction_global_scale.csv"), stringsAsFactors=FALSE)
GLOBAL_SLOPE <- unique(.gs$global_slope)
stopifnot(length(GLOBAL_SLOPE) == 1, is.finite(GLOBAL_SLOPE))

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
  scale_colour_manual(values=setNames(c(unname(COHORT_COL["BBJ"]), "grey62"), .BOTH), name="c") +
  # Redundant encoding (2026-09-28): the two classes also differ in SHAPE (circle / triangle), so they separate in
  # grayscale. Shape, not filled vs open: five edges of the "one or neither" class are significant in East Asians
  # only, and the figure reads open marks as non-significant. Same name as the colour scale, so the two keys merge.
  scale_shape_manual(values=setNames(c(19, 17), .BOTH), name="c") +
  labs(x="EUR MR estimate", y="EAS (BBJ) MR estimate") +
  # Round 7b: at (-0.45, 0.9) this printed over the fitted-offset formula. It now rides the identity
  # line in the empty upper right, where no comparable-scale point falls.
  annotate("text", x=0.72, y=0.88, label="y = x", colour="grey55", size=ANNOT, angle=44) +
  # Round 4 (T2-7): the solid line was visible but not self-identifying. The label is BUILT from
  # GLOBAL_SLOPE, never typed, so it cannot drift from the line it names or from Supplementary
  # Figure S6e, which reports the same fit. Gate F13 asserts the number reaches Figure4.pdf.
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
           label=sprintf("beta[EAS] == %.3f %%*%% beta[EUR]", GLOBAL_SLOPE), fill="white", border.colour=NA,
           label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt")) +
  # Layout pass (2026-09-24): two rows, like the a and d keys, so the three keys collected into one
  # bottom band fit the page width (one row ran the band past the right edge).
  guides(colour=guide_legend(nrow=2)) +
  coord_cartesian(xlim=c(-0.55,1.05), ylim=c(-0.55,1.05)) + theme_ckm(legend="bottom")

# ---------------------------------------------------------------- 4d. cascade replication + ZERO-OVERLAP
# HbA1c->T2D is NOT plotted here: the x-axis is a per-SD magnitude axis and HbA1c is rank-inverse-normal
# in East Asians but %-units in Europeans (Supp Table S15 = "sign only"), so its cross-cohort magnitudes
# are not comparable. Its replication is reported on sign in the text, not on this axis.
cas <- c("LDL->CAD","TC->CAD","TG->CAD","BMI->CAD","BMI->HF")
stopifnot(!any(.touches(cas, NONCOMP)))
d <- tb[tb$edge %in% cas, c("edge","EUR_b","BBJ_b","TPMI_b","EUR_p","BBJ_p","TPMI_p")]
L <- do.call(rbind, lapply(c("EUR","BBJ","TPMI"), function(co)
  data.frame(edge=d$edge, cohort=co, b=as.numeric(d[[paste0(co,"_b")]]), p=as.numeric(d[[paste0(co,"_p")]]))))
xc$edge <- paste0(xc$exposure, "->", xc$outcome)
xcs <- xc[xc$edge %in% cas, ]
L <- rbind(L, data.frame(edge=xcs$edge, cohort="BBJ→TPMI", b=xcs$ivw_b, p=xcs$ivw_p))
L$cohort <- factor(L$cohort, levels=c("EUR","BBJ","TPMI","BBJ→TPMI"))
L$sig <- ifelse(!is.na(L$p) & L$p<0.05, "sig", "ns")
L$edge <- factor(L$edge, levels=rev(cas), labels=rev(disp_edge(cas)))
# Round 8 (figure addendum): the four cohorts were separated by colour alone, so the panel loses
# cohort identity in grayscale and under deuteranopia. Cohort now carries a SHAPE as well (COHORT_SHP,
# shared with panel e and Supplementary Figure S6a); significance moves to the FILL of those open
# shapes — filled = P < 0.05, white = n.s. — which is the convention the figure legend already states.
L$fillby <- ifelse(L$sig == "sig", as.character(L$cohort), "n.s.")
.CCOL <- c(COHORT_COL[c("EUR","BBJ","TPMI")], "BBJ→TPMI"="#333333")
p_casc <- ggplot(L, aes(b, edge, colour=cohort, shape=cohort, fill=fillby)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  # Final check (2026-09-25): at width 0.68 the four cohorts sat ~5 pt apart for ~6-pt markers, so the open
  # BBJ→TPMI diamond sat on the open TPMI triangle in the TG→CAD row; 0.9 separates every pair.
  geom_point(size=1.9, stroke=0.6, position=position_dodge(width=0.9)) +   # 2.1 -> 1.9 with the wider dodge
  scale_colour_manual(values=.CCOL, name="d, e") +       # one name for both, so the two guides merge
  scale_shape_manual(values=COHORT_SHP[c("EUR","BBJ","TPMI","BBJ→TPMI")], name="d, e") +
  scale_fill_manual(values=c(.CCOL, "n.s."="white"), guide="none") +
  labs(x="MR estimate (per SD)", y=NULL) +
  # The keys would otherwise draw as OPEN shapes (fill is not in the guide), which reads as "n.s."
  # under this figure's own filled/open convention; the keys are forced to the cohort fill.
  guides(colour=guide_legend(nrow=2, override.aes=list(fill=unname(.CCOL))),
         shape=guide_legend(nrow=2, override.aes=list(fill=unname(.CCOL)))) +
  # Layout pass (2026-09-24): the upper limit was 1.65, sized for the HbA1c->T2D row that is no longer
  # plotted (see above); the 20 plotted estimates run 0.066-0.588, so 58% of the panel was empty.
  scale_x_continuous(breaks=seq(0, 0.6, 0.2)) +   # one decimal, as on the other MR-estimate axes here
  coord_cartesian(xlim=c(-0.15,0.75)) + theme_ckm(legend="bottom")

# ---------------------------------------------------------------- 4e. blood pressure / adiposity -> kidney damage
# Round 7b (biological/clinical review): moved here from Supplementary Figure S6a so the main
# cross-ancestry figure shows the biological direction the Abstract leads with, not only topology
# statistics. Same source (suppfig_data/fig5_source.csv panel "a"), same estimator. P values use this
# figure's single formatter, so panel and prose print the same string.
.k <- read.csv(file.path(DD6, "fig5_source.csv"), stringsAsFactors = FALSE)
.k <- .k[.k$panel == "a", ]
kz <- data.frame(edge=.k$label, coh=.k$group, b=.k$b, se=.k$se, p=.k$p)
kz$lo <- kz$b - 1.96*kz$se; kz$hi <- kz$b + 1.96*kz$se
KCOH <- c("Europeans (CKDGen)", "East Asians (Biobank Japan)", "East Asians (TPMI)",
          "East Asians (zero-overlap)")
stopifnot(nrow(kz) == 8, all(kz$coh %in% KCOH))
# Layout: cohorts carry panel d's names and colours (BBJ→TPMI = the zero-overlap design), and
# significance is filled vs open, the convention the legend states for the whole figure. P values sit
# in a fixed right-hand column at the precision the Results prints (9 × 10⁻⁷, 0.74, 0.058, ...):
# drawn above the points they crowded the rows and the top one was cut by the facet strip.
KLAB <- c("Europeans (CKDGen)"="EUR", "East Asians (Biobank Japan)"="BBJ",
          "East Asians (TPMI)"="TPMI", "East Asians (zero-overlap)"="BBJ→TPMI")
stopifnot(setequal(names(KLAB), KCOH))
kz$coh <- factor(unname(KLAB[as.character(kz$coh)]), levels=rev(unname(KLAB)))
kz$edge <- factor(kz$edge, levels=c("SBP → CKD", "BMI → CKD"))
kz$sig <- ifelse(kz$p < 0.05, "sig", "ns")
kz$plab <- rt_p(kz$p, dec=NA, sig=1)
# Round 8: cohort shapes here too, so the same cohort reads the same way in panels d and e.
kz$fillby <- ifelse(kz$sig == "sig", as.character(kz$coh), "n.s.")
p_renal <- ggplot(kz, aes(b, coh, colour=coh, shape=coh, fill=fillby)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.4, stroke=0.8) +
  # Typography pass (2026-09-25): P column was FS/.pt-1.5 = 5.73 pt; now 6 pt. Annotation rule (2026-09-25): 7 pt.
  rt_text(aes(x=1.42, label=plab), hjust=1, size=ANNOT, colour="grey25") +
  facet_wrap(~edge, ncol=1, scales="free_y") +
  scale_colour_manual(values=c(COHORT_COL[c("EUR","BBJ","TPMI")], "BBJ→TPMI"="#333333"), guide="none") +
  scale_shape_manual(values=COHORT_SHP[c("EUR","BBJ","TPMI","BBJ→TPMI")], guide="none") +
  scale_fill_manual(values=c(COHORT_COL[c("EUR","BBJ","TPMI")], "BBJ→TPMI"="#333333", "n.s."="white"),
                    guide="none") +
  scale_x_continuous(breaks=c(-0.5, 0, 0.5)) +
  labs(x="MR estimate on CKD (log-OR per SD)", y=NULL) +
  coord_cartesian(xlim=c(-0.55, 1.45)) +
  theme_ckm() +
  theme(strip.text=element_text(face=2, hjust=0))

# ---------------------------------------------------------------- 4f. H3 dependence-robust portability
po <- read.csv(file.path(D, "fig4_portability.csv"), stringsAsFactors=FALSE)
mt <- read.csv(file.path(D, "fig4_portability_meta.csv"), stringsAsFactors=FALSE)
gm <- function(k) mt$value[mt$stat==k]
sg <- po[po$stat=="Sign concordance", ]
# 2026-07-25: the NODE-level (dependence-robust) interval is the PRIMARY portability result and the
# edge-level one is secondary, because resampling edges independently is anticonservative when edges
# share nodes. The hierarchy is made visible in the panel rather than left to the legend: node-level
# is drawn on top (last factor level) and both rows carry their rank. verdict is computed from the raw
# block name BEFORE relabelling, so the label text cannot silently change which row is which.
sg$verdict <- ifelse(sg$block=="Node-level", "includes chance", "excludes chance")
sg$block <- factor(ifelse(sg$block=="Node-level", "Node-level\n(primary)", "Edge-level\n(secondary)"),
                   levels=c("Edge-level\n(secondary)", "Node-level\n(primary)"))
stopifnot(nlevels(sg$block)==2, !any(is.na(sg$block)))
p_port <- ggplot(sg, aes(estimate, block, colour=verdict)) +
  annotate("rect", xmin=-Inf, xmax=0.5, ymin=-Inf, ymax=Inf, fill="grey94") +
  geom_vline(xintercept=0.5, linetype="dashed", linewidth=0.4, colour="grey45") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.7, orientation="y") +
  geom_point(size=2.8) +
  geom_text(aes(label=sprintf("[%.2f, %.2f]", lo, hi)), vjust=-1.25, size=ANNOT, colour="black") +
  # Typography pass (2026-09-25): verdicts and the note were FS/.pt-1.6 = 5.45 pt, "chance" FS/.pt-1.5 =
  # 5.73 pt; all now 6 pt (7 pt, ANNOT, under the annotation rule of 2026-09-25, as is the CI label). The note
  # is still one rt_annot call and its first line is still drawn as one
  # TJ array (pdfops.tj_only), which the rebuttal checks rely on.
  geom_text(aes(label=verdict), vjust=2.1, size=ANNOT, colour="grey35") +
  annotate("text", x=0.5, y=2.62, label="chance", size=ANNOT, colour="grey45", hjust=1.08, vjust=0) +
  # Round 7b: at y = 1.42 this note printed over the edge-level CI label; the top band is empty.
  # Round 7c: P in the manuscript's form (4 x 10^-3), not "0.004".
  # Annotation rule (2026-09-25): at 7 pt the first line (~125 pt) crossed the dashed chance line when right-aligned
  # at 1.02; it is right-aligned at the panel's edge instead (1.02 + 5% of the 0.64 range = 1.052).
  rt_annot(x=1.052, y=2.72, hjust=1, size=ANNOT, colour="grey35",
           label=paste0(sprintf("%d/%d EUR-significant edges concordant", gm("k_concordant"), gm("n_tested")),
                        "<br>", rt_p(gm("perm_p"), "sign-flip P = ", sig=1))) +
  scale_colour_manual(values=c("excludes chance"="#2E7D32","includes chance"=POS_COL), guide="none") +
  scale_x_continuous(breaks=seq(0.4,1.0,0.2)) +
  coord_cartesian(xlim=c(0.38,1.02), ylim=c(0.5,2.85), clip="off") +
  labs(x="Edge sign concordance (95% CI)", y=NULL) +   # NB: keep SHORT — this is a half-width panel and a
                                                        # longer label is clipped at the right edge.
  theme_ckm() + theme(axis.text.y=element_text(face=2))

# ---------------------------------------------------------------- assemble
# tag order = a staging, b nulls, c scatter, d cascade(+zero-overlap), e kidney damage, f portability
# Layout pass (2026-09-24): a and c free their left axis SPACE, so the shared left column is set by e's
# cohort labels alone and a/c's y-titles sit beside their ticks (they were 39-42 pt away). free() is on
# the FIRST plot of each nested row: on the last plot it crashes patchwork 1.3.2; "label" frees no width.
fig4 <- (free(p_stage, type="space", side="l") | p_null) /
        (free(p_scatter, type="space", side="l") | p_casc) / (p_renal | p_port) +
  # Layout pass (2026-09-24): the a, c and d keys each opened a ~55 pt band inside the figure (under a/b
  # and under c/d); collected, they share one band at the foot and the panels get that height back.
  plot_layout(heights=c(1, 1, 1), guides="collect") +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold"))) &
  theme(legend.position="bottom", legend.box="horizontal", legend.title.position="left",
        # Final check (2026-09-25): key titles 10 -> 8 pt, the legend-text size; at 10 pt bold they read as tags.
        legend.title=element_text(face="bold", size=8, vjust=0.5, margin=margin(r=4)),
        # Typography pass (2026-09-25): tick labels (x and y, numeric and categorical, f's bold rows too)
        # are 8 pt in every panel; they were the theme's 10 pt. Axis titles, strips and keys stay 10 pt.
        axis.text=element_text(size=8))
save_fig(fig4, "Figure4", 170, 214)
