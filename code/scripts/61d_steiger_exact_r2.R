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
# Step 61d: Steiger direction calls and margins with the P floor removed (2026-09-28).
#
# WHY. TwoSampleMR::format_data replaces every P below its min_pval argument (default 1e-200) with
# 1e-200. get_r_from_pn(p, n) then caps that variant's F statistic at about 914 (qf(1e-200, 1, n - 1)
# is 913.8 for n above 400,000 and 914.8 for HbA1c's n of 389,889), so the variance explained by the
# strongest continuous instruments (mainly lipids and HbA1c) is understated. Steps 10a, 61 and 61c, and
# the network gate in 06_mr.R, all read continuous-trait r^2 through that floor.
#
# 'floored' = the shipped computation. 'exact' = the floor removed and nothing else changed: a
# continuous side's r^2 comes from get_r_from_pn on the P as the input file reports it wherever that P
# is above 0, and from beta/SE (get_r_from_bsen: F = (b/se)^2, r^2 = F / (F + n - 2)) only where the
# input file reports P = 0. The two computations therefore differ only at variants whose reported P is
# below 1e-200. Where beta/SE is used it carries the input file's rounding (the BMI file reports beta and
# SE to 4 decimal places). Binary sides on the liability scale (get_r_from_lor) never read P.
#
# Five edge sets, each read from the file that defines it, never typed:
#   staging   - the 54 staging-graph edges (figures/data/fig1_edges.csv; the rows of steiger_margin.csv).
#               Binary sides on the liability scale at base prevalence, as 61/61b.
#   headline  - the 18 liability-scale headline edges of results/steiger_lor.csv (step 10a).
#   network   - the 132 network edges of results/forward_local_edges.csv on the quantitative
#               approximation the network gate uses (06_mr.R: directionality_test with no r columns,
#               i.e. get_r_from_pn on the floored P for BOTH sides, binary or not).
#   network, liability scale - every network edge with a binary side, computed as step 10a computes the
#               headline edges (binary sides on the liability scale at base prevalence). The staging
#               graph admits Bonferroni-significant edges whose quantitative Steiger call is TRUE
#               (figures/prep_fig1.py), so an edge this computation calls TRUE and the quantitative gate
#               calls FALSE is one the liability scale would add to the graph. Section E rebuilds the
#               graph under each computation, with stages read from fig1_edges.csv.
#   X->SBP, strict (2026-09-28) - every network edge into SBP, recomputed on the allele-compatible outcome
#               sets (<exp>__SBP.strict.outcome.tsv). Step 73 took the IVW estimate of these rows from
#               those sets (steps 62, 63), while their Steiger call and P are the ones 06_mr.R computed on
#               the position-matched extraction (<exp>__SBP.outcome.tsv). Section G gives the gate's
#               computation (and the liability scale) on both sets, floored and exact; section F gives
#               the gate's own margins over the staging graph, with the X->SBP rows on either set.
# Report only: nothing here changes the network or the staging graph. Each shipped computation is first
# reproduced ('floored') and checked against the shipped file, so every comparison is made on a code
# path shown to reproduce it.
#
# Run: Rscript 61d_steiger_exact_r2.R
# Out: results/steiger_margin_exact.csv       (staging + headline rows, floored vs exact)
#      results/steiger_network_exact.csv      (132 network edges, quantitative, floored vs exact;
#                                              margin_floored / margin_exact = the gate's margins)
#      results/steiger_network_liability.csv  (network edges with a binary side, liability scale)
#      results/steiger_sbp_strict.csv         (X->SBP edges, position-matched vs strict outcome sets)
#      results/steiger_margin_exact.txt       (summary)
suppressMessages({library(TwoSampleMR)})
BASE  <- P4_BASE
INSTR <- file.path(BASE, "data/instruments"); HARM <- file.path(BASE, "data/harmonised")
RES   <- file.path(BASE, "results"); DAT <- file.path(BASE, "figures/data")
source(file.path(BASE, "scripts", "lib_steiger_counts.R"))
BIN <- STEIGER_BIN
is_bin <- function(x) x %in% names(BIN)
FLOOR <- formals(format_data)$min_pval
stopifnot(isTRUE(all.equal(FLOOR, 1e-200)))
FRAGILE <- 1.5

fmt <- function(f, type) format_data(read.delim(f, stringsAsFactors=FALSE), type=type,
  snp_col="SNP", beta_col="beta", se_col="se", effect_allele_col="effect_allele",
  other_allele_col="other_allele", eaf_col="eaf", pval_col="pval", samplesize_col="N", phenotype_col="Phenotype")
raw_p <- function(f, snp) {                         # P as the input file reports it (no floor)
  d <- read.delim(f, stringsAsFactors=FALSE); stopifnot(!anyDuplicated(d$SNP))
  d$pval[match(snp, d$SNP)]
}
HC <- new.env()                                     # one harmonisation per edge, reused by every set
harm <- function(exp, out, suffix="") {             # suffix ".strict": the allele-compatible SBP sets
  k <- paste0(paste(exp, out, sep="__"), suffix)
  if (is.null(HC[[k]])) {
    ef <- file.path(INSTR, paste0(exp, ".clumped.tsv")); of <- file.path(HARM, paste0(exp, "__", out, suffix, ".outcome.tsv"))
    stopifnot(file.exists(ef), file.exists(of))
    h <- suppressMessages(harmonise_data(suppressWarnings(suppressMessages(fmt(ef, "exposure"))),
                                         suppressWarnings(suppressMessages(fmt(of, "outcome"))), action=2))
    h <- h[h$mr_keep, ]
    h$praw.exposure <- raw_p(ef, h$SNP); h$praw.outcome <- raw_p(of, h$SNP)
    # the reported P, floored, must be exactly format_data's P: proves the rows are matched correctly
    stopifnot(!anyNA(h$praw.exposure), !anyNA(h$praw.outcome),
              all(pmax(h$praw.exposure, FLOOR) == h$pval.exposure),
              all(pmax(h$praw.outcome, FLOOR) == h$pval.outcome))
    HC[[k]] <- h
  }
  HC[[k]]
}
col <- function(h, what, side) h[[paste0(what, ".", side)]]
r_lor <- function(h, side, trait) {                 # liability scale, as 10a / 61 at base prevalence
  m <- BIN[[trait]]; af <- col(h, "eaf", side); af[is.na(af)] <- 0.5
  get_r_from_lor(lor=col(h, "beta", side), af=af, ncase=m$ncase, ncontrol=m$ncontrol,
                 prevalence=m$prev) * sign(col(h, "beta", side))
}
r_pn <- function(h, side) get_r_from_pn(p=col(h, "pval", side), n=col(h, "samplesize", side)) *
  sign(col(h, "beta", side))                       # floored P, as shipped
r_ex <- function(h, side) {                         # floor removed: reported P, beta/SE where P = 0
  p <- col(h, "praw", side); n <- col(h, "samplesize", side); z <- p == 0
  r <- numeric(length(p))
  r[!z] <- get_r_from_pn(p=p[!z], n=n[!z])
  r[z]  <- abs(get_r_from_bsen(b=col(h, "beta", side)[z], se=col(h, "se", side)[z], n=n[z]))
  r * sign(col(h, "beta", side))
}
steiger <- function(h, rx, ry) {
  s <- mr_steiger(col(h, "pval", "exposure"), col(h, "pval", "outcome"), col(h, "samplesize", "exposure"),
                  col(h, "samplesize", "outcome"), rx, ry)
  list(r2x=s$r2_exp, r2y=s$r2_out, correct=s$correct_causal_direction, p=s$steiger_test)
}
n_floor <- function(h, side) sum(col(h, "pval", side) <= FLOOR)

# One edge on the liability scale (binary sides get_r_from_lor; continuous sides floored or exact).
liab_edge <- function(exp, out, suffix="") {
  h <- harm(exp, out, suffix)
  rx_f <- if (is_bin(exp)) r_lor(h, "exposure", exp) else r_pn(h, "exposure")
  ry_f <- if (is_bin(out)) r_lor(h, "outcome", out)  else r_pn(h, "outcome")
  rx_e <- if (is_bin(exp)) rx_f else r_ex(h, "exposure")
  ry_e <- if (is_bin(out)) ry_f else r_ex(h, "outcome")
  f <- steiger(h, rx_f, ry_f); e <- steiger(h, rx_e, ry_e)
  data.frame(nsnp=nrow(h),
    n_floored_exp=if (is_bin(exp)) 0L else n_floor(h, "exposure"),
    n_floored_out=if (is_bin(out)) 0L else n_floor(h, "outcome"),
    r2_exp_floored=f$r2x, r2_out_floored=f$r2y, margin_floored=f$r2x / f$r2y,
    r2_exp_exact=e$r2x, r2_out_exact=e$r2y, margin_exact=e$r2x / e$r2y,
    correct_floored=f$correct, correct_exact=e$correct, flip=(f$correct != e$correct),
    fragile_floored=(f$r2x / f$r2y < FRAGILE), fragile_exact=(e$r2x / e$r2y < FRAGILE),
    steiger_p_floored=f$p, steiger_p_exact=e$p, stringsAsFactors=FALSE)
}

# ---- liability-scale sets: staging (54) and headline (18) ---------------------------------------
g   <- read.csv(file.path(DAT, "fig1_edges.csv"), stringsAsFactors=FALSE)
lor <- read.csv(file.path(RES, "steiger_lor.csv"), stringsAsFactors=FALSE)
marg <- read.csv(file.path(RES, "steiger_margin.csv"), stringsAsFactors=FALSE)
sets <- rbind(data.frame(set="staging", exposure=g$exp, outcome=g$out, cross=toupper(g$cross),
                         direction=g$direction, stringsAsFactors=FALSE),
              data.frame(set="headline", exposure=lor$exposure, outcome=lor$outcome, cross=NA,
                         direction=NA, stringsAsFactors=FALSE))
liab <- do.call(rbind, lapply(seq_len(nrow(sets)), function(i)
  data.frame(sets[i, ], liab_edge(sets$exposure[i], sets$outcome[i]), stringsAsFactors=FALSE)))

# reproduction checks against the shipped files (same inputs, same code path)
st <- liab[liab$set == "staging", ]; hd <- liab[liab$set == "headline", ]
mk <- match(paste(st$exposure, st$outcome), paste(marg$exposure, marg$outcome))
stopifnot(!anyNA(mk), nrow(st) == nrow(marg), all(round(st$margin_floored, 4) == marg$margin[mk]))
mh <- match(paste(hd$exposure, hd$outcome), paste(lor$exposure, lor$outcome))
stopifnot(!anyNA(mh), isTRUE(all.equal(hd$r2_exp_floored, lor$manual_r2x[mh], tolerance=1e-12)),
          isTRUE(all.equal(hd$r2_out_floored, lor$manual_r2y[mh], tolerance=1e-12)),
          all(hd$correct_floored == lor$correct_dir[mh]),
          isTRUE(all.equal(hd$steiger_p_floored, lor$steiger_p[mh], tolerance=1e-9)))
write.csv(liab, file.path(RES, "steiger_margin_exact.csv"), row.names=FALSE)

# ---- network gate: 132 edges, quantitative approximation on both sides --------------------------
net <- read.csv(file.path(RES, "forward_local_edges.csv"), stringsAsFactors=FALSE)
stopifnot(!anyNA(net$ivw_p), !anyNA(net$ivw_b), !anyNA(net$ivw_se))   # prep_fig1.py counts every row
bonf <- 0.05 / nrow(net)
in_graph <- paste(net$exposure, net$outcome) %in% paste(g$exp, g$out)
nw <- do.call(rbind, lapply(seq_len(nrow(net)), function(i) {
  exp <- net$exposure[i]; out <- net$outcome[i]; h <- harm(exp, out)
  dt <- suppressMessages(directionality_test(h))  # the call 06_mr.R makes (no r columns)
  e <- steiger(h, r_ex(h, "exposure"), r_ex(h, "outcome"))
  data.frame(exposure=exp, outcome=out, nsnp=nrow(h),
    bonferroni=(net$ivw_p[i] < bonf), in_staging_graph=in_graph[i],
    n_floored_exp=n_floor(h, "exposure"), n_floored_out=n_floor(h, "outcome"),
    shipped_correct=toupper(as.character(net$steiger_correct[i])), shipped_p=net$steiger_p[i],
    r2_exp_floored=dt$snp_r2.exposure, r2_out_floored=dt$snp_r2.outcome,
    correct_floored=dt$correct_causal_direction, steiger_p_floored=dt$steiger_pval,
    r2_exp_exact=e$r2x, r2_out_exact=e$r2y, correct_exact=e$correct, steiger_p_exact=e$p,
    flip=(dt$correct_causal_direction != e$correct), stringsAsFactors=FALSE)
}))
nw$reproduces <- (toupper(as.character(nw$correct_floored)) == nw$shipped_correct) &
  mapply(function(a, b) isTRUE(all.equal(a, b, tolerance=1e-9)), nw$steiger_p_floored, nw$shipped_p)
# The gate's margins (2026-09-28), appended after the existing columns so their order is unchanged.
nw$margin_floored <- nw$r2_exp_floored / nw$r2_out_floored
nw$margin_exact   <- nw$r2_exp_exact / nw$r2_out_exact
write.csv(nw, file.path(RES, "steiger_network_exact.csv"), row.names=FALSE)

# ---- network edges with a binary side, on the liability scale -----------------------------------
# Stages are read from the staging graph (fig1_edges.csv carries stage_from / stage_to per edge).
sn <- c(g$exp, g$out); sv <- c(g$stage_from, g$stage_to)
stopifnot(all(tapply(sv, sn, function(v) length(unique(v))) == 1),
          all(c(net$exposure, net$outcome) %in% sn))
STAGE <- tapply(sv, sn, `[`, 1)
nb <- net[is_bin(net$exposure) | is_bin(net$outcome), ]
nl <- do.call(rbind, lapply(seq_len(nrow(nb)), function(i) {
  exp <- nb$exposure[i]; out <- nb$outcome[i]
  data.frame(exposure=exp, outcome=out, stage_from=STAGE[[exp]], stage_to=STAGE[[out]],
    cross=(STAGE[[exp]] != STAGE[[out]]),
    direction=if (STAGE[[exp]] < STAGE[[out]]) "forward" else if (STAGE[[exp]] > STAGE[[out]]) "backward" else "intra",
    bonferroni=(nb$ivw_p[i] < bonf), in_staging_graph=(paste(exp, out) %in% paste(g$exp, g$out)),
    quantitative_correct=toupper(as.character(nb$steiger_correct[i])) == "TRUE",
    liab_edge(exp, out), stringsAsFactors=FALSE)
}))
write.csv(nl, file.path(RES, "steiger_network_liability.csv"), row.names=FALSE)

# ---- staging graph implied by each Steiger computation -------------------------------------------
# Admission rule of figures/prep_fig1.py: Bonferroni-significant and Steiger-correct. Edges without a
# binary side keep the quantitative call of the same (floored or exact) computation.
key <- function(e, o) paste(e, o, sep="->")
kn <- key(net$exposure, net$outcome); kl <- key(nl$exposure, nl$outcome)
call_q_f <- setNames(toupper(as.character(net$steiger_correct)) == "TRUE", kn)
call_q_e <- setNames(nw$correct_exact, key(nw$exposure, nw$outcome))[kn]
call_l_f <- call_q_f; call_l_f[kl] <- nl$correct_floored
call_l_e <- call_q_e; call_l_e[kl] <- nl$correct_exact
graph <- function(call) {
  k <- kn[net$ivw_p < bonf & call[kn]]
  e <- sub("->.*", "", k); o <- sub(".*->", "", k)
  list(k=k, edges=length(k), cross=sum(STAGE[e] != STAGE[o]), forward=sum(STAGE[e] < STAGE[o]),
       backward=sum(STAGE[e] > STAGE[o]))
}
REG <- list("quantitative, floored (shipped)"=call_q_f, "quantitative, exact"=call_q_e,
            "liability scale, floored"=call_l_f, "liability scale, exact"=call_l_e)
GR <- lapply(REG, graph)
ss <- read.csv(file.path(DAT, "fig1_staging_stat.csv"), stringsAsFactors=FALSE)
sv0 <- setNames(as.numeric(ss$value), ss$metric)
g0 <- GR[[1]]
stopifnot(setequal(g0$k, key(g$exp, g$out)), g0$cross == sv0[["n_cross"]],
          g0$forward == sv0[["n_forward"]], g0$backward == sv0[["n_backward"]])

# ---- X->SBP on the allele-compatible (strict) outcome sets (2026-09-28) --------------------------
# The same computations on the two SBP extractions: the gate's quantitative approximation (as 06_mr.R,
# floored and exact) and the liability scale (as section A). The edge list is every X->SBP row of the
# network, which must be exactly the exposures with a strict outcome file.
SETS <- c(positional="", strict=".strict")
sb <- net[net$outcome == "SBP", ]
sfiles <- sub("__SBP\\.strict\\.outcome\\.tsv$", "", list.files(HARM, pattern="__SBP\\.strict\\.outcome\\.tsv$"))
stopifnot(nrow(sb) > 0, setequal(sb$exposure, sfiles), !anyDuplicated(sb$exposure))
s63 <- read.csv(file.path(RES, "sbp_strict_mr.csv"), stringsAsFactors=FALSE)
stopifnot(setequal(s63$exposure, sb$exposure))
gate_calc <- function(h) {                          # the network gate, floored and exact
  dt <- suppressMessages(directionality_test(h)); e <- steiger(h, r_ex(h, "exposure"), r_ex(h, "outcome"))
  list(floored=list(r2x=dt$snp_r2.exposure, r2y=dt$snp_r2.outcome, correct=dt$correct_causal_direction,
                    p=dt$steiger_pval), exact=e)
}
sx <- do.call(rbind, lapply(seq_len(nrow(sb)), function(i) {
  exp <- sb$exposure[i]; out <- sb$outcome[i]; j <- match(exp, s63$exposure)
  row <- data.frame(exposure=exp, outcome=out, binary_exposure=is_bin(exp),
    bonferroni=(sb$ivw_p[i] < bonf), in_staging_graph=(paste(exp, out) %in% paste(g$exp, g$out)),
    cross=(STAGE[[exp]] != STAGE[[out]]),
    direction=if (STAGE[[exp]] < STAGE[[out]]) "forward" else if (STAGE[[exp]] > STAGE[[out]]) "backward" else "intra",
    nsnp_positional=nrow(harm(exp, out)), nsnp_strict=nrow(harm(exp, out, ".strict")),
    shipped_nsnp=sb$nsnp[i], shipped_correct=toupper(as.character(sb$steiger_correct[i])),
    shipped_p=sb$steiger_p[i], stringsAsFactors=FALSE)
  # the strict harmonisation must be the one that produced the shipped IVW estimate (step 63 via 73)
  hs <- harm(exp, out, ".strict"); iv <- suppressMessages(mr(hs, method_list="mr_ivw"))
  stopifnot(row$nsnp_strict == sb$nsnp[i], row$nsnp_strict == s63$strict_nsnp[j],
            row$nsnp_positional == s63$base_nsnp[j],
            isTRUE(all.equal(iv$b[1], sb$ivw_b[i], tolerance=1e-9)),
            isTRUE(all.equal(iv$se[1], sb$ivw_se[i], tolerance=1e-9)))
  for (s in names(SETS)) {
    gc <- gate_calc(harm(exp, out, SETS[[s]])); lb <- liab_edge(exp, out, SETS[[s]])
    for (m in c("floored", "exact")) {
      x <- gc[[m]]; tag <- paste(s, m, sep="_")
      row[[paste0("r2_exp_", tag)]] <- x$r2x; row[[paste0("r2_out_", tag)]] <- x$r2y
      row[[paste0("margin_", tag)]] <- x$r2x / x$r2y; row[[paste0("correct_", tag)]] <- x$correct
      row[[paste0("steiger_p_", tag)]] <- x$p
    }
    for (m in c("floored", "exact")) {
      tag <- paste(s, m, sep="_")
      row[[paste0("liab_r2_exp_", tag)]] <- lb[[paste0("r2_exp_", m)]]
      row[[paste0("liab_r2_out_", tag)]] <- lb[[paste0("r2_out_", m)]]
      row[[paste0("liab_margin_", tag)]] <- lb[[paste0("margin_", m)]]
      row[[paste0("liab_correct_", tag)]] <- lb[[paste0("correct_", m)]]
      row[[paste0("liab_steiger_p_", tag)]] <- lb[[paste0("steiger_p_", m)]]
    }
  }
  row
}))
sx$reproduces <- (toupper(as.character(sx$correct_positional_floored)) == sx$shipped_correct) &
  mapply(function(a, b) isTRUE(all.equal(a, b, tolerance=1e-9)), sx$steiger_p_positional_floored, sx$shipped_p)
for (m in c("floored", "exact")) {
  sx[[paste0("call_change_", m)]] <- sx[[paste0("correct_positional_", m)]] != sx[[paste0("correct_strict_", m)]]
  sx[[paste0("liab_call_change_", m)]] <- sx[[paste0("liab_correct_positional_", m)]] != sx[[paste0("liab_correct_strict_", m)]]
}
# the positional rows are the network gate rows of section C, and the liability rows those of section D
same <- function(a, b, tol) length(a) == length(b) && !anyNA(a) && !anyNA(b) && all(abs(a / b - 1) < tol)
mq <- match(key(sx$exposure, sx$outcome), key(nw$exposure, nw$outcome))
stopifnot(!anyNA(mq), all(sx$reproduces), sx$nsnp_positional == nw$nsnp[mq],
          same(sx$margin_positional_floored, nw$margin_floored[mq], 1e-12),
          same(sx$margin_positional_exact, nw$margin_exact[mq], 1e-12))
ml <- match(key(sx$exposure, sx$outcome), key(nl$exposure, nl$outcome)); bl <- !is.na(ml)
stopifnot(identical(bl, sx$binary_exposure),
          same(sx$liab_margin_positional_floored[bl], nl$margin_floored[ml[bl]], 1e-12),
          same(sx$liab_margin_positional_exact[bl], nl$margin_exact[ml[bl]], 1e-12))
# With no binary side the liability computation is the gate's own (both read get_r_from_pn). They agree
# closely, not exactly: r_pn and r_ex multiply r by sign(beta), so a variant whose reported beta is 0
# (rounded; its P is near 1) adds nothing there, while directionality_test adds the small r^2 its P
# implies. The same applies to the gate's 'exact' columns, which use r_ex.
nb0 <- !sx$binary_exposure
for (s in names(SETS)) for (m in c("floored", "exact")) {
  tag <- paste(s, m, sep="_")
  stopifnot(same(sx[[paste0("liab_margin_", tag)]][nb0], sx[[paste0("margin_", tag)]][nb0], 1e-3))
}
write.csv(sx, file.path(RES, "steiger_sbp_strict.csv"), row.names=FALSE)

# ---- the gate's margins over the staging graph, X->SBP rows on either extraction ----------------
gm <- nw[nw$in_staging_graph, c("exposure", "outcome", "margin_floored", "margin_exact")]
stopifnot(nrow(gm) == nrow(g), setequal(key(gm$exposure, gm$outcome), key(g$exp, g$out)))
gm$cross <- as.vector(STAGE[gm$exposure] != STAGE[gm$outcome])
mg <- match(key(gm$exposure, gm$outcome), key(g$exp, g$out))
stopifnot(all(gm$cross == (toupper(g$cross[mg]) == "TRUE")))
gm$margin_floored_strict <- gm$margin_floored; gm$margin_exact_strict <- gm$margin_exact
ks <- match(key(gm$exposure, gm$outcome), key(sx$exposure, sx$outcome)); is_s <- !is.na(ks)
gm$margin_floored_strict[is_s] <- sx$margin_strict_floored[ks[is_s]]
gm$margin_exact_strict[is_s]   <- sx$margin_strict_exact[ks[is_s]]
# on an edge with no binary side the gate and section A's liability computation agree (as above)
ma <- match(key(gm$exposure, gm$outcome), key(st$exposure, st$outcome))
nbg <- !(is_bin(gm$exposure) | is_bin(gm$outcome))
stopifnot(!anyNA(ma), any(nbg), same(gm$margin_floored[nbg], st$margin_floored[ma[nbg]], 1e-3),
          same(gm$margin_exact[nbg], st$margin_exact[ma[nbg]], 1e-3))
# section A (liability scale) with the X->SBP rows on the strict sets
st_s <- st; kl2 <- match(key(st_s$exposure, st_s$outcome), key(sx$exposure, sx$outcome)); il <- !is.na(kl2)
st_s$margin_floored[il] <- sx$liab_margin_strict_floored[kl2[il]]
st_s$margin_exact[il]   <- sx$liab_margin_strict_exact[kl2[il]]

# ---- summary ------------------------------------------------------------------------------------
edge <- function(d) key(d$exposure, d$outcome)
lst <- function(d, m) if (nrow(d)) paste(sprintf("%s %.2fx", edge(d), d[[m]]), collapse=", ") else "none"
smallest <- function(d, m) { j <- which.min(d[[m]]); sprintf("%s at %.2fx", edge(d[j, ]), d[[m]][j]) }
sink(file.path(RES, "steiger_margin_exact.txt"))
cat("=== Steiger margins and direction calls with the P floor removed ===\n\n")
cat(sprintf(paste0("TwoSampleMR::format_data sets every P below min_pval = %g to %g, and get_r_from_pn(p, n)\n",
                   "then understates r^2 for those variants. 'floored' = the shipped computation;\n",
                   "'exact' = continuous sides from the P the input file reports (no floor), and from beta/SE\n",
                   "(get_r_from_bsen) only where that P is 0. Binary sides on the liability scale\n",
                   "(get_r_from_lor) never read P.\n\n"), FLOOR, FLOOR))
cat("Instruments at the floor (P <= 1e-200 after format_data), per exposure file:\n")
for (t in sort(unique(c(g$exp, lor$exposure, net$exposure)))) {
  ef <- file.path(INSTR, paste0(t, ".clumped.tsv"))
  e <- suppressWarnings(suppressMessages(fmt(ef, "exposure")))
  k <- sum(e$pval.exposure <= FLOOR); z <- sum(raw_p(ef, e$SNP) == 0)
  if (k) cat(sprintf("  %-7s %3d of %3d   reported P = 0 (beta/SE used): %d%s\n", t, k, nrow(e), z,
                     if (is_bin(t)) "   binary: read only by the quantitative approximation (C)" else ""))
}
cat(sprintf("\nA. STAGING GRAPH (%d edges; the rows of steiger_margin.csv)\n", nrow(st)))
cat(sprintf("  floored computation reproduces steiger_margin.csv: %d/%d margins (4 dp)\n", nrow(st), nrow(marg)))
cat(sprintf("  smallest margin:             floored %s  |  exact %s\n",
            smallest(st, "margin_floored"), smallest(st, "margin_exact")))
xs <- st[st$cross == "TRUE", ]
cat(sprintf("  smallest cross-stage margin: floored %s  |  exact %s   (%d cross-stage edges)\n",
            smallest(xs, "margin_floored"), smallest(xs, "margin_exact"), nrow(xs)))
ff <- st[st$fragile_floored, ]; fe <- st[st$fragile_exact, ]
cat(sprintf("  margin < %.1f, floored (%d): %s\n", FRAGILE, nrow(ff), lst(ff[order(ff$margin_floored), ], "margin_floored")))
cat(sprintf("  margin < %.1f, exact   (%d): %s\n", FRAGILE, nrow(fe), lst(fe[order(fe$margin_exact), ], "margin_exact")))
cat(sprintf("  cross-stage edges with exact margin < %.1f: %d\n", FRAGILE, sum(fe$cross == "TRUE")))
cat(sprintf("  direction calls that flip (margin crosses 1): %d%s\n", sum(st$flip),
            if (any(st$flip)) paste0(" - ", paste(edge(st[st$flip, ]), collapse=", ")) else ""))
mv <- st[st$n_floored_exp + st$n_floored_out > 0, ]
cat(sprintf("  edges with a floored variant on either side: %d; margin moves (exact / floored):\n", nrow(mv)))
mv <- mv[order(mv$margin_exact), ]
for (i in seq_len(nrow(mv)))
  cat(sprintf("    %-14s floored %6.2fx  exact %6.2fx   (floored variants: exp %d, out %d)\n", edge(mv[i, ]),
              mv$margin_floored[i], mv$margin_exact[i], mv$n_floored_exp[i], mv$n_floored_out[i]))

cat(sprintf("\nB. HEADLINE LIABILITY-SCALE EDGES (%d; results/steiger_lor.csv)\n", nrow(hd)))
cat(sprintf("  floored computation reproduces steiger_lor.csv: %d/%d rows (r^2, call and P)\n", nrow(hd), nrow(lor)))
cat(sprintf("  correct direction: floored %d/%d  |  exact %d/%d; calls that flip: %d%s\n",
            sum(hd$correct_floored), nrow(hd), sum(hd$correct_exact), nrow(hd), sum(hd$flip),
            if (any(hd$flip)) paste0(" - ", paste(edge(hd[hd$flip, ]), collapse=", ")) else ""))
cat(sprintf("  %-14s %9s %9s %9s %9s  %11s %11s\n", "edge", "r2x flr", "r2x exact", "r2y flr", "r2y exact", "P flr", "P exact"))
for (i in seq_len(nrow(hd)))
  cat(sprintf("  %-14s %9.5f %9.5f %9.5f %9.5f  %11.3g %11.3g%s\n", edge(hd[i, ]), hd$r2_exp_floored[i],
              hd$r2_exp_exact[i], hd$r2_out_floored[i], hd$r2_out_exact[i], hd$steiger_p_floored[i],
              hd$steiger_p_exact[i], if (hd$correct_exact[i]) "" else "   wrong direction"))

cat(sprintf("\nC. NETWORK GATE (%d edges; quantitative approximation on both sides, as 06_mr.R)\n", nrow(nw)))
cat(sprintf("  floored recomputation reproduces the shipped Steiger call and P: %d/%d\n", sum(nw$reproduces), nrow(nw)))
if (!all(nw$reproduces)) cat(sprintf("  NOT reproduced: %s\n", paste(edge(nw[!nw$reproduces, ]), collapse=", ")))
cat(sprintf("  edges with a floored variant on either side: %d\n", sum(nw$n_floored_exp + nw$n_floored_out > 0)))
fl <- nw[nw$flip, ]
cat(sprintf("  calls that flip with the floor removed: %d%s\n", nrow(fl), if (nrow(fl)) paste0(" - ", paste(sprintf(
  "%s (%s -> %s%s)", edge(fl), fl$correct_floored, fl$correct_exact,
  ifelse(fl$bonferroni, ", Bonferroni-significant", "")), collapse="; ")) else ""))
flb <- fl[fl$bonferroni, ]
cat(sprintf("  of which Bonferroni-significant (P < 0.05/%d), i.e. able to change staging-graph membership: %d%s\n",
            nrow(nw), nrow(flb), if (nrow(flb)) paste0(" - ", paste(edge(flb), collapse=", ")) else ""))

cat(sprintf("\nD. NETWORK EDGES WITH A BINARY SIDE, LIABILITY SCALE (%d of %d; steiger_network_liability.csv)\n",
            nrow(nl), nrow(net)))
cat("  Binary sides on the liability scale at base prevalence, as step 10a; the quantitative gate\n")
cat("  (06_mr.R) treats them as continuous.\n")
cat(sprintf("  Bonferroni-significant: %d\n", sum(nl$bonferroni)))
for (m in c("floored", "exact")) {
  cc <- nl[[paste0("correct_", m)]]; d <- nl[cc != nl$quantitative_correct, ]
  d <- d[order(!d$bonferroni, edge(d)), ]
  cat(sprintf("  liability %-7s: correct %d/%d; calls that differ from the quantitative gate: %d (%d Bonferroni-significant)\n",
              m, sum(cc), nrow(nl), nrow(d), sum(d$bonferroni)))
  for (i in seq_len(nrow(d)))
    cat(sprintf("    %-14s %-5s -> %-5s margin %5.2fx  %s%s\n", edge(d[i, ]),
                d$quantitative_correct[i], d[[paste0("correct_", m)]][i], d[[paste0("margin_", m)]][i],
                if (d$cross[i]) paste0("cross-stage, ", d$direction[i]) else "intra-stage",
                if (d$bonferroni[i]) ", Bonferroni-significant" else ""))
}

cat("\nE. STAGING GRAPH IMPLIED BY EACH STEIGER COMPUTATION\n")
cat(sprintf("  Admission as figures/prep_fig1.py: Bonferroni-significant (P < 0.05/%d) and Steiger-correct.\n", nrow(net)))
cat("  Edges without a binary side keep the quantitative call of the same floored/exact computation.\n")
cat("  The shipped row reproduces fig1_edges.csv (edge set) and fig1_staging_stat.csv (counts).\n")
cat(sprintf("  %-32s %5s %6s %8s %9s %12s  %s\n", "computation", "edges", "cross", "forward", "backward",
            "fwd / cross", "change vs shipped"))
for (nm in names(GR)) {
  x <- GR[[nm]]; add <- setdiff(x$k, g0$k); drop <- setdiff(g0$k, x$k)
  ch <- c(if (length(add)) paste0("+ ", paste(add, collapse=", ")), if (length(drop)) paste0("- ", paste(drop, collapse=", ")))
  cat(sprintf("  %-32s %5d %6d %8d %9d %6d/%-2d %.3f  %s\n", nm, x$edges, x$cross, x$forward, x$backward,
              x$forward, x$cross, x$forward / x$cross, if (length(ch)) paste(ch, collapse="; ") else "none"))
}

# F and G added 2026-09-28; A to E above are unchanged.
margin_block <- function(d, mf, me) {
  xs <- d[d$cross, ]; ff <- d[d[[mf]] < FRAGILE, ]; fe <- d[d[[me]] < FRAGILE, ]
  cat(sprintf("    smallest margin:             floored %s  |  exact %s\n", smallest(d, mf), smallest(d, me)))
  cat(sprintf("    smallest cross-stage margin: floored %s  |  exact %s   (%d cross-stage edges)\n",
              smallest(xs, mf), smallest(xs, me), nrow(xs)))
  cat(sprintf("    margin < %.1f, floored (%d): %s\n", FRAGILE, nrow(ff), lst(ff[order(ff[[mf]]), ], mf)))
  cat(sprintf("    margin < %.1f, exact   (%d): %s\n", FRAGILE, nrow(fe), lst(fe[order(fe[[me]]), ], me)))
  cat(sprintf("    cross-stage edges with margin < %.1f: floored %d, exact %d\n", FRAGILE, sum(ff$cross), sum(fe$cross)))
}
cat(sprintf("\nF. STAGING-GRAPH EDGES ON THE NETWORK GATE'S OWN COMPUTATION (%d; margin_floored / margin_exact\n", nrow(gm)))
cat("   in steiger_network_exact.csv)\n")
cat("  Quantitative approximation on both sides, as 06_mr.R and section C. Section A puts binary sides on\n")
cat(sprintf("  the liability scale instead; the two agree to within 0.1%% on all %d edges without a binary side.\n", sum(nbg)))
cat("  X->SBP rows on the position-matched extraction, the set on which 06_mr.R made the shipped calls:\n")
margin_block(gm, "margin_floored", "margin_exact")
cat(sprintf("  X->SBP rows on the strict sets that carry their IVW estimates (section G; %d of the %d edges):\n",
            sum(is_s), nrow(gm)))
margin_block(gm, "margin_floored_strict", "margin_exact_strict")
cat("  Section A (liability scale) with its X->SBP rows on the strict sets:\n")
st_s$cross <- st_s$cross == "TRUE"
margin_block(st_s, "margin_floored", "margin_exact")

cat(sprintf("\nG. X->SBP ON THE ALLELE-COMPATIBLE (STRICT) OUTCOME SETS (%d edges; steiger_sbp_strict.csv)\n", nrow(sx)))
cat("  forward_local_edges.csv carries, for each X->SBP edge, the IVW estimate from the strict set\n")
cat("  (<exp>__SBP.strict.outcome.tsv; steps 62, 63, 73) and the Steiger call and P that 06_mr.R computed\n")
cat("  on the position-matched extraction (<exp>__SBP.outcome.tsv).\n")
cat(sprintf("  position-matched floored recomputation reproduces the shipped call and P: %d/%d\n", sum(sx$reproduces), nrow(sx)))
cat(sprintf("  strict harmonisation reproduces the shipped nSNP and IVW estimate and SE: %d/%d\n", nrow(sx), nrow(sx)))
cat("  Network gate (quantitative approximation):\n")
cat(sprintf("  %-14s %9s %9s  %8s %8s  %8s %8s  %-11s %-11s  %10s %10s\n", "edge", "nSNP pos", "strict",
            "pos flr", "exact", "str flr", "exact", "call pos", "call str", "P pos", "P strict"))
for (i in seq_len(nrow(sx)))
  cat(sprintf("  %-14s %9d %9d  %7.2fx %7.2fx  %7.2fx %7.2fx  %-11s %-11s  %10.3g %10.3g%s\n", edge(sx[i, ]),
              sx$nsnp_positional[i], sx$nsnp_strict[i], sx$margin_positional_floored[i], sx$margin_positional_exact[i],
              sx$margin_strict_floored[i], sx$margin_strict_exact[i],
              paste(sx$correct_positional_floored[i], sx$correct_positional_exact[i], sep="/"),
              paste(sx$correct_strict_floored[i], sx$correct_strict_exact[i], sep="/"),
              sx$steiger_p_positional_floored[i], sx$steiger_p_strict_floored[i],
              if (sx$in_staging_graph[i]) "   in staging graph" else ""))
cat("  (calls are floored/exact; P is the floored gate P, as shipped)\n")
cc <- function(v) sprintf("%d%s", sum(v), if (any(v)) paste0(" - ", paste(edge(sx[v, ]), collapse=", ")) else "")
cat(sprintf("  gate calls that differ between the two sets: floored %s; exact %s\n",
            cc(sx$call_change_floored), cc(sx$call_change_exact)))
cat(sprintf("  liability-scale calls that differ between the two sets: floored %s; exact %s\n",
            cc(sx$liab_call_change_floored), cc(sx$liab_call_change_exact)))
for (i in which(sx$binary_exposure & sx$in_staging_graph))
  cat(sprintf("  %s (%s):\n    gate margin:            position-matched %.2fx floored, %.2fx exact; strict %.2fx floored, %.2fx exact\n    liability-scale margin: position-matched %.2fx floored, %.2fx exact; strict %.2fx floored, %.2fx exact\n",
              edge(sx[i, ]), if (sx$cross[i]) paste0("cross-stage, ", sx$direction[i]) else "intra-stage",
              sx$margin_positional_floored[i], sx$margin_positional_exact[i], sx$margin_strict_floored[i],
              sx$margin_strict_exact[i], sx$liab_margin_positional_floored[i], sx$liab_margin_positional_exact[i],
              sx$liab_margin_strict_floored[i], sx$liab_margin_strict_exact[i]))
sink()
cat(readLines(file.path(RES, "steiger_margin_exact.txt")), sep="\n")
cat("\nwrote results/steiger_margin_exact.{csv,txt}, results/steiger_network_exact.csv,",
    "results/steiger_network_liability.csv and results/steiger_sbp_strict.csv\n")
