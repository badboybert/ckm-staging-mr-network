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
# 2026-07-25: this figure MOVED to the supplement (round-2 item B-2 #15). Panels and
# numbers are unchanged; only the output name is, so it renders as SupplFig6.
# Supplementary Figure S6 — Coherent, mechanistically-interpretable ancestry divergences.
# a single-cohort BBJ anomalies adjudicated by TPMI (from Figure 4e, round 7b) · b the ->BMI triangulation (hospital vs population)
# c per-SNP mechanism (beta-cell vs adiposity) · d T2D->BMI fixed-vs-random knife-edge · e genuine sign divergences
source(file.path(P4_BASE, "figures", "fig_setup.R"))

# Every panel below reads from figures/suppfig_data/fig5_source.csv, which prep_fig5.py derives
# from results/ and ships with the submission package. This figure previously held all five panels
# as inline literals: the numbers were right, but nothing backed them and nothing stopped them
# drifting from the analysis they came from.
S5 <- read.csv(file.path(FIG, "suppfig_data", "fig5_source.csv"), stringsAsFactors = FALSE)
pan <- function(k) S5[S5$panel == k, ]

# ---------- 5a. single-cohort Biobank Japan anomalies, adjudicated by TPMI ----------
# Round 7b: moved here from Figure 4e; the kidney panel it swapped with now carries Figure 4's
# biological message. Data and drawing unchanged.
tb <- rd("tpmi_bbj_eur_comparison.csv")
ano <- c("BMI->T2D","BMI->CAD","HbA1c->HF")
da <- tb[tb$edge %in% ano, c("edge","EUR_b","BBJ_b","TPMI_b","EUR_p","BBJ_p","TPMI_p")]
stopifnot(nrow(da) == 3)
La <- do.call(rbind, lapply(c("EUR","BBJ","TPMI"), function(co)
  data.frame(edge=da$edge, cohort=co, b=as.numeric(da[[paste0(co,"_b")]]), p=as.numeric(da[[paste0(co,"_p")]]))))
La$cohort <- factor(La$cohort, levels=c("EUR","BBJ","TPMI"))
La$sig <- ifelse(!is.na(La$p) & La$p<0.05, "sig", "ns")
La$edge <- factor(La$edge, levels=rev(ano), labels=rev(disp_edge(ano)))
# Redundant encoding (2026-09-28): cohort is carried by the house cohort SHAPE as well as colour (COHORT_SHP:
# EUR circle, BBJ square, TPMI triangle, as in Figure 4d/e); significance moves to the fill (filled = P < 0.05,
# white = n.s.). The n.s. / P<0.05 key is kept as a fill key; show.legend=TRUE, because ggplot2 draws no key
# glyph for a fill value ("sig" = black) that no point carries.
.ACOL <- COHORT_COL[c("EUR","BBJ","TPMI")]
La$fk <- ifelse(La$sig == "sig", as.character(La$cohort), "ns")
pa <- ggplot(La, aes(b, edge, colour=cohort, shape=cohort, fill=fk)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_point(size=2.4, stroke=0.7, position=position_dodge(width=0.6), show.legend=TRUE) +
  scale_colour_manual(values=.ACOL, name=NULL) +
  scale_shape_manual(values=COHORT_SHP[c("EUR","BBJ","TPMI")], name=NULL) +
  scale_fill_manual(values=c(.ACOL, ns="white", sig="black"), limits=c(names(.ACOL), "ns", "sig"),
                    breaks=c("ns", "sig"), labels=c(ns="n.s.", sig="P<0.05"), name=NULL) +
  guides(colour=guide_legend(order=1, override.aes=list(fill=unname(.ACOL))),
         shape=guide_legend(order=1, override.aes=list(fill=unname(.ACOL))),
         fill=guide_legend(order=2, override.aes=list(shape=21, colour="black", fill=c("white", "black")))) +
  # Round 7b: both notes sat on points and the upper one was cut by the panel top. Each now sits
  # beside the TPMI point it describes (TPMI is dodged to +0.2 within its row).
  # Annotation rule (2026-09-25): every in-panel text layer in this figure is ANNOT (7 pt); both notes were 6.5.
  # 2026-09-28: x 0.50 -> 0.53; the TPMI triangle (redundant shape) is wider than the old disc and sat 1.3 pt
  # from this note.
  # A5.2 (2026-10-27, B14b): the note says what the S6 legend and Results 46 say (BMI->CAD positive in both cohorts, imprecise in BBJ); the old text claimed TPMI "recovers the European direction".
  annotate("text", x=0.53, y=2.25, hjust=0, label="positive in BBJ\nand TPMI; BBJ\nimprecise",
           size=ANNOT, colour="grey30", lineheight=0.95) +
  # Round 8, corrected on review: at 6.5 pt this note reached back over the orange
  # TPMI marker for BMI->T2D (15% of the disc under glyph ink). The discrete axis gains headroom and
  # the note sits in it, clear of every plotted point.
  # Layout pass (2026-09-24): at y=3.62 the note's middle line still ran over the TPMI BMI→T2D marker.
  # It moves up into a taller headroom band (top expansion 1.15 -> 1.5), ~5 pt clear of the marker.
  annotate("text", x=1.92, y=4.40, hjust=1, vjust=1, label="not resolved:\nTPMI estimate is\nwithin-cohort only",
           size=ANNOT, colour="grey45", lineheight=0.95) +
  scale_y_discrete(expand=expansion(add=c(0.6, 1.5))) +
  labs(x="MR estimate", y=NULL, title="Single-cohort Biobank Japan anomalies") +
  # Round 7b: room on the right for the note beside the TPMI BMI→CAD point.
  # Round 8: the wider x range (room for the enlarged notes) brought "-0.4" and "0.0" into contact
  # at this half-width panel; three breaks are enough to read the scale.
  scale_x_continuous(breaks=c(0, 0.6, 1.2)) +
  coord_cartesian(xlim=c(-0.35,1.95)) + theme_ckm(legend="bottom")

# ---------- 5b. ->BMI triangulation: hospital vs population ----------
.b <- pan("b")
tr <- data.frame(lab=.b$label, grp=.b$group, b=.b$b, se=.b$se, p=.b$p)
stopifnot(!anyNA(tr$p))
tr$lo<-tr$b-1.96*tr$se; tr$hi<-tr$b+1.96*tr$se
tr$lab <- factor(tr$lab, levels=rev(tr$lab))
tr$grp <- factor(tr$grp, levels=c("Hospital biobank","Population cohort"))
# Cohort shapes (2026-09-28): each row takes the shape of its cohort from the one map in fig_setup.R
# (COHORT_SHP: BBJ square, TPMI triangle, BBJ+TPMI meta diamond, KoGES inverted triangle), as in panel a
# and Figure 4d/e. Colour still separates hospital from population cohorts.
# Fill (2026-09-28): as in panel a's key, a point is filled when P < 0.05 and open (white) when P >= 0.05 (the
# KoGES DM→BMI IVW row, P = 0.40); it was filled whatever its P. The fill key keeps the two setting entries only,
# so it still merges with the colour key and adds no legend entry.
# The cohort is read from the row label; a row that names no cohort in .BSHP stops the render.
.BSHP <- c(BBJ="BBJ", TPMI="TPMI", meta="BBJ+TPMI meta", KoGES="KoGES")   # cohort -> key label
tr$coh <- ifelse(grepl(" meta ", tr$lab, fixed=TRUE), "meta", sub(" .*$", "", tr$lab))
stopifnot(all(tr$coh %in% names(.BSHP)), all(names(.BSHP) %in% tr$coh))
tr$coh <- factor(tr$coh, levels=names(.BSHP))
.BCOL <- c("Hospital biobank"=unname(COHORT_COL["Hospital"]), "Population cohort"=unname(COHORT_COL["Population"]))
.BLAB <- c("Hospital biobank"="Hospital", "Population cohort"="Population")
# Each cohort key is filled with the colour its rows carry, so a key matches its markers; a cohort
# spanning both settings would have no single key colour and stops the render.
.kg <- lapply(split(as.character(tr$grp), tr$coh), unique)
stopifnot(all(lengths(.kg) == 1))
.BKEY <- unname(.BCOL[unlist(.kg)])
tr$fk <- ifelse(tr$p < 0.05, as.character(tr$grp), "ns")
pb <- ggplot(tr, aes(b, lab, colour=grp, shape=coh, fill=fk)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo,xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.1, stroke=0.5) +
  scale_colour_manual(values=.BCOL, labels=.BLAB, name=NULL) +
  scale_fill_manual(values=c(.BCOL, ns="white"), limits=c(names(.BCOL), "ns"), breaks=names(.BCOL),
                    labels=.BLAB, name=NULL) +
  scale_shape_manual(values=COHORT_SHP[names(.BSHP)], labels=.BSHP, name=NULL) +
  # Two keys: the setting key is drawn as the coloured interval alone (no marker, since every marker
  # shape now names a cohort), and the cohort key carries the shapes.
  guides(colour=guide_legend(order=1, nrow=2, override.aes=list(shape=NA)),
         fill=guide_legend(order=1, nrow=2),
         shape=guide_legend(order=2, nrow=2, byrow=TRUE, override.aes=list(fill=.BKEY, colour=.BKEY))) +
  # Round 7b: at four ticks and a long title this panel overprinted its tick labels, ran its axis
  # title off the page ("...adiposity eff") and cut the legend ("Populatio").
  # Round 8 (figure addendum, M10): the axis said "T2D / DM → BMI" while two plotted population rows
  # were WAIST outcomes. With the Taiwan Biobank comparator off (INCLUDE_TWB in prep_fig5.py, 2026-09-28)
  # one remains (KoGES DM→Waist), which still needs the "(BMI or waist)" title.
  # Two lines, because the one-line generic form is what ran off the page in round 7b ("...adiposity eff").
  labs(x="T2D / DM → adiposity\n(BMI or waist)", y=NULL, title="→adiposity: hospital versus population cohorts") +
  scale_x_continuous(breaks=c(-0.15, -0.05, 0.05)) +
  coord_cartesian(xlim=c(-0.17,0.065)) + theme_ckm(legend="bottom") +   # round 7c: KoGES IVW CI was cut
  # 2026-09-28: the two keys are wider than this panel; centred on the panel they ran past the page edge
  # ("KoGES" was cut), so they are centred on the whole plot, under the row labels as well.
  theme(axis.text.y=element_text(size=8), legend.location="plot")

# ---------- 5c. per-SNP mechanism (DM instrument effect on BMI) ----------
.c <- pan("c")
ps <- data.frame(snp=.c$row, lab=.c$label, wald=.c$b, se=.c$se, type=.c$group)
ps$lo<-ps$wald-1.96*ps$se; ps$hi<-ps$wald+1.96*ps$se
ps <- ps[order(ps$wald),]; ps$lab <- factor(ps$lab, levels=ps$lab)
pc <- ggplot(ps, aes(wald, lab, colour=type)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_vline(xintercept=-0.090, linetype="dashed", colour="grey55", linewidth=0.3) +
  geom_errorbar(aes(xmin=lo,xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2) +
  scale_colour_manual(values=c("β-cell / insulin-secretion"=NEG_COL, "adiposity"=POS_COL), name=NULL) +
  labs(x="Per-SNP effect of T2D-raising allele on BMI", y=NULL,
       title="Lean-diabetes architecture (WM = −0.09)") +
  # Layout pass (2026-09-24): the zero line ran through this note; it sits on a borderless white box.
  annotate("label", x=-0.08, y=9.45, vjust=1, hjust=0, label="weighted\nmedian", size=ANNOT,
           colour="grey50", lineheight=0.85, fill="white", border.colour=NA,
           label.padding=grid::unit(0.5, "pt"), label.r=grid::unit(0, "pt")) +
  coord_cartesian(xlim=c(-0.25,0.6)) + theme_ckm(legend="bottom") +
  theme(axis.text.y=element_text(size=8))

# ---------- 5d. T2D->BMI fixed vs random knife-edge ----------
.d <- pan("d")
ke <- data.frame(model=.d$label, b=.d$b, se=.d$se, p=.d$p, surv=.d$group)
ke$lo<-ke$b-1.96*ke$se; ke$hi<-ke$b+1.96*ke$se
ke$model <- factor(ke$model, levels=rev(ke$model))
pd <- ggplot(ke, aes(b, model, colour=surv)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo,xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.6) +
  # Round 7b: "P=4.5e-08" was computer notation on a shipped panel; now the form the Results prints.
  # Layout pass (2026-09-24): centred on the point, each P label straddled the zero line. Right-aligned
  # to the point it ends left of zero; 7.5 pt lifts the exponents from 5.6 to 6.0 pt.
  # Annotation rule (2026-09-25): 7.5 -> ANNOT (7 pt); the exponents print at ~5.6 pt again, which the rule allows.
  # A5.2 (2026-10-27, B14b): sig = 2 (4.5 x 10^-8, 6.5 x 10^-3), as Supplementary Results 7 prints them; one significant figure printed 5 and 6.
  rt_text(aes(label=rt_p(p, dec=NA, sig=2)),
          vjust=-0.9, hjust=1, size=ANNOT, colour="black") +
  # 2026-07-26 (round-4 Tier 1) shortened the axis title and the legend labels because "the
  # composite width is fixed by the journal column, so length is the only lever". It was not enough:
  # round 5 (M3) found the legend STILL clipped, with the PDF text layer literally ending at
  # "Bonferroni su". Shortening is a fragile lever — it depends on a string length nobody re-measures
  # — so the two keys are STACKED instead. The legend box then needs the width of one label rather
  # than two, which removes the dependence on label length altogether.
  scale_colour_manual(values=c("survives"=POS_COL,"fails"=NULL_COL),
                      labels=c("Bonferroni fails","Bonferroni survives"), name=NULL) +
  guides(colour=guide_legend(nrow=2, byrow=TRUE)) +
  # Layout pass (2026-09-24): "Hartung–Knapp (conservative)" (136 pt) set this column and left c and d
  # 91 pt wide. Each model label breaks at its first space; the rows are 34 pt apart, so two lines fit.
  scale_y_discrete(labels=function(x) sub(" ", "\n", x, fixed=TRUE)) +
  labs(x="Pooled T2D→BMI", y=NULL,
       title="T2D→BMI meta: Hartung–Knapp CI spans zero (I²=0.76)") +
  coord_cartesian(xlim=c(-0.42,0.28)) + theme_ckm(legend="bottom")

# ---------- 5e. ancestry differences vs a single global scaling offset ----------
# Replaces the retired "genuine sign reversals" slopegraph. Over the 67-edge eligible family, EAS
# effects are ~0.436x EUR (a single global attenuation, dashed); the identity line is solid grey. If
# the differences were edge-specific interactions the points would scatter off the offset line, not
# lie along it. The two edges significant in BOTH ancestries (T2D->HDL, TG->LDL) are the only ones
# carried as hypotheses. All values READ from results/interaction_global_scale.csv (no literals).
# 2026-10-23 (v4.8 A3.4): the slope is the v4.8 refit (results/v48/interaction_global_scale_v48.csv: Biobank Japan within-cohort family, 0.435), the number Supplementary Figure S10c prints and gate F13 checks.
gs <- read.csv(file.path(FIG, "..", "results", "v48", "interaction_global_scale_v48.csv"), stringsAsFactors=FALSE)
stopifnot(nrow(gs) == 67, unique(gs$family) == "Biobank Japan within-cohort family")
.slope <- gs$global_slope[1]
gs$edge <- paste0(gs$exposure, "→", gs$outcome)
gs$class <- ifelse(gs$sig_raw=="True" & gs$p_raw < gs$bonferroni & (gs$b_eur_used>0)==(gs$b_eas>0),
                   "same-sign difference",
                   ifelse(gs$sig_raw=="True", "opposite-sign difference", "not significant"))
gs$both <- gs$exposure %in% c("T2D","TG") & gs$outcome %in% c("HDL","LDL") &
           ((gs$exposure=="T2D"&gs$outcome=="HDL")|(gs$exposure=="TG"&gs$outcome=="LDL"))
.lim <- max(abs(c(gs$b_eur_used, gs$b_eas))) * 1.05
# Final check (2026-09-25): points were drawn in file order, so grey "not significant" points covered four of the
# nine opposite-sign points (including the ringed T2D->HDL); grey is now drawn first.
gs <- gs[order(gs$class != "not significant"), ]
pe <- ggplot(gs, aes(b_eur_used, b_eas)) +
  geom_hline(yintercept=0, linewidth=0.3, colour="grey85") +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey85") +
  # Round 7c: line styles now match Figure 4c (identity dashed grey, fitted offset solid red).
  geom_abline(slope=1, intercept=0, linetype="dashed", linewidth=0.35, colour="grey55") +
  geom_abline(slope=.slope, intercept=0, linewidth=0.5, colour=POS_COL) +
  # Redundant encoding (2026-09-28): each class has its own shape as well as its colour.
  geom_point(aes(colour=class, shape=class), size=1.7, alpha=0.85) +
  geom_point(data=gs[gs$both,], shape=21, size=3, stroke=0.7, colour="black", fill=NA) +
  ggrepel::geom_text_repel(data=gs[gs$both,], aes(label=edge), size=ANNOT,
     min.segment.length=0, segment.size=0.2, box.padding=0.5, seed=42) +   # reproducible
  # Layout pass (2026-09-24): the two line labels were rotated to the lines' DATA angles (45° and 23.6°),
  # but the panel is wider than tall, so the lines run flatter on the page (~29° and ~13° here) and the
  # labels sat at the wrong angle, over markers. Horizontal labels beside the lines were tried and are
  # struck through by the lines or the point cloud, so the two lines are keyed in the empty upper-left
  # quadrant instead; the key does not depend on the panel's aspect.
  # Annotation rule (2026-09-25): at 7 pt "EAS = 0.436 × EUR" ran into the x = 0 line (0.1 pt gap; 4.5 pt at 6.5 pt).
  # The key moves 0.06 × lim (~5 pt) left: text -0.74 -> -0.80, segments -1.0/-0.78 -> -1.04/-0.84 (~5 pt from the axis).
  annotate("segment", x=-.lim*1.04, xend=-.lim*0.84, y=.lim*0.92, yend=.lim*0.92, linetype="dashed",
           linewidth=0.35, colour="grey55") +
  annotate("text", x=-.lim*0.80, y=.lim*0.92, hjust=0, label="identity", size=ANNOT, colour="grey55") +
  annotate("segment", x=-.lim*1.04, xend=-.lim*0.84, y=.lim*0.68, yend=.lim*0.68, linewidth=0.5, colour=POS_COL) +
# 2026-10-21 (v4.8 A3.0): negatives print with a true minus (fmt_minus, fig_setup.R); the digits are unchanged.
  annotate("text", x=-.lim*0.80, y=.lim*0.68, hjust=0, label=fmt_minus(sprintf("EAS = %.3f × EUR", .slope)),
           size=ANNOT, colour=POS_COL) +
  scale_colour_manual(values=c("same-sign difference"="#6699CC",
                               "opposite-sign difference"=NEG_COL, "not significant"="grey75"), name=NULL) +
  scale_shape_manual(values=c("same-sign difference"=17, "opposite-sign difference"=15, "not significant"=19),
                     name=NULL) +
  # Round 7b: on one row this legend ran into panel f's.
  guides(colour=guide_legend(nrow=2, byrow=TRUE), shape=guide_legend(nrow=2, byrow=TRUE)) +
  labs(x="European effect", y="East Asian effect",
       title="Ancestry differences track one global offset, not edge-specific interaction") +
  coord_cartesian(xlim=c(-.lim,.lim), ylim=c(-.lim,.lim)) + theme_ckm(legend="bottom")

# ---------- 5f. adiposity DISTRIBUTION vs MASS: WHRadjBMI spares heart failure ----------
# Central fat distribution (WHRadjBMI, Pulit 2019) reaches CAD and T2D but NOT heart failure, whereas
# overall mass (BMI) reaches all three. Round 4 (Tier 1): report this as NO DETECTED WHRadjBMI-HF
# association only. WHRadjBMI is conditioned on BMI and the estimates are heterogeneous, so it cannot
# establish that HF risk is carried by mass rather than distribution — do not restore that contrast.
# Both series are read from results/ (no literals). Collider + UKB-overlap caveats live in the legend.
wh  <- rd("network_whradjbmi.csv"); fw <- rd("forward_local_edges.csv")
OUT3 <- c("CAD","T2D","HF")
w3 <- wh[wh$exposure=="WHRadjBMI" & wh$outcome %in% OUT3, c("outcome","ivw_b","ivw_se","ivw_p")]
b3 <- fw[fw$exposure=="BMI"       & fw$outcome %in% OUT3, c("outcome","ivw_b","ivw_se","ivw_p")]
w3$series <- "Central distribution (WHRadjBMI)"; b3$series <- "Overall mass (BMI)"
ad <- rbind(w3, b3)
ad$lo <- ad$ivw_b - 1.96*ad$ivw_se; ad$hi <- ad$ivw_b + 1.96*ad$ivw_se
ad$sig <- ifelse(ad$ivw_p < 0.05, "P < 0.05", "n.s.")
ad$outcome <- factor(ad$outcome, levels=rev(OUT3))
ad$series  <- factor(ad$series, levels=c("Overall mass (BMI)","Central distribution (WHRadjBMI)"))
# Redundant encoding (2026-09-28): series is carried by shape as well as colour (circle = BMI, triangle =
# WHRadjBMI); significance is the fill (series colour = P < 0.05, white = n.s.), with no separate key.
.FCOL <- c("Overall mass (BMI)"=POS_COL, "Central distribution (WHRadjBMI)"=NEG_COL)
.FLAB <- c("Overall mass (BMI)"="BMI (overall mass)", "Central distribution (WHRadjBMI)"="WHRadjBMI (central)")
ad$fk <- ifelse(ad$sig == "P < 0.05", as.character(ad$series), "ns")
pf <- ggplot(ad, aes(ivw_b, outcome, colour=series, shape=series, fill=fk)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5,
                position=position_dodge(width=0.55), orientation="y") +
  geom_point(size=2.3, stroke=0.7, position=position_dodge(width=0.55)) +
  # NB: half-width panel — long legend labels + a second (shape) legend overflow the canvas and are
  # clipped. Labels are kept short and the significance key is dropped; open = n.s. is stated in the legend.
  scale_colour_manual(values=.FCOL, labels=.FLAB, name=NULL) +
  scale_shape_manual(values=c("Overall mass (BMI)"=21, "Central distribution (WHRadjBMI)"=24), labels=.FLAB,
                     name=NULL) +
  scale_fill_manual(values=c(.FCOL, ns="white"), guide="none") +
  # Annotation rule (2026-09-25): the note "no WHRadjBMI–HF association (open = n.s.)" is removed; legend f
  # carries both the null and the open = n.s. key ("open point, non-significant").
  guides(colour=guide_legend(nrow=2, override.aes=list(fill=unname(.FCOL))),
         shape=guide_legend(nrow=2, override.aes=list(fill=unname(.FCOL)))) +
  labs(x="MR estimate (per SD)", y=NULL) +
  coord_cartesian(xlim=c(-0.1, 1.15)) + theme_ckm(legend="bottom") +
  theme(axis.text.y=element_text(face=2))

# Panel e is a 2-position slopegraph: at FULL width it stretched to ~3:1 and flattened the EUR→EAS lines.
# It is now paired with panel f, which gives it ~91 mm — close to the ~100 mm the previous spacer row gave it
# — so the spacer hack is retired. DO NOT restore a patchwork `design` grid ("#" cells): it forces ONE shared
# column grid across all rows and clipped panel d's overhanging legend at the canvas edge. Equally, do not put
# a large plot.margin on pe — patchwork propagates panel alignment and squeezes every other panel to a sliver.
# Layout pass (2026-09-24): the left axis sat at the same x in all three rows, set by c's gene+rsID
# labels, so a and e carried a wide empty band after their tags ("East Asian effect" sat 82 pt from its
# ticks). c is freed on the left (its labels cannot wrap at a 12-pt pitch), and e's axis text and title
# are freed as "space", so neither sets the a/e column any more. A freed c carries its 42-pt label block
# inside its own cell; 1.32 : 1 gave c and d equal panels (now 1.38 : 1, see below). Freeing the whole c|d row instead gave the
# same panels but drew tag d over the top of panel c. free() on a row's LAST plot crashes patchwork 1.3.2.
# Typography pass (2026-09-25): at 8-pt ticks d's model labels are ~14 pt narrower and the shared axis
# column ~11 pt narrower, so 1.32 : 1 left c 134.5 pt and d 141.9 pt wide; 1.38 : 1 makes them equal again.
fig5 <- (pa | pb) / ((free(pc, side="l") | pd) + plot_layout(widths=c(1.38, 1))) /
  (free(pe, type="space", side="l") | pf) +
  plot_layout(heights=c(1, 1.05, 0.92)) +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold"))) &
  # Typography pass (2026-09-25): tick labels were 10 pt in a, d, e, f and on every x axis but 8 pt on
  # the b and c y axes. All tick labels are now 8 pt (f's bold outcome labels stay bold); axis titles
  # keep the theme's 10 pt.
  theme(axis.text = element_text(size = 8))
save_fig(fig5, "SupplFig6", 170, 214)
