"""Browser query port compared with Python companions and actual page reducers."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from house import history_room_index as rooms, history_summary_index as summaries
from tests.test_history_room_index import fixture as room_fixture
from tests.test_history_summary_index import fixture as summary_fixture, catalog

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT/'site/history-companions.js'
SOURCE = ROOT/'site/house.js'
RUNNER = r'''
const fs=require('node:fs'),api=require(process.argv[1]);
const input=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
api.validateRoom(input.room,input.identity);api.validateSummary(input.summary,input.identity);
const result=input.queries.map(q=>{
 if(api.ordinalForSequence(input.room,input.room.sequences[q.end])!==q.end)throw Error('sequence ordinal mismatch');
 const moment=q.moment||input.frames[q.end];
 return {room:{tasks:api.workshopTasks(input.room,q.end,moment,q.at),
               titles:(q.labels||[]).map(([id,i])=>api.taskTitleAt(input.room,id,i,moment))},
         summary:{activity:api.latelyEvents(input.summary,q.end,q.limit),
                  growth:api.recentGrowth(input.summary,q.end,q.at),
                  catalog:api.completedCatalog(input.summary,q.end,moment,q.catalog||[])}};
});
if(input.verifyCopies){
 const assert=require('node:assert/strict'),before=JSON.stringify([input.room,input.summary]);
 for(const q of input.queries){
   const moment=q.moment||input.frames[q.end],tasks=api.workshopTasks(input.room,q.end,moment,q.at);
   if(tasks.length){tasks[0].events.push({forged:true});tasks[0].title='changed';}
   const growth=api.recentGrowth(input.summary,q.end,q.at);if(growth.length)growth[0].title='changed';
   const cat=api.completedCatalog(input.summary,q.end,moment,q.catalog||[]);if(cat.length)cat[0].title='changed';
 }
 assert.equal(JSON.stringify([input.room,input.summary]),before);
}
process.stdout.write(JSON.stringify(result));
'''


def combined(count=650):
    full = room_fixture(count)
    changes = summary_fixture(count)
    for task_frame, change_frame in zip(full['frames'], changes['frames']):
        task_frame.update(at=change_frame['at'], rooms=change_frame['rooms'], shelf=change_frame['shelf'])
    return full


def browser_answers(room, summary, frames, queries, verify_copies=False):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'input.json'
        path.write_bytes(rooms.packed({'room': room, 'summary': summary, 'frames': frames, 'queries': queries,
                                      'identity': {key: room[key] for key in summaries.IDENTITY},
                                      'verifyCopies': verify_copies}))
        run = subprocess.run(['node', '-e', RUNNER, str(MODULE), str(path)], capture_output=True, check=True, timeout=180)
        return json.loads(run.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node runs the real browser module')
class CompanionQueryTests(unittest.TestCase):
    def compare(self, full, queries):
        room, summary = rooms.build(full), summaries.build(full)
        got = browser_answers(room, summary, full['frames'], queries, True)
        real_rooms = rooms.javascript_oracle(full, queries, SOURCE)
        real_summaries = summaries.javascript_oracle(full, queries, SOURCE)
        self.assertEqual(got, [{'room': a, 'summary': b} for a, b in zip(real_rooms, real_summaries)])
        python_summaries = summaries.answers(summary, full['frames'], queries)
        python_rooms = [{'tasks': rooms.workshop_tasks(room, q['end'], q.get('moment', full['frames'][q['end']]), q['at']),
                         'titles': [rooms.task_title_at(room, task_id, i, q.get('moment', full['frames'][q['end']]))
                                    for task_id, i in q.get('labels', [])]} for q in queries]
        self.assertEqual(got, [{'room': a, 'summary': b} for a, b in zip(python_rooms, python_summaries)])

    def test_boundaries_renames_finish_receipts_and_time_windows(self):
        full = combined()
        queries = [{'end': i, 'at': full['frames'][i]['at']+offset, 'limit': limit, 'catalog': catalog(),
                    'labels': [[key, max(0, i-1)] for key in ['t-0', 't-1', 'absent-id', '']]}
                   for i in [0, 1, 44, 45, 255, 256, 310, 311, 598, 599, 600, 649]
                   for offset, limit in [(0, 8), (43200, 600), (43201, 0)]]
        partial = copy.deepcopy(full['frames'][-1])
        partial['tasks'] = [{'id': 'partial', 'title': 'Only in this snapshot', 'status': 'open'}]
        queries.append({'end': 649, 'at': partial['at'], 'limit': 8, 'catalog': catalog(), 'moment': partial,
                        'labels': [['partial', 649], ['t-0', 0]]})
        self.compare(full, queries)

    def test_numeric_prototype_ids_missing_actors_and_chapters(self):
        full = {**room_fixture(0), 'frames': []}
        entries = catalog()+[{'id': 'every-promise-two-endings', 'category': 'creation', 'href': 'projects/endings/'}]
        for i in range(6):
            full['frames'].append({'seq': i+1, 'at': i, 'tasks': [
                {'id': key, 'title': key, 'status': 'open'} for key in ['10', '2', '__proto__', 'constructor']],
                'event': {'op': 'say', **({'actor': None} if i % 2 else {})},
                'shelf': {'projects': [{'id': 'p', 'idea': 'every-promise-two-endings', 'title': 'Endings',
                    'status': 'active' if i < 4 else 'done', 'milestones': [{'milestone': 'First'}],
                    'completed': [{'stage': 0, 'sequence': 2, 'evidence': 'Witness', 'milestone': 'First'}] if i >= 1 else []}]}})
        self.compare(full, [{'end': i, 'at': i, 'limit': 8, 'catalog': entries,
                             'labels': [['__proto__', i], ['unknown', i]]} for i in range(6)])

    def test_workshop_budget_counts_only_context_used_by_the_query(self):
        full = combined(5)
        moment = copy.deepcopy(full['frames'][-1])
        moment['tasks'] = [{'id': 'work', 'title': 'Earlier work', 'status': 'done'}]
        moment['residents'] = [{'id': 'reviewer', 'name': 'Independent reviewer'}]
        moment['runs'] = [
            {'id': 'built', 'resident': 'builder', 'finished_tasks': [{'task': 'work'}]},
            {'id': 'reviewed', 'resident': 'reviewer', 'outcome': 'success',
             'assignment': {'help_request': 'source-review-built', 'lane': 'review'}},
        ]
        clean = {'end': 4, 'at': moment['at'], 'limit': 0, 'moment': moment}
        crowded = copy.deepcopy(clean)
        for i in range(300):
            crowded['moment']['runs'].append({
                'id': f'unrelated-{i}', 'resident': 'builder',
                'assignment': {'handoff': f'{i}: ' + 'x' * 14000},
            })
        first, second = browser_answers(
            rooms.build(full), summaries.build(full), full['frames'], [clean, crowded])
        self.assertEqual(first, second)
        work = next(task for task in second['room']['tasks'] if task['id'] == 'work')
        self.assertEqual(work['reviewers'], ['Independent reviewer'])

    def test_wrong_identity_shape_budget_and_negative_ordinals_refuse(self):
        full = combined(5)
        room, summary = rooms.build(full), summaries.build(full)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.json'
            path.write_bytes(rooms.packed({'room': room, 'summary': summary}))
            code = r'''
const api=require(process.argv[1]),fs=require('node:fs'),assert=require('node:assert/strict');
const {room,summary}=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const identity={house_id:room.house_id,journal_head:room.journal_head,source_head:room.source_head};
for(const key of Object.keys(identity)){
 assert.throws(()=>api.validateRoom(room,{...identity,[key]:'wrong'}));
 assert.throws(()=>api.validateSummary(summary,{...identity,[key]:'wrong'}));
}
const bad=structuredClone(summary);bad.completions=[[-1,'idea']];assert.throws(()=>api.validateSummary(bad,identity));
const order=structuredClone(room);order.task_order.reverse();order.task_order.push(order.task_order[0]);assert.throws(()=>api.validateRoom(order,identity));
const text=structuredClone(summary);text.activity[0][1].title='x'.repeat(16385);assert.throws(()=>api.validateSummary(text,identity));
const dense=structuredClone(summary);dense.growth=[[0,{seq:summary.sequences[0],kind:'room',verb:'Open',excess:Array(1000001).fill(0)}]];
assert.throws(()=>api.validateSummary(dense,identity),/Container allocation/);
assert.equal(api.ordinalForSequence({sequences:[1,5,9]},5),1);
assert.throws(()=>api.ordinalForSequence({sequences:[1,5,9]},6));assert.throws(()=>api.ordinalForSequence(summary,true));
const huge=structuredClone(summary);huge.excess='x'.repeat(api.LIMITS.index+1);assert.throws(()=>api.validateSummary(huge,identity),/byte ceiling/);
assert.throws(()=>api.latelyEvents(summary,-1,8));assert.throws(()=>api.recentGrowth(summary,true,0));
assert.throws(()=>api.latelyEvents(summary,0,601));assert.throws(()=>api.workshopTasks(room,0,{seq:999},0));
'''
            subprocess.run(['node', '-e', code, str(MODULE), str(path)], capture_output=True, check=True)


def measure(public_directory):
    from house.public_history import decode, join_parts
    root = Path(public_directory)
    wire = {**join_parts(json.loads((root/'history.json').read_bytes()), lambda path: (root/path).read_bytes()), 'parts': []}
    full = decode(wire)
    frames = full['frames']
    if len(frames) < 50_000:
        raise ValueError('Require at least 50000 real retained public frames')
    room, summary = rooms.build(full), summaries.build(full)
    entries = json.loads((ROOT/'site/projects.json').read_bytes())['projects']
    ends = {0, 1, 255, 256, 599, 600, len(frames)//2, len(frames)-2, len(frames)-1}
    for key in ('growth', 'completions'):
        rows = summary[key]
        for ordinal, _ in [*rows[:2], *rows[len(rows)//2:len(rows)//2+2], *rows[-2:]]:
            ends.update((max(0, ordinal-1), ordinal, min(len(frames)-1, ordinal+1)))
    queries = [{'end': i, 'at': frames[i]['at']+offset, 'limit': limit, 'catalog': entries,
                'labels': [[t['id'], i] for t in frames[i].get('tasks', [])[:3]]+[['absent-id', i]]}
               for i in sorted(ends) for offset, limit in [(0, 8), (43200, 50), (43201, 0)]]
    import hashlib
    with tempfile.TemporaryDirectory(prefix='browser-companion-real-') as folder:
        path = Path(folder)/'input.json'
        path.write_bytes(rooms.packed({'room': room, 'summary': summary, 'projection': wire, 'queries': queries,
                                      'identity': {key: room[key] for key in summaries.IDENTITY}}))
        run = subprocess.run(['node', '-e', MEASURE_RUNNER, str(MODULE), str(path), str(SOURCE)],
                             capture_output=True, check=True, timeout=180)
        report = json.loads(run.stdout)
    return {**report, 'frames': len(frames),
            'public_listing_sha256': hashlib.sha256((root/'history.json').read_bytes()).hexdigest(),
            'module_sha256': hashlib.sha256(MODULE.read_bytes()).hexdigest(),
            'room_index_sha256': hashlib.sha256(rooms.packed(room)).hexdigest(),
            'summary_index_sha256': hashlib.sha256(rooms.packed(summary)).hexdigest()}


MEASURE_RUNNER = "const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),api=require(process.argv[1]);\nconst input=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),code=fs.readFileSync(process.argv[3],'utf8');\nconst between=(a,b)=>{const i=code.indexOf(a),j=code.indexOf(b,i);if(i<0||j<0)throw Error('missing reducer');return code.slice(i,j);};\nconst functions=between('function taskReadinessLabel(', 'function taskProjectLabel(')+\n between('function taskReviewers(', 'let workshopState=')+\n between('function taskTitleAt(', 'function latelySentence(')+\n between('const QUIET_OPS=', 'function taskTitleAt(')+\n between('function titleFor(', 'const p =')+\n between('function projectProgressChanges(', 'function buildCatchupDigest(')+\n between('function recentGrowth(', 'function renderChoiceProgress(')+\n between('function collectionUrl(', 'function loadCatalog(')+\n between('function completedCatalog(', 'let galleryState=')+\n code.slice(code.indexOf('function roomStatus('),code.indexOf('\\n',code.indexOf('function roomStatus(')))+\n between('function decodePublicHistory(', 'function refreshView(');\nconst ctx=vm.createContext({});vm.runInContext(functions,ctx);ctx.data=ctx.decodePublicHistory(input.projection);\napi.validateRoom(input.room,input.identity);api.validateSummary(input.summary,input.identity);\nlet maxBytes=0;\nfor(const q of input.queries){\n assert.equal(api.ordinalForSequence(input.room,input.room.sequences[q.end]),q.end);\n ctx.index=q.end;ctx.frame=q.moment||ctx.data.frames[q.end];ctx.catalog=q.catalog||[];\n const wanted={tasks:ctx.workshopTasks(ctx.data.frames,ctx.frame,q.at),titles:(q.labels||[]).map(([id,i])=>ctx.taskTitleAt(id,i)),\n               activity:ctx.latelyEvents(q.limit),growth:ctx.recentGrowth(ctx.data.frames,q.end,q.at),catalog:ctx.completedCatalog()};\n const got={tasks:api.workshopTasks(input.room,q.end,ctx.frame,q.at),titles:(q.labels||[]).map(([id,i])=>api.taskTitleAt(input.room,id,i,ctx.frame)),\n            activity:api.latelyEvents(input.summary,q.end,q.limit),growth:api.recentGrowth(input.summary,q.end,q.at),catalog:api.completedCatalog(input.summary,q.end,ctx.frame,ctx.catalog)};\n const serialized=JSON.stringify(got);maxBytes=Math.max(maxBytes,Buffer.byteLength(serialized));\n assert.deepStrictEqual(JSON.parse(serialized),JSON.parse(JSON.stringify(wanted)),`ordinal ${q.end}`);\n}\nprocess.stdout.write(JSON.stringify({equal_combined_queries:input.queries.length,max_combined_answer_bytes:maxBytes}));\n"

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--public-directory', type=Path)
    args = parser.parse_args()
    if args.public_directory:
        print(json.dumps(measure(args.public_directory), indent=2))
    else:
        unittest.main(argv=['test_history_companions'])
