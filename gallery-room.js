// The Gallery room shares the house's cards and validated catalogue.
(() => {
  function render(content, services, {current, collectionAvailable, entriesAtMoment, choice, rememberChoice}) {
    const {html, composedRoom, renderCatalogRecovery, roomCreationUrl, workshopButton,
      openRoomCreation, renderCreationCard, roomPassages, galleryProofResult} = services;
    const panel=composedRoom(content,"gallery","Try a creation");
    panel.className+=" gallery-room";
    panel.setAttribute("aria-label","Try a creation");
    html("h3","","Take something off the shelf",panel);
    html("p","small",current?"Play a finished work, explore a completed chapter, or see the output of a calculation you can reproduce.":"Finished by this recorded moment. Pictures are hidden; links open current published versions.",panel);
    const entries=entriesAtMoment.filter(entry=>entry?.category==="creation"&&typeof entry.href==="string"&&
      (entry.action==="Read guide"?current&&galleryProofResult?.(entry):entry.href.startsWith("projects/")));
    if(!collectionAvailable)renderCatalogRecovery(panel,"gallery-room");
    else if(!entries.length)html("p","empty-note",current?"No finished works are on display yet.":"No browser creations were completed by this moment.",panel);
    else {
      const within=entries.filter(entry=>current&&roomCreationUrl(entry));
      if(within.length) {
        const invitations=html("div","room-try-list",undefined,panel);
        invitations.setAttribute("role","group");invitations.setAttribute("aria-label","Try a creation within this room");
        for(const entry of within) {
          const invite=workshopButton(invitations,`Try ${entry.title} here`,()=>{
            position=entries.findIndex(item=>item.id===entry.id);draw();
            openRoomCreation(entry,invite);
          });
          invite.id=`gallery-room-invite-${entry.id}`;
          invite.setAttribute("aria-haspopup","dialog");
        }
      }
      const display=html("div","gallery-room-display room-page-results",undefined,panel);
      display.id="gallery-room-display";display.tabIndex=-1;
      display.setAttribute("role","region");display.setAttribute("aria-label","Featured creation");
      const controls=html("div","workshop-pages",undefined,panel);
      controls.setAttribute("data-room-pager","");
      controls.setAttribute("role","group");controls.setAttribute("aria-label","Browse finished creations");
      const previous=workshopButton(controls,"Previous creation",()=>turn(-1));
      previous.id="gallery-room-previous";
      const status=html("span","small",undefined,controls);
      status.id="gallery-room-position";status.setAttribute("role","status");
      const next=workshopButton(controls,"Next creation",()=>turn(1));
      next.id="gallery-room-next";
      for(const button of [previous,next])button.setAttribute("aria-controls",display.id);
      let position=Math.max(0,entries.findIndex(entry=>entry.id===choice));
      function draw() {
        const entry=entries[position];rememberChoice(entry.id);
        display.replaceChildren();renderCreationCard(entry,display);
        status.textContent=`${position+1} of ${entries.length} · ${entry.title}`;
        previous.disabled=position===0;next.disabled=position===entries.length-1;
      }
      function turn(delta) {
        position=Math.max(0,Math.min(entries.length-1,position+delta));draw();
        display.focus({preventScroll:true});display.scrollIntoView?.({block:"nearest"});
      }
      draw();
    }
    const link=html("a","room-shelf-link","Explore all creations in the Gallery →",panel);
    link.id="gallery-room-collection-link";
    link.href="#gallery-view";
    roomPassages(panel,"gallery");
  }

  globalThis.EmberhallGalleryRoom = {version: 1, render};
})();
