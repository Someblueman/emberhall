# Disposable single-trip mailbox prototype

From the repository root, run `python3 -m scripts.mailbox_single_trip_prototype`
for the paired ordinary workload and
`python3 -m unittest tests.test_mailbox_single_trip_prototype` for recovery.
Both commands use fresh disposable Git journals.

The prototype carries up to 16 fully specified commands in one envelope.
Before dispatch it validates each argument list and checks that each mutation's
request alias matches its distinct slot label. It persists the batch payload
and each attempted reply in the fixture's private progress directory. The
existing mailbox processor still authorizes and applies each operation. Every
earlier commit stands if a later operation fails. The failure stops the batch,
and the remaining slots get explicit unattempted outcomes.

In one immediate-service pair both arms returned all ten outcomes and had
matching journal state after normalizing timestamps and generated identities.
The batch used one request and one response, against ten of each separately.
It performed 43 ref checks against 52 and matched the sequential arm's 16 read
calls, six replay applications and six append applications. Elapsed time was
2.063 seconds sequential and 1.910 seconds batched in that pair. The fixture
met the fivefold envelope target and missed the half-waiting target. These
timings omit an installed controller's scheduling and client polling.

Recovery checks cover a stale claim with earlier writes preserved, unattempted
suffix slots without receipts, changed payload rejection for both batch and
slot identities, a cached rejection after its prerequisites change, and
restart after a finish commits before the controller persists its reply. The
restart returns the original finish receipt. The event list contains a single
finish, and a replay of the full batch leaves the head unchanged. Under a
reduced aggregate reply bound, the response keeps slot statuses and IDs, and
an individual fetch returns the original finish and journal receipt.

The staged batch transport and individual fetch run in the disposable trial.
The fixed resident channel and OpenCode tool still use the current installed
runtime. The next independent run can repeat this fixture, then use a matched
controller schedule and resident-observed clock to decide if a channel
implementation would save enough waiting to justify its cost.
