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
# Figure 1 -- CKM orientation and calibrated AHA stage order of the European genetic network.
# v4.8 A3.1 (2026-10-21). Panels: a orientation strip (AHA stages 0-4, the 12 core traits, extensions, coverage gaps)
#   b the 27 cross-stage edges as a staged DAG (old 1a; BMI's seven out-edges and BMI->HF highlighted)
#   c each stage mapping against its own label-permutation null, degree-preserving null and attainable degree-class bounds
#   d the 10 specifications (three mappings, seven edge-inclusion rules) with the stratified node bootstrap.
# Old 1b (permutation null histogram) is panel c's grey distribution; old 1c, 1d, 1e and the phenotype-class permutation of 1f moved to
# Supplementary Figure S9 (suppfig9.R); old 1g (CAC stage 3) is Supplementary Figure S8 (suppfig8.R).
source(file.path(P4_BASE, "figures", "fig_setup.R"))
# Typography pass (2026-09-25): tick labels (x and y) are 8 pt in every panel with axes; the theme's 10 pt stays for axis titles.
# Added per panel, not with patchwork's "&", because "&" would also turn the axis-less panels' blank axis.text into text.
TICK8 <- theme(axis.text = element_text(size = 8))
suppressMessages(library(dplyr))
D <- file.path(FIG, "data")
edges <- read.csv(file.path(D, "fig1_edges.csv"), stringsAsFactors = FALSE)
# Panels c and d read the calibration prepared by figures/prep_fig1_calibration.py from results/v48 (every value asserted there against the
# pinned CANONICAL_FACTS v48.Q7 block and recomputed from the replicates); see that script for why a preparation step stands between
# staging_degree_replicates.csv.gz and this renderer (Source_Data picks up only the quoted .csv names a renderer reads).
cal  <- read.csv(file.path(D, "fig1_calibration.csv"), stringsAsFactors = FALSE)
cnul <- read.csv(file.path(D, "fig1_calibration_nulls.csv"), stringsAsFactors = FALSE)

# ---------- the 12 core traits and their stages: READ from fig1_edges.csv, never typed ----------
core <- unique(rbind(data.frame(node = edges$exp, stage = edges$stage_from, stringsAsFactors = FALSE),
                     data.frame(node = edges$out, stage = edges$stage_to,   stringsAsFactors = FALSE)))
stopifnot(nrow(core) == 12, !anyDuplicated(core$node), all(STAGE[core$node] == as.character(core$stage)))
core$node <- as.character(core$node)

# ---------- 1a. orientation strip: AHA stages 0-4 -> the core traits, the extensions, the coverage gaps ----------
# The stage of every CORE trait comes from the edge file above. The extensions and the gaps are labels: CAC supplies the stage-3 tier
# (Supplementary Figure S8); HFpEF / HFrEF, waist-to-hip ratio and CKD are outcomes or exposures the paper adds elsewhere; atrial
# fibrillation, peripheral artery disease and albuminuria are traits the network does not cover. Prediabetes is an HbA1c range, not a trait.
S3_COL <- "#CC79A7"                                                           # stage 3 has no core trait: its own Okabe-Ito hue (extension outline, lane tint)
LANE_COL <- c("0" = "grey50", STAGE_COL[1], STAGE_COL[2], "3" = S3_COL, STAGE_COL[3]); names(LANE_COL) <- as.character(0:4)
# A3.1f (2026-10-22): stage 1 reads 'excess or dysfunctional adiposity' (the AHA wording that carries prediabetes, reports/critic.md:77), so its lane is
# widened at the expense of stage 3, which now holds only CAC (the key chips moved out of it, below the strip).
lanes <- data.frame(stage = 0:4, x0 = c(0.00, 0.95, 2.85, 5.55, 6.75), x1 = c(0.85, 2.75, 5.45, 6.65, 9.35),
                    head = paste("Stage", 0:4),
                    desc = c("no CKM\nrisk factors", "excess or dysfunctional\nadiposity", "metabolic risk\nfactors and CKD", "subclinical\nCVD", "clinical\ncardiovascular disease"))
ext <- tibble::tribble(~label, ~stage, ~kind,
                       "waist-to-hip\nratio", 1, "extension",
                       "CKD", 2, "extension", "albuminuria", 2, "gap",
                       "CAC", 3, "extension",
                       "HFpEF / HFrEF", 4, "extension", "atrial\nfibrillation", 4, "gap", "peripheral artery\ndisease", 4, "gap")
items <- rbind(data.frame(label = core$node, stage = core$stage, kind = "core", stringsAsFactors = FALSE)[order(core$stage, tolower(core$node)), ],
               data.frame(ext))
items <- items[order(items$stage, match(items$kind, c("core", "extension", "gap"))), ]
items$lane_n <- ave(seq_len(nrow(items)), items$stage, FUN = seq_along)
ncol_of <- c(`0` = 1, `1` = 1, `2` = 3, `3` = 1, `4` = 2)                       # the stage-2 lane holds eight core traits and the stage-4 lane six boxes: several columns
items$ncol <- ncol_of[as.character(items$stage)]
items$row <- (items$lane_n - 1) %/% items$ncol
items$colx <- (items$lane_n - 1) %% items$ncol
items <- merge(items, lanes[, c("stage", "x0", "x1")], by = "stage")
items$x <- items$x0 + (items$x1 - items$x0) * ifelse(items$ncol == 1, 0.5, ifelse(items$ncol == 2, c(0.26, 0.74)[items$colx + 1], c(0.17, 0.5, 0.83)[items$colx + 1]))
Y_ITEM0 <- 56; PITCH <- 14.6                                                     # layout units are about one point
items$y <- Y_ITEM0 - PITCH * items$row - ifelse(grepl("\n", items$label), 4, 0)
# A3.1f: the key is one row of three sample boxes under the strip (like panel b's key row), not a stack inside the stage-3 lane
KEY_Y <- -9
key <- data.frame(label = c(sprintf("core trait (%d)", nrow(core)), "extension", "coverage gap"), kind = c("core", "extension", "gap"),
                  x = c(3.40, 4.65, 5.95), y = KEY_Y)
y_top <- 90
pa <- ggplot() +
  geom_rect(data = lanes, aes(xmin = x0, xmax = x1, ymin = -1, ymax = y_top - 12, fill = factor(stage)), alpha = 0.07) +
  scale_fill_manual(values = LANE_COL, guide = "none") +
  geom_text(data = lanes, aes(x = (x0 + x1) / 2, y = y_top - 1, label = head), size = ANNOT, fontface = 2, colour = "grey20", vjust = 1) +
  # A3.2 (2026-10-22): the description sits 0.5 unit higher (y_top - 11.0, was 11.5), so the descender of "adiposity" clears the BMI box below it
  # A3.7 (2026-10-23): and 1.1 units (1 pt in the PDF) higher again (y_top - 9.9): the 'i' and 'p' of "adiposity" still lost 3.2% of their ink to the BMI box's outline (V8), which F49's 5% tolerance passed
  geom_text(data = lanes, aes(x = (x0 + x1) / 2, y = y_top - 9.9, label = desc), size = ANNOT, colour = "grey35", vjust = 1, lineheight = 0.9) +
  geom_label(data = items[items$kind == "core", ], aes(x, y, label = label), fill = unname(STAGE_COL[as.character(items$stage[items$kind == "core"])]),
             size = ANNOT, fontface = 2, colour = "black", border.colour = "white", linewidth = 0.2, label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  geom_label(data = items[items$kind == "extension", ], aes(x, y, label = label), fill = "white", size = ANNOT, colour = "black",
             border.colour = unname(LANE_COL[as.character(items$stage[items$kind == "extension"])]), linewidth = 0.5, label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  geom_label(data = items[items$kind == "gap", ], aes(x, y, label = label), fill = "grey96", size = ANNOT, colour = "grey30", fontface = 3,
             border.colour = "grey45", linewidth = 0.35, linetype = "22", label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  annotate("text", x = mean(unlist(lanes[1, c("x0", "x1")])), y = Y_ITEM0, label = "no trait", size = ANNOT, colour = "grey50", fontface = 3) +
  # prediabetes is a stage-1 criterion (AHA 2026: dysfunctional adipose tissue includes prediabetes; reports/critic.md:77), so its note sits in the stage-1 lane
  annotate("text", x = mean(unlist(lanes[2, c("x0", "x1")])), y = Y_ITEM0 - PITCH * 2 - 2, label = "prediabetes (stage 1)\nis an HbA1c range,\nnot a trait", size = ANNOT,
           colour = "grey35", fontface = 3, lineheight = 0.9, hjust = 0.5, vjust = 1) +
  geom_label(data = key[key$kind == "core", ], aes(x, y, label = label), fill = "grey80", size = ANNOT, fontface = 2, colour = "black", border.colour = "white", linewidth = 0.2,
             label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  geom_label(data = key[key$kind == "extension", ], aes(x, y, label = label), fill = "white", size = ANNOT, colour = "black", border.colour = "grey30", linewidth = 0.5,
             label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  geom_label(data = key[key$kind == "gap", ], aes(x, y, label = label), fill = "grey96", size = ANNOT, colour = "grey30", fontface = 3, border.colour = "grey45", linewidth = 0.35, linetype = "22",
             label.r = unit(2, "pt"), label.padding = unit(1.5, "pt")) +
  coord_cartesian(xlim = c(-0.05, 9.40), ylim = c(KEY_Y - 5, y_top + 1), clip = "off") +
  theme_void(base_family = FONT) + theme(plot.margin = margin(4, 4, 2, 4), plot.tag = element_text(size = FS_TAG, face = "bold"))

# ---------- 1b. staged DAG (cross-stage edges): old 1a, layout engine and clearance rules unchanged ----------
# Annotation rule (2026-09-25): the node discs are stage-coloured rounded boxes sized to their 7-pt bold names. The eight stage-2 boxes
# alternate between two staggered columns in their former top-to-bottom order: in one column, boxes ~11 pt tall would overlap on the
# 9.3-pt row pitch.
# Layout fix (2026-09-25): on the evenly spaced columns (x = 0.78 / 1.22) 12 of 27 edges ran BEHIND a third box, and a separated box turns
# that into a link that is not in the data (BMI->T2D came out of LDL; TG->HF out of eGFR, which has no cross-stage edge). The positions below
# keep the columns, the order and the curves, and were found by a search over the column x's and every node's height that leaves each edge
# clear of every box it does not connect (read back from the PDF's own paths). v4.8 A3.1: the clearance is re-read from the new render's own
# paths (scratch/a31/B1/clearance.py) because the key row below the lanes lengthens this panel.
node_xy <- tibble::tribble(
  ~node,   ~x,     ~y,
  "BMI",    0,    -1.49,
  "SBP",   1.07,   5.25, "HbA1c", 0.69,  3.40, "T2D", 1.07,  0.50, "LDL", 0.69, -0.10,
  "TC",    1.07,  -3.20, "TG",    0.69, -5.86, "HDL", 0.69,  5.85, "eGFR", 1.07, -7.20,
  "CAD",    2,     3.05, "HF",    2,    -1.09, "Stroke", 2,   5.14)
stopifnot(setequal(node_xy$node, core$node))
node_xy$stage <- STAGE[node_xy$node]
# Box half-widths in points: half the 7-pt bold name (systemfonts: the metrics cairo uses) plus the padding.
.pad <- 1.5
node_xy$hw <- systemfonts::string_width(node_xy$node, family=FONT, bold=TRUE, size=7, res=720)/10/2 + .pad
ce <- edges[edges$cross == "True", ]
ce <- merge(ce, node_xy[, c("node","x","y")], by.x="exp", by.y="node")
ce <- merge(ce, node_xy[, c("node","x","y","hw")], by.x="out", by.y="node", suffixes=c("",".e"))
ce$dir <- ifelse(ce$direction == "backward", "backward", "forward")
# BMI is the map's upstream source: it sends edges and receives none (asserted from the edge file, not typed)
.bmi_out <- ce$exp == "BMI"
stopifnot(!any(ce$out == "BMI"), all(ce$dir[.bmi_out] == "forward"), nrow(ce) == 27,
          sum(.bmi_out) == max(table(ce$exp)), sum(.bmi_out) > sort(table(ce$exp), decreasing = TRUE)[2])
ce$kind <- ifelse(ce$dir == "backward", "backward",
                  ifelse(ce$exp == "BMI" & ce$out == "HF", "bmihf", ifelse(.bmi_out, "bmi", "other")))

# Round-7 C031: pull each edge back from the centre of its target node so its arrowhead is not hidden under the node.
# Annotation rule (2026-09-25): the disc-radius ellipse is replaced by the target BOX. Each edge ends where its source->target chord leaves
# the box, plus a 1.5-pt gap. The chord is taken in points: .px/.py are this layout's points per data unit (measured on the render, with
# free(pb) in the compose); .hh is the measured box half-height. Re-measure them if the canvas or the row heights change
# (scratch/a31/B1/measure_dag.py reads them from the figure PDF's own node boxes).
.px <- 131.2; .py <- 6.78; .hh <- 5.48; .gap <- 1.5   # re-measured on the A3.1f render (scratch/a31f/B2/measure_dag.py): boxes 10.96 pt tall; A3.1 had 131.2 / 6.93 / 5.48 (panel a taller, c and d shorter), v4.7 132.7 / 6.67 / 5.5
.dx <- (ce$x.e - ce$x)*.px; .dy <- (ce$y.e - ce$y)*.py
.s  <- pmin((ce$hw + .gap)/pmax(abs(.dx), 1e-9), (.hh + .gap)/pmax(abs(.dy), 1e-9))
ce$x.t <- ce$x.e - .s*(ce$x.e - ce$x)
ce$y.t <- ce$y.e - .s*(ce$y.e - ce$y)

BMI_COL <- "#0072B2"                                # BMI's out-edges (Okabe-Ito blue); BMI->HF is drawn black and heavy: distinct by lightness and width, safe under any colour-vision deficiency
n_bmi <- sum(.bmi_out); n_back <- sum(ce$dir == "backward")
n_bmi_other <- sum(ce$kind == "bmi")                 # BMI's out-edges other than BMI->HF (drawn blue); derived, never typed
stopifnot(n_bmi_other == n_bmi - sum(ce$kind == "bmihf"), sum(ce$kind == "bmihf") == 1)
KY <- -9.35                                         # the key row under the lanes
pb <- ggplot() +
  # stage lane guides (Layout fix 2026-09-25: lanes -8.25..6.8 so the re-spaced boxes sit inside them)
  annotate("rect", xmin=-0.45, xmax=0.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["1"], alpha=0.06) +
  annotate("rect", xmin= 0.55, xmax=1.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["2"], alpha=0.06) +
  annotate("rect", xmin= 1.55, xmax=2.45, ymin=-8.25, ymax=6.8, fill=STAGE_COL["4"], alpha=0.06) +
  # Final check (2026-09-25): the stage headers were 11 pt, off the 8 / 10 / 12 scale; 10 pt, like a strip.
  annotate("text", x=c(0,1,2), y=8.0, label=c("Stage 1","Stage 2","Stage 4"), size=PT(10), fontface=2, colour="grey25") +
  # forward edges: the other cross-stage edges first (thin grey), then BMI's out-edges, then BMI->HF on top
  geom_curve(data=ce[ce$kind=="other",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=0.16, linewidth=0.26, colour="grey65", alpha=0.55,
             arrow=arrow(length=unit(3.4,"pt"), type="closed")) +
  geom_curve(data=ce[ce$kind=="bmi",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=0.16, linewidth=0.42, colour=BMI_COL, alpha=0.9,
             arrow=arrow(length=unit(3.8,"pt"), type="closed")) +
  geom_curve(data=ce[ce$kind=="backward",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=-0.28, linewidth=0.7, colour=POS_COL, linetype="21",
             arrow=arrow(length=unit(4.4,"pt"), type="closed")) +
  geom_curve(data=ce[ce$kind=="bmihf",], aes(x=x, y=y, xend=x.t, yend=y.t),
             curvature=0.19, linewidth=0.95, colour="black", alpha=1,
             arrow=arrow(length=unit(4.8,"pt"), type="closed")) +
  # Annotation rule (2026-09-25): boxes around 7-pt names; the thin white border keeps an edge that passes behind a box visibly interrupted.
  geom_label(data=node_xy, aes(x=x, y=y, label=node, fill=stage), size=ANNOT, fontface=2, colour="black",
             border.colour="white", linewidth=0.2, label.r=unit(2, "pt"), label.padding=unit(.pad, "pt")) +
  scale_fill_manual(values=STAGE_COL, guide="none") +
  # key row (the legend carries the rest): line samples with their names
  annotate("segment", x=c(-0.50, 0.50, 1.42, 1.95), xend=c(-0.38, 0.62, 1.54, 2.07), y=KY, yend=KY,
           colour=c("grey65", BMI_COL, "black", POS_COL), linewidth=c(0.4, 0.5, 0.95, 0.7), linetype=c("solid", "solid", "solid", "21")) +
  annotate("text", x=c(-0.35, 0.65, 1.57, 2.10), y=KY, hjust=0, size=ANNOT, colour="black",
           label=c("other cross-stage edges", sprintf("other BMI out-edges (%d)", n_bmi_other), "BMI\u2192HF", sprintf("backward (%d)", n_back))) +
  coord_cartesian(xlim=c(-0.55,2.6), ylim=c(-9.9,7.65), clip="off") +
  theme_void(base_family=FONT) + theme(plot.margin=margin(4,4,2,4), plot.tag=element_text(size=FS_TAG, face="bold"))

# ---------- 1c. each stage mapping against its own nulls and its own attainable bounds ----------
# A3.1f (2026-10-22), V1's MAJOR finding: the red observed segment had been drawn OVER the degree-null bar at the observed value (88% of its width) and hid
# most of the P mass, so the panel read opposite to P = 0.27 / 0.48. Now: (1) the observed value is a marker above the row plus a thin line BEHIND the
# bars, so every bar stays visible; (2) the degree-null replicates at or above the observed value are shaded, and their count is ASSERTED equal to the
# summary file's deg_ge (so the shaded mass is the numerator of the printed degree-preserving P); (3) the two nulls' bars do not overlap (the degree bars
# are thin, the label bars are trimmed where a degree bar stands, and the renderer asserts that no label bar and degree bar share any x extent).
mp <- cal[cal$spec %in% c("S01", "S02", "S03"), ]
stopifnot(nrow(mp) == 3)
mp$title <- factor(mp$row_label, levels = mp$row_label)
.bin <- 0.02                                           # the label null has 186-304 distinct values: grouped into 0.02-wide bins for display
.dw <- 0.0018                                          # degree bars: 0.4 pt wide on this panel. A3.2 (2026-10-22): the width is BELOW the smallest gap between two distinct degree-null values
                                                       # (0.0020, S02), so no degree bar paints over another and the visible dark share equals deg_ge / R; asserted below
.mg <- 0.0006                                          # clear space kept between a label bar and a degree bar
.lab_gap <- 0.001                                      # white space between adjacent label bars
.trim <- function(a, b, cut) {                         # the pieces of [a, b] left after removing every [lo, hi] of `cut`
  pcs <- list(c(a, b))
  for (k in seq_len(nrow(cut))) {
    pcs <- unlist(lapply(pcs, function(p) {
      lo <- cut$lo[k]; hi <- cut$hi[k]
      if (hi <= p[1] || lo >= p[2]) return(list(p))
      o <- list()
      if (lo > p[1]) o[[length(o) + 1]] <- c(p[1], lo)
      if (hi < p[2]) o[[length(o) + 1]] <- c(hi, p[2])
      o
    }), recursive = FALSE)
  }
  pcs[vapply(pcs, function(p) p[2] - p[1] > 0.0008, logical(1))]
}
nl_lab <- list(); nl_deg <- list()
for (s in mp$spec) {
  d <- cnul[cnul$spec == s, ]; m1 <- mp[mp$spec == s, ]
  dg <- d[d$null == "degree", ]
  dg$rel <- dg$count / max(dg$count)
  dg$tail <- dg$concordance >= m1$obs_concordance - 1e-9
  dg <- dg[order(-dg$rel), ]                           # tallest first, so a shorter neighbour is drawn over the edge of a taller one and both stay visible
  # the shaded replicates ARE deg_ge of the summary file, and with the +1 of the Monte-Carlo P they give the printed degree-preserving P
  stopifnot(sum(dg$count) == m1$deg_R, sum(dg$count[dg$tail]) == m1$deg_ge, abs((m1$deg_ge + 1) / (m1$deg_R + 1) - m1$deg_P) < 1e-12)
  stopifnot(all(diff(sort(dg$concordance)) > .dw))   # no two degree bars share any x extent
  cut <- data.frame(lo = dg$concordance - .dw / 2 - .mg, hi = dg$concordance + .dw / 2 + .mg)
  lab <- d[d$null == "label", ]; lab$bin <- round(lab$concordance / .bin) * .bin
  lb <- aggregate(count ~ bin, lab, sum); lb$rel <- lb$count / max(lb$count)
  for (i in seq_len(nrow(lb))) for (p in .trim(lb$bin[i] - .bin / 2 + .lab_gap / 2, lb$bin[i] + .bin / 2 - .lab_gap / 2, cut))
    nl_lab[[length(nl_lab) + 1]] <- data.frame(spec = s, xmin = p[1], xmax = p[2], rel = lb$rel[i])
  nl_deg[[length(nl_deg) + 1]] <- data.frame(spec = s, xmin = dg$concordance - .dw / 2, xmax = dg$concordance + .dw / 2, rel = dg$rel,
                                             grp = ifelse(dg$tail, "tail", "body"))
}
nl_lab <- do.call(rbind, nl_lab); nl_deg <- do.call(rbind, nl_deg)
# no label bar shares any x extent with a degree bar of its own row (a bar the reader could not tell apart from its neighbour)
for (s in mp$spec) {
  a <- nl_lab[nl_lab$spec == s, ]; b <- nl_deg[nl_deg$spec == s, ]
  stopifnot(!any(outer(a$xmin, b$xmax, "<") & outer(a$xmax, b$xmin, ">")))
}
nl_lab <- merge(nl_lab, mp[, c("spec", "title")], by = "spec"); nl_deg <- merge(nl_deg, mp[, c("spec", "title")], by = "spec")
nl_deg$grp <- factor(nl_deg$grp, levels = c("body", "tail"))
mp$obs <- mp$obs_concordance
txt_c <- function(m) paste0(
  "<span style='color:", POS_COL, "'>observed ", m$obs_forward, "/", m$obs_cross, " = ", sprintf("%.3f", m$obs_concordance), "</span><br>",
  "<span style='color:#444444'>", rt_p(m$label_P, "label permutation *P* = ", dec = NA), "</span><br>",
  "<span style='color:#05305C'>", rt_p(m$deg_P, "degree-preserving *P* = ", dec = NA), "</span>")
mp$txt <- txt_c(mp)
DEG_BODY <- "#5FA8D6"; DEG_TAIL <- "#05305C"            # the shaded tail has the colour of the degree-preserving P printed beside it
pc <- ggplot() +
  geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey55") +
  # the observed value is the marker alone (drawn below, above the tallest bar). A3.3 (2026-10-22): the thin red segment between the top of the tallest
  # degree bar (y = 1) and the marker (y = 1.2) lay wholly inside the triangle, so nothing of it was visible; it is dropped. History: A3.2f had
  # moved it up from the baseline, where it ran behind the bars and tinted the first tail bar of each row.
  geom_rect(data = nl_lab, aes(xmin = xmin, xmax = xmax, ymin = 0, ymax = rel, fill = "Label permutation")) +
  # A3.2: the shaded tail is drawn AFTER the body bars (two layers, not one fill mapping), so nothing paints over a shaded bar
  geom_rect(data = nl_deg[nl_deg$grp == "body", ], aes(xmin = xmin, xmax = xmax, ymin = 0, ymax = rel, fill = "Degree-preserving")) +
  geom_rect(data = nl_deg[nl_deg$grp == "tail", ], aes(xmin = xmin, xmax = xmax, ymin = 0, ymax = rel, fill = "Degree-preserving, at or above observed")) +
  # the observed marker sits above the tallest bar (rel = 1) with its whole stroke clear of it
  geom_point(data = mp, aes(x = obs, y = 1.2, colour = "Observed"), shape = 25, fill = POS_COL, size = 2, stroke = 0.3) +
  geom_segment(data = mp, aes(x = C_min_dec, xend = C_max_dec, y = -0.2, yend = -0.2, colour = "Attainable range at fixed degrees"), linewidth = 0.9) +
  geom_segment(data = mp, aes(x = C_min_dec, xend = C_min_dec, y = -0.28, yend = -0.12, colour = "Attainable range at fixed degrees"), linewidth = 0.5) +
  geom_segment(data = mp, aes(x = C_max_dec, xend = C_max_dec, y = -0.28, yend = -0.12, colour = "Attainable range at fixed degrees"), linewidth = 0.5) +
  # the attainable range's two ends, printed beside the bracket (decimals of the exact fractions in the prepared file)
  geom_text(data = mp, aes(x = C_min_dec - 0.008, y = -0.2, label = sprintf("%.3f", C_min_dec)), hjust = 1, size = ANNOT, colour = "black") +
  geom_text(data = mp, aes(x = C_max_dec + 0.008, y = -0.2, label = sprintf("%.3f", C_max_dec)), hjust = 0, size = ANNOT, colour = "black") +
  facet_grid(title ~ ., switch = "y") +
  scale_fill_manual(values = c("Label permutation" = "grey80", "Degree-preserving" = DEG_BODY, "Degree-preserving, at or above observed" = DEG_TAIL), name = NULL,
                    breaks = c("Label permutation", "Degree-preserving", "Degree-preserving, at or above observed"),
                    labels = c("Label-permutation null", "Degree-preserving null", "Degree null \u2265 observed")) +
  scale_colour_manual(values = c("Observed" = POS_COL, "Attainable range at fixed degrees" = "black"), name = NULL,
                      breaks = c("Observed", "Attainable range at fixed degrees"), labels = c("Observed", "Attainable range")) +
  scale_x_continuous(breaks = c(0.25, 0.5, 0.75, 1), labels = fmt_axis) +
  scale_y_continuous(breaks = NULL) +
  coord_cartesian(xlim = c(0.08, 1.0), ylim = c(-0.48, 1.32), expand = FALSE, clip = "off") +
  guides(fill = guide_legend(order = 1), colour = guide_legend(order = 2, override.aes = list(shape = c(25, NA), linewidth = c(0, 0.8)))) +
  labs(x = "Cross-stage concordance", y = "Frequency\n(each null scaled\nto its peak)") +
  theme_ckm(legend = "bottom") + TICK8 +
  theme(strip.placement = "outside", strip.background = element_blank(),
        strip.text.y.left = element_text(angle = 0, hjust = 1, size = 8, margin = margin(0, 3, 0, 0)),
        axis.title.y = element_text(lineheight = 0.95),
        axis.line.y = element_blank(), axis.ticks.y = element_blank(), panel.spacing.y = unit(2, "pt"),
        legend.text = element_text(size = 8), legend.box.spacing = unit(2, "pt"), legend.margin = margin(0, 0, 0, 0),
        legend.key.spacing.x = unit(5, "pt"),
        # A3.6 (2026-10-23): 3 pt below the legend. With 0 the next layout region (panel d, a white background) began at the legend's box edge and painted over the descenders of
        # the g and p of "Degree-preserving null" (7.5% of their ink at 600 dpi; found by an independent check of A3.4f, at 2400 dpi). It was not a cairo text-box clip.
        plot.margin = margin(4, 2, 3, 4))

# the three-line note beside each row (observed value, the two P values) is its own panel, so that a and b keep the full width
tc <- ggplot(mp) +
  rt_text(aes(x = 0.06, y = 0.5, label = txt), hjust = 0, vjust = 0.5, size = ANNOT, lineheight = 1.05) +
  facet_grid(title ~ .) +
  scale_x_continuous(limits = c(0, 1)) + scale_y_continuous(limits = c(-0.48, 1.32)) +
  coord_cartesian(expand = FALSE, clip = "off") +
  theme_void(base_family = FONT) + theme(strip.text = element_blank(), panel.spacing.y = unit(2, "pt"), plot.margin = margin(4, 4, 0, 2))

# ---------- 1d. the 10 specifications: observed, degree-null interval, attainable bounds, node bootstrap ----------
dd <- cal
ng1 <- sum(dd$group == "Stage mapping")
n2 <- nrow(dd) - ng1
dd$yy <- c(n2 + 1.8 + rev(seq_len(ng1)), rev(seq_len(n2)))                    # S01 on top; a gap between the two groups, each with its header row
hdr <- data.frame(y = c(max(dd$yy[seq_len(ng1)]) + 1, max(dd$yy[-seq_len(ng1)]) + 1), lab = c("Stage mapping", "Edge-inclusion rule"))
# A3.1f: the edge-inclusion rows that are P thresholds are typeset through rt_p (italic P, spaces around the sign), from the threshold the preparation
# script parsed out of the specification's own label; the other row labels are words.
.thr <- !is.na(dd$thr)
stopifnot(sum(.thr) == 3, all(dd$group[.thr] == "Edge inclusion"))
dd$row_lab <- dd$row_label
dd$row_lab[.thr] <- rt_p(dd$thr[.thr], "*P* &lt; ", dec = NA)
dd$p_lab <- rt_p(dd$label_P, "", dec = NA); dd$p_deg <- rt_p(dd$deg_P, "", dec = NA)
dd$p_share <- sprintf("%.1f%%", 100 * dd$share_reproduced_by_degree)   # share of the excess over the label-null mean that the degree null reproduces
# the node bootstrap's whisker sits low in its own row (a bar at the row's centre, the whisker 0.30 row-heights below it) with end ticks; a degenerate
# interval (lo = hi, specification S09: it has no backward edge, so every resample is fully concordant) is drawn as a heavier single tick, never omitted
NB_DY <- 0.30
dd$nb_y <- dd$yy - NB_DY
.degen <- dd$nodeboot_strat_hi - dd$nodeboot_strat_lo < 1e-9
stopifnot(sum(.degen) >= 1, all(dd$nodeboot_strat_lo <= dd$nodeboot_strat_hi))
NB <- "Node bootstrap, 95% interval"
DEG_COL <- "#0072B2"                                  # the degree-preserving null's 95% interval (panel c uses a lighter body and the P-text colour for its tail)
pd <- ggplot(dd) +
  geom_segment(aes(x = C_min_dec, xend = C_max_dec, y = yy, yend = yy, colour = "Attainable range at fixed degrees"), linewidth = 2.6, lineend = "butt") +
  geom_segment(aes(x = deg_q025, xend = deg_q975, y = yy, yend = yy, colour = "Degree-preserving null, 95% interval"), linewidth = 1.0, lineend = "butt") +
  geom_segment(aes(x = nodeboot_strat_lo, xend = nodeboot_strat_hi, y = nb_y, yend = nb_y, colour = NB), linewidth = 0.4) +
  geom_segment(aes(x = nodeboot_strat_lo, xend = nodeboot_strat_lo, y = nb_y - 0.13, yend = nb_y + 0.13, colour = NB), linewidth = 0.4) +
  geom_segment(aes(x = nodeboot_strat_hi, xend = nodeboot_strat_hi, y = nb_y - 0.13, yend = nb_y + 0.13, colour = NB), linewidth = 0.4) +
  geom_segment(data = dd[.degen, ], aes(x = nodeboot_strat_lo, xend = nodeboot_strat_lo, y = nb_y - 0.2, yend = nb_y + 0.2, colour = NB), linewidth = 1.0) +
  # A4f (C-15): an OPEN diamond. The filled one (shape 18) covered the upper end of the degree-null interval, which lies within 0.005 of the observed value in 8 of the 10 rows.
  geom_point(aes(x = obs_concordance, y = yy, colour = "Observed"), shape = 5, size = 2.3, stroke = 0.6) +
  geom_text(data = hdr, aes(x = 0.645, y = y, label = lab), hjust = 0, vjust = 0.5, size = ANNOT, fontface = 2, colour = "grey25") +
  scale_colour_manual(values = c("Observed" = POS_COL, "Degree-preserving null, 95% interval" = DEG_COL,
                                 "Attainable range at fixed degrees" = "grey78", "Node bootstrap, 95% interval" = "black"), name = NULL,
                      breaks = c("Observed", "Degree-preserving null, 95% interval", "Attainable range at fixed degrees", "Node bootstrap, 95% interval")) +
  scale_y_continuous(breaks = dd$yy, labels = dd$row_lab, expand = expansion(add = 0.5)) +
  scale_x_continuous(breaks = c(0.7, 0.8, 0.9, 1.0), labels = fmt_axis) +
  coord_cartesian(xlim = c(0.64, 1.015), ylim = c(0.4, 13.3), expand = FALSE, clip = "off") +
  guides(colour = guide_legend(nrow = 2, byrow = TRUE, override.aes = list(shape = c(5, NA, NA, NA), linewidth = c(NA, 1.0, 2.6, 0.4)))) +
  labs(x = "Cross-stage concordance", y = NULL) +
  theme_ckm(legend = "bottom") + TICK8 +
  theme(axis.text.y = ggtext::element_markdown(size = 8),
        legend.text = element_text(size = 8), legend.box.spacing = unit(2, "pt"), legend.margin = margin(0, 0, 0, 0),
        legend.key.spacing.y = unit(1, "pt"), legend.key.spacing.x = unit(5, "pt"), plot.margin = margin(30, 2, 0, 4))

td <- ggplot(dd) +
  rt_text(aes(x = 0, y = yy, label = p_lab), hjust = 0, vjust = 0.5, size = ANNOT) +
  rt_text(aes(x = 0.34, y = yy, label = p_deg), hjust = 0, vjust = 0.5, size = ANNOT) +
  geom_text(aes(x = 0.65, y = yy, label = p_share), hjust = 0, vjust = 0.5, size = ANNOT) +
  annotate("richtext", x = 0, y = 13.4, label = "label<br>permutation<br>*P*", hjust = 0, vjust = 0, size = ANNOT, lineheight = 0.95, fill = NA, label.colour = NA,
           label.padding = unit(0, "pt"), label.r = unit(0, "pt")) +
  annotate("text", x = 0.65, y = 13.4, label = "share of excess\nreproduced\nby degree", hjust = 0, vjust = 0, size = ANNOT, lineheight = 0.95) +
  annotate("richtext", x = 0.34, y = 13.4, label = "degree-<br>preserving<br>*P*", hjust = 0, vjust = 0, size = ANNOT, lineheight = 0.95, fill = NA, label.colour = NA,
           label.padding = unit(0, "pt"), label.r = unit(0, "pt")) +
  coord_cartesian(xlim = c(0, 1), ylim = c(0.4, 13.3), expand = FALSE, clip = "off") +
  theme_void(base_family = FONT) + theme(plot.margin = margin(30, 4, 0, 2))

# ---------- compose ----------
# a and b are axis-less and use the gutter the panels below keep for their y axes (free(side="lr")); c and d stack in one column, so patchwork aligns
# their plotting areas (c's row titles and d's trait labels share one gutter).
row_c <- (pc + labs(tag = "c") | tc) + plot_layout(widths = c(1, 0.70))
row_d <- (pd + labs(tag = "d") | td) + plot_layout(widths = c(1, 0.70))
fig1 <- free(pa + labs(tag = "a"), side="lr") / free(pb + labs(tag = "b"), side="lr") / row_c / row_d +
  plot_layout(heights=c(0.84, 1.08, 0.72, 0.96)) +
  plot_annotation(theme=theme(plot.tag=element_text(size=FS_TAG, face="bold")))   # the panel letters are set per plot (labs(tag)): c and d are each a plot beside a text panel
save_fig(fig1, "Figure1", 170, 224)
