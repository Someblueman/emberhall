/* Sealed room/summary transport. Dormant until explicitly called by a renderer. */
(function(root){
"use strict";
const LIMITS=Object.freeze({listing:2048,compressed:2000000,decoded:20000000,visit:6000000});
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
class CompanionLoader{
  constructor({fetchImpl=root.fetch?.bind(root),cryptoImpl=root.crypto,api=root.EmberhallHistoryCompanions,timeout=15000}={}){
    if(typeof fetchImpl!=="function"||!cryptoImpl?.subtle||typeof api?.validateRoom!=="function"||
       typeof api?.validateSummary!=="function"||!Number.isSafeInteger(timeout)||timeout<1)fail("Missing companion loader capability");
    this.fetch=fetchImpl;this.crypto=cryptoImpl;this.api=api;this.timeout=timeout;
    this.current=null;this.controller=null;this.generation=0;this.disposed=false;
  }
  cancel(){this.generation++;this.controller?.abort(new Error("Companion load superseded"));this.controller=null;}
  async response(path,limit,signal){
    const response=await this.fetch(path,{cache:"no-cache",redirect:"error",signal});
    if(!response.ok)fail(`Companion request returned ${response.status}`);
    return bounded(response.body,limit,signal);
  }
  async load(expected,{kinds=["rooms","summary"],otherTransferBytes=0}={}){
    if(this.disposed)fail("Companion loader is disposed");
    const selected=identity(expected),wanted=[...kinds];
    if(!wanted.length||new Set(wanted).size!==wanted.length||wanted.some(kind=>!["rooms","summary"].includes(kind))||
       !Number.isSafeInteger(otherTransferBytes)||otherTransferBytes<0||otherTransferBytes>LIMITS.visit)fail("Invalid companion visit budget or kinds");
    this.cancel();const generation=this.generation,controller=new AbortController();this.controller=controller;
    const previous=same(this.current?.identity,selected)?this.current:null;
    const values={...previous?.values},costs={...previous?.costs};
    const cost=()=>Object.values(costs).reduce((sum,n)=>sum+n,0);
    const budget=()=>{if(otherTransferBytes+cost()>LIMITS.visit)fail("Complete history visit exceeds transfer budget");};
    const timer=setTimeout(()=>controller.abort(new Error("Companion load timed out")),this.timeout);
    try{
      budget();
      for(const kind of wanted){
        if(Object.hasOwn(values,kind))continue;
        const remaining=LIMITS.visit-otherTransferBytes-cost();
        if(remaining<=0)fail("Complete history visit exceeds transfer budget");
        const rawListing=await this.response(`${kind}.json`,Math.min(LIMITS.listing,remaining),controller.signal);
        const seal=listing(JSON.parse(decoder.decode(rawListing)),kind,selected);
        costs[kind]=rawListing.byteLength+seal.bytes;budget();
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
        values[kind]=value;
      }
      check(controller.signal);if(generation!==this.generation)fail("Companion load superseded");
      const result=Object.freeze({identity:selected,values:Object.freeze(values),costs:Object.freeze(costs),transferBytes:cost()});
      this.current=result;return result;
    }finally{clearTimeout(timer);if(this.controller===controller)this.controller=null;}
  }
  dispose(){this.cancel();this.current=null;this.disposed=true;}
}
const api=Object.freeze({CompanionLoader,LIMITS});
if(typeof module!=="undefined"&&module.exports)module.exports=api;
else root.EmberhallHistoryCompanionLoader=api;
})(globalThis);
