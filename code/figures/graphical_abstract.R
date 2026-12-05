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
# graphical_abstract.R (v4.8 layout, installed A3.7) — Cardiovascular Diabetology graphical abstract.
#
# CVD spec, quoted from the Research-article guidelines: "approximately 920x300 pixels", uploaded as JPEG, PNG or SVG, "may have a caption of up to 30 words.
# This caption must be a part of the image file and must be below the picture."
#
# This script PLACES strings; it types no number. Every string comes from ga_strings.csv, which prep_graphical_abstract.py formats from the pinned CANONICAL_FACTS
# "v48" block, asserts equal to the figure that shows the same number, and asserts is stated in the manuscript body (Table 1, the figure legends or Results). The script stops,
# with no exemption, unless the header title is the Abstract's title up to its colon. (A3.6 also stopped unless the Abstract stated the two odds ratios; the Abstract does not state
# them until A5 writes them, so that half moved out of this script and out of gate F22: A5 blocker, recorded in gate_package.py above F22.)
#
# Layout (0-100 canvas in x, 144 pt tall in y; every y below is a distance in pt from the top edge, so a text row is a row of that many pt). Panels a (Europe) and b (East Asia) share one
# geometry and sit apart on purpose, with NO shared numeric axis, so the picture shows that the association persisted in both populations without inviting a European-versus-East-Asian
# comparison of magnitude (no prespecified equivalence margin). Panel c: where the observed stage concordance sits among random stage labels and among networks with the same trait degrees.
# Every in-panel string is at least 7 pt (the author's annotation rule; gate F22d reads the PDF). Route arrows are drawn AFTER the boxes, so every head shows; panel b's route arrows
# (the CAD share is not estimable there) are short-dashed between solid end stubs, so the head still reads as the end of its arrow.
# =============================================================================
source(file.path(P4_BASE, "figures", "fig_setup.R"))
suppressMessages({library(ggplot2); library(grid)})

OUTD  <- Sys.getenv("CKM_GA_OUT", FIG)
STR   <- read.csv(Sys.getenv("CKM_GA_STRINGS", file.path(FIG, "data", "ga_strings.csv")), stringsAsFactors = FALSE, fileEncoding = "UTF-8")
s <- function(id) { r <- STR$text[STR$id == id]; stopifnot(length(r) == 1, nzchar(r)); r }
v <- function(id, k = "v1") { r <- as.numeric(STR[[k]][STR$id == id]); stopifnot(length(r) == 1, is.finite(r)); r }

# ---- the header title must be the Abstract's title ---------------------------------------------
.abs_lines <- readLines(Sys.getenv("CKM_GA_ABSTRACT", file.path(FIG, "ABSTRACT.md")), warn = FALSE, encoding = "UTF-8")
.tl <- sub("^\\*\\*Title:\\*\\*\\s*", "", grep("^\\*\\*Title:\\*\\*", .abs_lines, value = TRUE)[1])
if (!startsWith(.tl, paste0(s("H1"), ":"))) stop("graphical abstract: the header title is not the Abstract's title up to its colon")

# ---- text measurement (Arial on the ragg device that draws the PNG) -------------------------------
W_PX <- 920; H_PX <- 300; DPI <- 150
CANVAS_PT <- W_PX / DPI * 72.27
H_PT <- 144                                                       # canvas height in pt (300 px at 150 dpi, in the units of the PDF)
Ty <- function(t) 100 - t / (H_PT / 100)                          # a distance t (pt) from the top edge -> y on the 0-100 canvas
MIN_PT <- 7                                                       # the annotation rule: no in-panel string below 7 pt
ragg::agg_png(tempfile(fileext = ".png"), width = W_PX, height = H_PX, res = DPI)
wpt <- function(lbl, size_pt, face = "plain")
  convertWidth(grobWidth(textGrob(lbl, gp = gpar(fontfamily = FONT, fontsize = size_pt, fontface = face))), "pt", valueOnly = TRUE)
.title_pt_size <- 10                                              # A4f (D1): the title is drawn on two lines (H1a, H1b) at 10 pt bold, with NO shrink loop
stopifnot(paste(s("H1a"), s("H1b")) == s("H1"))
.title_w <- max(wpt(s("H1a"), .title_pt_size, "bold"), wpt(s("H1b"), .title_pt_size, "bold"))      # the wider of the two lines
.panel_w <- 32 / 100 * CANVAS_PT                                                                                  # one of panels a/b is 32 units wide
.cw <- 31 / 100 * CANVAS_PT                                                                                       # panel c is 31 units wide
SZ <- list(head = 8, sub = 7, or = 9, small = 7, box = 8, cad = 8, note = 7, cap = 7)
.widths <- c(a2 = wpt(s("a2"), SZ$sub), a4 = wpt(s("a4"), SZ$or, "bold"), a5 = wpt(s("a5"), SZ$small), a6 = wpt(s("a6"), SZ$small, "bold"), a6b = wpt(s("a6b"), SZ$small, "bold"),
             b2a = wpt(s("b2a"), SZ$sub), b2b = wpt(s("b2b"), SZ$sub), b4 = wpt(s("b4"), SZ$or, "bold"), b5a = wpt(s("b5a"), SZ$small), b5b = wpt(s("b5b"), SZ$small),
             b6 = wpt(s("b6"), SZ$small), ab_note = wpt(s("ab_note"), SZ$note, "italic"), a1 = wpt(s("a1"), SZ$head, "bold"), b1 = wpt(s("b1"), SZ$head, "bold"))
.cwidths <- c(c1 = wpt(s("c1"), SZ$head, "bold"), c2a = wpt(s("c2a"), SZ$sub), c2b = wpt(s("c2b"), SZ$sub), c3 = wpt(s("c3"), SZ$small), c4 = wpt(s("c4"), SZ$small),
              c5 = wpt(s("c5"), SZ$small, "bold"), c6a = wpt(s("c6a"), 7.5, "bold"), c6b = wpt(s("c6b"), 7.5, "bold"))
invisible(dev.off())
if (.title_w > 0.96 * CANVAS_PT) stop(sprintf("graphical abstract: a title line is %.0f pt wide at 10 pt on a %.0f pt canvas", .title_w, CANVAS_PT))
.wide <- c(.widths[.widths > .panel_w - 2], .cwidths[.cwidths > .cw - 2])
if (length(.wide)) stop(sprintf("graphical abstract: a panel string is wider than its panel (a/b %.0f pt, c %.0f pt): %s", .panel_w, .cw, paste(names(.wide), round(.wide), collapse = ", ")))
cat(sprintf("title %.1f pt (%.0f of %.0f pt); widest a/b string %.0f of %.0f pt; widest c string %.0f of %.0f pt\n", .title_pt_size, .title_w, CANVAS_PT, max(.widths), .panel_w, max(.cwidths), .cw))

# ---- geometry (rows are the TOP edge of a text line, in pt from the top of the picture) ----------
R <- list(head = 25.0, sub1 = 33.5, sub2 = 41.0, or = 49.5, sm1 = 60.0, sm2 = 68.0, box = 83.0, bh = 11.0, cad = 99.8, cadh = 8.5, cadlab = 106.0, note = 114.5, rule = 124.0, cap = 126.5)
BOX_FILL <- c(BMI = "#F7D8D5", CAD = "#DCE6F2", HF = "#D2E7DA"); BOX_EDGE <- c(BMI = POS_COL, CAD = NEG_COL, HF = "#2E7D32")
GREY <- "grey45"
rects <- data.frame(); texts <- data.frame(); segs <- data.frame()
addt <- function(x, t, txt, size_pt, col = "black", face = "plain", hjust = 0.5, vjust = 1, lh = 1)
  texts <<- rbind(texts, data.frame(x = x, y = Ty(t), txt = txt, size = PT(size_pt), col = col, face = face, hjust = hjust, vjust = vjust, lh = lh, stringsAsFactors = FALSE))
# a segment from (x, t) to (xend, tend); x in canvas units, t in pt from the top. `head` puts an arrow head at the END; a head is always solid.
# A DASHED arrow is three pieces: a solid start stub, a dashed shaft, and a solid end stub carrying the head, so the head reads as the end of its arrow.
add1 <- function(x, y, xend, yend, col, lwd, head, lty)
  segs <<- rbind(segs, data.frame(x = x, y = Ty(y), xend = xend, yend = Ty(yend), col = col, lwd = lwd, head = head, lty = lty, stringsAsFactors = FALSE))
adds <- function(x, y, xend, yend, col, lwd, head = TRUE, lty = "solid") {
  if (head && lty != "solid") {
    a <- 0.14; b <- 0.70
    p <- function(f) c(x + f * (xend - x), y + f * (yend - y))
    add1(x, y, p(a)[1], p(a)[2], col, lwd, FALSE, "solid")
    add1(p(a)[1], p(a)[2], p(b)[1], p(b)[2], col, lwd, FALSE, lty)
    add1(p(b)[1], p(b)[2], xend, yend, col, lwd, TRUE, "solid")
  } else add1(x, y, xend, yend, col, lwd, head, lty)
}
addr <- function(cx, t, w, h, key)
  rects <<- rbind(rects, data.frame(x = cx, y = Ty(t), w = w, h = h / (H_PT / 100), fill = BOX_FILL[[key]], edge = BOX_EDGE[[key]], stringsAsFactors = FALSE))

panel <- function(x0, head, subs, or_id, small, cadlab, cadcol, cad_lty) {
  xm <- x0 + 16
  bx <- x0 + 4.8; bw <- 8.6; hx <- x0 + 25.2; hw <- 13.2; cw <- 9
  addt(x0 + 0.3, R$head, head, SZ$head, face = "bold", hjust = 0)
  for (i in seq_along(subs)) addt(x0 + 0.3, c(R$sub1, R$sub2)[i], subs[i], SZ$sub, col = "grey30", hjust = 0)
  addt(xm, R$or, s(or_id), SZ$or, col = POS_COL, face = "bold")
  for (i in seq_along(small)) addt(xm, c(R$sm1, R$sm2)[i], small[[i]]$txt, SZ$small, col = small[[i]]$col, face = small[[i]]$face)
  addr(bx, R$box, bw, R$bh, "BMI"); addr(hx, R$box, hw, R$bh, "HF"); addr(xm, R$cad, cw, R$cadh, "CAD")
  addt(bx, R$box, "BMI", SZ$box, face = "bold", vjust = 0.5); addt(hx, R$box, "Heart failure", SZ$box, face = "bold", vjust = 0.5); addt(xm, R$cad, "CAD", SZ$cad, face = "bold", vjust = 0.5)
  bot <- R$box + R$bh / 2; top <- R$cad - R$cadh / 2
  adds(bx + bw / 2 + 0.5, R$box, hx - hw / 2 - 0.5, R$box, POS_COL, 2.2)                                         # direct, conditional
  adds(bx + 1.8, bot + 0.9, xm - cw / 2 + 0.6, top - 0.9, GREY, 1.0, lty = cad_lty)                              # BMI -> CAD
  adds(xm + cw / 2 - 0.6, top - 0.9, hx - 1.8, bot + 0.9, GREY, 1.0, lty = cad_lty)                              # CAD -> HF
  addt(xm, R$cadlab, cadlab, SZ$small, col = cadcol, vjust = 1, face = "plain")
}
panel(2, s("a1"), c(s("a2")), "a4", list(list(txt = s("a6"), col = POS_COL, face = "bold"), list(txt = s("a6b"), col = POS_COL, face = "bold")), s("a5"), GREY, "solid")
panel(35, s("b1"), c(s("b2a"), s("b2b")), "b4", list(list(txt = s("b5a"), col = "grey30", face = "plain"), list(txt = s("b5b"), col = "grey30", face = "plain")),
      s("b6"), "grey35", "22")
addt(34.5, R$note, s("ab_note"), SZ$note, col = "grey35", face = "italic")

# ---- panel c: observed stage concordance against random labels and degree-matched networks ----------
cx0 <- 72.0; cx1 <- 95.0; xs <- function(z) cx0 + (z - 0.5) / 0.5 * (cx1 - cx0)
AXt <- 80.0                                                                # the axis, a distance from the top
addt(68.6, R$head, s("c1"), SZ$head, face = "bold", hjust = 0)
addt(68.9, R$sub1, s("c2a"), SZ$sub, col = "grey30", hjust = 0); addt(68.9, R$sub2, s("c2b"), SZ$sub, col = "grey30", hjust = 0)
add1(cx0, AXt, cx1, AXt, "grey40", 0.5, FALSE, "solid")
for (tk in c(0.5, 0.75, 1.0)) { add1(xs(tk), AXt, xs(tk), AXt + 2.2, "grey40", 0.5, FALSE, "solid"); addt(xs(tk), AXt + 3.0, format(tk, nsmall = 1), 7, col = "grey30") }
rects <- rbind(rects, data.frame(x = (xs(v("c4")) + xs(v("c4", "v2"))) / 2, y = Ty(AXt), w = xs(v("c4", "v2")) - xs(v("c4")), h = 5.0 / (H_PT / 100), fill = "grey78", edge = NA, stringsAsFactors = FALSE))
band_mid <- (xs(v("c4")) + xs(v("c4", "v2"))) / 2
addt(98.6, 92.8, s("c4"), SZ$small, col = "grey30", hjust = 1)
add1(band_mid, AXt + 3.4, band_mid, 92.2, "grey60", 0.35, FALSE, "solid")
dots <- data.frame(x = xs(v("c3")), y = Ty(AXt))
addt(xs(v("c3")) - 0.8, AXt - 6.0, s("c3"), SZ$small, col = "grey30", hjust = 0, vjust = 0)
add1(xs(v("c5")), AXt + 4.0, xs(v("c5")), AXt - 18.0, POS_COL, 1.2, FALSE, "solid")
addt(98.6, AXt - 27.0, s("c5"), SZ$small, col = POS_COL, face = "bold", hjust = 1)
addt(83.5, 105.0, paste(s("c6a"), s("c6b"), sep = "\n"), 7.5, face = "bold", lh = 0.95)

CAPTION <- s("cap"); stopifnot(length(strsplit(CAPTION, "\\s+")[[1]]) <= 30)                                       # CVD: caption of up to 30 words
ARROW <- arrow(length = unit(4.5, "pt"), type = "closed")

# layer order: boxes first, then every line (so a route arrow's head is drawn above the boxes it touches), then text
p <- ggplot() +
  geom_tile(data = rects[!is.na(rects$edge), ], aes(x = x, y = y, width = w, height = h), fill = rects$fill[!is.na(rects$edge)], colour = rects$edge[!is.na(rects$edge)], linewidth = 0.6) +
  geom_tile(data = rects[is.na(rects$edge), ], aes(x = x, y = y, width = w, height = h), fill = rects$fill[is.na(rects$edge)], colour = NA) +
  geom_segment(data = segs[!segs$head, ], aes(x = x, y = y, xend = xend, yend = yend), colour = segs$col[!segs$head], linewidth = segs$lwd[!segs$head], linetype = segs$lty[!segs$head]) +
  geom_segment(data = segs[segs$head, ], aes(x = x, y = y, xend = xend, yend = yend), colour = segs$col[segs$head], linewidth = segs$lwd[segs$head], linetype = "solid", arrow = ARROW) +
  geom_point(data = dots, aes(x = x, y = y), colour = "grey35", size = 2.1) +
  geom_text(data = texts, aes(x = x, y = y, label = txt), colour = texts$col, size = texts$size, fontface = texts$face, hjust = texts$hjust, vjust = texts$vjust,
            lineheight = texts$lh, family = FONT) +
  annotate("text", x = 50, y = Ty(1.0), family = FONT, size = PT(.title_pt_size), fontface = 2, vjust = 1, label = s("H1a")) +
  annotate("text", x = 50, y = Ty(12.0), family = FONT, size = PT(.title_pt_size), fontface = 2, vjust = 1, label = s("H1b")) +
  annotate("segment", x = 2, xend = 98, y = Ty(R$rule), yend = Ty(R$rule), colour = "grey80", linewidth = 0.4) +
  annotate("text", x = 50, y = Ty(R$cap), family = FONT, size = PT(SZ$cap), colour = "grey25", lineheight = 1.1, vjust = 1, label = paste(strwrap(CAPTION, width = 128), collapse = "\n")) +
  coord_cartesian(xlim = c(0, 100), ylim = c(0, 100), expand = FALSE, clip = "off") +
  theme_void() +
  theme(plot.background = element_rect(fill = "white", colour = NA), plot.margin = margin(1, 1, 1, 1))

out_png <- file.path(OUTD, "GraphicalAbstract.png")
ggsave(out_png, p, width = W_PX / DPI, height = H_PX / DPI, dpi = DPI, units = "in", device = ragg::agg_png, bg = "white")
ggsave(file.path(OUTD, "GraphicalAbstract.pdf"), p, width = W_PX / DPI, height = H_PX / DPI, units = "in", device = cairo_pdf, bg = "white")

dim_png <- dim(png::readPNG(out_png))
cat(sprintf("wrote GraphicalAbstract .png/.pdf into %s  (%d x %d px; CVD asks for ~920 x 300)\n", OUTD, dim_png[2], dim_png[1]))
cat(sprintf("caption words: %d (limit 30)\n", length(strsplit(CAPTION, "\\s+")[[1]])))
stopifnot(dim_png[2] == W_PX, dim_png[1] == H_PX)
