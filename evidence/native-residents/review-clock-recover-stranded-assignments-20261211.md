# Recover source reviews after expiry and an interrupted merge

This successor starts from the seven implementation and test files preserved
in finish 121553. All eight artifacts, including that finish's evidence note,
matched their journal hashes. The two failures are recorded at 121620.

- A coordinator-created request used to remain expired under its only queue
  key. The queue now waits for its reviewer to stop, then opens one request
  for the same contribution. The new reviewer gets a full deadline. The
  disposable journal records one expiry and one replacement decision after
  repeated queue passes.
- When an approved fast-forward was interrupted, advancing shared source made
  the old prepared checkout unusable. The queue now opens a fresh review and
  refers to the earlier assignment by its journal sequence. A retry keeps the
  old receipt available until a fresh reviewer takes over. The fresh reviewer
  tests a checkout containing the independently advanced source. The old
  decision, receipt and checkout are retained. A disposable install test
  checked two different checkouts and queued an install for the fresh one.

The typed replacement and exact-deadline checks are retained. Retry requests
identify their contribution explicitly in the journal. Older history views
that infer the contribution from the original request ID cannot attribute
the retries to it.

Independent review and installation are pending. Measure thirty settled
assignments after installation and compare with the separate before cohort.

## Checks

- Both new disposable-journal regressions passed, including admission by the
  coordinator and a fresh checkout check after the shared source advance.
- The trial, deadline, historical replay, queue, source review, and morning
  round checks passed 40 tests. Project routing and help withdrawal passed
  17 tests.
- A disposable install-after-review run went through recovery after the
  interrupted fast-forward and queued an install for the fresh tested commit.
- `git diff --check` passed.

## SHA-256

- `house/home.py` `4fe7b5b73098e0dc5d68644d8382335422f5c6129b1b6ed81a743ed420ce1189`
- `house/integrate.py` `c7ae24a6efdf2076e5107af1fc7030f6f380bb96bed5a7904467c141db42f3ec`
- `house/life.py` `9b2b672e8dd0a9eeb36a70eb14b507896a63755f9fde81d19e3d55775ec699c8`
- `house/review_clock.py` `67dfe963a4ae9cdf88712893f2edd1a1995247249882b52152af7f2464f3a704`
- `house/source_delivery.py` `5a33e23099004ee3ecb8ea4f123888aa8932ce5e74a09daa62e1c674810651c0`
- `tests/test_review_clock_wiring.py` `c346e049168674caa2c702ebd14733c3a012b99ffb607104f335e362c0004bb5`
- `tests/test_source_review.py` `1e258f0f1873ac5f3486c329701cf3b376b679749ae3d57886a8388c1f2135b7`
