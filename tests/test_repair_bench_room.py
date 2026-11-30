"""The Repair Bench room mirrors the canonical repair list.

The catalogue in site/house.js is hand-written; these tests tie its ids and
open/done marks to docs/SITE_REPAIRS.md so the room and the list cannot
silently diverge.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOUSE_JS = ROOT / "site" / "house.js"
REPAIRS = ROOT / "docs" / "SITE_REPAIRS.md"

from tests.test_gallery_room import HARNESS  # noqa: E402


def catalogue_entries() -> list[tuple[str, bool, str]]:
    """(id, open, doc) triples from the JS catalogue, in order."""
    js = HOUSE_JS.read_text(encoding="utf-8")
    entries: list[tuple[str, bool, str]] = []
    for match in re.finditer(
        r'\{id:"(R\d+)",open:(true|false),title:"[^"]*",where:"[^"]*",note:"[^"]*",doc:"([^"]+)"\}',
        js,
    ):
        entries.append((match.group(1), match.group(2) == "true", match.group(3)))
    return entries


def list_entries() -> list[tuple[str, bool]]:
    """(id, open) pairs from the canonical markdown list, in order."""
    text = REPAIRS.read_text(encoding="utf-8")
    entries: list[tuple[str, bool]] = []
    for line in text.splitlines():
        match = re.match(r"^- \[( |x)\] \*\*(R\d+)\b", line)
        if match:
            entries.append((match.group(2), match.group(1) == " "))
    return entries


class RepairBenchRoomTests(unittest.TestCase):
    def test_catalogue_matches_canonical_repair_list(self) -> None:
        catalogue = catalogue_entries()
        canonical = list_entries()
        self.assertTrue(catalogue, "JS catalogue must be readable")
        self.assertTrue(canonical, "canonical list must be readable")
        self.assertEqual(
            [(ident, open_) for ident, open_, _ in catalogue],
            canonical,
            "catalogue ids and open/done marks must mirror docs/SITE_REPAIRS.md",
        )

    def test_every_linked_doc_exists(self) -> None:
        for ident, _, doc in catalogue_entries():
            self.assertTrue((ROOT / "docs" / doc).exists(), f"{ident} links missing {doc}")

    def test_room_is_wired_into_the_renderer(self) -> None:
        js = HOUSE_JS.read_text(encoding="utf-8")
        for needle in [
            'bench: "The house\'s public repairs',
            'bench:"plans"',
            '"data-interior":"bench"',
            'id==="bench"',
            'bench: ["See what is being mended"',
            'renderRepairBench(content)',
            "function renderRepairBench",
            "const REPAIR_BENCH",
        ]:
            self.assertIn(needle, js, f"renderer missing {needle}")

    def test_renderer_lists_all_catalogue_entries(self) -> None:
        # The renderer functions iterate REPAIR_BENCH; pin that wiring textually.
        js = HOUSE_JS.read_text(encoding="utf-8")
        self.assertIn('REPAIR_BENCH.filter(item=>item.open)', js)
        self.assertIn('REPAIR_BENCH.filter(item=>!item.open)', js)
        self.assertIn("Repairs on the bench", js)

    @unittest.skipUnless(shutil.which("node"), "node is required for JS syntax check")
    def test_js_syntax(self) -> None:
        result = subprocess.run(
            ["node", "--check", str(HOUSE_JS)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_renderer_lists_every_repair(self) -> None:
        checks = r"""
renderRepairBench(root);
const body=text(root);
assert.match(body,/Repairs on the bench/);
assert.match(body,/10 repairs still open/);
assert.match(body,/2 done/);
for(const entry of REPAIR_BENCH){
  assert(body.includes(entry.id+' '+entry.title), 'renders '+entry.id);
  const link=all(root).find(n=>n.tag==='a'&&n.href===`https://github.com/Someblueman/emberhall/blob/main/docs/${entry.doc}`);
  assert(link,'witness link '+entry.id);
}
assert.equal(all(root).filter(n=>n.className==='repair-item').length,12);
assert.equal(all(root).find(n=>n.tag==='summary').textContent,'Done (2)');
"""
        self.run_node_checks(checks)

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_bench_interior_draws_open_tickets(self) -> None:
        checks = r"""
document.createElementNS=(ns,t)=>new Element(t);
furnishings(root,'bench',0,0,true,[]);
const tickets=all(root).filter(n=>n.attrs['data-bench-ticket']);
assert.equal(tickets.length,6);
assert.equal(JSON.stringify(tickets.map(n=>n.attrs['data-bench-ticket'])),JSON.stringify(['R3','R4','R5','R6','R57','R58']));
assert(all(root).some(n=>n.attrs['data-interior']==='bench'));
"""
        self.run_node_checks(checks)

    def run_node_checks(self, checks: str) -> None:
        result = subprocess.run(
            ["node", "-e", HARNESS + "\nvm.runInContext(" + repr(checks) + ",ctx);",
             str(HOUSE_JS), str(ROOT / "site" / "projects.json")],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
