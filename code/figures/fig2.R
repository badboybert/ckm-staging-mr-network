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
# Figure 2 -- BMI and heart failure beyond coronary disease.
# v4.8 A3.2 (2026-10-22), the approved plan (V4.8_REVISION_PLAN_v2.md, section 5, Figure 2). Panels:
#   a working model: BMI's stage-2 targets (Figure 1b) and its HF association, attributed to CAD and not attributed to CAD in this model
#   b total, conditional (BMI, T2D and CAD jointly) and CAD-attributed components of the BMI and T2D -> HF association (log-odds)
#   c CAD share of BMI's HF association: Monte-Carlo interval and the covariance envelope (T2D: no share)
#   d outcome sources (HERMES 2025, HERMES 2020 without UK Biobank, FinnGen R12): BMI's conditional OR and CAD share
#   e exploratory subtype-specific CAD shares (all-aetiology HFpEF and HFrEF; mixed-ancestry outcomes; two-step univariable)
#   f estimator agreement (MVMR-IVW, MVMR-Egger, Q-minimisation with its corrected bootstrap interval) and conditional F: as fitted (gencov = 0)
#     and under the estimated null-SNP correlation (condF_v48.csv covariance 'est')
# A3.2f (2026-10-22): 2a BMI->CAD arrow clear of the HbA1c and HDL boxes; 2b the CAD-attributed interval is a bar with a thin tick (no marker wider than
#   the interval); 2c label clear of the y axis; 2e row label carries the unit of the difference; 2f second F column = F under estimated sample overlap;
#   a guard (end of file) asserts every plotted interval is at least 1 pt wider than the marker drawn on it, from the panels' MEASURED widths.
# Panels a-d and f are European; e is the exception. EVERY plotted value is read from the files figures/prep_fig2.py prepares from the canonical
# sources (CANONICAL_FACTS v48 Q1, Q2, Q6 and the full-precision result files), asserted there at full precision; nothing is typed here except
# row labels and the words of the schematic. The old direct-effect forest (CAD, HF and stroke rows), the conditional-F bars, the T2D proportion
# panel and the direction-only subtype panel moved to Supplementary Tables S3, S3b, S12 and S17 (see PLAN/reports/a32_b3_build.md for the map).
source(file.path(P4_BASE, "figures", "fig_setup.R"))
TICK8 <- theme(axis.text = element_text(size = 8))
D  <- file.path(FIG, "data")
rdu <- function(f) read.csv(file.path(D, f), stringsAsFactors = FALSE, fileEncoding = "UTF-8")
edges <- rdu("fig1_edges.csv")
bc <- rdu("fig2_b_components.csv"); cs <- rdu("fig2_c_share.csv"); ds <- rdu("fig2_d_sources.csv")
es <- rdu("fig2_e_subtype.csv");    fe <- rdu("fig2_f_estimators.csv")
stopifnot(nrow(cs) == 1, nrow(bc) == 6, nrow(ds) == 3, nrow(es) == 3, nrow(fe) == 15)

COMP_COL <- c("Total" = "grey35", "Conditional" = POS_COL, "Attributed to CAD" = "#0072B2")   # one colour per component, in a and b
# A4f (C-16): neutral subtype colours. The old pair (red, blue) were the colours of 'conditional / not attributed to CAD' (red) and 'attributed to CAD' (blue) in panels a-d, so one colour meant two things.
HCOL     <- c(HFpEF = "#7B3294", HFrEF = "#00796B")                                            # subtype colours as in the old subtype panel
pct_att <- sprintf("%.0f%%", cs$point); pct_not <- sprintf("%.0f%%", 100 - cs$point)          # 20% and 80%, from Q2

# ---------------------------------------------------------------- 2a. working model
# BMI's stage-2 targets are READ from the Figure 1 edge file (the data-supported edges only; no BMI->LDL / BMI->SBP segment).
tg <- edges$out[edges$exp == "BMI" & edges$stage_to == 2]
stopifnot(setequal(tg, c("T2D", "HbA1c", "HDL", "TG")))
tg <- c("T2D", "HbA1c", "HDL", "TG")
nd <- data.frame(node = c("BMI", tg, "CAD", "HF"),
                 x = c(0, rep(1.35, 4), 2.95, 4.25), y = c(0, 1.65, 0.62, -0.62, -1.65, 0, 0),
                 st = c("1", rep("2", 4), "4", "4"), stringsAsFactors = FALSE)
nd$col <- STAGE_COL[nd$st]
.pad <- 1.5
nd$hw <- vapply(nd$node, function(s) max(systemfonts::string_width(s, family = FONT, bold = TRUE, size = 7, res = 720)) / 10, numeric(1)) / 2 + .pad
.px <- 91; .py <- 25; .hh <- 5.5; .gap <- 3                    # this layout's points per data unit (re-measured on the render) and half-height of a one-line box
trim <- function(i, j) {                                           # a segment from node i to node j, pulled back to each box's edge plus a gap
  dx <- (nd$x[j] - nd$x[i]) * .px; dy <- (nd$y[j] - nd$y[i]) * .py
  s_to   <- min((nd$hw[j] + .gap) / max(abs(dx), 1e-9), (.hh + .gap) / max(abs(dy), 1e-9))
  s_from <- min((nd$hw[i] + .gap) / max(abs(dx), 1e-9), (.hh + .gap) / max(abs(dy), 1e-9))
  data.frame(x = nd$x[i] + s_from * (nd$x[j] - nd$x[i]), y = nd$y[i] + s_from * (nd$y[j] - nd$y[i]),
             xe = nd$x[j] - s_to * (nd$x[j] - nd$x[i]), ye = nd$y[j] - s_to * (nd$y[j] - nd$y[i]))
}
s2 <- do.call(rbind, lapply(2:5, function(j) trim(1, j)))
r1 <- trim(1, 6); r2 <- trim(6, 7); rd_ <- trim(1, 7)
pa <- ggplot() +
  geom_segment(data = s2, aes(x = x, y = y, xend = xe, yend = ye), linewidth = 0.4, colour = "grey55", arrow = arrow(length = unit(4, "pt"), type = "closed")) +
  geom_segment(data = r1, aes(x = x, y = y, xend = xe, yend = ye), linewidth = 1.1, colour = COMP_COL[["Attributed to CAD"]], arrow = arrow(length = unit(5, "pt"), type = "closed")) +
  geom_segment(data = r2, aes(x = x, y = y, xend = xe, yend = ye), linewidth = 1.1, colour = COMP_COL[["Attributed to CAD"]], arrow = arrow(length = unit(5, "pt"), type = "closed")) +
  geom_curve(data = rd_, aes(x = x, y = y, xend = xe, yend = ye), curvature = -0.30, linewidth = 1.1, colour = COMP_COL[["Conditional"]],
             arrow = arrow(length = unit(5, "pt"), type = "closed")) +
  geom_label(data = nd, aes(x, y, label = node), fill = nd$col, size = ANNOT, fontface = 2, colour = "black",
             border.colour = "white", linewidth = 0.2, label.r = unit(2, "pt"), label.padding = unit(.pad, "pt")) +
  # the two components of BMI's HF association, named where their arrows run (the percentages are Q2's point, 100 - Q2's point)
  annotate("richtext", x = 2.05, y = 2.28, label = sprintf("<b>BMI \u2192 HF not attributed to CAD in this model: about %s</b>", pct_not), colour = COMP_COL[["Conditional"]],
           size = ANNOT, fill = "white", label.colour = NA, label.padding = unit(1, "pt")) +
  annotate("richtext", x = 2.17, y = -0.46, label = sprintf("<b>attributed to CAD: about %s</b>", pct_att), colour = COMP_COL[["Attributed to CAD"]],
           size = ANNOT, fill = "white", label.colour = NA, label.padding = unit(1, "pt")) +
  annotate("text", x = 1.35, y = -2.25, label = "BMI's stage-2 targets", colour = "grey35", size = ANNOT) +
  coord_cartesian(xlim = c(-0.45, 4.7), ylim = c(-2.45, 2.8), clip = "off") +
  theme_void(base_family = FONT) + theme(plot.margin = margin(4, 6, 6, 6), plot.tag = element_text(size = FS_TAG, face = "bold"))

# ---------------------------------------------------------------- 2b. total, conditional and CAD-attributed components
bc$component <- factor(bc$component, levels = c("Attributed to CAD", "Conditional", "Total"))
bc$exposure <- factor(bc$exposure, levels = c("BMI", "T2D"))
bc$orx <- ifelse(bc$exposure == "BMI", sprintf("%.2f", bc$odds_ratio), sprintf("%.3f", bc$odds_ratio))
bc$lab <- fmt_minus(ifelse(bc$component == "Conditional", sprintf("%.2f (OR %s)", bc$b, bc$orx),
                    ifelse(bc$component == "Attributed to CAD", sprintf("%.2f (%.2f\u2013%.2f)", bc$b, bc$lo, bc$hi), sprintf("%.2f", bc$b))))   # the CAD-attributed interval is also printed: it is 4-7 pt wide
.att <- bc$component == "Attributed to CAD"
pb <- ggplot(bc, aes(b, component, colour = component, shape = component)) +
  geom_vline(xintercept = 0, linewidth = 0.3, colour = "grey70") +
  geom_errorbar(data = bc[!.att, ], aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.5, orientation = "y") +
  geom_point(data = bc[!.att, ], size = 1.6) +      # 1.6 (about 5.4 pt): the T2D intervals are 7.4 and 7.6 pt wide (guard at the end of the file)
  geom_errorbar(data = bc[.att, ], aes(xmin = lo, xmax = hi), width = 0, linewidth = 1.0, orientation = "y") +      # the CAD-attributed interval: a bar ...
  geom_segment(data = bc[.att, ], aes(x = b, xend = b, y = as.numeric(component) - 0.2, yend = as.numeric(component) + 0.2), colour = "black", linewidth = 0.4,
               inherit.aes = FALSE) +                          # ... with its point as a thin black tick, drawn after it
  geom_text(aes(x = hi, label = lab), hjust = -0.2, size = ANNOT, colour = "black") +
  facet_wrap(~exposure, ncol = 1, strip.position = "top") +
  scale_colour_manual(values = COMP_COL, guide = "none") +
  scale_shape_manual(values = c("Total" = 16, "Conditional" = 16, "Attributed to CAD" = 18), guide = "none") +
  scale_y_discrete(limits = c("Attributed to CAD", "Conditional", "Total")) +      # bottom to top, as before the layers were split
  scale_x_continuous(breaks = c(0, 0.2, 0.4, 0.6)) +
  coord_cartesian(xlim = c(-0.05, 0.95), clip = "off") +
  labs(x = "Log-odds of HF", y = NULL) +
  theme_ckm() +
  theme(strip.text = element_text(hjust = 0, face = 2, size = 8, margin = margin(2, 2, 1, 0)), axis.text.y = element_text(size = 8),
        panel.spacing = unit(4, "pt")) + TICK8

# ---------------------------------------------------------------- 2c. CAD share of BMI's HF association
cs_lab <- sprintf("%.0f%% (%.0f\u2013%.0f%%) attributed to CAD", cs$point, cs$lo, cs$hi)
env_lab <- sprintf("%.0f\u2013%.0f%% across covariances", cs$env_lo, cs$env_hi)
t2d_lab <- sprintf("no contribution reported: unstable (%.0f\u2013%.0f%%)", cs$t2d_ind_lo, cs$t2d_ind_hi)
pc <- ggplot() +
  annotate("rect", xmin = 0, xmax = cs$point, ymin = 1.78, ymax = 2.22, fill = COMP_COL[["Attributed to CAD"]], alpha = 0.55) +
  annotate("rect", xmin = cs$point, xmax = 100, ymin = 1.78, ymax = 2.22, fill = COMP_COL[["Conditional"]], alpha = 0.18) +
  annotate("segment", x = cs$lo, xend = cs$hi, y = 2, yend = 2, linewidth = 1.0, colour = "black") +                       # Monte-Carlo 95% interval (independent legs)
  annotate("segment", x = cs$env_lo, xend = cs$env_hi, y = 1.55, yend = 1.55, linewidth = 0.45, colour = "grey25") +        # envelope over the 80 covariance settings
  annotate("segment", x = c(cs$env_lo, cs$env_hi), xend = c(cs$env_lo, cs$env_hi), y = 1.47, yend = 1.63, linewidth = 0.45, colour = "grey25") +
  annotate("point", x = cs$point, y = 2, shape = 18, size = 2.8, colour = "black") +
  annotate("text", x = 3, y = 2.62, label = cs_lab, hjust = 0, size = ANNOT, colour = COMP_COL[["Attributed to CAD"]], fontface = 2) +
  annotate("text", x = 60, y = 2.0, label = "not attributed to CAD", size = ANNOT, colour = "grey20") +
  annotate("text", x = cs$env_hi + 2, y = 1.55, label = env_lab, hjust = 0, size = ANNOT, colour = "grey25") +
  annotate("text", x = 2, y = 1.0, label = t2d_lab, hjust = 0, size = ANNOT, colour = "grey35") +
  scale_x_continuous(breaks = c(0, 20, 40, 60, 80, 100)) +
  scale_y_continuous(breaks = c(1, 2), labels = c("T2D", "BMI")) +
  coord_cartesian(xlim = c(0, 100), ylim = c(0.6, 2.9), expand = FALSE, clip = "off") +
  labs(x = "Contribution to HF association (%)", y = NULL) +
  theme_ckm() + theme(axis.text.y = element_text(face = 2, size = 8)) + TICK8

# ---------------------------------------------------------------- 2d. outcome sources
stopifnot(identical(ds$source, c("HERMES 2025", "HERMESnoUKB", "FinnGen")))
.dlev <- c("HERMES 2025\nUK Biobank overlap: yes", "HERMES 2020, no UK Biobank\nUK Biobank overlap: no", "FinnGen R12\nUK Biobank overlap: no")
stopifnot(identical(ds$ukb_overlap, c("yes", "no", "no")))
ds$lab <- factor(.dlev, levels = rev(.dlev))
dl <- rbind(data.frame(lab = ds$lab, m = "Conditional OR", x = exp(ds$b), lo = exp(ds$lo), hi = exp(ds$hi), t = sprintf("%.2f", exp(ds$b))),
            data.frame(lab = ds$lab, m = "Contribution (%)", x = ds$share, lo = ds$share_lo, hi = ds$share_hi, t = sprintf("%.0f%%", ds$share)))
dl$m <- factor(dl$m, levels = unique(dl$m))
.r <- data.frame(m = factor(rep(levels(dl$m), 2), levels = levels(dl$m)), x = c(1.3, 0, 1.85, 42), lab = ds$lab[1])   # per-facet x ranges (fixed here, not data-driven)
pd <- ggplot(dl, aes(x, lab, colour = m)) +
  geom_blank(data = .r, inherit.aes = FALSE, aes(x = x, y = lab)) +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.5, orientation = "y") +
  geom_point(size = 2.1) +
  geom_text(aes(x = hi, label = t), hjust = -0.25, size = ANNOT, colour = "black") +
  facet_wrap(~m, scales = "free_x") +
  scale_colour_manual(values = c(POS_COL, COMP_COL[["Attributed to CAD"]]), guide = "none") +
  scale_x_continuous(breaks = scales::pretty_breaks(n = 3)) + scale_y_discrete(limits = levels(ds$lab)) +
  coord_cartesian(clip = "off") +
  labs(x = NULL, y = NULL) +
  theme_ckm() + theme(axis.text.y = element_text(size = 8, lineheight = 0.9), strip.text = element_text(size = 8, face = 2), panel.spacing.x = unit(10, "pt")) + TICK8

# ---------------------------------------------------------------- 2e. subtype-specific CAD shares (exploratory, mixed-ancestry outcomes)
es$lab <- c(sprintf("HFpEF\n(%.0f%% East Asian)", es$eas_share_pct[1]), sprintf("HFrEF\n(%.0f%% East Asian)", es$eas_share_pct[2]), "Difference, points\n(HFrEF \u2212 HFpEF)")
es$lab <- factor(es$lab, levels = rev(es$lab))
es$txt <- c(sprintf("%.1f%% (%.1f\u2013%.1f)", es$point[1], es$lo[1], es$hi[1]), sprintf("%.1f%% (%.1f\u2013%.1f)", es$point[2], es$lo[2], es$hi[2]),
            paste0(sprintf("+%.1f points (%.1f\u2013%.1f)", es$point[3], es$lo[3], es$hi[3]), "<br>", rt_p(es$p[3], "*P* = ")))
es$kind2 <- c("HFpEF", "HFrEF", "difference")
pe <- ggplot(es, aes(point, lab, colour = kind2, shape = kind2)) +
  geom_hline(yintercept = 1.5, linewidth = 0.3, colour = "grey80") +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.6, orientation = "y") +
  geom_point(size = 2.6, stroke = 0.5) +
  rt_text(data = es[1:2, ], aes(x = lo, label = txt), vjust = -0.75, hjust = 0, size = ANNOT, colour = "black") +
  rt_text(data = es[3, ], aes(x = hi, label = txt), hjust = -0.08, vjust = 0.5, size = ANNOT, colour = "black") +
  annotate("text", x = 0, y = 4.0, label = "Exploratory: mixed-ancestry outcomes", hjust = 0, size = ANNOT, colour = "grey25", fontface = 3) +
  scale_colour_manual(values = c(HCOL, difference = "black"), guide = "none") +
  scale_shape_manual(values = c(HFpEF = 16, HFrEF = 17, difference = 18), guide = "none") +
  scale_x_continuous(breaks = c(0, 10, 20, 30, 40)) +
  scale_y_discrete(expand = expansion(add = c(0.6, 0.55))) +
  coord_cartesian(xlim = c(0, 56), ylim = c(0.45, 4.12), clip = "off") +
  labs(x = "Contribution of CAD (%)", y = NULL) +
  theme_ckm() + theme(axis.text.y = element_text(size = 8, lineheight = 0.9)) + TICK8

# ---------------------------------------------------------------- 2f. estimator agreement and conditional F
fe$edge <- factor(fe$edge, levels = rev(unique(fe$edge)))
fe$estimator <- factor(fe$estimator, levels = c("MVMR-IVW", "MVMR-Egger", "Q-minimisation"))
ff <- unique(fe[, c("edge", "cond_F_fitted", "cond_F_est")])
ff$edge <- factor(ff$edge, levels = levels(fe$edge))
XF1 <- 0.76; XF2 <- 0.88
.DOD <- position_dodge(width = 0.62)
pf <- ggplot(fe, aes(b, edge, colour = estimator, shape = estimator)) +
  geom_vline(xintercept = 0, linewidth = 0.3, colour = "grey70") +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0, linewidth = 0.5, position = .DOD, orientation = "y") +
  geom_point(size = 1.8, position = .DOD) +
  geom_text(data = ff, aes(x = XF1, y = edge, label = sprintf("%.1f", cond_F_fitted)), inherit.aes = FALSE, hjust = 0, size = ANNOT, colour = "grey25") +
  geom_text(data = ff, aes(x = XF2, y = edge, label = sprintf("%.1f", cond_F_est)), inherit.aes = FALSE, hjust = 0, size = ANNOT, colour = "grey25") +
  annotate("text", x = XF1, y = nlevels(fe$edge) + 0.62, label = "F as\nfitted", hjust = 0, vjust = 0, size = ANNOT, colour = "grey25", lineheight = 0.9) +
  annotate("text", x = XF2, y = nlevels(fe$edge) + 0.62, label = "F under estimated\nsample overlap", hjust = 0, vjust = 0, size = ANNOT, colour = "grey25", lineheight = 0.9) +
  scale_colour_manual(values = c("MVMR-IVW" = "#333333", "MVMR-Egger" = "#0072B2", "Q-minimisation" = "#009E73"), name = NULL,
                      labels = c("MVMR-IVW", "MVMR-Egger", "Q-minimisation (bootstrap CI)")) +
  scale_shape_manual(values = c("MVMR-IVW" = 16, "MVMR-Egger" = 17, "Q-minimisation" = 15), name = NULL,
                     labels = c("MVMR-IVW", "MVMR-Egger", "Q-minimisation (bootstrap CI)")) +
  scale_x_continuous(breaks = c(0, 0.2, 0.4, 0.6)) +
  scale_y_discrete(expand = expansion(add = c(0.6, 0.5))) +
  coord_cartesian(xlim = c(-0.12, 1.06), ylim = c(0.4, nlevels(fe$edge) + 0.5), clip = "off") + guides(x = guide_axis(cap = "both")) +
  labs(x = "Conditional estimate, log-odds (units differ by row)", y = NULL) +
  theme_ckm(legend = "bottom") + theme(axis.text.y = element_text(size = 8), plot.margin = margin(18, 4, 4, 4)) + TICK8

# ---------------------------------------------------------------- assemble
row_bc <- ((pb + labs(tag = "b")) | (pc + labs(tag = "c"))) + plot_layout(widths = c(1.12, 1))
row_de <- ((pd + labs(tag = "d")) | (pe + labs(tag = "e"))) + plot_layout(widths = c(1.12, 1))
fig2 <- free(pa + labs(tag = "a"), side = "lr") / row_bc / row_de / (pf + labs(tag = "f")) +
  plot_layout(heights = c(0.80, 0.94, 1.04, 0.96)) +
  plot_annotation(theme = theme(plot.tag = element_text(size = FS_TAG, face = "bold")))
save_fig(fig2, "Figure2", 170, 222)
# ---------------------------------------------------------------- guard: no interval hidden under its marker
# prep_fig2.py --guard-pdf reads the rendered PDF's vector layer and fails if any horizontal interval is less than 1 pt wider than the marker drawn on it
# (the defect of Figure 1c and of Figure 2b's T2D rows), or if it finds fewer interval-and-marker pairs than the figure draws (a blind reader).
.py_exe <- Sys.which("python")
if (!nzchar(.py_exe)) stop("interval guard: python not found on the PATH")
.g <- suppressWarnings(system2(.py_exe, c("-X", "utf8", shQuote(file.path(FIG, "prep_fig2.py")), "--guard-pdf", shQuote(file.path(FIG, "Figure2.pdf"))), stdout = TRUE, stderr = TRUE))
cat(.g, sep = "\n")
if (!is.null(attr(.g, "status")) && attr(.g, "status") != 0) stop("interval guard FAILED: an interval is hidden under its marker (see the lines above)")
