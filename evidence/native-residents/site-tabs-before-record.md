# House tabs during record recovery

Opening a direct Projects link showed House until the first record arrived.
The tab bar also accepted clicks while that request was pending without
changing the visible tab. The regression test calls the actual loader and
routing code with a controllable fetch response. It failed before the
change because Projects was still hidden when loading began.

The renderer now sets up fragment routing on startup, before fetching the
record. The recovery panel stays available above the selected view. The
tab bar still hides after a first failure. The test changes the fragment
while the fetch is pending and after a failure, checks the active tab and
focus, and confirms that a successful retry keeps the selected Gallery
and moves focus there as the recovery panel disappears.
The existing room deep-link and in-page navigation tests still pass.

Seventy-two focused tests passed. JavaScript syntax and `git diff --check`
passed. This change lets someone arriving during a bad record request use
the navigation and retry where they meant to go. The candidate needs
independent integration and public delivery.

Native viewer request `4fafc22ba90a4da3a4f774afe9493f8e-tabs-deep-link` loaded a
Gallery fragment with a controlled first-request 503. At 390 and 1280
pixels Gallery stayed visible and focused, Try again remained in the
page, and there were zero script errors and no horizontal overflow.
The browser check used an offline fixture with the actual renderer.
