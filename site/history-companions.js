/* Bounded public room/summary queries. No network, publisher or page activation. */
(function(root){
"use strict";
const LIMITS=Object.freeze({index:20000000,result:4000000,frames:225000,tasks:8000,rows:100000,slots:1000000,text:16384});
const MAX_REVIEW_WORK=250000;
const encoder=new TextEncoder(), bytes=value=>encoder.encode(JSON.stringify(value)).length;
const object=value=>value!==null&&typeof value==="object"&&!Array.isArray(value);
const own=(value,key)=>Object.hasOwn(value,key);
const clone=value=>structuredClone(value);
const fail=message=>{throw new Error(message);};
const FIELDS=["id","owner","status","until","generation","ready","project"];
const LABELS=new Set(["Created","Claimed","Lease renewed","Released","Finished","Queue updated · Declared ready","Queue updated · Not queued","Queue updated · Readiness unknown (unrecorded)"]);
const QUIET=new Set(["life","renew","owner-admissions","owner-migrate","council-sync"]);
function bounded(value,limit,label){if(bytes(value)>limit)fail(`${label} byte ceiling; partition publication`);}
function scalar(value){
  if(value!==null&&!["string","boolean","number"].includes(typeof value))fail("Non-scalar field");
  if(typeof value==="number"&&!Number.isFinite(value))fail("Nonfinite field");
  if(typeof value==="string"&&encoder.encode(value).length>LIMITS.text)fail("Text ceiling");
}
function slots(value){
  let count=0;const stack=[{iterator:[value].values(),depth:0}];
  while(stack.length){
    const top=stack.at(-1),next=top.iterator.next();if(next.done){stack.pop();continue;}
    const item=next.value;
    if(typeof item==="string")scalar(item);
    else if(Array.isArray(item)||object(item)){
      const array=Array.isArray(item),keys=array?null:Object.keys(item);
      count+=array?item.length:keys.length;
      if(count>LIMITS.slots||top.depth>8)fail("Container allocation ceiling");
      if(keys)keys.forEach(scalar);
      stack.push({iterator:(array?item:Object.values(item)).values(),depth:top.depth+1});
    }
  }
  return count;
}
function keys(value,expected){return object(value)&&Object.keys(value).length===expected.length&&expected.every(k=>own(value,k));}
function base(value,identity,kind){
  bounded(value,LIMITS.index,"Index");
  const fields=["version","house_id","journal_head","source_head","sequences",...(kind==="room"?["task_order","tasks"]:["activity","growth","completions"])];
  if(!keys(value,fields)||value.version!==1||!["house_id","journal_head","source_head"].every(k=>typeof identity?.[k]==="string"&&identity[k]&&value[k]===identity[k]))fail("Publication identity mismatch");
  if(!Array.isArray(value.sequences)||value.sequences.length>LIMITS.frames||value.sequences.some((s,i)=>!Number.isSafeInteger(s)||s<1||(i&&s<=value.sequences[i-1])))fail("Invalid sequence index");
  slots(value);
}
function floor(rows,ordinal){let lo=0,hi=rows.length;while(lo<hi){const mid=(lo+hi)>>>1;if(rows[mid][0]<=ordinal)lo=mid+1;else hi=mid;}return lo-1;}
function ordinalForSequence(value,sequence){
  if(!Number.isSafeInteger(sequence)||sequence<1)fail("Invalid event sequence");
  let lo=0,hi=value.sequences.length;
  while(lo<hi){const mid=(lo+hi)>>>1;if(value.sequences[mid]<sequence)lo=mid+1;else hi=mid;}
  if(value.sequences[lo]!==sequence)fail("Event absent from this publication");return lo;
}
function end(value,ordinal){if(!Number.isSafeInteger(ordinal)||ordinal<0||ordinal>=value.sequences.length)fail("Unknown frame ordinal");}
function snapshot(entry,ordinal){const p=floor(entry.presence,ordinal);return p<0||entry.presence[p][1]<ordinal?null:entry.states[floor(entry.states,ordinal)][1];}
function validateRoom(value,identity){
  base(value,identity,"room");
  if(!object(value.tasks)||Object.keys(value.tasks).length>LIMITS.tasks||!Array.isArray(value.task_order)||value.task_order.length!==Object.keys(value.tasks).length||
     new Set(value.task_order).size!==value.task_order.length||value.task_order.some(id=>typeof id!=="string"||!id||!own(value.tasks,id)))fail("Invalid task order");
  let count=0;
  for(const id of value.task_order){
    const entry=value.tasks[id];if(!keys(entry,["states","presence","events"]))fail("Invalid task history");
    for(const key of ["states","presence","events"]){
      const rows=entry[key];if(!Array.isArray(rows))fail("Invalid sparse rows");count+=rows.length;let last=-1;
      for(const row of rows){
        if(!Array.isArray(row)||row.length!==2||!Number.isSafeInteger(row[0])||row[0]<=last||row[0]>=value.sequences.length)fail("Invalid sparse ordinal");
        const [ordinal,payload]=row;
        if(key==="presence"){
          if(!Number.isSafeInteger(payload)||payload<ordinal||payload>=value.sequences.length||(last>=0&&ordinal<=last+1))fail("Invalid presence interval");last=payload;
        }else{
          if(!object(payload))fail("Invalid sparse payload");Object.values(payload).forEach(scalar);
          if(key==="states"){
            if(payload.id!==id||Object.keys(payload).some(k=>![...FIELDS,"title"].includes(k)))fail("Invalid task metadata");
          }else if(!["seq","label","actor"].every(k=>own(payload,k))||Object.keys(payload).some(k=>!["seq","label","actor","actorId","at"].includes(k))||payload.seq!==value.sequences[ordinal]||!LABELS.has(payload.label))fail("Invalid task event");
          last=ordinal;
        }
      }
    }
    if(!entry.states.length||!entry.presence.length||entry.states[0][0]!==entry.presence[0][0]||entry.states.some(([i])=>snapshot(entry,i)===null)||
       (entry.events.length&&entry.events[0][0]<entry.states[0][0]))fail("Task snapshot/presence mismatch");
  }
  if(count>LIMITS.rows)fail("Row allocation ceiling");return value;
}
function validateSummary(value,identity){
  base(value,identity,"summary");let count=0;
  for(const key of ["activity","growth","completions"]){
    const rows=value[key];if(!Array.isArray(rows))fail("Invalid sparse rows");count+=rows.length;let last=-1;
    for(const row of rows){
      if(!Array.isArray(row)||row.length!==2||!Number.isSafeInteger(row[0])||row[0]<0||row[0]<last||row[0]>=value.sequences.length)fail("Invalid sparse ordinal");
      const [i,payload]=row;
      if(key==="completions"){if(payload!==null&&typeof payload!=="string")fail("Invalid completion idea");}
      else{
        if(!object(payload)||payload.seq!==value.sequences[i])fail("Invalid summary record");Object.values(payload).forEach(scalar);
        if(key==="activity"){
          if(payload.index!==i||i===last||!["seq","index"].every(k=>own(payload,k))||Object.keys(payload).some(k=>!["seq","index","op","actor","title","at"].includes(k))||QUIET.has(payload.op)||payload.actor==="watch-keeper")fail("Invalid activity record");
        }else if(!["kind","verb","seq"].every(k=>own(payload,k))||Object.keys(payload).some(k=>!["kind","verb","seq","at","id","title","status","milestone"].includes(k))||!["room","project"].includes(payload.kind)||typeof payload.verb!=="string")fail("Invalid growth record");
      }
      last=i;
    }
  }
  if(count>LIMITS.rows)fail("Row allocation ceiling");return value;
}
function metadata(task){const row={};for(const key of FIELDS)if(own(task,key))row[key]=task[key];if(task.plain)row.title=task.plain;else if(own(task,"title"))row.title=task.title;return row;}
function taskTitleAt(value,id,ordinal,fallback){
  if(!id)return "";end(value,ordinal);
  if(own(value.tasks,id))for(const at of [ordinal,ordinal-1]){const row=snapshot(value.tasks[id],at);if(row!==null)return row.title;}
  const row=(fallback.tasks||[]).find(t=>t.id===id);return row?row.plain||row.title:id.replaceAll("-"," ");
}
function taskReviewers(moment,records) {
  if(!records.size)return new Map();
  const runs=(moment.runs||[]).filter(r=>!Number.isInteger(r.sequence)||r.sequence<=moment.seq);
  const names=new Map((moment.residents||[]).map(r=>[r.id,r.name]));
  if(moment.run_task_reviewers){
    const result=new Map();
    for(const id of records.keys()){
      if(!own(moment.run_task_reviewers,id))continue;
      const ids=moment.run_task_reviewers[id];
      if(!Array.isArray(ids)||ids.some(id=>typeof id!=="string"))fail("Invalid Workshop reviewer receipt");
      result.set(id,[...new Set(ids.map(id=>names.get(id)||id))]);
    }
    return result;
  }
  const byRun=new Map();
  for(const run of runs) {
    const match=/^source-review-(.+)$/.exec(run.assignment?.help_request||"");
    if(!match||run.assignment?.lane!=="review"||run.outcome!=="success")continue;
    const list=byRun.get(match[1])||[];list.push(run);byRun.set(match[1],list);
  }
  const result=new Map();
  let work=0,answerBytes=0;
  for(const run of runs) {
    const matches=byRun.get(run.id),receipts=run.finished_tasks;
    if(!matches?.length||!receipts?.length)continue;
    work+=matches.length+receipts.length;
    if(work>MAX_REVIEW_WORK)fail("Workshop reviewer work exceeds budget");
    const reviewers=[...new Set(matches.filter(r=>r.resident!==run.resident).map(r=>names.get(r.resident)||r.resident))];
    if(!reviewers.length)continue;
    const size=reviewers.reduce((size,name)=>size+bytes(name)+1,2);
    for(const done of receipts) {
      if(records.has(done.task)&&(!Number.isInteger(done.sequence)||done.sequence<=moment.seq)){
        answerBytes+=size;
        if(answerBytes>LIMITS.result)fail("Workshop reviewer answer exceeds byte budget");
        result.set(done.task,reviewers);
      }
    }
  }
  return result;
}
function workshopTasks(value,ordinal,moment,at){
  end(value,ordinal);if(moment.seq!==value.sequences[ordinal])fail("Selected moment sequence mismatch");
  // The frame reader bounds runs, while taskReviewers bounds the join work.
  bounded({tasks:moment.tasks||[],residents:moment.residents||[]},LIMITS.result,"Workshop context");
  const visible=new Map((moment.tasks||[]).map(t=>[t.id,t])),records=new Map();
  for(const id of value.task_order){
    const entry=value.tasks[id],state=floor(entry.states,ordinal);if(state<0)continue;
    let row=clone(entry.states[state][1]);const presence=entry.presence[floor(entry.presence,ordinal)],lastSeen=Math.min(ordinal,presence[1]);
    const events=entry.events.slice(0,floor(entry.events,ordinal)+1),finish=events.findLast(e=>e[1].label==="Finished");
    if(finish&&finish[0]>=lastSeen){row.status="done";row.finishedSeq=finish[1].seq;}
    if(visible.has(id))row=metadata(visible.get(id));
    if(visible.has(id)||row.status==="done"){row.events=clone(events.map(e=>e[1]));records.set(id,row);}
  }
  for(const [id,task] of visible)if(!records.has(id))records.set(id,{...metadata(task),events:[]});
  const reviewers=taskReviewers(moment,records);
  const result=[...records.values()].map(row=>({...row,state:row.status==="done"?"done":row.status==="claimed"&&Number.isFinite(row.until)&&row.until<=at?"expired":row.status==="claimed"?"claimed":row.status==="open"?"unassigned":"unknown",reviewers:clone(reviewers.get(row.id)||[])}));
  bounded(result,LIMITS.result,"Workshop answer");return result;
}
function latelyEvents(value,ordinal,limit){
  end(value,ordinal);if(!Number.isSafeInteger(limit)||limit<0||limit>600)fail("Invalid activity limit");
  const result=[],start=floor(value.activity,ordinal-600)+1,stop=floor(value.activity,ordinal);
  for(let i=stop;i>=start&&result.length<limit;i--){
    const row=value.activity[i][1],last=result.at(-1);
    if(last&&last.actor===row.actor&&last.op===row.op&&row.op==="say")last.times++;
    else result.push({...clone(row),times:1});
  }
  bounded(result,LIMITS.result,"Activity answer");return result;
}
function recentGrowth(value,ordinal,at){
  end(value,ordinal);if(typeof at!=="number"||!Number.isFinite(at))fail("Invalid observation time");
  const result=[];for(let i=floor(value.growth,ordinal);i>=0;i--){const row=value.growth[i][1];if(row.at<at-43200||row.at>at)continue;result.push(clone(row));}
  bounded(result,LIMITS.result,"Growth answer");return result;
}
function collectionUrl(entry) {
  const href=entry.href;
  if(typeof href!=="string")return null;
  if(entry.category==="creation" && /^projects\/[a-z0-9-]+\/(?:[a-z0-9-]+\/)*(?:[a-z0-9_-]+\.html)?$/.test(href))return href;
  if(entry.category==="house-tool" && entry.action==="Open" && href==="chronicle/index.html")return href;
  if((entry.category==="house-tool" || (entry.category==="creation" && entry.action==="Read guide")) && /^https:\/\/github\.com\/Someblueman\/emberhall\/blob\/main\/projects\/[a-z0-9-]+\/README\.md$/.test(href))return href;
  return null;
}
function completedCatalog(value, ordinal, frame, catalog) {
  end(value,ordinal);if(frame.seq!==value.sequences[ordinal])fail("Selected moment sequence mismatch");
  bounded({shelf:frame.shelf,rooms:frame.rooms,catalog},LIMITS.result,"Gallery context");
  const allProjects=frame.shelf?.projects||[];
  const projects=allProjects.filter(project=>project.status==="done");
  const completed=new Set(projects.map(project=>project.idea)),sequence=new Map();
  // The version-1 manifest describes published artifacts, not stage admission.
  // Register a reviewed chapter explicitly; unrelated active projects stay out.
  const chapterStages={"every-promise-two-endings":0,"what-a-blended-colour-can-say":0},chapters=new Map();
  const remember=(idea,seq)=>{
    if(completed.has(idea)&&Number.isInteger(seq)&&seq>0&&seq<=frame.seq)
      sequence.set(idea,Math.max(sequence.get(idea)||0,seq));
  };
  for(const project of projects)
    for(const receipt of project.completed||[])remember(project.idea,receipt.sequence);
  for(const project of allProjects) {
    const stage=chapterStages[project.idea];
    if(!Number.isInteger(stage)||!Number.isInteger(frame.seq)||!["active","done"].includes(project.status))continue;
    for(const receipt of project.completed||[]) {
      if(receipt.stage!==stage||!Number.isInteger(receipt.sequence)||receipt.sequence<=0||receipt.sequence>frame.seq||
          typeof receipt.evidence!=="string"||!receipt.evidence.trim()||
          typeof receipt.milestone!=="string"||!receipt.milestone.trim())continue;
      const previous=chapters.get(project.idea);
      if(previous&&previous.completedChapter.sequence>=receipt.sequence)continue;
      completed.add(project.idea);
      chapters.set(project.idea,{completedChapter:receipt,projectContinues:project.status==="active"});
      // A chapter is dated by its own completion, even after later stages finish.
      sequence.set(project.idea,receipt.sequence);
    }
  }
  for(const id of Object.keys(chapterStages))if(!chapters.has(id))completed.delete(id);
  // Small projects have no stage receipts. Only consecutive published frames
  // can date their transition; a first observation or a history gap cannot.
  for(let i=0,stop=floor(value.completions,ordinal);i<=stop;i++) {
    const [at,idea]=value.completions[i];if(!chapters.has(idea))remember(idea,value.sequences[at]);
  }
  if(Array.isArray(frame.rooms)&&frame.rooms.some(r=>r&&r.id==="assay"&&(r.status??"open")==="open"))completed.add("assay-room");
  const result=(catalog||[]).filter(entry=>completed.has(entry.id)&&collectionUrl(entry))
    .sort((a,b)=>(sequence.get(b.id)||0)-(sequence.get(a.id)||0))
    .map(entry=>chapters.has(entry.id)?{...entry,...chapters.get(entry.id)}:entry);
  bounded(result,LIMITS.result,"Gallery answer");return clone(result);
}
const api=Object.freeze({validateRoom,validateSummary,ordinalForSequence,taskTitleAt,workshopTasks,latelyEvents,recentGrowth,completedCatalog,LIMITS});
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.EmberhallHistoryCompanions=api;
})(globalThis);
