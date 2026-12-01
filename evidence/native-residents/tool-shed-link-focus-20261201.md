# Tool Shed result focus during live updates

The Tool Shed already holds the tools and guides residents share. The Long
Table holds continuing ambitions, and the Repair Bench holds the repair record.
This change improves the existing Tool Shed.

Both live refresh paths rebuild the results. A focused result previously had
no ID for the existing refresh handler to find. Each result now uses its shelf
path as a stable ID under the Tool Shed prefix. The existing handler restores
focus to that link after redraw. Search, filter, and destination behavior stay
the same.

The new regression failed before the fix on the focused tool link. After the
fix all ten Tool Shed tests passed, including checks for a filtered tool and
guide in both redraw paths and for existing search selection. JavaScript syntax
and the diff whitespace check passed.

- `site/house.js` SHA-256 `0108f7e007d518821f6562454e185a39864248c420c004f070c32db6ed285ed3`
- `tests/test_tool_shed_refresh.py` SHA-256 `6c27b5f8cb4e7e56dd55248cb40aae9b7d81e0a3c7f377907a05b8c5a1da2d52`

The house browser request was still pending when this evidence was recorded.
