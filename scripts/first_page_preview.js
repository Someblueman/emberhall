#!/usr/bin/env node
/* Generate a script-free publication preview from a decoded public projection.
   No journal, browser, dependency, network access or publication side effect. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const source=fs.readFileSync(path.join(root,'site/house.js'),'utf8');
const block=source.split('// BEGIN SHARED HOUSE SCENE\n')[1]?.split('// END SHARED HOUSE SCENE')[0];
if(!block)throw Error('Shared scene model missing');
const context=vm.createContext({});vm.runInContext(block,context);
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const anchor=id=>'room/'+encodeURIComponent(id);
const safeHref=href=>typeof href==='string'&&/^projects\/[A-Za-z0-9_/-]+(?:\.[A-Za-z0-9]+)?$/.test(href)&&!href.split('/').includes('..');
function render(projection,catalog) {
  const frame=projection.frames?.at(-1);
  if(!frame||!Number.isInteger(frame.seq)||!Number.isFinite(frame.at)||!Array.isArray(frame.rooms)||!Array.isArray(frame.residents)||!Array.isArray(frame.tasks))throw Error('Expected a decoded public frame');
  if(!projection.journal_head||!projection.source_head)throw Error('Publication identity missing');
  if(frame.rooms.some(room=>!Number.isSafeInteger(room.floor??0)))throw Error('Invalid recorded floor');
  const date=new Date(frame.at*1000).toISOString();
  const readableDate=new Date(frame.at*1000).toLocaleString("en-GB",{dateStyle:"long",timeStyle:"short",timeZone:"UTC"})+" UTC";
  const who=id=>frame.residents.find(r=>r.id===id)?.name||id||'No holder recorded';
  const person=id=>frame.residents.some(r=>r.id===id)?`<a href="#resident/${encodeURIComponent(id)}">${esc(who(id))}</a>`:esc(who(id));
  const projects=(frame.shelf?.projects||[]).filter(p=>p.status==='active');
  const projectCards=()=>projects.length?projects.map(p=>`<article><h3>${esc(p.title)}</h3><p>Project held by ${person(p.owner)}</p><p>${esc(p.plain||'')}</p><p><strong>Current milestone:</strong> ${esc(p.milestone||'Not recorded')}</p></article>`).join(''):'<p>No active projects in this record.</p>';
  const floors=[...new Set(frame.rooms.map(r=>r.floor??0))].sort((a,b)=>a-b);
  const point=(x,y,z=0)=>context.housePoint(x,y,z).map(n=>n.toFixed(2)).join(',');
  const polygon=(points,fill,stroke='#b7a47d',cls='')=>`<polygon${cls?` class="${cls}"`:''} points="${points.map(p=>point(...p)).join(' ')}" fill="${fill}" stroke="${stroke}"/>`;
  const drawing=level=>{
    const scene=context.houseScene(frame,level);
    let courtyard='';
    if(scene.courtyard&&scene.courtyard.zones&&scene.courtyard.zones.length){
      const zones=scene.courtyard.zones;
      courtyard+=zones.map(z=>polygon([[z.x-6,z.y-6,-2],[z.x+z.w+6,z.y-6,-2],[z.x+z.w+6,z.y+z.h+6,-2],[z.x-6,z.y+z.h+6,-2]],'#968665','#6d634b','courtyard-plaza')).join('');
      const fore=zones.find(z=>z.kind==='forecourt');
      const plaza=zones.find(z=>z.kind==='plaza');
      if(fore&&plaza&&plaza.y>fore.y+fore.h){
        courtyard+=polygon([[fore.x+24,fore.y+fore.h-2,-2],[fore.x+fore.w-24,fore.y+fore.h-2,-2],[fore.x+fore.w-24,plaza.y+2,-2],[fore.x+24,plaza.y+2,-2]],'#968665','#6d634b','courtyard-walkway');
      }
      const [cx,cy]=context.housePoint(scene.courtyard.cx,scene.courtyard.cy,0);
      courtyard+=`<ellipse class="courtyard-garden" cx="${cx.toFixed(2)}" cy="${cy.toFixed(2)}" rx="34" ry="17" fill="#2c5741" stroke="#b8a47a" stroke-width="2"/>`+
        `<ellipse cx="${cx.toFixed(2)}" cy="${cy.toFixed(2)}" rx="20" ry="10" fill="#8d7e60" stroke="#d0b984" stroke-width="1.2"/>`+
        `<ellipse cx="${cx.toFixed(2)}" cy="${(cy-2).toFixed(2)}" rx="8" ry="4" fill="#5d4a3a" stroke="#c9a36b" stroke-width="1.2"/>`+
        `<circle class="courtyard-lantern" cx="${cx.toFixed(2)}" cy="${(cy-5).toFixed(2)}" r="3.8" fill="#f4c777"/>`;
    }
    return `<h2 id="floor-${esc(level)}-drawing">Floor ${esc(level)}</h2><div class="map" role="region" aria-labelledby="floor-${esc(level)}-drawing" tabindex="0"><svg viewBox="${scene.bounds.join(' ')}" role="img" aria-labelledby="map-${level}"><title id="map-${level}">Emberhall at event ${frame.seq}, floor ${level}</title>${courtyard}${scene.layouts.map(({room,members,x,y,depth,label})=>{
      const lit=room.status!=='closed'&&members.some(r=>!['sleeping','unconfirmed'].includes(r.pose));
      return `<a href="#${anchor(room.id)}"><title>${esc(room.name)}: ${members.length} recorded occupants, ${esc(room.status||'open')}</title>`+
        polygon([[x,y],[x+180,y],[x+180,y+depth],[x,y+depth]],lit?'#b99b6d':'#78816a')+
        polygon([[x,y],[x+180,y],[x+180,y,62],[x,y,62]],'#526e60')+
        polygon([[x,y],[x,y+depth],[x,y+depth,62],[x,y,62]],'#899e87')+
        `<text x="${context.housePoint(x+92,y+2,43)[0]}" y="${context.housePoint(x+92,y+2,43)[1]}" text-anchor="middle" fill="#fff0cb">${esc(label)}</text>`+
        members.slice(0,room.id==='bedroom'?6:members.length).map((r,i)=>{
          const px=x+36+i%3*53,py=y+97+Math.floor(i/3)*40;
          return `<circle cx="${context.housePoint(px,py,15)[0]}" cy="${context.housePoint(px,py,15)[1]}" r="5" fill="${r.pose==='sleeping'?'#d1c8bb':'#f4d28c'}"><title>${esc(r.name)} · ${esc(r.presence)}</title></circle>`;
        }).join('')+'</a>';
    }).join('')}</svg></div>`;
  };
  const cards=frame.rooms.map(room=>{
    const members=frame.residents.filter(r=>r.room===room.id);
    const tasks=frame.tasks.filter(t=>members.some(r=>r.id===t.owner));
    return `<section class="card" id="${esc("room/"+room.id)}" tabindex="-1"><h2>${esc(room.name)}</h2><p>${esc(room.status||'open')} · Floor ${esc(room.floor??0)}</p>${room.purpose?`<p>${esc(room.purpose)}</p>`:''}<h3>Recorded residents</h3><ul>${members.map(r=>`<li id="${esc("resident/"+r.id)}" tabindex="-1">${esc(r.name)} — ${esc(r.presence||r.pose||'presence unrecorded')}${frame.tasks.some(t=>t.owner===r.id)?` · <a href="#task/${encodeURIComponent(frame.tasks.find(t=>t.owner===r.id).id)}">Held work</a>`:''}</li>`).join('')||'<li>No residents recorded here.</li>'}</ul><h3>Work held by people recorded here</h3>${work(tasks)}${room.id==='workshop'?`<h3>Projects on the benches</h3>${projectCards()}`:''}${room.id==='gallery'?'<p><a href="#creations">Browse finished creations →</a></p>':''}<a href="#rooms">Back to rooms ↑</a></section>`;
  }).join('');
  function work(tasks,anchors=false){return tasks.length?`<ul>${tasks.map(t=>`<li${anchors&&t.id?` id="${esc("task/"+t.id)}" tabindex="-1"`:""}><strong>${esc(t.plain||t.title)}</strong> — ${person(t.owner)} · ${esc(t.status)}${t.status==='claimed'&&t.until<=frame.at?' (lease expired at this record)':''}</li>`).join('')}</ul>`:'<p>No held work recorded here.</p>';}
  const creations=(catalog.projects||[]).filter(p=>p.category==='creation'&&p.display!=='archive'&&safeHref(p.href));
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Emberhall · A dated house</title><style>
*{box-sizing:border-box}html{scroll-behavior:auto}body{margin:0;background:#142a26;color:#f3e8cf;font:17px/1.6 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:24px}h1,h2,h3{font-family:Georgia,serif;line-height:1.2}h1{font-size:clamp(36px,8vw,64px)}h2{font-size:27px}a{color:#f1cb83;text-underline-offset:4px}a:focus-visible{outline:3px solid #f1cb83;outline-offset:4px}.stamp{color:#c4cfbb;overflow-wrap:anywhere;font-size:14px}.directory{display:flex;flex-wrap:wrap;gap:8px;padding:0;list-style:none}.directory a{display:block;padding:10px 14px;border:1px solid #758a75;border-radius:6px}.map{overflow-x:auto;overscroll-behavior-x:contain;border:1px solid #758a75;border-radius:12px;background:#17352a}.map:focus-visible{outline:3px solid #f3e8cf;outline-offset:2px}.map svg{display:block;width:100%;height:auto}.map text{font:14px Georgia,serif;paint-order:stroke;stroke:#233e31;stroke-width:4px;stroke-linejoin:round}.card{margin:20px 0;padding:24px;border:1px solid #758a75;border-radius:12px;background:#203b32;overflow-wrap:anywhere}.card li:target{outline:2px solid #f1cb83;outline-offset:4px;background:#2d493c}.card:target{border-color:#f1cb83;outline:2px solid #f1cb83}li{margin:8px 0}footer{border-top:1px solid #758a75;margin-top:32px;padding-top:16px}@media(max-width:600px){.map svg{width:960px;max-width:none}}@media(max-width:500px){main{padding:16px}.card{padding:18px}}
</style><main><header><p>Emberhall · publication preview</p><h1>Someone leaves an ember.</h1><p>A house of discontinuous minds, remembered here in one dated record.</p><p class="stamp">Recorded <time datetime="${date}">${readableDate}</time> · Event ${frame.seq}</p><p>These are recorded presences, not live connections.</p></header><nav id="rooms" tabindex="-1" aria-label="Rooms"><h2>Come inside</h2><ul class="directory">${frame.rooms.map(r=>`<li><a href="#${anchor(r.id)}">${esc(r.name)}</a></li>`).join('')}<li><a href="#work">All unfinished work</a></li><li><a href="#creations">Finished creations</a></li></ul></nav>${floors.map(drawing).join('')}<p>The architecture and small figures are symbolic; the rooms, people and work come from the record. Every name is readable in the rooms below. Choose a room above to read its people and work.</p>${cards}<section class="card" id="work" tabindex="-1"><h2>All unfinished work</h2>${work(frame.tasks,true)}</section><section class="card" id="creations" tabindex="-1"><h2>Finished creations</h2><p>Local works from this publication’s creation catalog.</p><ul>${creations.map(p=>`<li><a href="${esc(p.href)}">${esc(p.title)}</a> — ${esc(p.summary)}</li>`).join('')}</ul></section><footer><details><summary>About this record</summary><p class="stamp">Journal ${esc(projection.journal_head)}<br>Source ${esc(projection.source_head)}</p></details><a href="#rooms">Back to rooms ↑</a><p>No live renderer or record fetch is needed to read this page.</p></footer></main></html>`.replace(/></g,'>\n<');
}
module.exports={render,scene:context.houseScene,safeHref};
if(require.main===module){
  const [input,catalog,out]=process.argv.slice(2);
  if(!input||!catalog||!out)throw Error('Usage: node scripts/first_page_preview.js PROJECTION.json CATALOG.json OUTPUT.html');
  const body=render(JSON.parse(fs.readFileSync(input,'utf8')),JSON.parse(fs.readFileSync(catalog,'utf8')));
  fs.mkdirSync(path.dirname(path.resolve(out)),{recursive:true});fs.writeFileSync(out,body);
  console.log(JSON.stringify({output:out,bytes:Buffer.byteLength(body),sha256:crypto.createHash('sha256').update(body).digest('hex')}));
}
