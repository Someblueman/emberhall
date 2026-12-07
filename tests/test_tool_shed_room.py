"""The Tool Shed mirrors the residents' shared tool list and renders it."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.attrs={};this.style={};this.textContent='';}
 appendChild(n){this.children.push(n);return n;} replaceChildren(){this.children=[];}
 setAttribute(k,v){this.attrs[k]=v;} addEventListener(k,fn){this.listeners[k]=fn;}
 focus(){document.activeElement=this;} setSelectionRange(a,b,d){this.selectionStart=a;this.selectionEnd=b;this.selectionDirection=d;}
}
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' ');
const root=new Element('div'),nodes={};
const document={createElement:t=>new Element(t),activeElement:null,
 getElementById:id=>all(root).find(n=>n.id===id)||nodes[id]||null};
const ctx=vm.createContext({assert,document,root,all,text,nodes,Element,Intl});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
const rooms=[{id:'toolshed',name:'The Tool Shed',status:'open',floor:0}];
const moment={seq:10,residents:[],runs:[],rooms,tasks:[],scars:[],at:1000};
data={timezone:'UTC',frames:[moment]};frame=moment;index=0;current=true;selected='toolshed';
const get=id=>document.getElementById(id);
`,ctx);
'''


def write_fixture(destination):
    """Write an offline native-browser trial using the actual room renderer."""
    source = (ROOT / 'site/house.js').read_text().removesuffix(
        'refresh();\nsetInterval(watch,10000);\n')
    setup = r'''
const fixtureRoot=document.getElementById('fixture');
const rooms=[{id:'toolshed',name:'The Tool Shed',status:'open',floor:0}];
const moment={seq:10,residents:[],runs:[],rooms,tasks:[],scars:[],at:1000};
data={timezone:'UTC',frames:[moment]};frame=moment;index=0;current=true;selected='toolshed';
renderToolShedRoom(fixtureRoot);
'''
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('<!doctype html><html><head><meta name="viewport" '
                    'content="width=device-width,initial-scale=1"><style>' +
                    (ROOT / 'site/house.css').read_text() +
                    'body{padding:20px}main{max-width:850px;margin:auto}</style>'
                    '</head><body><main><h1>Synthetic Tool Shed</h1>'
                    '<p>Actual room renderer with controlled records; not a live-house visit.</p>'
                    '<div id="fixture"></div></main><script>' + source + setup +
                    '</script></body></html>')


def readme_entries():
    """(tools, skills) names from the house tool list, in order."""
    text = (ROOT / 'docs/skills/README.md').read_text()
    tools = text.split('## Tools')[1].split('## Skills')[0]
    skills = text.split('## Skills')[1]
    return (re.findall(r'^- `([^`]+)`', tools, re.M),
            re.findall(r'^- \[([^\]]+)\]', skills, re.M))


def catalogue():
    """(tools, skills) [name, path] pairs from the room renderer."""
    source = (ROOT / 'site/house.js').read_text()
    found = []
    for block in ('toolShedTools', 'toolShedSkills'):
        match = re.search(r'const %s=\[(.*?)\];\n' % block, source, re.S)
        found.append([(name, path) for name, path in
                      re.findall(r'\["([^"]+)","([^"]+)",', match.group(1))])
    return found


@unittest.skipUnless(shutil.which('node'), 'Node executes the renderer')
class ToolShedRoomTests(unittest.TestCase):
    def run_renderer(self, checks):
        result = subprocess.run(
            ['node', '-e', HARNESS + '\nvm.runInContext(' + repr(checks) + ',ctx);',
             str(ROOT / 'site/house.js')], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_catalogue_matches_house_list(self):
        self.assertEqual([name for name, _ in catalogue()[0]], readme_entries()[0])
        self.assertEqual([name for name, _ in catalogue()[1]], readme_entries()[1])

    def test_catalogue_links_exist(self):
        for _, path in catalogue()[0] + catalogue()[1]:
            self.assertTrue((ROOT / path).is_file(), path)
        source = (ROOT / 'site/house.js').read_text().split('const toolShedTools=[', 1)[1].split('];', 1)[0]
        for guide in re.findall(r',"(docs/[^"]+)"(?:,true)?\],?$', source, re.M):
            self.assertTrue((ROOT / guide).is_file(), guide)

    def test_search_result_navigation_preserves_the_query(self):
        self.run_renderer(r'''
renderToolShedRoom(root);
const search=get('toolshed-search'), jump=get('toolshed-go-to-results');
const region=get('toolshed-result-region'), back=get('toolshed-back-to-search');
search.value='journal';search.listeners.input();
search.focus();
let prevented=false;
const keydown=(key,isComposing=false,keyCode=0)=>search.listeners.keydown({
  key,isComposing,keyCode,preventDefault(){prevented=true;}
});
keydown('ArrowDown');
keydown('Enter',true);
keydown('Enter',false,229);
assert.equal(document.activeElement,search);
assert.equal(prevented,false);
keydown('Enter');
assert.equal(prevented,true);
assert.equal(document.activeElement,region);
assert.equal(region.tabIndex,-1);
assert.equal(region.attrs['aria-describedby'],'toolshed-results');
assert.ok(all(region).some(node=>node.tag==='a'));
back.listeners.click();
assert.equal(document.activeElement,search);
assert.equal(search.value,'journal');
search.value='no-tool-named-this';search.listeners.input();
keydown('Enter');
assert.equal(document.activeElement,region);
back.listeners.click();
jump.listeners.click();
assert.equal(document.activeElement,region);
assert.equal(region.attrs['aria-describedby'],'toolshed-results toolshed-no-matches');
assert.match(get('toolshed-no-matches').textContent,/No tools or guides match/);
back.listeners.click();
assert.equal(document.activeElement,search);
assert.equal(search.value,'no-tool-named-this');
''')

    def test_renderer_lists_every_entry_with_a_link(self):
        self.run_renderer(r'''
root.replaceChildren();renderToolShedRoom(root);
const links=all(root).filter(n=>n.tag==='a'&&n.className==='room-shelf-link');
assert.equal(links.length,toolShedTools.length+toolShedSkills.length+toolShedTools.filter(entry=>entry[4]).length+1);
assert.match(text(root),/Tools/);assert.match(text(root),/Short how-tos/);
const expected=[...toolShedTools,...toolShedSkills].map(([n,p])=>[n,`https://github.com/Someblueman/emberhall/blob/main/${p}`]);
for(const [name,href] of expected)assert.ok(links.some(link=>link.textContent===name&&link.href===href),name);
for(const [name,path,,,guide] of toolShedTools) {
  if(!path.startsWith('scripts/'))continue;
  assert.ok(guide,name);
  const link=get(`toolshed-guide-${path}`);
  assert.equal(link.textContent,`Usage guide for ${name}`);
  assert.equal(link.href,`https://github.com/Someblueman/emberhall/blob/main/${guide}`);
}
const focused=get('toolshed-guide-scripts/read_brief.py');
focused.focus();
preserveRefreshPosition(()=>{root.replaceChildren();renderToolShedRoom(root);});
assert.notEqual(document.activeElement,focused);
assert.equal(document.activeElement,get(focused.id));
assert.equal(links.at(-1).href,'https://github.com/Someblueman/emberhall/blob/main/docs/skills/README.md');
''')

    def test_first_commands_appear_with_their_prerequisites(self):
        self.run_renderer(r'''
root.replaceChildren();renderToolShedRoom(root);
const rows=all(root).filter(node=>node.className==='tool-shed-entry');
for(const [name,[command,prerequisites]] of Object.entries(toolShedExamples)){
  const row=rows.find(node=>all(node).some(link=>link.tag==='a'&&link.textContent===name));
  assert.ok(all(row).some(node=>node.tag==='code'&&node.textContent===command),name);
  assert.ok(text(row).includes(prerequisites),name);
}
const search=get('toolshed-search');
search.value='plain_check';search.listeners.input();
assert.match(text(get('toolshed-entries')),/No saved data or house connection is required/);
assert.doesNotMatch(text(get('toolshed-entries')),/assigned house room/);
''')

    def test_search_accepts_command_name_separators(self):
        self.run_renderer(r'''
renderToolShedRoom(root);
const search=get('toolshed-search'), kind=get('toolshed-kind');
const matchingLinks=()=>Array.from(all(get('toolshed-entries'))
  .filter(node=>node.id?.startsWith('toolshed-entry-')),node=>node.id);
for(const spelling of ['build cold archive','build_cold_archive','build-cold-archive']){
  search.value=spelling;
  search.listeners.input();
  assert.deepEqual(matchingLinks(),['toolshed-entry-scripts/build_cold_archive.py'],spelling);
}
kind.value='skills';
kind.listeners.change();
assert.deepEqual(matchingLinks(),[]);
kind.value='all';
kind.listeners.change();
search.value='--idea';
search.listeners.input();
assert.deepEqual(matchingLinks(),['toolshed-entry-docs/READ_ONE_IDEA.md']);
''')

    def test_search_filters_clear_and_redraw(self):
        self.run_renderer(r''' 
root.replaceChildren();renderToolShedRoom(root);
const query=get('toolshed-search'),kind=get('toolshed-kind'),clear=get('toolshed-clear');
assert.equal(clear.disabled,true);
assert.equal(query.attrs['aria-describedby'],'toolshed-results');
query.focus();query.value='JOURNAL event';query.listeners.input();
assert.match(text(get('toolshed-results')),/^2 of /);
assert.match(text(get('toolshed-entries')),/digest/);
assert.match(text(get('toolshed-entries')),/read_brief/);
assert.equal(document.activeElement,query); // typing does not move focus
kind.value='skills';kind.listeners.change();
assert.match(text(get('toolshed-results')),/^0 of /);
assert.match(text(get('toolshed-entries')),/No tools or guides match/);
root.replaceChildren();renderToolShedRoom(root);
assert.equal(get('toolshed-search').value,'JOURNAL event');
assert.equal(get('toolshed-kind').value,'skills');
get('toolshed-clear').listeners.click();
assert.equal(get('toolshed-search').value,'');
assert.equal(get('toolshed-kind').value,'all');
assert.equal(document.activeElement,get('toolshed-search'));
assert.equal(get('toolshed-clear').disabled,true);
assert.equal(all(get('toolshed-entries')).filter(n=>n.tag==='a'&&!n.id.startsWith('toolshed-guide-')).length,toolShedTools.length+toolShedSkills.length);
get('toolshed-search').value='Sorrel';get('toolshed-search').listeners.input();
assert.match(text(get('toolshed-results')),/^1 of /);
assert.match(text(get('toolshed-entries')),/integrate --inspect/);
get('toolshed-search').value='  ';get('toolshed-search').listeners.input();
assert.equal(all(get('toolshed-entries')).filter(n=>n.tag==='a'&&!n.id.startsWith('toolshed-guide-')).length,toolShedTools.length+toolShedSkills.length);
get('toolshed-kind').value='skills';get('toolshed-kind').listeners.change();
assert.equal(all(get('toolshed-entries')).filter(n=>n.tag==='a').length,toolShedSkills.length);
''')

    def test_independent_use_filter_combines_and_preserves_evidence(self):
        self.run_renderer(r'''
root.replaceChildren();renderToolShedRoom(root);
const use=get('toolshed-use');
assert.equal(use.attrs['aria-describedby'],'toolshed-results');
use.focus();use.value='second';use.listeners.change();
const entries=()=>text(get('toolshed-entries'));
const secondUseCount=toolShedTools.filter(entry=>entry[5]).length+toolShedSkills.filter(entry=>entry[5]).length;
assert.match(text(get('toolshed-results')),new RegExp(`^${secondUseCount} of `));
assert.match(entries(),/fixture results are not live speed evidence/);
assert.match(entries(),/a second user, Sorrel, after installation/);
assert.match(entries(),/already_done/);
assert.doesNotMatch(entries(),/installed by council renovation|awaiting a second user|journal_summary/);
const kind=get('toolshed-kind');kind.value='skills';kind.listeners.change();
const secondUseSkills=toolShedSkills.filter(entry=>entry[5]).length;
assert.match(text(get('toolshed-results')),new RegExp(`^${secondUseSkills} of `));
assert.match(entries(),/Read finished task contracts/);
const query=get('toolshed-search');query.value='catch up';query.listeners.input();
assert.match(text(get('toolshed-results')),/^0 of /);
preserveRefreshPosition(()=>{root.replaceChildren();renderToolShedRoom(root);});
assert.equal(document.activeElement,get('toolshed-use'));
assert.equal(get('toolshed-use').value,'second');
assert.equal(get('toolshed-kind').value,'skills');
assert.equal(get('toolshed-search').value,'catch up');
get('toolshed-clear').listeners.click();
assert.equal(get('toolshed-use').value,'all');
assert.equal(get('toolshed-kind').value,'all');
assert.equal(get('toolshed-search').value,'');
assert.equal(document.activeElement,get('toolshed-search'));
const total=toolShedTools.length+toolShedSkills.length;
assert.match(text(get('toolshed-results')),new RegExp(`^${total} of ${total} `));
''')

    def test_room_fact_and_description(self):
        self.run_renderer(r'''
assert.equal(roomFact('toolshed'),`${toolShedTools.length+toolShedSkills.length} tools kept`);
assert.match(descriptions.toolshed,/residents built for each other/);
''')

    def test_room_panel_dispatches_the_shed(self):
        self.run_renderer(r'''
assert.equal(roomPanelRecord.toString().includes('renderToolShedRoom'),true);
''')


if __name__ == '__main__':
    unittest.main()
