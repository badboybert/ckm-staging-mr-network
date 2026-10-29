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
# Supplementary Figure S9 -- Falsifiable ledger, edge-inclusion thresholds, canonical controls and phenotype-class null for the staging test.
# v4.8 A3.1 (2026-10-21): old Figure 1c (ledger), 1d (thresholds), 1e (canonical recovery) and the phenotype-class permutation of 1f, with their code,
# data and assertions unchanged. The label-permutation and degree-preserving rows of old 1f are now main Figure 1c (from results/v48).
# a ledger . b thresholds . c canonical recovery . d phenotype-class permutation
source(file.path(P4_BASE, "figures", "fig_setup.R"))
TICK8 <- theme(axis.text = element_text(size = 8))
D <- file.path(FIG, "data")
stat  <- read.csv(file.path(D, "fig1_staging_stat.csv"), stringsAsFactors = FALSE)
getv  <- function(k) stat$value[stat$metric == k][1]
perm  <- read.csv(file.path(D, "fig1_permnull.csv"), stringsAsFactors = FALSE)
raw   <- rd("forward_local_edges.csv")
ledg  <- rd("staging_ledger_native.csv")
# The permutation P is read from the same file that supplies the plotted null, then ASSERTED equal to the tail fraction of that null (Round 7:
# a hardcoded 1.8e-3 once printed over a histogram whose own draws gave 1.1e-3). Panel b prints this value for the Bonferroni row.
PERM_P <- as.numeric(getv("perm_p"))
.obs_exact <- as.numeric(getv("n_forward")) / as.numeric(getv("n_cross"))
.recomp <- sum(perm$concordance >= .obs_exact - 1e-9) / nrow(perm)
if (abs(.recomp - PERM_P) > 1e-9)
  stop(sprintf("Supplementary Figure S9b: stated perm P = %.5f but the plotted null yields %.5f", PERM_P, .recomp))
obs <- as.numeric(getv("observed_concordance")); pp <- PERM_P

# ---------- S9a. pre-specified falsifiable ledger (Component C) ----------
vc <- c(CONCORDANT="#2E7D32", INDETERMINATE="grey60", DISCORDANT="#E69F00", DISCORDANT_CAVEATED=POS_COL)
ledg$transition <- factor(ledg$transition, levels=rev(ledg$transition), labels=rev(disp_edge(ledg$transition)))
ledg$bnum <- as.numeric(sub("\\+","",ledg$b_fwd))
ledg$verdict <- factor(ledg$verdict, levels=c("CONCORDANT","INDETERMINATE","DISCORDANT","DISCORDANT_CAVEATED"))
# counts are DERIVED from the data, never typed
.vn <- table(ledg$verdict)
# Round 8 (figure addendum): shape carries the verdict redundantly with colour. The two scales share ONE label vector, so ggplot merges them.
.vlab <- c(CONCORDANT=sprintf("concordant (%d)", .vn[["CONCORDANT"]]),
           INDETERMINATE=sprintf("indeterminate (%d)", .vn[["INDETERMINATE"]]),
           DISCORDANT=sprintf("reverse-supported (%d)", .vn[["DISCORDANT"]]),
           DISCORDANT_CAVEATED=sprintf("reverse-caveated (%d)", .vn[["DISCORDANT_CAVEATED"]]))
.vshape <- c(CONCORDANT=16, INDETERMINATE=18, DISCORDANT=17, DISCORDANT_CAVEATED=15)
pa <- ggplot(ledg, aes(bnum, transition, colour=verdict, shape=verdict)) +
  geom_point(size=2) +
  geom_text(aes(label=fmt_minus(sprintf("%.2f", bnum))), hjust=-0.35, size=ANNOT, colour="grey30") +
  scale_colour_manual(values=vc, name=NULL, labels=.vlab) +
  scale_shape_manual(values=.vshape, name=NULL, labels=.vlab) +
  guides(colour=guide_legend(nrow=2, byrow=TRUE), shape=guide_legend(nrow=2, byrow=TRUE)) +
  labs(x="Forward-transition MR estimate\n(native units; not comparable across rows)", y=NULL,
       # invariant #10: "pre-specified", never "pre-registered" (there is no time-stamped registration)
       title=sprintf("Falsifiable staging ledger (%d transitions)", nrow(ledg))) +
  coord_cartesian(xlim=c(0, 1.25)) + theme_ckm(legend="bottom") +
  # the 15 row labels stay at 6.4 pt (the row pitch cannot hold 8 pt)
  theme(legend.text=element_text(size=8), axis.text.x=element_text(size=8), axis.text.y=element_text(size=6.4),
        legend.box.spacing=unit(2,"pt"), legend.key.spacing.y=unit(1,"pt"), legend.margin=margin(0,0,0,0))

# ---------- S9b. concordance robustness across thresholds ----------
# Both rows are DERIVED, never typed. The genome-wide-strict pair is parsed out of the analysis output that produced it (results/staging_forward.txt);
# the Bonferroni pair comes from the same fig1_staging_stat.csv that main Figure 1 uses.
.gw_txt  <- readLines(file.path(RES, "staging_forward.txt"), warn = FALSE)
.gw_conc <- as.numeric(sub(".*CONCORDANCE\\s*=\\s*([0-9.]+).*", "\\1", grep("Stage-order CONCORDANCE", .gw_txt, value = TRUE)[1]))
.gw_p    <- as.numeric(sub(".*empirical p\\s*=\\s*([0-9.eE+-]+).*", "\\1", grep("empirical p", .gw_txt, value = TRUE)[1]))
stopifnot(is.finite(.gw_conc), is.finite(.gw_p), .gw_conc >= 0, .gw_conc <= 1)
rob <- data.frame(thr=c("Genome-wide-\nstrict threshold","Bonferroni\n(bidirectional)"), conc=c(.gw_conc, obs), p=c(.gw_p, pp), x=c(1,2))
pb <- ggplot(rob, aes(x, conc)) +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey65", linewidth=0.3) +
  annotate("text", x=1.5, y=0.525, vjust=0, label="null mean (0.5)", size=ANNOT, colour="grey55") +
  geom_point(size=2.6, colour=POS_COL) +
  rt_text(aes(label=paste0(sprintf("%.3f", conc), "<br>", rt_p(p, "*P* = "))), vjust=-0.3, size=ANNOT) +   # A3.1f: italic P, spaced sign
  scale_x_continuous(breaks=c(1,2), labels=rob$thr) +
  labs(x=NULL, y="Cross-stage\nconcordance", title="Robust to edge-inclusion threshold") +
  # ylim upper must clear the TWO-LINE label drawn above a point at y = 1.000
  # A3.2 (2026-10-22): concordance is bounded at 1, so the axis breaks stop at 1 and its line is capped there (as in S8); the headroom above is for the labels only
  scale_y_continuous(breaks=c(0.5, 0.75, 1)) + guides(y=guide_axis(cap="both")) +
  coord_cartesian(xlim=c(0.6,2.4), ylim=c(0.45,1.32)) + theme_ckm() + TICK8

# ---------- S9c. canonical / control edges (validity); six of the ten edges of Supplementary Figure S2, coloured by sign ----------
ctrl <- data.frame(edge=c("LDL->CAD","BMI->CAD","BMI->T2D","HbA1c->T2D","TG->CAD","HDL->CAD"),
                   exp=c("LDL","BMI","BMI","HbA1c","TG","HDL"), out=c("CAD","CAD","T2D","T2D","CAD","CAD"),
                   role=c("+ control","+ control","+ control","+ control","canonical","- control"))
ci <- do.call(rbind, lapply(seq_len(nrow(ctrl)), function(i){
  r <- raw[raw$exposure==ctrl$exp[i] & raw$outcome==ctrl$out[i], ]
  data.frame(edge=ctrl$edge[i], role=ctrl$role[i], b=r$ivw_b[1], lo=r$ivw_b[1]-1.96*r$ivw_se[1],
             hi=r$ivw_b[1]+1.96*r$ivw_se[1], p=r$ivw_p[1]) }))
# The ASCII "X->Y" key matches rows in raw; only the printed tick label is typeset (see disp_edge).
ci$edge <- factor(ci$edge, levels=rev(ctrl$edge), labels=rev(disp_edge(ctrl$edge)))
ci$sign <- ifelse(ci$b>0, "pos", "neg")
pc <- ggplot(ci, aes(b, edge, colour=sign)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.1) +
  # the estimates sit in a fixed right-hand column; negatives print with a true minus (fmt_minus, fig_setup.R)
  geom_text(aes(x=1.62, label=fmt_minus(sprintf("%.2f", b))), hjust=1, size=ANNOT, colour="black") +   # A3.1f: was x = 1.52, which touched the HbA1c->T2D whisker (upper bound 1.25)
  scale_colour_manual(values=c(pos=POS_COL, neg=NEG_COL), guide="none") +
  labs(x="MR estimate\n(per-SD / log-OR)", y=NULL, title="Canonical edges recovered (+/- controls)") +
  scale_x_continuous(breaks=c(-0.5, 0, 0.5, 1)) +
  coord_cartesian(xlim=c(-0.6, 1.65)) + theme_ckm() + TICK8

# ---------- S9d. the phenotype-class permutation (the one row of old Figure 1f that stays here) ----------
# Each phenotype class sits in a single stage, so shuffling stage labels within classes never changes a trait's stage: P = 1 by construction.
cn <- read.csv(file.path(D, "fig1_constrained_nulls.csv"), stringsAsFactors = FALSE)
cn <- cn[cn$null == "Phenotype-class permutation", ]
stopifnot(nrow(cn) == 1, abs(cn$p - 1) < 1e-12, cn$verdict == "uninformative")
pd <- ggplot(cn, aes(p, null)) +
  annotate("rect", xmin=0.05, xmax=Inf, ymin=-Inf, ymax=Inf, fill="grey94") +
  geom_vline(xintercept=0.05, linetype="dashed", linewidth=0.4, colour="grey45") +
  geom_segment(aes(x=1e-3, xend=p, yend=null), linewidth=0.5, colour=NULL_COL) +
  geom_point(size=2.8, shape=15, colour=NULL_COL) +
  rt_text(aes(label=rt_p(p, "*P* = ", dec = NA)), hjust=1.12, vjust=1.9, size=ANNOT, colour="black") +
  rt_annot(x=0.05, y=1.45, label="*P* = 0.05", size=ANNOT, colour="grey45", hjust=-0.1, vjust=1) +   # A3.2: italic P, spaced sign
  annotate("text", x=1e-3, y=1.45, label="uninformative: each class sits in one stage", size=ANNOT, colour="grey35", hjust=0, vjust=1) +
  scale_x_log10(breaks=c(0.001,0.01,0.1,1), labels=c("0.001","0.01","0.1","1")) +
  scale_y_discrete(labels=c("Phenotype-class permutation"="Phenotype-class\npermutation"), expand=expansion(0)) +
  coord_cartesian(ylim=c(0.4,1.5), clip="off") +
  labs(x="*P* vs the null (log scale)", y=NULL) +   # A3.2: italic P through ggtext (the axis title is markdown)
  theme_ckm() + TICK8 + theme(axis.text.y=element_text(size=8, lineheight=0.85), axis.title.x=ggtext::element_markdown())

# ---------- compose ----------
fig <- ((pa | (pb / pc)) + plot_layout(widths=c(1.62, 1))) / pd +
  plot_layout(heights=c(3.1, 0.62)) +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold")))
save_fig(fig, "SupplFig9", 170, 175)
