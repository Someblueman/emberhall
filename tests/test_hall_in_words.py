"""Render the dated ground-floor reading without mounting a map or the site."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
EARLY = ROOT / "previews/first-page/record.json"
EARLY_SHA256 = "cc75347de25d1b64ac7bd3fcda9a7ced305c11d7bd3e0f6fa012715dab0d35da"

# The layout inputs retained from event 94587, in its public snapshot order.
# The original current/0989659bfbc1cadc.json.gz is sealed by the 94587
# current.json listing. Full-frame replays can supply the decoded frame below.
LATER_ADDITIONS = [
    {"id": "toolshed", "name": "The Tool Shed"},
    {"id": "bench", "name": "The Repair Bench"},
    {"id": "library", "name": "The Library"},
    {"id": "charter", "name": "The Charter Room"},
]

RENDER = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync("site/house.js", "utf8");
vm.runInThisContext(source.split("// BEGIN SHARED HOUSE SCENE")[1]
    .split("// END SHARED HOUSE SCENE")[0]);
require("./site/hall-in-words.js");

const document = {
  createElement(tag) {
    return {tag, ownerDocument: document, children: [], attributes: {},
      appendChild(child) { this.children.push(child); },
      setAttribute(key, value) { this.attributes[key] = value; },
      before() {}};
  }
};
function descendants(node) {
  return [node, ...node.children.flatMap(descendants)];
}
const root = document.createElement("main");
const layouts = houseScene(payload.moment).layouts.reverse();
const reading = EmberhallHallInWords.render(root, {
  moment: payload.moment,
  layouts,
  describeRoom(room) {
    return {stateLabel: room.status ?? "open", entranceHref: "#visit/" + room.id,
      recordHref: "#room/" + room.id};
  }
});
const all = descendants(reading);
assert.equal(root.children[0], reading);
assert.equal(all.filter(node => node.tag === "ol").length, 1);
assert.equal(all.some(node => node.tag === "svg" || node.tag === "img"), false);
assert.ok(all.some(node => node.tag === "p" &&
    node.textContent === "Ground floor · Event " + payload.moment.seq));
const rooms = all.filter(node => node.tag === "h3");
assert.equal(rooms[0].textContent, "Left · The Door");
assert.equal(rooms[1].textContent, "Right · The Hearth");
const table = all.find(node => node.tag === "div" &&
    node.children[0].textContent === "Left · The Long Table");
assert.deepEqual(table.children.filter(node => node.tag === "p" && node.textContent)
    .map(node => node.textContent), ["Recorded state: open.", ...payload.expected]);
assert.ok(all.some(node => node.textContent === "Right · No room on this side."));
const links = descendants(table).filter(node => node.tag === "a");
assert.deepEqual(links.map(link => [link.textContent, link.attributes.href]), [
  ["Enter The Long Table", "#visit/longtable"],
  ["Read the room record for The Long Table", "#room/longtable"]
]);
"""


@unittest.skipUnless(shutil.which("node"), "Node is required for the hall renderer")
class HallInWordsTests(unittest.TestCase):
    def test_long_table_at_two_public_moments(self):
        raw = EARLY.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), EARLY_SHA256)
        early = json.loads(raw)["frames"][-1]
        # Preserve the exact later room ordering without requiring the shared
        # publisher checkout for every test run.
        later_path = os.environ.get("EMBERHALL_94587_FRAME")
        if later_path:
            later = json.loads(Path(later_path).read_bytes())
        else:
            later = {
                "seq": 94587, "at": 1796507418.3403468, "residents": [],
                "rooms": early["rooms"] + LATER_ADDITIONS,
            }
        # Expectations come from the footprint positions in the dated
        # first-page drawings and the names in their room directories.
        for seq, moment, expected in (
            (67339, early, ["No room across the hall.", "End of the hall on this side."]),
            (94587, later, ["Across the hall: The Tool Shed.", "Next on this side: The Repair Bench."]),
        ):
            with self.subTest(event=seq):
                self.assertEqual(moment["seq"], seq)
                result = subprocess.run(
                    ["node", "-e", RENDER], cwd=ROOT, text=True, capture_output=True,
                    input=json.dumps({"moment": moment, "expected": expected}), check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
