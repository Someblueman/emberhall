/* Experimental bounded history reader. Not loaded by the house page yet. */
(function(root){
"use strict";
const HISTORY_CONTRACT_VERSION=3;
const LIMITS=Object.freeze({listing:500000,compressed:3500000,decoded:32000000,visit:6000000,slots:2000000,nodes:100000,frames:256});
const encoder=new TextEncoder(), decoder=new TextDecoder("utf-8",{fatal:true});
const bytes=value=>encoder.encode(JSON.stringify(value)).length;
const object=value=>value!==null&&typeof value==="object"&&!Array.isArray(value);
const integer=Number.isSafeInteger;
const fail=message=>{throw new Error(message);};
const aborted=()=>new DOMException("History visit superseded","AbortError");
function checkSignal(signal){if(signal.aborted)throw signal.reason||aborted();}
function identityEqual(a,b){
  return object(a)&&object(b)&&Object.keys(a).length===6&&Object.keys(b).length===6&&
    ["house_id","journal_head","source_head"].every(key=>typeof a[key]==="string"&&a[key]===b[key])&&
    ["total_frames","first_sequence","last_sequence"].every(key=>integer(a[key])&&a[key]===b[key]);
}
function validateFile(entry){
  if(!object(entry)||!["bytes","decoded_bytes","slots"].every(key=>integer(entry[key])&&entry[key]>0)||
     entry.bytes>LIMITS.compressed||entry.decoded_bytes>LIMITS.decoded||entry.slots>LIMITS.slots||
     typeof entry.sha256!=="string"||!/^[0-9a-f]{64}$/.test(entry.sha256)||
     entry.path!==`history-portions/${entry.sha256}.json.gz`)fail("Invalid history companion bounds or path");
}
function validateListing(listing,identity,listingBytes=bytes(listing)){
  if(!object(listing)||![1,2,HISTORY_CONTRACT_VERSION].includes(listing.version)||!identityEqual(listing.identity,identity)||
     !integer(listingBytes)||listingBytes<1||listingBytes>LIMITS.listing||bytes(listing)>LIMITS.listing||
     !Array.isArray(listing.portions)||!listing.portions.length)fail("Wrong or oversized history listing");
  if(Object.hasOwn(listing,"run_generation")&&(listing.version!==HISTORY_CONTRACT_VERSION||
     typeof listing.run_generation!=="string"||!/^[0-9a-f]{64}$/.test(listing.run_generation)))fail("Invalid history run generation");
  validateFile(listing.metadata);
  let next=1,maxBytes=0,maxDecoded=0,maxSlots=0;
  for(const entry of listing.portions){
    validateFile(entry);
    if(!integer(entry.first)||!integer(entry.last)||entry.first!==next||entry.last<next||entry.last-next>=LIMITS.frames)
      fail("History interval gap or overlap");
    next=entry.last+1;maxBytes=Math.max(maxBytes,entry.bytes);
    maxDecoded=Math.max(maxDecoded,entry.decoded_bytes);maxSlots=Math.max(maxSlots,entry.slots);
  }
  if(identity.first_sequence!==1||identity.last_sequence!==next-1||identity.total_frames!==next-1||
     listingBytes+listing.metadata.bytes+maxBytes>LIMITS.visit||
     listing.metadata.decoded_bytes+maxDecoded>LIMITS.decoded||listing.metadata.slots+maxSlots>LIMITS.slots)
    fail("Incomplete or oversized history visit");
  return listing;
}
async function readBounded(stream,limit,signal){
  if(!stream||typeof stream.getReader!=="function")fail("History response has no bounded stream");
  const reader=stream.getReader(),chunks=[];let size=0;
  const stop=()=>{reader.cancel(signal.reason).catch(()=>{});};
  signal.addEventListener("abort",stop,{once:true});
  try{
    while(true){
      checkSignal(signal);const result=await reader.read();checkSignal(signal);
      if(result.done)break;
      size+=result.value.byteLength;
      if(size>limit)fail("History response exceeds byte budget");
      chunks.push(result.value);
    }
    const out=new Uint8Array(size);let offset=0;
    for(const chunk of chunks){out.set(chunk,offset);offset+=chunk.byteLength;}
    return out;
  }catch(error){await reader.cancel(error).catch(()=>{});throw error;}
  finally{signal.removeEventListener("abort",stop);reader.releaseLock();}
}
function decodeWire(wire,expectedSlots){
  if(!object(wire)||wire.version!==4||!Array.isArray(wire.parts)||wire.parts.length||
     !Array.isArray(wire.nodes)||wire.nodes.length>LIMITS.nodes)fail("Invalid history node table");
  const lengths=[];let slots=0;
  const ref=(value,upper)=>{
    if(!object(value)||Object.keys(value).length!==1||!integer(value.ref)||value.ref<0||value.ref>=upper)
      fail("Invalid history reference");
    return value.ref;
  };
  // Validate allocation before expanding even the first concatenation.
  for(const [index,node] of wire.nodes.entries()){
    let size,list=Array.isArray(node);
    if(list&&node.length===1&&Array.isArray(node[0])){
      if(!node[0].length)fail("Empty history concatenation");
      size=0;
      for(const child of node[0]){
        if(!integer(child)||child<0||child>=index||lengths[child]===null)fail("Invalid history concatenation");
        size+=lengths[child];if(size>LIMITS.slots)fail("History allocation exceeds budget");
      }
    }else if(list||object(node)){
      const values=list?node:Object.values(node);size=list?node.length:Object.keys(node).length;
      for(const value of values){if(object(value))ref(value,index);else if(Array.isArray(value))fail("Inline history container");}
    }else fail("Invalid history node");
    slots+=size;if(slots>LIMITS.slots)fail("History allocation exceeds budget");
    lengths.push(list?size:null);
  }
  if(slots!==expectedSlots)fail("History allocation differs from listing");
  const nodes=[],value=item=>object(item)?nodes[ref(item,nodes.length)]:item;
  for(const node of wire.nodes){
    if(Array.isArray(node)&&node.length===1&&Array.isArray(node[0])){
      const joined=[];for(const child of node[0])for(const item of nodes[child])joined.push(item);nodes.push(joined);
    }else if(Array.isArray(node))nodes.push(node.map(value));
    else nodes.push(Object.fromEntries(Object.entries(node).map(([key,item])=>[key,value(item)])));
  }
  const result=nodes[ref(wire.root,nodes.length)];
  if(!object(result)||result.version!==1)fail("Invalid history root");
  return result;
}
class HistoryReader{
  constructor({fetchImpl=root.fetch?.bind(root),cryptoImpl=root.crypto,timeout=15000}={}){
    if(typeof fetchImpl!=="function"||!cryptoImpl?.subtle||!integer(timeout)||timeout<1)fail("Missing history reader capability");
    this.fetchImpl=fetchImpl;this.crypto=cryptoImpl;this.timeout=timeout;
    this.listing=null;this.identity=null;this.current=null;this.cache=null;this.metadata=null;
    this.generation=0;this.controller=null;this.listingBytes=0;
  }
  cancel(){this.generation++;this.controller?.abort(aborted());this.controller=null;}
  install(listing,identity,listingBytes=bytes(listing)){
    validateListing(listing,identity,listingBytes);
    if(this.identity&&identity.total_frames<this.identity.total_frames)fail("An older history publication arrived");
    // Copy validated inputs so a later caller edit cannot change an in-flight visit.
    const saved=JSON.parse(JSON.stringify(listing));this.cancel();
    this.listing=saved;this.identity={...identity};this.listingBytes=listingBytes;
    this.cache=null;this.metadata=null;
    // current retains its old identity until a complete replacement succeeds.
  }
  async fetchListing(identity){
    this.cancel();const controller=new AbortController(),generation=this.generation;
    this.controller=controller;const timer=setTimeout(()=>controller.abort(new Error("History listing timed out")),this.timeout);
    try{
      const response=await this.fetchImpl("history-portions.json",{cache:"no-cache",redirect:"error",signal:controller.signal});
      if(!response.ok)fail(`History listing returned ${response.status}`);
      const raw=await readBounded(response.body,LIMITS.listing,controller.signal);
      const listing=JSON.parse(decoder.decode(raw));
      if(generation!==this.generation)throw aborted();
      this.install(listing,identity,raw.byteLength);return this.identity;
    }finally{clearTimeout(timer);if(this.controller===controller)this.controller=null;}
  }
  async readFile(entry,signal){
    validateFile(entry);
    const response=await this.fetchImpl(entry.path,{redirect:"error",signal});
    if(!response.ok)fail(`History companion returned ${response.status}`);
    const raw=await readBounded(response.body,entry.bytes,signal);
    if(raw.byteLength!==entry.bytes)fail("History companion length differs from listing");
    const digest=Array.from(new Uint8Array(await this.crypto.subtle.digest("SHA-256",raw)),n=>n.toString(16).padStart(2,"0")).join("");
    checkSignal(signal);if(digest!==entry.sha256)fail("History companion hash differs from listing");
    // The exporter emits ordinary single-member gzip with no optional header.
    // ISIZE also rejects appended nonempty members before JSON interpretation.
    if(raw.length<18||raw[0]!==31||raw[1]!==139||raw[2]!==8||raw[3]!==0||
       new DataView(raw.buffer,raw.byteOffset,raw.byteLength).getUint32(raw.length-4,true)!==entry.decoded_bytes)
      fail("Invalid history gzip envelope");
    const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"));
    const decoded=await readBounded(stream,entry.decoded_bytes,signal);
    if(decoded.byteLength!==entry.decoded_bytes)fail("Decoded history length differs from listing");
    checkSignal(signal);return decodeWire(JSON.parse(decoder.decode(decoded)),entry.slots);
  }
  async visit(sequence){
    if(!this.listing||!integer(sequence)||sequence<1||sequence>this.identity.total_frames)
      fail("Moment is outside this publication");
    this.cancel();const generation=this.generation,controller=new AbortController();this.controller=controller;
    const listing=this.listing,identity={...this.identity},listingBytes=this.listingBytes;
    let first=0,last=listing.portions.length;
    while(first<last){const middle=(first+last)>>1;if(listing.portions[middle].last<sequence)first=middle+1;else last=middle;}
    const entry=listing.portions[first],hit=this.cache?.path===entry.path?this.cache:null;
    // Retain only the selected last-good frame, not its entire old portion.
    if(!hit)this.cache=null;
    const timer=setTimeout(()=>controller.abort(new Error("History visit timed out")),this.timeout);
    try{
      const metadata=this.metadata||await this.readFile(listing.metadata,controller.signal);
      if(["house_id","journal_head","source_head"].some(key=>metadata[key]!==identity[key])||"frames" in metadata)
        fail("Mixed history publication");
      const portion=hit?.value||await this.readFile(entry,controller.signal);
      if(Object.keys(portion).length!==2||!Array.isArray(portion.frames)||
         portion.frames.length!==entry.last-entry.first+1||
         portion.frames.some((frame,i)=>!object(frame)||frame.seq!==entry.first+i))fail("Wrong historical moments");
      checkSignal(controller.signal);if(generation!==this.generation)throw aborted();
      const selected=portion.frames[sequence-entry.first];
      const next={identity,projection:{...metadata,frames:[selected]},runGeneration:listing.run_generation,
        transferBytes:listingBytes+listing.metadata.bytes+entry.bytes};
      this.metadata=metadata;this.cache={path:entry.path,value:portion};this.current=next;
      return next;
    }finally{clearTimeout(timer);if(this.controller===controller)this.controller=null;}
  }
  stats(){return {cachedPortions:this.cache?1:0,cachedMetadata:this.metadata?1:0,
                 selectedSequence:this.current?.projection.frames[0].seq??null,generation:this.generation};}
  dispose(){this.cancel();this.cache=null;this.metadata=null;this.listing=null;this.identity=null;this.current=null;}
}
const RUN_PAGE=32,RUN_DIRECTORY_BYTES=128000,RUN_PAGE_BYTES=500000,RUN_PAGE_DECODED=4000000;
class RunHistory{
  constructor({fetchImpl=root.fetch?.bind(root),cryptoImpl=root.crypto}={}){
    if(typeof fetchImpl!=="function"||!cryptoImpl?.subtle)fail("Missing run history reader capability");
    this.fetchImpl=fetchImpl;this.crypto=cryptoImpl;
  }
  async load(identity,sequence,page,{prefix="history-runs/",generation=null,overhead=0,signal=AbortSignal.timeout(15000)}={}){
    const {house_id,journal_head,source_head}=identity;
    if(prefix!=="history-runs/"||!/^[0-9a-f]{40}$/.test(journal_head)||!/^[0-9a-f]{40}$/.test(source_head)||
       !integer(sequence)||sequence<1||!integer(page)||page<0||!integer(overhead)||overhead<0||
       (generation!==null&&(typeof generation!=="string"||!/^[0-9a-f]{64}$/.test(generation))))
      fail("Invalid run history request");
    if(overhead>=LIMITS.visit)fail("Run history exceeds the complete visit budget");
    const suffix=generation===null?"":`-${generation}`;
    const path=`${prefix}${journal_head}-${source_head}${suffix}.json`;
    const request=async(name,limit)=>{
      const response=await this.fetchImpl(name,{signal,redirect:"error",cache:name===path?"no-cache":"default"});
      if(!response.ok)fail(`Run history returned ${response.status}`);
      return readBounded(response.body,limit,signal);
    };
    // Older publications have only the heads-only alias. A bound moment
    // requests its immutable directory and validates the generation before reading pages.
    const rawDirectory=await request(path,Math.min(RUN_DIRECTORY_BYTES,LIMITS.visit-overhead));
    const directory=JSON.parse(decoder.decode(rawDirectory));
    if(![1,2].includes(directory?.version)||directory.house_id!==house_id||directory.journal_head!==journal_head||
       directory.source_head!==source_head||!Array.isArray(directory.pages))
      fail("Run history belongs to another publication");
    if((directory.generation??null)!==generation)
      fail("Run history belongs to another revision. Check for a newer publication and reopen the event.");
    for(const [index,entry] of directory.pages.entries()){
      if(!Array.isArray(entry)||entry.length!==5||entry[0]!==index*RUN_PAGE||
         typeof entry[1]!=="string"||!/^[0-9a-f]{64}$/.test(entry[1])||
         !integer(entry[2])||entry[2]<1||entry[2]>RUN_PAGE_BYTES||
         !integer(entry[3])||entry[3]<1||entry[3]>RUN_PAGE_DECODED||
         !integer(entry[4])||entry[4]<1||entry[4]>LIMITS.slots)
        fail("Invalid run history page seal");
    }
    const entry=directory.pages[page];
    if(!entry)fail("Run history page is unavailable");
    const [first,digest,compressed,decoded,slots]=entry;
    const transferBytes=rawDirectory.length+compressed;
    if(overhead+transferBytes>LIMITS.visit)fail("Run history exceeds the complete visit budget");
    const body=await request(`${prefix}${digest}.json.gz`,compressed);
    const hash=Array.from(new Uint8Array(await this.crypto.subtle.digest("SHA-256",body)),n=>n.toString(16).padStart(2,"0")).join("");
    if(body.length!==compressed||hash!==digest)fail("Run history page differs from its seal");
    if(body.length<18||body[0]!==31||body[1]!==139||body[2]!==8||body[3]!==0||
       new DataView(body.buffer,body.byteOffset,body.byteLength).getUint32(body.length-4,true)!==decoded)
      fail("Invalid run history gzip envelope");
    const stream=new Blob([body]).stream().pipeThrough(new DecompressionStream("gzip"));
    const raw=await readBounded(stream,decoded,signal);
    if(raw.length!==decoded)fail("Run history page decoded size differs");
    const value=decodeWire(JSON.parse(decoder.decode(raw)),slots);
    if(value.first!==first||!Array.isArray(value.records)||value.records.length>RUN_PAGE)
      fail("Run history page has the wrong range");
    const at=(timeline,check)=>{
      if(!Array.isArray(timeline))fail("Invalid run history timeline");
      let prior=0,selected=null;
      for(const row of timeline){
        if(!Array.isArray(row)||row.length!==2||!integer(row[0])||row[0]<=prior||
           (row[1]!==null&&!check(row[1])))fail("Invalid run history revision");
        prior=row[0];
        if(prior<=sequence)selected=row[1];
      }
      return selected;
    };
    const runs=value.records.map(timeline=>at(timeline,run=>object(run)&&typeof run.id==="string")).filter(Boolean);
    const targets={};
    if(value.targets!==undefined){
      if(directory.version!==2||!object(value.targets))fail("Invalid reviewed-run targets");
      for(const [key,timeline] of Object.entries(value.targets)){
        const target=at(timeline,item=>object(item)&&(!Object.hasOwn(item,"finished_tasks")||Array.isArray(item.finished_tasks)));
        if(target!==null)Object.defineProperty(targets,key,{value:target,enumerable:true});
      }
    }
    checkSignal(signal);
    return {runs,targets,page,first,transferBytes};
  }
}
const api=Object.freeze({HistoryReader,RunHistory,RUN_PAGE,validateListing,decodeWire,LIMITS,runReceiptVersion:2,historyContractVersion:HISTORY_CONTRACT_VERSION});
if(typeof module!=="undefined"&&module.exports)module.exports=api;
else root.EmberhallHistoryReader=api;
})(globalThis);
