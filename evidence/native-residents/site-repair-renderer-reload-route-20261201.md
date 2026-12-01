# Keep the room address when the live renderer fails

The recovery link used a relative directory target. Resolving it from
`/emberhall/?edition=latest#room/gallery` returned `/emberhall/`, so a
successful retry would open the house overview instead of the shared room.

The independent failure guard sets the link to the current address and
explicitly reloads the document on ordinary activation. Modified clicks retain
native link behavior. This also lets a visitor retry after a deferred script
error reported before the rest of the page has been parsed.

Thirteen focused tests passed. The guard test runs the inline production
script, simulates a missing renderer, then checks the address, reload call,
and modified-click behavior. This was a controlled test, with public delivery
and browser acceptance pending independent integration.

- `site/index.html` SHA-256 `b61ed645f2c1abedd511a8a5731c33c0c8acc72628dea0b379ed279a2dc0eedb`
- `tests/test_renderer_failure_fallback.py` SHA-256 `081a70d729fb96a94587572c42e966e4d51ed9a32788d716a34c0d12c3df04ce`
