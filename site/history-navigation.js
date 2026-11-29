/* Exact sequence controls for EmberhallHistoryReader; inactive until wired by the renderer. */
(function(root){
"use strict";
const keys=["house_id","journal_head","source_head","total_frames","first_sequence","last_sequence"];
const same=(a,b)=>keys.every(key=>a?.[key]===b?.[key]);
function identity(value){
  if(!value||Object.keys(value).length!==6||
     keys.slice(0,3).some(key=>typeof value[key]!=="string"||!value[key]||value[key].length>512)||
     keys.slice(3).some(key=>!Number.isSafeInteger(value[key]))||value.first_sequence!==1||
     value.total_frames<1||value.last_sequence!==value.total_frames)throw new Error("Invalid history identity");
  return Object.freeze(Object.fromEntries(keys.map(key=>[key,value[key]])));
}
function label(value){
  if(value===null||value===undefined)return null;
  if(typeof value!=="string"||value.length>256)throw new Error("Invalid room or focus identifier");
  return value;
}
function presentView(value){
  const id=identity(value?.identity),projection=value.projection;
  if(!projection||!Array.isArray(projection.frames)||projection.frames.length!==1||
     projection.frames[0].seq!==id.last_sequence)throw new Error("Present snapshot has the wrong moment");
  for(const key of keys.slice(0,3))if(projection[key]!==id[key])throw new Error("Present snapshot identity differs");
  return Object.freeze({identity:id,projection,room:label(value.room),focus:label(value.focus)});
}
class HistoryNavigation{
  constructor({reader,present,onSelect=()=>{},onPending=()=>{},onError=()=>{}}){
    if(typeof reader?.visit!=="function"||typeof reader.cancel!=="function"||
       [onSelect,onPending,onError].some(callback=>typeof callback!=="function"))throw new Error("Missing navigation capability");
    this.reader=reader;this.present=presentView(present);this.generation=0;this.pending=null;
    this.selection=Object.freeze({...this.present,sequence:this.present.identity.last_sequence,current:true,generation:0});
    this.trails=[];this.disposed=false;this.onSelect=onSelect;this.onPending=onPending;this.onError=onError;
  }
  snapshot(){
    const anchor=this.pending??this.selection.sequence,last=this.present.identity.last_sequence;
    return Object.freeze({selection:this.selection,pendingSequence:this.pending,
      canPrevious:anchor>1,canNext:anchor<last,canReturn:this.trails.length>0,returnDepth:this.trails.length});
  }
  cancel(){this.generation++;this.reader.cancel();this.pending=null;this.onPending(null);}
  setPresent(value){
    const next=presentView(value);
    if(next.identity.total_frames<this.present.identity.total_frames)throw new Error("Older present snapshot");
    this.cancel();this.present=next;
    // The visible selection keeps its own identity until another visit succeeds.
  }
  async jump(sequence,{room=this.selection.room,focus=this.selection.focus}={}){
    if(this.disposed)throw new Error("History navigation is disposed");
    const expected=this.present.identity;
    if(!Number.isSafeInteger(sequence)||sequence<1||sequence>expected.last_sequence)throw new Error("Moment is outside this publication");
    room=label(room);focus=label(focus);
    const generation=++this.generation;
    this.pending=sequence;
    try{
      this.onPending(sequence);
      let result;
      if(sequence===expected.last_sequence){this.reader.cancel();result=this.present;}
      else result=await this.reader.visit(sequence);
      if(generation!==this.generation||this.disposed)return null;
      if(!same(result?.identity,expected)||!Array.isArray(result?.projection?.frames)||
         result.projection.frames.length!==1||result.projection.frames[0].seq!==sequence)
        throw new Error("Reader returned another publication or moment");
      for(const key of keys.slice(0,3))if(result.projection[key]!==expected[key])throw new Error("Projection identity differs");
      const next=Object.freeze({identity:expected,projection:result.projection,sequence,
        current:sequence===expected.last_sequence,room,focus,generation});
      this.onSelect(next,this.selection);
      if(generation!==this.generation||this.disposed)return null;
      this.selection=next;
      if(next.current)this.trails=this.trails.filter(trail=>same(trail.identity,expected));
      return next;
    }catch(error){
      if(generation!==this.generation||this.disposed)return null;
      this.onError(error);throw error;
    }finally{
      if(generation===this.generation){this.pending=null;this.onPending(null);}
    }
  }
  previous(){return this.jump(Math.max(1,(this.pending??this.selection.sequence)-1));}
  next(){return this.jump(Math.min(this.present.identity.last_sequence,(this.pending??this.selection.sequence)+1));}
  latest(){return this.jump(this.present.identity.last_sequence);}
  async openRoom(sequence,room,focus=null){
    const origin=Object.freeze({identity:this.selection.identity,sequence:this.selection.sequence,
      room:this.selection.room,focus:this.selection.focus});
    const next=await this.jump(sequence,{room,focus});
    if(next&&this.selection===next){this.trails.push(origin);if(this.trails.length>4)this.trails.shift();}
    return next;
  }
  async returnRoom(){
    const origin=this.trails.at(-1);
    if(!origin)throw new Error("No room return is saved");
    if(!same(origin.identity,this.present.identity))throw new Error("Room return belongs to another publication; return to Latest first");
    const next=await this.jump(origin.sequence,{room:origin.room,focus:origin.focus});
    if(next&&this.selection===next&&this.trails.at(-1)===origin)this.trails.pop();
    return next;
  }
  dispose(){this.cancel();this.disposed=true;this.trails=[];}
}
const api=Object.freeze({HistoryNavigation});
if(typeof module!=="undefined"&&module.exports)module.exports=api;
else root.EmberhallHistoryNavigation=api;
})(globalThis);
