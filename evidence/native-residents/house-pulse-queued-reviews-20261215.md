# House Pulse: queued work and waiting reviews (task house-pulse-queued-reviews-20261215)

What changed: `house/pulse.py` `resource_readings` now also reports
`queued_work` (ready tasks, install-queue depth) and `waiting_reviews`
(waiting source reviews, oldest wait in seconds), each with a source line.
Disk and recent-session fields are unchanged; missing snapshot fields read
as unknown. Tests added in `tests/test_pulse.py`.

Source check (fixture, observed 100): ready tasks 1 (one open+ready; one
claimed and one unqueued excluded), install queued 1 (review_install
present), waiting reviews 2 (one pending + one assigned; non-review and
done excluded), oldest wait 60 s (100 minus oldest at 40). All four match
the verified state recomputations asserted in the new test.

Before and after: fixture pulse JSON 681 bytes with 4 top-level keys,
now 1137 bytes with 6 keys. Pulse suite: before 4 tests in 0.041 s; after
6 tests passing in 0.034 s (fixture call about 0.001 s); no slowdown worth
noting.

Next builder: the pulse milestone still needs the journal 30-day growth
figure (currently an honest unknown) and any page rendering beyond JSON.
