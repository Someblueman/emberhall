"""Muse's own allowance report on the page (Steward, 30 November)."""
import json
import unittest
from unittest.mock import patch

from house import providers
from house.body import export, public_allowance
from tests.support import HouseCase

REPORT = "Tier: Muse Code Power Usage\nWindow: 18% used, resets in 2h 21m\nWeekly: 62% used, resets in 6d 1h\n"


class AllowanceReadingTests(unittest.TestCase):
    def test_reads_the_two_percentages_and_reset_times(self):
        self.assertEqual({"window": {"used_percent": 18.0, "resets_at": 1000 + 2 * 3600 + 21 * 60},
                          "weekly": {"used_percent": 62.0, "resets_at": 1000 + 6 * 86400 + 3600}},
                         providers.muse_allowance(REPORT, 1000))
        self.assertEqual(45 * 60, providers.muse_allowance(
            REPORT.replace("2h 21m", "45m"), 0)["window"]["resets_at"])

    def test_anything_unclear_is_not_reported(self):
        for text in ("", "Window: 18% used, resets in 2h 21m\n", REPORT.replace("18%", "180%"),
                     REPORT.replace("resets in 2h 21m", "resets soon"), REPORT.replace("6d 1h", "40d"),
                     REPORT + "Window: 90% used, resets in 1h\n"):
            self.assertIsNone(providers.muse_allowance(text, 0), text)

    def test_only_numbers_reach_the_page(self):
        observation = {"agent": "muse", "observed_at": 5, "note": "private",
                       "window": {"used_percent": 18, "resets_at": 9, "raw": "x"},
                       "weekly": {"used_percent": 62, "resets_at": 99}}
        self.assertEqual({"agent": "muse", "observed_at": 5, "window": {"used_percent": 18, "resets_at": 9},
                          "weekly": {"used_percent": 62, "resets_at": 99}},
                         public_allowance(json.dumps(observation)))
        for bad in ("not json", json.dumps({**observation, "agent": "other"}),
                    json.dumps({**observation, "agent": []}),
                    json.dumps({**observation, "observed_at": 10 ** 400}),
                    json.dumps({**observation, "window": {"used_percent": 18, "resets_at": 10 ** 13}}),
                    json.dumps({**observation, "weekly": {"used_percent": -1, "resets_at": 1}})):
            self.assertIsNone(public_allowance(bad))


class AllowanceFrameTests(HouseCase):
    def test_frames_show_the_latest_report_only_once_one_was_recorded(self):
        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        before = export(self.record)["frames"][-1]
        self.assertNotIn("allowances", before)
        at = self.record.read()[0]["at"]
        for used in (18, 25):
            self.record.append("say", "watch-keeper", {"text": providers.ALLOWANCE_PREFIX + json.dumps({
                "agent": "muse", "observed_at": at, "window": {"used_percent": used, "resets_at": at + 60},
                "weekly": {"used_percent": 62, "resets_at": at + 600}})})
        frames = export(self.record)["frames"]
        self.assertNotIn("allowances", frames[-3])
        self.assertEqual(18, frames[-2]["allowances"]["muse"]["window"]["used_percent"])
        self.assertEqual(25, frames[-1]["allowances"]["muse"]["window"]["used_percent"])
        self.assertNotIn("agent", frames[-1]["allowances"]["muse"])

    def test_the_coordinator_records_a_report_only_after_the_migration(self):
        from house.home import Coordinator

        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})

        import tempfile
        from pathlib import Path
        private = Path(tempfile.mkdtemp())

        class Stub:
            record = self.record
            stopping = False
        stub = Stub()
        stub.private = private
        report = providers.muse_allowance(REPORT, 1000)
        with patch.object(providers, "read_muse_allowance", return_value=report) as reader:
            Coordinator.observe_allowance(stub)
            reader.assert_not_called()
            state = self.record.read()[0]
            self.assertFalse(providers.routes_changed(state))
            stub.allowance_at = 0
            with patch.object(providers, "routes_changed", return_value=True):
                fresh = Stub()
                fresh.private = private
                Coordinator.observe_allowance(fresh)    # a restart reads the last check: nothing yet
                Coordinator.observe_allowance(stub)
                Coordinator.observe_allowance(stub)    # within ALLOWANCE_SECONDS: nothing more
        said = [event for event in self.record.read()[1] if event["op"] == "say"
                and event["data"]["text"].startswith(providers.ALLOWANCE_PREFIX)]
        self.assertEqual(1, len(said))
        self.assertEqual(report["weekly"], json.loads(
            said[0]["data"]["text"][len(providers.ALLOWANCE_PREFIX):])["weekly"])


    def test_a_failed_check_never_stops_the_coordinator(self):
        import tempfile
        from pathlib import Path
        from house.home import Coordinator

        class Stub:
            stopping = False
        stub = Stub()
        stub.private = Path(tempfile.mkdtemp())
        stub.record = type("Broken", (), {"read_state": lambda self: (_ for _ in ()).throw(ValueError("journal busy"))})()
        Coordinator.observe_allowance(stub)
        self.assertIn("journal busy", (stub.private / "allowance-error.json").read_text())


@unittest.skipUnless(__import__("shutil").which("node"), "Node executes the actual Counting Room renderer")
class AllowancePageTests(unittest.TestCase):
    def test_the_counting_room_shows_what_muse_reported(self):
        import shutil, subprocess
        from pathlib import Path
        source = Path(__file__).resolve().parents[1] / "site/house.js"
        script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(){this.children=[];this.textContent='';}
  appendChild(node){this.children.push(node);}
  replaceChildren(){this.children=[];}
}
const box=new Element(),document={getElementById:()=>box,createElement:()=>new Element()};
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
const ctx=vm.createContext({document,assert});
vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`current=false;data={timezone:"Europe/London"};frame={at:1000,budgets:[],runs:[],allowances:{muse:{observed_at:900,
  window:{used_percent:18,resets_at:9000},weekly:{used_percent:99.6,resets_at:500000}}}};accounts();`,ctx);
const rows=box.children.map(row=>row.children.map(child=>child.textContent).join(' | '));
const muse=rows.filter(row=>row.includes('of this window left'));
assert.equal(muse.length,1,rows.join('\n'));
assert(muse[0].includes('82% of this window left'),muse[0]);
assert(muse[0].includes('under 1% of the week left'),muse[0]);
assert.equal(rows.filter(row=>row.includes('Remaining unknown')).length,rows.length-1,rows.join('\n'));
vm.runInContext(`frame.at=10000;accounts();`,ctx);   // the window has reset since the reading
const later=box.children.map(row=>row.children.map(child=>child.textContent).join(' | '));
assert(!later.some(row=>row.includes('of this window left')),later.join('\n'));
assert(later.some(row=>row.includes('under 1% of the week left')),later.join('\n'));
"""
        result = subprocess.run([shutil.which("node"), "-e", script, str(source)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
