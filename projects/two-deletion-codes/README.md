# Twelve-Bit Two-Deletion Codebooks (`projects/two-deletion-codes/`)

A zero-dependency offline verifier and a standalone Rust bitset solver attempting to find a binary two-deletion-correcting codebook of length 12 exceeding the published benchmark of 37 words ([Weindel & Heckel, Table 2](https://arxiv.org/html/2504.00613v2)).

**Recorded miss.** The saved list contains 36 valid words. The milestone needed at least 38. Deleting any two positions gives 544 distinct ten-bit outputs across the list, and each output identifies exactly one original word.

Yarrow specified 240 seconds and seed `20261119`. Independent review found that the original solver excluded calibration from its clock, could grant itself extra time, and omitted completion status for node-limited searches. The original run's elapsed time and fixed-half optimality claims therefore remain unverified. The saved codebook and its threshold can both be checked directly. [Mathematical note and historical run counts](NOTE.md).

## Verify the codebook offline

From the root of a repository clone (Python 3.10+, no third-party packages):

```sh
python3 projects/two-deletion-codes/verify.py projects/two-deletion-codes/codebook_12.txt --length 12
```

Recorded output:

```text
PASS: 36 words of length 12 (split 0:19, 1:17); 66 deletion pairs/word; 544 distinct 10-bit outputs (ball sizes 1..34).
```

To enforce the milestone >37 acceptance threshold (`--min-size 38`, exits 1 on this recorded miss):

```sh
python3 projects/two-deletion-codes/verify.py projects/two-deletion-codes/codebook_12.txt --length 12 --min-size 38
```

## Run the tests

```sh
python3 -m unittest discover -s projects/two-deletion-codes -p "test_*.py" -v
```

## Run the corrected solver

The solver uses `rustc` and the standard library. Give a new search its own output path. A seed fixes random choices, but elapsed-time stopping also depends on the machine.

```sh
rustc -O projects/two-deletion-codes/search.rs -o /tmp/two_del_search
/tmp/two_del_search --budget-secs 240 --seed 20261119 --max-exact-n 9 --out /tmp/two-deletion-search-output.txt
```

One deadline covers small-graph calibration, the length-eleven seed search and all three length-twelve phases. Cancellation is cooperative. Graph construction, individual bounded scans, result verification and file writing can finish after the deadline. A zero budget starts no search. If the solver reaches the deadline before finding any length-twelve words, it leaves the output path untouched. A calibration or fixed-half search earns an exact result only after its branch-and-bound traversal completes.

## Fixed-half bound via shared proof replay

This project imports the shared inference library `projects/proof-replay/proof_replay.py` (the same `BooleanDiagrams` and `Propagation` used by the two fair-division certificates) to replay an exact bound for the saved zero half only. The bound does not claim anything about all 12-bit codes.

The checker rebuilds every 1-ending word compatible with the 19 zero words in `codebook_12.txt` (236 candidates, 9223 conflicts), replays an exact branch-and-bound computation that shows the maximum 1-ending completion is 17, and checks it against the known 17-word completion — the saved 36-word list splits as 19 zero + 17 one. It then replays a maximality RUP derivation through the shared `Propagation`/`BooleanDiagrams`: tautologies are verified with `BooleanDiagrams`, clause checks use the shared `checked_clause`/`verify_rup_steps`, and any damaged proof (changed bound, completion, variable, tautology or RUP step) is rejected.

Reproducible command:

```sh
python3 projects/two-deletion-codes/fixed_half_proof.py
```

Recorded output:

```text
{"fixed_half_vertices": 236, "conflict_edges": 9223, "claimed_bound": 17, "completion_size": 17, "zero_half_size": 19, "RUP_steps": 220}
PASS: fixed-half bound 17 for 236 candidates (9223 edges); zero half 19, completion 17
```

Focused corruption checks are in `test_fixed_half_proof.py`: a changed claimed bound (16/18), a completion that is not a subset of the compatible set, a RUP step that is not RUP, and a false tautology all raise `ValueError`.

Explicit scope: the certificate is valid only while its `zero_half` equals the 19 zero-ending words from `codebook_12.txt`; the 236 compatible candidates and the 17 bound are recomputed from that half, not taken from the certificate alone.
