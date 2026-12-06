// The Study room searches, compares and reads shelved ideas behind the house room host.
(() => {
  function render(content, services, {shelf, state, pageSize}) {
    const {
      html, $, workshopButton, workshopSearchText, matchesRecordId, workshopFocus, renderShelfIdea,
      isGreatWorkShelf, residentName, titleFor, workSizeName, ideaScale, safeHttpUrl,
      houseWorkOn, observationTime,
    } = services;
function studyReadiness(idea) {
    // Grounding is the public journal projection, not an inference from a brief's presence.
    if(idea.grounded===true)return "checked";
    if(idea.grounded===false&&idea.brief?.asked?.length)return "second";
    if(!idea.brief||idea.grounded===false||Number.isFinite(idea.brief_due))return "research";
    return "unknown";
}
  function studySearchValues(idea) {
    const brief=idea.brief||{};
    const evidence=Array.isArray(brief.asked)?brief.asked:[];
    const sources=Array.isArray(idea.sources)?idea.sources:[];
    return [idea.title,idea.plain,idea.what,idea.why,idea.first_step,
      brief.field,brief.for,brief.audience,brief.benefit,brief.reach,brief.rather,
      brief.interest,brief.exists,brief.first_version,brief.check,brief.risks,
      workSizeName(idea.scale)||"",residentName(idea.author),
      ...evidence.flatMap(entry=>entry&&typeof entry==="object"?[entry.who,entry.said,entry.where]:[]),
      ...sources.map(safeHttpUrl).filter(Boolean)];
}
  // A native disclosure changes before its asynchronous toggle event fires, so
  // the queued event must not decide whether an open disclosure survives
  // replacement. Read each Study disclosure's current state just before it is
  // replaced. Keep each idea independent: only disclosures present in the
  // tree are touched.
  function rememberStudyDisclosures(root, state) {
    const visit=node=>{
      const cardId=node?.dataset?.studyIdea;
      if(cardId!=null) {
        if(node.open)state.opened.add(cardId);
        else state.opened.delete(cardId);
      }
      const comparisonId=node?.dataset?.studyComparisonIdea;
      if(comparisonId!=null) {
        if(node.open)state.comparisonOpened.add(comparisonId);
        else state.comparisonOpened.delete(comparisonId);
      }
      for(const child of Array.from(node?.children||[]))visit(child);
    };
    for(const child of Array.from(root?.children||[]))visit(child);
  }
  function identifyProposalLinks(proposal, prefix) {
    const occurrences=new Map();
    for(const link of proposal.querySelectorAll?.("a[href]")||[]) {
      const href=link.href;
      const occurrence=(occurrences.get(href)||0)+1;
      occurrences.set(href,occurrence);
      link.id=`${prefix}-link-${occurrence}-${encodeURIComponent(href)}`;
    }
  }
  function renderDesk(content, shelf, state, pageSize) {
    const ideas=(shelf.ideas||[]).filter(idea=>idea.status==="shelved");
    state.compare=state.compare.filter(id=>ideas.some(idea=>idea.id===id));
    state.comparisonOpened=new Set([...state.comparisonOpened].filter(id=>state.compare.includes(id)));
    const desk=html("div","study-desk",undefined,content);
    html("h3","","Read the ideas",desk);
    html("p","small","Ideas are proposals, not chosen work. Open one to read its research and sources, or choose two to compare. Evidence checked is the recorded shelf assessment; it does not mean an idea has been selected or built.",desk);
    if(!ideas.length){html("p","empty-note","No ideas are waiting on the shelf at this moment.",desk);return;}
    const comparison=html("section","study-comparison",undefined,desk);
    comparison.id="study-comparison";comparison.tabIndex=-1;
    comparison.setAttribute("aria-label","Idea comparison");
    const controls=html("div","workshop-filters workshop-search",undefined,desk);
    const label=html("label","small","Research status",controls),filter=html("select","",undefined,label);
    filter.id="study-filter";label.htmlFor=filter.id;
    const statuses=[["all","All ideas"],["checked","Evidence checked"],["second","Needs more readers"],["research","Needs research"],["unknown","Earlier record · check unknown"]];
    statuses.forEach(([value,title])=>{const option=html("option","",title,filter);option.value=value;});
    filter.value=state.filter;
    const scaleLabel=html("label","small","Scale",controls),scale=html("select","",undefined,scaleLabel);
    scale.id="study-scale";scaleLabel.htmlFor=scale.id;
    const houseScaleAvailable=houseWorkOn(shelf);
    if(!houseScaleAvailable&&state.scale==="house")state.scale="all";
    [["all","All scales"],["great","Great work"],["small","Small project"],...(houseScaleAvailable?[["house","House work"]]:[])].forEach(([value,title])=>{
      const option=html("option","",title,scale);option.value=value;
  });
    scale.value=state.scale;
    const worthLabel=html("label","small","What the idea promises",controls);
    const worth=html("select","",undefined,worthLabel);
    worth.id="study-worth";worthLabel.htmlFor=worth.id;
    const worthOptions=new Map([
      ["useful","To be useful"],["beautiful","To be beautiful"],
      ["enabling","To make something possible"],["fun","To be fun"]
    ]);
    for(const [value,title] of [["all","All promises"],...worthOptions,["unrecorded","No promise recorded"]]) {
      html("option","",title,worth).value=value;
    }
    state.worth??="all";
    worth.value=state.worth;
    const searchLabel=html("label","small","Find an idea",controls),search=html("input","",undefined,searchLabel);
    search.id="study-search";searchLabel.htmlFor=search.id;search.type="search";search.placeholder="Idea, evidence, source or resident";search.value=state.query;
    search.setAttribute("aria-describedby","study-results");
    const reset=html("button","quiet-button","Show everything",controls);
    reset.id="study-reset";reset.type="button";
    const results=html("p","small",undefined,desk);results.id="study-results";results.setAttribute("role","status");
    results.tabIndex=-1;
    const list=html("div","study-ideas",undefined,desk);
    function drawComparison() {
      // Capture pending comparison disclosures before replacing them.
      rememberStudyDisclosures(comparison, state);
      state.comparisonOpened=new Set([...state.comparisonOpened].filter(id=>state.compare.includes(id)));
      comparison.replaceChildren();
      html("h4","","Compare two ideas",comparison);
      const chosen=state.compare.map(id=>ideas.find(idea=>idea.id===id));
      const status=html("p","small",`${chosen.length} of 2 chosen. ${chosen.length===2?"Read their promises and evidence below.":"Use Compare beside an idea to add it here."} Choices stay while you search or turn pages.`,comparison);
      status.setAttribute("role","status");
      if(!chosen.length)return;
      const clear=workshopButton(comparison,"Clear comparison",()=>{
        state.compare=[];draw();search.focus({preventScroll:true});
      });clear.id="study-compare-clear";
      const proposals=html("section","study-full-proposals",undefined,comparison);
      html("h4","","Read the full proposals",proposals);
      chosen.forEach(idea=>{
        const proposal=renderShelfIdea(idea,proposals,isGreatWorkShelf(shelf),residentName);
        proposal.id=`study-compare-proposal-${encodeURIComponent(idea.id)}`;
        proposal.children[0].id=`${proposal.id}-summary`;
        identifyProposalLinks(proposal,proposal.id);
        proposal.dataset.studyComparisonIdea=idea.id;
        proposal.open=state.comparisonOpened.has(idea.id);
        proposal.addEventListener("toggle",()=>{
          // A queued toggle from a replaced disclosure must not overwrite the new one.
          if($(proposal.id)!==proposal||!state.compare.includes(idea.id))return;
          if(proposal.open)state.comparisonOpened.add(idea.id);
          else state.comparisonOpened.delete(idea.id);
        });
      });
      const table=html("table","study-compare-table",undefined,comparison);
      html("caption","small","Only ideas and evidence recorded at this moment. These are proposals, not verified results.",table);
      const head=html("tr","",undefined,html("thead","",undefined,table));
      html("td","",undefined,head);
      chosen.forEach(idea=>{
        const cell=html("th","",undefined,head);cell.setAttribute("scope","col");
        html("span","",titleFor(idea,"idea"),cell);
        const scaleText=workSizeName(idea.scale);
        const keepsText=Array.isArray(idea.keeps)&&idea.keeps.length?`kept by ${idea.keeps.length}`:null;
        const readyText=Number.isFinite(idea.vote_from)&&idea.vote_from<=observationTime()?"ready to vote":null;
        const meta=[scaleText,idea.brief?.field,keepsText,readyText].filter(Boolean).join(" · ");
        if(meta)html("span","small",meta,cell);
        const remove=workshopButton(cell,"Remove",()=>{
          state.compare=state.compare.filter(id=>id!==idea.id);draw();comparison.focus({preventScroll:true});
        });
        remove.id=`study-compare-remove-${encodeURIComponent(idea.id)}`;
        remove.setAttribute("aria-label",`Remove ${titleFor(idea,"idea")} from comparison`);
      });
      if(chosen.length===1)return;
      const body=html("tbody","",undefined,table);
      const rows=[
        ["The promise",idea=>idea.plain||idea.what],
        ["Who it is for",idea=>idea.brief?.audience||idea.brief?.for],
        ["Its reach",idea=>idea.brief?.reach],
        ["Why give it the time",idea=>idea.brief?.rather||idea.why],
        ["First usable version",idea=>idea.brief?.first_version||idea.first_step],
        ["How to judge it",idea=>idea.brief?.check],
        ["What could sink it",idea=>idea.brief?.risks]
      ];
      rows.forEach(([label,value])=>{
        const row=html("tr","",undefined,body),heading=html("th","",label,row);heading.setAttribute("scope","row");
        chosen.forEach(idea=>{
          const cell=html("td","",value(idea)||"Not recorded in this snapshot.",row);
          cell.setAttribute("data-idea",titleFor(idea,"idea"));
        });
      });
      const row=html("tr","",undefined,body),heading=html("th","","Evidence to open",row);heading.setAttribute("scope","row");
      chosen.forEach(idea=>{
        const cell=html("td","",undefined,row);cell.setAttribute("data-idea",titleFor(idea,"idea"));
        const evidence=Array.isArray(idea.brief?.asked)?idea.brief.asked:[];
        evidence.forEach(entry=>{
          const line=html("p","small",`${entry.who}: “${entry.said}” `,cell);
          const href=safeHttpUrl(entry.where);
          if(href){const link=html("a","shelf-source-link","Open quoted evidence ↗",line);link.href=href;link.target="_blank";link.rel="noopener noreferrer";}
          else if(idea.brief?.for==="house")html("span","small",` (${entry.where})`,line);
        });
        const links=[...new Set((idea.sources||[]).map(safeHttpUrl).filter(Boolean))];
        links.forEach((href,i)=>{const link=html("a","shelf-source-link",`Research source ${i+1} ↗`,html("p","small",undefined,cell));link.href=href;link.target="_blank";link.rel="noopener noreferrer";});
        if(!evidence.length&&!links.length)html("p","small","No evidence recorded in this snapshot.",cell);
      });
  }
    function draw() {
      drawComparison();
      const query=workshopSearchText(state.query);
      const matches=ideas.filter(idea=>(state.filter==="all"||studyReadiness(idea)===state.filter)&&
        (state.scale==="all"||ideaScale(idea)===state.scale)&&
        (state.worth==="all"||state.worth===(worthOptions.has(idea.brief?.worth)?idea.brief.worth:"unrecorded"))&&
        (!query||matchesRecordId?.(idea.id,query)||studySearchValues(idea).some(value=>workshopSearchText(value).includes(query))));
      const pages=Math.ceil(matches.length/pageSize);
      state.page=Math.min(state.page,Math.max(0,pages-1));
      reset.disabled=state.filter==="all"&&state.scale==="all"&&state.worth==="all"&&!state.query;
      results.textContent=`${matches.length} of ${ideas.length} ideas match at this moment${pages?` · page ${state.page+1} of ${pages}`:""}`;
      // Capture pending idea cards before replacing them.
      rememberStudyDisclosures(list, state);
      list.replaceChildren();
      if(!matches.length)html("p","empty-note","No ideas match. Clear the search or choose another filter.",list);
      matches.slice(state.page*pageSize,(state.page+1)*pageSize).forEach(idea=>{
        const entry=html("div","study-idea",undefined,list);
        html("p","small",statuses.find(([value])=>value===studyReadiness(idea))[1],entry);
        const chosen=state.compare.includes(idea.id);
        const compare=workshopButton(entry,chosen?"Remove from comparison":"Compare",()=>{
          state.compare=chosen?state.compare.filter(id=>id!==idea.id):[...state.compare,idea.id];
          draw();
          if(state.compare.length===2){comparison.focus({preventScroll:true});comparison.scrollIntoView?.({block:"nearest"});}
          else $(compare.id)?.focus({preventScroll:true});
        });
        compare.id=`study-compare-add-${encodeURIComponent(idea.id)}`;compare.disabled=!chosen&&state.compare.length===2;
        compare.setAttribute("aria-label",`${chosen?"Remove":"Compare"} ${titleFor(idea,"idea")}${chosen?" from comparison":""}`);
        compare.setAttribute("aria-pressed",String(chosen));compare.setAttribute("aria-controls",comparison.id);
        const card=renderShelfIdea(idea,entry,isGreatWorkShelf(shelf),residentName);
        identifyProposalLinks(card,`study-idea-${encodeURIComponent(idea.id)}`);
        card.dataset.studyIdea=idea.id;
        card.open=state.opened.has(idea.id);
        card.addEventListener("toggle",()=>{
          // A queued toggle from a replaced card must not overwrite the new one.
          if(card.isConnected===false)return;
          if(card.open)state.opened.add(idea.id);else state.opened.delete(idea.id);
        });
      });
      if(pages>1) {
        const nav=html("div","workshop-paging",undefined,list);
        [-1,1].forEach(delta=>{
          const button=html("button","quiet-button",delta<0?"Previous ideas":"Next ideas",nav);
          button.id=delta<0?"study-previous":"study-next";button.type="button";
          button.disabled=delta<0?state.page===0:state.page===pages-1;
          button.addEventListener("click",()=>{
            state.page+=delta;
            draw();
            const sameId=delta<0?"study-previous":"study-next",otherId=delta<0?"study-next":"study-previous";
            const same=$(sameId),other=$(otherId);
            const target=(same&&!same.disabled)?same:other;
            target?.focus({preventScroll:true});
          });
        });
      }
  }
    filter.addEventListener("change",()=>{state.filter=filter.value;state.page=0;draw();});
    scale.addEventListener("change",()=>{state.scale=scale.value;state.page=0;draw();});
    worth.addEventListener("change",()=>{state.worth=worth.value;state.page=0;draw();});
    search.addEventListener("input",()=>{state.query=search.value;state.page=0;draw();});
    reset.addEventListener("click",()=>{
      state.filter="all";state.scale="all";state.worth="all";state.query="";state.page=0;
      filter.value="all";scale.value="all";worth.value="all";search.value="";
      draw();search.focus({preventScroll:true});
  });
    draw();
  }
  renderDesk(content, shelf, state, pageSize);
  }
    globalThis.EmberhallStudyRoom = {version: 1, render};
})();
