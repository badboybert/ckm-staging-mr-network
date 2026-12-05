#!/usr/bin/env bash
# --- portable roots (injected by the deposit builder, not included in this deposit) ---
P4_BASE="${CKM_P4_BASE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
P4_ROOT="${CKM_P4_ROOT:-$(dirname "$P4_BASE")}"
CKM_ROOT="${CKM_ROOT:-$(dirname "$P4_ROOT")}"
# ----------------------------------------------------------
# Resumable fetch of sources B and C of the SBP-source sensitivity analysis (plan: results/v48/sbp_unadj_PRESPEC.txt);
# source A is fetched by 02_download.sh. This is the fetch that ran on 2026-11-10. Only this
# comment, the RAW and LOG paths (written in the form the deposit builder makes portable) and the log folder in the
# mkdir line differ from the script that ran.
# Re-run safely: curl -C - resumes; a file already at its exact size is only re-verified.
# Contents are NOT read here beyond size, md5 and gzip integrity (the plan is frozen before any data are read).
set -u
RAW="$P4_BASE/data/raw/sbp_unadj"
LOG="$P4_BASE/logs/download_sbp_unadj.log"
mkdir -p "$RAW/xu2024" "$RAW/neale4080" "$(dirname "$LOG")"
log() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

get() {  # dir name url bytes md5-or-empty
  local d="$1" n="$2" u="$3" b="$4" m="$5" f="$1/$2" have
  have=$(stat -c %s "$f" 2>/dev/null || echo 0)
  if [ "$have" != "$b" ]; then
    log "START $n have=$have want=$b"
    for try in 1 2 3 4 5; do
      curl -sS -L --retry 5 --retry-delay 10 -C - -o "$f" "$u" && break
      log "curl retry $try for $n"; sleep 15
    done
  fi
  have=$(stat -c %s "$f" 2>/dev/null || echo 0)
  [ "$have" = "$b" ] || { log "FAIL size $n have=$have want=$b"; return 1; }
  log "SIZE OK $n $have"
  if [ -n "$m" ]; then
    local got; got=$(md5sum "$f" | cut -d' ' -f1)
    [ "$got" = "$m" ] || { log "FAIL md5 $n got=$got want=$m"; return 1; }
    log "MD5 OK $n $got"
  else
    log "MD5 $n $(md5sum "$f" | cut -d' ' -f1) (no published md5; recorded)"
  fi
  gzip -t "$f" 2>>"$LOG" && log "GZIP OK $n" || { log "FAIL gzip $n"; return 1; }
}

log "fetch.sh begin"
get "$RAW/neale4080" "phenotypes.both_sexes.tsv.bgz" \
  "https://broad-ukb-sumstats-us-east-1.s3.amazonaws.com/round2/annotations/phenotypes.both_sexes.tsv.bgz" 238678 ""; r0=$?
get "$RAW/neale4080" "4080_raw.gwas.imputed_v3.both_sexes.tsv.bgz" \
  "https://broad-ukb-sumstats-us-east-1.s3.amazonaws.com/round2/additive-tsvs/4080_raw.gwas.imputed_v3.both_sexes.tsv.bgz" 532940975 ""; r1=$?
get "$RAW/xu2024" "bolt_sbp.bgen.stats.gz" \
  "https://ndownloader.figshare.com/files/43725525" 831925629 "a75e984fe3772e470c47d387e331d664"; r2=$?
log "fetch.sh exit manifest=$r0 neale=$r1 xu=$r2"
