/* One sealed public lesson trail; inactive until explicitly constructed. */
(function(root){
"use strict";
const LIMITS=Object.freeze({listing:500000,compressed:256000,decoded:1000000,visit:6000000,lessons:8000,rows:100000,slots:1000000});
const keys=['house_id','journal_head','source_head'],fields=['id','key','claim','author','status','reviews'];
const fail=message=>{throw Error(message);},integer=(v,low=1,high=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(v)&&v>=low&&v<=high;
const decoder=new TextDecoder('utf-8',{fatal:true}),encoder=new TextEncoder();
const same=(a,b)=>keys.every(k=>a?.[k]===b?.[k]);
function text(value,limit){
 if(typeof value!=='string'||value.length>limit)return false;
 const raw=encoder.encode(value);return raw.length<=limit&&decoder.decode(raw)===value;
}
function exact(v,names){return v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===names.length&&names.every(k=>Object.hasOwn(v,k));}
function identity(value){if(!value||keys.some(k=>!text(value[k],512)||!value[k]))fail('Invalid Archive publication');return Object.freeze(Object.fromEntries(keys.map(k=>[k,value[k]])));}
function bounds(value,bytes){
 let slots=0;const pending=[[value,0]];
 while(pending.length){const [next,depth]=pending.pop();if(depth>20)fail('Archive nesting ceiling');
  if(next&&typeof next==='object'){
   const size=Array.isArray(next)?next.length:Object.keys(next).length;
   slots+=size;if(slots>LIMITS.slots)fail('Archive allocation ceiling');
   for(const child of Array.isArray(next)?next:Object.values(next))pending.push([child,depth+1]);
  }else if(typeof next==='string'&&(next.length>16384||encoder.encode(next).length>16384))fail('Archive text ceiling');
 }
 if(encoder.encode(JSON.stringify(value)).length>bytes)fail('Archive byte ceiling');
}
function lesson(value,id){
 if(!exact(value,fields)||!integer(value.id)||(id!==undefined&&value.id!==id)||!integer(value.reviews,0,1000000)||
   fields.slice(1,-1).some(k=>!text(value[k],16384)))fail('Invalid public lesson');
 return value;
}
const mark=value=>JSON.stringify(fields.slice(1).map(k=>value[k]));
function validateListing(value,expected){
 if(!exact(value,[...keys,'version','last_sequence','total_frames','lessons'])||!same(value,expected)||value.version!==1||
  !integer(value.last_sequence)||!integer(value.total_frames)||value.total_frames>value.last_sequence||!Array.isArray(value.lessons)||value.lessons.length>LIMITS.lessons)fail('Invalid Archive listing or publication');
 if((expected.last_sequence!==undefined||expected.total_frames!==undefined)&&
  (!integer(expected.last_sequence)||!integer(expected.total_frames)||value.last_sequence!==expected.last_sequence||value.total_frames!==expected.total_frames))fail('Archive frame count differs from selected publication');
 bounds(value,LIMITS.listing);let previous=0;
 for(const row of value.lessons){if(!Array.isArray(row)||row.length!==4||!integer(row[0])||row[0]<=previous||
   typeof row[1]!=='string'||!/^[a-f0-9]{64}$/.test(row[1])||!integer(row[2],1,LIMITS.compressed)||!integer(row[3],1,LIMITS.decoded))fail('Invalid Archive seal');previous=row[0];}
 return value;
}
function validateTrail(value,expected,id,last){
 if(!exact(value,[...keys,'version','lesson_id','last_sequence','rows'])||!same(value,expected)||value.version!==1||
   !integer(value.lesson_id)||value.lesson_id!==id||value.last_sequence!==last||!Array.isArray(value.rows)||value.rows.length>LIMITS.rows)fail('Invalid lesson trail envelope');
 bounds(value,LIMITS.decoded);let previous=0,signature=null;
 for(const row of value.rows){if(!Array.isArray(row)||row.length!==2||!integer(row[0],1,last)||row[0]<=previous)fail('Invalid lesson revision order');
   const current=mark(lesson(row[1],id));if(signature===current)fail('Repeated unchanged lesson revision');previous=row[0];signature=current;}
 return value;
}
function lower(rows,value){let a=0,b=rows.length;while(a<b){const m=(a+b)>>>1;if(rows[m][0]<value)a=m+1;else b=m;}return a;}
function query(value,moment){
 if(!integer(moment?.seq,1,value.last_sequence))fail('Selected moment exceeds Archive publication');
 const end=lower(value.rows,moment.seq),answer=value.rows.slice(0,end).map(([sequence,item])=>({sequence,lesson:{...item}}));
 const archive=moment.archive;
 if(Array.isArray(archive)&&archive.length>LIMITS.lessons)fail('Archive selected-context ceiling');
 const selected=Array.isArray(archive)?archive.find(item=>item?.id===value.lesson_id):null;
 if(selected){lesson(selected,value.lesson_id);if(!answer.length||mark(answer.at(-1).lesson)!==mark(selected))answer.push({sequence:moment.seq,lesson:{...selected}});}
 bounds(answer,LIMITS.decoded);return answer;
}
function check(signal){if(signal.aborted)throw signal.reason||Error('Archive load cancelled');}
async function read(stream,limit,signal){
 if(!stream?.getReader)fail('Archive response has no bounded stream');
 const reader=stream.getReader(),chunks=[];let size=0;
 const stop=()=>reader.cancel(signal.reason).catch(()=>{});signal.addEventListener('abort',stop,{once:true});
 try{while(true){check(signal);const {done,value}=await reader.read();check(signal);if(done)break;size+=value.byteLength;if(size>limit)fail('Archive response exceeds byte ceiling');chunks.push(value);}
  const output=new Uint8Array(size);let offset=0;for(const chunk of chunks){output.set(chunk,offset);offset+=chunk.byteLength;}return output;
 }catch(error){await reader.cancel(error).catch(()=>{});throw error;}
 finally{signal.removeEventListener('abort',stop);reader.releaseLock();}
}
class ArchiveLoader{
 constructor({fetchImpl=root.fetch?.bind(root),cryptoImpl=root.crypto,timeout=15000}={}){
  if(typeof fetchImpl!=='function'||!cryptoImpl?.subtle||!integer(timeout,1,60000))fail('Missing Archive loader capability');
  this.fetch=fetchImpl;this.crypto=cryptoImpl;this.timeout=timeout;this.current=null;this.listing=null;this.generation=0;this.controller=null;this.disposed=false;
 }
 cancel(){this.generation++;this.controller?.abort(Error('Archive load superseded'));this.controller=null;}
 async response(path,limit,signal){const response=await this.fetch(path,{redirect:'error',cache:'no-cache',signal});if(!response.ok)fail(`Archive request returned ${response.status}`);return read(response.body,limit,signal);}
 async load(expected,id,{otherTransferBytes=0}={}){
  if(this.disposed||!integer(id)||!integer(otherTransferBytes,0,LIMITS.visit))fail('Invalid Archive request or budget');
  const selected=identity(expected),requested={...selected};
  if(expected.last_sequence!==undefined||expected.total_frames!==undefined){requested.last_sequence=expected.last_sequence;requested.total_frames=expected.total_frames;}
  this.cancel();const controller=new AbortController(),generation=this.generation;this.controller=controller;
  const timer=setTimeout(()=>controller.abort(Error('Archive load timed out')),this.timeout);
  try{
   let listing=this.listing;
   if(!same(listing?.identity,selected)){
    const raw=await this.response('archive.json',Math.min(LIMITS.listing,LIMITS.visit-otherTransferBytes),controller.signal);
    listing={identity:selected,value:validateListing(JSON.parse(decoder.decode(raw)),selected),bytes:raw.byteLength};
   }
   validateListing(listing.value,requested);
   const pos=lower(listing.value.lessons,id),entry=listing.value.lessons[pos];
   if(!entry||entry[0]!==id)fail('Lesson is absent from this publication');
   const transferBytes=listing.bytes+entry[2];if(otherTransferBytes+transferBytes>LIMITS.visit)fail('Complete history visit exceeds transfer budget');
   if(same(this.current?.identity,selected)&&this.current.trail.lesson_id===id){this.listing=listing;return this.current;}
   const raw=await this.response(`history/archive-${entry[1]}.json.gz`,entry[2],controller.signal);
   if(raw.byteLength!==entry[2])fail('Archive compressed length differs');
   const digest=Array.from(new Uint8Array(await this.crypto.subtle.digest('SHA-256',raw)),n=>n.toString(16).padStart(2,'0')).join('');
   check(controller.signal);if(digest!==entry[1])fail('Archive hash differs');
   if(raw.length<18||raw[0]!==31||raw[1]!==139||raw[2]!==8||raw[3]!==0||new DataView(raw.buffer,raw.byteOffset,raw.byteLength).getUint32(raw.length-4,true)!==entry[3])fail('Invalid Archive gzip envelope');
   const decoded=await read(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip')),entry[3],controller.signal);
   if(decoded.byteLength!==entry[3])fail('Archive decoded length differs');
   const value=validateTrail(JSON.parse(decoder.decode(decoded)),selected,id,listing.value.last_sequence);
   check(controller.signal);if(generation!==this.generation)fail('Archive load superseded');
   const result=Object.freeze({identity:selected,trail:value,transferBytes});this.listing=listing;this.current=result;return result;
  }finally{clearTimeout(timer);if(this.controller===controller)this.controller=null;}
 }
 dispose(){this.cancel();this.current=null;this.listing=null;this.disposed=true;}
}
const api=Object.freeze({ArchiveLoader,validateListing,validateTrail,query,LIMITS});
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.EmberhallHistoryArchive=api;
})(globalThis);
