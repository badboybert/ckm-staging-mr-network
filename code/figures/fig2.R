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
# Figure 2 — Adiposity reaches heart failure directly; T2D reaches it predominantly via CAD.
# a mechanism schematic · b MVMR direct-effect forest · c formal mediation (proportion mediated, E7)
# d robustness across estimators · e conditional-F instrument strength · f HF-subtype specificity (H1)
#
# 2026-07-22 REVISION (132-edge rewrite):
#   - panel c: the old total->direct slopegraph held HARDCODED literals and has been REPLACED by the
#     formal network-MR mediation result, read from data/fig2_mediation.csv (derived + self-asserted
#     by prep_newpanels.py from results/formal_mediation.txt). No hand-typed effect sizes remain.
#   - panel a: the annotation "T2D->HF direct = 0 (fully mediated)" was FALSE under E7 and is now
#     "predominantly via CAD" (proportion mediated ~68-79%, wide CI; direct undetectable, not zero).
#   - panel f: NEW HF-subtype panel (Henry 2024 HERMES non-ischemic), the specificity control.
source(file.path(P4_BASE, "figures", "fig_setup.R"))
# Typography pass (2026-09-25): tick labels (x and y, bold category labels included) are 8 pt in every
# panel; the theme's 10 pt stays for axis titles, strips and legends. Added per panel (b-f), not with
# patchwork's "&", because "&" would also turn panel a's theme_void axis.text from blank into text.
TICK8 <- theme(axis.text = element_text(size = 8))
D   <- file.path(FIG, "data")
mv  <- rd("mvmr_cascade.csv"); rb <- rd("mvmr_robust.csv")
med <- read.csv(file.path(D, "fig2_mediation.csv"), stringsAsFactors = FALSE)
hs  <- rd("network_hfsubtypes_allcause.csv")   # Enzan 2025 all-aetiology HFpEF/HFrEF (round-2 #5)
mcov <- read.csv(file.path(FIG, "..", "results", "mediation_covariance_sensitivity.csv"), stringsAsFactors = FALSE)

OUTMAP <- c(CAD_full="CAD", HF_via_CAD="HF", Stroke_full="Stroke")
m <- mv[mv$model %in% names(OUTMAP), ]
m$outcome_f <- factor(OUTMAP[m$model], levels=c("CAD","HF","Stroke"))
m$lo <- m$direct_b - 1.96*m$direct_se; m$hi <- m$direct_b + 1.96*m$direct_se
# 2026-09-28: the key for a direct effect with P >= 0.05 reads "not detected" (was "attenuated to null"): a
# conditional estimate that is not significant is not shown to be zero. The key order is unchanged.
m$surv <- ifelse(m$direct_p < 0.05, "survives", "not detected")
m <- m[order(m$outcome_f, m$direct_b), ]
m$row <- factor(paste(m$outcome_f, m$exposure), levels=paste(m$outcome_f, m$exposure))

# ---------------------------------------------------------------- 2a. mechanism schematic
nd <- data.frame(node=c("Adiposity\n(BMI)","T2D","LDL / SBP","CAD","HF"),
                 # Typography pass (2026-09-25): +/-1.1 -> +/-1.25. The larger discs (see below) left T2D and
                 # LDL / SBP 0.9 pt apart, reading as one shape; this gives them a clear gap.
                 # Final check (2026-09-25): +/-1.25 -> +/-1.4, so the red Adiposity->CAD edge can run straight
                 # between the two discs instead of behind T2D (where it read as a path THROUGH T2D).
                 x=c(0,1,1,2,3), y=c(0,1.4,-1.4,0,0),
                 col=c(STAGE_COL["1"],STAGE_COL["2"],STAGE_COL["2"],STAGE_COL["4"],STAGE_COL["4"]))
seg <- data.frame(
  x =c(0,   0,   0,   1,   1,   2,   0,   0),
  y =c(0,   0,   0,   1.4, -1.4, 0,   0,   0),
  xe=c(1,   1,   2,   2,   2,   3,   2,   3),
  ye=c(1.4, -1.4, 0,   0,   0,   0,   0,   0),
  kind=c("cascade","cascade","cascade","cascade","cascade","cascade","direct","direct"))
# Round 7c: every edge ended at a node CENTRE, under a disc drawn on top, so the schematic showed no
# arrowheads. Each end is pulled back so its arrowhead stays visible, as Figure 1a does.
# Annotation rule (2026-09-25): the discs are now rounded boxes around 7-pt bold names (the Figure 1a style), so
# the disc-rim ellipse (.rx/.ry) is replaced by the target BOX: each edge ends where its chord leaves the box,
# plus a 1.5-pt gap. Half-widths are half the widest 7-pt bold line (systemfonts, the metrics cairo uses) plus
# the 1.5-pt padding; .hh is the measured half-height of a one-line box; .px/.py are this layout's points per
# data unit (measured on the render, with free(pa) in the compose). Re-measure them if the canvas changes.
.pad <- 1.5
nd$hw <- vapply(nd$node, function(s) max(systemfonts::string_width(strsplit(s, "\n")[[1]], family=FONT,
                bold=TRUE, size=7, res=720))/10, numeric(1))/2 + .pad
.to <- match(paste(seg$xe, seg$ye), paste(nd$x, nd$y)); stopifnot(!anyNA(.to))
.px <- 105; .py <- 15; .hh <- 5.5; .gap <- 1.5
.dx <- (seg$xe - seg$x)*.px; .dy <- (seg$ye - seg$y)*.py
.s  <- pmin((nd$hw[.to] + .gap)/pmax(abs(.dx), 1e-9), (.hh + .gap)/pmax(abs(.dy), 1e-9))
seg$xe <- seg$xe - .s*(seg$xe - seg$x); seg$ye <- seg$ye - .s*(seg$ye - seg$y)
pm_t2d <- med$pm_product[med$exposure=="T2D"]; pm_t2d_d <- med$pm_diff[med$exposure=="T2D"]
pm_bmi <- 100 - med$pm_product[med$exposure=="BMI"]
pa <- ggplot() +
  # Annotation rule (2026-09-25): the dashed T2D..HF line ran (1.1, 1.15) -> (2.9, 0.12), ends that sat under the
  # old discs; against the smaller boxes it skimmed the top of the CAD box (~0.8 pt). It now runs on the T2D->HF
  # centre line from box edge to box edge (clearing CAD's box by ~4 pt), and is drawn first so the arrowheads at
  # HF sit on top of its end.
  annotate("segment", x=1.09, y=1.34, xend=2.93, yend=0.05, linewidth=0.5, colour="grey72", linetype="21") +
  geom_curve(data=seg[seg$kind=="cascade",], aes(x=x,y=y,xend=xe,yend=ye), curvature=0.12,
             linewidth=0.4, colour="grey55", arrow=arrow(length=unit(4,"pt"),type="closed")) +
  # Layout pass (2026-09-24): curvature is relative to the chord, which freeing the panel lengthened (84 -> 105 pt
  # per x-unit), so the Adiposity->CAD arc rose onto the T2D disc. Scaled by 84/105 it passes behind the disc
  # again; the Adiposity->HF arc keeps -0.34, which its label (below) is seated on.
  # Final check (2026-09-25): the arc passed behind the T2D disc (93% of its width once the discs grew), so it
  # read as Adiposity -> T2D -> CAD. It is now straight, through the gap between T2D and LDL / SBP.
  geom_segment(data=seg[seg$kind=="direct" & seg$xe < 2.5,], aes(x=x,y=y,xend=xe,yend=ye),
               linewidth=1.1, colour=POS_COL, arrow=arrow(length=unit(5,"pt"),type="closed")) +
  # Final check (2026-09-25): -0.34 -> -0.37 (label y 3.12 -> 3.40), clearing the raised T2D disc.
  geom_curve(data=seg[seg$kind=="direct" & seg$xe >= 2.5,], aes(x=x,y=y,xend=xe,yend=ye), curvature=-0.37,
             linewidth=1.1, colour=POS_COL, arrow=arrow(length=unit(5,"pt"),type="closed")) +
  # Annotation rule (2026-09-25): the size-15 discs with 6-pt names became stage-coloured rounded boxes around
  # 7-pt bold names, in the Figure 1a style (thin white border, 2-pt corners, 1.5-pt padding).
  geom_label(data=nd, aes(x, y, label=node), fill=nd$col, size=ANNOT, fontface=2, lineheight=0.85, colour="black",
             border.colour="white", linewidth=0.2, label.r=unit(2, "pt"), label.padding=unit(.pad, "pt")) +
  # NB: this label must be drawn AFTER the nodes (they are opaque and would paint over it) and placed
  # in the empty band BELOW the CAD-HF axis — x~1.3 is clipped by T2D, x~1.6 is clipped by CAD.
  # Typography pass (2026-09-25): y -1.36 -> -1.50, down by the CAD disc's 2.1-pt larger radius, so the
  # label keeps its former relation to the disc above it.
  # Typography pass (2026-09-25): -1.50 -> -1.82; the box overlapped the bottom of the CAD disc by ~3 pt (an
  # older overlap); the lower LDL / SBP disc made room below.
  annotate("label", x=2.05, y=-1.82,
           # Final check (2026-09-25): "effect" -> "association", the wording of the Figure 2 title and legend.
           # Annotation rule (2026-09-25): "(compatible with CAD mediation)" dropped (the legend carries it); 6.5 -> 7 pt.
           # 2026-09-28: "no CAD-independent T2D→HF association" -> "CAD-independent T2D→HF: not detected", the wording
           # of the panel b key and the legend (a non-significant conditional estimate is not shown to be zero). The new
           # label is narrower than the old one, so the box stays clear of the LDL / SBP -> CAD arc; same size and position.
           label="CAD-independent T2D→HF: not detected",
           colour="grey35", size=ANNOT, fill="white") +
  # 2026-07-26: "~80% DIRECT" -> "~80% not via CAD". MVMR estimates a component conditional on the
  # included exposures; it does not exclude unmeasured mediators, so an unqualified "DIRECT" on the
  # panel over-reads what the model identifies. The prose already says "not mediated through CAD".
  # Round 7b: ggplot2 4 ignores label.size, so this label had grown a red border; rich text keeps
  # the white fill (it masks the arc behind it) without one.
  # Layout pass (2026-09-24): y 2.56 -> 3.12. Freeing panel a lengthened the chord, and geom_curve's
  # curvature is relative to it, so the arc rose ~9 pt and ran ABOVE this mask; re-seated on the arc.
  # Annotation rule (2026-09-25): y 3.40 -> 3.50. The HF box is narrower than the disc, so the arc's chord grew
  # and its apex rose 1.5 pt, poking 0.4 pt above this mask; re-seated by the same 1.5 pt.
  # 2026-09-28: "(common driver)" removed and "estimated" added. The MVMR estimate shows a large component not
  # carried by CAD; it does not establish a single common biological driver. Same style, size and position.
  annotate("richtext", x=1.55, y=3.50,
           label=sprintf("<b>adiposity → HF: estimated ~%d%% not via CAD</b>", pm_bmi),
           colour=POS_COL, size=ANNOT, fill="white", label.colour=NA, label.padding=unit(1, "pt")) +   # a thin mask; 7.15 -> 7 pt (annotation rule, 2026-09-25)
  coord_cartesian(xlim=c(-0.4,3.5), ylim=c(-1.85,2.65), clip="off") +   # Typography pass (2026-09-25): -1.7 -> -1.85 for the lowered LDL / SBP disc
  # Round 7b: the LDL / SBP disc overflowed the panel and the next row painted over its lower edge.
  # Layout pass (2026-09-24): theme_void's tag is plain 13.2 pt; the other tags are bold FS_TAG.
  theme_void(base_family=FONT) + theme(plot.margin=margin(4,6,16,6), plot.tag=element_text(size=FS_TAG, face="bold"))

# ---------------------------------------------------------------- 2b. direct-effect forest
pb <- ggplot(m, aes(direct_b, row, colour=surv)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.1) +
  # Round 7b: above the points these labels were cut at the top of every facet ("0.32", "0.42",
  # "0.16") even with the extra expansion below, and ran into the next row's interval. Each estimate
  # now sits just right of its own interval; the F column moves out to make room.
  # Annotation rule (2026-09-25): values 7.15 -> 7 pt and F labels 6.5 -> 7 pt (ANNOT).
  geom_text(aes(x=hi, label=sprintf("%.2f", direct_b)), hjust=-0.25, size=ANNOT, colour="black") +
  # 2026-09-28: F printed to one decimal (was %.0f), so the smallest conditional F reads 12.2, not "12", beside a
  # legend that says every conditional F exceeds 12. Panel e uses the same format.
  geom_text(aes(x=Inf, label=sprintf("F=%.1f", cond_F)), hjust=1.05, size=ANNOT, colour="grey45") +
  # Upper expansion must clear the value label drawn above the topmost point of EACH facet. At the
  # default 0.6 the top label in the HF facet ("0.42") and in the Stroke facet ("0.16") were sliced
  # by the facet boundary, in both the PNG and the PDF.
  scale_y_discrete(labels=setNames(m$exposure, m$row),
                   expand=ggplot2::expansion(add=c(0.6, 1.0))) +
  scale_colour_manual(values=c("survives"=POS_COL, "not detected"=NULL_COL), name=NULL) +
  facet_grid(outcome_f ~ ., scales="free_y", space="free_y", switch="y") +
  # Round 8 (integrity review §5): this panel stacks exposures whose units differ (per SD for the
  # continuous traits, per unit log-odds liability for T2D), so magnitudes are not comparable down a
  # column. The caveat is carried by the LEGEND, not a second axis-title line: patchwork aligns the
  # row to its tallest axis stack, and the extra line opened ~10 pt of dead space under panel c's
  # tick labels (measured, axis_gap_audit).
  labs(x="MVMR direct effect (conditional)", y=NULL) +
  scale_x_continuous(breaks=c(0, 0.2, 0.4, 0.6)) +
  coord_cartesian(xlim=c(-0.05, 0.78)) +
  theme_ckm(legend="bottom") +
  theme(strip.placement="outside", strip.text.y.left=element_text(angle=0, face=2),
        # Layout pass (2026-09-24): 10-pt exposure labels sat on an ~8-pt pitch and touched; 8 pt as in e.
        axis.text.y=element_text(size=8),
        panel.spacing=unit(4,"pt")) +
  TICK8   # Typography pass (2026-09-25): x ticks 10 -> 8 pt

# ---------------------------------------------------------------- 2c. formal mediation via CAD (E7)
# Proportion of the exposure->HF effect carried by CAD, with Monte-Carlo 95% CI.
# The honest contrast: BMI tightly ~20% mediated (=> ~80% DIRECT); T2D ~68-79% mediated but with a
# CI spanning 100% (the total effect is small) => "predominantly", never "only".
# BMI is tightly ~20% mediated (=> ~80% DIRECT) and covariance-robust; T2D's mediated proportion is
# imprecise AND covariance-DEPENDENT (round-2 #1): the exposure->CAD (a) and total exposure->HF share
# the T2D instruments, so corr(a,total) shrinks the product interval. Two intervals are drawn for T2D
# from results/mediation_covariance_sensitivity.csv - path independence and strong shared-instrument
# correlation - both spanning full mediation. No single fraction is reported. All values READ.
.bmi  <- med[med$exposure=="BMI", ]
.indep <- mcov[mcov$exposure=="T2D" & mcov$rho_ab==0 & mcov$rho_total_direct==0 & mcov$rho_a_total==0, ]
.strg  <- mcov[mcov$exposure=="T2D" & mcov$rho_a_total==0.9, ]
mc <- data.frame(
  # Layout pass (2026-09-24): on one line "T2D (independence)" was the widest label in the right column, and the
  # design grid aligns e's axis to it - tag e then sat ~29 pt left of e's content. Two lines give that back.
  exp_f = factor(c("BMI","T2D\n(independence)","T2D\n(strong corr.)"),
                 levels=c("T2D\n(strong corr.)","T2D\n(independence)","BMI")),
  # Round-7 C032: the legend and the Results both say no single T2D point estimate is reportable,
  # but the panel drew one (the product-method point, twice). The two T2D rows are interval-only.
  pt    = c(.bmi$pm_product[1], NA, NA),
  lo    = c(.bmi$pm_lo[1], .indep$pm_product_lo[1], min(.strg$pm_product_lo)),
  hi    = c(.bmi$pm_hi[1], .indep$pm_product_hi[1], max(.strg$pm_product_hi)),
  grp   = c("BMI","T2D","T2D"))
mc$lab <- sprintf("%.0f–%.0f%%", mc$lo, mc$hi)
# The two T2D rows carry no point estimate (C032), so the interval label is anchored at the middle of
# the interval instead of at the (missing) point; otherwise the label disappears with the point.
mc$labx <- ifelse(is.na(mc$pt), (mc$lo + mc$hi)/2, mc$pt)
pc <- ggplot(mc, aes(pt, exp_f)) +
  annotate("rect", xmin=100, xmax=Inf, ymin=-Inf, ymax=Inf, fill="grey94") +
  geom_vline(xintercept=100, linetype="dashed", linewidth=0.4, colour="grey55") +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi, colour=grp), width=0, linewidth=0.6, orientation="y") +
  geom_point(aes(colour=grp), size=2.6) +
  # Layout pass (2026-09-24): the dashed 100% line ran through "38–142%" and through this note. The T2D
  # interval labels now start at the interval's left end (clear of the line); the note, which labels the
  # line itself, sits on a borderless white box.
  geom_text(aes(x=ifelse(is.na(pt), lo + 2, labx), label=lab, hjust=ifelse(is.na(pt), 0, 0.5)),
            vjust=-1.1, size=ANNOT, colour="black") +   # annotation rule (2026-09-25): this and the two notes below 6.5 -> 7 pt
  annotate("label", x=100, y=3.5, label=">100%: unstable estimate", size=ANNOT, colour="grey45",
           vjust=0, hjust=0.5, fill="white", border.colour=NA, label.padding=grid::unit(0.5, "pt"),
           label.r=grid::unit(0, "pt")) +
  # moved below the BMI row: at y=3 it sat ON the BMI point and the marker overprinted the text.
  annotate("text", x=8, y=2.66, label=sprintf("~%.0f%% not via CAD", 100 - .bmi$pm_product[1]),
           size=ANNOT, colour="grey35", hjust=0) +
  scale_colour_manual(values=c(BMI=POS_COL, T2D=NEG_COL), guide="none") +
  scale_x_continuous(breaks=c(0,25,50,75,100,150)) +
  coord_cartesian(xlim=c(0,155), ylim=c(0.55,3.7), clip="off") +
  # 2026-07-26 (round-4 Tier 1): this axis title was CLIPPED after "(95%" at the panel edge, so
  # the panel read as unfinished. Shortened rather than widened, because the composite width is
  # fixed by the journal column. A text-layer check could not see it: the string was complete in
  # the PDF, it was the DEVICE that cut it.
  # Still clipped after one shortening: the axis title is centred under a narrow panel in the
  # composite, so LENGTH is the only lever. "(95% CI)" is dropped here because the legend already
  # states that the bars are Monte-Carlo 95% CIs - the information is not lost, only relocated.
  labs(x="% of HF effect mediated by CAD", y=NULL) +
  theme_ckm() + theme(axis.text.y=element_text(face=2, size=8)) +
  TICK8   # Typography pass (2026-09-25): x ticks 10 -> 8 pt

# ---------------------------------------------------------------- 2d. robustness across estimators
rbk <- rb[(rb$model=="CAD_full" & rb$exposure=="BMI") | (rb$model=="HF_via_CAD" & rb$exposure %in% c("BMI","T2D")) |
          (rb$model=="Stroke_full" & rb$exposure=="LDL"), ]
rbk$edge <- paste0(rbk$exposure, "→", OUTMAP[rbk$model])
rl <- reshape(rbk[,c("edge","ivw_b","egger_b","qhet_b")], direction="long",
              varying=c("ivw_b","egger_b","qhet_b"), v.names="b", times=c("IVW","Egger","Q-minimisation"), timevar="est")
rl$edge <- factor(rl$edge, levels=rev(unique(rbk$edge)))
pd <- ggplot(rl, aes(b, edge, shape=est, colour=est)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_point(size=2, position=position_dodge(width=0.5)) +
  scale_shape_manual(values=c(IVW=16, Egger=17, "Q-minimisation"=15), name=NULL) +
  scale_colour_manual(values=c(IVW="#333333", Egger="#0072B2", "Q-minimisation"="#009E73"), name=NULL) +
  labs(x="Direct effect", y=NULL) +
  coord_cartesian(xlim=c(-0.05,0.5)) + theme_ckm(legend="bottom") +
  # Layout pass (2026-09-24): d's 10-pt 'LDL→Stroke' set the whole left column (and the band after tag
  # f); 8 pt matches panel e's edge labels and narrows the column.
  theme(axis.text.y=element_text(size=8)) +
  TICK8   # Typography pass (2026-09-25): x ticks 10 -> 8 pt

# ---------------------------------------------------------------- 2e. conditional F
m$edge <- paste0(m$exposure, "→", m$outcome_f)
pe <- ggplot(m, aes(reorder(edge, cond_F), cond_F)) +
  geom_col(fill="#8DA0CB", width=0.7) +
  geom_hline(yintercept=10, linetype="dashed", colour=POS_COL, linewidth=0.4) +
  # Annotation rule (2026-09-25): 'F = 10' 7.15 -> 7 pt and the bar values 6.5 -> 7 pt (ANNOT).
  annotate("text", x=10.85, y=10.5, label="F = 10", colour=POS_COL, size=ANNOT, hjust=-0.05, vjust=0.5) +
  scale_x_discrete(expand=ggplot2::expansion(add=c(0.6, 1.1))) +   # round 7c: room above the top bar
  # 2026-09-28: one decimal (was %.0f), as in panel b's F labels; the CAD->HF bar reads 12.2, not "12".
  geom_text(aes(label=sprintf("%.1f", cond_F)), hjust=-0.2, size=ANNOT) +
  # Layout pass (2026-09-24): the 'F = 10' cap line sits on the panel's top edge; ragg clipped it in the PNG.
  coord_flip(ylim=c(0,62), clip="off") +
  labs(x=NULL, y="Conditional F-statistic") +
  theme_ckm() + theme(axis.text.y=element_text(size=8)) +
  TICK8   # Typography pass (2026-09-25): F-statistic ticks (axis.text.x under coord_flip) 10 -> 8 pt

# ---------------------------------------------------------------- 2f. HF-subtype reach (all-aetiology)
# Enzan 2025 all-aetiology HFpEF/HFrEF (replaces the circular non-ischemic panel; round-2 #5). CAD
# reaches BOTH subtypes (ischemia not excluded); adiposity reaches both with no between-subtype
# difference DETECTED (P = 0.74 — absence of evidence, not equivalence); T2D reaches HFrEF but not
# HFpEF. Cross-ancestry outcome -> read on direction, not magnitude (legend). Filled = P<0.05.
# 2026-07-26: the on-panel label used to read "T2D reaches HFrEF, not HFpEF", i.e. it asserted a
# SUBTYPE DIFFERENCE. The formal between-subtype test (script 72) supports that contrast only
# NOMINALLY (P = 7.5e-3, below 0.05 but not Bonferroni over 8 exposures); the Results say so and the
# panel did not. The label now states the same thing the prose does. Both P-values are READ from the
# heterogeneity results file so the panel cannot drift from the test.
# Annotation rule (2026-09-25): that label is now in legend f only. The file is still READ here, because the build
# ships each figure's source data from what its script reads, and legend f quotes three P values from it (BMI 0.74,
# T2D 7.5 x 10^-3, CAD 2.2 x 10^-9); dropping the read dropped the file from the Figure 2 source data.
.het <- rd("hf_subtype_heterogeneity.csv")
stopifnot(all(c("BMI", "T2D", "CAD") %in% .het$exposure))
sub <- hs[hs$exposure %in% c("BMI","T2D","CAD","SBP") & hs$outcome %in% c("HFpEF","HFrEF"), ]
sub$lo <- sub$ivw_b - 1.96*sub$ivw_se; sub$hi <- sub$ivw_b + 1.96*sub$ivw_se
sub$sig <- ifelse(sub$ivw_p < 0.05, "P < 0.05", "n.s.")
sub$outcome_f <- factor(sub$outcome, levels=c("HFpEF","HFrEF"),
                        labels=c("HFpEF (all-aetiology)","HFrEF (all-aetiology)"))
sub$exp_f <- factor(sub$exposure, levels=c("SBP","T2D","CAD","BMI"))
# Redundant encoding (2026-09-28): subtype is carried by SHAPE as well as colour (HFpEF circle, HFrEF triangle),
# so the panel reads in grayscale; significance moves to the fill (subtype colour = P < 0.05, white = n.s.). The
# "n.s. / P < 0.05" key is kept as a fill key (white / black); show.legend=TRUE, because ggplot2 draws no key glyph
# for a fill value ("P < 0.05" = black) that no point carries.
.HCOL <- c("HFpEF (all-aetiology)"="#B2182B", "HFrEF (all-aetiology)"="#2166AC")
sub$fillkey <- ifelse(sub$ivw_p < 0.05, as.character(sub$outcome_f), "n.s.")
# Marker size and dodge (2026-09-28): at size 2.3 / stroke 0.7 the SBP row's 95% CIs (5.8 and 6.9 pt wide at this
# axis scale, per mmHg) lay inside their own markers and the HFrEF triangle overlapped the HFpEF circle. Smaller
# markers (size 1.3, stroke 0.45) leave both SBP intervals visible beyond their markers, and the wider dodge
# (0.55 -> 0.7) separates the two subtypes in every row. ONE dodge object is used by the intervals and the points,
# so an interval cannot separate from its point.
.DODGE_F <- position_dodge(width=0.7)
pf <- ggplot(sub, aes(ivw_b, exp_f, colour=outcome_f, shape=outcome_f, fill=fillkey)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5,
                position=.DODGE_F, orientation="y") +
  geom_point(size=1.3, stroke=0.45, position=.DODGE_F, show.legend=TRUE) +
  scale_colour_manual(values=.HCOL, name=NULL) +
  scale_shape_manual(values=c("HFpEF (all-aetiology)"=21, "HFrEF (all-aetiology)"=24), name=NULL) +
  scale_fill_manual(values=c(.HCOL, "n.s."="white", "P < 0.05"="black"),
                    limits=c(names(.HCOL), "n.s.", "P < 0.05"), breaks=c("n.s.", "P < 0.05"), name=NULL) +
  guides(colour=guide_legend(order=2, override.aes=list(fill=unname(.HCOL))),
         shape=guide_legend(order=2, override.aes=list(fill=unname(.HCOL))),
         fill=guide_legend(order=1, override.aes=list(shape=21, colour="black", fill=c("white", "black")))) +
  # Annotation rule (2026-09-25): the on-panel note "T2D: HFrEF detected, HFpEF not (between-subtype difference
  # nominal only, P = ...)" is removed; legend f carries it.
  # 2026-07-26 (round-4 Tier 1): a single "log-OR per SD" label is inaccurate here — the exposures
  # mix disease liabilities with SBP in mmHg, so no one unit describes every row.
  labs(x="Effect on HF subtype (exposure units differ by row; read direction, not magnitude)", y=NULL) +
  theme_ckm(legend="bottom") + theme(axis.text.y=element_text(face=2)) +
  TICK8   # Typography pass (2026-09-25): x ticks and the bold y labels 10 -> 8 pt (bold kept)

# ---------------------------------------------------------------- assemble
# tag order = a schematic, b forest, c mediation, d robustness, e cond-F, f subtypes
# Layout pass (2026-09-24): the L-axes of c, d and f were broken at the corner. pb's switch="y" +
# strip.placement="outside" makes patchwork put b's placeholder strip slots OUTSIDE its axis while every
# other plot gets them INSIDE; alignment is by slot index, so b's strip column fell on d/f's axis column
# and b's axis row pushed c's x-axis one row down. free(type="space") lets b's strip+axis block and c's
# axis block draw without reserving width/height. Top level (design grid), not nested rows: patchwork
# 1.3.2 crashes on free() of the LAST plot in a nested row.
# free(pa, side="lr"): the axis-less schematic was aligned to the stack's left axis column and sat ~44 pt
# right of centre; freed, its panel spans the full row (the disc pull-back .rx above is re-tuned to match).
fig2 <- free(pa, side="lr") + free(pb, "space", "l") + free(pc, "space", "b") + pd + pe + pf +
  plot_layout(design="AA\nBC\nDE\nFF", heights=c(0.72, 1.08, 0.84, 0.82)) +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold")))
save_fig(fig2, "Figure2", 170, 222)
