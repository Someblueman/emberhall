// The Archive room searches, compares, and follows public lessons behind the house room host.
(() => {
  function render(content, services, {current, frame, frames, state, pageSize}) {
    const {
      html, $, workshopButton, workshopSearchText, workshopFocus, clip,
      lessonEntry, lessonReviewWords, renderArchiveReturn, needsHistoryLoad,
      loadEarlierChanges, archiveLessonChanges, visitLessonMoment,
    } = services;
    renderArchiveReturn(content);
    // A legacy position is safe only while the exact public snapshot stays unchanged.
    const legacyMoment=frame.archive?.some(lesson=>lesson.id===undefined)?JSON.stringify([frame.seq,frame.archive]):null;
    if(state.legacyMoment!==legacyMoment)
      state.compare=state.compare.filter(id=>!id.startsWith("legacy-"));
    state.legacyMoment=legacyMoment;
    const lessons=Array.isArray(frame.archive)?frame.archive.map((lesson,index)=>({...lesson,
      selectionId:lesson.id===undefined?`legacy-${frame.seq}-${index}`:`lesson-${lesson.id}`})).reverse():null;
    state.compare=state.compare.filter(id=>lessons?.some(lesson=>lesson.selectionId===id));
    if(!lessons){html("p","empty-note","This earlier snapshot recorded only how many lessons were kept, not their text.",content);return;}
    if(!lessons.length){html("p","empty-note","No lesson has been written down yet.",content);return;}
    const panel=html("div","workshop-explorer",undefined,content);
    html("p","small",current?"Lessons at the latest published moment.":`Lessons at event ${frame.seq} · later lessons and reviews hidden.`,panel);
    const controls=html("div","workshop-search",undefined,panel);
    const label=html("label","small","Find a lesson",controls);
    const search=html("input","",undefined,label);search.id="archive-search";search.type="search";
    label.setAttribute("for",search.id);
    search.placeholder="Title, claim or author";search.value=state.query;
    search.setAttribute("aria-describedby","archive-results");
    search.addEventListener("input",()=>{state.query=search.value;state.page=0;renderPage();});
    const clear=workshopButton(controls,"Clear search",()=>{
      state.query="";search.value="";state.page=0;renderPage();search.focus({preventScroll:true});
    });clear.id="archive-clear";
    const filters=html("div","workshop-filters",undefined,panel);
    const filterLabel=html("label","small","Lesson state",filters);
    const filter=html("select","",undefined,filterLabel);filter.id="archive-status";
    filterLabel.setAttribute("for",filter.id);
    for(const [value,title] of [["all","All lessons"],["reviewed","Reviewed"],["unchecked","Not yet reviewed"],["contested","Contested"],["superseded","Superseded"]]) {
      const option=html("option","",title,filter);option.value=value;
    }
    filter.value=state.status;
    filter.addEventListener("change",()=>{state.status=filter.value;state.page=0;renderPage();});
    const trail=html("section","study-comparison room-page-results",undefined,panel);
    trail.id="archive-trail";trail.tabIndex=-1;trail.setAttribute("aria-label","Lesson history");
    trail.setAttribute("style","scroll-margin:120px 0");
    function drawTrail() {
      trail.replaceChildren();
      const lesson=lessons.find(item=>item.id===state.trailId);
      trail.hidden=!lesson;
      if(!lesson)return;
      const addClose=()=>{
        const close=workshopButton(trail,"Close lesson history",()=>{
          state.trailId=null;drawTrail();workshopFocus($(`archive-follow-${lesson.id}`)?`archive-follow-${lesson.id}`:"archive-search",true);
        });close.id="archive-trail-close";
      };
      html("h3","",`How ${String(lesson.key||"").replaceAll("-"," ")} changed`,trail);
      html("p","small",`${lesson.author} · ${clip(lesson.claim,160)}`,trail);
      if(needsHistoryLoad(lesson.id)) {
        html("p","small","Earlier lesson changes are not loaded yet.",trail);
        const status=html("p","small","",trail);status.setAttribute("role","status");
        const load=workshopButton(trail,"Load earlier lesson changes",async()=>{
          const active=document.activeElement;
          return loadEarlierChanges(lesson.id,load,status,active);
        });
        load.id="archive-history-load";
        addClose();
        return;
      }
      html("p","small","Only changes visible in public snapshots, through this moment. Missing snapshots can hide earlier changes. Review counts do not identify reviewers or show their evidence; they do not prove the claim.",trail);
      const changes=archiveLessonChanges(lesson.id,frames,frame);
      const newest=changes.map((change,i)=>({...change,first:i===0})).reverse();
      const size=4;
      state.trailPage=Math.max(0,Math.min(state.trailPage,Math.ceil(newest.length/size)-1));
      const start=state.trailPage*size;
      for(const change of newest.slice(start,start+size)) {
        const row=html("div","room-history-entry",undefined,trail);
        html("strong","",`${change.first?"First available view":"Changed public summary"} · event ${change.sequence}`,row);
        html("p","small",`${change.lesson.author} · ${lessonReviewWords(change.lesson)}`,row);
        if(change.lesson.claim!==lesson.claim)html("p","",`Claim then: ${change.lesson.claim}`,row);
        const visit=workshopButton(row,"Visit this moment",()=>visitLessonMoment(lesson,change,visit));
        visit.id=`archive-visit-${lesson.id}-${change.sequence}`;
        visit.setAttribute("style","scroll-margin:120px 0");
        visit.setAttribute("aria-label",`Visit ${String(lesson.key||"").replaceAll("-"," ")} at event ${change.sequence}`);
        visit.disabled=change.sequence===frame.seq;
      }
      const pages=html("div","workshop-pages",undefined,trail);
      pages.setAttribute("data-room-pager","");
      pages.setAttribute("role","group");pages.setAttribute("aria-label","Lesson history pages");
      const turn=delta=>{state.trailPage+=delta;drawTrail();workshopFocus(trail.id,true);};
      const newer=workshopButton(pages,"Newer views",()=>turn(-1));newer.id="archive-trail-newer";newer.disabled=start===0;
      html("span","small",`${start+1}–${Math.min(start+size,newest.length)} of ${newest.length} changed views · newest first`,pages).setAttribute("role","status");
      const older=workshopButton(pages,"Older views",()=>turn(1));older.id="archive-trail-older";older.disabled=start+size>=newest.length;
      for(const button of [newer,older])button.setAttribute("aria-controls",trail.id);
      pages.hidden=newest.length<=size;
      addClose();
    }
    const comparison=html("section","study-comparison",undefined,panel);
    comparison.id="archive-comparison";comparison.tabIndex=-1;
    comparison.setAttribute("aria-label","Lesson comparison");
    const results=html("p","small",undefined,panel);results.id="archive-results";results.setAttribute("role","status");
    const box=html("div","lessons room-page-results",undefined,panel);box.id="archive-lessons";box.tabIndex=-1;
    box.setAttribute("role","region");box.setAttribute("aria-label","Matching lessons");
    const pages=html("div","workshop-pages",undefined,panel);
    pages.setAttribute("data-room-pager","");
    pages.setAttribute("role","group");pages.setAttribute("aria-label","Lesson pages");
    function turnPage(delta) {
      state.page+=delta;renderPage();box.focus({preventScroll:true});box.scrollIntoView?.({block:"nearest"});
    }
    const previous=workshopButton(pages,"Previous",()=>turnPage(-1));previous.id="archive-previous";
    const range=html("span","small",undefined,pages);
    const next=workshopButton(pages,"Next",()=>turnPage(1));next.id="archive-next";
    for(const button of [previous,next])button.setAttribute("aria-controls",box.id);
    function lessonTitle(lesson) {
      return `${String(lesson.key||"").replaceAll("-"," ")} · ${lesson.author}`;
    }
    function drawComparison() {
      comparison.replaceChildren();
      html("h3","","Compare two lessons",comparison);
      const chosen=state.compare.map(id=>lessons.find(lesson=>lesson.selectionId===id));
      const status=html("p","small",`${chosen.length} of 2 chosen. Choose Compare beside a lesson; choices stay while you search or turn pages.`,comparison);
      status.setAttribute("role","status");
      if(lessons.some(lesson=>lesson.id===undefined))
        html("p","small","In this older snapshot, comparison choices apply only to this moment.",comparison);
      if(!chosen.length)return;
      html("p","small","These public summaries omit the supporting evidence. Side by side does not establish agreement or a replacement relationship; a review count is not proof that a claim is true.",comparison);
      const clear=workshopButton(comparison,"Clear comparison",()=>{
        state.compare=[];renderPage();comparison.focus({preventScroll:true});
      });clear.id="archive-compare-clear";
      const table=html("table","study-compare-table",undefined,comparison);
      html("caption","small",`Lessons at event ${frame.seq}; later claims and reviews are hidden.`,table);
      const head=html("tr","",undefined,html("thead","",undefined,table));
      html("td","",undefined,head);
      chosen.forEach(lesson=>{
        const cell=html("th","",undefined,head);cell.setAttribute("scope","col");
        const title=lessonTitle(lesson);
        html("span","",title,cell);
        const remove=workshopButton(cell,"Remove",()=>{
          state.compare=state.compare.filter(id=>id!==lesson.selectionId);
          renderPage();comparison.focus({preventScroll:true});
        });remove.id=`archive-compare-remove-${encodeURIComponent(lesson.selectionId)}`;
        remove.setAttribute("aria-label",`Remove ${title}: ${lesson.claim} from comparison`);
      });
      const body=html("tbody","",undefined,table);
      for(const [label,value] of [["The claim",lesson=>lesson.claim],["Written by",lesson=>lesson.author],["Review state",lessonReviewWords]]) {
        const row=html("tr","",undefined,body),heading=html("th","",label,row);heading.setAttribute("scope","row");
        chosen.forEach(lesson=>{
          const cell=html("td","",value(lesson),row);
          cell.setAttribute("data-idea",lessonTitle(lesson));
        });
      }
    }
    function renderPage() {
      drawComparison();
      const query=workshopSearchText(state.query);
      const matches=lessons.filter(lesson=>{
        const status=lesson.status==="observed"?(lesson.reviews>0?"reviewed":"unchecked"):lesson.status;
        return (state.status==="all"||state.status===status)&&(!query||
          [lesson.key,String(lesson.key||"").replaceAll("-"," "),lesson.claim,lesson.author].some(value=>workshopSearchText(value).includes(query)));
      });
      state.page=Math.max(0,Math.min(state.page,Math.ceil(matches.length/pageSize)-1));
      const start=state.page*pageSize;
      const showing=matches.length?`${start+1}–${Math.min(start+pageSize,matches.length)}`:"0";
      results.textContent=`${matches.length} of ${lessons.length} lessons match search and state at this moment · showing ${showing}`;
      clear.disabled=!state.query;
      box.replaceChildren();
      matches.slice(start,start+pageSize).forEach(lesson=>{
        const entry=lessonEntry(lesson,box),chosen=state.compare.includes(lesson.selectionId);
        const compare=workshopButton(entry,chosen?"Remove from comparison":"Compare",()=>{
          state.compare=chosen?state.compare.filter(id=>id!==lesson.selectionId):[...state.compare,lesson.selectionId];
          renderPage();
          if(state.compare.length===2){comparison.focus({preventScroll:true});comparison.scrollIntoView?.({block:"nearest"});}
          else $(compare.id)?.focus({preventScroll:true});
        });
        compare.id=`archive-compare-${encodeURIComponent(lesson.selectionId)}`;compare.disabled=!chosen&&state.compare.length===2;
        compare.setAttribute("aria-label",`${chosen?"Remove":"Compare"} ${lessonTitle(lesson)}: ${lesson.claim}${chosen?" from comparison":""}`);
        compare.setAttribute("aria-pressed",String(chosen));compare.setAttribute("aria-controls",comparison.id);
        if(Number.isInteger(lesson.id)&&lesson.id>0) {
          const follow=workshopButton(entry,"Follow changes",()=>{
            if(state.trailId!==lesson.id) {
              state.trailId=lesson.id;
              state.trailPage=0;
              drawTrail();
            }
            workshopFocus(trail.id,true);
          });follow.id=`archive-follow-${lesson.id}`;
          follow.setAttribute("aria-controls",trail.id);
          follow.setAttribute("aria-label",`Follow changes to ${lessonTitle(lesson)}: ${lesson.claim}`);
        } else html("p","small","This older summary has no stable lesson identity to follow across moments.",entry);
      });
      if(!matches.length)html("p","empty-note","No lessons match. Clear search or choose All lessons to look again.",box);
      previous.disabled=state.page===0;next.disabled=start+pageSize>=matches.length;
      range.textContent=matches.length?`${start+1}–${Math.min(start+pageSize,matches.length)} of ${matches.length}`:"0 lessons";
      pages.hidden=matches.length<=pageSize;
    }
    drawTrail();
    renderPage();
  }

  globalThis.EmberhallArchiveRoom = {version: 1, render};
})();
