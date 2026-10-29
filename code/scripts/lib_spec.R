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
# lib_spec.R -- R caller of scripts/lib_spec.py (2026-10-21, v4.8 A2f). One implementation: this file only runs the Python
# one and relays its log lines. See lib_spec.py for the rule (spec notes are append-only), the refusal ids
# (SPEC-MISSING, SPEC-EDITED, SPEC-NEWER) and the CKM_SPEC_ACK override.
#
# spec_start(script, specs, outputs = character(), log = cat-with-newline)
#   script  : the script's own file name (a label in the ledger)
#   specs   : spec notes this script depends on (paths relative to independent_build, or absolute)
#   outputs : files or glob patterns this script would overwrite (relative to independent_build, or absolute)
#   log     : function(line) that writes into the script's run log
# Stops the script (nothing computed) when lib_spec.py refuses.
spec_start <- function(script, specs, outputs = character(), log = function(l) cat(l, "\n", sep = "")) {
  py <- Sys.which("python"); if (!nzchar(py)) py <- Sys.which("py")
  if (!nzchar(py)) stop("lib_spec.R: no python on PATH, so the spec provenance cannot be recorded", call. = FALSE)
  here <- file.path(file.path(P4_BASE, "scripts"), "lib_spec.py")
  args <- c(shQuote(here), "start", "--script", shQuote(script),
            as.vector(rbind("--spec", shQuote(specs))),
            if (length(outputs)) as.vector(rbind("--out", shQuote(outputs))))
  Sys.setenv(PYTHONUTF8 = "1")
  res <- suppressWarnings(system2(py, args, stdout = TRUE, stderr = TRUE))
  st <- attr(res, "status"); if (is.null(st)) st <- 0L
  if (st != 0L) stop(paste(res, collapse = "\n"), call. = FALSE)
  for (l in res) log(l)
  invisible(res)
}
