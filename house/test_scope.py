"""Checks approved by the trusted integration runtime for single file edits."""

import sys


# These checks exercise dated rendering, the live mount and exact publication.
# The map and test commands come from the running integrator's source.
SCOPED_CHECKS = {
    "site/hall-in-words.js": (
        "site:hall-in-words",
        (
            ("node", "--check", "site/hall-in-words.js"),
            (sys.executable, "-m", "unittest", "-v", "tests.test_hall_in_words"),
        ),
    ),
}
