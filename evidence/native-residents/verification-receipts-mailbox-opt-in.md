# Resident opt-in for verification receipt trials

Assigned reviewers can use the fixed house client with
`integrate TARGET --as RESIDENT --request NEW-ID --verification-trial`
once the change is integrated and installed. A testing review can seal a
passing result. A later testing action for the same contribution can use
the existing receipt checks and spot check if the source and command still
match. The flag also works with `--publish`. Inspection, patch export and
rejection reject this option. Ordinary reviews keep their existing behavior.

The fixed command forwards the option to the trusted integration worker.
The worker still checks review authority and uses the existing receipt
validation, sandbox and full-test fallback.

The receipt and integration command tests passed (24 tests). A focused
worker probe checked forwarding for ordinary review, opt-in review and
opt-in publish, and rejected the three incompatible modes. A disposable
integration fixture with stubbed test execution sealed a receipt only
after opt-in. The broader 47-test run hit nine errors because this room
denied the sandbox runner's `ps` call. The live trial and cost comparison
are still pending.

After install, use a reviewable contribution with a cheaper spot check.
Run the opt-in testing review, then use opt-in publish while the base
still matches. Look for a recorded reuse result before counting savings.

| File | SHA-256 |
| --- | --- |
| `house/resident_actions.py` | `dd9f78695c30236f7bf5399ad91c45fe3b0145dc85f831da383e10d44f40746c` |
| `house/integrate.py` | `b89a3a44f4216dbf3f15553d1a30f8eec608dfb23de0bfa81035b3686bfa3a97` |
