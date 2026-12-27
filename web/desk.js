// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
// All native reads are opened on demand. Keep messages out of the polling response.
const deskMode=id=>[state.token,findGroup(id)?.role,isLive(id)].join("-");
const deskLive=(id,feature="live")=>demo()||isLive(id)&&!roleProblem(findGroup(id),feature);
const deskRead=(gid,view,args={})=>query("deskRead",gid,{view,...args});
const deskBtn=(id,label,style="")=>'<button id="'+id+'" class="'+style+'">'+label+'</button>';
const wire=(id,click)=>{if($(id))$(id).onclick=click};
const room=id=>'<div class="place">'+nameOf(roomLabel(id))+' · '+(demo()?"Demo":isLive(id)?"Live":"Preview")+'</div>';
const who=m=>({mid:m.id,identity:m.key,status:m.status});
const stamp=t=>t?new Date(t*1000).toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}):"";
const deskEnd=html=>'<div class="end">'+cancel+html+'</div>';
const unlock=(id,action="live")=>deskLive(id,action)?"":'<p class="note">'+esc(roleProblem(findGroup(id),action)||"Preview only. Enable Live in Settings to take action.")+'</p>';
const prev=(back)=>back?deskBtn("deskBack","‹ Back","plain"):"";
function pane(title,body,back){
  dialog(title,prev(back)+body,"desk");
  wire("deskBack",back);
}
function waitPane(title,back){
  pane(title,'<p id="deskLoading">Loading…</p>',back);
  const node=$("deskLoading");
  return ()=>node.isConnected&&modal.open;
}
function confirmDesk(gid,title,summary,data,after,word="",danger=false){
  const mode=deskMode(gid);
  pane(title+"?",room(gid)+summary+(word?field("Type "+word+" to confirm",'<input id="deskTyped" autocomplete="off">'):"")+
    deskEnd(deskBtn("deskYes",title,danger?"danger solid":"primary")));
  wire("deskYes",async()=>{
    if(mode!==deskMode(gid)||!deskLive(gid))return showProblem("Group or mode changed. Reopen this action.");
    const typed=$("deskTyped")?.value;
    if(word&&typed!==word)return showProblem("Type "+word+" to confirm.");
    if(await send("deskApply",gid,demo()?"Demo updated":"SimpleX confirmed the action",true,{...data,typed})){
      roster=null;lastRender="";
      if(tab==="members")render();
      if(after)after();
    }
  });
}
function renderQueues(current,count){
  const bar=$("queues");
  const ok=state.desk&&tab==="pending"&&joinedGroups().some(g=>(!group||g.id===current?.id)&&(demo()||g.eligible));
  bar.hidden=!ok;
  if(!ok)return;
  if(!bar.childElementCount){
    bar.innerHTML='<span class="flagged">'+icon("inbox")+'Flagged <span id="flagCount" class="count"></span></span>'+
      ["Reports","Requests","Support"].map((s,i)=>deskBtn("q"+s,icon(["flag","new","messages"][i])+s,"plain")).join("");
    for(const v of ["Reports","Requests","Support"])wire("q"+v,()=>deskQueue(v.toLowerCase()));
  }
  $("flagCount").textContent=count;
}
async function deskKeep(id){
  const r=state.cases.find(c=>c.id===id);
  if(r.report_id && deskLive(r.gid)){
    const current=waitPane("Keep this post?");
    try{
      const report=await deskRead(r.gid,"item",{item:r.report_id});
      if(!current())return;
      if(report.archive){
        pane("Keep this post?",room(r.gid)+'<p>Choose who should see this report as resolved.</p><div class="sheet">'+
          deskBtn("meKeep","Archive for Vena","line")+deskBtn("staffKeep","Archive for all moderators","line")+
          deskBtn("localKeep","Close local review only","line")+'</div>');
        wire("localKeep",()=>send("keep",id,"Review closed locally"));
        for(const scope of ["me","staff"])wire(scope+"Keep",()=>confirmDesk(r.gid,
          scope==="me"?"Archive for Vena":"Archive for all moderators","<p>The reported post will stay.</p>",
          {action:"archive",scope,selection:[{id:report.id,key:report.key}]}));
        return;
      }
    }catch{if(!current())return}
  }
  pane("Keep this post?",room(r.gid)+'<p>Closing this review leaves the SimpleX report open.</p>'+deskEnd(
    deskBtn("keepHere","Close review")+deskBtn("seeReport","View reports","primary")));
  wire("keepHere",()=>send("keep",id,"Review closed locally"));
  wire("seeReport",()=>deskQueue("reports",r.gid));
}
function postHTML(r){
  const tag=r.kind==="report"?"Report · "+esc(r.reason||"Other"):r.edited?"Edited":r.kind!=="text"?esc(r.kind):"";
  return '<div class="postHead"><strong>'+nameOf(r.author)+'</strong><small>'+tag+'</small><time>'+stamp(r.stamp)+'</time></div>'+
    (r.quote?'<blockquote dir="auto">'+esc(r.quote)+'</blockquote>':"")+
    '<div class="postText" dir="auto">'+esc(r.text)+'</div>';
}
function messagePage(gid){
  if(!state.desk){$("list").textContent="Restart Vena to load Messages.";return}
  const mode=deskMode(gid);
  $("list").innerHTML='<form class="toolhead" id="searchPosts"><input type="search" id="postSearch" maxlength="150" placeholder="Search messages" aria-label="Search messages"><button type="submit">Search</button>'+
    deskBtn("postOptions","More","plain")+'</form><div id="selection" hidden></div><div class="sheet" id="postFeed"></div><div id="pageMore"></div>';
  const feed=$("postFeed"),selection=$("selection"),more=$("pageMore"),selectionKeys=new Map();
  feed.dataset.gid=gid;feed.dataset.mode=mode;
  let picking=false,serial=0,results=[],term="",before,full;
  const refresh=()=>{picking=false;term=$("postSearch").value;selectionKeys.clear();load(false)};
  $("searchPosts").onsubmit=e=>{e.preventDefault();refresh()};
  $("postSearch").onsearch=()=>{if(!$("postSearch").value)refresh()};
  $("postOptions").type="button";
  wire("postOptions",()=>{
    pane("Messages",room(gid)+'<div class="sheet">'+deskBtn("reloadPosts","Refresh","line")+
      (deskLive(gid)?deskBtn("pickPosts","Select messages","line")+deskBtn("readPosts","Mark as read","line")+
        deskBtn("unreadPosts","Mark as unread","line"):"")+'</div>'+unlock(gid));
    wire("reloadPosts",()=>{closeDialog();refresh()});
    wire("pickPosts",()=>{closeDialog();picking=true;draw()});
    for(const action of ["read","unread"])wire(action+"Posts",()=>confirmDesk(gid,"Mark as "+action,
      "<p>Other members’ read status stays the same.</p>",{action},refresh));
  });
  function draw(){
    selection.hidden=!picking;
    selection.innerHTML=deskBtn("stopPick","Cancel","plain")+deskBtn("removePicked","Remove ("+selectionKeys.size+")","danger");
    $("removePicked").disabled=!selectionKeys.size;
    wire("stopPick",()=>{selectionKeys.clear();picking=false;draw()});
    wire("removePicked",()=>removePosts(gid,[...selectionKeys.values()],full,refresh));
    feed.innerHTML=results.map((r,i)=>'<button class="post" data-index="'+i+'" '+(picking?(!r.allowed?"disabled":'aria-pressed="'+selectionKeys.has(r.id)+'"'):"")+'>'+
      (picking?'<span class="selectDot">'+(selectionKeys.has(r.id)?icon("check"):"")+'</span>':"")+'<span class="postMain">'+postHTML(r)+'</span></button>').join("")||
      '<div class="quiet">'+(term?"No matching messages.":before?"No posts on this page.":"No messages yet.")+'</div>';
    more.innerHTML=before?deskBtn("morePosts","Older messages","plain"):"";
    wire("morePosts",()=>load(true));
  }
  feed.onclick=e=>{
    const b=e.target.closest("button[data-index]");if(!b)return;
    const r=results[Number(b.dataset.index)];
    if(!picking)return showPost(gid,r.id,refresh);
    if(selectionKeys.has(r.id))selectionKeys.delete(r.id);
    else if(selectionKeys.size<50)selectionKeys.set(r.id,r);
    else return toast("Select up to 50 messages.");
    draw();
  };
  async function load(older){
    const n=++serial;
    if(!older){feed.innerHTML='<div class="quiet">Loading messages…</div>';more.replaceChildren();selection.hidden=true}
    else $("morePosts").disabled=true;
    try{
      const data=await deskRead(gid,"messages",{search:term,before:older?before:null});
      if(!feed.isConnected||n!==serial||mode!==deskMode(gid))return;
      results=older?results.concat(data.rows):data.rows;
      before=data.before;full=data.fullDelete;
      if(data.wallpaper)feed.style.backgroundImage='url("'+data.wallpaper+'")';
      if(!older)for(const theme of ["light","dark"]){
        const colors=data.colors?.[theme]||{};
        for(const key of ["background","accent","title","receivedMessage"]){
          const x=colors[key];
          if (!/^#[a-f0-9]{8}$/i.test(x||"")) continue;
          // Apply the same palette limit to existing SimpleX themes as to new ones.
          const [r,g,b]=x.slice(3).match(/../g).map(hex=>parseInt(hex,16));
          if (b<=r || g-b>=30) feed.style.setProperty("--"+theme+"-"+key,"#"+x.slice(3));
        }
      }
      draw();
    }catch(e){if(feed.isConnected&&n===serial){if(!older)feed.textContent=e.message;else{toast(e.message);draw()}}}
  }
  load(false);
}
async function showPost(gid,id,after,back){
  const current=waitPane("Message details",back);
  try{
    const r=await deskRead(gid,"item",{item:id});
    if(!current())return;
    const versions=r.versions.map(v=>'<p><small>'+stamp(v.stamp)+'</small><br><bdi>'+esc(v.text)+'</bdi></p>').join("");
    pane("Message details",room(gid)+postHTML(r)+'<p class="place">#'+r.id+(r.role?" · "+roleName(r.role):"")+'</p>'+
      (versions?'<details class="more"><summary>Edit history</summary>'+versions+'</details>':"")+
      (r.allowed?unlock(gid)+(deskLive(gid)?deskEnd(deskBtn("singleRemove","Remove","danger")):""):""),back);
    wire("singleRemove",()=>removePosts(gid,[r],r.fullDelete,after));
  }catch(e){if(current())showProblem(e.message)}
}
function removePosts(gid,rows,full,after){
  const staff=rows.some(r=>roleRanks[r.role]);
  const summary='<div class="digest">'+rows.map(r=>'<p>'+nameOf(r.author)+' · '+esc(r.text.slice(0,140))+'</p>').join("")+'</div>'+
    '<div class="note warn">'+deletionText(full)+(staff?" Selection includes staff posts.":"")+'</div>';
  confirmDesk(gid,"Remove "+plural(rows.length,"message"),summary,
    {action:"moderate",selection:rows.map(({id,key})=>({id,key}))},after,staff?"REMOVE":"",true);
}

const queueTitles={reports:"Member reports",requests:"Join requests",support:"Member support",former:"Former members"};
async function deskQueue(view,only=null,term="",page={}){
  const title=queueTitles[view];
  const groups=joinedGroups().filter(g=>(demo()||g.eligible)&&(only?g.id===only:!group||g.id===Number(group)));
  const current=waitPane(title);
  const results=await Promise.all(groups.map(async g=>{
    try{return [g,await deskRead(g.id,view,{search:term,before:page[g.id]})]}
    catch(e){return [g,{rows:[],error:e.message}]}
  }));
  if(!current())return;
  const reports=view==="reports";
  const items=[];
  let html=reports?'<form class="toolhead" id="findReports"><input type="search" aria-label="Find reports" placeholder="Search reports" maxlength="150" value="'+esc(term)+'"><button>Search</button></form>':"";
  for(const [g,data] of results){
    if(!data.rows.length&&!data.before&&!data.error&&results.length>1&&!page[g.id])continue;
    html+=room(g.id)+(data.error?'<p class="note warn">'+esc(data.error)+'</p>':"");
    if(data.rows.length)html+='<div class="sheet">'+data.rows.map(m=>{
      const idx=items.push({g,m,data})-1;
      return '<button data-entry="'+idx+'" class="'+(reports?"post":"row")+'">'+(reports?
        '<div class="postMain">'+postHTML(m)+'</div>':
        '<span class="rowtext"><strong>'+nameOf(m.name)+'</strong><small>'+esc(m.nameWarning||m.note||roleName(m.role))+' · #'+m.id+'</small></span>'+
        (m.unread?'<span class="count">'+m.unread+'</span>':"")+icon("right"))+'</button>';
    }).join("")+'</div>';
    if(data.before||page[g.id])html+='<div class="pagination">'+
      (data.before?deskBtn("older"+g.id,"Older reports","plain"):"")+
      (page[g.id]?deskBtn("latest"+g.id,"Latest reports","plain"):"")+'</div>';
  }
  if(!items.length)html+='<p class="quiet">'+({reports:"No open reports",requests:"No pending requests",support:"No support conversations",former:"No available former members"}[view])+'.</p>';
  pane(title,html+deskBtn("reloadQueue","Refresh","plain"));
  const back=()=>deskQueue(view,only,term,page);
  wire("reloadQueue",back);
  if(reports){
    $("findReports").onsubmit=e=>{e.preventDefault();deskQueue(view,only,e.target.elements[0].value)};
    for(const [g,d] of results){
      wire("older"+g.id,()=>deskQueue(view,only,term,{...page,[g.id]:d.before}));
      wire("latest"+g.id,()=>deskQueue(view,only,term,{...page,[g.id]:null}));
    }
  }
  $("panel").querySelectorAll("[data-entry]").forEach(b=>b.onclick=()=>{
    const {g,m,data}=items[Number(b.dataset.entry)],gid=g.id;
    if(reports)return deskReport(gid,m,back);
    if(view==="former")return paneFormer(gid,m,data.fullDelete,back);
    deskThread(gid,m,false,back);
  });
}
function deskReport(gid,r,back){
  const again=()=>deskReport(gid,r,back);
  pane("Review report",room(gid)+postHTML(r)+(r.original?deskBtn("seePost","View original"):"<p>Original unavailable</p>")+
    unlock(gid)+(deskLive(gid)?'<hr><h3>Archive report</h3><div class="buttonRow">'+
      deskBtn("justMe","For Vena")+deskBtn("allStaff","For all moderators")+'</div>':""),back);
  wire("seePost",()=>showPost(gid,r.original,back,again));
  for(const [id,scope] of [["justMe","me"],["allStaff","staff"]])wire(id,()=>
    confirmDesk(gid,scope==="me"?"Archive for Vena":"Archive for all moderators",
      "<p>The reported post stays in the group.</p>",{action:"archive",scope,selection:[{id:r.id,key:r.key}]},back));
}
function paneFormer(gid,m,full,back){
  pane(m.name,room(gid)+"<p>"+esc(m.status)+" · #"+m.id+"</p>"+unlock(gid,"kick")+
    (deskLive(gid,"kick")?deskBtn("formerPosts","Remove messages","danger"):""),back);
  wire("formerPosts",()=>confirmDesk(gid,"Remove member’s messages","<p>"+nameOf(m.name)+" · #"+m.id+"</p><p>"+deletionText(full)+"</p>",
    {action:"cleanup",...who(m),fullDelete:full},back,"REMOVE",true));
}
async function deskThread(gid,m,direct,back,before=null){
  const title=direct?"Direct message":m.status.startsWith("pending")?"Join request":"Member support";
  const current=waitPane(title,back),again=()=>deskThread(gid,m,direct,back);
  try{
    const d=await deskRead(gid,"thread",{...who(m),direct,before});
    if(!current())return;
    const pending=m.status.startsWith("pending")&&!direct,enabled=deskLive(gid)&&!d.waiting;
    const to=d.waiting?"Waiting for the contact to connect.":direct?(d.invite?"Send a contact invitation with this message.":"Only this contact and Vena can see this chat."):"Visible to this member and group moderators.";
    const messages=d.rows.slice().reverse().map(r=>'<div class="threadPost">'+postHTML(r)+'</div>').join("");
    pane(title,room(gid)+'<h3>'+nameOf(m.name)+' · #'+m.id+'</h3><p>'+to+'</p>'+
      (pending&&m.nameWarning?'<div class="note warn">'+esc(m.nameWarning)+'</div>':"")+
      (d.before?deskBtn("olderThread","Older messages","plain"):"")+
      '<div id="threadHistory">'+(messages||"<p>No messages here yet.</p>")+'</div>'+
      (before?deskBtn("latestThread","Latest messages","plain"):"")+unlock(gid)+
      (enabled?field(direct?"Message":"Reply",'<textarea rows="2" dir="auto" maxlength="4000" id="outText"></textarea>')+
        '<div class="end">'+deskBtn("replyThread",d.invite?"Invite to chat":"Send","primary")+'</div>':"")+
      (pending&&enabled?'<hr>'+field("Join as",choice("joinRole","member",{member:"Member",observer:"Observer"}))+
        '<div class="end">'+(deskLive(gid,"kick")?deskBtn("declineRequest","Decline","danger"):"<small>Decline needs Admin</small>")+deskBtn("approveRequest","Approve","primary")+'</div>':""),back);
    $("threadHistory").scrollTop=$("threadHistory").scrollHeight;
    if(!before){
      $("threadHistory").insertAdjacentHTML("afterend",deskBtn("reloadThread","Refresh","plain"));
      wire("reloadThread",()=>{if($("outText")?.value.trim())return showProblem("Send or clear your draft first.");again()});
    }
    wire("olderThread",()=>deskThread(gid,m,direct,back,d.before));
    wire("latestThread",again);
    wire("replyThread",()=>{
      const value=$("outText").value.trim();
      if(!value)return showProblem("Enter a message.");
      confirmDesk(gid,d.invite?"Send invitation":direct?"Send direct message":"Send support reply",
        "<p>"+nameOf(m.name)+" · #"+m.id+"</p><p>"+to+'</p><div class="body">'+esc(value)+'</div>',
        {action:"reply",...who(m),direct,invite:d.invite,text:value},d.invite?back:again);
    });
    for(const action of ["approve","kick"])wire(action==="approve"?"approveRequest":"declineRequest",()=>{
      const role=$("f-joinRole").value;
      confirmDesk(gid,action==="approve"?"Approve as "+roleName(role):"Decline request",
        "<p>"+nameOf(m.name)+" · #"+m.id+"</p>"+(m.nameWarning?'<div class="note warn">'+esc(m.nameWarning)+'</div>':""),
        {action,...who(m),role},back,"",action==="kick");
    });
  }catch(e){if(current())pane(title,room(gid)+'<p class="note warn">'+esc(e.message)+'</p>',back)}
}
async function deskProfile(gid,m,back){
  const current=waitPane("Member profile",back);
  try{
    const p=await deskRead(gid,"profile",who(m));
    if(!current())return;
    const again=()=>deskProfile(gid,m,back);
    pane(p.name,room(gid)+(p.image?'<img class="profilePhoto" alt="" src="'+esc(p.image)+'">':"")+
      '<h3>'+nameOf(p.full||p.name)+'</h3><p>'+roleName(p.role)+' · '+esc(p.status)+' · #'+p.id+'</p>'+
      (["member","author","observer"].includes(p.role)&&activeGroup(p)?offenseProgress(gid,p.id):"")+
      (p.bio?'<p dir="auto">'+esc(p.bio)+'</p>':"")+'<div class="sheet">'+
      (p.support?deskBtn("openSupport","Member support"+icon("right"),"line"):"")+
      (p.direct?deskBtn("openDirect","Direct message"+icon("right"),"line"):"")+
      (demo()||findGroup(gid)?.eligible?deskBtn("diagnose","Connection & verification"+icon("right"),"line"):"")+'</div>',back);
    wire("openSupport",()=>deskThread(gid,p,false,again));
    wire("openDirect",()=>deskThread(gid,p,true,again));
    wire("diagnose",()=>deskConnection(gid,p,again));
  }catch(e){if(current())pane("Member profile",'<p>'+esc(e.message)+'</p>',back)}
}
async function deskConnection(gid,m,back){
  const current=waitPane("Connection",back);
  try{
    const d=await deskRead(gid,"connection",who(m));
    if(!current())return;
    const enabled=deskLive(gid),again=()=>deskConnection(gid,m,back);
    const sync=d.syncable&&["allowed","required"].includes(d.sync);
    const actions={sync:"Synchronize",switch:"Switch receiving address",abort:"Cancel address change"};
    pane("Connection",room(gid)+'<h3>'+nameOf(m.name)+'</h3><p>'+esc(d.connection||d.status)+(d.verified?" · Verified":" · Unverified")+'</p>'+
      (d.code?'<p>Compare this security code with the member.</p><code>'+esc(d.code)+'</code>'+
        (enabled?'<div class="inlineAction">'+field("Their code",'<input id="theirCode" inputmode="numeric" maxlength="200">')+
          deskBtn("verifyMember","Verify")+'</div>':""):"")+
      unlock(gid)+'<details class="more"><summary>Diagnostics</summary><p>Sync · '+esc(d.sync||"Unavailable")+'</p>'+
      ["receiving","sending"].map(k=>(d[k]||[]).map(server=>'<p>'+k+' · '+esc(server)+'</p>').join("")).join("")+
      '<div class="buttonRow">'+(enabled&&sync?deskBtn("sync",actions.sync):"")+
      (enabled&&d.receiving?.length?d.switching?d.abortable?deskBtn("abort",actions.abort):"":deskBtn("switch",actions.switch):"")+'</div></details>',back);
    wire("verifyMember",()=>confirmDesk(gid,"Verify security code","<p>"+nameOf(m.name)+"</p>",{action:"verify",...who(m),code:$("theirCode").value},again));
    for(const [action,label] of Object.entries(actions))wire(action,()=>confirmDesk(gid,label,
      "<p>This changes Vena’s connection with "+nameOf(m.name)+".</p>",{action,...who(m)},again));
  }catch(e){if(current())pane("Connection",'<p>'+esc(e.message)+'</p>',back)}
}

async function deskBatch(gid){
  const current=waitPane("Select members"),canManage=deskLive(gid,"kick");
  try{
    const d=await deskRead(gid,"batch");
    if(!current())return;
    const controls=deskBtn("batchBlock","Block")+deskBtn("batchUnblock","Unblock")+
      (canManage?deskBtn("batchRole","Change role")+deskBtn("batchKick","Remove","danger"):"");
    pane("Select members",room(gid)+field("Find a member",'<input type="search" id="batchSearch">')+
      '<div class="digest" id="batchList">'+d.rows.map(m=>check("batch"+m.id,esc(m.name)+" · "+roleName(m.role)+" #"+m.id+(m.blocked?" · Blocked":""),false)).join("")+
      '</div><div class="buttonRow" id="bulkActions">'+controls+'</div>');
    const selected=()=>d.rows.filter(m=>$("f-batch"+m.id).checked);
    const update=()=>{
      const rows=selected();
      $("title").textContent=rows.length?rows.length+" selected":"Select members";
      $("batchBlock").disabled=!rows.length||rows.some(m=>m.blocked);
      $("batchUnblock").disabled=!rows.length||rows.some(m=>!m.blocked);
      if(canManage){$("batchRole").disabled=$("batchBlock").disabled;$("batchKick").disabled=!rows.length}
    };
    $("batchList").onchange=update;update();
    $("batchSearch").oninput=e=>d.rows.forEach(m=>$("f-batch"+m.id).parentElement.hidden=!m.name.toLowerCase().includes(e.target.value.toLowerCase()));
    $("bulkActions").onclick=e=>{
      const b=e.target.closest("button");if(!b)return;
      const action=b.id,rows=selected(),selection=rows.map(({id,key})=>({id,key}));
      if(!rows.length||rows.length>50)return showProblem("Choose 1 to 50 members.");
      const summary='<div class="digest">'+rows.map(m=>'<p>'+nameOf(m.name)+' · #'+m.id+'</p>').join("")+'</div>';
      const go=(role,withPosts=false)=>confirmDesk(gid,(role?"Change to "+roleName(role):b.textContent)+" ("+rows.length+")",
        summary+(withPosts?'<p>'+deletionText(d.fullDelete)+'</p>':""),
        {action,selection,role,withPosts,fullDelete:d.fullDelete},()=>openGroupSection(gid,"people"),action==="batchKick"?"REMOVE":"",action==="batchKick");
      if(action==="batchRole"){
        pane("Change role",room(gid)+field("New role",choice("newRole","member",{member:"Member",observer:"Observer",moderator:"Moderator"}))+deskEnd(deskBtn("bulkGo","Continue","primary")));
        wire("bulkGo",()=>go($("f-newRole").value));
      }else if(action==="batchKick"){
        pane("Remove members",room(gid)+check("andPosts","Also remove their messages",false)+deskEnd(deskBtn("bulkGo","Continue")));
        wire("bulkGo",()=>go(null,$("f-andPosts").checked));
      }else go(null);
    };
  }catch(e){if(current())showProblem(e.message)}
}
async function deskQR(gid,snap,full,back){
  const current=waitPane("Group link",back);
  try{
    const {matrix}=await deskRead(gid,"qr",{revision:snap.revision,full});
    if(!current())return;
    const url=full?snap.values.full:snap.values.url;
    pane("Group link",room(gid)+'<canvas id="qr" aria-label="Group invitation QR code"></canvas>'+
      '<div class="end">'+deskBtn("saveQR","Save QR")+(navigator.share?deskBtn("shareQR","Share link"):"")+'</div>',back);
    const canvas=$("qr"),ctx=canvas.getContext("2d"),size=6;
    canvas.width=canvas.height=(matrix.length+8)*size;
    ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);ctx.fillStyle="#171712";
    matrix.forEach((row,y)=>row.forEach((bit,x)=>{if(bit)ctx.fillRect((x+4)*size,(y+4)*size,size,size)}));
    wire("saveQR",()=>{const a=document.createElement("a");a.href=canvas.toDataURL();a.download="group-link.png";a.click()});
    wire("shareQR",()=>navigator.share({text:url}).catch(()=>{}));
  }catch(e){if(current())showProblem(e.message)}
}
async function saveConversation(gid){
  const btn=$("saveCopy"),mode=deskMode(gid);
  const name=roomLabel(gid);
  btn.disabled=true;
  if($("execute"))$("execute").disabled=true;
  try{
    const lines=[];
    let before=null;
    do{
      const result=await deskRead(gid,"messages",{before,transcript:true});
      if(!btn.isConnected||!modal.open||deskMode(gid)!==mode)return;
      if(before&&result.before&&result.before>=before)throw Error("Could not read older messages.");
      for(const r of result.rows)if(!r.removed)lines.push(new Date(r.stamp*1000).toISOString()+" · "+r.author+"\\n"+r.text);
      btn.textContent="Reading "+lines.length+" messages…";
      before=result.before;
    }while(before);
    if(!lines.length)throw Error("No messages available to save.");
    const file=new Blob([name+" · Vena\\n\\n",lines.reverse().join("\\n\\n")],{type:"text/plain;charset=utf-8"});
    const a=document.createElement("a"),url=URL.createObjectURL(file);
    a.href=url;a.download="vena-group-"+gid+".txt";a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    btn.textContent="Download again";
    showProblem("Check the downloaded file before deleting the group.");
  }catch(e){btn.textContent="Save text copy";showProblem(e.message)}
  finally{btn.disabled=false;if(btn.isConnected&&$("execute"))$("execute").disabled=false}
}
function deskLists(gid,snap){
  const entries=snap.values.available;
  const list=()=>openGroupSection(gid,"tags");
  pane("Manage chat lists",room(gid)+'<p>Changes apply across Vena’s profile.</p><div class="sheet">'+
    entries.map(t=>deskBtn("list"+t.id,nameOf(t.name)+icon("right"),"line")).join("")+'</div>'+deskEnd(deskBtn("createList","New list","primary")),list);
  function editList(t,i){
    pane(t?"Edit list":"New list",field("Name",'<input id="listName" maxlength="64" value="'+esc(t?.name||"")+'">')+
      (t?'<div class="buttonRow">'+(i?deskBtn("up","Move up"):"")+(i<entries.length-1?deskBtn("down","Move down"):"")+deskBtn("delete","Delete","danger")+'</div>':"")+
      deskEnd(deskBtn("listSave","Save","primary")),()=>deskLists(gid,snap));
    const act=mode=>confirmDesk(gid,mode==="delete"?"Delete this list":"Update lists",
      '<p>'+nameOf($("listName").value)+' · All Vena chats</p>'+(mode==="delete"?"<p>The chats will stay.</p>":""),
      {action:"list",mode,tag:t?.id,revision:snap.revision,name:$("listName").value},list,mode==="delete"?"DELETE":"",mode==="delete");
    wire("listSave",()=>act(t?"rename":"create"));
    for(const key of ["up","down","delete"])wire(key,()=>act(key));
  }
  entries.forEach((t,i)=>wire("list"+t.id,()=>editList(t,i)));
  wire("createList",()=>editList());
}
function deskForget(action,id){
  const decline=action==="rejectGroup",g=decline?findGroup(id):state.departed.find(g=>g.id===id);
  const title=decline?"Decline invitation":"Delete local copy";
  pane(title+"?",'<p>'+nameOf(g.name)+' · #'+id+'</p><p>'+(decline?"Vena will discard this invitation.":"Permanently removes Vena’s local conversation.")+'</p>'+
    field("Type DELETE to confirm",'<input id="forgetWord">')+deskEnd(deskBtn("forget",title,"danger solid")),settings);
  wire("forget",()=>send("setupGroup",id,"settings",true,{action:decline?"decline":"forget",name:g.name,typed:$("forgetWord").value}));
}
function deskLink(){
  pane("Join by link",field("SimpleX group link",'<textarea rows="3" maxlength="10000" id="linkUrl"></textarea>')+
    check("secret","Use an incognito profile",false)+'<p>Check the invitation with SimpleX first.</p>'+deskEnd(deskBtn("checkLink","Check link","primary")),settings);
  wire("checkLink",async()=>{
    const btn=$("checkLink"),url=$("linkUrl").value,incognito=$("f-secret").checked;btn.disabled=true;
    try{
      const plan=await query("setupGroup",null,{action:"checkLink",url,confirm:true});
      if(!btn.isConnected||!modal.open)return;
      pane("Join group?",'<p>'+nameOf(plan.name)+'</p><p>'+(incognito?"Use an incognito profile.":"Join as "+nameOf(state.profileName||"Vena Guard")+".")+' Moderation starts in Preview.</p>'+
        deskEnd(deskBtn("joinNow","Request to join","primary")),deskLink);
      wire("joinNow",()=>send("setupGroup",null,"Join request sent",true,{action:"joinLink",key:plan.key,url,incognito}));
    }catch(e){if(btn.isConnected)showProblem(e.message)}finally{btn.disabled=false}
  });
}
