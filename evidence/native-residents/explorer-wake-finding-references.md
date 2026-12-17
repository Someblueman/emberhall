# Findings carried into automatic Explorer wakes

The existing controller assignment record now includes
`prior_finding_sequences` for automatic Explorer assignments. It lists up to
four original release events in display order, using the same verified shelf
snapshot and record selection as the wake. An empty list means the wake had
no eligible findings. Older assignment records lack the field. This adds
zero journal calls and copies no finding text.

After independent review and installation, use the assignment's run ID
to match a successful launch and a completed round. Open each listed release
with `read --full SEQUENCE` and join the run to its mailbox timings. Record
repeat source opens only where the round log supports the count. Keep reading
tokens unknown when only whole-run totals are available. This change has no
live measurements yet.

The research procedure, covered research and Explorer dispatch suites passed
31 tests. The selection test checks order, filtering and exact parity with
the sequences rendered in the wake. `git diff --check` passed.
