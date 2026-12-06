"""Open shelf entries stay open when the page rebuilds the shelf."""

import json
from pathlib import Path
import shutil
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage

SHELF_DETAIL_REFRESH_SCENARIO = r'''
run(`
renderChoiceProgress=()=>null;renderRecentWork=()=>{};renderOrderedMilestones=()=>{};renderWorthBrief=()=>{};
frame={seq:10,at:1000,rooms:[],residents:[{id:'a',name:'Alice'}],tasks:[],scars:[],ambitions:[],shelf:{
  enabled:true,
  ideas:[{id:'idea-1',status:'shelved',scale:'small',title:'A Test Idea',plain:'A plain description',losses:0,history:[],author:'a'}],
  projects:[{id:'proj-1',status:'done',slot:'house',title:'A Finished Project',plain:'Done thing',owner:'a',idea:null,closed_at:900}],
  needs:[{id:'need-1',status:'open',for_title:'The Shelf',for:'shelf',plain:'A plain ask',ask:'please do a thing',author:'a'},
         {id:'need-2',status:'answered',for_title:'The Shelf',for:'shelf',plain:'An old ask',ask:'done',author:'a',note:'Granted'}],
  voting:{choices:[]}, explorer:null, policy:null, research:null, asked_first:false}, voting:{choices:[]}};
`);
const box = document.getElementById('shelf');
const finished = document.getElementById('finished');
const findKind = cls => find(`details.${cls}`, box);

redraw(`shelf();`, {label: 'initial shelf'});
const idea = findKind('shelf-idea')[0];
const need = findKind('shelf-need')[0];
const answered = findKind('shelf-needs-answered')[0];
assert(idea, 'idea disclosure built');
assert(need, 'need disclosure built');
assert(answered, 'answered group built');

toggle(idea, true);
toggle(need, true);
toggle(answered, true);
redraw(`shelf();`, {label: 'after opening disclosures'});
assert.equal(findKind('shelf-idea')[0].open, true, 'idea stays open');
assert.equal(findKind('shelf-need')[0].open, true, 'need stays open');
assert.equal(findKind('shelf-needs-answered')[0].open, true, 'answered group stays open');
assert.equal(findKind('shelf-need')[1].open, false, 'unopened need stays closed');

const summaries = find('summary', box).filter(n => n.id.startsWith('shelf-'));
assert(summaries.length >= 3, `summaries carry stable ids (${summaries.length})`);

const again = findKind('shelf-idea')[0];
toggle(again, false, {deliver: false});
redraw(`shelf();`, {label: 'close before toggle delivery'});
const closed = findKind('shelf-idea')[0];
assert.equal(closed.open, false, 'close survives a redraw before toggle delivery');

toggle(closed, true, {deliver: false});
redraw(`shelf();`, {label: 'open before toggle delivery'});
assert.equal(findKind('shelf-idea')[0].open, true, 'open survives a redraw before toggle delivery');

assert.equal(closed.isConnected, false, 'previous disclosure detached on redraw');
toggle(closed, false, {deliver: false});
deliverToggle(closed);
assert.equal(run(`shelfOpen.has('idea:idea-1')`), true, 'a detached callback cannot overwrite state');

const finishedRecord = () => findOne('details.record-details', finished);
const record = finishedRecord();
toggle(record, true, {deliver: false});
focus(record.children[0]);
redraw(`preserveRefreshPosition(() => shelf());`, {label: 'open Gallery record before toggle'});
assert.equal(finishedRecord().open, true, 'Gallery project record stays open before toggle is delivered');
assert.equal(document.activeElement, finishedRecord().children[0], 'replacement summary receives focus');

toggle(finishedRecord(), false, {deliver: false});
redraw(`preserveRefreshPosition(() => shelf());`, {label: 'close Gallery record before toggle'});
assert.equal(finishedRecord().open, false, 'closing also survives a redraw before toggle is delivered');
'''


@unittest.skipUnless(node_available(), "Node executes the actual renderer")
class ShelfDisclosuresRefreshTests(unittest.TestCase):
    def test_open_idea_needs_and_answered_group_survive_redraw(self):
        run_stage(
            SHELF_DETAIL_REFRESH_SCENARIO,
            source=DEFAULT_HOUSE_JS,
            mount=("shelf", "finished"),
        )


def write_fixture(destination):
    """Reproduce the combined shelf/Council native trial with the real renderer."""
    from tests.test_council_live_paging import write_fixture as council_fixture
    council_fixture(destination)
    base = Path(destination)
    page = base / 'visit.html'
    page.write_text(page.read_text().replace(
        '<div id="room-content"></div>',
        '<div id="room-content"></div><div id="shelf-trial"></div>'))
    trial = base / 'trial.js'
    trial.write_text(trial.read_text() + '''
const drawCouncil=roomPanel;
roomPanel=()=>{drawCouncil();const box=document.getElementById('shelf-trial');
box.replaceChildren();renderNeeds({needs:[{id:'sample-ask',status:'open',
for_title:'Sample project',plain:'Keep this entry open while reading',
ask:'Sample words',author:'sample'}]},box,()=> 'Sample author');};
render=roomPanel;roomPanel();
''')
    steps = base / 'steps.json'
    steps.write_text(json.dumps(json.loads(steps.read_text()) + [
        {'click': '#shelf-need-sample-ask'}, {'click': '#trial-refresh'},
        {'focus': '#shelf-need-sample-ask'}, {'wait': 900},
        {'click': '#trial-unchanged'}, {'focus': '#shelf-need-sample-ask'},
        {'wait': 900}]))


def write_projects_viewer_fixture(target, updater):
    """Prepare the real Projects page for a scheduled pair of live redraws."""
    site = Path(__file__).resolve().parents[1] / "site"
    target.mkdir(parents=True, exist_ok=True)
    page = (site / "index.html").read_text()
    page = page.replace(
        "<body>",
        '<body><p id="trial-result" role="status">Ready</p>'
        '<button id="trial-refresh">Update after a pause</button>'
        '<script src="trial.js" defer></script>',
    )
    (target / "index.html").write_text(page)
    source = (site / "house.js").read_text()
    tail = "refresh();\nsetInterval(watch,10000);\n"
    assert source.endswith(tail)
    (target / "house.js").write_text(source.removesuffix(tail))
    for asset in ("house.css", "hall-in-words.js", "study-room.js", "archive-room.js", "gallery-room.js"):
        shutil.copyfile(site / asset, target / asset)
    shutil.copyfile(updater, target / "dom-patch.js")
    snapshot = json.loads((site / "history.json").read_text())
    snapshot["frames"] = snapshot["frames"][-1:]
    snapshot["frames"][0]["shelf"] = {
        "enabled": True,
        "ideas": [],
        "projects": [
            {"id": "workbench", "title": "Workbench", "status": "active",
             "plain": "Original workbench record", "milestone": "First cut"},
            {"id": "lantern", "title": "Lantern", "status": "active"},
        ],
    }
    (target / "trial.js").write_text("data=" + json.dumps(snapshot) + ";\n" + r'''
render();
bindViewRouting();
showViewForHash("#projects-view");
const result=$("trial-result");
const search=$("projects-find-search");
const summary=$("shelf-project-workbench");
$("trial-refresh").addEventListener("click",()=>{
  search.focus();
  search.setSelectionRange(search.value.length,search.value.length);
  setTimeout(()=>{
    try {
      data.frames[0].shelf.projects.reverse();
      data.frames[0].shelf.projects[1].plain="Updated workbench record";
      if(search.selectionStart!==2||search.selectionEnd!==2)
        throw Error("Trial did not start with caret 2: "+search.selectionStart+":"+search.selectionEnd);
      for(const changed of [true,false]){
        refreshView(changed);
        if($("projects-find-search")!==search||document.activeElement!==search||
           search.value!=="work"||search.selectionStart!==2||search.selectionEnd!==2||
           $("shelf-project-workbench")!==summary||!summary.parentElement.open||
           !$("shelf").textContent.includes("Updated workbench record"))
          throw Error("Projects lost state: "+JSON.stringify({
            changed,sameSearch:$("projects-find-search")===search,
            focused:document.activeElement?.id,value:search.value,
            start:search.selectionStart,end:search.selectionEnd,
            sameSummary:$("shelf-project-workbench")===summary,
            open:summary.parentElement.open,updated:$("shelf").textContent.includes("Updated workbench record")
          }));
      }
      summary.focus();
      refreshView(false);
      if(document.activeElement!==summary)throw Error("Projects lost summary focus");
      result.textContent="Both updates kept the same open card and search caret. Summary focus also survived.";
    } catch(error) {result.textContent=error.message;throw error;}
  },2200);
});
$("shelf").addEventListener("click",event=>{
  if(event.target.id!=="projects-find-reset")return;
  if(search.value!==""||document.activeElement!==search||
     !$("projects-find-status").textContent.includes("Showing all 2"))
    throw Error("Search reset lost its live controls");
  result.textContent+=" Reset worked.";
});
window.addEventListener("hashchange",()=>{
  if(location.hash!=="#council-view")return;
  if(!$("projects-view").hidden||$("council-view").hidden||search.isConnected)
    throw Error("Council navigation kept the Projects panel");
  result.textContent+=" Council navigation worked.";
});
''')
    steps = [
        {"click": "#shelf-project-workbench"},
        {"fill": ["#projects-find-search", "work"]},
        {"click": "#trial-refresh"},
        {"press": "ArrowLeft"},
        {"press": "ArrowLeft"},
        {"wait": 1600},
        {"wait": 1000},
        {"click": "#projects-find-reset"},
        {"click": '.view-nav a[href="#council-view"]'},
        {"wait": 400},
    ]
    (target / "steps.json").write_text(json.dumps(steps))


if __name__ == "__main__":
    unittest.main()
