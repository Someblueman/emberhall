# Desk wish links open their matching Door lists

Each of the six “See attempts at the Door” links previously opened the
same room card. On current source each link carries its own destination.
The hash handler mounts the Door before opening and focusing the matching
summary. On first load it waits for the first record to render; the standard
Door address still focuses the room card. Closing a list is remembered across
updates even if the address still names it. The existing detached-toggle
guard remains in place.

The six Desk, Door, room-bookmark and skip-navigation suites passed 18
checks. They include the first-load route, all six wish targets, explicit
closure, the plain Door route, and the existing stale-toggle regression.
JavaScript syntax and whitespace checks passed. Independent integration and
public delivery remain.

The new link check fails against the baseline renderer, which returns the
plain Door address. The trusted export for the stopped contribution had
yet to return, so the reconciliation was implemented against current
source using the recorded behavior and the already integrated Door guard.
