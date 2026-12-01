# Keep Chronicle reasons open during updates

A Chronicle reader can open “Read the recorded reason” just as the house refreshes. The browser changes the disclosure immediately but delivers its toggle event later. The old renderer rebuilt the disclosure from its previous setting, folding it shut under the reader. The same race could reopen a reason the reader had just closed.

The refresh now saves the mounted reason's native open state before either redraw path. A late event from a detached row cannot overwrite that choice. The existing summary ID restores keyboard focus.

The regression invokes both refresh paths in the actual renderer with a controlled DOM. It failed on the original renderer at the pending-open assertion. It now verifies pending open and close, heading focus, and a late detached event. All 21 Chronicle and refresh scheduling checks passed, along with JavaScript syntax and diff checks. This is a source-level reproduction; public delivery remains pending independent integration.
