"""Prepare a house viewer trial for the real Tool Shed renderer."""
import json
from pathlib import Path
import re
import shutil
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def write_fixture(target):
    target.mkdir(parents=True, exist_ok=True)
    source = (ROOT / "site/house.js").read_text()
    tail = "refresh();\nsetInterval(watch,10000);\n"
    assert source.endswith(tail)
    page = (ROOT / "site/index.html").read_text()
    page = page.replace(
        "<body>",
        '<body><p id="trial-result" role="status">Ready</p>'
        '<button id="trial-refresh">Update the room after a pause</button>'
        '<script src="trial.js" defer></script>',
    )
    (target / "index.html").write_text(page)
    (target / "house.js").write_text(source[:-len(tail)])
    for asset in ("house.css", "dom-patch.js", "hall-in-words.js", "study-room.js", "archive-room.js", "gallery-room.js"):
        shutil.copyfile(ROOT / "site" / asset, target / asset)
    snapshot = json.loads((ROOT / "site/history.json").read_text())
    snapshot["frames"] = snapshot["frames"][-1:]
    snapshot["frames"][0]["rooms"].append(
        {"id": "toolshed", "name": "The Tool Shed", "status": "open", "floor": 0}
    )
    (target / "trial.js").write_text("data=" + json.dumps(snapshot) + ";\n" + r'''
const trialResult=$("trial-result");
selected="toolshed";render();
const entry=toolShedTools.find(tool=>tool[0]==="journal_summary");
const rowSelector='[data-key="'+entry[1]+'"]';
const row=()=>document.querySelector(rowSelector);
const panel=$("toolshed-panel");
const initialRow=row(), notes=initialRow.querySelector("details");
const search=$("toolshed-search");
const region=$("toolshed-result-region");
const focus=region.focus.bind(region);
let actionCalls=0;
region.focus=(...args)=>{actionCalls++;focus(...args);};
$("trial-refresh").addEventListener("click",()=>setTimeout(()=>{
  try {
    entry[2]="Updated room record for journal search.";
    for(const changed of [false,true]){
      refreshView(changed);
      if(row()!==initialRow||row().querySelector("details")!==notes||!notes.open||
         $("toolshed-search")!==search||document.activeElement!==search||
         search.value!=="journal"||search.selectionStart!==2||search.selectionEnd!==2||
         !row().textContent.includes(entry[2]))throw Error("room state changed on refresh "+changed);
    }
    trialResult.textContent="Both refresh paths kept the same open row, focused search and journal caret 2:2. Updated room record.";
  } catch(error) {trialResult.textContent="Failed: "+error.message;throw error;}
},1400));
$("toolshed-go-to-results").addEventListener("click",()=>{
  if(actionCalls!==1||document.activeElement!==region)throw Error("results action failed");
  trialResult.textContent+=" Action calls "+actionCalls+", target "+document.activeElement.id+".";
});
$("room-nav").addEventListener("click",event=>{
  if(event.target.id!=="room-link-door")return;
  if(panel.isConnected||$("room-title").textContent!=="The door")throw Error("room selection failed");
  trialResult.textContent+=" Navigated to "+$("room-title").textContent+", old panel detached "+!panel.isConnected+".";
});
''')
    steps = [
        {"fill": ["#toolshed-search", "journal"]},
        {"click": '[data-key="scripts/journal_summary.py"] summary'},
        {"click": "#trial-refresh"},
        {"focus": "#toolshed-search"},
        {"press": "Home"},
        {"press": "ArrowRight"},
        {"press": "ArrowRight"},
        {"wait": 1900},
        {"click": "#toolshed-go-to-results"},
        {"click": "#room-link-door"},
    ]
    (target / "steps.json").write_text(json.dumps(steps))


class ToolShedDeliveryTests(unittest.TestCase):
    def test_updater_is_deferred_before_renderer(self):
        page = (ROOT / "site/index.html").read_text()
        asset = re.search(r'<script src="dom-patch\.js\?[^"]+" defer>', page)
        self.assertIsNotNone(asset)
        self.assertLess(asset.start(), page.index('<script src="house.js?'))


if __name__ == "__main__":
    if len(sys.argv) == 2:
        write_fixture(Path(sys.argv[1]))
    else:
        unittest.main()
