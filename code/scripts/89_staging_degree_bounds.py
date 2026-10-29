# -*- coding: utf-8 -*-
"""Step 89 (v4.8 A2, task S-B; POST HOC): staging calibration.

Specification: results/v48/staging_degree_bounds_SPEC.txt (written 2026-10-21 before this script computed
anything). The task text named this script 84; that number was taken at 07:20 the same morning by
84_egfr_scale_v48.py, so it was first numbered 85.
2026-10-21 (v4.8 A2f): renumbered 85 -> 89 (85 was also used by 85_wm_egfr_v48.R). The log file name
logs/85_staging_degree_bounds.log and the checkpoint folder are unchanged (they are outputs of the earlier run).

For the 10 European staging specifications (primary map, HbA1c -> stage 1, HbA1c excluded, and seven
edge-inclusion variants):
  (a) observed cross-stage concordance;
  (b) exact label-permutation null (every distinct stage assignment);
  (c) degree-preserving rewiring null with the SHIPPED sampler and settings, read out of
      scripts/47_staging_constrained_nulls.py by ast (literal `rewire`, SWAPS_PER_EDGE, NP, SEED);
  (d) exact concordance / backward-count bounds over every simple loopless digraph with the observed
      in/out-degree sequence, by two independent exact methods (min-cost flow + Dinkelbach; ILP), plus the
      attainable minimum P;
  (f) node bootstrap CI (stratified by stage; unstratified sensitivity) replacing the edge bootstrap.
Known answers K1-K5 (SPEC section 4) are asserted before any new number is written.

Usage:  python scripts/89_staging_degree_bounds.py            full run (resumable; per-edge-set checkpoints)
        python scripts/89_staging_degree_bounds.py --selftest  fast checks only (no null replicates)
Out:    results/v48/staging_degree_null.csv, staging_degree_bounds.csv, staging_degree_replicates.csv.gz,
        results/v48/staging_degree_ck/*.npz, results/v48/logs/85_staging_degree_bounds.log
"""
# --- portable roots -----------------------------------------------------------------------------
# Injected by the deposit builder (scripts/build_repo.py, not included in this deposit). The working
# tree hardcoded an absolute local path; the deposit resolves it from CKM_P4_BASE, or from this file's
# own location (repo/code/ plays the role the working tree called independent_build/). Raw GWAS summary
# statistics are NOT deposited: set CKM_ROOT to wherever you obtained them to re-run the extraction steps.
import os as _os
P4_BASE = _os.environ.get("CKM_P4_BASE") or _os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__)))
P4_ROOT = _os.environ.get("CKM_P4_ROOT") or _os.path.dirname(P4_BASE)
CKM_ROOT = _os.environ.get("CKM_ROOT") or _os.path.dirname(P4_ROOT)
SHARED_LIB = _os.environ.get("CKM_SHARED_LIB") or _os.path.join(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------

import ast, csv, gzip, hashlib, io, json, os, random, sys, time
from collections import Counter
from fractions import Fraction

import numpy as np

BASE = P4_BASE
RES = os.path.join(BASE, "results")
V48 = os.path.join(RES, "v48")
CK = os.path.join(V48, "staging_degree_ck")
LOG = os.path.join(V48, "logs", "85_staging_degree_bounds.log")
FIGD = os.path.join(BASE, "figures", "data")
S47 = os.path.join(BASE, "scripts", "47_staging_constrained_nulls.py")
SPEC = os.path.join(V48, "staging_degree_bounds_SPEC.txt")

MD5 = {os.path.join(RES, "forward_local_edges.csv"): "8bda4321a4ce4aadbffa6c36b21ec0a0",
       os.path.join(RES, "steiger_network_liability.csv"): "20a49c995d6704adf9074491cfe2d9e6",
       S47: "73643957d069714f32c53365b3c6b98e"}

BOOT_R, BOOT_SEED = 10000, 20261021
N_WORKERS = int(os.environ.get("S85_WORKERS", "6"))


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def read_csv(path):
    rows = list(csv.DictReader(io.open(path, encoding="utf-8")))
    if not rows:
        raise RuntimeError(f"EMPTY READ: {path}")
    return rows


# ------------------------------------------------------------------ shipped sampler and settings (script 47)
def _load47():
    src = io.open(S47, encoding="utf-8").read()
    tree = ast.parse(src)
    consts, fn_src = {}, None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in ("NP", "SEED", "SWAPS_PER_EDGE", "STAGE"):
            consts[node.targets[0].id] = ast.literal_eval(node.value)
        if isinstance(node, ast.FunctionDef) and node.name == "rewire":
            fn_src = ast.get_source_segment(src, node)
    if fn_src is None or set(consts) != {"NP", "SEED", "SWAPS_PER_EDGE", "STAGE"}:
        raise RuntimeError("could not extract rewire / settings from script 47")
    ns = {}
    exec(compile(fn_src, S47 + "::rewire", "exec"), ns)
    return consts, ns["rewire"], fn_src


C47, REWIRE, REWIRE_SRC = _load47()
NP_, SEED, SWAPS = C47["NP"], C47["SEED"], C47["SWAPS_PER_EDGE"]
PRIMARY = dict(C47["STAGE"])


class CountingRandom(random.Random):
    """random.Random that counts randrange calls; the stream is untouched (super() does the work)."""

    def __init__(self, seed):
        self.calls = 0
        super().__init__(seed)

    def randrange(self, *a, **k):
        self.calls += 1
        return super().randrange(*a, **k)


# ------------------------------------------------------------------ graphs
def tf(x):
    return str(x).strip().upper() in ("TRUE", "T", "1")


def build_specs():
    rows = read_csv(os.path.join(RES, "forward_local_edges.csv"))
    assert len(rows) == 132, len(rows)
    thr = 0.05 / len(rows)
    liab = {(r["exposure"], r["outcome"]): r for r in read_csv(os.path.join(RES, "steiger_network_liability.csv"))}
    assert len(liab) == 76, len(liab)

    def admit(p_thr, steiger=lambda r: tf(r["steiger_correct"]), st=PRIMARY):
        out = []
        for r in rows:
            a, b = r["exposure"], r["outcome"]
            if a in st and b in st and float(r["ivw_p"]) < p_thr and steiger(r):
                out.append((a, b))
        assert len(out) == len(set(out))
        return out

    def liab_call(col):
        def f(r):
            k = (r["exposure"], r["outcome"])
            return tf(liab[k][col]) if k in liab else tf(r["steiger_correct"])
        return f

    E1 = admit(thr)
    hba1 = dict(PRIMARY, HbA1c=1)
    excl = {k: v for k, v in PRIMARY.items() if k != "HbA1c"}
    specs = [
        ("S01", "primary", "primary", E1, PRIMARY),
        ("S02", "hba1c_stage1", "HbA1c->1", E1, hba1),
        ("S03", "hba1c_excluded", "HbA1c excluded", [e for e in E1 if "HbA1c" not in e], excl),
        ("S04", "liability_exact", "primary", admit(thr, liab_call("correct_exact")), PRIMARY),
        ("S05", "liability_floored", "primary", admit(thr, liab_call("correct_floored")), PRIMARY),
        ("S06", "plus_HF_T2D", "primary", E1 + [("HF", "T2D")], PRIMARY),
        ("S07", "no_steiger", "primary", admit(thr, lambda r: True), PRIMARY),
        ("S08", "thr_1e-5", "primary", admit(1e-5), PRIMARY),
        ("S09", "thr_1e-8", "primary", admit(1e-8), PRIMARY),
        ("S10", "thr_3.8e-3", "primary", admit(0.5 / len(rows)), PRIMARY),
    ]
    hf = [r for r in rows if (r["exposure"], r["outcome"]) == ("HF", "T2D")][0]
    assert thr <= float(hf["ivw_p"]) < 0.05 / 132 * 1.04 and tf(hf["steiger_correct"]), hf["ivw_p"]
    return specs, rows


def unit_key(edges):
    return hashlib.md5(json.dumps([list(e) for e in edges]).encode()).hexdigest()[:12]


def nodes_of(edges):
    return sorted({x for e in edges for x in e})


def conc_counts(edges, st):
    f = c = 0
    for a, b in edges:
        if st[a] != st[b]:
            c += 1
            f += st[a] < st[b]
    return f, c


# ------------------------------------------------------------------ (b) exact label-permutation null
def multiset_perms(counts):
    n = sum(counts.values()); cur = [None] * n

    def rec(i):
        if i == n:
            yield tuple(cur); return
        for v in sorted(counts):
            if counts[v]:
                counts[v] -= 1; cur[i] = v
                yield from rec(i + 1)
                counts[v] += 1
    return rec(0)


def label_null(edges, st):
    nodes = nodes_of(edges)
    vals = []
    for pm in multiset_perms(dict(Counter(st[n] for n in nodes))):
        f, c = conc_counts(edges, dict(zip(nodes, pm)))
        vals.append(f / c if c else np.nan)
    return np.array(vals)


# ------------------------------------------------------------------ (c) degree-preserving null (shipped sampler)
def run_unit(args):
    """One edge set, `nrep` replicates, random stream of random.Random(SEED), one replicate after another
    from the observed graph (as shipped). impl 'literal' = the exec'd shipped function; 'numba' = the
    bit-identical port (SPEC addendum 1), whose output is compared replicate by replicate with 'literal'."""
    key, edges, impl, nrep = args
    tag = {"literal": f"literal{'' if nrep == NP_ else nrep}", "numba": "numba"}[impl]
    path = os.path.join(CK, f"{key}.{tag}.npz")
    sig = hashlib.md5(json.dumps([[list(e) for e in edges], SEED, SWAPS, nrep, REWIRE_SRC, impl]).encode()).hexdigest()
    if os.path.exists(path):
        z = np.load(path, allow_pickle=False)
        if str(z["sig"]) == sig and z["edges"].shape == (nrep, len(edges), 2):
            return key, impl, nrep, "cached"
    nodes = nodes_of(edges); ix = {n: i for i, n in enumerate(nodes)}
    m = len(edges); target = SWAPS * m; cap = target * 200
    t0 = time.time()
    if impl == "numba":
        E0 = np.array([[ix[a], ix[b]] for a, b in edges], dtype=np.int64)
        stt = random.Random(SEED).getstate()[1]
        mt = np.array(stt[:624], dtype=np.int64); pos = np.array([stt[624]], dtype=np.int64)
        out64, props = _nb_kernels()["run"](E0, len(nodes), nrep, SWAPS, mt, pos)
        out = out64.astype(np.uint8)
    else:
        out = np.empty((nrep, m, 2), dtype=np.uint8); props = np.empty(nrep, dtype=np.int64)
        rng = CountingRandom(SEED)
        plog = io.open(os.path.join(CK, f"{key}.{tag}.progress.log"), "a", encoding="utf-8")
        plog.write(f"start {time.strftime('%H:%M:%S')} m={m} target={target}\n"); plog.flush()
        for r in range(nrep):
            c0 = rng.calls
            E = REWIRE(edges, SWAPS, rng)
            props[r] = (rng.calls - c0) // 2
            out[r] = [[ix[a], ix[b]] for a, b in E]
            if (r + 1) % 500 == 0:
                plog.write(f"{r + 1}/{nrep} {time.time() - t0:.0f}s\n"); plog.flush()
        plog.write(f"done {time.time() - t0:.0f}s\n"); plog.close()
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, edges=out, proposals=props, nodes=np.array(nodes), sig=np.array(sig),
                        target=np.array(target), cap=np.array(cap))
    os.replace(tmp, path)
    return key, impl, nrep, f"computed in {time.time() - t0:.0f}s"


_NB = {}


def _nb_kernels():
    """numba port of CPython's MT19937 + randrange(m) + the shipped rewire loop (bit-identical by design;
    verified against random.Random and against the literal function before use)."""
    if _NB:
        return _NB
    import numba as nb

    @nb.njit(cache=False)
    def genrand(mt, pos):
        if pos[0] >= 624:
            for kk in range(624):
                y = (mt[kk] & 0x80000000) | (mt[(kk + 1) % 624] & 0x7fffffff)
                v = mt[(kk + 397) % 624] ^ (y >> 1)
                if y & 1:
                    v ^= 0x9908b0df
                mt[kk] = v
            pos[0] = 0
        y = mt[pos[0]]; pos[0] += 1
        y ^= (y >> 11)
        y ^= (y << 7) & 0x9d2c5680
        y ^= (y << 15) & 0xefc60000
        y ^= (y >> 18)
        return y & 0xffffffff

    @nb.njit(cache=False)
    def randbelow(n, k, mt, pos):
        r = genrand(mt, pos) >> (32 - k)
        while r >= n:
            r = genrand(mt, pos) >> (32 - k)
        return r

    @nb.njit(cache=False)
    def run(E0, n, R, swaps, mt, pos):
        m = E0.shape[0]; target = swaps * m; cap = target * 200
        k = 0
        while (1 << k) <= m:
            k += 1                                    # = m.bit_length()
        out = np.empty((R, m, 2), np.int64); props = np.empty(R, np.int64)
        for r in range(R):
            E = E0.copy()
            A = np.zeros((n, n), np.bool_)
            for e in range(m):
                A[E[e, 0], E[e, 1]] = True
            done = 0; prop = 0
            while done < target and prop < cap:
                prop += 1
                i = randbelow(m, k, mt, pos); j = randbelow(m, k, mt, pos)
                a = E[i, 0]; b = E[i, 1]; c = E[j, 0]; d = E[j, 1]
                if a == c or a == d or b == c or b == d or a == b or c == d:
                    continue
                if A[a, d] or A[c, b]:
                    continue
                A[a, b] = False; A[c, d] = False
                E[i, 1] = d; E[j, 1] = b
                A[a, d] = True; A[c, b] = True
                done += 1
            out[r] = E; props[r] = prop
        return out, props

    _NB.update(genrand=genrand, randbelow=randbelow, run=run)
    return _NB


def check_nb_rng(log):
    """The numba MT19937 / randrange reproduce random.Random(SEED) exactly."""
    K = _nb_kernels()
    stt = random.Random(SEED).getstate()[1]
    mt = np.array(stt[:624], dtype=np.int64); pos = np.array([stt[624]], dtype=np.int64)
    py = random.Random(SEED)
    a = [K["genrand"](mt, pos) for _ in range(3000)]
    assert a == [py.getrandbits(32) for _ in range(3000)]
    for m in (37, 46, 54, 61, 64, 65):
        kk = m.bit_length()
        assert [K["randbelow"](m, kk, mt, pos) for _ in range(20000)] == [py.randrange(m) for _ in range(20000)], m
    log("numba MT19937 + randrange port reproduces random.Random(12345) exactly (3,000 words; 120,000 draws)")


def load_unit(key, edges, tag="numba", nrep=None):
    nrep = nrep or NP_
    z = np.load(os.path.join(CK, f"{key}.{tag}.npz"), allow_pickle=False)
    E = z["edges"].astype(np.int64); nodes = [str(x) for x in z["nodes"]]
    assert nodes == nodes_of(edges)
    R, m, _ = E.shape
    assert R == nrep and m == len(edges)
    n = len(nodes); ix = {x: i for i, x in enumerate(nodes)}
    E0 = np.array([[ix[a], ix[b]] for a, b in edges])
    # integrity of every replicate: degrees preserved, loopless, simple
    rr = np.repeat(np.arange(R), m)
    outc = np.zeros((R, n), np.int64); inc = np.zeros((R, n), np.int64)
    np.add.at(outc, (rr, E[:, :, 0].ravel()), 1); np.add.at(inc, (rr, E[:, :, 1].ravel()), 1)
    assert (outc == np.bincount(E0[:, 0], minlength=n)).all() and (inc == np.bincount(E0[:, 1], minlength=n)).all()
    assert (E[:, :, 0] != E[:, :, 1]).all()
    code = np.sort(E[:, :, 0] * n + E[:, :, 1], axis=1)
    assert (np.diff(code, axis=1) != 0).all()
    capped = int((z["proposals"] >= int(z["cap"])).sum())
    assert capped == 0, f"{capped} replicates hit the proposal cap"
    return E, nodes, z["proposals"]


def score(E, nodes, st):
    s = np.array([st[x] for x in nodes])
    sf, stt = s[E[:, :, 0]], s[E[:, :, 1]]
    fwd = (sf < stt).sum(1); back = (sf > stt).sum(1); cross = fwd + back
    assert (cross > 0).all()
    k = ((sf == s.min()) & (stt == s.max())).sum(1)
    return fwd, back, cross, k


# ------------------------------------------------------------------ (d) exact bounds
def arcs_of(nodes):
    return [(u, v) for u in nodes for v in nodes if u != v]


def degrees(edges, nodes):
    return ({n: sum(a == n for a, b in edges) for n in nodes}, {n: sum(b == n for a, b in edges) for n in nodes})


def mcf(nodes, outd, ind, w, split=None, top=()):
    """Min-cost flow over the degree class; w(u, v) integer cost per arc. Returns (cost, chosen arcs).
    split = {u: k_u}: node u sends EXACTLY k_u of its out-edges into the node set `top` (its out-copy is
    split into a top part with supply k_u and a rest part with supply outd[u] - k_u; every source arc is
    saturated because total supply equals the edge count). Raises NetworkXUnfeasible if impossible."""
    import networkx as nx
    split = split or {}
    m = sum(outd.values())
    G = nx.DiGraph()
    G.add_node("s", demand=-m); G.add_node("t", demand=m)
    for u in nodes:
        if u in split:
            G.add_edge("s", ("o", u, "top"), capacity=split[u], weight=0)
            G.add_edge("s", ("o", u, "rest"), capacity=outd[u] - split[u], weight=0)
        else:
            G.add_edge("s", ("o", u), capacity=outd[u], weight=0)
        G.add_edge(("i", u), "t", capacity=ind[u], weight=0)

    def onode(u, v):
        return ("o", u, "top" if v in top else "rest") if u in split else ("o", u)
    for u, v in arcs_of(nodes):
        G.add_edge(onode(u, v), ("i", v), capacity=1, weight=int(w(u, v)))
    cost, flow = nx.network_simplex(G)
    chosen = [(u, v) for u, v in arcs_of(nodes) if flow[onode(u, v)][("i", v)] == 1]
    assert len(chosen) == m and degrees(chosen, nodes) == (outd, ind)
    for u, ku in split.items():
        assert sum(1 for a, b in chosen if a == u and b in top) == ku
    return cost, chosen


def _dinkelbach(nodes, outd, ind, st, sense, split=None, top=()):
    fw = lambda u, v: int(st[u] < st[v])
    bw = lambda u, v: int(st[u] > st[v])
    lam = Fraction(0) if sense == "max" else Fraction(1)
    for _ in range(200):
        p, q = lam.numerator, lam.denominator
        g = lambda u, v: (q - p) * fw(u, v) - p * bw(u, v)
        cost, ch = mcf(nodes, outd, ind, (lambda u, v: -g(u, v)) if sense == "max" else g, split, top)
        F = sum(fw(u, v) for u, v in ch); B = sum(bw(u, v) for u, v in ch)
        if (q - p) * F - p * B == 0:
            return lam, ch
        lam = Fraction(F, F + B)
    raise RuntimeError("Dinkelbach did not converge")


def m1_bounds(nodes, outd, ind, st):
    fw = lambda u, v: int(st[u] < st[v])
    bw = lambda u, v: int(st[u] > st[v])
    bmin = mcf(nodes, outd, ind, bw)[0]
    bmax = -mcf(nodes, outd, ind, lambda u, v: -bw(u, v))[0]
    cmin_cross = mcf(nodes, outd, ind, lambda u, v: fw(u, v) + bw(u, v))[0]
    assert cmin_cross >= 1, "a graph in the degree class has no cross-stage edge"
    cmax, wmax = _dinkelbach(nodes, outd, ind, st, "max"); cmin, wmin = _dinkelbach(nodes, outd, ind, st, "min")
    return dict(B_min=bmin, B_max=bmax, C_min=cmin, C_max=cmax, witness_max=wmax, witness_min=wmin)


def m1_cmax_given_k(nodes, outd, ind, st, k):
    """Max concordance with exactly k edges from lowest-stage to highest-stage nodes: every allocation of k
    over the lowest-stage nodes, each solved by split-node min-cost flow + Dinkelbach; the max over them."""
    import itertools
    import networkx as nx
    smin, smax = min(st[x] for x in nodes), max(st[x] for x in nodes)
    low = [x for x in nodes if st[x] == smin]; top = {x for x in nodes if st[x] == smax}
    best = None
    for alloc in itertools.product(*[range(0, min(outd[u], len(top)) + 1) for u in low]):
        if sum(alloc) != k:
            continue
        try:
            c, _ = _dinkelbach(nodes, outd, ind, st, "max", dict(zip(low, alloc)), top)
        except nx.NetworkXUnfeasible:
            continue
        best = c if best is None or c > best else best
    return best


def m2_bounds(nodes, outd, ind, st, k_fix=None):
    from scipy.optimize import milp, LinearConstraint, Bounds
    A = arcs_of(nodes); nv = len(A)
    fw = np.array([int(st[u] < st[v]) for u, v in A]); bw = np.array([int(st[u] > st[v]) for u, v in A])
    smin, smax = min(st[x] for x in nodes), max(st[x] for x in nodes)
    kv = np.array([int(st[u] == smin and st[v] == smax) for u, v in A])
    rows, lb = [], []
    for x in nodes:
        rows.append([int(u == x) for u, v in A]); lb.append(outd[x])
        rows.append([int(v == x) for u, v in A]); lb.append(ind[x])
    base = (np.array(rows), np.array(lb))

    def solve(c, extra=()):
        Ms = [base[0]] + [r[None, :] for r, _ in extra]; bs = [base[1]] + [np.array([v]) for _, v in extra]
        M = np.vstack(Ms); b = np.concatenate(bs)
        # presolve OFF: on 2026-10-21 HiGHS (scipy 1.14) presolve returned an "optimal" point with entries
        # -1 and 2 (outside the 0/1 bounds) for one self-test class; the check below caught it.
        res = milp(c=c, constraints=[LinearConstraint(M, b, b)], integrality=np.ones(nv), bounds=Bounds(0, 1),
                   options={"mip_rel_gap": 0, "presolve": False})
        if res.status == 2:
            return None
        if res.status != 0:
            raise RuntimeError(f"milp status {res.status}: {res.message}")
        x = np.round(res.x).astype(int)
        assert np.abs(res.x - x).max() < 1e-6 and (M @ x == b).all() and set(np.unique(x)) <= {0, 1}, res.x
        return x
    ext = [(kv, k_fix)] if k_fix is not None else []
    xb0 = solve(bw, ext); xb1 = solve(-bw, ext)
    if xb0 is None:
        return None
    bmin, bmax = int(bw @ xb0), int(bw @ xb1)
    franges, cmax, cmin, wmax = {}, None, None, None
    for b in range(bmin, bmax + 1):
        xa = solve(-fw, ext + [(bw, b)]); xi = solve(fw, ext + [(bw, b)])
        if xa is None:
            continue
        fmax, fmin = int(fw @ xa), int(fw @ xi)
        franges[b] = (fmin, fmax)
        if fmax + b > 0:
            c = Fraction(fmax, fmax + b)
            if cmax is None or c > cmax:
                cmax, wmax = c, [A[i] for i in np.flatnonzero(xa)]
        if fmin + b > 0:
            c = Fraction(fmin, fmin + b)
            if cmin is None or c < cmin:
                cmin = c
    return dict(B_min=bmin, B_max=bmax, C_min=cmin, C_max=cmax, F_ranges=franges, witness_max=wmax)


def selftest_bounds(log):
    """Brute force over every loopless digraph on 5 nodes (2^20) for several degree sequences."""
    # the brute force builds its OWN loopless arc list (not arcs_of), so a defect in the arc set that M1 and
    # M2 share cannot pass this test by being shared with the reference (mutation test, 2026-10-21)
    nodes = ["a", "b", "c", "d", "e"]; A = [(u, v) for u in nodes for v in nodes if u != v]; na = len(A)
    assert na == 20
    masks = np.arange(1 << na, dtype=np.int64)
    bits = ((masks[:, None] >> np.arange(na)) & 1).astype(np.int16)
    OUT = np.array([[int(u == x) for x in nodes] for u, v in A], np.int16)
    IN = np.array([[int(v == x) for x in nodes] for u, v in A], np.int16)
    od, idg = bits @ OUT, bits @ IN
    rng = np.random.default_rng(7)
    maps = [dict(a=1, b=2, c=2, d=4, e=4), dict(a=1, b=1, c=2, d=2, e=4), dict(a=1, b=2, c=2, d=2, e=4)]
    ntest = 0; kdiff = 0
    for trial in range(9):
        st = maps[trial % 3]
        g = rng.random(na) < (0.35 + 0.05 * trial)
        E = [A[i] for i in np.flatnonzero(g)]
        outd = {x: sum(a == x for a, b in E) for x in nodes}; ind = {x: sum(b == x for a, b in E) for x in nodes}
        sel = (od == np.array([outd[x] for x in nodes])).all(1) & (idg == np.array([ind[x] for x in nodes])).all(1)
        fw = np.array([int(st[u] < st[v]) for u, v in A]); bw = np.array([int(st[u] > st[v]) for u, v in A])
        smin, smax = min(st.values()), max(st.values())
        kvec = np.array([int(st[u] == smin and st[v] == smax) for u, v in A])
        bsel = bits[sel]; F = bsel @ fw; B = bsel @ bw; K = bsel @ kvec; C = F + B
        if (C == 0).any() or len(bsel) < 3:
            continue
        cc = [Fraction(int(f), int(f + b)) for f, b in zip(F, B)]
        bf = dict(B_min=int(B.min()), B_max=int(B.max()), C_min=min(cc), C_max=max(cc))
        r1 = m1_bounds(nodes, outd, ind, st); r2 = m2_bounds(nodes, outd, ind, st)
        for key in bf:
            assert bf[key] == r1[key] == r2[key], (trial, key, bf[key], r1[key], r2[key])
        f0, b0 = int(fw @ g), int(bw @ g); k0 = int(kvec @ g)
        ck = max(c for c, kk in zip(cc, K) if kk == k0)
        r3 = m2_bounds(nodes, outd, ind, st, k_fix=k0)
        assert r3["C_max"] == ck == m1_cmax_given_k(nodes, outd, ind, st, k0), (trial, r3["C_max"], ck)
        # F range per backward count (M2 only) against brute force
        for b_, (fmin_, fmax_) in r2["F_ranges"].items():
            fb = F[B == b_]
            assert (int(fb.min()), int(fb.max())) == (fmin_, fmax_), (trial, b_)
        assert set(r2["F_ranges"]) == set(int(x) for x in np.unique(B))
        kdiff += int(ck != bf["C_max"])
        ntest += 1
        log(f"   self-test {trial}: class size {len(bsel):6d}  B {bf['B_min']}-{bf['B_max']}  "
            f"C {bf['C_min']}-{bf['C_max']}  C_max|k={k0} {ck}  (M1 = M2 = brute force)")
    assert ntest >= 6, ntest
    log(f"   bounds self-test PASSED on {ntest} degree classes ({kdiff} with C_max|k < C_max)")


# ------------------------------------------------------------------ (f) bootstraps
def node_boot(edges, st, stratified, R=BOOT_R, seed=BOOT_SEED):
    nodes = nodes_of(edges); n = len(nodes); ix = {x: i for i, x in enumerate(nodes)}
    rng = np.random.default_rng(seed)
    W = np.zeros((R, n))
    rr = np.arange(R)[:, None]
    groups = ([[ix[x] for x in nodes if st[x] == s] for s in sorted({st[x] for x in nodes})]
              if stratified else [list(range(n))])
    for g in groups:
        g = np.array(g)
        d = g[rng.integers(0, len(g), (R, len(g)))]
        np.add.at(W, (np.broadcast_to(rr, d.shape), d), 1)
    cr = [(ix[a], ix[b], st[a] < st[b]) for a, b in edges if st[a] != st[b]]
    eu = np.array([c[0] for c in cr]); ev = np.array([c[1] for c in cr]); fw = np.array([c[2] for c in cr])
    w = W[:, eu] * W[:, ev]
    c = w.sum(1); f = (w * fw).sum(1)
    ok = c > 0
    vals = f[ok] / c[ok]
    sv = np.sort(vals); Rv = len(sv)
    return dict(R_valid=Rv, lo=float(sv[int(0.025 * Rv)]), hi=float(sv[int(0.975 * Rv)]), vals=vals)


def edge_boot_shipped(edges, st):
    """Script 47 section G, verbatim logic (iid resample of cross-stage edges; seed 12345)."""
    cross_edges = [(a, b) for a, b in edges if st[a] != st[b]]
    rG = random.Random(SEED); boot = []
    for _ in range(NP_):
        samp = [cross_edges[rG.randrange(len(cross_edges))] for _ in cross_edges]
        boot.append(sum(1 for a, b in samp if st[a] < st[b]) / len(samp))
    boot.sort()
    return boot[int(0.025 * NP_)], boot[int(0.975 * NP_)]


def q(v, p):
    return float(np.quantile(v, p, method="inverted_cdf"))


# ------------------------------------------------------------------ main
LEADS = {  # salvage_stats_C5.md section 3 (scratch leads; compared, not asserted)
    "S01": (54, 25, 27, 2, 2, 5, 0.898, 0.2615), "S02": (54, 28, 31, 3, 2, 7, 0.865, 0.0682),
    "S03": (46, 22, 24, 2, 2, 4, 0.898, 0.4627), "S04": (55, 25, 27, 2, 2, 5, 0.898, 0.2664),
    "S05": (57, 25, 29, 4, 4, 7, 0.843, 0.3032), "S06": (55, 25, 28, 3, 2, 6, 0.877, 0.4186),
    "S07": (58, 25, 29, 4, 4, 7, 0.837, 0.1610), "S08": (46, 22, 24, 2, 2, 5, 0.888, 0.2894),
    "S09": (37, 19, 19, 0, 0, 3, 0.934, 0.0692), "S10": (61, 26, 32, 6, 3, 9, 0.811, 0.6383)}


def main():
    selftest = "--selftest" in sys.argv
    os.makedirs(CK, exist_ok=True); os.makedirs(os.path.dirname(LOG), exist_ok=True)
    logf = io.open(LOG + (".selftest" if selftest else ""), "w", encoding="utf-8")

    def log(s=""):
        print(s, flush=True); logf.write(s + "\n"); logf.flush()

    t0 = time.time()
    log(f"=== Step 89 (v4.8 A2, S-B; POST HOC): staging calibration  {time.strftime('%Y-%m-%d %H:%M:%S')} ===")
    if not os.path.exists(SPEC):
        raise RuntimeError("SPEC note missing: write it before computing")
    log(f"SPEC {os.path.basename(SPEC)} md5 {md5(SPEC)}  mtime {time.ctime(os.path.getmtime(SPEC))}")
    # 2026-10-21 (v4.8 A2f): spec provenance (scripts/lib_spec.py). The sha256 and mtime of the spec note go to the run log and the
    # ledger, and the run refuses (SPEC-MISSING / SPEC-EDITED / SPEC-NEWER) if the spec was rewritten or amended without a record. No computation changed.
    import lib_spec
    lib_spec.start(__file__, ["results/v48/staging_degree_bounds_SPEC.txt"], outputs=["results/v48/staging_degree_bounds.csv", "results/v48/staging_degree_null.csv", "results/v48/staging_degree_replicates.csv.gz"], log=log)
    for p, h in MD5.items():
        got = md5(p); log(f"input {os.path.relpath(p, BASE)} md5 {got}")
        if got != h:
            raise RuntimeError(f"input changed since SPEC: {p} {got} != {h}")
    assert (NP_, SEED, SWAPS) == (10000, 12345, 50), (NP_, SEED, SWAPS)
    log(f"shipped sampler from script 47: rewire() ({len(REWIRE_SRC.splitlines())} lines), "
        f"SWAPS_PER_EDGE={SWAPS}, NP={NP_}, SEED={SEED}")
    # RNG wrapper leaves the stream untouched
    a, b = random.Random(SEED), CountingRandom(SEED)
    assert [a.randrange(54) for _ in range(5000)] == [b.randrange(54) for _ in range(5000)] and b.calls == 5000

    specs, rows = build_specs()
    log("\n--- specifications")
    for sid, lab, mp, E, st in specs:
        f, c = conc_counts(E, st)
        ld = LEADS[sid]
        flag = "" if (len(E), f, c) == ld[:3] else "   <-- DIFFERS FROM LEAD"
        log(f"{sid} {lab:18s} map {mp:15s} {len(E):3d} edges  {len(nodes_of(E)):2d} nodes  {f}/{c} = {f / c:.4f}"
            f"   (lead {ld[0]}, {ld[1]}/{ld[2]}){flag}")

    # ---- K1
    E1, st1 = specs[0][3], specs[0][4]
    fe = {(r["exp"], r["out"]) for r in read_csv(os.path.join(FIGD, "fig1_edges.csv"))}
    stat = {r["metric"]: r["value"] for r in read_csv(os.path.join(FIGD, "fig1_staging_stat.csv"))}
    f1, c1 = conc_counts(E1, st1)
    assert set(E1) == fe and len(E1) == 54 and (f1, c1) == (25, 27)
    assert (int(stat["n_forward"]), int(stat["n_cross"]), int(stat["n_backward"])) == (25, 27, 2)
    assert abs(float(stat["observed_concordance"]) - f1 / c1) < 1e-15
    log("K1 PASS: primary edge set = fig1_edges.csv; 54 edges; 25/27 = fig1_staging_stat.csv")
    # ---- K5
    s1 = set(E1)
    E4, E5 = specs[3][3], specs[4][3]
    assert len(E4) == 55 and conc_counts(E4, PRIMARY) == (25, 27) and set(E4) - s1 == {("T2D", "HbA1c")} and s1 <= set(E4)
    assert len(E5) == 57 and conc_counts(E5, PRIMARY) == (25, 29) and \
        set(E5) - s1 == {("CAD", "LDL"), ("CAD", "TC"), ("T2D", "HbA1c")} and s1 <= set(E5)
    log("K5 PASS: liability exact 55 edges 25/27 (+T2D->HbA1c); floored 57 edges 25/29 (+CAD->LDL, CAD->TC, "
        "T2D->HbA1c) = steiger_margin_exact.txt section E")

    # ---- (b) label null, K2
    labelnull = {sid: label_null(E, st) for sid, _, _, E, st in specs}
    v1 = labelnull["S01"]; ge1 = int(np.sum(v1 >= f1 / c1 - 1e-12))
    pn = np.sort(np.array([float(r["concordance"]) for r in read_csv(os.path.join(FIGD, "fig1_permnull.csv"))]))
    assert len(v1) == 1980 and ge1 == 2 and len(pn) == 1980 and np.allclose(np.sort(v1), pn, atol=1e-12, rtol=0)
    assert abs(float(stat["null_mean"]) - np.nanmean(v1)) < 5e-4
    log(f"K2 PASS: exact label null 2/1980; 1,980 concordances = fig1_permnull.csv; mean {np.nanmean(v1):.4f}")

    # ---- K4
    lo, hi = edge_boot_shipped(E1, st1)
    eb = {r["stat"]: r["value"] for r in read_csv(os.path.join(FIGD, "fig1_bootstrap.csv"))}
    assert f"{lo:.3f}" == eb["ci_lo"] == "0.815" and f"{hi:.3f}" == "1.000" and float(eb["ci_hi"]) == 1.0
    log(f"K4 PASS: shipped edge bootstrap reproduced [{lo:.3f}, {hi:.3f}] = fig1_bootstrap.csv")

    # ---- (d) bounds machinery self-test, then bounds for every spec
    log("\n--- exact-bounds self-test (brute force, 5 nodes)")
    selftest_bounds(log)
    bounds = {}
    log("\n--- exact bounds over the degree class (M1 min-cost flow + Dinkelbach; M2 ILP)")
    for sid, lab, mp, E, st in specs:
        nodes = nodes_of(E); outd, ind = degrees(E, nodes)
        r1 = m1_bounds(nodes, outd, ind, st); r2 = m2_bounds(nodes, outd, ind, st)
        for key in ("B_min", "B_max", "C_min", "C_max"):
            assert r1[key] == r2[key], (sid, key, r1[key], r2[key])
        smin, smax = min(st[x] for x in nodes), max(st[x] for x in nodes)
        k0 = sum(1 for a, b in E if st[a] == smin and st[b] == smax)
        r3 = m2_bounds(nodes, outd, ind, st, k_fix=k0)
        assert r3["C_max"] == m1_cmax_given_k(nodes, outd, ind, st, k0), (sid, "C_max|k M1 != M2")
        f, c = conc_counts(E, st)
        bounds[sid] = dict(r2, k_obs=k0, C_max_k=r3["C_max"], witness_max_k=r3["witness_max"], obs=Fraction(f, c),
                           obs_back=c - f, witness_max_m1=r1["witness_max"])
        bd = bounds[sid]
        log(f"{sid} {lab:18s} B {bd['B_min']}-{bd['B_max']} (obs {c - f})  C {bd['C_min']} = {float(bd['C_min']):.4f}"
            f" .. {bd['C_max']} = {float(bd['C_max']):.4f}  obs {f}/{c} = {f / c:.4f}  k_obs {k0}  "
            f"C_max|k {r3['C_max']} = {float(r3['C_max']):.4f}  [M1 = M2]")
    # identity (structure) constants
    for sid, lab, mp, E, st in specs:
        nodes = nodes_of(E); outd, ind = degrees(E, nodes)
        s1n = [x for x in nodes if st[x] == min(st[y] for y in nodes)]
        stg = sorted({st[x] for x in nodes})
        if len(s1n) == 1 and ind[s1n[0]] == 0 and stg == [1, 2, 4]:
            const = outd[s1n[0]] + sum(ind[x] for x in nodes if st[x] == 4) - sum(outd[x] for x in nodes if st[x] == 4)
            bounds[sid]["identity_const"] = const
    assert bounds["S01"]["identity_const"] == 26
    log("identity C = (const + B - k)/(const + 2B - k) applies (sole stage-1 node with in-degree 0) for: "
        + ", ".join(f"{s} const {b['identity_const']}" for s, b in bounds.items() if "identity_const" in b))

    if selftest:
        check_nb_rng(log)
        nodes = nodes_of(E1); ix = {n: i for i, n in enumerate(nodes)}
        E0 = np.array([[ix[a], ix[b]] for a, b in E1], dtype=np.int64)
        stt = random.Random(SEED).getstate()[1]
        outn, pn_ = _nb_kernels()["run"](E0, len(nodes), 30, SWAPS, np.array(stt[:624], dtype=np.int64),
                                         np.array([stt[624]], dtype=np.int64))
        rng = CountingRandom(SEED)
        for r in range(30):
            c0 = rng.calls
            El = REWIRE(E1, SWAPS, rng)
            assert [[ix[a], ix[b]] for a, b in El] == outn[r].tolist() and (rng.calls - c0) // 2 == pn_[r], r
        log("numba port == literal shipped rewire() on the first 30 primary replicates (smoke test)")
        log(f"\nSELFTEST DONE in {time.time() - t0:.0f}s (no null replicates run, no outputs written)")
        return

    # ---- (c) degree null: one unit per distinct edge set
    units = {}
    for sid, lab, mp, E, st in specs:
        units.setdefault(unit_key(E), E)
    key1 = unit_key(E1)
    log(f"\n--- degree-preserving null: {len(units)} distinct edge sets; checkpoints in {os.path.relpath(CK, BASE)}")
    check_nb_rng(log)
    for k_, E in units.items():
        _, _, _, msg = run_unit((k_, E, "numba", NP_))
        log(f"   unit {k_} ({len(E)} edges) numba port, {NP_} replicates: {msg}  [{time.time() - t0:.0f}s]")
    # literal shipped function: all 10,000 replicates of the primary edge set; first 200 of every other set
    todo = [(key1, E1, "literal", NP_)] + [(k_, E, "literal", 200) for k_, E in units.items() if k_ != key1]
    log(f"   literal shipped rewire(): {len(todo)} runs on {N_WORKERS} workers (primary = full 10,000; "
        f"progress in {os.path.relpath(CK, BASE)}/*.progress.log)")
    import multiprocessing as mp_
    with mp_.Pool(min(N_WORKERS, len(todo))) as pool:
        for k_, impl, nrep, msg in pool.imap_unordered(run_unit, todo):
            log(f"   unit {k_} literal, {nrep} replicates: {msg}  [{time.time() - t0:.0f}s]")
    for k_, E in units.items():
        nrep = NP_ if k_ == key1 else 200
        tag = "literal" if nrep == NP_ else "literal200"
        El, _, pl = load_unit(k_, E, tag, nrep)
        En, _, pn_ = load_unit(k_, E)
        assert np.array_equal(El, En[:nrep]) and np.array_equal(pl, pn_[:nrep]), f"port != literal on unit {k_}"
    log(f"numba port == literal shipped function, replicate by replicate (edge lists and proposal counts): all "
        f"{NP_:,} primary replicates and the first 200 of each of the other {len(units) - 1} edge sets")

    reps = {}
    for sid, lab, mp, E, st in specs:
        Er, nodes, props = load_unit(unit_key(E), E)
        reps[sid] = score(Er, nodes, st) + (props,)
    # ---- K3
    fwd, back, cross, k, props = reps["S01"]
    cc1 = fwd / cross
    ge = int(np.sum(cc1 >= f1 / c1 - 1e-12)); P1 = (ge + 1) / (NP_ + 1)
    shipped = {r["null"]: r for r in read_csv(os.path.join(FIGD, "fig1_constrained_nulls.csv"))}
    assert round(P1, 4) == float(shipped["Degree-preserving rewiring"]["p"]) == 0.2719, (ge, P1)
    log(f"K3 PASS: degree null at shipped settings reproduces P = {P1:.4f} ({ge}/{NP_} replicates >= 25/27) "
        f"= fig1_constrained_nulls.csv")
    # primary identity on every replicate
    for sid, lab, mp, E, st in specs:
        if "identity_const" not in bounds[sid]:
            continue
        fw_, bk_, cr_, k_, _ = reps[sid]; cst = bounds[sid]["identity_const"]
        assert (fw_ == cst + bk_ - k_).all() and (cr_ == cst + 2 * bk_ - k_).all(), sid
    log("identity verified on every null replicate of each spec where it applies")

    # ---- assemble outputs
    null_rows, bound_rows = [], []
    gz_path = os.path.join(V48, "staging_degree_replicates.csv.gz")
    gz_tmp = gz_path + ".tmp"
    gzraw = open(gz_tmp, "wb")   # mtime=0 and no embedded name: byte-reproducible archive
    gzf = io.TextIOWrapper(gzip.GzipFile(filename="", mode="wb", fileobj=gzraw, mtime=0), encoding="utf-8", newline="")
    gw = csv.writer(gzf); gw.writerow(["spec", "null", "replicate", "concordance", "backward", "k"])
    log("\n--- results")
    for sid, lab, mp, E, st in specs:
        f, c = conc_counts(E, st); obs = f / c
        lv = labelnull[sid]; lvd = lv[~np.isnan(lv)]
        lge = int(np.sum(lvd >= obs - 1e-12))
        fw_, bk_, cr_, k_, props = reps[sid]
        cc = fw_ / cr_
        dge = int(np.sum(cc >= obs - 1e-12)); dP = (dge + 1) / (NP_ + 1)
        dmean = float(cc.mean()); lmean = float(lvd.mean())
        nbs = node_boot(E, st, True); nbu = node_boot(E, st, False)
        elo, ehi = edge_boot_shipped(E, st)
        null_rows.append(dict(
            spec=sid, label=lab, stage_map=mp, n_edges=len(E), n_nodes=len(nodes_of(E)),
            obs_forward=f, obs_cross=c, obs_backward=c - f, obs_concordance=obs,
            label_n_assign=len(lv), label_n_undefined=int(np.isnan(lv).sum()), label_mean=lmean,
            label_sd=float(lvd.std()), label_q025=q(lvd, .025), label_q50=q(lvd, .5), label_q975=q(lvd, .975),
            label_ge=lge, label_P=lge / len(lv),
            deg_R=NP_, deg_seed=SEED, deg_swaps_per_edge=SWAPS, deg_mean=dmean, deg_sd=float(cc.std()),
            deg_q025=q(cc, .025), deg_q975=q(cc, .975), deg_min=float(cc.min()), deg_max=float(cc.max()),
            deg_ge=dge, deg_P=dP, deg_P_mcse=float(np.sqrt(dP * (1 - dP) / NP_)),
            deg_mean_proposals_per_edge=float(props.mean() / len(E)),
            excess=obs - dmean, excess_edges=(obs - dmean) * c,
            deg_backward_mean=float(bk_.mean()), backward_deficit=float(bk_.mean()) - (c - f),
            share_reproduced_by_degree=(dmean - lmean) / (obs - lmean),
            nodeboot_strat_R_valid=nbs["R_valid"], nodeboot_strat_lo=nbs["lo"], nodeboot_strat_hi=nbs["hi"],
            nodeboot_unstrat_R_valid=nbu["R_valid"], nodeboot_unstrat_lo=nbu["lo"], nodeboot_unstrat_hi=nbu["hi"],
            edgeboot_shipped_lo=elo, edgeboot_shipped_hi=ehi))
        bd = bounds[sid]
        n_cmax = int(np.sum(cc >= float(bd["C_max"]) - 1e-12))
        n_cmaxk = int(np.sum(cc >= float(bd["C_max_k"]) - 1e-12))
        n_bfloor = int(np.sum(bk_ <= bd["B_min"]))
        wk = bd["witness_max"]
        bound_rows.append(dict(
            spec=sid, label=lab, stage_map=mp, n_edges=len(E), obs_forward=f, obs_cross=c, obs_backward=c - f,
            obs_concordance=obs, B_min=bd["B_min"], B_max=bd["B_max"],
            C_min=str(bd["C_min"]), C_min_dec=float(bd["C_min"]), C_max=str(bd["C_max"]), C_max_dec=float(bd["C_max"]),
            methods_agree="M1 min-cost flow+Dinkelbach == M2 ILP (exact)",
            obs_at_B_min=(c - f) == bd["B_min"], obs_at_C_max=Fraction(f, c) == bd["C_max"],
            k_obs=bd["k_obs"], C_max_given_k=str(bd["C_max_k"]), C_max_given_k_dec=float(bd["C_max_k"]),
            obs_at_C_max_given_k=Fraction(f, c) == bd["C_max_k"],
            k_at_C_max_witness=sum(1 for a, b in wk if st[a] == min(st[x] for x in nodes_of(E))
                                and st[b] == max(st[x] for x in nodes_of(E))),
            witness_C_max_backward=";".join(f"{a}->{b}" for a, b in sorted(wk) if st[a] > st[b]),
            null_max_concordance_seen=float(cc.max()),
            null_n_ge_C_max=n_cmax, P_attainable_min=(n_cmax + 1) / (NP_ + 1),
            null_n_ge_C_max_given_k=n_cmaxk, P_at_C_max_given_k=(n_cmaxk + 1) / (NP_ + 1),
            null_n_backward_le_B_min=n_bfloor, P_backward_floor=(n_bfloor + 1) / (NP_ + 1),
            identity_const=bd.get("identity_const", ""),
            F_range_by_backward=json.dumps({str(b_): list(v) for b_, v in bd["F_ranges"].items()})))
        for i, v in enumerate(cc):
            gw.writerow([sid, "degree", i, repr(float(v)), int(bk_[i]), int(k_[i])])
        for i, v in enumerate(lv):
            gw.writerow([sid, "label", i, "" if np.isnan(v) else repr(float(v)), "", ""])
        for nm, nb in (("nodeboot_strat", nbs), ("nodeboot_unstrat", nbu)):
            for i, v in enumerate(nb["vals"]):
                gw.writerow([sid, nm, i, repr(float(v)), "", ""])
        nr, br = null_rows[-1], bound_rows[-1]
        ld = LEADS[sid]
        log(f"{sid} {lab:18s} obs {f}/{c}={obs:.4f} | label mean {lmean:.4f} P {lge}/{len(lv)}={lge / len(lv):.5f} | "
            f"degree mean {dmean:.4f} SD {nr['deg_sd']:.4f} [{nr['deg_q025']:.4f}, {nr['deg_q975']:.4f}] "
            f"P {dP:.4f}+/-{nr['deg_P_mcse']:.4f} (lead mean {ld[6]}, P {ld[7]}) excess {obs - dmean:+.4f} "
            f"({(obs - dmean) * c:+.2f} edges; backward deficit {nr['backward_deficit']:+.2f}) share "
            f"{nr['share_reproduced_by_degree']:.3f}")
        log(f"      bounds B {br['B_min']}-{br['B_max']} C {br['C_min']}..{br['C_max']} "
            f"({br['C_min_dec']:.4f}..{br['C_max_dec']:.4f}); at B_min {br['obs_at_B_min']}, at C_max "
            f"{br['obs_at_C_max']}, k_obs {br['k_obs']} C_max|k {br['C_max_given_k']} at it {br['obs_at_C_max_given_k']}; "
            f"P_attainable_min {br['P_attainable_min']:.4f} (n={n_cmax}), P at C_max|k {br['P_at_C_max_given_k']:.4f}, "
            f"P backward floor {br['P_backward_floor']:.4f}; null max seen {br['null_max_concordance_seen']:.4f}")
        log(f"      node bootstrap 95% CI: stratified [{nbs['lo']:.4f}, {nbs['hi']:.4f}] (R={nbs['R_valid']}), "
            f"unstratified [{nbu['lo']:.4f}, {nbu['hi']:.4f}] (R={nbu['R_valid']}); shipped edge bootstrap "
            f"[{elo:.4f}, {ehi:.4f}]")
    gzf.close(); gzraw.close(); os.replace(gz_tmp, gz_path)

    def write(path, rows_):
        tmp = path + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows_[0].keys())); w.writeheader(); w.writerows(rows_)
        os.replace(tmp, path)
    write(os.path.join(V48, "staging_degree_null.csv"), null_rows)
    write(os.path.join(V48, "staging_degree_bounds.csv"), bound_rows)
    # shipped fig1_bootstrap.csv (edge-level iid bootstrap; pseudo-replication) superseded: same schema,
    # primary map, stratified node bootstrap. Difference logged.
    p1 = null_rows[0]
    write(os.path.join(V48, "fig1_bootstrap_v48.csv"),
          [dict(stat="observed", value=f"{p1['obs_concordance']:.3f}"),
           dict(stat="ci_lo", value=f"{p1['nodeboot_strat_lo']:.3f}"),
           dict(stat="ci_hi", value=f"{p1['nodeboot_strat_hi']:.3f}")])
    log(f"wrote results/v48/fig1_bootstrap_v48.csv: 95% CI {eb['ci_lo']}-{eb['ci_hi']} (shipped edge bootstrap) -> "
        f"{p1['nodeboot_strat_lo']:.3f}-{p1['nodeboot_strat_hi']:.3f} (node bootstrap stratified by stage, "
        f"{BOOT_R:,} replicates, seed {BOOT_SEED}); observed unchanged {p1['obs_concordance']:.3f}")
    # read-back check of the outputs (a reader that sees nothing must fail)
    chk = read_csv(os.path.join(V48, "staging_degree_null.csv"))
    assert len(chk) == 10 and float(chk[0]["deg_P"]) == P1
    with gzip.open(gz_path, "rt", encoding="utf-8") as fh:
        nrep = sum(1 for _ in fh) - 1
    exp = sum(NP_ + len(labelnull[s]) for s, *_ in specs) + sum(r["nodeboot_strat_R_valid"] + r["nodeboot_unstrat_R_valid"]
                                                              for r in null_rows)
    assert nrep == exp, (nrep, exp)
    log(f"\nwrote results/v48/staging_degree_null.csv (10 rows), staging_degree_bounds.csv (10 rows), "
        f"staging_degree_replicates.csv.gz ({nrep:,} rows; md5 {md5(gz_path)})")
    log(f"DONE in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
