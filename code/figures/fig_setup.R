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
# =============================================================================
# fig_setup.R — shared theme, palettes, helpers, and data loaders for Paper 4 figures.
# Target band: Cardiovascular Diabetology / JAHA / Circ Genom Precis Med.
# Output: 300-dpi PNG (ragg, native Arial on Windows) + vector PDF. source() this from each figXX.R.
# =============================================================================
suppressMessages({library(ggplot2); library(patchwork); library(scales); library(grid); library(ggtext)})
BASE <- P4_BASE
RES  <- file.path(BASE, "results")
FIG  <- file.path(BASE, "figures")
PAN  <- file.path(FIG, "panels")

# Font sizes bumped +1 body / +2-3 annotations (user, 2026-07-15: intra-figure labels were too small).
# FS/FS_T anchor the geom_text/annotation sizes (size=FS/.pt-X); they were pinned to the OLD 7 pt base and
# rendered at ~4-6 pt. Now FS=10 -> annotations land at ~7-9 pt. Point/node sizes are literals (unaffected).
#
# 2026-09-22 (round 8 figure addendum). THAT COMMENT WAS WRONG AND THE MEASUREMENT PROVES IT: the shipped
# v4.4 PDFs carry annotation base sizes of 5.2-6.9 pt, not 7-9. `size=` for geom_text/annotate is in
# MILLIMETRES, so `FS/.pt - 1.5` is "FS points, minus 1.5 mm" = FS - 1.5*.pt = FS - 4.27 pt. Every "-X"
# offset therefore removes 2.85*X points, not X. Use PT() below when a label must land at a known point
# size; leave the legacy FS/.pt-X forms alone where the size is decorative.
PT <- function(p) p / .pt              # size= for geom_text/annotate/geom_richtext, given a POINT size
# Annotation rule (author, 2026-09-25): EVERY in-panel text layer - value labels, P values, notes, node names in
# the schematics, heatmap cells - is ANNOT = 7 pt, one step below the 8-pt ticks. Notes longer than a few words
# belong in the legend. Only plotmath/markdown exponents and subscripts print smaller. Gate F27f asserts it.
ANNOT <- PT(7)
FONT <- "Arial"; FS <- 10; FS_T <- 11; FS_TAG <- 12   # annotation anchor 10, small-annotation 11, panel label 12 bold
FLAT_BASE <- 10   # uniform body font (axis text / titles / legend / strip = 10 pt)

# ---- minimal / Tufte L-axis style (fallback; former default) ----
theme_ckm_minimal <- function(base = FS, legend = "right") {
  theme_classic(base_size = base, base_family = FONT) +
    theme(
      text = element_text(family = FONT, colour = "black"),
      plot.title = element_text(size = FS_T, face = "plain", hjust = 0, margin = margin(b = 3)),
      axis.title = element_text(size = FS_T, colour = "black"),
      axis.text = element_text(size = base, colour = "black"),
      axis.line = element_line(linewidth = 0.35, colour = "black"),
      axis.ticks = element_line(linewidth = 0.35, colour = "black"),
      axis.ticks.length = unit(2, "pt"),
      panel.background = element_rect(fill = "white", colour = NA),
      plot.background = element_rect(fill = "white", colour = NA),
      panel.grid = element_blank(),
      legend.position = legend,
      legend.text = element_text(size = base, colour = "black"),
      legend.title = element_text(size = base, colour = "black"),
      legend.key = element_rect(fill = "transparent", colour = NA),
      legend.key.size = unit(8, "pt"), legend.margin = margin(1, 1, 1, 1),
      strip.background = element_rect(fill = "grey92", colour = NA),
      strip.text = element_text(size = FS_T, face = "plain", margin = margin(2, 2, 2, 2)),
      plot.margin = margin(6, 6, 4, 4), plot.tag = element_text(size = FS_TAG, face = "bold")
    )
}

# ---- FLAT / framed style (theme_bw base, uniform font, panel border + major gridlines) ----
# plot.title is BLANKED: per-panel takeaways live only in the figure legends.
theme_ckm_flat <- function(base = FLAT_BASE, legend = "right") {
  theme_bw(base_size = base, base_family = FONT) +
    theme(
      text = element_text(family = FONT, colour = "black"),
      plot.title = element_blank(), plot.subtitle = element_blank(),   # titles -> legends
      axis.title = element_text(size = base, colour = "black"),
      axis.title.x = element_text(margin = margin(t = 2)),
      axis.title.y = element_text(margin = margin(r = 2)),
      axis.text = element_text(size = base, colour = "black"),
      axis.line = element_blank(),
      axis.ticks = element_line(linewidth = 0.4, colour = "black"),
      axis.ticks.length = unit(2, "pt"),
      panel.background = element_rect(fill = "white", colour = NA),
      plot.background = element_rect(fill = "white", colour = NA),
      panel.border = element_rect(fill = NA, colour = "black", linewidth = 0.5),
      panel.grid.major = element_line(linewidth = 0.2, colour = "grey88"),
      panel.grid.minor = element_blank(),
      strip.background = element_rect(fill = "white", colour = "black", linewidth = 0.4),
      strip.text = element_text(size = base, face = "plain", margin = margin(2, 2, 2, 2)),
      legend.position = legend,
      legend.text = element_text(size = base, colour = "black"),
      legend.title = element_text(size = base, colour = "black"),
      legend.key = element_rect(fill = "transparent", colour = NA),
      legend.key.size = unit(9, "pt"),
      legend.background = element_rect(fill = "transparent", colour = NA),
      legend.margin = margin(1, 1, 1, 1),
      plot.margin = margin(11, 6, 4, 4),   # extra top so the bold a/b/c tag clears the framed panel
      plot.tag = element_text(size = FS_TAG, face = "bold")
    )
}

# ---- PUBLICATION / Nature-minimal style (theme_classic base, clean L-axis, NO border, NO gridlines) ----
# Mirrors the reversibility-paper theme (paper 3.eas theme_publication_ckm): body 9 pt everywhere, panel
# label 11 pt bold, white strips (no box), grey30 subtitle. In-panel titles blanked -> live in the caption.
# This is the ACTIVE style (2026-07-15, user request to match the reversibility figures). Heatmap/tile panels
# blank their own axis lines per-panel (already done in fig3/suppfig1), so the L-axis default is safe.
theme_ckm_pub <- function(base = FLAT_BASE, legend = "right") {
  theme_classic(base_size = base, base_family = FONT) +
    theme(
      text = element_text(family = FONT, colour = "black"),
      plot.title = element_blank(),                              # titles -> caption (clean panels)
      plot.subtitle = element_text(size = base - 1, colour = "grey30", hjust = 0, margin = margin(b = 4)),
      axis.title = element_text(size = base, colour = "black"),
      axis.title.x = element_text(margin = margin(t = 3)),
      axis.title.y = element_text(margin = margin(r = 3)),
      # Final check (2026-09-25): the house rule is ticks 8 pt, legend text 8 pt, axis titles and strips 10 pt,
      # tags 12 pt. It lived in per-script overrides, so a new panel inherited 10-pt ticks and passed every gate;
      # it is now the theme's default. (Scripts that still set 8 explicitly are harmless.)
      axis.text = element_text(size = 8, colour = "black"),
      axis.line = element_line(linewidth = 0.4, colour = "black"),
      axis.ticks = element_line(linewidth = 0.4, colour = "black"),
      axis.ticks.length = unit(2, "pt"),
      panel.background = element_rect(fill = "white", colour = NA),
      plot.background = element_rect(fill = "white", colour = NA),
      panel.grid = element_blank(),                              # NO gridlines (Nature-minimal)
      panel.border = element_blank(),                            # NO frame
      strip.background = element_rect(fill = "white", colour = NA),   # clean strip, no box
      strip.text = element_text(size = base, face = "plain", margin = margin(2, 2, 2, 2)),
      legend.position = legend,
      legend.text = element_text(size = 8, colour = "black"),    # Final check (2026-09-25): was 10 in Figures 2, 4
      legend.title = element_text(size = 8, colour = "black"),   # and S1-S7 but 8 in Figures 1 and 3
      legend.key = element_rect(fill = "transparent", colour = NA),
      legend.key.size = unit(9, "pt"),
      legend.background = element_rect(fill = "transparent", colour = NA),
      legend.margin = margin(1, 1, 1, 1),
      plot.margin = margin(10, 6, 4, 4),
      plot.tag = element_text(size = FS_TAG, face = "bold")
    )
}

theme_ckm <- theme_ckm_pub   # active style (Nature-minimal; theme_ckm_flat kept as the framed fallback)

# ---- palettes (color-blind-conscious; redundant shape/pattern used alongside) ----
# AHA CKM stage colour (nodes): stage 1 adiposity, stage 2 metabolic/kidney, stage 4 clinical CVD
STAGE_COL <- c("1" = "#E69F00", "2" = "#56B4E9", "4" = "#D55E00")
STAGE_LAB <- c("1" = "Stage 1 (adiposity)", "2" = "Stage 2 (metabolic / kidney)", "4" = "Stage 4 (clinical CVD)")
# trait -> stage
STAGE <- c(BMI="1", SBP="2",TG="2",HDL="2",TC="2",LDL="2",HbA1c="2",FI="2",T2D="2",eGFR="2",CKD="2",
           ApoB="2", CAD="4",HF="4",Stroke="4",AF="4")
# cohort colours
COHORT_COL <- c(EUR = "#0072B2", BBJ = "#009E73", TPMI = "#D55E00", KoGES = "#CC79A7", TWB = "#E69F00",
                meta = "#333333", Hospital = "#009E73", Population = "#CC79A7")
# Round 8 (figure addendum): cohort identity was carried by colour alone, so it is not recoverable in
# grayscale or under colour-vision deficiency. These OPEN shapes (21-24) carry it redundantly; fill is
# left to encode significance (filled = P < 0.05, white = n.s.), the convention the figures already use.
# One map, so the same cohort keeps the same shape wherever it recurs.
COHORT_SHP <- c(EUR = 21, BBJ = 22, TPMI = 24, "BBJ→TPMI" = 23, KoGES = 25, TWB = 23, meta = 23)
# verdict / direction colours
POS_COL <- "#B2182B"; NEG_COL <- "#2166AC"; NULL_COL <- "grey60"
CAUSAL_COL <- "#B2182B"; SHARING_COL <- "#4393C3"

# ---- reader-facing typography ----
# Edge keys arrive from results/*.csv as ASCII "X->Y" and are used BOTH to match rows and to label
# panels. Matching must stay on the raw key; only the DISPLAYED string is typeset. Round 4 found
# "LDL->CAD" and "beta_iv" printed on shipped panels — internal notation reaching the reader. Keep ONE
# implementation here: the same defect was fixed independently in four supplementary renderers in an
# earlier pass and came back on the two main figures nobody had looked at.
# Gate F11 asserts no ASCII arrow survives in any shipped figure's PDF text layer.
disp_edge <- function(x) gsub("->", "→", as.character(x), fixed = TRUE)   # X->Y  =>  X→Y

# significance -> shape (filled = sig, open = ns), consistent across figures
sig_shape <- function(p, thr = 0.05) ifelse(p < thr, 16, 1)
fmt_p <- function(p) ifelse(p < 0.01, sprintf("%.0e", p), sprintf("%.2f", p))
fmt_b <- function(b, lo, hi) fmt_minus(sprintf("%.2f (%.2f, %.2f)", b, lo, hi))

# ---- true minus sign (U+2212) on every negative number a figure prints ----
# 2026-10-21 (v4.8 A3.0). The hyphen-minus is a short dash; a negative number is set with the minus sign (U+2212), which Arial
# carries and which is as wide as the plus sign beside it. ONE formatter, used by every renderer for axis ticks and for in-panel
# text alike. fmt_minus() rewrites the hyphen-minus that stands where a sign stands and nothing else: a hyphen after a letter,
# a digit or a point (words, "S1-S7", "10-fold", the exponent in 1e-04) keeps its place, en dashes in ranges are not hyphens,
# and every digit is the one sprintf()/format() produced, so no printed value changes. "+" signs are not touched either.
# Gates F33c and F42 read the glyph from the text trace; the gates that compare a printed number with a source value read the
# figure text through scripts/lib_package.minus_to_hyphen.
MINUS <- "\u2212"
fmt_minus <- function(x) gsub("(?<![[:alnum:].])-(?=[.]?[0-9])", MINUS, x, perl = TRUE)
# Default tick labels: ggplot2's own default formatter (digits and decimals unchanged), then the minus. Masking the two scale
# constructors here also covers the continuous axes a script never declares (ggplot2 looks the constructor up in the calling
# environment first); a script that passes its own `labels` keeps it.
.id_format <- scales::transform_identity()$format
fmt_axis <- function(x) fmt_minus(.id_format(x))
scale_x_continuous <- function(..., labels = fmt_axis) ggplot2::scale_x_continuous(..., labels = labels)
scale_y_continuous <- function(..., labels = fmt_axis) ggplot2::scale_y_continuous(..., labels = labels)

# ---- P values drawn on panels (ggtext rich text) ----
# Round 7b: the unicode formatter each figure carried printed "× 10⁻³", and Arial has no U+207B, so
# every exponent in the cairo PDFs was a missing-glyph box. The ragg PNG fell back to another font
# and looked right, which is why the defect survived every PNG inspection. rt_p() writes the exponent
# as <sup>−n</sup> with U+2212, which Arial carries; draw it with rt_text()/rt_annot(). (plotmath was
# tried first: its atop() stacking doubles the line gap and pushed top lines out of their panels.)
# ONE implementation, used by every figure.
#   sig: significant figures of the mantissa below 0.01. The prose prints the exact permutation P
#        values to two (1.0 × 10⁻³) and ordinary MR P values to one (9 × 10⁻⁷).
#   dec: decimals at or above 0.01; NA = two significant figures, no trailing zero (0.74, 0.058, 0.03).
rt_p <- function(p, prefix = "P=", dec = 3, sig = 2) {
  vapply(p, function(x) {
    if (!is.finite(x)) return(paste0(prefix, "NA"))
    if (x >= 0.01)
      return(paste0(prefix, if (is.na(dec)) formatC(signif(x, 2), format = "fg", digits = 2)
                            else formatC(x, format = "f", digits = dec)))
    e <- floor(log10(x)); ms <- formatC(x / 10^e, format = "f", digits = sig - 1)
    if (as.numeric(ms) >= 10) { e <- e + 1; ms <- formatC(x / 10^e, format = "f", digits = sig - 1) }
    sprintf("%s%s × 10<sup>−%d</sup>", prefix, ms, -e)
  }, character(1))
}
# Borderless, unfilled rich text; lines are joined with "<br>".
rt_text  <- function(..., lineheight = 1.0)
  ggtext::geom_richtext(..., lineheight = lineheight, fill = NA, label.colour = NA,
                        label.padding = unit(0, "pt"), label.r = unit(0, "pt"))
rt_annot <- function(..., lineheight = 1.0)
  annotate("richtext", ..., lineheight = lineheight, fill = NA, label.colour = NA,
           label.padding = unit(0, "pt"), label.r = unit(0, "pt"))

# ---- savers ----
save_panel <- function(p, name, w, h) {  # w,h in mm ; writes PNG(300) + PDF to panels/
  ragg::agg_png(file.path(PAN, paste0(name, ".png")), width = w, height = h, units = "mm", res = 300, background = "white")
  print(p); invisible(dev.off())
}
save_fig <- function(p, name, w, h) {     # composite -> figures/ PDF + PNG(400) rasterised FROM the PDF
  # Final check (2026-09-25): the PNG was a separate ragg render. ragg and cairo lay text out with different
  # metrics, so the PNG twin (which the supplementary .docx embeds) carried label collisions the PDF did not
  # (Figure 3e 'CAUSE z=-2.46' on its point). Rasterising the PDF gives the PNG exactly the PDF's layout.
  pdf_path <- file.path(FIG, paste0(name, ".pdf"))
  grDevices::cairo_pdf(pdf_path, width = w/25.4, height = h/25.4)
  print(p); invisible(dev.off())
  bm <- pdftools::pdf_render_page(pdf_path, page = 1, dpi = 400, numeric = TRUE)
  png::writePNG(bm, file.path(FIG, paste0(name, ".png")), dpi = 400)
  cat("wrote", name, ".pdf/.png  (", w, "x", h, "mm; PNG rasterised from the PDF )\n")
}

# ---- data loaders (tidy frames from results/) ----
rd <- function(f) read.csv(file.path(RES, f), stringsAsFactors = FALSE, check.names = FALSE)
