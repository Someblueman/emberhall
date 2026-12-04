/* Sealed room/summary transport. Dormant until explicitly called by a renderer. */
(function(root){
"use strict";
const LIMITS=Object.freeze({listing:2048,rangeListing:128000,compressed:2000000,decoded:20000000,visit:6000000});
const RANGE_FRAMES=4096,LOOKBACK=601;
const keys=["house_id","journal_head","source_head"];
const decoder=new TextDecoder("utf-8",{fatal:true});
const fail=message=>{throw new Error(message);};
const same=(a,b)=>keys.every(key=>a?.[key]===b?.[key]);
function identity(value){
  if(!value||keys.some(key=>typeof value[key]!=="string"||!value[key]||value[key].length>512))fail("Invalid publication identity");
  return Object.freeze(Object.fromEntries(keys.map(key=>[key,value[key]])));
}
function check(signal){if(signal.aborted)throw signal.reason||new Error("Companion load cancelled");}
async function bounded(stream,limit,signal){
  if(!stream?.getReader)fail("Companion response has no bounded stream");
  const reader=stream.getReader(),chunks=[];let size=0;
  const stop=()=>{reader.cancel(signal.reason).catch(()=>{});};
  signal.addEventListener("abort",stop,{once:true});
  try{
    while(true){check(signal);const next=await reader.read();check(signal);if(next.done)break;
      size+=next.value.byteLength;if(size>limit)fail("Companion response exceeds byte ceiling");chunks.push(next.value);}
    const result=new Uint8Array(size);let offset=0;
    for(const chunk of chunks){result.set(chunk,offset);offset+=chunk.byteLength;}return result;
  }catch(error){await reader.cancel(error).catch(()=>{});throw error;}
  finally{signal.removeEventListener("abort",stop);reader.releaseLock();}
}
function listing(value,kind,expected){
  const fields=[...keys,"version","path","sha256","bytes","decoded_bytes"];
  if(!value||Array.isArray(value)||Object.keys(value).length!==fields.length||fields.some(key=>!Object.hasOwn(value,key))||
     value.version!==1||!same(value,expected)||typeof value.sha256!=="string"||!/^[a-f0-9]{64}$/.test(value.sha256)||
     value.path!==`history/${kind}-${value.sha256}.json.gz`||
     !Number.isSafeInteger(value.bytes)||value.bytes<1||value.bytes>LIMITS.compressed||
     !Number.isSafeInteger(value.decoded_bytes)||value.decoded_bytes<1||value.decoded_bytes>LIMITS.decoded)
    fail("Companion listing identity, path or size mismatch");
  return value;
}
function rangeIndex(value,expected,lastSequence){
  const fields=[...keys,"version","last_sequence","ranges"];
  if(!value||Array.isArray(value)||Object.keys(value).length!==fields.length||
     fields.some(key=>!Object.hasOwn(value,key))||!same(value,expected)||value.version!==2||
     !Number.isSafeInteger(value.last_sequence)||value.last_sequence<1||value.last_sequence!==lastSequence||
     !Array.isArray(value.ranges)||value.ranges.length!==Math.ceil(lastSequence/RANGE_FRAMES))
    fail("Invalid history companion range listing");
  for(const [index,row] of value.ranges.entries()){
    if(!Array.isArray(row)||row.length!==3||row[0]!==Math.min((index+1)*RANGE_FRAMES,lastSequence))
      fail("Invalid history companion range coverage");
    for(const seal of row.slice(1)){
      if(!Array.isArray(seal)||seal.length!==3||
         typeof seal[0]!=="string"||!/^[a-f0-9]{64}$/.test(seal[0])||
         !Number.isSafeInteger(seal[1])||seal[1]<1||seal[1]>LIMITS.compressed||
         !Number.isSafeInteger(seal[2])||seal[2]<1||seal[2]>LIMITS.decoded)
        fail("Invalid history companion range seal");
    }
  }
  return value;
}
function checkRange(value,range){
  const context=Math.max(1,range.first-LOOKBACK);
  const start=value.sequences.length-(range.last-context+1);
  if(start<0)fail("History companion range has the wrong sequences");
  for(let i=start;i<value.sequences.length;i++){
    if(value.sequences[i]!==context+i-start)fail("History companion range has the wrong sequences");
  }
}
class CompanionLoader{
  constructor({fetchImpl=root.fetch?.bind(root),cryptoImpl=root.crypto,api=root.EmberhallHistoryCompanions,timeout=15000}={}){
    if(typeof fetchImpl!=="function"||!cryptoImpl?.subtle||typeof api?.validateRoom!=="function"||
       typeof api?.validateSummary!=="function"||!Number.isSafeInteger(timeout)||timeout<1)fail("Missing companion loader capability");
    this.fetch=fetchImpl;this.crypto=cryptoImpl;this.api=api;this.timeout=timeout;
    this.current=null;this.rangeListing=null;this.controller=null;this.generation=0;this.disposed=false;
  }
  cancel(){this.generation++;this.controller?.abort(new Error("Companion load superseded"));this.controller=null;}
  async response(path,limit,signal){
    const response=await this.fetch(path,{cache:"no-cache",redirect:"error",signal});
    if(!response.ok)fail(`Companion request returned ${response.status}`);
    return bounded(response.body,limit,signal);
  }
  async load(expected,{kinds=["rooms","summary"],otherTransferBytes=0,sequence=null,rangePath=null}={}){
    if(this.disposed)fail("Companion loader is disposed");
    const selected=identity(expected),wanted=[...kinds];
    if(!wanted.length||new Set(wanted).size!==wanted.length||wanted.some(kind=>!["rooms","summary"].includes(kind))||
       !Number.isSafeInteger(otherTransferBytes)||otherTransferBytes<0||otherTransferBytes>LIMITS.visit)fail("Invalid companion visit budget or kinds");
    if(rangePath!==null&&(rangePath!=="history-companion-ranges.json"||!Number.isSafeInteger(sequence)||
       !Number.isSafeInteger(expected.last_sequence)||sequence<1||sequence>expected.last_sequence))
      fail("Invalid history companion sequence");
    this.cancel();const generation=this.generation,controller=new AbortController();this.controller=controller;
    const timer=setTimeout(()=>controller.abort(new Error("Companion load timed out")),this.timeout);
    try{
      let directory=null,range=null,row=null;
      if(rangePath!==null){
        directory=this.rangeListing;
        if(!same(directory?.identity,selected)||directory.last!==expected.last_sequence){
          const remaining=LIMITS.visit-otherTransferBytes;
          if(remaining<=0)fail("Complete history visit exceeds transfer budget");
          const response=await this.fetch(rangePath,{cache:"no-cache",redirect:"error",signal:controller.signal});
          directory={identity:selected,last:expected.last_sequence,value:null,bytes:0};
          if(response.status!==404){
            if(!response.ok)fail(`Companion range request returned ${response.status}`);
            const raw=await bounded(response.body,Math.min(LIMITS.rangeListing,remaining),controller.signal);
            directory.value=rangeIndex(JSON.parse(decoder.decode(raw)),selected,expected.last_sequence);
            directory.bytes=raw.byteLength;
          }
        }
        if(directory.value){
          const index=Math.floor((sequence-1)/RANGE_FRAMES);
          row=directory.value.ranges[index];
          range=Object.freeze({first:index*RANGE_FRAMES+1,last:row[0]});
        }
      }
      let previous=null;
      if(same(this.current?.identity,selected)&&this.current.range?.first===range?.first)previous=this.current;
      const values={...previous?.values},costs={...previous?.costs};
      const cost=()=>Object.values(costs).reduce((sum,n)=>sum+n,directory?.bytes||0);
      const budget=()=>{if(otherTransferBytes+cost()>LIMITS.visit)fail("Complete history visit exceeds transfer budget");};
      budget();
      for(const kind of wanted){
        if(Object.hasOwn(values,kind))continue;
        const remaining=LIMITS.visit-otherTransferBytes-cost();
        if(remaining<=0)fail("Complete history visit exceeds transfer budget");
        let seal,listingBytes=0;
        if(row){
          const [sha256,bytes,decoded_bytes]=row[kind==="rooms"?1:2];
          seal={path:`history/${kind}-${sha256}.json.gz`,sha256,bytes,decoded_bytes};
        }else{
          const rawListing=await this.response(`${kind}.json`,Math.min(LIMITS.listing,remaining),controller.signal);
          seal=listing(JSON.parse(decoder.decode(rawListing)),kind,selected);
          listingBytes=rawListing.byteLength;
        }
        costs[kind]=listingBytes+seal.bytes;budget();
        const raw=await this.response(seal.path,seal.bytes,controller.signal);
        if(raw.byteLength!==seal.bytes)fail("Companion compressed length differs");
        const digest=Array.from(new Uint8Array(await this.crypto.subtle.digest("SHA-256",raw)),n=>n.toString(16).padStart(2,"0")).join("");
        check(controller.signal);if(digest!==seal.sha256)fail("Companion hash differs");
        if(raw.length<18||raw[0]!==31||raw[1]!==139||raw[2]!==8||raw[3]!==0||
           new DataView(raw.buffer,raw.byteOffset,raw.byteLength).getUint32(raw.length-4,true)!==seal.decoded_bytes)fail("Invalid companion gzip envelope");
        const inflated=await bounded(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip")),seal.decoded_bytes,controller.signal);
        if(inflated.byteLength!==seal.decoded_bytes)fail("Companion decoded length differs");
        const value=JSON.parse(decoder.decode(inflated));
        (kind==="rooms"?this.api.validateRoom:this.api.validateSummary)(value,selected);
        if(range)checkRange(value,range);
        values[kind]=value;
      }
      if(range&&values.rooms&&values.summary){
        const a=values.rooms.sequences,b=values.summary.sequences;
        if(a.length!==b.length||a.some((seq,i)=>seq!==b[i]))fail("History companion range contexts differ");
      }
      if(directory&&!range&&wanted.some(kind=>!values[kind].sequences.includes(sequence)))
        fail("Event absent from this publication");
      check(controller.signal);if(generation!==this.generation)fail("Companion load superseded");
      const result=Object.freeze({identity:selected,values:Object.freeze(values),costs:Object.freeze(costs),range,transferBytes:cost()});
      if(directory?.value)this.rangeListing=directory;
      this.current=result;return result;
    }finally{clearTimeout(timer);if(this.controller===controller)this.controller=null;}
  }
  dispose(){this.cancel();this.current=null;this.rangeListing=null;this.disposed=true;}
}
const api=Object.freeze({CompanionLoader,LIMITS});
if(typeof module!=="undefined"&&module.exports)module.exports=api;
else root.EmberhallHistoryCompanionLoader=api;
})(globalThis);
