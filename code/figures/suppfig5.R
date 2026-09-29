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
# SupplFig5 — UK-Biobank-free outcome-side sensitivity: headline edges are not sample-overlap artifacts.
# Sources: results/forward_local_edges.csv (PRIMARY, UKB-containing outcome) +
#          results/sensitivity_noukb_edges.csv (UKB-free outcome GWAS + FinnGen R12, which has no UKB).
# Per edge: IVW beta (95% CI) for PRIMARY vs UKB-free-outcome vs FinnGen. Filled point = passes
# network Bonferroni (IVW p < 0.05/132 = 3.8e-4). Free x per facet (edges span per-mmHg to log-OR).
source(file.path(P4_BASE, "figures", "fig_setup.R"))
suppressMessages(library(dplyr))

prim <- rd("forward_local_edges.csv")
sens <- rd("sensitivity_noukb_edges.csv")
# DERIVE from the committed edge table (was hardcoded 0.05/111, the superseded denominator).
BONF <- 0.05/nrow(read.csv(file.path(RES, "forward_local_edges.csv")))

# Round 10: the edge list is PARSED from the one place the headline set is defined
# (scripts/35_sensitivity_summary.py, HEADLINE and FEEDBACK). This figure used to hand-type its own 14
# edges and never drew TG->T2D, so the Results counted 13 forward edges against a figure showing 12.
# The two eGFR edges (null in every source) are not drawn; they are reported in Supplementary Table S12.
.src35 <- paste(readLines(file.path(BASE, "scripts", "35_sensitivity_summary.py"), encoding="UTF-8"),
                collapse="\n")
.pairs <- function(block) {
  body <- regmatches(.src35, regexpr(paste0(block, "\\s*=\\s*\\[[^]]*\\]"), .src35))
  stopifnot(length(body) == 1)
  m <- regmatches(body, gregexpr('\\("([A-Za-z0-9]+)",\\s*"([A-Za-z0-9]+)"\\)', body))[[1]]
  data.frame(exp=sub('\\("([^"]+)".*', "\\1", m), out=sub('.*"([^"]+)"\\)$', "\\1", m),
             stringsAsFactors=FALSE)
}
.head <- .pairs("HEADLINE"); .fb <- .pairs("FEEDBACK")
stopifnot(nrow(.head) == 17, nrow(.fb) == 2)
.head$feedback <- paste(.head$exp, .head$out) %in% paste(.fb$exp, .fb$out)
.head <- .head[.head$out != "eGFR", ]
# panel order: by outcome, forward edges before the feedback edges into the same outcome
.head <- .head[order(match(.head$out, c("CAD","T2D","HF","Stroke")), .head$feedback), ]
edges <- .head[, c("exp","out")]
stopifnot(nrow(edges) == 15, sum(!.head$feedback) == 13)
edges$edge <- sprintf("%s -> %s", edges$exp, edges$out)

mkrow <- function(exp, out, b, se, p, source){
  data.frame(exp=exp, out=out, edge=sprintf("%s -> %s", exp, out),
             b=b, lo=b-1.96*se, hi=b+1.96*se, p=p, source=source, stringsAsFactors=FALSE)
}
rows <- list()
for (i in seq_len(nrow(edges))) {
  ex <- edges$exp[i]; ou <- edges$out[i]
  rp <- prim[prim$exposure==ex & prim$outcome==ou, ]
  rows[[length(rows)+1]] <- mkrow(ex, ou, rp$ivw_b[1], rp$ivw_se[1], rp$ivw_p[1], "Primary (incl. UKB)")
  ss <- sens[sens$exposure==ex & sens$outcome==ou, ]
  fg <- ss[ss$provider=="FinnGen", ]
  uk <- ss[ss$provider!="FinnGen", ]
  if (nrow(uk)) rows[[length(rows)+1]] <- mkrow(ex, ou, uk$ivw_b[1], uk$ivw_se[1], uk$ivw_p[1], "UKB-free outcome")
  # Round 10: "FinnGen (independent)" overclaimed; FinnGen contains no UK Biobank participants but draws
  # on legacy Finnish collections, so the defensible label is the UKB-free one.
  if (nrow(fg)) rows[[length(rows)+1]] <- mkrow(ex, ou, fg$ivw_b[1], fg$ivw_se[1], fg$ivw_p[1], "FinnGen R12 (no UKB)")
}
d <- do.call(rbind, rows)
d$source <- factor(d$source, levels = rev(c("Primary (incl. UKB)","UKB-free outcome","FinnGen R12 (no UKB)")))
d$sig    <- d$p < BONF
SRC_COL <- c("Primary (incl. UKB)"="#0072B2", "UKB-free outcome"="#009E73", "FinnGen R12 (no UKB)"="#CC79A7")

# write source data FIRST, with the ASCII "X->Y" edge KEY intact; the strip label is typeset below
# (disp_edge) and must not leak back into a machine-readable column.
write.csv(d[,c("edge","source","b","lo","hi","p","sig")],
          file.path(FIG,"suppfig_data","suppfig5_source.csv"), row.names=FALSE)
d$edge <- factor(d$edge, levels = edges$edge, labels = disp_edge(edges$edge))

sf5 <- ggplot(d, aes(b, source, colour=source)) +
  geom_vline(xintercept=0, linewidth=0.3, colour="grey70") +
  geom_errorbar(aes(xmin=lo, xmax=hi), width=0, linewidth=0.5, orientation="y") +
  geom_point(aes(shape=sig), size=1.9, fill="white", stroke=0.7) +
  facet_wrap(~edge, scales="free_x", ncol=4) +
  scale_colour_manual(values=SRC_COL, name=NULL, breaks=c("Primary (incl. UKB)","UKB-free outcome","FinnGen R12 (no UKB)")) +
  scale_shape_manual(values=c(`TRUE`=16, `FALSE`=1), guide="none") +
  # Round 10: with 4 breaks the last tick of one facet fused with the first of the next ("0.040.0" in the
  # text layer); fewer breaks, wider panel spacing and check.overlap keep adjacent facets apart.
  # A break in the last 12% of a facet's range prints its label into the gap and onto the neighbour's
  # first label, so those breaks are dropped (every facet keeps 0 and at least one positive break).
  scale_x_continuous(breaks=function(lim) {
      b <- scales::breaks_extended(3)(lim)
      b[b <= lim[1] + 0.88 * diff(lim)]
    }, guide=guide_axis(check.overlap=TRUE)) +
  # The threshold in the axis title is DERIVED from BONF above. It was hardcoded at the superseded
  # 0.05/111 = 4.5e-4 and disagreed with both the plotted shading and this figure's own legend.
  # Final check (2026-09-25): "p<3.8e-04" was computer notation; the legend states the threshold.
  labs(x="IVW MR estimate (95% CI); filled = passes network Bonferroni", y=NULL,
       title="Headline edges hold under outcome-side UKB removal and in FinnGen (no UK Biobank)") +
  theme_ckm(legend="top") +
  # Typography pass (2026-09-25): x tick labels 10 -> 8 pt, the house size for axis ticks (y ticks are blank);
  # the strips were already 8 pt and stay so; the axis title and the legend stay at the theme's 10 pt.
  theme(axis.text=element_text(size=8)) +
  theme(axis.text.y=element_blank(), axis.ticks.y=element_blank(),
        panel.spacing.x=unit(11,"pt"), panel.spacing.y=unit(6,"pt"), strip.text=element_text(size=8),
        # Round 7b: the leftmost 0.00 tick label sat 0.6 pt past the page edge; a small left margin clears it
        plot.margin=margin(5.5, 5.5, 5.5, 9))

save_fig(sf5, "SupplFig5", 170, 132)
cat("SF5 done:", nrow(d), "rows across", length(unique(d$edge)), "edges;",
    sum(d$sig), "of", nrow(d), "pass Bonferroni\n")
