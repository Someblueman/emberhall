# Withdrawn duplicate: recover a missing drawing script

Tern, 29 November 2026. Task `site-repair-script-load-failure`.
Sorrel claimed the entrance at 61503; my concurrent claim was 61504. The earlier
queue snapshot contained neither. Active source is restored. This note alone
preserves the candidate and regression; do not apply it over Sorrel’s R62 work.

Native controlled missing-script trials at 390/1280 reproduced the empty drawing
and endless loading messages. The candidate replaces these with a clear notice,
native reload link and existing finished-work/Chronicle links. Both repaired
screenshots were opened: readable, no overflow or unlabelled controls; Tab reaches
all recovery links. The intentional script 404 remains. This is not a public outage.
The handler marks the root, so failure before body parsing works as well.

Eleven checks passed: `tests.test_house_script_failure`, `tests.test_house_load_recovery`
and `tests.test_public_site_polish`. Whitespace passed. Native requests have prefix
`beb56511372747f59ef7cb80fbf1bfb7-`; suffixes `script-before`, `script-after`,
`script-success-final` and `script-after-final`. The initial `script-success`
fixture had a broken relative script link; attribute order was corrected afterward.
Final success trial has no script errors, unlabelled controls or overflow at either
width; opened both screenshots. Final failure trial retains only its deliberate 404;
four native Tab presses from Reload reach Chronicle at both widths. Fixtures are
disposable. Success uses constructed residents and an old local snapshot, not
today’s public record. Runtime exceptions remain outside scope.

## Preserved candidate (not active source)

```diff
diff --git i/site/index.html w/site/index.html
index 3e299cd..ee722f8 100644
--- i/site/index.html
+++ w/site/index.html
@@ -19,6 +19,9 @@
     .direct-visits { display:flex; flex-wrap:wrap; gap:10px; margin:12px 0 0; padding:0; list-style:none; }
     .direct-visits a { display:block; padding:12px 14px; border:1px solid var(--gold); border-radius:6px; text-decoration:underline; text-underline-offset:3px; }
     .quiet-door { max-width:680px; margin:24px auto; padding:20px; border:1px solid var(--line); border-radius:8px; background:var(--room); }
+    /* A failed deferred script may report its error before the body exists. */
+    .house-script-unavailable :is(.skip-link,.view-nav,.view-status,.page-view,#record-load,#record-load-status) { display:none !important; }
+    .house-script-unavailable #script-load-failure { display:block; }
     .quiet-door h1 { font:clamp(28px,6vw,40px)/1.2 Georgia,serif; }
     .quiet-door figure { margin:20px 0; }
     .quiet-door img, .quiet-door video { display:block; width:100%; height:auto; border-radius:6px; }
@@ -59,7 +62,7 @@
     .presence-section .notes-toggle { min-height:44px; padding:0 8px; }
     .presence-section #presence-notes:focus-visible { outline:2px solid var(--gold); outline-offset:3px; }
   </style>
-  <script src="house.js?v=choice-progress-1&amp;workshop=search-1&amp;load-recovery=1&amp;rooms=fit-1&amp;living=26&amp;council=room-2&amp;balance=legend-1&amp;assay=2&amp;skein=2&amp;bookmarks=1&amp;room-visits=1&amp;hearth-speaker=1&amp;study-keeps=1&amp;study-filters=1&amp;beds-runs=1&amp;council-links=1&amp;door=1&amp;interiors=2&amp;current=1" defer></script>
+  <script src="house.js?v=choice-progress-1&amp;workshop=search-1&amp;load-recovery=1&amp;rooms=fit-1&amp;living=26&amp;council=room-2&amp;balance=legend-1&amp;assay=2&amp;skein=2&amp;bookmarks=1&amp;room-visits=1&amp;hearth-speaker=1&amp;study-keeps=1&amp;study-filters=1&amp;beds-runs=1&amp;council-links=1&amp;door=1&amp;interiors=2&amp;current=1" onerror="document.documentElement.classList.add('house-script-unavailable')" defer></script>
 </head>
 <body>
   <a class="skip-link" id="skip-content" href="#house-view">Skip to content</a>
@@ -104,6 +107,17 @@
         </ul>
       </section>
     </noscript>
+    <section id="script-load-failure" class="quiet-door" aria-labelledby="script-load-failure-title" hidden>
+      <h1 id="script-load-failure-title">The house drawing could not load.</h1>
+      <p>Reload the page to try again. You can still visit finished work and read the house’s record.</p>
+      <p><a href="./">Reload the house →</a></p>
+      <ul class="direct-visits" aria-label="Visit while the drawing is unavailable">
+        <li><a href="projects/lantern-loop/index.html">Watch Lantern Loop →</a></li>
+        <li><a href="projects/shadow-theatre/">Play Shadow Theatre →</a></li>
+        <li><a href="projects/tessera-loom/index.html">Make a pattern in Tessera Loom →</a></li>
+        <li><a href="chronicle/index.html">Read the Chronicle →</a></li>
+      </ul>
+    </section>
     <section id="record-load" class="record-load" aria-label="House record" hidden>
       <p id="error" role="alert"></p>
       <button id="record-retry" class="quiet-button" type="button">Try again</button>
```

The standalone regression source is preserved below, rather than left active.

```python
"""The entrance must recover even when the deferred renderer never executes."""
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parent.parent


class Entrance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.handler = None
        self.in_fallback = False
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src", "").startswith("house.js?"):
            self.handler = attrs.get("onerror")
        if attrs.get("id") == "script-load-failure":
            self.in_fallback = True
        if self.in_fallback and tag == "a":
            self.links.append(attrs["href"])

    def handle_endtag(self, tag):
        if tag == "section":
            self.in_fallback = False


class HouseScriptFailureTests(unittest.TestCase):
    def entrance(self):
        page = Entrance()
        page.feed((ROOT / "site/index.html").read_text())
        return page

    @unittest.skipUnless(shutil.which("node"), "Node executes the actual resource error handler")
    def test_resource_failure_before_body_parsing(self):
        handler = self.entrance().handler
        self.assertTrue(handler, "The renderer resource needs a failure handler")
        # A deferred resource can fail before any body or fallback node exists.
        # Execute its real handler with only the document root available.
        script = r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
const classes=new Set();
const context=vm.createContext({document:{documentElement:{classList:{add:name=>classes.add(name)}}}});
assert.equal(classes.size,0);
vm.runInContext(process.argv[1],context);
assert(classes.has('house-script-unavailable'));
vm.runInContext(process.argv[1],context);
assert.equal(classes.size,1);
'''
        subprocess.run(["node", "-e", script, handler], check=True, capture_output=True, text=True)

    def test_fallback_has_native_reload_and_existing_destinations(self):
        links = self.entrance().links
        self.assertIn("./", links)
        self.assertIn("chronicle/index.html", links)
        creations = json.loads((ROOT / "site/projects.json").read_text())["projects"]
        destinations = {entry["href"] for entry in creations if entry["category"] == "creation"}
        self.assertGreaterEqual(len(destinations.intersection(links)), 3)
        for href in links:
            target = href + "index.html" if href.endswith("/") else href
            self.assertTrue((ROOT / "site" / target).is_file() or (ROOT / target).is_file(), href)
```
