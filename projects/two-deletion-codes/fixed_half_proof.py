"""Fixed-half two-deletion bound via shared proof replay.

This checker rebuilds every 1-ending word compatible with the saved
19-word zero half from ``codebook_12.txt``, replays an exact
branch-and-bound upper bound (17) against the known 17-word completion,
and replays the maximality RUP proof through the shared
``BooleanDiagrams`` / ``Propagation`` from ``projects/proof-replay``.

Scope is fixed to the saved zero half only. The bound does not claim
anything about all 12-bit binary codes; it is a certificate for the
19 zero words in ``codebook_12.txt``.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proof-replay"))
from proof_replay import BooleanDiagrams, Propagation, need, checked_clause, verify_rup_steps  # noqa: E402

CODEBOOK_PATH = Path(__file__).resolve().parent / "codebook_12.txt"
FORMAT = "fixed-half-two-deletion-bound-v1"
LENGTH = 12


def parse_words(text: str) -> list[str]:
    words: list[str] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            words.append(line)
    return words


def two_deletion_subsequences(word: str) -> set[str]:
    n = len(word)
    out: set[str] = set()
    for i in range(n):
        for j in range(i + 1, n):
            out.add(word[:i] + word[i + 1 : j] + word[j + 1 :])
    return out


def saved_halves() -> tuple[list[str], list[str]]:
    """Return (zero_half, one_half) rebuilt from the saved codebook."""
    text = CODEBOOK_PATH.read_text(encoding="utf-8")
    words = parse_words(text)
    zero = [w for w in words if w.endswith("0")]
    one = [w for w in words if w.endswith("1")]
    need(len(zero) == 19, "saved zero half must have 19 words")
    need(len(one) == 17, "saved one half must have 17 words")
    need(all(len(w) == LENGTH for w in words), "codebook words must have length 12")
    return sorted(zero), sorted(one)


def build_compatible(zero_half: list[str]) -> list[str]:
    """All 1-ending 12-bit words compatible with zero_half.

    Compatible means its two-deletion ball is disjoint from every
    word in zero_half. The result is sorted for reproducibility.
    """
    zero_subs: set[str] = set()
    for w in zero_half:
        zero_subs.update(two_deletion_subsequences(w))
    compat: list[str] = []
    for v in range(1 << 11):
        bits = format(v, "011b")
        w = bits + "1"
        if w in zero_half:
            continue
        if two_deletion_subsequences(w) & zero_subs:
            continue
        compat.append(w)
    compat.sort()
    return compat


def build_adjacency(candidates: list[str]) -> list[set[int]]:
    """Conflict graph: edge iff candidates share a 10-bit subsequence."""
    n = len(candidates)
    subs = [two_deletion_subsequences(w) for w in candidates]
    buckets: dict[str, list[int]] = defaultdict(list)
    for idx, sset in enumerate(subs):
        for sub in sset:
            buckets[sub].append(idx)
    adj: list[set[int]] = [set() for _ in range(n)]
    for verts in buckets.values():
        if len(verts) > 1:
            for a in verts:
                for b in verts:
                    if a != b:
                        adj[a].add(b)
    return adj


def exact_max_independent_set(
    candidates: list[str],
    adj: list[set[int]],
    initial_best: list[int] | None = None,
    node_limit: int = 1_000_000,
) -> tuple[int, list[int]]:
    """Exact branch-and-bound (Tomita colouring) for MIS size.

    Returns (size, best_set) and raises ValueError if the search
    does not complete within node_limit. The initial_best gives a
    lower bound for pruning; without it the search still proves the
    optimum.
    """
    n = len(candidates)
    adj_mask = [0] * n
    for i in range(n):
        m = 0
        for j in adj[i]:
            m |= 1 << j
        adj_mask[i] = m
    compat_mask = [((1 << n) - 1) ^ (1 << i) ^ adj_mask[i] for i in range(n)]

    def color_order(p_mask: int):
        order: list[int] = []
        bounds: list[int] = []
        uncolored = p_mask
        color = 0
        while uncolored:
            color += 1
            rem = uncolored
            while rem:
                v = (rem & -rem).bit_length() - 1
                order.append(v)
                bounds.append(color)
                uncolored &= ~(1 << v)
                rem &= adj_mask[v]
        return order, bounds

    best_size = 0
    best_set: list[int] = []
    if initial_best is not None:
        best_set = list(initial_best)
        best_size = len(best_set)

    nodes = 0
    aborted = False
    start = time.time()
    # safety deadline: 60s wall clock, node limit dominates
    deadline = start + 60

    def expand(p_mask: int, cur_len: int, cur: list[int]):
        nonlocal best_size, best_set, nodes, aborted
        if aborted:
            return
        if nodes >= node_limit or time.time() >= deadline:
            aborted = True
            return
        nodes += 1
        if p_mask == 0:
            if cur_len > best_size:
                best_size = cur_len
                best_set = list(cur)
            return
        order, bounds = color_order(p_mask)
        cur_p = p_mask
        for idx in range(len(order) - 1, -1, -1):
            if cur_len + bounds[idx] <= best_size:
                return
            v = order[idx]
            if not (cur_p >> v) & 1:
                continue
            cur_p &= ~(1 << v)
            next_p = cur_p & compat_mask[v]
            cur.append(v)
            expand(next_p, cur_len + 1, cur)
            cur.pop()
            if aborted:
                return

    full = (1 << n) - 1
    expand(full, 0, [])
    need(not aborted, "exact search did not complete within node limit / deadline")
    return best_size, best_set


def _var_index(i: int) -> int:
    # candidate i (0-based) -> propositional variable 2..N+1
    return i + 2


def build_variables(n: int) -> list:
    """Build variable list: 1=true, 2..N+1 are candidates, N+2 is aux."""
    variables: list = [["true"]]
    for i in range(n):
        variables.append(["compat", i])
    # aux = var2 AND var3 (candidate 0 and 1)
    variables.append(["and", [2, 3]])
    return variables


def build_tautologies(n: int) -> list[list[int]]:
    aux = n + 2  # var index
    return [[-aux, 2], [-aux, 3], [-2, -3, aux]]


def build_proof(compatible: list[str], completion: list[str], adj: list[set[int]]) -> list[list[int]]:
    """Maximality RUP proof: -v for each v not in completion, then []."""
    n = len(compatible)
    idx_of = {w: i for i, w in enumerate(compatible)}
    need(all(w in idx_of for w in completion), "completion must be subset of compatible")
    comp_idx = {idx_of[w] for w in completion}
    need(len(comp_idx) == len(completion), "completion must have distinct words")
    remaining = [i for i in range(n) if i not in comp_idx]
    proof: list[list[int]] = []
    for i in remaining:
        proof.append([-_var_index(i)])
    proof.append([])
    return proof


def _formulas_clauses(
    variables: list,
    compatible: list[str],
    adj: list[set[int]],
    completion: list[str],
) -> list[tuple[int, ...]]:
    n = len(compatible)
    aux = n + 2
    size = len(variables)
    need(variables[0] == ["true"], "variable 1 must be true")
    need(size == n + 2, "variables size must be N+2")
    idx_of = {w: i for i, w in enumerate(compatible)}
    clauses: list[tuple[int, ...]] = [(1,)]
    # aux definition clauses for aux = (2 AND 3)
    need(variables[n + 1] == ["and", [2, 3]], "aux variable must be (2 AND 3)")
    clauses.extend([(-aux, 2), (-aux, 3), (aux, -2, -3)])
    # binary conflict clauses
    for a in range(n):
        for b in adj[a]:
            if a < b:
                clauses.append((-_var_index(a), -_var_index(b)))
    # completion unit clauses: select the known completion
    for w in completion:
        need(w in idx_of, "completion word not in compatible")
        clauses.append((_var_index(idx_of[w]),))
    # disjunction of remaining vertices: must pick one more to extend
    comp_idx = {idx_of[w] for w in completion}
    remaining = [i for i in range(n) if i not in comp_idx]
    need(remaining, "remaining must be non-empty for maximality premise")
    clauses.append(tuple(_var_index(i) for i in remaining))
    return clauses


def _verify_independent(compatible: list[str], completion: list[str], adj: list[set[int]]) -> None:
    idx_of = {w: i for i, w in enumerate(compatible)}
    comp_idx = [idx_of[w] for w in completion]
    for i, a in enumerate(comp_idx):
        for b in comp_idx[i + 1 :]:
            need(b not in adj[a], f"completion words conflict on {compatible[a]} / {compatible[b]}")


def _verify_combined_code(zero_half: list[str], completion: list[str]) -> None:
    """Combined 36 words must be a valid two-deletion code."""
    words = zero_half + completion
    need(len(words) == len(set(words)), "combined words must be distinct")
    seen: dict[str, str] = {}
    for w in words:
        subs = two_deletion_subsequences(w)
        for sub in subs:
            if sub in seen:
                raise ValueError(f"collision on {sub}: {seen[sub]} and {w}")
            seen[sub] = w


def verify_certificate(data: dict) -> dict:
    """Replay a fixed-half certificate. Raises ValueError on damage."""
    need(isinstance(data, dict), "certificate must be a dict")
    need(data.get("format") == FORMAT, "unknown certificate format")
    need(data.get("length") == LENGTH, "certificate length must be 12")
    # rebuild ground truth from saved codebook
    exp_zero, exp_one = saved_halves()
    zero_half = data.get("zero_half")
    completion = data.get("completion")
    compatible = data.get("compatible")
    claimed_bound = data.get("claimed_bound")
    variables = data.get("variables")
    tautologies = data.get("tautologies")
    proof = data.get("proof")

    need(isinstance(zero_half, list) and all(isinstance(w, str) for w in zero_half), "zero_half must be list of strings")
    need(sorted(zero_half) == exp_zero, "zero_half does not match saved 19-word half")
    need(isinstance(completion, list) and all(isinstance(w, str) for w in completion), "completion must be list of strings")
    need(sorted(completion) == sorted(exp_one), "completion does not match saved 17-word completion")
    need(isinstance(compatible, list) and all(isinstance(w, str) for w in compatible), "compatible must be list of strings")
    exp_compat = build_compatible(exp_zero)
    need(sorted(compatible) == exp_compat, "compatible list does not match rebuilt compatible set")

    need(type(claimed_bound) is int, "claimed_bound must be int")
    need(claimed_bound == len(completion), "claimed_bound must equal completion size (matching bound)")
    need(isinstance(variables, list), "variables must be list")
    need(isinstance(tautologies, list), "tautologies must be list")
    need(isinstance(proof, list), "proof must be list")

    # rebuild graph and exact bound
    n = len(exp_compat)
    adj = build_adjacency(exp_compat)
    # exact bound (lower bound given by known completion)
    idx_of = {w: i for i, w in enumerate(exp_compat)}
    initial = [idx_of[w] for w in completion if w in idx_of]
    best_size, _best = exact_max_independent_set(exp_compat, adj, initial_best=initial)
    need(best_size == claimed_bound, f"exact bound {best_size} does not match claimed {claimed_bound}")
    # also verify completion independent and maximal via graph (exact already implies)
    _verify_independent(exp_compat, completion, adj)
    _verify_combined_code(exp_zero, completion)

    # validate variables shape and rebuild formulas
    exp_vars = build_variables(n)
    need(variables == exp_vars, "variables do not match expected shape")
    size = len(variables)
    clauses = _formulas_clauses(variables, exp_compat, adj, completion)

    exp_proof = build_proof(exp_compat, completion, adj)
    need(proof == exp_proof, "proof does not match expected RUP derivation")

    propagation = Propagation()
    for cl in clauses:
        propagation.add(cl)

    # tautologies via shared BooleanDiagrams
    aux = n + 2
    diagrams = BooleanDiagrams({aux: ("and", (2, 3))})
    exp_tautologies = build_tautologies(n)
    need(tautologies == exp_tautologies, "tautologies do not match expected")
    for cl in tautologies:
        checked = checked_clause(cl, size)
        need(diagrams.tautology(checked), "claimed Boolean tautology is false")
        propagation.add(checked)

    # RUP proof via shared helper
    def _checked(cl, _idx):
        return checked_clause(cl, size)

    need(proof[-1] == [], "proof must conclude with empty clause")
    result = verify_rup_steps(propagation, proof, _checked)
    return {
        "fixed_half_vertices": n,
        "conflict_edges": sum(len(v) for v in adj) // 2,
        "claimed_bound": claimed_bound,
        "completion_size": len(completion),
        "zero_half_size": len(exp_zero),
        "compatible_size": n,
        "tautologies": len(tautologies),
        **result,
    }


def build_certificate() -> dict:
    """Build the fixed-half certificate for the current saved half."""
    zero_half, one_half = saved_halves()
    compatible = build_compatible(zero_half)
    adj = build_adjacency(compatible)
    n = len(compatible)
    variables = build_variables(n)
    tautologies = build_tautologies(n)
    proof = build_proof(compatible, one_half, adj)
    return {
        "format": FORMAT,
        "length": LENGTH,
        "zero_half": zero_half,
        "compatible": compatible,
        "claimed_bound": len(one_half),
        "completion": one_half,
        "variables": variables,
        "tautologies": tautologies,
        "proof": proof,
    }


def certificate() -> dict:
    return build_certificate()


def verified_proof() -> dict:
    return verify_certificate(certificate())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--certificate", type=Path, help="check a different certificate JSON file")
    args = parser.parse_args(argv)
    if args.certificate:
        try:
            data = json.loads(args.certificate.read_text(encoding="utf-8"))
            result = verify_certificate(data)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0
    else:
        result = verified_proof()
        print(json.dumps(result, indent=2))
        print(f"PASS: fixed-half bound {result['claimed_bound']} for {result['fixed_half_vertices']} candidates ({result['conflict_edges']} edges); zero half {result['zero_half_size']}, completion {result['completion_size']}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
