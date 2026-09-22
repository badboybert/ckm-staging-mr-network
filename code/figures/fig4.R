# --- portable roots -----------------------------------------------------------------------------
# Injected by scripts/build_repo.py; see the note in the Python header. Set CKM_P4_BASE to override.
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
# Figure 4 — Suggestive, not definitive, portability to East Asians; staging clears chance only in EUR.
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
st$sig <- ifelse(st$perm_p < 0.05, "beyond chance", "not significant")
p_stage <- ggplot(st, aes(cohort, concordance, fill=sig)) +
  geom_col(width=0.62) +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey60", linewidth=0.3) +
  # Round 7c: no masking box -- in the gap between two bars it notched both. The label sits above the
  # dashed line in its own space to the right of the TPMI bar.
  annotate("text", x=3.83, y=0.515, hjust=1, vjust=0, label="chance", size=FS/.pt-1.2, colour="grey55") +
  scale_x_discrete(expand=ggplot2::expansion(add=c(0.6, 0.85))) +
  rt_text(aes(label=paste0(sprintf("%.3f", concordance), "<br>", rt_p(perm_p))),
          vjust=-0.2, size=FS/.pt-1.3) +
  scale_fill_manual(values=c("beyond chance"="#2E7D32","not significant"=NULL_COL), name=NULL) +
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
  rt_text(data=ob, aes(x=ifelse(concordance>0.6, concordance-0.02, concordance+0.02), y=Inf,
                       label=lab, colour=cohort),
          hjust=ifelse(ob$concordance>0.6,1,0), vjust=1.2, size=FS/.pt-1.6, show.legend=FALSE) +
  facet_wrap(~cohort, ncol=1, strip.position="right") +
  scale_colour_manual(values=COH3, guide="none") +
  labs(x="Cross-stage concordance", y="Null density") +
  scale_y_continuous(breaks=c(0, 2, 4)) +   # round 7d: five ticks per strip overprinted
  coord_cartesian(xlim=c(0.1, 1.04)) + theme_ckm() +
  theme(strip.text.y=element_text(angle=0))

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
sc$both <- ifelse(as.character(sc$both_sig) %in% c("TRUE","True","true"), "both significant", "EUR-anchored only")
labpts <- sc[sc$edge %in% c("LDL->CAD","TC->CAD","BMI->HF","BMI->Stroke","T2D->CAD","BMI->T2D","TG->CAD"), ]
p_scatter <- ggplot(sc, aes(EUR_b, EAS_b)) +
  geom_hline(yintercept=0, linewidth=0.25, colour="grey80") + geom_vline(xintercept=0, linewidth=0.25, colour="grey80") +
  geom_abline(slope=1, intercept=0, linetype="dashed", colour="grey75", linewidth=0.3) +
  # The global EUR->EAS scale offset fitted in Supplementary Figure S6e. Drawing it here stops the
  # identity line reading as the expectation: it is not, and the paper says so.
  geom_abline(slope=GLOBAL_SLOPE, intercept=0, linetype="solid", colour=POS_COL, linewidth=0.45) +
  geom_point(aes(colour=both), size=1.9) +
  ggrepel::geom_text_repel(data=labpts, aes(label=disp_edge(edge)), size=FS/.pt-1.5, colour="grey25",
     segment.size=0.2, min.segment.length=0, max.overlaps=20, box.padding=0.2, seed=42) +   # reproducible
  scale_colour_manual(values=c("both significant"=unname(COHORT_COL["BBJ"]), "EUR-anchored only"="grey62"), name=NULL) +
  labs(x="EUR MR estimate", y="EAS (BBJ) MR estimate") +
  # Round 7b: at (-0.45, 0.9) this printed over the fitted-offset formula. It now rides the identity
  # line in the empty upper right, where no comparable-scale point falls.
  annotate("text", x=0.72, y=0.88, label="y = x", colour="grey55", size=FS/.pt-1, angle=44) +
  # Round 4 (T2-7): the solid line was visible but not self-identifying. The label is BUILT from
  # GLOBAL_SLOPE, never typed, so it cannot drift from the line it names or from Supplementary
  # Figure S6e, which reports the same fit. Gate F13 asserts the number reaches Figure4.pdf.
  # It is placed in the EMPTY upper-left quadrant, NOT riding the line: an angled label on the line
  # ran straight through the TG->CAD / BMI->HF labels and the central point cloud (checked in the PNG).
  # plotmath, not "beta_EAS", so the panel prints a real subscript rather than a variable name.
  # Round-7 C029: at 170 mm the two-line note reached the TC->CAD point label. It moves to the
  # empty lower-right quadrant, where no comparable-scale edge falls.
  annotate("text", x=-0.53, y=1.02, hjust=0, colour=POS_COL, size=FS/.pt-1.5,
           label="solid line: fitted global offset") +
  annotate("text", x=-0.53, y=0.92, hjust=0, colour=POS_COL, size=FS/.pt-1.5, parse=TRUE,
           label=sprintf("beta[EAS] == %.3f %%*%% beta[EUR]", GLOBAL_SLOPE)) +
  annotate("text", x=1.03, y=-0.5, label="comparable-scale edges only\n(SBP, HbA1c, eGFR excluded)",
           hjust=1, size=FS/.pt-1.7, colour="grey45", lineheight=0.9) +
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
  geom_point(size=2.1, stroke=0.6, position=position_dodge(width=0.68)) +
  scale_colour_manual(values=.CCOL, name=NULL) +
  scale_shape_manual(values=COHORT_SHP[c("EUR","BBJ","TPMI","BBJ→TPMI")], name=NULL) +
  scale_fill_manual(values=c(.CCOL, "n.s."="white"), guide="none") +
  labs(x="MR estimate (per SD)", y=NULL) +
  # The keys would otherwise draw as OPEN shapes (fill is not in the guide), which reads as "n.s."
  # under this figure's own filled/open convention; the keys are forced to the cohort fill.
  guides(colour=guide_legend(nrow=2, override.aes=list(fill=unname(.CCOL))),
         shape=guide_legend(nrow=2, override.aes=list(fill=unname(.CCOL)))) +
  coord_cartesian(xlim=c(-0.15,1.65)) + theme_ckm(legend="bottom")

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
  rt_text(aes(x=1.42, label=plab), hjust=1, size=FS/.pt-1.5, colour="grey25") +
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
  geom_text(aes(label=sprintf("[%.2f, %.2f]", lo, hi)), vjust=-1.25, size=FS/.pt-1.3, colour="black") +
  geom_text(aes(label=verdict), vjust=2.1, size=FS/.pt-1.6, colour="grey35") +
  annotate("text", x=0.5, y=2.62, label="chance", size=FS/.pt-1.5, colour="grey45", hjust=1.08, vjust=0) +
  # Round 7b: at y = 1.42 this note printed over the edge-level CI label; the top band is empty.
  # Round 7c: P in the manuscript's form (4 x 10^-3), not "0.004".
  rt_annot(x=1.02, y=2.72, hjust=1, size=FS/.pt-1.6, colour="grey35",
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
fig4 <- (p_stage | p_null) / (p_scatter | p_casc) / (p_renal | p_port) +
  plot_layout(heights=c(1, 1, 1)) +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold")))
save_fig(fig4, "Figure4", 170, 214)
