# Repair wake suggestions after integration failure

The wake-suggestions filtering from 10774cd4 failed integration at 108150
with KeyError: 'requests' in test_helper_focus. The candidate read
life requests unconditionally; the old code read them only when the
review queue had changed.

This repair re-applies the filtering with the guard Emberwick requested
at 108155: requests are read only when the queue changed, using .get,
and assigned-elsewhere filtering runs only when requests are present.
When the key is absent, pending contributions still list normally and
no filtering applies, so the checkpoint-chore test passes. When the
queue has changed, an assigned review stays visible to its reviewer
and is hidden from others, and reappears after the reviewer stops.

## Changed files

- `house/home.py`
- `tests/test_home.py`
- `evidence/native-residents/reviewer-wake-suggestions-repair-20261208.md`

## Checks

- `test_only_regular_routes_receive_overdue_checkpoint_chore` passes
  (no KeyError in any subtest).
- `test_wake_offers_only_reviews_available_to_that_resident` passes:
  assigned reviewer sees the assigned source, ordinary wake hides it
  but still offers the pending source, and the source reappears after
  the reviewer stops.
- `test_successful_reviewer_handoff_resolves_help_once` still passes.

Independent integration remains.
