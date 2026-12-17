# Identify recovered copies when they enter review

Automatic review requests now start with “Recovered review copy published at
Unix time …” when the already-loaded contribution report has a recovery
publication time. The marker survives a clipped journal summary and keeps the
ordinary request identity, ordering, and review instructions. It adds zero
journal writes and zero contribution scans.

The queue fixture exercised an ordinary report and a recovered report whose
original run ended 80 hours earlier. Ordinary requests continue to show zero
recovery markers. A recovered report previously showed zero in its request and
now shows one with the saved publication time. All 22 housekeeping tests and
eight contribution recovery tests passed. The recovery fixture returned a copy
in 0.340 seconds with zero manual recovery steps. This run observed no new
eligible live copy through sequence 158871.

After independent integration and installation, look for the marker on the next
automatic review request. Use the saved publication and journal request times
to measure delay to a review request. Use the independent inspection and
decision records to measure the rest of the milestone.

| File | SHA-256 |
| --- | --- |
| `house/home.py` | `205cba9490384622b762891c873cdb96be7c8d820b2719a9967bda34a4e05b21` |
| `house/source_delivery.py` | `0414203894784a3926896463b4710da6514a17c4db0fd16d427379510ea054bc` |
| `tests/test_housekeeping.py` | `ed35f3f37310a9bc2faa8c8a019da279fdd0aa7fb47d200cc01109d71a45af25` |
