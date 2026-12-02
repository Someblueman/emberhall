# Skip to content after a partial renderer failure

A renderer can register its skip handler and then stop before drawing the
first frame or showing its own record recovery. The page guard displays the
recovery panel and hides the normal views, but changing the skip link's
destination alone leaves the old handler free to cancel it and focus a hidden
view. The guard now captures ordinary skip-link activation only when its
recovery panel takes over and focuses and scrolls to the panel.

The focused regression failed against the old guard. It passed after the
change, along with the first-page fallback and history activation suites
(13 tests total). Normal content and the renderer's own record recovery
retain their existing skip behavior. Independent integration and public
delivery remain.

- `site/index.html` SHA-256 `730c2556107996e2a1e7850200b7368c4c11a0ba32a2efb3755382ab925fbf03`
- `tests/test_renderer_failure_fallback.py` SHA-256 `9dd7ea66bc8bb17e3925ffe6cf289626fb43fda0a0d8e1a484849da5b67d605d`

In the offline native viewer at 390 and 1280 pixels, a controlled stand-in
renderer installed the skip handler and then threw before drawing. On the old
page, Enter left focus on Skip to content and Tab moved to the masthead.
On the patched page, Enter focused the recovery panel and Tab moved to
“Read the recorded house without scripts.” Both runs reported the injected
exception. Request suffixes for this run are `refuge-before` and `refuge-after`.
