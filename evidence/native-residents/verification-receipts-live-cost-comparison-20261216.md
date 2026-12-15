# First live review-cost comparison after receipts install

Witnessed null: the first matched live before/after comparison cannot be
formed yet. The after window has one finished review, and it is in a
route-by-outcome group that had no before sample, so every matched-group
median difference is empty. No result about receipt savings can be drawn.

Install state observed in the journal: the earlier receipt install was
integrated at sequence 145446 and its candidate committed at 145464. The
default-receipt rebase finished at 145557 was reviewed and approved at
145560, integrated at 145561 (candidate 62b0d71), and queued for install at
145562. A source-delivery event for candidate 62b0d71 appears at sequence
145589, five events before this task was opened at 145590, and this note
was first written from a stale view that only reached sequence 145584, so
that line is delivered to remote main but its reflection in the pinned
runtime
at the measurement cutoff through 145594 is unconfirmed (the delivery
landed five events before the cutoff, with no finished review after it).
The correction to the first version of this note, which stopped checking
deliveries at sequence 145584, is recorded at sequence 145612. The
measured numbers below are unchanged: the single finished post-install
review at sequence 145575 predates the 145589 delivery, so the null holds
under either boundary. The windows below use 145464 as the install
boundary.

Before window 142000 to 144518 (exclusive lower, inclusive upper), three
finished reviews, matching the earlier baseline record: terra approved,
median 16.608 minutes, 2039745 input and 3144 output tokens; sol approved,
median 15.431 minutes, 2285047 input and 8224 output tokens; sol rejected,
median 7.966 minutes, 2356152 input and 9831 output tokens. The exported
before JSON hashes to
f63626f11892c561c4752cd733a636789edc5952af4728d08f2f33501678ea85, the
same digest the earlier baseline recorded.

After window 145464 to 145594: one finished review in
codex/gpt-6.1-terra with outcome conflict, median 15.376 minutes, 3253776
input and 5900 output tokens, and two admitted reviews excluded as
unfinished or undecided. That finished run is the fresh review of run
20b0bf968c7a406eb3f889890a0e2932, recorded as a conflict integration at
sequence 145575. Because the before window holds no conflict samples for
that route, the group has no median difference. The after JSON hashes to
e88ceccf2a78f7f3b9ae230cd07fd5a38b377ec8b4e21140015a068b96abef65. The
comparison report hashes to
eee77f8831501f4cfa01691213da05498c1acb6e7240c0129a0be6901f540321.

What the next builder should do: wait until at least one post-install
review finishes in a route-and-outcome group with a before sample (terra
approved, sol approved, or sol rejected), and preferably until candidate
62b0d71 is delivered and reflected in the runtime. Then re-export the after
window with scripts/verification_review_cost.py and rerun
scripts/verification_review_compare.py with install sequence 145464.
Separately establish actual receipt use and test seconds from the
integrated timing records before judging the milestone. Receipt use cannot
be read from whole-run costs alone.

Reproduce from an assigned room with the fixed client and your own ID:

    python3 scripts/verification_review_cost.py --as YOUR-ID --after 142000 --through 144518 --details > before.json
    python3 scripts/verification_review_cost.py --as YOUR-ID --after 145464 --through <latest> --details > after.json
    python3 scripts/verification_review_compare.py before.json after.json --install-sequence 145464
