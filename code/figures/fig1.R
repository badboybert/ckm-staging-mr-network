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
# Figure 1 — The European CKM causal network and its concordance with AHA-2023 staging.
# Panels: a DAG (stage-lane flow) · b canonical/control edges · c staging permutation null
#         d pre-registered falsifiable ledger (Component C) · e concordance robustness
source(file.path(P4_BASE, "figures", "fig_setup.R"))
# Typography pass (2026-09-25): tick labels (x and y) are 8 pt in every panel with axes; the theme's 10 pt
# stays for axis titles. Added per panel, not with patchwork's "&", because "&" would also turn panel a's
# theme_void axis.text from blank into text. The one exception is panel c's 15-row ledger (6.4 pt).
TICK8 <- theme(axis.text = element_text(size = 8))
suppressMessages(library(dplyr))
D <- file.path(FIG, "data")
edges <- read.csv(file.path(D, "fig1_edges.csv"), stringsAsFactors = FALSE)
stat  <- read.csv(file.path(D, "fig1_staging_stat.csv"), stringsAsFactors = FALSE)
getv  <- function(k) stat$value[stat$metric == k][1]
perm  <- read.csv(file.path(D, "fig1_permnull.csv"), stringsAsFactors = FALSE)
raw   <- rd("forward_local_edges.csv")
# NATIVE-SCALE ledger (scripts/57_ledger_native.py, reviewer C4/E3). Supersedes staging_ledger.csv,
# whose power-gate/TOST rule compared quantities measured on different scales. The legacy file is
# still written by 11_ledger.py and its statistics survive as secondary columns here.
ledg  <- rd("staging_ledger_native.csv")
# Read the permutation P from the same file that supplies the plotted null, then ASSERT the two
# agree. Hardcoding it here printed P = 1.8e-3 over a histogram whose own 10,000 draws yielded
# 1.1e-3, because prep_fig1.py permuted over a differently ordered node list. The assertion makes
# that class of drift impossible: the panel can only print what its null vector supports.
PERM_P     <- as.numeric(getv("perm_p"))

# Round-7 C089 / round 7b: every P on this figure goes through rt_p() in fig_setup.R (rich text,
# drawn with rt_text/rt_annot), matching the manuscript's convention so panel and prose print the
# SAME string. The unicode formatter used before printed a superscript minus Arial does not have,
# so every exponent in the PDF was a missing-glyph box while the PNG looked right.

.obs_exact <- as.numeric(getv("n_forward")) / as.numeric(getv("n_cross"))
# The permutation null is now enumerated EXACTLY (fig1_permnull.csv holds every distinct labeling's
# concordance), so the printed P is the exact tail fraction, not an add-one Monte-Carlo estimate. The
# panel can only print what its null vector supports: the assertion below recomputes the exact
# fraction from the plotted null and must equal it.
.recomp    <- sum(perm$concordance >= .obs_exact - 1e-9) / nrow(perm)
if (abs(.recomp - PERM_P) > 1e-9)   # both sides exact now; MC-era 5e-4 would hide a real 1.5-vs-1.1e-3 drift
  stop(sprintf("Figure 1b: stated perm P = %.5f but the plotted null yields %.5f", PERM_P, .recomp))

# ---------- 1a. staged causal-network DAG (cross-stage edges) ----------
# Annotation rule (2026-09-25): the node discs are now stage-coloured rounded boxes sized to their 7-pt bold
# names. The eight stage-2 boxes alternate between two staggered columns in their former top-to-bottom order:
# in one column, boxes ~11 pt tall would overlap on the 9.3-pt row pitch.
# Layout fix (2026-09-25): on the evenly spaced columns (x = 0.78 / 1.22) 12 of 27 edges ran BEHIND a third
# box, and a separated box turns that into a link that is not in the data (BMI->T2D came out of LDL; TG->HF
# out of eGFR, which has no cross-stage edge). The positions below keep the columns, the order and the curves,
# and were found by a search over the column x's and every node's height that leaves each edge clear of every
# box it does not connect (read back from the PDF's own paths). The extra height came from raising the stage
# headers, running the lanes into the gap under the panel, and moving the key and the stats block (below).
node_xy <- tibble::tribble(
  ~node,   ~x,     ~y,
  "BMI",    0,    -1.49,
  "SBP",   1.07,   5.25, "HbA1c", 0.69,  3.40, "T2D", 1.07,  0.50, "LDL", 0.69, -0.10,
  "TC",    1.07,  -3.20, "TG",    0.69, -5.86, "HDL", 0.69,  5.85, "eGFR", 1.07, -7.20,
  "CAD",    2,     3.05, "HF",    2,    -1.09, "Stroke", 2,   5.14)
node_xy$stage <- STAGE[node_xy$node]
# Box half-widths in points: half the 7-pt bold name (systemfonts: the metrics cairo uses) plus the padding.
.pad <- 1.5
node_xy$hw <- systemfonts::string_width(node_xy$node, family=FONT, bold=TRUE, size=7, res=720)/10/2 + .pad
ce <- edges[edges$cross == "True", ]
ce <- merge(ce, node_xy[, c("node","x","y")], by.x="exp", by.y="node")
ce <- merge(ce, node_xy[, c("node","x","y","hw")], by.x="out", by.y="node", suffixes=c("",".e"))
ce$dir <- ifelse(ce$direction == "backward", "backward", "forward")

# Round-7 C031: pull each edge back from the centre of its target node so its arrowhead is not
# hidden under the node.
# Annotation rule (2026-09-25): the disc-radius ellipse (.rx/.ry) is replaced by the target BOX. Each edge ends
# where its source->target chord leaves the box, plus a 1.5-pt gap. The chord is taken in points: .px/.py are
# this layout's points per data unit (measured on the render, with free(pa) in the compose); .hh is the
# measured box half-height. Re-measure them if the canvas or the row heights change.
.px <- 132.7; .py <- 6.67; .hh <- 5.5; .gap <- 1.5   # measured: boxes 11.0 pt tall; BMI->CAD centres 265.5 pt apart
.dx <- (ce$x.e - ce$x)*.px; .dy <- (ce$y.e - ce$y)*.py
.s  <- pmin((ce$hw + .gap)/pmax(abs(.dx), 1e-9), (.hh + .gap)/pmax(abs(.dy), 1e-9))
ce$x.t <- ce$x.e - .s*(ce$x.e - ce$x)
ce$y.t <- ce$y.e - .s*(ce$y.e - ce$y)

pa <- ggplot() +
  # stage lane guides
  # Layout fix (2026-09-25): lanes -6.4..5.4 -> -8.25..6.8, so the re-spaced boxes sit inside them.
  annotate("rect", xmin=-0.45, xmax=0.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["1"], alpha=0.06) +
  annotate("rect", xmin= 0.55, xmax=1.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["2"], alpha=0.06) +
  annotate("rect", xmin= 1.55, xmax=2.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["4"], alpha=0.06) +
  # Round 7b: at y = 5.9 the HDL disc at the top of the stage-2 column covered "Stage 2".
  # Final check (2026-09-25): the stage headers were 11 pt, off the 8 / 10 / 12 scale; 10 pt, like a strip.
  # Layout fix (2026-09-25): y 7.25 -> 8.0 (5 pt up) to give the lanes that height; still clear of tag a.
  annotate("text", x=c(0,1,2), y=8.0, label=c("Stage 1","Stage 2","Stage 4"), size=PT(10), fontface=2, colour="grey25") +
  # Round-7 C031: every arrowhead used to land under a node disc (the discs are drawn after the
  # edges and are 8.5 pt across), so a figure whose whole point is DIRECTION showed none. Each
  # edge now stops short of the target node - the shortening is computed in the data units of
  # the layout, so it holds at any canvas size - and the discs no longer cover the heads.
  geom_curve(data=ce[ce$dir=="forward",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=0.16, linewidth=0.26, colour="grey65", alpha=0.55,
             arrow=arrow(length=unit(3.4,"pt"), type="closed")) +
  geom_curve(data=ce[ce$dir=="backward",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=-0.28, linewidth=0.7, colour=POS_COL, linetype="21",
             arrow=arrow(length=unit(4.4,"pt"), type="closed")) +
  # Annotation rule (2026-09-25): the size-9.6 discs with 6-pt names became boxes around 7-pt names (see above);
  # the thin white border keeps an edge that passes behind a box visibly interrupted.
  geom_label(data=node_xy, aes(x=x, y=y, label=node, fill=stage), size=ANNOT, fontface=2, colour="black",
             border.colour="white", linewidth=0.2, label.r=unit(2, "pt"), label.padding=unit(.pad, "pt")) +
  scale_fill_manual(values=STAGE_COL, guide="none") +
  # Round 7b: drawn as borderless rich text. As an annotate("label") it had grown a box, because
  # ggplot2 4 ignores label.size, and its third line was cut by the panel below.
  # Layout fix (2026-09-25): y -3.2 -> -3.9 (4.7 pt down, still inside the lengthened lane), so BMI can sit
  # lower without its box touching the block.
  rt_annot(x=-0.5, y=-3.9, hjust=0, vjust=1, size=ANNOT, colour="grey15",
           label=paste0("AHA CKM staging<br>concordance = ",
                        sprintf("%.3f", as.numeric(getv("observed_concordance"))), "<br>",
                        rt_p(PERM_P, "perm. P = "))) +
  # 2026-07-26: "resolved in Fig 3" -> "evaluated in Figure 3". Figure 3 grades these edges; it does
  # not resolve them (HF->CAD is reported as unresolved), so the old label promised more than the
  # figure it points at delivers.
  # Final check (2026-09-25): CAD->SBP, one of the two dashed edges, appears in no Figure 3 panel; both are
  # evaluated in the Results (CAD->T2D also in Figure 3d).
  # Annotation rule (2026-09-25): shortened to the key itself; the figure legend carries the rest.
  # Layout fix (2026-09-25): moved from under the stage-2 lane (x = 1, y = -7.4) to the empty foot of the
  # stage-4 lane, where the dashed edges start; the stage-2 boxes now use that depth.
  annotate("text", x=2.0, y=-7.5, label="red dashed = reverse/feedback", size=ANNOT, colour=POS_COL, hjust=0.5) +
  coord_cartesian(xlim=c(-0.55,2.55), ylim=c(-7.7,7.65), clip="off") +
  # Layout pass (2026-09-24): theme_void's own plot.tag drew 'a' plain at 13.2 pt; match the bold FS_TAG of b-g.
  theme_void(base_family=FONT) + theme(plot.margin=margin(4,4,2,4), plot.tag=element_text(size=FS_TAG, face="bold"))

# ---------- 1b. canonical / control edges (validity) ----------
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
pb <- ggplot(ci, aes(b, edge, colour=sign)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(size=2.1) +
  # Round 7b: drawn above the points, the top label ("0.51") was cut by the panel edge and "1.06"
  # reached the next row's interval; the estimates now sit in a fixed right-hand column.
  geom_text(aes(x=1.52, label=sprintf("%.2f", b)), hjust=1, size=ANNOT, colour="black") +   # annotation rule (2026-09-25): 7.7 -> 7 pt
  scale_colour_manual(values=c(pos=POS_COL, neg=NEG_COL), guide="none") +
  labs(x="MR estimate (per-SD / log-OR)", y=NULL,
       title="Canonical edges recovered (+/- controls)") +
  scale_x_continuous(breaks=c(-0.5, 0, 0.5, 1)) +
  coord_cartesian(xlim=c(-0.6, 1.55)) + theme_ckm() +
  TICK8   # Typography pass (2026-09-25): x and y ticks 10 -> 8 pt

# ---------- 1c. staging permutation null ----------
obs <- as.numeric(getv("observed_concordance")); pp <- PERM_P   # derived + asserted at the top
pc <- ggplot(perm, aes(concordance)) +
  geom_histogram(bins=40, fill="grey80", colour="white", linewidth=0.15) +
  geom_vline(xintercept=obs, colour=POS_COL, linewidth=0.7) +
  rt_annot(x=obs-0.02, y=Inf, label=paste0(sprintf("observed = %.3f", obs), "<br>", rt_p(pp, "P = ")),
           colour=POS_COL, hjust=1, vjust=1.4, size=ANNOT) +   # annotation rule (2026-09-25): 8 -> 7 pt
  # Annotation rule (2026-09-25): the on-panel note "label-permutation null (all N labellings)" is removed;
  # legend b carries it. (It was the one place this script derived the labelling count from the plotted null.)
  labs(x="Cross-stage concordance", y="Permutations", title="AHA staging-order concordance vs chance") +
  coord_cartesian(xlim=c(0.15,1.02)) + theme_ckm() +
  TICK8   # Typography pass (2026-09-25): x and y ticks 10 -> 8 pt

# ---------- 1d. pre-registered falsifiable ledger (Component C) ----------
vc <- c(CONCORDANT="#2E7D32", INDETERMINATE="grey60", DISCORDANT="#E69F00", DISCORDANT_CAVEATED=POS_COL)
# tick labels are typeset (X→Y); nothing downstream keys on ledg$transition after this point.
ledg$transition <- factor(ledg$transition, levels=rev(ledg$transition),
                          labels=rev(disp_edge(ledg$transition)))
ledg$bnum <- as.numeric(sub("\\+","",ledg$b_fwd))
ledg$verdict <- factor(ledg$verdict, levels=c("CONCORDANT","INDETERMINATE","DISCORDANT","DISCORDANT_CAVEATED"))
# counts are DERIVED from the data, never typed — the legend previously hardcoded "(11)" and would
# have silently kept saying 11 after the ledger rule was rebuilt.
.vn <- table(ledg$verdict)
# Round 8 (figure addendum): the four verdicts were carried by green/grey/orange/red alone, and
# "concordant" vs "reverse-caveated" collapse under deuteranopia. Shape now carries the category
# redundantly. The two scales share ONE label vector, so ggplot merges them into a single legend.
.vlab <- c(CONCORDANT=sprintf("concordant (%d)", .vn[["CONCORDANT"]]),
           INDETERMINATE=sprintf("indeterminate (%d)", .vn[["INDETERMINATE"]]),
           DISCORDANT=sprintf("reverse-supported (%d)", .vn[["DISCORDANT"]]),
           # 2026-09-17: at 8 pt this label overran the legend clip and the PAGE showed
           # "reverse, pleiotropy-caveated (2" -- the closing bracket was cut. Shortened to the
           # caption's own term ("reverse-caveated") rather than shrinking all four entries.
           DISCORDANT_CAVEATED=sprintf("reverse-caveated (%d)", .vn[["DISCORDANT_CAVEATED"]]))
.vshape <- c(CONCORDANT=16, INDETERMINATE=18, DISCORDANT=17, DISCORDANT_CAVEATED=15)
pd <- ggplot(ledg, aes(bnum, transition, colour=verdict, shape=verdict)) +
  geom_point(size=2) +
  geom_text(aes(label=sprintf("%.2f", bnum)), hjust=-0.35, size=ANNOT, colour="grey30") +   # annotation rule (2026-09-25): 6.9 -> 7 pt
  scale_colour_manual(values=vc, name=NULL, labels=.vlab) +
  scale_shape_manual(values=.vshape, name=NULL, labels=.vlab) +
  guides(colour=guide_legend(nrow=2, byrow=TRUE), shape=guide_legend(nrow=2, byrow=TRUE)) +
  labs(x="Forward-transition MR estimate\n(native units; not comparable across rows)", y=NULL,
       # invariant #10: "pre-specified", never "pre-registered" (there is no time-stamped registration)
       title=sprintf("Falsifiable staging ledger (%d transitions)", nrow(ledg))) +
  coord_cartesian(xlim=c(0, 1.25)) + theme_ckm(legend="bottom") +
  # Layout pass (2026-09-24): tighter legend spacing shrinks the empty band this legend leaves under b.
  # Typography pass (2026-09-25): x ticks 10 -> 8 pt; the 15 row labels stay at 6.4 pt (the row pitch
  # cannot hold 8 pt) - the one tick-label exception in the figure.
  theme(legend.text=element_text(size=8), axis.text.x=element_text(size=8), axis.text.y=element_text(size=6.4),
        legend.box.spacing=unit(2,"pt"), legend.key.spacing.y=unit(1,"pt"), legend.margin=margin(0,0,0,0))

# ---------- 1e. concordance robustness across thresholds ----------
# Both rows are DERIVED, never typed. The genome-wide-strict pair is parsed out of the analysis
# output that produced it (results/staging_forward.txt); the Bonferroni pair comes from the same
# fig1_staging_stat.csv that panel c plots. Hardcoding 1.000/0.926/0.0038 here meant the panel could
# not notice if either analysis moved.
.gw_txt  <- readLines(file.path(RES, "staging_forward.txt"), warn = FALSE)
.gw_conc <- as.numeric(sub(".*CONCORDANCE\\s*=\\s*([0-9.]+).*", "\\1",
                           grep("Stage-order CONCORDANCE", .gw_txt, value = TRUE)[1]))
.gw_p    <- as.numeric(sub(".*empirical p\\s*=\\s*([0-9.eE+-]+).*", "\\1",
                           grep("empirical p", .gw_txt, value = TRUE)[1]))
stopifnot(is.finite(.gw_conc), is.finite(.gw_p), .gw_conc >= 0, .gw_conc <= 1)
rob <- data.frame(thr=c("Genome-wide-\nstrict threshold","Bonferroni\n(bidirectional)"),
                  conc=c(.gw_conc, obs), p=c(.gw_p, pp), x=c(1,2))
pe <- ggplot(rob, aes(x, conc)) +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey65", linewidth=0.3) +
  # Typography pass (2026-09-25): "chance (0.5)" -> "null mean (0.5)". The line is the label-permutation
  # null's mean, which is how Figure 4a names the same line.
  # Annotation rule (2026-09-25): this label and the value labels below 7.15 -> 7 pt (ANNOT).
  annotate("text", x=1.5, y=0.525, vjust=0, label="null mean (0.5)", size=ANNOT, colour="grey55") +
  geom_point(size=2.6, colour=POS_COL) +
  rt_text(aes(label=paste0(sprintf("%.3f", conc), "<br>", rt_p(p))), vjust=-0.3, size=ANNOT) +
  scale_x_continuous(breaks=c(1,2), labels=rob$thr) +
  labs(x=NULL, y="Cross-stage\nconcordance", title="Robust to edge-inclusion threshold") +   # round 7c: cleared the tag
  # ylim upper must clear the TWO-LINE label drawn above a point at y = 1.000. At 1.08 the top line
  # ("1.000") was sliced by the panel edge in both the PNG and the PDF.
  coord_cartesian(xlim=c(0.6,2.4), ylim=c(0.45,1.32)) + theme_ckm() +
  TICK8     # Typography pass (2026-09-25): y ticks 10 -> 8 pt (x ticks were already 8)

# ---------- 1f. constrained-null battery: how far the staging claim goes (E2) ----------
# THE CEILING PANEL. The concordance beats a label permutation (the stage labels are not
# interchangeable) but does NOT beat a degree-preserving edge-rewiring null: given that risk factors
# are instrumented as senders and diseases as receivers, a same-degree graph reaches comparable
# concordance ~1/3 of the time. Reported, not buried.
cn  <- read.csv(file.path(D, "fig1_constrained_nulls.csv"), stringsAsFactors=FALSE)
rob2 <- read.csv(file.path(D, "fig1_null_robustness.csv"), stringsAsFactors=FALSE)
bs  <- read.csv(file.path(D, "fig1_bootstrap.csv"), stringsAsFactors=FALSE)
gb  <- function(k) bs$value[bs$stat==k]
# The "Label permutation" row of the battery is the SAME statistic panel c plots. Script 47 runs it
# under an alphabetical node enumeration and script 07 under first-appearance order, so the two
# 10,000-draw Monte-Carlo estimates differ in the last digit (0.0011 vs 0.0012) and Figure 1 was
# printing both. Display the canonical value, and assert the battery's own estimate agrees with it
# to within Monte-Carlo error for a P of this size (~4e-4 at n = 10,000).
.lab_i <- which(cn$null == "Label permutation")
stopifnot(length(.lab_i) == 1)
if (abs(cn$p[.lab_i] - pp) > 5e-4)
  stop(sprintf("Figure 1f: battery label-permutation P = %.5f disagrees with the canonical %.5f by more than Monte-Carlo error",
               cn$p[.lab_i], pp))
cn$p[.lab_i] <- pp
# The DEGREE-PRESERVING row had no such assertion, and it is the row that drifted: this panel shipped
# "P = 0.31" from a 2026-07-24 CSV while the Abstract, Results, Discussion and this figure's own
# legend all said 0.27, the value the 2026-07-26 analysis produced. Guarding one of three rows is
# what let it through, so the ceiling statistic is now checked against its canonical output directly.
.deg_i <- which(cn$null == "Degree-preserving rewiring")
stopifnot(length(.deg_i) == 1)
.deg_canon <- as.numeric(sub(".*P = ([0-9.]+).*", "\\1",
  grep("^C\\. Degree-preserving edge-rewiring null", readLines(file.path(RES, "staging_constrained_nulls.txt"),
                                                               warn=FALSE), value=TRUE)[1]))
stopifnot(is.finite(.deg_canon))
if (abs(cn$p[.deg_i] - .deg_canon) > 1e-6)
  stop(sprintf("Figure 1f: panel degree-preserving P = %.4f but staging_constrained_nulls.txt says %.4f — re-run prep_newpanels.py",
               cn$p[.deg_i], .deg_canon))
cn$null <- factor(cn$null, levels=rev(cn$null))
cn$verdict <- factor(cn$verdict, levels=c("exceeded","NOT exceeded","uninformative"))
# Round 8 (figure addendum): "exceeded" (green) and "NOT exceeded" (red) are indistinguishable
# under deuteranopia and in grayscale; shape carries the verdict redundantly.
pf <- ggplot(cn, aes(p, null, colour=verdict, shape=verdict)) +
  annotate("rect", xmin=0.05, xmax=Inf, ymin=-Inf, ymax=Inf, fill="grey94") +
  geom_vline(xintercept=0.05, linetype="dashed", linewidth=0.4, colour="grey45") +
  geom_segment(aes(x=1e-3, xend=p, yend=null), linewidth=0.5) +
  geom_point(size=2.8) +
  # hjust must flip with position: at this (inset, ~40%-width) panel a centred label overflows the
  # axis at both ends — the leftmost ran into the y-axis text, the rightmost off the panel.
  # Round 7b: at vjust -1.2 "P = 1.00" sat on the row above and "P = 0.27" crossed the 0.05 line.
  # Labels now sit beside their own point; the P = 1.00 point is at the right edge, so its label goes
  # below-left, clear of the degree-preserving row.
  # Final check (2026-09-25): beside its point, "P = 0.27" ran ~1 pt past the panel's right edge once the 8-pt
  # row labels narrowed the panel; the middle label now sits above its point (still clear of the 0.05 line).
  rt_text(aes(label=rt_p(p, "P = ", dec = 2),   # the prose states the ceiling P to two decimals (0.27)
              hjust=ifelse(p > 0.5, 1.12, ifelse(p > 0.05, 0.5, -0.25)),
              vjust=ifelse(p > 0.5, 1.6, ifelse(p > 0.05, -0.9, 0.5))),
          size=ANNOT, colour="black") +   # annotation rule (2026-09-25): 6.3 -> 7 pt
  scale_colour_manual(values=c("exceeded"="#2E7D32","NOT exceeded"=POS_COL,"uninformative"=NULL_COL),
                      name=NULL) +
  scale_shape_manual(values=c("exceeded"=16,"NOT exceeded"=17,"uninformative"=15), name=NULL) +
  # 0.05 is NOT a tick: at this width its label overprints the 0.1 label. The dashed line and its
  # "P = 0.05" annotation mark the threshold instead.
  scale_x_log10(breaks=c(0.001,0.01,0.1,1), labels=c("0.001","0.01","0.1","1")) +
  # two-line y labels: the single-line forms protrude into the plot gutter and make this row's
  # plotting area visibly narrower than the rows above it.
  scale_y_discrete(labels=c("Label permutation"="Label\npermutation",
                            "Degree-preserving rewiring"="Degree-preserving\nrewiring",
                            "Phenotype-class permutation"="Phenotype-class\npermutation"),
                   expand=expansion(0)) +   # Typography pass (2026-09-25): see the ylim note below
  # Typography pass (2026-09-25): was FS/.pt-1.6 = 5.45 pt; no text below 6 pt.
  # Typography pass (2026-09-25): y 3.85 -> 3.45, just under the new ylim ceiling (3.5, no y expansion), so
  # the label keeps its place at the top of the dashed line.
  # Annotation rule (2026-09-25): 6 -> 7 pt (ANNOT).
  annotate("text", x=0.05, y=3.45, label="P = 0.05", size=ANNOT, colour="grey45", hjust=-0.1, vjust=1) +
  # The robustness figures (LOO / drop-SBP+Stroke / bootstrap CI) are stated in the FIGURE LEGEND,
  # not on-panel: at this width the two-line annotation printed straight over the grey lollipop.
  # They are still derived here so the legend and the panel cannot drift apart:
  #   min LOO = rob2$concordance, drop SBP+Stroke, bootstrap CI = gb("ci_lo")/gb("ci_hi").
  # Typography pass (2026-09-25): at 8 pt the three two-line row labels touched (15.4 pt row pitch for
  # 15.7 pt of ink). The discrete scale's default expansion added 0.6 units of blank above and below
  # ylim (4.6 units in all); with no y expansion (scale_y_discrete above; x keeps its default) and
  # explicit limits the same panel holds the rows ~23 pt apart, still leaving room below the bottom
  # row for its below-left "P = 1.00" label.
  coord_cartesian(ylim=c(0.4,3.5), clip="off") +
  guides(colour=guide_legend(nrow=1), shape=guide_legend(nrow=1)) +
  labs(x="P vs each null (log scale)", y=NULL) +
  # Typography pass (2026-09-25): ticks 6.6 (y) and 10 (x) -> 8 pt; legend 10 -> 8 pt, the size of panel
  # c's legend, so the figure's two legends share one size.
  theme_ckm(legend="bottom") + TICK8 +
  theme(axis.text.y=element_text(size=8, lineheight=0.85), legend.text=element_text(size=8))

# ---------- 1g. inserting the missing subclinical stage-3 tier (CAC) ----------
cac <- read.csv(file.path(D, "fig1_cac_staging.csv"), stringsAsFactors=FALSE)
cac$network <- factor(cac$network, levels=cac$network)
# Round 7b: the "no stage 3" bar is the SAME statistic panels a and b print. Its P reached this panel
# through results/staging_cac_stage3.txt, which had not been re-run after the 2026-09-16 HbA1c
# provenance correction, so the bar printed the superseded 1.5 x 10^-3 beside 1.0 x 10^-3 on a and b.
# Show the canonical value, and assert the CAC file agrees with it (that text stores 2 s.f.).
.b3 <- which(cac$network == "no stage 3")
stopifnot(length(.b3) == 1, abs(cac$concordance[.b3] - obs) < 5e-4)
if (abs(as.numeric(cac$p[.b3]) - pp) > 5e-5)
  stop(sprintf("Figure 1g: no-stage-3 P = %.5f but the canonical staging P is %.5f -- re-run scripts/55_cac_staging.py, then prep_newpanels.py",
               as.numeric(cac$p[.b3]), pp))
cac$p[.b3] <- pp
cac$lab <- ifelse(is.na(cac$p) | cac$p=="", sprintf("%.3f", cac$concordance),
                  paste0(sprintf("%.3f", cac$concordance), "<br>", rt_p(suppressWarnings(as.numeric(cac$p)))))
pg <- ggplot(cac, aes(network, concordance)) +
  geom_col(width=0.6, fill="#8DA0CB") +
  geom_hline(yintercept=0.5, linetype="dashed", colour="grey60", linewidth=0.3) +
  rt_text(aes(label=lab), vjust=-0.2, size=ANNOT) +   # annotation rule (2026-09-25): 6 -> 7 pt
  # Annotation rule (2026-09-25): the on-panel caveat "no backward CAC edge among the directions tested"
  # (round 4, T2-6) is removed; legend g carries it.
  coord_cartesian(ylim=c(0,1.34)) +
  labs(x=NULL, y="Cross-stage\nconcordance") +
  theme_ckm() + TICK8   # Typography pass (2026-09-25): y ticks 10 -> 8 pt (x ticks were already 8)

# ---------- compose ----------
# panel order: a DAG · b permutation-null · c falsifiable ledger · d threshold-robustness ·
#              e control-strip · f constrained-null battery (the ceiling) · g CAC stage-3 tier
# The DAG needs a tall row: squeezing it to 1.02 to fit the 4th row crushed the Stage-2 node column
# and pushed the red-dashed caption onto the eGFR node. Give it back its height and grow the canvas.
# Layout pass (2026-09-24): f|g were inset by a nested spacer row, (plot_spacer() | pf | pg | plot_spacer())
# with widths 0.12/1/1.25/0.12. That did not give an even margin: tag f sat at x = 86 pt against 11 for
# the other tags, with 86 pt blank on the left and 36 on the right. f and g now fill the row.
# free(pf, "space", "l") lets f's two-line y labels hang into the gutter so f's axis lines up with b and d;
# free(..., "label", "b") pulls f's x title up to its ticks (g's two-line bar labels set the row's depth).
# Only pf is freed: free() on the LAST plot of a nested row crashes patchwork 1.3.2.
# Do NOT use a patchwork `design` grid for this: it forces ONE shared column grid across every row.
# Round 7b: g widened so its three two-line bar labels no longer touch.
# Typography pass (2026-09-25): at 8 pt f's widest row label ("Degree-preserving", 66 pt) no longer fits the
# gutter left of the b/d axis. Moving that shared axis right reopened the band after tags b and d, so only
# f's PANEL is freed ("panel"): its labels keep their width and its axis sits right of b/d's.
row_fg <- (free(free(pf, "panel", "l"), "label", "b") | pg) + plot_layout(widths=c(1, 1.25))
# Layout pass (2026-09-24): free(pa, side="lr") lets the axis-less DAG use the gutter the rows below keep
# for their y axes, so the lanes start ~34 pt after tag a instead of ~76 (.rx above is rescaled to match).
# free(pc, "label", "l") lets b's 'Permutations' sit at its ticks instead of in the column set by d's
# two-line title. "label", not "space": "space" would shrink the shared column.
row_bc <- (free(pc, "label", "l") | pd)
fig1 <- free(pa, side="lr") / row_bc / (pe | pb) / row_fg +
  plot_layout(heights=c(1.16, 1.06, 0.84, 0.74)) +
  plot_annotation(tag_levels="a", theme=theme(plot.tag=element_text(size=FS_TAG, face="bold")))
save_fig(fig1, "Figure1", 170, 224)
