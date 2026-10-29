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
# Figure 4 -- BMI and heart failure in East Asian populations.
# v4.8 A3.4 (2026-10-23), the approved plan (V4.8_REVISION_PLAN_v2.md, section 5, Figure 4). Panels:
#   a conditional BMI -> HF odds ratios, one row per adjustment set with its sources: East Asian block (prespecified primary, zero overlap, KoGES on its own scale),
#     the European estimate, and a SEPARATE grey block of earlier European estimates (Lumbers 2020 preprint, Shah 2020, Mordi 2021), each with its own adjustment and BMI scale
#   b univariable BMI -> HF in three East Asian designs, two earlier East Asian estimates drawn as direction only (their BMI unit is not stated), and the
#     zero-overlap HF-edge contrast: BMI's ratio to Europe against the joint slope of the seven other HF edges and against CAD -> HF calibrated by CAD -> CAD
#   c SBP -> CKD per SD in Taiwan against Zheng 2022's Biobank Japan arm, Clarke 2023 (rescaled from its per-10-mmHg hazard ratio) and Europe
#   d dependence-robust portability (old 4f; content unchanged)
# The old 4a (staging concordance by cohort), 4b (each cohort's null) and 4c (EUR-EAS effect scatter) moved to Supplementary Figure S10 (suppfig10.R); the old 4d (forward-cascade
# edges in four designs) and 4e (kidney edges in four designs, with the interaction tests) are in Supplementary Tables S6, S7, S19 and S13b (the old-to-new map is in
# v4.8_planning/reports/a34_b6_build.md).
# EVERY plotted value is read from the files figures/prep_fig4.py prepares from the canonical sources (CANONICAL_FACTS v48 Q1, Q3, Q4, Q5, Q8, Q9 and the full-precision result
# files), asserted there at full precision; nothing is typed here except row labels and the words of the figure. The interval guard (prep_fig2.py --guard-pdf) runs at the end.
source(file.path(P4_BASE, "figures", "fig_setup.R"))
TICK8 <- theme(axis.text = element_text(size = 8))
D  <- file.path(FIG, "data")
rdu <- function(f) read.csv(file.path(D, f), stringsAsFactors = FALSE, fileEncoding = "UTF-8")
fa <- rdu("fig4_a_conditional.csv"); fb <- rdu("fig4_b_univariable.csv"); fx <- rdu("fig4_b_contrast.csv")
fc <- rdu("fig4_c_sbp_ckd.csv");     fd <- rdu("fig4_d_portability.csv"); mt <- rdu("fig4_portability_meta.csv")
stopifnot(nrow(fa) == 7, nrow(fb) == 5, nrow(fx) == 3, nrow(fc) == 5, nrow(fd) == 2)

GREY_TXT <- "#555555"
ORDER_COL <- c(BBJ = unname(COHORT_COL["BBJ"]), KoGES = unname(COHORT_COL["KoGES"]), EUR = unname(COHORT_COL["EUR"]), TPMI = unname(COHORT_COL["TPMI"]),
               "BBJ\u2192TPMI" = "#333333", comparator = "grey45", prior = "grey45")
ORDER_SHP <- c(BBJ = 22, KoGES = 25, EUR = 21, TPMI = 24, "BBJ\u2192TPMI" = 23, comparator = 23, prior = 23)
ORBREAKS  <- function(v) log(v)
two <- function(l1, l2, bold1 = TRUE) paste0(if (bold1) "<b>" else "", l1, if (bold1) "</b>" else "", "<br><span style='color:", GREY_TXT, "'>", l2, "</span>")

# ---------------------------------------------------------------- 4a. conditional estimates, one row per adjustment set
# y positions, top to bottom: header, three East Asian rows, header, the European row, header, three comparators
ya <- c(EAS_primary = 10.6, EAS_zero = 9.3, KoGES = 8.0, EUR = 5.5, Lumbers = 3.2, Shah = 1.9, Mordi = 0.6)
HDR <- c(EAS = 11.9, EUR = 6.75, CMP = 4.5)
stopifnot(setequal(names(ya), fa$key))
fa$y <- ya[fa$key]
fa$grp <- ifelse(fa$kind == "comparator", "comparator", fa$cohort)
fa$grp[fa$key == "EAS_zero"] <- "BBJ\u2192TPMI"   # A4f (C-14): one marker and colour per design; the zero-overlap design is the black diamond of 4b (left) and 4c
fa$lab <- two(fa$label1, fa$label2)
XL <- -2.5; XT <- XL + 0.03; XR <- 0.93; XEND <- 1.55
pa <- ggplot(fa, aes(b, y)) +
  annotate("rect", xmin = XL, xmax = XEND, ymin = -0.2, ymax = 4.85, fill = "grey93") +                            # the comparator block: visibly separate
  annotate("segment", x = XL, xend = XEND, y = 7.2, yend = 7.2, colour = "grey70", linewidth = 0.25) +
  annotate("segment", x = 0, xend = 0, y = c(7.5, 5.0, -0.1), yend = c(11.4, 6.3, 4.1), linetype = "dashed", linewidth = 0.35, colour = "grey45") +   # OR 1, drawn only where rows are, so no header is struck through
  geom_errorbar(aes(xmin = lo, xmax = hi, colour = grp), width = 0, linewidth = 0.55, orientation = "y") +
  geom_point(aes(colour = grp, shape = grp, fill = grp), size = 2.2, stroke = 0.4) +
  rt_text(aes(x = XT, label = lab), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  rt_text(aes(x = XR, label = paste0("<b>", or_txt, "</b>")), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black", data = fa[fa$kind == "own", ]) +
  rt_text(aes(x = XR, label = or_txt), hjust = 0, vjust = 0.5, size = ANNOT, colour = GREY_TXT, data = fa[fa$kind == "comparator", ]) +
  annotate("text", x = XT, y = HDR[["EAS"]], label = "East Asian: outcome TPMI heart failure", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XT, y = HDR[["EUR"]], label = "European: outcome HERMES heart failure", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XT, y = HDR[["CMP"]], label = "Earlier European estimates, as published (grey): own adjustment set and own BMI scale each", hjust = 0, fontface = 2, size = ANNOT, colour = GREY_TXT) +
  annotate("text", x = XR, y = HDR[["EAS"]], label = "OR per SD (95% CI)", hjust = 0, size = ANNOT, colour = GREY_TXT) +
  scale_colour_manual(values = ORDER_COL, guide = "none") + scale_fill_manual(values = ORDER_COL, guide = "none") + scale_shape_manual(values = ORDER_SHP, guide = "none") +
  scale_x_continuous(breaks = ORBREAKS(c(1, 1.5, 2)), labels = c("1.0", "1.5", "2.0")) +
  scale_y_continuous(limits = c(-0.4, 12.4), expand = c(0, 0), breaks = NULL) +
  coord_cartesian(xlim = c(XL, XEND), clip = "off") + guides(x = guide_axis(cap = "both")) +
  labs(x = "Odds ratio of heart failure per SD of BMI, conditional", y = NULL) +
  theme_ckm() + theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
                      axis.title.x = element_text(hjust = (0.35 - XL) / (XEND - XL)), plot.margin = margin(10, 4, 2, 2)) + TICK8

# ---------------------------------------------------------------- 4b. univariable designs, earlier East Asian estimates (direction only) and the zero-overlap HF-edge contrast
fb$key <- c("BBJ", "TPMI", "BBJ\u2192TPMI", "prior", "prior")
yb <- c(8.0, 7.0, 6.0, 3.9, 2.9)
fb$y <- yb
fb$note <- c("within cohort", "within cohort", "zero overlap", "BMI unit not stated, positive", "BMI unit not stated, positive")   # A4f (C-14): the positive direction is said in words
fb$lab <- two(sub(", zero overlap", "", fb$row), fb$note)
pb1_pt <- fb[fb$kind == "per_sd", ]; pb1_pr <- fb[fb$kind == "direction_only", ]
XLB <- -1.2; XTB <- XLB + 0.03; XRB <- 0.93; XENDB <- 1.72
pb1 <- ggplot(pb1_pt, aes(b, y)) +
  annotate("segment", x = 0, xend = 0, y = 5.5, yend = 8.6, linetype = "dashed", linewidth = 0.35, colour = "grey45") +
  geom_errorbar(aes(xmin = lo, xmax = hi, colour = key), width = 0, linewidth = 0.55, orientation = "y") +
  geom_point(aes(colour = key, shape = key, fill = key), size = 2.2, stroke = 0.4) +
  rt_text(data = fb, aes(x = XTB, y = y, label = lab), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black", inherit.aes = FALSE) +
  rt_text(data = pb1_pt, aes(x = XRB, label = paste0("<b>", or_txt, "</b>")), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  # A4f (C-14): the two direction-only arrows are removed: drawn between the numeric OR ticks they read as a magnitude. Their direction is said in the row label ('positive'), their OR as published beside it.
  rt_annot(x = XRB, y = pb1_pr$y, label = pb1_pr$or_txt, hjust = 0, vjust = 0.5, size = ANNOT, colour = GREY_TXT) +
  annotate("text", x = XTB, y = 9.1, label = "Univariable BMI \u2192 HF", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XRB, y = 9.1, label = "OR per SD (95% CI)", hjust = 0, size = ANNOT, colour = GREY_TXT) +
  annotate("text", x = XTB, y = 4.95, label = "Earlier East Asian: direction only", hjust = 0, fontface = 2, size = ANNOT, colour = GREY_TXT) +
  annotate("text", x = XRB, y = 4.95, label = "OR as published\n(unit not stated)", hjust = 0, vjust = 0.5, lineheight = 0.9, size = ANNOT, colour = GREY_TXT) +   # A3.4f: its own value header; the per-SD header above does not apply
  scale_colour_manual(values = ORDER_COL, guide = "none") + scale_fill_manual(values = ORDER_COL, guide = "none") + scale_shape_manual(values = ORDER_SHP, guide = "none") +
  scale_x_continuous(breaks = ORBREAKS(c(1, 1.5, 2)), labels = c("1.0", "1.5", "2.0")) +
  scale_y_continuous(limits = c(2.2, 9.7), expand = c(0, 0), breaks = NULL) +
  coord_cartesian(xlim = c(XLB, XENDB), clip = "off") + guides(x = guide_axis(cap = "both")) +
  labs(x = "Odds ratio per SD of BMI", y = NULL) +
  theme_ckm() + theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
                      axis.title.x = element_text(hjust = (0.35 - XLB) / (XENDB - XLB)), plot.margin = margin(10, 2, 2, 2)) + TICK8

fx$key <- fx$kind
fx$y <- c(3.0, 1.9, 0.8)
fx$lab <- c("BMI \u2192 HF", "Seven other HF edges", "CAD \u2192 HF, calibrated")
fx$sub <- c("per European estimate", "joint slope; BMI above it", "BMI not above it")
fx$val <- fmt_minus(sprintf("%.2f (%.2f to %.2f)", fx$b, fx$lo, fx$hi))   # A4f (C-14): 'to', so a negative lower limit does not read as a dash
fx$ptxt <- c("", rt_p(fx$p[2], "*P* = ", dec = NA, sig = 2), rt_p(fx$p[3], "*P* = ", dec = NA, sig = 2))
XLX <- -2.0; XRX <- 1.5; XENDX <- 2.75
pb2 <- ggplot(fx, aes(b, y, colour = key)) +
  annotate("rect", xmin = fx$lo[2], xmax = fx$hi[2], ymin = 0.2, ymax = 3.65, fill = "grey90") +             # the seven-edge slope's interval, behind every row
  annotate("segment", x = fx$b[2], xend = fx$b[2], y = 0.2, yend = 3.65, linewidth = 0.3, colour = "grey55") +
  # A4f (C-14, D11): the band and its line are named in the panel (the legend has no word room), and a dotted line marks a ratio of 1 (East Asian = European)
  annotate("segment", x = 1, xend = 1, y = 0.2, yend = 3.65, linetype = "dotted", linewidth = 0.35, colour = "grey45") +
  annotate("text", x = fx$lo[2] - 0.05, y = -0.12, label = "grey band: seven-edge slope, 95% CI", hjust = 0, vjust = 0.5, size = ANNOT, colour = GREY_TXT) +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.55, orientation = "y") +
  geom_point(aes(shape = key, fill = key), size = 2.2, stroke = 0.4) +
  rt_text(aes(x = XLX + 0.03, label = two(lab, sub)), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  rt_text(aes(x = XRX, label = paste0("<b>", val, "</b>", ifelse(ptxt == "", "", paste0("<br><span style='color:", GREY_TXT, "'>", ptxt, "</span>")))), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  annotate("text", x = XLX + 0.03, y = 4.25, label = "Zero-overlap HF-edge contrast (post hoc)", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XRX, y = 4.25, label = "Ratio (95% CI)", hjust = 0, size = ANNOT, colour = GREY_TXT) +
  scale_colour_manual(values = c(bmi = "#333333", slope = "grey50", cad = "grey62"), guide = "none") +
  scale_fill_manual(values = c(bmi = "#333333", slope = "grey50", cad = "grey62"), guide = "none") +
  scale_shape_manual(values = c(bmi = 23, slope = 23, cad = 23), guide = "none") +                       # A4f (C-14): bmi = the zero-overlap design's marker (black diamond) as in 4a, 4b-left and 4c
  # A5.1 (2026-10-25, V10 residue): the axis line runs to the data range (the intervals reach -0.05 and 1.31; the old breaks 0, 0.5, 1 ended the line at 1.0, under the whiskers' ends)
  scale_x_continuous(breaks = c(-0.5, 0, 0.5, 1, 1.5)) +
  scale_y_continuous(limits = c(-0.5, 4.7), expand = c(0, 0), breaks = NULL) +
  coord_cartesian(xlim = c(XLX, XENDX), clip = "off") + guides(x = guide_axis(cap = "both")) +
  labs(x = "East Asian \u00f7 European estimate", y = NULL) +
  theme_ckm() + theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
                      axis.title.x = element_text(hjust = (0.45 - XLX) / (XENDX - XLX)), plot.margin = margin(10, 2, 2, 2)) + TICK8

# ---------------------------------------------------------------- 4c. SBP -> CKD per SD
yc <- c(EAS_zero = 6.0, Zheng_BBJ = 5.0, Clarke_CKB = 4.0, EUR_ours = 1.75, EUR_Zheng_B = 0.75)
fc$y <- yc[fc$key]
fc$grp <- c(EAS_zero = "BBJ\u2192TPMI", Zheng_BBJ = "comparator", Clarke_CKB = "comparator", EUR_ours = "EUR", EUR_Zheng_B = "EURopen")[fc$key]
fc$measure_txt <- ifelse(fc$measure == "HR", "HR", "OR")
fc$lab <- two(sub(", this study (CKDGen)", ", this study", fc$label, fixed = TRUE), paste0(fc$measure_txt, " ", fc$unit))
XLC <- -1.75; XRC <- 0.70; XENDC <- 1.3
.or1 <- do.call(rbind, lapply(split(fc$y, fc$block), function(y) data.frame(y0 = min(y) - 0.45, y1 = max(y) + 0.45)))   # one OR = 1 segment per block, 0.45 beyond its first and last row
stopifnot(nrow(.or1) == 2, all(vapply(fc$y, function(y) any(.or1$y0 < y & y < .or1$y1), logical(1))))
pc <- ggplot(fc, aes(b, y)) +
  annotate("segment", x = 0, xend = 0, y = .or1$y0, yend = .or1$y1, linetype = "dashed", linewidth = 0.35, colour = "grey45") +   # A3.4f: derived from the rows of each block, so it crosses every row (the literal 4.4-6.5 stopped above the Clarke row)
  geom_errorbar(aes(xmin = lo, xmax = hi, colour = grp), width = 0, linewidth = 0.55, orientation = "y") +
  geom_point(aes(colour = grp, shape = grp, fill = grp), size = 2.2, stroke = 0.5) +
  rt_text(aes(x = XLC + 0.03, label = lab), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  rt_text(aes(x = XRC, label = paste0("<b>", or_txt, "</b>")), hjust = 0, vjust = 0.5, size = ANNOT, colour = "black") +
  annotate("text", x = XLC + 0.03, y = 6.85, label = "East Asian", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XLC + 0.03, y = 2.75, label = "European (CKDGen)", hjust = 0, fontface = 2, size = ANNOT, colour = "black") +
  annotate("text", x = XRC, y = 6.85, label = "95% CI", hjust = 0, size = ANNOT, colour = GREY_TXT) +
  annotate("segment", x = XLC, xend = XENDC, y = 3.2, yend = 3.2, colour = "grey70", linewidth = 0.25) +
  scale_colour_manual(values = c(ORDER_COL, EURopen = unname(COHORT_COL["EUR"])), guide = "none") +
  scale_fill_manual(values = c(ORDER_COL, EURopen = "white"), guide = "none") +
  scale_shape_manual(values = c(ORDER_SHP, EURopen = 21), guide = "none") +
  scale_x_continuous(breaks = ORBREAKS(c(1, 1.5)), labels = c("1.0", "1.5")) +
  scale_y_continuous(limits = c(0.3, 7.4), expand = c(0, 0), breaks = NULL) +
  coord_cartesian(xlim = c(XLC, XENDC), clip = "off") + guides(x = guide_axis(cap = "both")) +
  labs(x = "SBP \u2192 CKD, ratio per SD (OR or HR)", y = NULL) +
  theme_ckm() + theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
                      axis.title.x = element_text(hjust = (0.25 - XLC) / (XENDC - XLC)), plot.margin = margin(10, 2, 2, 2)) + TICK8

# ---------------------------------------------------------------- 4d. H3 dependence-robust portability (the old 4f)
gm <- function(k) mt$value[mt$stat == k]
sg <- fd
# 2026-07-25: the NODE-level (dependence-robust) interval is the PRIMARY portability result and the edge-level one is secondary, because resampling edges independently is
# anticonservative when edges share nodes. The hierarchy is made visible in the panel. verdict is read from the prepared file, whose block names are the raw ones.
stopifnot(setequal(sg$block, c("Node-level", "Edge-level")))
sg$estimate <- as.numeric(sg$estimate); sg$lo <- as.numeric(sg$lo); sg$hi <- as.numeric(sg$hi)
sg$block <- factor(ifelse(sg$block == "Node-level", "Node-level\n(primary)", "Edge-level\n(secondary)"), levels = c("Edge-level\n(secondary)", "Node-level\n(primary)"))
stopifnot(nlevels(sg$block) == 2, !any(is.na(sg$block)))
D_ANNOT_Y <- 0.47
pd <- ggplot(sg, aes(estimate, block, colour = verdict)) +
  annotate("rect", xmin = -Inf, xmax = 0.5, ymin = -Inf, ymax = Inf, fill = "grey94") +
  geom_vline(xintercept = 0.5, linetype = "dashed", linewidth = 0.4, colour = "grey45") +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.7, orientation = "y") +
  geom_point(size = 2.8) +
  geom_text(aes(label = fmt_minus(sprintf("[%.2f, %.2f]", lo, hi))), vjust = -1.25, size = ANNOT, colour = "black") +
  geom_text(aes(label = verdict), vjust = 2.1, size = ANNOT, colour = "grey35") +
  annotate("text", x = 0.5, y = 2.62, label = "chance", size = ANNOT, colour = "grey45", hjust = 1.08, vjust = 0) +
  # A4f (C-01): the sign-flip P is the one-sided binomial of independent edges, so it belongs to the EDGE-level (secondary) row, not above the primary node-block interval, and says so.
  rt_annot(x = 1.052, y = D_ANNOT_Y, hjust = 1, vjust = 1, size = ANNOT, colour = "grey35",
           label = paste0(sprintf("%d/%d edges concordant", gm("k_concordant"), gm("n_tested")), "<br>", rt_p(gm("perm_p"), "sign-flip *P* = ", dec = NA, sig = 2), "<br>assumes independent edges")) +
  scale_colour_manual(values = c("excludes chance" = "#2E7D32", "includes chance" = POS_COL), guide = "none") +
  scale_x_continuous(breaks = seq(0.4, 1.0, 0.2)) +
  coord_cartesian(xlim = c(0.38, 1.02), ylim = c(-0.3, 2.85), clip = "off") +
  labs(x = "Edge sign concordance (95% CI)", y = NULL) +
  theme_ckm() + theme(axis.text.y = element_text(face = 2))

# ---------------------------------------------------------------- assemble
row_b <- ((pb1 + labs(tag = "b")) | pb2) + plot_layout(widths = c(0.95, 1))
row_cd <- ((pc + labs(tag = "c")) | (pd + labs(tag = "d"))) + plot_layout(widths = c(1.9, 1))
fig4 <- (pa + labs(tag = "a")) / row_b / row_cd +
  plot_layout(heights = c(1.12, 0.78, 0.80)) +
  plot_annotation(theme = theme(plot.tag = element_text(size = FS_TAG, face = "bold")))
save_fig(fig4, "Figure4", 170, 222)
# ---------------------------------------------------------------- guard: no interval hidden under its marker
# prep_fig2.py --guard-pdf reads the rendered PDF's vector layer and fails if any horizontal interval is less than 1 pt wider than the marker drawn on it, or if it finds
# fewer interval-and-marker pairs than the figure draws (a blind reader). Figure 4 draws FOUR_MIN_FOUND pairs at least.
FOUR_MIN_FOUND <- 20   # A4f (C-14): 22 before the two direction-only arrows (each read as an interval-and-marker pair) were removed; 7 + 3 + 3 + 5 + 2 = 20 drawn intervals
.py_exe <- Sys.which("python")
if (!nzchar(.py_exe)) stop("interval guard: python not found on the PATH")
.g <- suppressWarnings(system2(.py_exe, c("-X", "utf8", shQuote(file.path(FIG, "prep_fig2.py")), "--guard-pdf", shQuote(file.path(FIG, "Figure4.pdf")), "--min-found", FOUR_MIN_FOUND), stdout = TRUE, stderr = TRUE))
cat(.g, sep = "\n")
if (!is.null(attr(.g, "status")) && attr(.g, "status") != 0) stop("interval guard FAILED: an interval is hidden under its marker (see the lines above)")
