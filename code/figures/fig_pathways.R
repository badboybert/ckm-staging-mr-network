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
# fig_pathways.R -- main Figure 5 (eBioMedicine draft, 2026-12-23): shares of BMI's genetic association with heart failure carried by each
# modelled route (panel a, East Asian and European blocks) and by the modelled routes jointly in Europeans (panel b).
# Reads ONLY figures/data/fig_pathways.tsv, written by prep_fig_pathways.py (which reads the canonical mech1221 CSVs and asserts every row).
# Writes figures/Figure5.pdf / Figure5.png via save_fig(). Not to be confused with fig5.R, which writes Supplementary Figure S6.
# Encoding: shape = population (square East Asian, circle European, diamond = the shipped three-exposure model of Figure 2c);
# filled marker and bold value = interpretable (gate passed), open = not interpretable; thin line = envelope over the allowed covariance set; thick grey segment = 95% Monte-Carlo
# interval at zero correlation. Printed value = estimate (envelope). Fonts: ticks and row text 8 pt, columns 7 pt (ANNOT), axis titles 10 pt, tags 12 pt.
# =============================================================================
source(file.path(P4_BASE, "figures", "fig_setup.R"))
d <- read.delim(file.path(FIG, "data", "fig_pathways.tsv"), stringsAsFactors = FALSE, encoding = "UTF-8", na.strings = "")
stopifnot(nrow(d) == 15, sum(d$panel == "a") == 13, sum(d$panel == "b") == 2)
for (k in c("point", "lo_zero", "hi_zero", "lo_env", "hi_env", "F")) d[[k]] <- as.numeric(d[[k]])

INK <- "#333333"; GREY_TXT <- "#555555"; BAR <- "grey68"
ROW8 <- PT(8)
SHP <- c(EAS = 22, EUR = 21, shipped = 23)

# horizontal layout in millimetres, identical in both panels so their columns align: labels | plot | value | F | status
L_MM <- 51; P_MM <- 52; V_MM <- 25; F_MM <- 9; S_MM <- 29
TOT <- L_MM + P_MM + V_MM + F_MM + S_MM
cols <- function(lo, hi) {
  u <- (hi - lo) / P_MM
  list(XL = lo - L_MM * u, XEND = hi + (V_MM + F_MM + S_MM) * u, XLAB = lo - (L_MM - 1) * u,
       XV = hi + 2 * u, XF = hi + (V_MM + F_MM - 1.5) * u, XS = hi + (V_MM + F_MM + 1.5) * u)
}
fmt1 <- function(x) fmt_minus(sprintf("%.1f", x))
val_txt <- function(p, lo, hi) ifelse(is.na(p), "",
  paste0(fmt1(p), " (", fmt1(lo), ifelse(lo < 0 | hi < 0, " to ", "\u2013"), fmt1(hi), ")"))
d$val <- val_txt(d$point, d$lo_env, d$hi_env)
d$Ftxt <- ifelse(is.na(d$F), "", sprintf("%.1f", d$F))
d$Fdag <- ifelse(d$dagger %in% "True", "\u2020", "")   # hangs right of the F column so the numbers stay aligned
d$face <- ifelse(d$filled %in% "True", "bold", "plain")   # fill and bold mean one thing: interpretable
d$filled <- d$filled %in% "True"; d$dagger <- d$dagger %in% "True"
stopifnot(identical(d$filled, d$status %in% "interpretable"))
d$fillc <- ifelse(d$filled, INK, "white")
MS <- 1.7          # marker size; an envelope narrower than NARROW_MM is redrawn OVER its marker so it is never hidden (guard: prep_fig_pathways.py --guard-pdf)
NARROW_MM <- 3.2

panel <- function(dd, lo, hi, breaks, ylim, hdr_cols, nulls, sep = NULL) {
  cx <- cols(lo, hi)
  pts <- dd[!is.na(dd$point), ]
  rws <- dd[dd$glyph != "header", ]
  hdr <- dd[dd$glyph == "header", ]
  p <- ggplot(pts, aes(point, y))
  if (!is.null(sep)) p <- p + annotate("segment", x = cx$XL, xend = cx$XEND, y = sep, yend = sep, colour = "grey75", linewidth = 0.25)
  if (!is.null(nulls)) p <- p + annotate("segment", x = 0, xend = 0, y = nulls$y0, yend = nulls$y1, linetype = "dashed", linewidth = 0.35, colour = "grey45")
  p <- p +
    geom_segment(aes(x = lo_env, xend = hi_env, yend = y), linewidth = 0.35 / 0.754, colour = INK, lineend = "butt") +
    geom_segment(aes(x = lo_zero, xend = hi_zero, yend = y), linewidth = 1.2 / 0.754, colour = BAR, lineend = "butt") +
    geom_point(aes(shape = glyph), fill = pts$fillc, colour = INK, size = MS, stroke = 0.5) +
    geom_segment(data = pts[(pts$hi_env - pts$lo_env) / ((hi - lo) / P_MM) < NARROW_MM, ], aes(x = lo_env, xend = hi_env, yend = y), linewidth = 0.35 / 0.754, colour = INK, lineend = "butt") +
    geom_text(data = rws, aes(x = cx$XLAB, y = y, label = label), hjust = 0, size = ROW8, family = FONT, colour = "black") +
    geom_text(data = hdr, aes(x = cx$XLAB, y = y, label = label), hjust = 0, size = ROW8, family = FONT, fontface = "bold", colour = "black") +
    geom_text(data = rws, aes(x = cx$XV, y = y, label = val, fontface = face), hjust = 0, size = ANNOT, family = FONT, colour = "black") +
    geom_text(data = rws, aes(x = cx$XF, y = y, label = Ftxt), hjust = 1, size = ANNOT, family = FONT, colour = "black") +
    geom_text(data = rws, aes(x = cx$XF, y = y, label = Fdag), hjust = 0, size = ANNOT, family = FONT, colour = "black") +
    geom_text(data = rws, aes(x = cx$XS, y = y, label = status, fontface = face), hjust = 0, size = ANNOT, family = FONT, colour = "black")
  if (!is.null(hdr_cols))
    p <- p + annotate("text", x = c(cx$XV, cx$XF, cx$XS), y = hdr_cols, label = c("Share, % (envelope)", "F", "Status"),
                      hjust = c(0, 1, 0), size = ANNOT, family = FONT, colour = GREY_TXT)
  p + scale_shape_manual(values = SHP, guide = "none") +
    scale_x_continuous(breaks = breaks) +
    scale_y_continuous(limits = ylim, expand = c(0, 0), breaks = NULL) +
    coord_cartesian(xlim = c(cx$XL, cx$XEND), clip = "off") + guides(x = guide_axis(cap = "both")) +
    labs(x = "Share of BMI's total association with heart failure (%)", y = NULL) +
    theme_ckm() + theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
                        axis.title.x = element_text(size = 10, hjust = (L_MM + P_MM / 2) / TOT),
                        axis.text.x = element_text(size = 8), plot.margin = margin(4, 4, 2, 2))
}

# ---------------------------------------------------------------- a. per-route shares; East Asian block first, AF and CAD at the top of each block
A <- d[d$panel == "a", ]
YA <- c(hdr_EAS = 13.0, EAS_AF = 12.0, EAS_CAD = 11.0, EAS_T2D = 10.0, EAS_eGFR = 9.0, EAS_SBP = 8.0,
        hdr_EUR = 6.6, EUR_AF = 5.6, EUR_CAD = 4.6, EUR_CAD_shipped = 3.6, EUR_T2D = 2.6, EUR_eGFR = 1.6, EUR_SBP = 0.6)
stopifnot(setequal(names(YA), A$key))
A$y <- YA[A$key]
pa <- panel(A, -5, 30, seq(-5, 30, 5), c(0.1, 14.3), hdr_cols = 13.9,
            nulls = list(y0 = c(7.7, 0.3), y1 = c(12.4, 6.0)), sep = 7.3)

# ---------------------------------------------------------------- b. modelled routes jointly, Europeans (no 50% line; the East Asian joint share is in the legend only)
B <- d[d$panel == "b", ]
B <- rbind(B[1, ], B)
B[1, ] <- NA; B$panel[1] <- "b"; B$key[1] <- "hdr_B"; B$glyph[1] <- "header"; B$label[1] <- "European: all modelled routes jointly"
B$status[1] <- ""; B$val[1] <- ""; B$Ftxt[1] <- ""; B$face[1] <- "plain"; B$fillc[1] <- INK
YB <- c(hdr_B = 2.6, JOINT_primary = 1.6, JOINT_neale = 0.6)
stopifnot(setequal(names(YB), B$key))
B$y <- YB[B$key]
stopifnot(max(B$hi_env, na.rm = TRUE) < 50)
pb <- panel(B, 0, 50, seq(0, 50, 10), c(0.1, 3.1), hdr_cols = NULL, nulls = NULL)

fig <- (pa + labs(tag = "a")) / (pb + labs(tag = "b")) + plot_layout(heights = c(14.2, 3.0)) +
  plot_annotation(theme = theme(plot.tag = element_text(size = FS_TAG, face = "bold")))
H <- 122
for (ext in c(".pdf", ".png")) {   # refuse to overwrite a Figure5 file that this script did not write in this task
  fp <- file.path(FIG, paste0("Figure5", ext))
  if (file.exists(fp) && !identical(Sys.getenv("FIG_PATHWAYS_OVERWRITE"), "1")) stop("Figure5", ext, " exists; set FIG_PATHWAYS_OVERWRITE=1 only for a file this script wrote")
}
save_fig(fig, "Figure5", 170, H)
