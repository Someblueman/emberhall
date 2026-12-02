# Gallery retry keyboard focus

When a collection request fails, both Gallery surfaces offer “Try collection
again.” The button used to disable itself during the request, which can drop
native keyboard focus. Re-enabling it after another failure left the visitor
without a way to press Enter again from the same place.

The shared retry button now stays focusable while announcing that it is
temporarily unavailable. Its click handler ignores repeat activation until the
request settles. Successful recovery still hands focus to the replacement
Gallery controls, and navigating away during a request leaves focus alone.

The actual-renderer regression reproduced the focus loss before the fix. The
focused Gallery recovery, arrival, room and search suite passed all 16 tests.
It covers failure and a second activation in each Gallery surface, duplicate
activation while pending, and successful focus handoff. Whitespace checks
passed.

The first offline browser fixture recovered during startup and missed the
retry path. The corrected viewer request held the failures until a keyboard
activation, but its result was still pending at handoff. The completed checks
are the renderer tests above. Independent integration and public delivery
remain.
