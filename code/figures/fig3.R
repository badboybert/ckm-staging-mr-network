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
# Figure 3 — Directionality and reciprocal feedback in the CKM network.
# a CAD<->HF asymmetry (multi-method) · b CAUSE across 10 edges · c MR-PRESSO raw->corrected
# d triangulation matrix (Steiger / PRESSO / CAUSE) · e CAUSE specificity, correlated-marker negative control
source(file.path(P4_BASE, "figures", "fig_setup.R"))
ca <- rd("cause_headline.csv"); pr <- rd("mrpresso_headline.csv"); nc <- rd("cause_negcontrol_pairs.csv")

# ---------- 3a. CAD<->HF asymmetry (IVW / Egger / WM) ----------
# Every estimate, intercept P and the "diverge N-fold" factor below is DERIVED from the committed
# edge table and asserted, never typed. These six betas and two intercept P-values were previously
# hand-entered literals: correct at the time, but silently detached from the analysis.
.net  <- rd("forward_local_edges.csv")
.row  <- function(e, o) {
  r <- .net[.net$exposure == e & .net$outcome == o, ]
  stopifnot(nrow(r) == 1)
  r
}
.ch <- .row("CAD", "HF"); .hc <- .row("HF", "CAD")
asym <- data.frame(
  edge=rep(c("CAD → HF","HF → CAD"), each=3),
  method=rep(c("IVW","MR-Egger","Weighted median"), 2),
  b=c(.ch$ivw_b, .ch$egger_b, .ch$wm_b, .hc$ivw_b, .hc$egger_b, .hc$wm_b),
  note=c("","","", "","",""))
stopifnot(all(is.finite(asym$b)))
asym$edge <- factor(asym$edge, levels=c("HF → CAD","CAD → HF"))
asym$method <- factor(asym$method, levels=c("IVW","MR-Egger","Weighted median"))
.fold <- max(c(.hc$ivw_b, .hc$egger_b, .hc$wm_b)) / min(c(.hc$ivw_b, .hc$egger_b, .hc$wm_b))
# A5.2 (2026-10-27, B14b): two significant figures, so Egger P = 0.0232 prints 0.023 (it printed 0.02 at two decimals). Plain geom_text, so no <sup> markup: assert p >= 0.01.
.pfmt <- function(p) { stopifnot(p >= 0.01); rt_p(p, prefix = "", dec = NA) }
lab3a <- data.frame(edge=factor(c("CAD → HF","HF → CAD"), levels=c("HF → CAD","CAD → HF")),
                    # two SHORT lines: a single long line overruns the panel and is clipped at both ends
                    # Round 10 (final audit): at vj=0.5 the CAD->HF note sat inside its own three dodged value
                    # labels, and "0.27" ran into "Egger". CAD->HF is the TOP row, so the note is lifted above
                    # the cluster, into the free space under the panel title.
                    x=c(3.15,3.15), vj=c(-1.45,2.2),
                    txt=c(sprintf("concordant\nEgger P=%s", .pfmt(.ch$egger_intercept_p)),
                          # %.0f rounded 5.61 up to "6×" while the Results said "fivefold"; one decimal
                          # makes the panel and the prose state the same number.
                          sprintf("diverge %.1f×\nEgger P=%s", .fold, .pfmt(.hc$egger_intercept_p))))
# Round-7 C029: the four bottom legends of the side-by-side panels overlapped each other. They are
# now COLLECTED by patchwork into one strip under the whole figure, which is possible because panels
# a and f share the estimator palette and panels b and e share the causal/sharing palette after the
# round-7 colour harmonisation.
.leg <- theme(legend.text=element_text(size=FS-2), legend.key.width=grid::unit(2.8,"mm"),
              legend.box.margin=margin(-2,0,0,0))

pa <- ggplot(asym, aes(b, edge, colour=method, shape=method)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_point(size=2.4, position=position_dodge(width=0.55)) +
# 2026-10-21 (v4.8 A3.0): negatives print with a true minus (fmt_minus, fig_setup.R); the digits are unchanged.
  geom_text(aes(label=fmt_minus(sprintf("%.2f", b))), position=position_dodge(width=0.55), hjust=-0.3, vjust=0.4,
            size=ANNOT, show.legend=FALSE) +
  geom_text(data=lab3a, aes(x=x, y=edge, label=txt, vjust=vj), inherit.aes=FALSE, hjust=1,
            size=ANNOT, colour="grey30", lineheight=0.95, show.legend=FALSE) +
  scale_colour_manual(values=c(IVW="#333333","MR-Egger"="#0072B2","Weighted median"="#009E73"),
                      labels=c("IVW","MR-Egger","W. median"), name=NULL) +
  scale_shape_manual(values=c(IVW=16,"MR-Egger"=17,"Weighted median"=15),
                     labels=c("IVW","MR-Egger","W. median"), name=NULL) +
  labs(x="MR estimate (log-OR)", y=NULL, title="CAD↔HF estimates are directionally asymmetric") +
  scale_x_continuous(breaks=c(0,1,2,3)) +
  # extra room above the top row for its note, and below the bottom row for the HF->CAD note (the default
  # add is 0.6 at both ends; widening only the top compressed the rows and clipped the bottom note)
  scale_y_discrete(expand=ggplot2::expansion(add=c(0.9, 0.95))) +
  coord_cartesian(xlim=c(-0.15,3.25)) + theme_ckm(legend="bottom") + .leg

# ---------- 3b. CAUSE across 10 edges ----------
ca$edge <- paste0(ca$exposure,"→",ca$outcome)
# 2026-12-15 (review1215): three-way verdict (scripts/99_cause_verdict_threeway.py); an edge that favours neither model is grey, not "sharing"
ca$verd <- c(CAUSAL="causal model favoured", "SHARING/PLEIOTROPY"="sharing model favoured", "NEITHER FAVOURED"="neither model favoured")[ca$verdict]
stopifnot(!anyNA(ca$verd))
ca <- ca[order(ca$z_sharing_vs_causal), ]
ca$edge <- factor(ca$edge, levels=ca$edge)
pb <- ggplot(ca, aes(z_sharing_vs_causal, edge, colour=verd, shape=verd)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  annotate("rect", xmin=-Inf, xmax=-1.96, ymin=-Inf, ymax=Inf, fill=CAUSAL_COL, alpha=0.05) +
  geom_point(size=2.2) +
# 2026-07-26 (round-4 Tier 1): the bottom legends of the SIDE-BY-SIDE panels ran into each
# other ("Weighted medi[ar]causal model favoured", "sharing model favou[red]VW"). The legend
# labels are shortened and the canvas is taller; the full wording stays in the legend text.
  scale_colour_manual(values=c("causal model favoured"=CAUSAL_COL, "sharing model favoured"=SHARING_COL,
                               "neither model favoured"="grey35"),
                      breaks=intersect(c("causal model favoured","sharing model favoured","neither model favoured"), ca$verd),
                      labels=function(b) sub(" model favoured", " favoured", b), name=NULL) +
  # 2026-12-15 (review1215 V7): "neither" is a dark-grey DIAMOND: grey circles mean "robust" (panel c) and open circles "n.s." elsewhere.
  scale_shape_manual(values=c("causal model favoured"=16, "sharing model favoured"=16, "neither model favoured"=18),
                     breaks=intersect(c("causal model favoured","sharing model favoured","neither model favoured"), ca$verd),
                     labels=function(b) sub(" model favoured", " favoured", b), name=NULL) +
  labs(x="CAUSE Δ-ELPD z", y=NULL,
       title="CAUSE model preference, on a continuous scale") +
  scale_x_continuous(breaks=c(-8,-4,0)) +
  # Round 10 (final audit): on one line the label ran under the HbA1c->T2D point (row 9, z = -0.77); on two
  # lines it ends well inside the causal band.
  annotate("text", x=-9.6, y=9.4, label="causal model\nfavoured", colour=CAUSAL_COL, size=ANNOT, hjust=0,
           lineheight=0.9) +
  theme_ckm(legend="bottom") + .leg

# ---------- 3c. MR-PRESSO raw -> corrected ----------
pr$edge <- paste0(pr$exposure,"→",pr$outcome)
pr$distort <- ifelse(pr$distortion_p=="<0.001" | suppressWarnings(as.numeric(pr$distortion_p))<0.05, "distorted","robust")
pr$distort[is.na(pr$distort)] <- "robust"
pc_ <- reshape(pr[,c("edge","raw_b","corrected_b","distort","n_outliers")], direction="long",
               varying=c("raw_b","corrected_b"), v.names="b", times=c("raw","corrected"), timevar="stage")
pc_$stage <- factor(pc_$stage, levels=c("raw","corrected"))
# Final check (2026-09-25): ggrepel set "T2D→CAD" beside the CAD→T2D end point and gave CAD→T2D a leader that
# stopped short of any line, so the two reciprocal edges could be read the wrong way round. Labels are now placed
# deterministically: each sits level with its own end point unless that would crowd the label below it, in which
# case it moves up just enough and a leader runs to its point.
.cl <- pc_[pc_$stage=="corrected", c("edge","b","distort")]
.cl <- .cl[order(.cl$b), ]
.cl$ly <- .cl$b
for (.i in seq_len(nrow(.cl))[-1]) .cl$ly[.i] <- max(.cl$b[.i], .cl$ly[.i - 1] + 0.075)
.cl$lead <- (.cl$ly - .cl$b) > 0.02
stopifnot(sum(.cl$lead) >= 1)   # the crowded pair still exists; if the data move, look at the panel again
pc <- ggplot(pc_, aes(stage, b, group=edge, colour=distort)) +
  geom_line(linewidth=0.6) + geom_point(size=1.9) +
  geom_segment(data=.cl[.cl$lead, ], aes(x=2.2, y=ly, xend=2.05, yend=b), inherit.aes=FALSE,
               linewidth=0.25, colour="grey55") +
  geom_text(data=.cl, aes(x=2.22, y=ly, label=edge, colour=distort), inherit.aes=FALSE, hjust=0,
            size=ANNOT, show.legend=FALSE) +   # else this layer draws a letter-"a" key over the point keys
  scale_colour_manual(values=c("distorted"=POS_COL, "robust"=NULL_COL), name=NULL) +
  labs(x=NULL, y="MR estimate", title="MR-PRESSO: only HF→CAD is outlier-distorted (raw → outlier-corrected)") +
  # Layout pass (2026-09-24): + .leg, so this key in the collected strip matches the others (8 pt, same key width)
  # 2026-09-28: the x-axis ticks and labels are no longer blanked. The house theme blanks the panel title, so with
  # them blanked nothing on the figure said which end was raw and which outlier-corrected. The labels are the stage
  # factor levels, "raw" and "corrected", at the theme's 8-pt tick size (set for every panel in the compose below).
  coord_cartesian(xlim=c(1,3.05)) + theme_ckm(legend="bottom") + .leg

# ---------- 3d. the two feedback limbs differ in robustness (H5, CAUSE-independent) ----------
# REPLACES the former hardcoded Steiger/PRESSO/CAUSE triangulation tile-matrix, which asserted
# CAD→T2D as cleanly "robust / causal". H5 shows the two limbs are NOT equivalent: HF→T2D is
# concordant across every estimator with a clean Egger intercept, whereas CAD→T2D loses the
# weighted MODE and carries a significant directional-pleiotropy intercept. Data derived + asserted
# by prep_newpanels.py from results/h5_reverse_pleiotropy.txt.
h5 <- read.csv(file.path(FIG, "data", "fig3_h5_estimators.csv"), stringsAsFactors=FALSE)
# The panel shows the FOUR pleiotropy-robust point estimators. Two rows are deliberately excluded:
# the Egger intercept (a pleiotropy test, annotated separately below) and the MR-Egger SLOPE, added
# to the source data on 2026-07-27 so the reader can check the one estimator the Results report as
# null (+0.39, P = 0.31 for HF→T2D). Its CI is [-0.35, +1.13] and would triple this half-width
# panel's x-range. The exclusion is now EXPLICIT and asserted: the old filter dropped only "Egger
# intercept", so a new estimator row would have fallen out of the factor as NA and vanished from the
# panel with no error.
PANEL_EST <- c("IVW", "Weighted median", "Penalised WM", "Weighted mode")
EXCLUDED  <- c("Egger intercept", "MR-Egger slope")
stopifnot(setdiff(unique(h5$estimator), c(PANEL_EST, EXCLUDED)) |> length() == 0)
sl5 <- h5[h5$estimator %in% PANEL_EST, ]
sl5$lo <- sl5$b - 1.96*sl5$se; sl5$hi <- sl5$b + 1.96*sl5$se
sl5$estimator <- factor(sl5$estimator, levels=rev(PANEL_EST))
stopifnot(!any(is.na(sl5$estimator)))
sl5$sig <- ifelse(sl5$p < 0.05, "P < 0.05", "n.s.")
ic5 <- h5[h5$estimator == "Egger intercept", ]
# A5.2 (2026-10-27, B14b): rt_p, two significant figures (0.00329 -> 3.3 x 10^-3, as the legend and Results print it; 0.924 -> 0.92). The exponent is <sup> markup
# (Arial has no U+207B), so the note is drawn with geom_richtext below, not geom_label.
ic5$lab <- paste0("Egger intercept ", rt_p(ic5$p, prefix = "P=", dec = NA, sig = 2))
stopifnot(min(sl5$lo) > -0.33)   # the x range below shows every interval whole
pd <- ggplot(sl5, aes(b, estimator, colour=edge, shape=sig)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  # Layout pass (2026-09-24): the zero line ran through "intercept"; the note sits on a borderless white box.
  # Final check (2026-09-25): the box was drawn over the weighted-mode row and halved its open (n.s.) marker; it is
  # now drawn first, so the intervals and markers sit on top of it.
  # Annotation rule (2026-09-25): at 7 pt the note's "P" rose into the weighted-mode marker above it (0.5 pt). It
  # moves down (y 0.60 -> 0.43) and the facets get more room below (expand 0.85 -> 1.05) so its descenders stay inside.
  ggtext::geom_richtext(data=ic5, aes(x=-0.31, y=0.43, label=lab), inherit.aes=FALSE, fill="white", label.colour=NA,
             label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt"),
             hjust=0, size=ANNOT, colour="grey35", show.legend=FALSE) +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.2) +
  facet_wrap(~edge, ncol=1, strip.position="right") +
  scale_colour_manual(values=c("CAD→T2D"="#E69F00","HF→T2D"="#2E7D32"), guide="none") +
  scale_shape_manual(values=c("P < 0.05"=16, "n.s."=1), name=NULL) +
  labs(x="Reverse-edge effect on T2D (95% CI)", y=NULL,
       title="Feedback limbs differ: HF→T2D robust, CAD→T2D pleiotropy-caveated") +
  # Final check (2026-09-25): xlim -0.25 cut the CAD→T2D weighted-mode interval (lower limit -0.30) with no mark,
  # and the zero line had no tick.
  scale_x_continuous(breaks=c(-0.2,0,0.2,0.4,0.6)) +
  scale_y_discrete(expand=expansion(add=c(1.05, 0.6))) +
  coord_cartesian(xlim=c(-0.33, 0.68)) +
  theme_ckm(legend="bottom") + .leg +   # Layout pass (2026-09-24): .leg, as for panel c
  # Layout pass (2026-09-24): horizontal strips (~52 pt) set the right edge of panels b, d AND f, which patchwork
  # aligns to this panel; rotated, they read along each 58-pt facet and give that width back to all six panels.
  theme(axis.text.y=element_text(size=8), strip.text.y=element_text(angle=-90, face=2))

# ---------- 3e. CAUSE specificity, correlated-marker negative control ----------
# The MVMR annotations were hand-typed and drifted from source: "−0.17" is not any model's estimate —
# the full-density 630-instrument conditional HDL→CAD effect is −0.1647, which Supplementary Figure S7d (deriving the
# same number from the same file) correctly prints as −0.16. Both are now read from the CSVs.
.fd  <- rd("mvmr_lipid_fulldensity.csv")
.ap  <- rd("mvmr_apob.csv")
.ldl_dir  <- .fd$direct_b[.fd$exposure=="LDL"][1]
.hdl_dir  <- .fd$direct_b[.fd$exposure=="HDL"][1]
.hdl_marg <- .ap$total_b[.ap$exposure=="HDL"][1]
stopifnot(is.finite(.ldl_dir), is.finite(.hdl_dir), is.finite(.hdl_marg))
# Layout pass (2026-09-24): on one line "(correlated-marker negative control)" was the widest label in the
# left column, and patchwork aligns that column's axes to it - so panels a, c and e all started far to the right
# of their tags, and were squeezed. Three lines, like the LDL label, give the width back to all three panels.
.zl <- rd("cause_headline.csv"); .zh <- rd("cause_negcontrol_pairs.csv")
.z_ldl <- .zl$z_sharing_vs_causal[.zl$exposure=="LDL" & .zl$outcome=="CAD"]
.z_hdl <- .zh$z_sharing_vs_causal[.zh$exposure=="HDL" & .zh$outcome=="CAD"]
stopifnot(length(.z_ldl) == 1, length(.z_hdl) == 1)
sp <- data.frame(edge=c("LDL→CAD\n(positive-control\nassociation)","HDL→CAD\n(correlated-marker\nnegative control)"),
                 z=c(.z_ldl, .z_hdl),
                 mvmr=c(fmt_minus(sprintf("direct %+.2f (robust)", .ldl_dir)),
                        fmt_minus(sprintf("attenuates
%.2f→%.2f", .hdl_marg, .hdl_dir))),
                 # Final check (2026-09-25): HDL was coloured "sharing favoured" (its EXPECTED verdict), but CAUSE
                 # favoured the causal model (z past -1.96), which is the point of the panel; the colour now follows
                 # the verdict, as panel b and the shared key define it.
                 kind=NA)
sp$kind <- ifelse(sp$z < -1.96, "causal model favoured", "sharing model favoured")
sp$hj <- c(0.3, 1)   # round 8: grow away from the nearer edge; A3.3: LDL note pulled left (0 -> 0.3) to clear the threshold line
# 2026-09-17: at hjust=0 the one-line HDL label needed ~305 pt against a 277 pt clip, so the PDF
# DREW "attenuates -0.31→-0.16" while the page SHOWED "attenuates -0". A content-stream grep
# passes on that; only a clip-aware read catches it. Breaking the label in two keeps the anchor
# (flipping it to hjust=1 re-creates the round-4 LEFT underrun this comment block records).
sp$edge <- factor(sp$edge, levels=rev(sp$edge))
# Round 10 (final audit): the dashed threshold line ran through "causal-model threshold", the "5" of "+0.50" and
# the "z" of "CAUSE z=-2.46", and "CAUSE z=-5.87" started on the left axis. The panel is ~84 pt wide, so the
# labels cannot all sit clear of the line; moving them (tried) clipped or stacked them. The v4.5 positions are
# therefore kept, the LDL z label is nudged off the axis (hjust 0.46), and the three labels the line crosses are
# drawn on a borderless white box, so the dashed line stops behind the text. geom_label justifies against its box, not its text, so the two boxed row labels carry their own vjust, calibrated to the v4.5 text positions.
# 2026-10-22 (v4.8 A3.3, approved fix D10): the dashed threshold line (x = -1.96, just right of the HDL point) must run
# through NO text. The white boxes only hid it behind the words; the line was still drawn across them. Labels move, data do not:
# the LDL row's "direct ..." note is centred nearer its point (hj 0.3, ends left of the line); the HDL z label is right-aligned
# at its point (chj 1, grows leftwards, away from the line); the threshold caption sits LEFT of the line (hjust 1, x -2.16).
# tools/mutate_a30.py group L reads the rendered PDF and asserts that no text box meets the line.
sp$chj <- c(0.46, 1)                      # rows: 1 = LDL, 2 = HDL
.lab_box <- function(...) geom_label(..., fill="white", border.colour=NA, label.padding=grid::unit(0.5, "pt"),
                                     label.r=grid::unit(0, "pt"), show.legend=FALSE)
pe <- ggplot(sp, aes(z, edge, colour=kind)) +
  geom_vline(xintercept=-1.96, linetype="dashed", colour="grey60", linewidth=0.3) +
  geom_text(data=sp[1, ], aes(label=fmt_minus(sprintf("CAUSE z=%.2f", z)), hjust=chj), vjust=-1.1, size=ANNOT,
            colour="black", show.legend=FALSE) +
  .lab_box(data=sp[2, ], aes(label=fmt_minus(sprintf("CAUSE z=%.2f", z)), hjust=chj), vjust=-0.2, size=ANNOT, colour="black") +
  # 2026-07-26 (round-4 Tier 1): centred on the point, the LDL label ran off the LEFT edge and
  # rendered as "irect +0.50 (robust)"; left-aligning both then pushed the HDL label off the RIGHT.
  # The anchor is therefore chosen per point - grow away from the nearer edge.
  .lab_box(data=sp[1, ], aes(label=mvmr, hjust=hj), vjust=1.15, size=ANNOT, colour="grey35") +
  geom_text(data=sp[2, ], aes(label=mvmr, hjust=hj), vjust=2, size=ANNOT, colour="grey35", show.legend=FALSE) +
  geom_point(size=2.6) +                   # after the labels, so no white box covers a point
  # panel b already carries this key in the collected legend strip; a second identical one is noise
  scale_colour_manual(values=c("causal model favoured"=CAUSAL_COL,"sharing model favoured"=SHARING_COL),
                      breaks=c("causal model favoured","sharing model favoured"),
                      labels=c("causal favoured","sharing favoured"), name=NULL, guide="none") +
  annotate("label", x=-2.16, y=2.72, hjust=1, label="causal-model\nthreshold", size=ANNOT, colour="grey55", lineheight=0.95,
           fill="white", border.colour=NA, label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt")) +
  labs(x="CAUSE Δ-ELPD z", y=NULL,
       title="CAUSE favours the causal model for a confounded marker (HDL)") +
  # Round 8: room under the lower row for its two-line annotation at the enlarged type size.
  # limits pinned: the first layers now draw one-row subsets, which would otherwise train the axis in a new order
  scale_y_discrete(limits=levels(sp$edge), expand=expansion(add=c(0.95, 1.05))) +
  scale_x_continuous(breaks=c(-6,-4,-2,0)) +
  coord_cartesian(xlim=c(-8.6,1.6)) + theme_ckm(legend="bottom") + .leg +
  # Layout pass (2026-09-24): these three-line labels still set the width of the whole left column (a, c, e);
  # at 8 pt, the size panel d's estimator labels already use, they give that width back to all three panels.
  theme(axis.text.y=element_text(size=8))

# ---------- 3f. per-SNP scatter for the headline edge (instrument-level evidence for CAD->HF) ----------
# Source data exported by suppfig3.R (re-harmonised via TwoSampleMR, IVW reproduces the committed table to <1e-15).
# The full 3-edge diagnostic set (scatter + funnel) remains in Supplementary Fig. S3; here we show the headline edge.
DD3   <- file.path(FIG, "suppfig_data")
sc3   <- read.csv(file.path(DD3, "suppfig3_scatter.csv"), stringsAsFactors=FALSE)
sl3   <- read.csv(file.path(DD3, "suppfig3_slopes.csv"),  stringsAsFactors=FALSE)
sc3   <- sc3[sc3$edge == "CAD -> HF", ]; sl3 <- sl3[sl3$edge == "CAD -> HF", ]
MCOL3 <- c("IVW"="#333333", "MR-Egger"="#0072B2", "Weighted median"="#009E73")
MLAB3 <- c("IVW"="IVW", "MR-Egger"="MR-Egger", "Weighted median"="W. median")
# Redundant encoding (2026-09-28): the estimator lines also carry a linetype, the same map as Supplementary
# Figure S3 (suppfig3.R): IVW solid, MR-Egger dashed "22", weighted median long-dashed "42". This key is widened
# (7 mm; the collected strip's other keys stay 2.8 mm) so the dash pattern shows in it.
MLTY3 <- c("IVW"="solid", "MR-Egger"="22", "Weighted median"="42")
.lkey3 <- guide_legend(theme=theme(legend.key.width=grid::unit(7, "mm")))
pf <- ggplot(sc3, aes(bx, by)) +
  geom_hline(yintercept=0, linewidth=0.2, colour="grey80") +
  geom_vline(xintercept=0, linewidth=0.2, colour="grey80") +
  geom_errorbar(aes(ymin=by-sy, ymax=by+sy), width=0, linewidth=0.2, colour="grey75") +
  geom_errorbarh(aes(xmin=bx-sx, xmax=bx+sx), height=0, linewidth=0.2, colour="grey75") +
  geom_point(size=0.8, colour="grey30", alpha=0.7) +
  geom_abline(data=sl3, aes(slope=slope, intercept=intercept, colour=method, linetype=method), linewidth=0.6) +
  scale_colour_manual(values=MCOL3, labels=MLAB3, name=NULL) +
  scale_linetype_manual(values=MLTY3, labels=MLAB3, name=NULL) +
  guides(colour=.lkey3, linetype=.lkey3) +
  labs(x="SNP effect on CAD (log-OR)", y="SNP effect on HF\n(log-OR)",
       title="CAD→HF per-SNP scatter: the three estimators coincide") +
  scale_x_continuous(breaks=c(0,0.2,0.4)) +
  theme_ckm(legend="bottom") + .leg +
  # Round 10 (final audit): the rotated y title is as long as the panel is tall, and ran up into the panel
  # tag "f". Breaking it over two lines widened the axis area and clipped panel e's note; a slightly smaller
  # single line clears the tag and leaves the column widths as they were.
  # Typography pass (2026-09-25): the title is back at the theme's 10 pt, like every other axis title. It is still
  # longer (~119 pt) than the panel is tall (~110 pt), so centred it reaches the tag. Because it is the LONGER of
  # the two, hjust >= 1 slides it DOWN: hjust=1 puts its top end level with the panel's top edge (1.8 pt under the
  # tag's baseline), and 1.25 lowers it a further ~2 pt (3.7 pt clear). The overhang runs beside the x-tick row,
  # where this column is empty. Same single line and same column width, so no other panel moves.
  # Typography pass (2026-09-25, revised): with 8-pt ticks the axis column has room for a centred two-line
  # title, which clears the tag without sliding the title off-centre (hjust=1.25 did).
  theme(axis.title.y=element_text(lineheight=0.95))

# Layout pass (2026-09-24): panel c's y title sat in its own column, which patchwork reserved for panels a and e
# too, and left 'MR estimate' ~72 pt from its ticks. type="space" drops that column from the alignment (type="label"
# would keep its width), so the title sits next to its own ticks. free() is on the FIRST plot of the nested row:
# on the last plot, patchwork 1.3.2 stops with "first argument must be a vector".
fig3 <-(pa | pb) / (free(pc, type="space", side="l") | pd) / (pe | pf) +
  plot_layout(heights=c(1, 1, 0.9), guides="collect") +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold"))) &
  theme(legend.position="bottom", legend.box="vertical", legend.spacing.y=grid::unit(0.4,"mm"),
        # Typography pass (2026-09-25): every tick label, x and y, is 8 pt (panels a-c and f were 10 pt, d and e
        # 8 pt on y but 10 pt on x). Only axis.text is set, so a panel's own element_blank() would stay blank.
        # (2026-09-28: panel c's x ticks, "raw" and "corrected", are no longer blanked and take this 8 pt.)
        axis.text=element_text(size=8))
save_fig(fig3, "Figure3", 170, 214)
