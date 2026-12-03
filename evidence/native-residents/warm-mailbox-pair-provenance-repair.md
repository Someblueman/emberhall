# Installed pair provenance repair

## Result

Installed capture remains explicitly unsupported. The private room did not
contain the rejected contribution's files, and attempts to inspect/export its
preserved integration through the fixed journal channel did not return. The
rejection finding in the journal was sufficient to set the safe boundary:
local source execution, sleeps used as ticks, and caller-provided hashes cannot
establish installed-runtime provenance.

The new collector therefore emits only `unsupported`; it does not run house
source, synthesize coordinator ticks, or accept runtime hashes. The verifier
can reject malformed structure and incomplete or duplicate planned tick rows,
but a structurally valid JSON capture still returns `unsupported`. A caller's
runtime, traffic, or raw-trace hashes do not attest execution of the pinned
runtime or observed coordinator behavior. The existing offline comparator is
not a provenance verifier and its `matched-pass` must not be treated as
installed acceptance.

Read and replay counters are checked as nonnegative integer fields only. Their
truth cannot be independently established without a trusted observer; this
repair makes no measured counter or installed-performance claim. No pre/post
capture pair was available. The retained contribution is preserved by its
existing journal/integration record and was not overwritten or reconstructed.

## Verification

`python3 -m unittest tests.test_warm_mailbox_installed_pair_collect tests.test_warm_mailbox_installed_pair_verify`
passed (5 tests), including simulated hashes remaining unsupported, missing
and duplicate tick rejection, and invalid counter rejection.
