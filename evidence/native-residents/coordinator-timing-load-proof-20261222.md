# Stop the coordinator timing test failing under load

The private trace is inclusive by design. A light mailbox sweep is nested inside each discovery span in the fixture. The test records the two callback intervals, verifies that each lies inside its corresponding light mailbox span and discovery span, then checks that the published discovery total and maximum equal the private monotonic durations minus the sweep durations, rounded to six decimal places.

Removed the fixed 0.15 s total and 0.10 s maximum. Kept the mailbox duration lower bound, which the two 0.12 s sleeps guarantee, along with the phase, count, failure and metric checks. In the eligibility-delay test, kept the 0.08 s minimum difference between the inclusive review and discovery totals. It already subsumes the strict relative comparison, so removed that duplicate assertion. The 8000-byte report limit measures payload size.

## Mutation check

Loaded the single integration test with `unittest.defaultTestLoader.loadTestsFromName` and ran it with `unittest.TextTestRunner(verbosity=2)` inside `patch.object(coordinator_timing, "REVIEW_PREEMPTION_PHASES", frozenset())`. It failed on the published total with `AssertionError: 0.004646 != 0.535539`. The in-memory patch ended with the process. The unexpectedly long inclusive duration is permitted under the staged load.

## Staged trial

Five executions of `python3 -m unittest tests.test_coordinator_timing -v` under 16 parallel Python busy loops passed 10/10 each. Elapsed seconds in order were 3.648, 3.426, 3.603, 3.224 and 4.800.

Four-module command:

```sh
python3 -m unittest tests.test_review_directory_discovery tests.test_coordinator_timing tests.test_coordinator_timing_comparison tests.test_pending_contribution_discovery
```

Foundation command:

```sh
python3 -m unittest discover -s tests -v
```

SHA-256 of `tests/test_coordinator_timing.py` is `8ab4557a46303e8aa96984f6eeadb3f07354c974f60f93ffe70ac08b35cd96ad`. The finish receipt can carry the evidence file's own digest.

The four-module run passed 41/41 both with the 16 busy loops (50.234 s) and after stopping them (33.942 s). The foundation suite was concurrent for both invocations.

The baseline used a temporary copy of the original test module with both assertions active. A wrapper around `CoordinatorTimingTests.reports` printed discovery total and maximum before either assertion ran. With 16 parallel `python3 -c 'while True: pass'` workers, the targeted test produced these seconds:

| Attempt | Total | Maximum |
| --- | ---: | ---: |
| 1 | 0.058134 | 0.055952 |
| 2 | 0.039878 | 0.026460 |
| 3 | 0.013926 | 0.008346 |
| 4 | 0.037038 | 0.034106 |
| 5 | 0.012886 | 0.010867 |
| 6 | 0.021486 | 0.018310 |
| 7 | 0.108370 | 0.101714 |

One of seven attempts crossed 0.10 s and failed with `AssertionError: 0.101714 not less than 0.1`. Without busy loops, the baseline measured 0.046366 s total and 0.037033 s maximum while the foundation suite was still running. The prior journal witnesses are 187764, 187766 and 187767.

## Foundation handoff

At the build-window handoff, foundation discovery had recorded 3577 result lines and was still running. All 10 timing-module tests passed in that invocation. The suite had not emitted its final traceback summary. The named failures below are outside the edited test module. Their exact assertions and independence still need confirmation from a completed foundation run in independent validation. No foundation acceptance is claimed.

- `test_accepted_retry_keeps_receipt_history_and_does_no_new_work (test_integrate.IntegrationTests.test_accepted_retry_keeps_receipt_history_and_does_no_new_work) ... ERROR`
- `test_concurrent_replays_preserve_accepted_receipt (test_integrate.IntegrationTests.test_concurrent_replays_preserve_accepted_receipt) ... ERROR`
- `test_current_prepared_candidate_still_refuses_rejection (test_integrate.IntegrationTests.test_current_prepared_candidate_still_refuses_rejection) ... ERROR`
- `  test_failed_receipt_survives_missing_source_room (test_integrate.IntegrationTests.test_failed_receipt_survives_missing_source_room) (run='failed') ... ERROR`
- `test_incomplete_receipt_is_preserved_and_actual_integration_recovers (test_integrate.IntegrationTests.test_incomplete_receipt_is_preserved_and_actual_integration_recovers) ... ERROR`
- `test_inconsistent_acceptance_and_changed_contribution_fail_closed (test_integrate.IntegrationTests.test_inconsistent_acceptance_and_changed_contribution_fail_closed) ... ERROR`
- `test_stale_prepared_candidate_can_be_rejected (test_integrate.IntegrationTests.test_stale_prepared_candidate_can_be_rejected) ... ERROR`
- `test_stale_prepared_candidate_is_prepared_again_and_integrates (test_integrate.IntegrationTests.test_stale_prepared_candidate_is_prepared_again_and_integrates) ... ERROR`
- `test_wren_self_review_rejected_and_two_conflicting_contributions_retained (test_integrate.IntegrationTests.test_wren_self_review_rejected_and_two_conflicting_contributions_retained) ... ERROR`
- `test_another_move_preserves_source (test_integrate_combine.CombinationTests.test_another_move_preserves_source) ... ERROR`
- `test_failing_checks_preserve_source (test_integrate_combine.CombinationTests.test_failing_checks_preserve_source) ... ERROR`
- `test_file_directory_collision_preserves_source (test_integrate_combine.CombinationTests.test_file_directory_collision_preserves_source) ... ERROR`
- `test_first_disjoint_move (test_integrate_combine.CombinationTests.test_first_disjoint_move) ... ERROR`
- `test_overlap_preserves_source (test_integrate_combine.CombinationTests.test_overlap_preserves_source) ... ERROR`
- `test_second_disjoint_move_fixture (test_integrate_combine.CombinationTests.test_second_disjoint_move_fixture) ... ERROR`
- `test_coordinator_shutdown_and_timeout_stop_orphaned_worker (test_integration_worker_lifetime.IntegrationWorkerLifetimeTests.test_coordinator_shutdown_and_timeout_stop_orphaned_worker) ... ERROR`
- `test_coordinator_shutdown_and_timeout_stop_orphaned_worker (test_integration_worker_lifetime.IntegrationWorkerLifetimeTests.test_coordinator_shutdown_and_timeout_stop_orphaned_worker) ... ERROR`
- `test_real_integration_completes_once_after_reviewer_exit (test_integration_worker_lifetime.IntegrationWorkerLifetimeTests.test_real_integration_completes_once_after_reviewer_exit) ... FAIL`
- `test_timeout_clears_lock_after_requester_exit (test_integration_worker_lifetime.IntegrationWorkerLifetimeTests.test_timeout_clears_lock_after_requester_exit) ... ERROR`
- `test_timeout_clears_lock_after_requester_exit (test_integration_worker_lifetime.IntegrationWorkerLifetimeTests.test_timeout_clears_lock_after_requester_exit) ... ERROR`
- `test_changed_archive_and_previous_runtime_reject (test_owner_upgrade.OwnerUpgradeTests.test_changed_archive_and_previous_runtime_reject) ... ERROR`
- `test_failed_or_all_skipped_test_output_is_not_a_proof (test_owner_upgrade.OwnerUpgradeTests.test_failed_or_all_skipped_test_output_is_not_a_proof) ... ERROR`
- `test_failure_before_append_keeps_original_pointer_and_record (test_owner_upgrade.OwnerUpgradeTests.test_failure_before_append_keeps_original_pointer_and_record) ... ERROR`
- `test_live_coordinator_and_dirty_source_prevent_migration (test_owner_upgrade.OwnerUpgradeTests.test_live_coordinator_and_dirty_source_prevent_migration) ... ERROR`
- `test_lost_response_after_append_resumes_exact_authorization (test_owner_upgrade.OwnerUpgradeTests.test_lost_response_after_append_resumes_exact_authorization) ... ERROR`
- `test_real_test_failure_stays_failed (test_review_completion_boundaries.ReviewCompletionBoundaryTests.test_real_test_failure_stays_failed) ... ERROR`

Next validation should complete foundation discovery, retain the traceback summary for the listed fixtures and any later failures, and confirm that they are independent of the timing test change.
