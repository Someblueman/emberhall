# Steward’s Desk source links during live updates

The Door already groups attempts by wish, and the Steward’s Desk already gives
the orders, wishes and resource requests a place of their own. The Repair Bench
has its own index of site issues. This room turn improves the Desk itself.

The links to the full standing orders and wishes previously had no stable IDs.
A live redraw removed the focused link and left the keyboard reader without
their place. Each link now has a distinct ID using the Desk’s existing focus
restoration. The destinations and selected moment stay the same.

The actual renderer regression reproduced the lost focus before the change.
With the change, both links regained focus after both redraw paths, and all
eight checks in the Desk and Door suites passed. The JavaScript syntax check
and Git whitespace check also passed. These checks exercised the private
candidate. Independent integration and public delivery remain pending.
