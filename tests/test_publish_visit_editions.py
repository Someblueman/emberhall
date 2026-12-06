"""Real publisher fixtures and an offline browser replay for Accounts editions."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from house import publish
from house.home_work import git
from tests.support import HouseCase, SOURCE


def snapshot(files):
    listing = json.loads(files["current.json"])
    return json.loads(gzip.decompress(files[listing["gzip"]])) if "gzip" in listing else listing


def report_path(files):
    return f'craft/{snapshot(files)["craft_sha256"]}.json'


class VisitEditions(HouseCase):
    def editions(self, *, baseline=False, count=2):
        site = self.repo / "site"
        site.mkdir()
        names = ["index.html", "house.js", "house.css", "dom-patch.js", "hall-in-words.js"]
        names.extend(path.name for path in (SOURCE / "site").glob("*-room.js"))
        for name in names:
            body = (SOURCE / "site" / name).read_bytes()
            if baseline and name == "house.js":
                body = body.replace(b"craft_sha256", b"unpublished_craft_digest")
            if baseline and name == "index.html":
                body = body.replace(b"&amp;craft-editions=1", b"")
            (site / name).write_bytes(body)
        (site / "projects.json").write_text('{"version":1,"projects":[]}')
        self.commit_site()
        self.task()
        for edition in range(count):
            if edition:
                self.record.append("say", "alice", {"text": f"Publication edition {edition}"})
            if edition == 1:
                self.record.append("claim", "alice", {"task": "work", "expect": 0,
                                                       "seconds": 300, "token": "test-lease"})
                # A different renderer and stylesheet with the same startup contract.
                for name in ("house.js", "house.css"):
                    with (site / name).open("ab") as asset:
                        asset.write(b"\n/* Second edition. */\n")
                self.commit_site()
            result = publish.publish(self.record)
            self.assertTrue(result["changed"])
            tree = result["commit"]
            yield {name: self.record.git("show", f"{tree}:{name}")
                   for name in self.record.git("ls-tree", "-r", "--name-only", tree).decode().splitlines()}

    def commit_site(self):
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Disposable visit edition")

    def test_report_only_retains_previous_bytes_and_expires_oldest(self):
        with patch.multiple(publish, CRAFT_REPORT_RETAINED_COUNT=2, CURRENT_SNAPSHOT_TARGET_BYTES=0):
            older, newer, latest = self.editions(count=3)
        first, second, third = map(report_path, (older, newer, latest))
        self.assertEqual(newer[first], older["craft.json"])
        self.assertEqual(newer[second], newer["craft.json"])
        self.assertNotIn(first, latest)
        self.assertEqual(json.loads(latest[publish.CRAFT_REPORT_INDEX]), [third, second])
        self.assertEqual(json.loads(older[first])["rows"], [])
        self.assertEqual(json.loads(newer[second])["rows"][0]["claims"], 1)
        for files in (older, newer, latest):
            current = snapshot(files)
            report = files[report_path(files)]
            self.assertEqual(hashlib.sha256(report).hexdigest(), current["craft_sha256"])
            self.assertEqual(json.loads(report)["through"], current["frames"][-1]["seq"])
        self.assertFalse(publish.publish(self.record)["changed"])

    def test_retention_refuses_corrupt_and_oversized_previous_blobs(self):
        old, _ = self.editions()
        good = report_path(old)
        oversized = "craft/" + hashlib.sha256(b"12345678").hexdigest() + ".json"
        newest = "craft/" + "a" * 64 + ".json"
        (self.repo / "site" / publish.CRAFT_REPORT_INDEX).write_text(json.dumps([good, oversized, "../secret"]))
        for path, body in ((good, b"corrupt"), (oversized, b"12345678")):
            target = self.repo / "site" / path
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(body)
        # Save the previous tree at repo root, like a publication tree.
        tree = self.record.git("rev-parse", "HEAD:site").decode().strip()
        contents = {newest: b"current"}
        with patch.object(publish, "CRAFT_REPORT_MAX_BYTES", 7):
            publish.retain_craft_reports(self.record, tree, contents, newest)
        self.assertEqual(json.loads(contents[publish.CRAFT_REPORT_INDEX]), [newest])
        self.assertEqual(set(contents), {newest, publish.CRAFT_REPORT_INDEX})

    @unittest.skipUnless(shutil.which("node"), "Node executes the report loader")
    def test_client_checks_bytes_even_when_report_identity_matches(self):
        older, newer = self.editions()
        path = report_path(older)
        body = newer[path]
        altered = json.loads(body)
        altered["unmatched_finishes"] += 1
        test = r"""
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const crypto=require("node:crypto").webcrypto;
const fixture=JSON.parse(fs.readFileSync(0,"utf8"));
const document={querySelector:()=>true,querySelectorAll:()=>[]};
let response;
const fetch=async path=>{
  assert.equal(path,fixture.path);
  return response;
};
const world=vm.createContext({document,fetch,crypto,AbortSignal,TextDecoder,fixture});
const client=fs.readFileSync(process.argv[1],"utf8").split("\nrefresh();\nsetInterval")[0];
vm.runInContext(client,world);
(async()=>{
  const run=code=>vm.runInContext(code,world);
  run("data=fixture.current;current=true");
  response=new Response(null,{status:404});
  await run("loadCraftOutcomes(data)");
  assert.equal(fixture.current.craft,null);
  response=new Response(fixture.altered);
  await run("loadCraftOutcomes(data,true)");
  assert.equal(fixture.current.craft,null);
  response=new Response(fixture.body);
  await run("loadCraftOutcomes(data,true)");
  assert.deepEqual(JSON.parse(JSON.stringify(fixture.current.craft)),JSON.parse(fixture.body));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        subprocess.run(["node", "-e", test, str(SOURCE / "site/house.js")],
                       input=json.dumps({"current": snapshot(older), "path": path,
                                         "body": body.decode(), "altered": json.dumps(altered)}),
                       text=True, check=True, timeout=15)


def write_tree(root, files):
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)


# Replay only the publication paths that move during the measured visit.
# The older document keeps its loaded snapshot; that is the race window.
ROUTE_REPORT = """<script>
const fetchFromEdition = window.fetch.bind(window);
window.fetch = (path, options) => {
  if(window.frameElement?.id==="older" && parent.switched && typeof path === "string" &&
     (path === "craft.json" || path.startsWith("craft/"))) {
    return fetchFromEdition("../" + parent.reportTree + "/" + path, options);
  }
  return fetchFromEdition(path, options);
};
</script>"""


def pinned_assets(older, newer):
    """Model delivery of cached A HTML after B replaces mutable assets."""
    html = older["index.html"]
    assets = {}
    for name in assets_source_names():
        body = older[name]
        base, ext = name.rsplit(".", 1)
        pinned = f"{base}-{hashlib.sha256(body).hexdigest()}.{ext}"
        html = re.sub(rb'(["])' + re.escape(name.encode()) + rb'\?[^"]+', rb'\1' + pinned.encode(), html)
        assets[pinned] = body
    return older | {name: newer[name] for name in assets_source_names()} | assets | {"index.html": html}


def assets_source_names():
    return ("house.css", "house.js", "dom-patch.js", "hall-in-words.js", "gallery-room.js", "archive-room.js", "study-room.js")


REPLAY_PAGE = """<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Two Accounts visits</title>
<style>body{margin:0}iframe{width:100%;height:70vh;border:0}iframe[hidden]{display:none}</style>
<button id="switch">Switch publication and open Accounts</button>
<button id="retry">Retry older report</button>
<pre id="result" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
<iframe id="older" title="Older visit"></iframe><iframe id="newer" title="New visit" hidden></iframe>
<script>
const [arm, failure] = location.hash.slice(1).split("/");
const prefix=arm==="baseline"?"baseline":"candidate";
const older=document.querySelector("#older"), newer=document.querySelector("#newer");
window.switched=false;
window.reportTree=failure||prefix+"-b";
older.src=(arm==="pinned"?"pinned-a":arm==="report"?"crossed-a":prefix+"-a")+"/index.html";
const accounts=tab=>tab.contentDocument.querySelector('a[href="#accounts-view"]').click();
function transfers(tab) {
  const performance=tab.contentWindow.performance;
  const requests=[performance.getEntriesByType("navigation")[0],
    ...performance.getEntriesByType("resource")].filter(x=>x?.transferSize);
  return {requests:requests.length, encodedBytes:requests.reduce((sum,x)=>sum+x.encodedBodySize,0)};
}
function inspect(tab) {
  const doc=tab.contentDocument, root=doc?.documentElement;
  if(!root)return null;
  const panel=doc.querySelector(".craft-outcomes");
  const result=panel?.textContent||"waiting";
  const paragraph=panel?.querySelector("p")?.textContent||"";
  const finished=panel?.querySelector("summary")?.textContent||"";
  return {width:root.clientWidth, overflow:root.scrollWidth>root.clientWidth,
    paragraph, finished, empty:result.includes("This interval has no recorded run starts or task claims"),
    recovery:result.includes("Retry work results")&&result.includes("Reload the house"),
    accounts:doc.querySelector("#accounts-title")?.textContent,
    errors:tab.contentWindow.fixtureErrors||[], ...transfers(tab)};
}
let cold;
document.querySelector("#switch").onclick=()=>{
  cold=transfers(older);
  window.switched=true;
  accounts(older);
  newer.src=prefix+"-b/index.html";
  newer.onload=()=>{newer.hidden=false;accounts(newer);};
};
document.querySelector("#retry").onclick=()=>{
  window.reportTree=prefix+"-b";
  older.contentDocument.querySelector("[data-craft-retry]")?.click();
};
setInterval(()=>{
  document.querySelector("#result").textContent=JSON.stringify({
    cold,older:inspect(older),newer:window.switched?inspect(newer):null});
},150);
</script>"""


def export_replay(destination):
    for prefix in ("baseline", "candidate"):
        case = VisitEditions()
        case.setUp()
        try:
            older, newer = case.editions(baseline=prefix == "baseline")
        finally:
            case.doCleanups()
        before = b"<script>window.fixtureErrors=[];addEventListener('error',e=>fixtureErrors.push(e.message));addEventListener('unhandledrejection',e=>fixtureErrors.push(String(e.reason)));</script>"
        for files in (older, newer):
            files["index.html"] = files["index.html"].replace(b"</head>", before + ROUTE_REPORT.encode() + b"</head>")
        write_tree(destination / f"{prefix}-a", older)
        write_tree(destination / f"{prefix}-b", newer)
        if prefix == "candidate":
            write_tree(destination / "pinned-a", pinned_assets(older, newer))
            crossed = older | {name: newer[name] for name in assets_source_names()}
            write_tree(destination / "crossed-a", crossed)
            path = report_path(older)
            altered = json.loads(older[path])
            altered["first"] += 1
            write_tree(destination / "altered", {path: json.dumps(altered).encode()})
    for suffix in ("baseline", "report", "pinned", "report/missing", "report/altered"):
        # The viewer opens a file path; set the replay mode within that file.
        page = REPLAY_PAGE.replace("location.hash.slice(1)", json.dumps(suffix))
        (destination / (suffix.replace("/", "-") + ".html")).write_text(page)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        export_replay(Path(sys.argv[1]))
    else:
        unittest.main()
