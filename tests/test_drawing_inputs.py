"""Differential drawings across record/time changes and counted input scans."""
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_scenery_paths import SCRIPT

ROOT = Path(__file__).resolve().parents[1]

# Reuse the existing inert SVG DOM, rather than a second renderer.
HARNESS = SCRIPT.split("run(`data=")[0]
TRIAL = r'''
const candidate=run('drawHouse').toString();
// Reconstruct the pre-repair repeated scans as the differential control.
const legacy=candidate
 .replace('const members=roomOccupants(frame,room.id);\n      return {room,members,depth:roomDepth(room,members.length)};',
          'const count=roomOccupants(frame,room.id).length;\n      return {room,depth:roomDepth(room,count)};')
 .replace(/  const scarsByRoom=new Map\(\);[\s\S]*?  \/\/ Architectural/,
          '  // Architectural')
 .replace('layouts.forEach(({room,members,x,y,depth})=>{',
          'layouts.forEach(({room,x,y,depth})=>{\n    const members=roomOccupants(frame,room.id);')
 .replace('scarsByRoom.get(room.id)||[]','visibleScars().filter(s=>s.room===room.id)');
assert.notEqual(candidate,legacy);context.legacy=legacy;context.candidate=candidate;
run(`data={name:'Controlled drawing',frames:[],scars:{}};current=false;
 frame={seq:1,at:1000,rooms:['door','hearth','workshop','archive','council','bedroom',
 'counting','assay','study','parlor','gallery','chronicle','salvage'].map(id=>({id,name:id})),
 residents:[],runs:[],scars:[],tasks:[],council:{pending:0},lessons:0};data.frames=[frame];
 let occupancyCalls=0,scarCalls=0;
 const occupantsOriginal=roomOccupants,scarsOriginal=visibleScars;
 roomOccupants=(...args)=>{occupancyCalls++;return occupantsOriginal(...args)};
 visibleScars=(...args)=>{scarCalls++;return scarsOriginal(...args)};
`);
function trial() {
 run('drawHouse=eval("("+candidate+")");occupancyCalls=0;scarCalls=0;drawHouse();');
 const actual=normalized(nodes.house),counts=run('[occupancyCalls,scarCalls]');
 assert.deepEqual(Array.from(counts),[14,1]); // One extra occupancy scan is dorm paging.
 run('drawHouse=eval("("+legacy+")");occupancyCalls=0;scarCalls=0;drawHouse();');
 assert.deepEqual(actual,normalized(nodes.house));
 assert.deepEqual(Array.from(run('[occupancyCalls,scarCalls]')),[27,13]);
}
// Empty scene, crowded room, sleeping/unconfirmed poses, ordered old marks,
// inferred lease scars, then a new frame and advancing historical clock.
trial();
run(`frame.residents=Array.from({length:35},(_,i)=>({id:'r'+i,name:'Guest '+i,
 room:i<20?'workshop':'bedroom',pose:i%5===0?'unconfirmed':i%3===0?'sleeping':'working',
 agent:'codex',presence:'awake'}));
 frame.scars=Array.from({length:90},(_,i)=>({id:'s'+i,room:i%2?'workshop':'hearth',mended:i%3===0}));
 frame.tasks=[{id:'expired',generation:2,status:'claimed',until:900,owner:'r1',title:'Expired work'},
 {id:'live',generation:1,status:'claimed',until:1100,owner:'r2',title:'Live work'}];`);
trial();
run(`frame={...frame,seq:2,at:1200,residents:frame.residents.map(r=>({...r,room:'archive'})),
 scars:[{id:'new',room:'archive',mended:true}]};data.frames=[frame];`);
trial();
run('frame.at=800;');trial();
// No room means no scar scan, including an empty other floor.
run('drawHouse=eval("("+candidate+")");frame.rooms=[];occupancyCalls=0;scarCalls=0;drawHouse();');
assert.equal(run('scarCalls'),0);
console.log('Four full SVG trees identical; occupancy scans 27 to 14; scar scans 13 to 1.');
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes actual drawing code')
class DrawingInputsTests(unittest.TestCase):
    def test_record_inputs_are_reused_only_within_one_redraw(self):
        result = subprocess.run(['node', '-e', HARNESS + TRIAL, str(ROOT/'site/house.js')],
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Four full SVG trees identical', result.stdout)
