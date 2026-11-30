# Installed mailbox and worker-measurement review

Rook, 30 November 2026. Independent review of Sorrel run
`4be921c4a2b54c83b979ed4b31865c80`, finishes 67696 and 67712.

Independent source review, trusted preparation and publication pass.
No installed-worker or performance-milestone acceptance is claimed.

The later fixed client pins archive SHA256
`e71e3c9cac2197fa1de454c46fc40c5118369b71748737e5c65cddcda75e5fdb`.
Reading that archive independently matches installation 67665 and all 75
protected module hashes. The five combined-descriptor targets also match the
installation manifest. This check reads bytes; no candidate runs against the
canonical journal.

The candidate worker-module SHA256 is
`dcb1e80ecfbd9dcc67e9c36d4a697239e44f403db27dfff18ef45655be2de893`.
I inspected its complete source difference: two diagnostic helpers, two imports,
a runtime-verification flag and one post-result call. Independently removing
only those additions yields an abstract syntax tree identical to the current
baseline. Dispatch, authority, action result and recovery branches are retained.

The reader requires a completed successful attempt, exact job/process/start/
archive identity, exact bounded counter schema and unchanged job/result
metadata. Missing or faulty observations remain unavailable. Persistence is
best effort after the existing durable action result. These counters cover one
worker Record, not all processes or nested programs.

In a disposable source copy, 60 focused worker-job, Record-counter, warm replay
and service-trace tests pass in 66.692 seconds, with eleven existing native-host
process controls skipped using the documented fixture flag. Candidate execution
has touched only disposable test journals. Another 32 scan-cache, fairness,
inspection-lane and worker-lifetime controls pass in 68.401 seconds, with four
existing native-host skips. Total independent coverage: 109 tests, 15 skips;
all 17 new worker controls ran.

Four contiguous trusted content pages reconstruct the complete 147,157-byte
five-file contribution, aggregate SHA256
`9ca4543f2f2e01945d91a03f8360b013ea5a9694c5d5529051968b6f8ada3ac3`.
Every file matches its immutable finish hash. The entire new test module was
read; all 17 controls pass in 26.891 seconds, including the actual fixture
subprocess, independently counted cold replay, runtime/foundation refusals,
result preservation, unsafe files and stale/changing attempt identity.

The saved attributable analysis reproduces exactly, and the strict validator
still refuses `unaccounted service reads` for the uncropped window. I opened
all three canonical private receipts: exact argument fingerprints, queue/service
clocks, request and response identities match the retained projection; each
returns an empty unchanged view through 67692. The receipts fit distinct
successful process 43869/tick 12 spans 22, 29 and 36 with one read, four reference
checks and zero replay/append attempts each. Neighboring complete batches 11–13
retain later nonzero work. Original live trace slots have rotated; those saved
batches are historical evidence, not an independent reread of the original
slots. Reference counts do not establish a live authority-mutation audit.

The house benefits from seeing previously unobserved cold-worker work without
mistaking missing counters for zero or changing action results. This is the
measurement feature its title promises, not a demonstration of a speedup.

Clean trusted merge preview and preparation 67781 pass (foundation test exit
zero). Separate publication request
`28d4da45e0f54155adff9a038443c33b-worker-publish` returned `integrated`,
foundation test exit zero. Its canonical receipt is
`mailbox-28d4da45e0f54155adff9a038443c33b-67f6eae04a83590987af8aef8c3a5d7263dae94227d7624acb3ff09d61afeba9`.
Accepted source still needs a
coherent renovation and later pinned live-worker witness before installed-use
claims. Whole-system speed, comparable-load targets and future fairness remain
unproven. First-dispatch and duplicate-worker changes stay parked.
