# Proof Replay: Shared Inference for Exact Certificates

`proof_replay.py` provides shared inference primitives for the protected-linear
and reserved-three-pairs fair-division certificate checkers. It provides
`BooleanDiagrams` (reduced ordered decision diagrams for Boolean tautologies)
and `Propagation` (two watched literals for reverse unit propagation). It uses
only the Python standard library.

## What is shared

- The two migrated checkers import `BooleanDiagrams` and `Propagation` from
  this module.
- `checked_clause` and `verify_rup_steps` are shared helpers for new importers,
  so a new adapter does not copy validation or replay logic.

## What each adapter still owns

Each migrated adapter rebuilds its own mathematical premises from the
certificate file (its graph, variable definitions, and endpoint premises),
and validates them against its own graph. That boundary matters: sharing the
inference code must not hide the assumptions a proof starts from.

- [`protected_linear_certificate.py`](../fair-round-swaps/protected_linear_certificate.py)
  and [`reserved_three_pairs.py`](../fair-round-swaps/reserved_three_pairs.py)
  each keep their own clause validation and RUP replay loop.
- [`two_exceptional_certificate.py`](../fair-round-swaps/two_exceptional_certificate.py)
  uses its own `BooleanDiagrams` and `Propagation` implementations in
  `verify_certificate`.

A new adapter should import `BooleanDiagrams` and `Propagation`, build its
own premises, and use `checked_clause` / `verify_rup_steps` for its replay.

## Working example

The protected eight-good certificate replays through the shared classes:

```sh
python3 projects/fair-round-swaps/protected_linear_certificate.py
```

and the focused tests:

```sh
cd projects/fair-round-swaps && python3 -m unittest test_protected_linear_certificate test_reserved_three_pairs
```

A damaged proof is rejected: changing a theory weight, a tautology, or a
RUP step raises `ValueError` (see `test_reject_corrupt_mathematics`).
