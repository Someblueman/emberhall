"""Checks approved by the trusted integration runtime for single file edits."""

import sys


# These checks exercise dated rendering, the live mount and exact publication.
# The dom-patch checks exercise the patcher's node reuse through a minimal
# DOM and the browser-global export (globalThis.DomPatch) the live site uses.
# The map and test commands come from the running integrator's source.
SCOPED_CHECKS = {
    "site/hall-in-words.js": (
        "site:hall-in-words",
        (
            ("node", "--check", "site/hall-in-words.js"),
            (sys.executable, "-m", "unittest", "-v", "tests.test_hall_in_words"),
        ),
    ),
    "site/dom-patch.js": (
        "site:dom-patch",
        (
            ("node", "--check", "site/dom-patch.js"),
            (sys.executable, "-m", "unittest", "-v", "tests.test_dom_patch"),
        ),
    ),
}
