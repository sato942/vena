// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
let toolGroup="", roster=null, requestNumber=0;
let edit=null, target=null;
const actions = {waiting:"Posting wait started",posting:"Posting allowed",warn:"Warning sent",strike:"Strike added",undo:"Strike undone",ban:"Posting ban",lift:"Ban lifted",expired:"Ban expired",external:"Block changed",kick:"Member removed",raid:"Raid protection started",raidEnd:"Raid protection ended",failed:"Check member action",unwarn:"Warning forgiven",resetSteps:"Escalation reset"};
const durations = {300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days",0:"Permanent"};
const headings={words:"Blocked words", sites:"Links & domains", spam:"Spam protection", new:"New members", names:"Name protection", media:"Images & files",raid:"Raid protection",discipline:"Escalation"};
const visuals={words:"words",sites:"link",spam:"rate",new:"new",names:"shield",media:"media",raid:"group",discipline:"shield"};
const postActions={off:"Off",review:"Review",warn:"Warn",remove:"Remove",remove_warn:"Remove + Warn",remove_strike:"Remove + Strike",remove_block:"Remove + Block"};
const nameActions={off:"Off",review:"Review",warn:"Warn",ban:"Block posting",warn_ban:"Warn then block",kick:"Remove member"};
const blockOptions={300:"5 minutes",3600:"1 hour",86400:"1 day",604800:"7 days",0:"Until lifted"};
const protectsNames=c=>c.protect_staff||!!c.reserved_names?.length;
const automatic=a=>!!a&&!["off","allow","review"].includes(a);
const spamRules={
  rate:{title:"Message speed",count:"limit",time:"seconds",info:"Counts all messages, even when the wording changes."},
  flood:{title:"Identical messages",count:"repeat_count",time:"repeat_seconds",info:"Checks exact copies. Text without links needs 20 characters."},
  similar:{title:"Similar messages",count:"similar_count",time:"similar_seconds",info:"Checks small wording changes in text of 20+ characters."}
};
const postFields={
  sites:["links_action","lure_action","sites_action"],rate:["rate_action"],
  media:["images","files","file_action"],flood:["flood","repeat_action"],
  similar:["similar_action"]
};
// The rule list, copy preview and Live confirmation use the same active conditions.
function postLabel(c,key,action){
  if(c.escalate&&countsForStep(c,key,action)&&customSteps(c,key))
    return (action==="warn"&&stepsFor(c,key)[0]!=="warn"?"Escalate":postActions[action])+" · Custom";
  if(action==="warn"&&c.escalate&&c.escalation_warn?.includes(key))
    return stepsFor(c,key)[0]==="warn"?"Warn → Escalate":"Escalate";
  return postActions[action];
}
function postChecks(key,c){
  const result=[];
  function add(source,label){
    const action=c[state.stepFields?.[source]];
    if(action&&action!=="off"&&action!=="allow")result.push({label,action,source,title:postLabel(c,source,action)});
  }
  switch(key){
    case "sites":
      add("links","All links");
      add("link","Suspicious links");
      if(c.only||c.blocked.length)add("site",c.only?"Unlisted or blocked domains":"Blocked domains");
      break;
    case "rate":if(c.limit)add("rate","Message speed · Over "+c.limit+" in "+c.seconds+"s");break;
    case "new":if(c.hours)add("new",[c.new_links?"Links":"",c.new_files?"Attachments":""].filter(Boolean).join(" & ")+" · First "+c.hours+"h");break;
    case "media":
      add("images","Images");add("files","Other attachments");
      if(c.extensions.length||c.max_mb)add("file","Restricted types or size");break;
    case "flood":{
      const when=" · "+c.repeat_count+" in "+c.repeat_seconds+"s";
      add("flood","Identical links"+when);add("repeat","Identical text"+when);break;
    }
    case "similar":add("similar","Similar messages · "+c.similar_count+" in "+c.similar_seconds+"s");break;
  }
  return result;
}
function postSummary(c,liveOnly=false){
  const lines=[];
  if(c.wait_minutes)lines.push("New members · Read-only for "+waitTime(c.wait_minutes));
  if(c.raid)lines.push(raidTrigger(c)+" · "+raidPlan(c));
  if(c.coordinated&&!liveOnly)lines.push("Coordinated spam · Review");
  for(const key of [...Object.keys(postFields),"new"]){
    for(const {action,label,title} of postChecks(key,c)){
      if(liveOnly&&!automatic(action))continue;
      const length=action==="remove_block"?" · "+blockOptions[c[key+"_block_for"]]:"";
      lines.push(label+" · "+title+length);
    }
  }
  return lines;
}
const needsAdmin=c=>!!c.wait_minutes||hasKickStep(c)||(protectsNames(c)&&[c.name_action,c.name_disguises].includes("kick"));
const protectionRole=c=>c.raid_approval?"admission":c.raid_wait?"role":"live";
const ruleRole=c=>c.raid&&protectionRole(c)!=="live"?protectionRole(c):needsAdmin(c)?"kick":"live";
const raidTrigger=c=>c.raid?c.raid+" joins in "+(c.raid_seconds===60?"1 min":c.raid_seconds+"s"):"Manual only";
function raidPlan(c){
  return ["Protect for "+waitTime(c.raid_minutes),c.raid_approval?"Link joins need approval":"",
    c.raid_wait?"Wait at least "+waitTime(c.raid_wait):"",c.raid_alerts?"Private alerts":""].filter(Boolean).join(" · ");
}
function matchActions(c,names){
  const pair=names?[c.name_action,c.name_disguises]:[c.words_action,c.word_disguises];
  const [exact,variant]=pair.map((a,i)=>names?nameActions[a]:postLabel(c,i?"disguised":"words",a));
  const summary=exact===variant?(exact==="Off"?"Off":"Both · "+exact):"Exact · "+exact+" / Disguised · "+variant;
  let text=summary;
  if(pair.includes("warn_ban"))text+=" · "+c.name_grace/60+" min to rename";
  if(pair.some(a=>["ban","warn_ban","remove_block"].includes(a))){
    const t=names?c.name_block_for:c.word_block_for;
    text+=" · "+(t===-1?"Until renamed":blockOptions[t]);
  }
  if(automatic(pair[1]))text+=". Uncertain matches go to review";
  return {summary,text};
}
const findGroup=gid=>state.groups.find(g=>g.id===gid);
const activeGroup=g=>["connected","complete","creator","announced"].includes(g?.status);
const roleName=role=>({moderator:"Moderator",admin:"Admin",member:"Member",observer:"Observer",author:"Author",owner:"Owner",relay:"Relay"})[role]||"Unknown";
// Older running instances have group roles but no per-action map yet.
const minimum=feature=>state.requires ? state.requires[feature] : "moderator";
const roleRanks={moderator:1,admin:2,owner:3};
const groupLabelsUI={
  profile:"Profile & welcome",permissions:"Permissions",admission:"Joining & history",advanced:"Command menu",
  people:"Manage members",invite:"Invite someone",link:"Group link",revoke:"Revoke group link",shortLink:"Create short link",
  role:"Change role",kick:"Remove member",approve:"Approve request",block:"Group posting access",hide:"Hide or show posts",
  local:"Notifications & receipts",alias:"Private nickname",tags:"Chat lists",appearance:"Chat appearance",retention:"Message retention",
  clear:"Clear Vena’s chat history",leave:"Leave group",delete:"Delete group"
};
function groupPage(g){
  $("foot").innerHTML=icon("shield")+(demo()?"Demo only. No group is changed.":g.live?"Changes require confirmation.":"Preview · View settings without changes.");
  if(!state.requires?.profile){
    $("list").innerHTML='<div class="empty">'+icon("settings")+'<h2>Restart Vena to load group settings</h2><p>Restart Vena on the host and reconnect in Preview. Check private alerts after restarting.</p></div>';
    return;
  }
  const row=(k,desc,symbol)=>{
    const role=["people","leave","local","alias","retention","tags","appearance","clear"].includes(k)?"":roleName(minimum(k));
    return `<button class="row" data-action="groupSection" data-id="${g.id}" data-section="${k}">
      <span class="pict">${icon(symbol)}</span><span class="rowtext"><strong>${groupLabelsUI[k]}</strong>${desc?"<small>"+desc+"</small>":""}</span>
      ${role?'<span class="minRole">'+role+'</span>':""}${icon("right")}</button>`;
  };
  // Keep Advanced open across refreshes while viewing this group.
  const current=$("list").querySelector('details[open] [data-section="advanced"]');
  const more=(title,body,open=false)=>`<details class="more"${open?" open":""}><summary>${title}</summary>${body}</details>`;
  $("list").innerHTML=`<div class="toolhead"><span>${demo()?"Demo · Owner":(g.live?"Live":"Preview")+" · "+roleName(g.role)}</span>${button("settings","Settings","plain")}</div>
    <div class="sheet">
      ${row("profile","Name, image and welcome message","group")}
      ${row("permissions","Messages, media and links","shield")}
      ${row("admission","Join requests and visible history","new")}
    </div>
    <div class="sheet">${row("people","Approvals, roles and removal","group")}${row("invite","","new")}${row("link","","link")}</div>
    <h3 class="prefHeading">Vena preferences</h3>
    <div class="sheet">
      ${typeof toolRow==="function"&&"replies" in g?toolRow("replies",g.id,"Automatic replies",g.replyError||"Answer commands like /rules and /help","messages",g.replies?"On":"Off"):""}
      ${row("retention","How long Vena keeps this group’s messages","history")}
      ${row("clear","Everyone else keeps their messages","trash")}
    </div>
    ${more("Advanced",`
      <h3 class="prefHeading">For Vena</h3>
      <div class="sheet">
        ${row("local","Message notifications and delivery confirmations","settings")}
        ${row("alias","What Vena calls this group","words")}
        ${row("tags","Organize Vena’s conversations","inbox")}
        ${row("appearance","Layout, colors and wallpaper","media")}
      </div>
      <h3 class="prefHeading">For the whole group</h3>
      <div class="sheet">${row("advanced","Shortcuts for members to send bot commands","messages")}</div>`,current?.dataset.id===String(g.id))}
    ${more("Leave or delete",'<div class="sheet">'+row("leave","Vena leaves. Other members stay.","group")+row("delete","Deletes the group for everyone.","trash")+'</div>')}`;
}
let groupRequest=0;
async function openGroupSection(gid,section,source=null){
  if(!state.requires?.profile||Number(toolGroup)!==gid)return;
  const which=++groupRequest;
  const token=state.token;
  dialog(groupLabelsUI[section],'<p>Reading SimpleX settings…</p>',"groupRead");
  try{
    const ui=await import("/groups.js");
    if(!modal.open||dialogView!=="groupRead"||groupRequest!==which)return;
    const data=await query("groupRead",gid,{section,source});
    if(modal.open&&dialogView==="groupRead"&&which===groupRequest&&token===state.token&&Number(toolGroup)===gid)
      await ui.open(gid,section,data);
  }catch(e){
    if(which===groupRequest&&modal.open&&dialogView==="groupRead")dialog(groupLabelsUI[section],'<div class="note warn">'+esc(e.message)+'</div>'+cancel);
  }
}
function roleProblem(g,feature="live"){
  if(demo())return "";
  if(!activeGroup(g))return "Check Vena’s group membership in SimpleX.";
  const need=minimum(feature);
  if(!roleRanks[need]||(g.role==="owner"&&!state.requires?.profile))return "Restart Vena to load the new group controls.";
  if(!g.eligible||(roleRanks[g.role]||0)<roleRanks[need])
    return `Change Vena from ${roleName(g.role)} to ${roleName(need)} in SimpleX.`;
  return "";
}
function accessBanner(groups){
  const el=$("access");
  const missing=groups.filter(g=>activeGroup(g)&&roleProblem(g));
  el.hidden=!missing.length;
  if(el.hidden)return;
  const g=missing[0];
  const text=missing.length>1 ? `${missing.length} groups need a role change for Live.` :
    `${nameOf(roomLabel(g.id,g.name))} · ${g.role==="owner"?esc(roleProblem(g)):"Live needs "+roleName(minimum("live"))}`;
  const html=`<div>${text}</div>${button("checkRole","Check role")}`;
  if(el.innerHTML!==html)el.innerHTML=html;
}
function roleHint(g,feature){
  if(demo())return "";
  const problem=roleProblem(g,feature);
  if(problem)return `<div class="note warn">${esc(problem)}</div>`;
  const current=g.role===minimum(feature)?"":" · Vena is "+roleName(g.role);
  return `<div class="place">Requires ${roleName(minimum(feature))}${current}</div>`;
}
const stats=(gid,mid)=>state.people.find(m=>m.gid===gid&&m.mid===mid)||{warnings:0,strikes:0,until:null,revision:0};
const plural=(n,label)=>n+" "+label+(n===1?"":"s");
const waitScale=n=>n%1440===0?1440:n%60===0?60:1;
function waitTime(n){
  const scale=waitScale(n);
  return plural(n/scale,{1:"minute",60:"hour",1440:"day"}[scale]);
}
const summary=(k,c)=>{
  switch(k) {
    case "spam":{
      const custom=customRules(c).filter(key=>["rate","flood","repeat","similar"].includes(key));
      return custom.length?"Custom steps · "+custom.map(k=>state.stepLabels[k]).join(", "):"Speed, repeats and coordinated spam";
    }
    case "raid":return raidTrigger(c)+" · "+waitTime(c.raid_minutes)+" protection";
    case "new":return c.wait_minutes?"Can post after "+waitTime(c.wait_minutes):
      postChecks(k,c)[0]?.label||"Can post immediately";
    case "names":return [c.protect_staff?"Staff":"",c.reserved_names?.length?c.reserved_names.length+" reserved":""].filter(Boolean).join(" · ")||"Off";
    case "words": return c.words.length?c.words.length+(c.words.length===1?" entry":" entries"):"Off";
    case "discipline":{
      if(!c.escalate)return "Off · Warnings and strikes "+(c.expire_days?"expire after "+dayLabel(c.expire_days):"kept indefinitely");
      const custom=customRules(c);
      return modeLabel(c)+" · "+(custom.length?plural(custom.length,"custom rule"):stepSummary(c));
    }
  }
  const checks=postChecks(k,c);
  if(!checks.length)return k==="sites"&&c.allowed.length?plural(c.allowed.length,"allowed domain"):"Off";
  if(checks.length===1)return checks[0].label;
  return checks.map(x=>x.label+" · "+x.title).join("<br>");
};
function ruleMode(k,c){
  const checks=postChecks(k,c);
  return checks.length===1?checks[0]:null;
}
function liveSummary(gid){
  const c=state.policies[gid].config;
  const extra=postSummary(c,true);
  return (c.words.length?"<h3>Blocked words</h3><p>"+matchActions(c,false).text+"</p>":"")+
    (protectsNames(c)?'<h3>Name protection</h3><p>'+matchActions(c,true).text+'</p>':"")+
    (extra.length?"<h3>Other live actions</h3><p>"+extra.map(esc).join("<br>")+"</p>":"")+
    (c.escalate?'<div class="note warn">'+esc(escalationSummary(c))+'</div>':"");
}
function eventCard(e){
  if(e.action==="group")return `<article class="log"><div class="meta">${icon("settings")}<strong>Group change</strong><time>${ago(e.stamp)}</time></div><p>${nameOf(roomLabel(e.gid,e.room))} · ${esc(groupLabelsUI[e.detail]||e.detail)}</p></article>`;
  const decision=e.matches?.length?`<div class="note" id="reason-${e.case_id}" ${openCases.has(e.case_id)?"":"hidden"}>${ruleDecision(e.matches)}</div>
    <div class="actions">${whyButton(e.case_id,e.matches)}</div>`:"";
  return `<article class="log"><div class="meta">${icon(e.action==="warn"?"flag":"shield")}<strong>${esc(actions[e.action]||e.action)}</strong><time>${ago(e.stamp)}</time></div>
    <p>${nameOf(e.name)} · ${nameOf(roomLabel(e.gid,e.room))}</p>${e.detail?'<p dir="auto">'+esc(e.detail)+'</p>':""}${decision}</article>`;
}
function resetTools(){
  edit=target=roster=null;toolGroup="";requestNumber++;
}
function showProblem(message){
  if(modal.open){$("problem").textContent=message;$("problem").hidden=false}
  else toast(message);
}
async function query(op,id,extra={}){
  const token=state.token;
  const response=await rookFetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Rook":token},
    body:JSON.stringify({op,id,...extra})});
  const body=await response.json();
  if(!response.ok)throw Error(body.message||"Try again.");
  if(token!==state.token)throw Error("Session changed. Try again.");
  return body.result;
}
function renderTools(choices=joinedGroups()){
  const gid=Number(toolGroup),g=choices.find(item=>item.id===gid);
  if(tab==="messages"&&g&&$("postFeed")?.dataset.gid===String(gid)&&$("postFeed").dataset.mode===deskMode(gid))return;
  const waits=tab==="members"?(state.waiting||[]).filter(w=>w.gid===gid):[];
  if($("waitMessage")&&target){
    const w=postingWait(target.gid,target);
    $("waitMessage").textContent=w?waitLabel(w):"No active wait";
    if($("allowPosting"))$("allowPosting").hidden=!canRelease(w);
  }
  const stamp=JSON.stringify([tab,toolGroup,state.mode,g||choices,[...roomLabels],state.policies[gid],state.people,roster?.version,Math.floor(Date.now()/60000),waits,waits.map(waitLabel)]);
  if(lastRender===stamp)return;
  lastRender=stamp;
  $("foot").innerHTML=icon("shield")+(demo()?"Demo only. Changes reset when Vena closes.":g?.live?"Live · Rules apply to new messages.":"Preview · No moderation actions.");
  if(!g){
    $("foot").replaceChildren();
    if(!choices.length){
      if(demo()){
        $("list").innerHTML=button("reset","Reset demo","primary");
        return;
      }
      $("list").innerHTML=`<div class="empty">${icon("group")}<h2>Join a group first</h2>${button("setup",state.mode==="preview"?"View invitations":"Set up SimpleX","primary")}</div>`;
      return;
    }
    const rows=choices.map(room=>{
      const mode=demo()?"Demo":(room.live?"Live":"Preview")+" · "+roleName(room.role);
      return `<button class="row" data-action="chooseGroup" data-id="${room.id}">
        <span class="pict">${icon("group")}</span><span class="rowtext"><strong>${nameOf(roomLabel(room.id))}</strong>
          <small>${mode}</small></span>${icon("right")}</button>`;
    }).join("");
    const prompt=tab==="messages"?"Choose a group to browse messages.":tab==="manage"?"Choose a group to manage.":tab==="rules"?"Choose a group to edit its rules.":"Choose a group to see its members.";
    $("list").innerHTML=`<p class="choosePrompt">${prompt}</p><div class="sheet">${rows}</div>`;
    return;
  }
  if(tab==="messages"){
    messagePage(gid);
  }else if(tab==="manage"){
    groupPage(g);
  }else if(tab==="rules"){
    const c=state.policies[gid].config;
    const rows=Object.entries(headings).map(([k,title])=>{
      const mode=ruleMode(k,c);
      const pair=k==="names"&&protectsNames(c)||k==="words"&&c.words.length;
      const decision=k==="raid"&&g.protection?"Active":k==="spam"?
        (Number(!!c.coordinated)+Object.keys(spamRules).filter(r=>postChecks(r,c).length).length)+" of 4 on":pair?summary(k,c):"";
      const description=pair?matchActions(c,k==="names").summary.replace(" / ","<br>"):summary(k,c);
      return `<button class="row" data-action="editRule" data-key="${k}">
        <span class="pict">${icon(visuals[k])}</span><span class="rowtext"><strong>${title}</strong><small>${description}</small></span>
        ${decision?'<span class="decision">'+decision+'</span>':mode?'<span class="decision '+(automatic(mode.action)?"remove":"")+'">'+mode.title+'</span>':""}${icon("right")}</button>`;
    }).join("");
    $("list").innerHTML=`<div class="toolhead"><span>${demo()?"This group only":(g.live?"Live":"Preview")+" · "+roleName(g.role)}</span><div class="ruleButtons">${button("ruleTools","Presets & copy","",gid)}${button("testRules",icon("test")+"Test rules","",gid)}</div></div>
      ${state.policies[gid].nameError?'<div class="note warn">'+esc(state.policies[gid].nameError)+'</div>':""}
      <div class="sheet">${rows}</div>
      <details class="more"><summary>What will Vena do?</summary>${explainRules(c)}</details>`;
  }else{
    if(roster?.gid!==gid) {
      $("list").innerHTML='<div class="empty">Loading members…</div>';
      loadRoster(gid);return;
    }
    const arrivals=waits.map(w=>w.mid).join(",");
    if(arrivals!==roster.arrivals&&waits.some(w=>!roster.items.some(m=>m.mid===w.mid))){
      roster.arrivals=arrivals;
      loadRoster(gid);
    }
    const search=$("search")?.value||"",focus=document.activeElement===$("search");
    $("list").innerHTML=`<div class="toolhead"><input type="search" placeholder="Find a member" aria-label="Find a member" id="search">
      ${state.requires?.profile?button("groupSection","Manage","",gid).replace("<button",'<button data-section="people"'):""}
      ${button("refreshMembers","Refresh","",gid)}</div><div id="people"></div>`;
    $("search").value=search;
    $("search").oninput=renderPeople;
    if(focus)$("search").focus();
    renderPeople();
  }
}
function expiry(until,renameBlock=false) {
  if(renameBlock)return "Blocked until renamed";
  if(until===0)return "Permanent ban";
  if(until*1000<Date.now())return "Unblock due";
  const minutes=Math.ceil((until*1000-Date.now())/60000);
  const left=minutes<60?minutes+"m":minutes<1440?Math.floor(minutes/60)+"h "+minutes%60+"m":Math.floor(minutes/1440)+"d "+Math.floor(minutes%1440/60)+"h";
  return "Ban · "+left+" left · "+new Date(until*1000).toLocaleString([],{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
}
const postingWait=(gid,m)=>state.waiting?.find(w=>w.gid===gid&&w.mid===m.mid&&w.identity===m.identity);
const canRelease=w=>w&&["observer","filter"].includes(w.status)&&isLive(w.gid)&&!roleProblem(findGroup(w.gid),"role");
function waitLabel(w){
  if(w.status==="check"||w.status==="pending")return "Check Observer role";
  if(!isLive(w.gid))return "Posting wait · Live is off";
  const minutes=Math.ceil((w.deadline-Date.now()/1000)/60);
  if(minutes<=0)return "Checking posting access…";
  return (w.status==="filter"?"Filtering posts for ":"Can post in ")+minutes+" min";
}
function renderPeople(){
  const filter=$("search").value.toLowerCase();
  const people=roster.items.filter(m=>m.name.toLowerCase().includes(filter)).map(m=>({...m,...stats(roster.gid,m.mid),name:m.name,wait:postingWait(roster.gid,m)}));
  people.sort((a,b)=>Number(b.until!==null)-Number(a.until!==null)||b.strikes-a.strikes||a.name.localeCompare(b.name));
  const rows=people.map(m=>`<button class="row" data-action="member" data-id="${m.mid}">
    <span class="avatar initial">${esc(Array.from(m.name)[0]||"?")}</span>
    <span class="rowtext"><strong>${nameOf(m.name)}</strong><small>${m.wait?waitLabel(m.wait):plural(m.strikes,"strike")+" · "+plural(m.warnings,"warning")}${m.trusted?" · Trusted":""}</small></span>
    ${m.until!==null||m.external?'<span class="decision remove">'+(m.external?"Blocked in SimpleX":expiry(m.until,m.renameBlock))+'</span>':""}${icon("right")}</button>`).join("");
  $("people").innerHTML=rows?'<div class="sheet">'+rows+'</div>':'<div class="empty">'+(filter?"No matches":"No regular members")+'</div>';
}
async function loadRoster(gid,mid=null){
  const request=++requestNumber;
  try{
    const items=await query("roster",gid);
    if(request!==requestNumber||!joinedGroups().some(g=>g.id===gid))return;
    if(mid!==null&&modal.open)return;
    roster={gid,items,version:request,arrivals:(state.waiting||[]).filter(w=>w.gid===gid).map(w=>w.mid).join(",")};
    if(mid!==null)memberPanel(gid,mid);
    else if(tab==="members"&&toolGroup===String(gid))renderTools();
  }catch(e){
    if(request!==requestNumber)return;
    showProblem(e.message);
    if(tab==="members")$("list").innerHTML=button("refreshMembers","Retry","",gid);
  }
}
function field(label,control){
  return `<label class="field"><span>${label}</span>${control}</label>`;
}
function number(key,val,min,max,label){
  return `<input aria-label="${label}" id="f-${key}" type="number" value="${val}" min="${min}" max="${max}" required>`;
}
function choice(key,value,list){
  return `<select id="f-${key}">${Object.entries(list).map(([v,label])=>`<option value="${v}" ${String(value)===v?"selected":""}>${label}</option>`).join("")}</select>`;
}
function check(key,label,checked){
  return `<label class="tick"><input id="f-${key}" type="checkbox" ${checked?"checked":""}>${label}</label>`;
}
function spamPanel(c){
  const sections=Object.entries(spamRules).map(([key,{title,count,time,info}])=>{
    const speed=key==="rate";
    const actions=postFields[key].map(k=>field(key==="flood"?(k==="flood"?"Links":"Text"):"Action",
      choice(k,speed&&!c.limit?"off":c[k],postActions))).join("");
    const amount=field(speed?"Allow up to":"Trigger at",number(count,c[count]||(speed?10:0),
      speed?1:2,speed?200:20,title+" messages"));
    const seconds=field("In seconds",number(time,c[time],1,300,title+" seconds"));
    return `<details name="spam" class="spamRule" id="spam-${key}">
      <summary><span><strong>${title}</strong><small id="summary-${key}"></small></span>${icon("right")}</summary>
      <div class="spamOptions"><p>${info}</p>${actions}
        <div class="split">${amount}${seconds}</div>
        ${field("Block duration",choice(key+"_block_for",c[key+"_block_for"],blockOptions))}
      </div></details>`;
  });
  sections.push(`<details name="spam" class="spamRule" id="spam-coordinated">
    <summary><span><strong>Coordinated spam</strong><small id="summary-coordinated"></small></span>${icon("right")}</summary>
    <div class="spamOptions">${check("coordinated","Send to review",c.coordinated)}
      <p>3 different members post the same or similar message in 1 minute. Only the latest post goes to review.</p></div></details>`);
  return '<p>One action per post. The strongest wins.</p>'+
    '<div class="sheet">'+sections.join("")+'</div><p id="actionHint"></p>';
}
function updateSpam(){
  const actions=[];
  $("summary-coordinated").textContent=$("f-coordinated").checked?"3 members in 1 min · Review":"Off";
  for(const [key,{count,time}] of Object.entries(spamRules)){
    const values=postFields[key].map(k=>$("f-"+k).value);
    const active=values.some(v=>v!=="off");
    actions.push(...values);
    const countInput=$("f-"+count),timeInput=$("f-"+time);
    countInput.disabled=timeInput.disabled=!active;
    countInput.closest(".split").hidden=!active;
    $("f-"+key+"_block_for").parentElement.hidden=!values.includes("remove_block");
    const countText=(key==="rate"?"Over ":"")+(countInput.value||"…")+" in "+(timeInput.value||"…")+"s";
    const result=key==="flood"&&values[0]!==values[1]?
      "Links · "+postActions[values[0]]+" / Text · "+postActions[values[1]]:postActions[values[0]];
    const custom=edit.config.escalate&&postFields[key].some((setting,i)=>{
      const box=$($("f-"+setting).dataset.countId);
      return box?.checked&&["warn","remove"].includes(values[i])&&$("f-custom_"+box.dataset.countRule)?.value==="custom";
    });
    const summary=$("summary-"+key),text=active?countText+" · "+result+(custom?" · Custom":""):"Off";
    if(summary.textContent!==text)summary.textContent=text;
  }
  const notes=[];
  if(actions.some(automatic))notes.push("Moderator · Live only.");
  if(actions.some(a=>a.includes("warn")))notes.push("Warnings are public.");
  if(actions.includes("remove_strike"))notes.push("Strikes are private.");
  if(notes.length>1)notes.push("One warning or strike per member every 30s.");
  const hint=$("actionHint"),text=notes.join(" ");
  hint.hidden=!text;
  if(hint.textContent!==text)hint.textContent=text;
  return actions.some(automatic);
}
function raidStatus(g){
  const r=g.protection;
  if(!r)return "";
  const mins=Math.ceil((r.until-Date.now()/1000)/60);
  if(!g.live&&!demo())return "Protection paused · Resume Live to restore settings";
  if(r.retry)return "Restoring link approval · Retrying";
  const status=[mins>0?"Protection active · "+mins+" min left":"Ending protection"];
  if(r.admission==="unconfirmed")status.push("Check link approval");
  if(r.admission==="manual")status.push("Approval changed manually");
  return status.join(" · ");
}
function raidPanel(c){
  const choices={0:"Normal wait",15:"15 minutes",30:"30 minutes",60:"1 hour",120:"2 hours",1440:"1 day"};
  if(c.raid_wait)choices[c.raid_wait]=waitTime(c.raid_wait);
  return `<div class="raidSettings">
    <div class="raidTop"><strong id="raidStatus"></strong><button type="button" id="raidNow"></button></div>
    ${check("autoRaid","Automatic protection",!!c.raid)}
    <div class="split" id="raidThreshold">${field("Joins",number("raid",c.raid||8,2,200,"Joins"))}
      ${field("In seconds",number("raid_seconds",c.raid_seconds,1,300,"Join window in seconds"))}</div>
    <div class="raidDuring">
      ${field("Protect for",choice("raid_minutes",c.raid_minutes,{5:"5 minutes",10:"10 minutes",15:"15 minutes",30:"30 minutes",60:"1 hour",120:"2 hours",1440:"1 day",[c.raid_minutes]:waitTime(c.raid_minutes)}))}
      <ul id="raidSummary"></ul><small>Normal settings return automatically.</small>
    </div>
    <details class="more"><summary>Advanced settings</summary>
      ${field("Posting wait",choice("raid_wait",c.raid_wait,choices))}
      ${check("raid_approval","Require approval for link joins",c.raid_approval)}
      ${check("raid_alerts","Private alerts at start and end",c.raid_alerts)}
    </details><small id="raidHint"></small>
  </div>`;
}
function updateRaid(gid,c){
  const g=findGroup(gid),active=g.protection,button=$("raidNow");
  const auto=$("f-autoRaid").checked;
  $("raidThreshold").hidden=$("f-raid").disabled=$("f-raid_seconds").disabled=!auto;
  const plan={...c,raid:auto?Number($("f-raid").value):0,raid_approval:$("f-raid_approval").checked,
    raid_wait:Number($("f-raid_wait").value)};
  const draft=Array.from($("panel").querySelectorAll(".raidSettings [id^='f-']")).some(el=>
    el.type==="checkbox"?el.checked!==el.defaultChecked:el.tagName==="SELECT"?
      el.value!==String(c[el.id.slice(2)]):!el.disabled&&el.value!==el.defaultValue);
  const problem=roleProblem(g,protectionRole(plan));
  const canAct=demo()||g.live;
  $("raidStatus").textContent=active?raidStatus(g):"";
  button.textContent=active?"End now":"Activate now";
  button.disabled=!canAct||draft||(!active&&!!problem);
  const hints=[];
  if(!canAct)hints.push("Enable Live to activate protection.");
  const promises=[];
  if(plan.raid_approval)promises.push("Require approval for link joins");
  if(plan.raid_wait>c.wait_minutes)promises.push("Extend the posting wait to "+waitTime(plan.raid_wait));
  if($("f-raid_alerts").checked)promises.push("Send private alerts at start and end");
  if(!promises.length)promises.push("Record the raid in Activity only");
  const summary=promises.map(t=>"<li>"+t+"</li>").join("");
  if($("raidSummary").innerHTML!==summary)$("raidSummary").innerHTML=summary;
  $("panel").querySelector(".raidSettings").classList.toggle("activeRaid",!!active);
  $("panel").querySelector(".end").hidden=!!active;
  if(active)button.disabled=!canAct;
  if(draft)hints.push("Save before using manual controls.");
  if(!auto&&problem)hints.push(problem);
  if($("f-raid_alerts").checked&&!state.recipient&&!demo())hints.push("Choose a private alert contact in Settings.");
  if(plan.raid_wait&&plan.raid_wait<=c.wait_minutes)hints.push("The longer normal wait still applies.");
  $("raidHint").textContent=hints.join(" ");
  button.onclick=()=>{
    const start=!active,op=start?"raidStart":"raidEnd";
    const desc=start?raidPlan(c):"Resume normal posting waits. Keep manual changes to link approval.";
    const revision=edit.revision;
    dialog(start?"Activate protection?":"End protection?",`<div class="place">${nameOf(roomLabel(gid))}</div>
      <p>${esc(desc)}</p><div class="end">${cancel}<button class="primary" id="confirmRaid">${start?"Activate":"End protection"}</button></div>`);
    $("confirmRaid").onclick=()=>send(op,gid,start?"Protection active":"Protection ended",true,{revision,started:active?.started});
  };
  return plan;
}
const stepChoices={warn:"Warn publicly",strike:"Private strike",ban_300:"Block for 5 minutes",
  ban_3600:"Block for 1 hour",ban_86400:"Block for 1 day",ban_604800:"Block for 7 days"};
const outcomeName=step=>step==="kick"?"Remove member":stepChoices[step];
const customSteps=(c,key)=>c.escalation_mode==="per_rule"&&c.escalation_custom?.[key];
const stepsFor=(c,key)=>customSteps(c,key)||c.escalation_steps;
function stepAt(c,n,key){
  const steps=stepsFor(c,key),step=steps[Math.min(2,n)];
  return step==="repeat"?steps[1]:step;
}
const stepSummary=(c,key)=>stepsFor(c,key).map(s=>s==="repeat"?"Repeat second":outcomeName(s)).join(" → ");
const escalationModes={shared:"Shared",per_rule:"Per rule"};
const modeLabel=c=>escalationModes[c.escalation_mode]||"Shared";
const dayLabel=n=>n?plural(n,"day"):"Never";
const gapLabel=n=>n%60===0?plural(n/60,"minute"):plural(n,"second");
function escalationSummary(c){
  const custom=customRules(c);
  return "Escalation · "+modeLabel(c)+" · "+(custom.length?"Default · ":"")+stepSummary(c)+". One offense per "+gapLabel(c.offense_seconds)+". "+
    (c.offense_days?"Each expires after "+dayLabel(c.offense_days)+".":"Offenses stay until reset.")+
    custom.map(key=>"\n"+state.stepLabels[key]+" · "+stepSummary(c,key)).join("");
}
function countsForStep(c,key,action=c[state.stepFields[key]]){
  return action==="warn"?c.escalation_warn.includes(key):action==="remove"&&!c.escalation_skip.includes(key);
}
function countedRules(c){
  if(!c.escalate||!state.stepFields)return [];
  const keys=[...Object.keys(postFields),"new"].flatMap(key=>postChecks(key,c).map(x=>x.source));
  if(c.words.length)keys.push("words","disguised");
  return keys.filter(key=>countsForStep(c,key));
}
const hasKickStep=c=>countedRules(c).some(key=>stepsFor(c,key).includes("kick"));
const customRules=c=>countedRules(c).filter(key=>customSteps(c,key));
function stepFields(steps,prefix="step"){
  return steps.map((step,i)=>field(["First offense","Second","Third and later"][i],
    choice(prefix+i,step,i===2?{repeat:"Repeat second",...stepChoices,kick:"Remove member"}:stepChoices))).join("");
}
const readSteps=(prefix="step")=>[0,1,2].map(i=>$("f-"+prefix+i).value);
function stepEditor(c,key){
  const custom=c.escalation_custom?.[key];
  return `<div id="editor-${key}" class="ruleSteps" data-step-rule="${key}" role="group"
    aria-label="${esc(state.stepLabels[key])} escalation" hidden>
    <div class="stepRows">${field("Escalation",choice("custom_"+key,custom?"custom":"default",
      {default:"Use group defaults",custom:"Custom"}))}</div>
    <div id="penalties-${key}" class="stepRows" hidden>${stepFields(custom||c.escalation_steps,key+"_step")}</div>
  </div>`;
}
function setupStepEditors(c){
  for(const el of $("panel").querySelectorAll("[data-step-rule]")){
    const key=el.dataset.stepRule,button=$("tune-"+key),choice=$("f-custom_"+key);
    if(button)button.onclick=()=>{
      el.hidden=!el.hidden;
      button.setAttribute("aria-expanded",String(!el.hidden));
    };
    // A new custom schedule starts from the defaults currently shown, including unsaved edits.
    if(button&&!c.escalation_custom?.[key])choice.onchange=()=>{
      if(choice.value!=="custom")return;
      readSteps().forEach((step,i)=>$("f-"+key+"_step"+i).value=step);
      choice.onchange=null;
    };
  }
}
function updateStepEditors(c){
  for(const el of $("panel").querySelectorAll("[data-step-rule]")){
    const key=el.dataset.stepRule,button=$("tune-"+key),box=$("count-"+key);
    const active=c.escalation_mode==="per_rule"&&box.checked&&!box.disabled;
    const custom=$("f-custom_"+key).value==="custom";
    if(button){
      button.hidden=!active;
      const label=custom?"Custom":"Steps";
      if(button.firstChild.textContent!==label)button.firstChild.textContent=label;
      button.classList.toggle("custom",custom);
    }
    el.hidden=!active||!!button&&button.getAttribute("aria-expanded")!=="true";
    $("penalties-"+key).hidden=!custom;
  }
}
function countDraft(c){
  const skip=new Set(c.escalation_skip),warn=new Set(c.escalation_warn);
  const custom={...c.escalation_custom};
  for(const el of $("panel").querySelectorAll("[data-count-rule]:enabled")){
    const key=el.dataset.countRule;
    if(el.dataset.mode==="warn"){
      if(el.checked)warn.add(key);else warn.delete(key);
    }else if(el.checked)skip.delete(key);else skip.add(key);
    const choice=$("f-custom_"+key);
    if(choice&&el.checked&&c.escalation_mode==="per_rule"){
      if(choice.value==="custom")custom[key]=readSteps(key+"_step");
      else delete custom[key];
    }
  }
  return {escalation_skip:[...skip],escalation_warn:[...warn],escalation_custom:custom};
}
function countControl(key,label,mode,checked){
  return `<label class="tick countRule"><input type="checkbox" data-count-rule="${key}" data-mode="${mode}"
    id="count-${key}" ${checked?"checked":""}>${esc(label)}</label>`;
}
function addCountControls(c){
  for(const [key,setting] of Object.entries(state.stepFields)){
    const select=$("f-"+setting);
    if(!select)continue;
    const field=select.closest(".field");
    const below=field.closest(".linkRule")?.querySelector("small")||field;
    below.insertAdjacentHTML("afterend",countControl(key,"Count toward escalation",select.value,countsForStep(c,key,select.value)));
    const box=$("count-"+key);
    select.dataset.countId=box.id;
    const choices={warn:countsForStep(c,key,"warn"),remove:countsForStep(c,key,"remove")};
    box.onchange=()=>{choices[box.dataset.mode]=box.checked};
    select.addEventListener("change",()=>{
      box.dataset.mode=select.value;
      box.checked=choices[select.value]||false;
    });
    box.setAttribute("aria-label",field.querySelector("span").textContent+" · Count toward escalation");
    if(field.parentElement.classList.contains("matchFields")){
      const column=document.createElement("div");
      field.before(column);
      column.append(field,box.parentElement);
    }
    if(c.escalation_mode==="per_rule")box.parentElement.insertAdjacentHTML("afterend",stepEditor(c,key));
  }
}
function updateCountControls(c){
  let eligible=false;
  const warnings=[];
  for(const box of $("panel").querySelectorAll("[data-count-rule]")){
    const key=box.dataset.countRule,select=$("f-"+state.stepFields[key]),mode=select.value;
    const active=(mode==="warn"||mode==="remove")&&
      (!["words","disguised"].includes(key)||c.words.length)&&
      (key!=="site"||$("f-only").checked||$("f-blocked").value.trim())&&
      (key!=="file"||$("f-max_mb").valueAsNumber>0||$("f-extensions").value.trim());
    eligible||=!!active;
    box.parentElement.hidden=box.disabled=!active||!c.escalate;
    if(!box.disabled&&box.checked&&mode==="warn")warnings.push(key);
  }
  const policy={...c,...countDraft(c)};
  updateStepEditors(policy);
  const kick=countedRules(policy).some(key=>$("count-"+key)&&stepsFor(policy,key).includes("kick"));
  if(kick)$("actionHint").textContent=$("actionHint").textContent.replace("Moderator ·","Admin ·");
  const note=$("countHint");
  note.hidden=!kick&&!warnings.length&&(c.escalate||!eligible);
  const sequences=new Set(warnings.map(key=>stepSummary(policy,key)));
  const showSteps=warnings.length&&sequences.size===1&&!warnings.some(key=>customSteps(policy,key));
  note.textContent=kick?"Third offense can remove the member. Admin required.":warnings.length?
    "Warn keeps the message."+(showSteps?" "+[...sequences][0]:""):"Turn on Escalation to count repeat offenses.";
  return policy;
}
function offenseProgress(gid,mid){
  const {config:c,stepRules}=state.policies[gid],person=stats(gid,mid),n=person.steps||0;
  const active=Object.keys(stepRules||{}).filter(k=>countsForStep(c,k));
  const enabled=c.escalate&&active.length>0;
  if(!enabled&&!n)return "";
  if(enabled&&c.escalation_mode==="per_rule"){
    const counts=person.ruleSteps||{};
    const lines=Object.entries(counts).map(([key,total])=>{
      const next=active.includes(key)?"Next → "+outcomeName(stepAt(c,total,key)):"Paused";
      return state.stepLabels[key]+" · "+plural(total,"offense")+" · "+next;
    });
    const old=n-Object.values(counts).reduce((sum,x)=>sum+x,0);
    if(old)lines.push(plural(old,"older offense")+" · Shared only");
    const first=active.filter(k=>!counts[k]);
    for(const key of first.filter(k=>customSteps(c,k)))
      lines.push(state.stepLabels[key]+" · First → "+outcomeName(stepAt(c,0,key)));
    if(first.some(k=>!customSteps(c,k)))lines.push((lines.length?"Other rules":"Each rule")+" · First → "+outcomeName(stepAt(c,0)));
    return "<p>"+lines.map(esc).join("<br>")+"</p>";
  }
  const next=enabled?"Next → "+outcomeName(stepAt(c,n)):c.escalate?"No rules count":"Escalation off";
  return "<p>"+esc(plural(n,"offense")+" · "+next)+"</p>";
}
function disciplinePanel(gid,c){
  const rules=Object.fromEntries(Object.entries(state.policies[gid].stepRules).map(([key,label])=>
    [key,label+" · "+postActions[c[state.stepFields[key]]]]));
  const days={0:"Never",1:"1 day",3:"3 days",7:"7 days",14:"14 days",30:"30 days",60:"60 days",90:"90 days",365:"1 year"};
  const gap={30:"30 seconds",60:"1 minute",120:"2 minutes",300:"5 minutes",600:"10 minutes",1800:"30 minutes",3600:"1 hour"};
  const sources=Object.entries(rules).map(([k,label])=>`<div class="countRow">
    ${countControl(k,label,c[state.stepFields[k]],countsForStep(c,k))}
    <button type="button" id="tune-${k}" class="plain tune" aria-controls="editor-${k}"
      aria-label="Edit ${esc(state.stepLabels[k])} steps" aria-expanded="false" hidden>Steps${icon("down")}</button>
    </div>${stepEditor(c,k)}`).join("");
  const empty="<p>Set a rule to Warn or Remove first.</p>";
  const scenarios={separate:"3 separate offenses",burst:"10 posts in 5 seconds",daily:"Once a day for 3 days",mixed:"Two different rules"};
  return `<div class="discipline">
    ${check("escalate","Escalate repeat offenses",c.escalate)}
    <div id="steps">
      <div class="stepRows">${field("Count offenses",choice("escalation_mode",c.escalation_mode,escalationModes))}</div>
      <p id="modeExample"></p>
      <div class="stepRows">${stepFields(c.escalation_steps)}</div>
      <p class="note warn" id="kickHint" hidden>Admin required. Removes the member from the group. Past messages stay.</p>
      <div class="stepRows">
        ${field("Forget each offense after",choice("offense_days",c.offense_days,{...days,[c.offense_days]:dayLabel(c.offense_days)}))}
        ${field("Count once every",choice("offense_seconds",c.offense_seconds,{...gap,[c.offense_seconds]:gapLabel(c.offense_seconds)}))}
      </div>
      <p id="burstExample"></p>
      <details class="more stepMore"><summary id="whichCount"></summary>
        ${sources?"<p>Warn keeps the message. Remove deletes it.</p>"+sources:empty}</details>
    </div>
    <details class="more stepMore" id="trySteps"><summary>Test escalation</summary>
      <p>Start with no offenses. Nothing is sent or saved.</p>
      ${sources?field("Rule",choice("testRule",Object.keys(rules).find(k=>countsForStep(c,k)),rules))+
        field("Scenario",choice("scenario","separate",scenarios))+
        field("Second rule",choice("testOther","",rules))+
        '<button class="wide" type="button" id="simulateSteps">Run test</button><div class="note" role="status" id="stepResult" hidden></div>':
        empty}
    </details>
    <details class="more stepMore" id="records"><summary>Warnings &amp; strikes · <span id="recordTime"></span></summary>
      ${field("Expire each record after",choice("expire_days",c.expire_days,{...days,[c.expire_days]:dayLabel(c.expire_days)}))}
      <p>Applies to existing counts too. Offenses and posting blocks stay separate.</p>
    </details>
  </div>`;
}
function disciplineDraft(c){
  const mode=$("f-escalation_mode").value;
  return {escalation_mode:mode,escalation_steps:readSteps(),...countDraft({...c,escalation_mode:mode}),
    offense_days:Number($("f-offense_days").value),offense_seconds:Number($("f-offense_seconds").value)};
}
function updateDiscipline(c){
  const policy={...c,...disciplineDraft(c),escalate:$("f-escalate").checked};
  updateStepEditors(policy);
  const count=$("steps").querySelectorAll("input:checked").length;
  $("steps").hidden=!policy.escalate;
  $("modeExample").textContent=policy.escalation_mode==="per_rule"?
    "Each rule counts separately. Change its steps under Rules that count.":"All selected rules share one count per member.";
  $("kickHint").hidden=!hasKickStep(policy);
  const custom=customRules(policy).length;
  $("whichCount").textContent="Rules that count · "+count+(custom?" · "+custom+" custom":"");
  $("burstExample").textContent="One cooldown per member across all rules.";
  if($("f-testOther")){
    const first=$("f-testRule").value,other=$("f-testOther"),scenario=$("f-scenario");
    const available=[...other.options].filter(o=>o.value!==first&&countsForStep(policy,o.value));
    const mixed=scenario.querySelector('[value="mixed"]');
    mixed.disabled=mixed.hidden=!available.length||!countsForStep(policy,first);
    if(mixed.disabled&&scenario.value==="mixed")scenario.value="separate";
    other.parentElement.hidden=scenario.value!=="mixed";
    for(const option of other.options)option.hidden=option.disabled=!available.includes(option);
    if(available.length&&!available.includes(other.selectedOptions[0]))other.value=available[0].value;
  }
  const days=Number($("f-expire_days").value);
  $("recordTime").textContent=days?dayLabel(days):"Keep forever";
  return policy;
}
async function simulateSteps(){
  const {gid,config,revision}=edit,output=$("stepResult");
  const source=$("f-testRule").value,scenario=$("f-scenario").value,draft=disciplineDraft(config);
  const other=scenario==="mixed"?$("f-testOther").value:null;
  const current=edit;
  output.hidden=false;
  output.textContent="Testing…";
  try{
    const result=await query("testEscalation",gid,{source,other,scenario,draft,revision});
    if(edit!==current||output.hidden)return;
    if(other&&!result.excluded){
      output.textContent=modeLabel(draft)+" · After cooldown\n"+result.effects.map((step,i)=>
        state.stepLabels[i?other:source]+" → "+outcomeName(step)).join("\n");
      return;
    }
    const plan=result.effects.map(outcomeName).join(" → ");
    const warn=config[state.stepFields[source]]==="warn";
    output.textContent=result.excluded?(warn?"Warn only":"Remove only")+" · No offenses":
      ($("f-escalate").checked?"":"If enabled · ")+(warn?"Messages stay":"Messages removed")+" · "+
      plural(result.effects.length,"offense")+" · "+plan;
  }catch(e){output.textContent=e.message;}
}
function editPanel(gid,key){
  const {config:c,revision}=state.policies[gid],live=isLive(gid);
  if(!state.stepFields||!c.escalation_custom)return showProblem("Restart Vena and refresh to load the new rules.");
  edit={gid,key,config:c,revision,live};
  const area=(k,title,hint)=>field(title,`<textarea id="f-${k}" rows="3" placeholder="${hint}" dir="auto">${esc(c[k].join("\n"))}</textarea>`);
  const select=(k,title="When matched",options=postActions)=>field(title,choice(k,c[k],options));
  const matches=(names)=>{
    const options=names?nameActions:postActions;
    const times=names?{...blockOptions,"-1":"Until renamed"}:blockOptions;
    return '<div class="matchFields">'+select(names?"name_action":"words_action","Exact match",options)+
      select(names?"name_disguises":"word_disguises","Disguised spelling",options)+'</div>'+
      '<div class="matchFields" id="timing">'+
      (names?select("name_grace","Time to rename",{300:"5 minutes",600:"10 minutes",900:"15 minutes",1800:"30 minutes",3600:"1 hour"}):"")+
      select(names?"name_block_for":"word_block_for","Block duration",times)+'</div>'+
      '<p id="actionHint"></p>';
  };
  let html="";
  if(key==="names"){
    const allowed=state.policies[gid].nameExceptions||[];
    html=check("protect_staff","Protect staff names",c.protect_staff)+
      "<p>Owners, admins and moderators are exempt.</p>"+
      area("reserved_names","Reserved names · one per line","Admin\nSupport")+
      matches(true)+
      (allowed.length?'<details class="more"><summary>Allowed names ('+allowed.length+')</summary>'+
        allowed.map(e=>'<div class="pair"><div>'+nameOf(e.name)+' <span>#'+e.mid+'</span></div>'+
          button("revokeName","Revoke","",e.id)+'</div>').join("")+'</details>':"");
  }
  if(key==="words")html=area("words","One word or phrase per line","free gift")+'<p>Whole words. Ignores case.</p>'+
    matches(false);
  if(key==="sites"){
    const linkRow=(k,title,help)=>'<div class="linkRule">'+
      field(title,choice(k,c[k]??"off",postActions))+'<small>'+help+'</small></div>';
    html=linkRow("links_action","All links","Any link except allowed domains.")+
      linkRow("lure_action","Suspicious links","Links with common scam phrases.")+
      '<details class="more domainList"><summary><span>Blocked domains<small id="blockedCount"></small></span></summary>'+
      area("blocked","One per line · Includes subdomains","spam.example")+select("sites_action","Action")+
      check("only","Also restrict sites outside the allowed list",c.only)+'</details>'+
      '<details class="more domainList"><summary><span>Allowed domains<small id="allowedCount"></small></span></summary>'+
      '<p>Skip link checks for these sites. Other rules still apply.</p>'+
      area("allowed","One per line · Includes subdomains","example.com")+'</details>';
  }
  if(key==="spam")html=spamPanel(c);
  if(key==="new"){
    const minutes=c.wait_minutes||10,scale=waitScale(minutes);
    const legacy=postChecks(key,c)[0];
    html=(legacy?'<p>Saving replaces the old rule for '+esc(legacy.label)+'.</p>':"")+
      field("When can new members post?",choice("postWhen",c.wait_minutes?"wait":"now",
        {now:"Immediately",wait:"After a waiting period"}))+
      '<div id="postDelay"><div class="split">'+field("Wait",number("delay",minutes/scale,1,43200/scale,"Wait"))+
        field("Unit",choice("unit",scale,{1:"Minutes",60:"Hours",1440:"Days"}))+
      '</div><p>New members can only read while they wait. Normal rules apply afterward.</p>'+
      '<div class="place">Requires Admin · Live only</div></div>';
    if(state.waiting?.some(w=>w.gid===gid))html+="<p>Existing waits keep their end time.</p>";
  }
  if(key==="media")html=select("images","Images")+select("files","Other files, video & voice")+
    '<details class="more"'+(c.extensions.length||c.max_mb?' open':'')+'><summary>File type & size limits</summary>'+
    '<div class="split">'+field("File types",`<input id="f-extensions" value="${esc(c.extensions.join(", "))}" placeholder="exe, zip">`)+
    field("Max size (MB)",number("max_mb",c.max_mb,0,10240,"Max size in MB"))+'</div>'+
    '<p>0 means no size limit.</p>'+select("file_action","Listed type or oversize")+'</details>';
  if(key==="raid")html=raidPanel(c);
  if(key==="discipline")html=disciplinePanel(gid,c);
  if(postFields[key])html+='<div id="timing" hidden>'+select(key+"_block_for","Block duration",blockOptions)+
    '</div><p id="actionHint"></p>';
  if(["words","sites","spam","media"].includes(key))html+='<p class="note" id="countHint" hidden></p>';
  dialog(headings[key],`<div class="place">${nameOf(roomLabel(gid))} · ${live?"Live":demo()?"Demo":"Preview"}</div>
    <div class="fields">${html}</div>
    <div id="ruleAccess" role="status" hidden></div>
    <div class="end">${cancel}${button("saveRules",live?"Apply live":"Save","primary")}</div>`);
  if(key==="discipline"&&$("simulateSteps")){
    $("simulateSteps").onclick=simulateSteps;
    $("panel").querySelector(".discipline").onchange=()=>{$("stepResult").hidden=true};
  }
  if($("countHint"))addCountControls(c);
  setupStepEditors(c);
  $("panel").querySelector(".fields").addEventListener("change",ruleAccess);
  if(key==="spam"||key==="raid")$("panel").querySelector(".fields").addEventListener("input",ruleAccess);
  if(key==="sites")$("f-allowed").oninput=$("f-blocked").oninput=ruleAccess;
  if(key==="words")$("f-words").oninput=ruleAccess;
  if(key==="names")$("f-reserved_names").oninput=ruleAccess;
  if(key==="media")$("f-extensions").oninput=$("f-max_mb").oninput=ruleAccess;
  ruleAccess();
}
function ruleAccess(){
  const hint=$("ruleAccess");
  if(!hint||!edit||!modal.open)return;
  const key=edit.key,names=key==="names",words=key==="words";
  let policy=names?{...edit.config,protect_staff:$("f-protect_staff").checked,
    reserved_names:$("f-reserved_names").value.trim(),name_action:$("f-name_action").value,
    name_disguises:$("f-name_disguises").value}:edit.config;
  let act=false;
  if(key==="raid"){
    policy=updateRaid(edit.gid,policy);
    act=!!policy.raid;
  }else if(key==="spam"){
    act=updateSpam();
  }else if(key==="new"){
    act=$("f-postWhen").value==="wait";
    $("postDelay").hidden=$("f-delay").disabled=$("f-unit").disabled=!act;
    $("f-delay").max=43200/Number($("f-unit").value);
  }else if(key==="discipline"){
    policy=updateDiscipline(policy);
    act=policy.escalate;
  }else{
    const fields=postFields[key]||(names?["name_action","name_disguises"]:["words_action","word_disguises"]);
    const controls=fields.map(k=>$("f-"+k)),values=controls.map(el=>el.value);
    if(key==="sites"){
      const count=k=>new Set($("f-"+k).value.toLowerCase().split("\n").map(s=>s.trim()).filter(Boolean)).size;
      const allowed=count("allowed"),blocked=count("blocked"),only=$("f-only");
      // Keep older domain-only policies editable without offering two ways to restrict every link.
      only.parentElement.hidden=!only.checked&&(!allowed||$("f-links_action").value!=="off");
      const active=blocked||only.checked;
      $("allowedCount").textContent=allowed||"None";
      $("blockedCount").textContent=active?(only.checked?"Unlisted too":blocked)+" · "+postActions[$("f-sites_action").value]:"None";
      if(!active)values[fields.indexOf("sites_action")]="off";
    }
    const disabled=names&&!protectsNames(policy);
    if(names)controls.forEach(el=>el.disabled=disabled);
    act=!disabled&&values.some(automatic);
    const timed=values.some(a=>["ban","warn_ban","remove_block"].includes(a));
    $("timing").hidden=disabled||!timed;
    if(names)$("f-name_grace").parentElement.hidden=!values.includes("warn_ban");
    const notes=[];
    if(disabled)notes.push("Protect staff or add a name.");
    else if(act){
      const role=values.includes("kick")?"Admin":"Moderator";
      notes.push(role+(names?" · Live on join or rename.":" · Live only."));
      const warn=values.some((a,i)=>a.includes("warn")&&(a!=="warn"||!policy.escalate||
        !$(controls[i].dataset.countId)?.checked));
      if(warn)notes.push("Warnings are public.");
      if(values.includes("remove_strike"))notes.push("Strikes are private.");
      if(warn||values.includes("remove_strike"))notes.push("One warning or strike per member every 30s.");
      if(values.includes("kick"))notes.push("Past messages stay.");
      if((names||words)&&automatic(values[1]))notes.push("Uncertain matches go to review.");
    }else if(values.includes("review"))notes.push("Review sends matches to the Inbox.");
    if(key==="sites"&&values.filter(a=>a!=="off").length>1)notes.push("The strongest rule wins.");
    $("actionHint").hidden=!notes.length;
    $("actionHint").textContent=notes.join(" ");
  }
  if($("countHint"))policy=updateCountControls(ruleFields(policy));
  if(demo())return;
  const g=findGroup(edit.gid),changed=edit.live!==isLive(edit.gid);
  const required=ruleRole({...policy,wait_minutes:key==="new"?act:policy.wait_minutes});
  const message=changed?"Mode changed. Reopen this rule.":required!=="live"||act?roleProblem(g,required):"";
  const save=$("panel").querySelector('[data-action="saveRules"]');
  hint.hidden=!message;
  hint.className=message?"note warn":"place";
  const text=message;
  if(hint.textContent!==text)hint.textContent=text;
  save.disabled=changed||!!(edit.live&&message);
  save.textContent=edit.live?"Apply live":message?"Save for Preview":"Save";
}
function ruleFields(config,validate=false){
  const next={...config};
  for(const el of $("panel").querySelectorAll('[id^="f-"]')){
    if(el.closest(".ruleSteps"))continue;
    if(edit.key==="raid"&&(el.disabled||el.id==="f-autoRaid"))continue;
    if(edit.key==="spam"){
      if(el.disabled)continue;
      if(validate&&!el.validity.valid)el.closest("details").open=true;
    }
    if(validate&&!el.reportValidity())return;
    const key=el.id.slice(2);
    if(edit.key==="new")continue;
    if(Array.isArray(next[key]))next[key]=el.value.split(key==="extensions"?/[\s,]+/:/\n/).map(v=>v.trim()).filter(Boolean);
    else if(typeof next[key]==="number")next[key]=Number(el.value);
    else if(typeof next[key]==="boolean")next[key]=el.checked;
    else next[key]=el.value;
  }
  if(edit.key==="raid"&&!$("f-autoRaid").checked)next.raid=0;
  if(edit.key==="new"){
    next.wait_minutes=$("f-postWhen").value==="wait"?$("f-delay").valueAsNumber*Number($("f-unit").value):0;
    next.hours=0;
    next.new_action="off";
  }
  return next;
}
async function saveRule(){
  const {gid,config,revision,live}=edit;
  if(live!==isLive(gid))return showProblem("Group mode changed. Reopen this rule.");
  const next=edit.key==="discipline"?{...config,...disciplineDraft(config),
    escalate:$("f-escalate").checked,expire_days:Number($("f-expire_days").value)}:ruleFields(config,true);
  if(!next)return;
  if($("countHint"))Object.assign(next,countDraft(config));
  await send("rules",gid,!live&&!demo()&&roleProblem(findGroup(gid))?"Saved in Preview":"Rule saved",live,{config:next,revision});
}
function testPanel(gid){
  dialog("Test rules",`<p>${nameOf(roomLabel(gid))} · Nothing is sent.</p>
    ${field("Check",choice("kind","text",{text:"Text",image:"Image",file:"File",name:"Member name"}))}
    ${field('<span id="sampleLabel">Message</span>','<input id="sample" maxlength="1000" placeholder="Type a sample message">')}
    <div class="split" id="postFields">${field("Copies",number("count",1,1,201,"Copies"))}<div id="fileSize" hidden>${field("Size in MB",number("mb",1,0,20000,"Size in MB"))}</div></div>
    ${check("new","New member",false)}
    ${state.policies[gid].config.similar_action!=="off"?check("variations","Vary the wording slightly",false):""}
    ${state.policies[gid].config.coordinated?check("different","Each copy from a different member",false):""}
    <div id="result" class="note" hidden></div>
    <div class="end">${button("runTest","Test","primary",gid)}</div>`);
  $("f-kind").onchange=()=>{
    const name=$("f-kind").value==="name",attachment=!name&&$("f-kind").value!=="text";
    $("postFields").hidden=$("f-new").parentElement.hidden=name;
    if($("f-different"))$("f-different").parentElement.hidden=attachment||name;
    $("fileSize").hidden=!attachment;
    if($("f-variations"))$("f-variations").parentElement.hidden=attachment||name;
    $("sampleLabel").textContent=name?"Display name":attachment?"File name":"Message";
    $("sample").placeholder=name?"Type a member name":attachment?"photo.jpg":"Type a sample message";
  };
  $("panel").oninput=()=>{if($("result"))$("result").hidden=true};
}
async function runSample(gid) {
  const result=$("result");
  const data={kind:$("f-kind").value,text:$("sample").value,mb:$("f-mb").valueAsNumber,count:$("f-count").valueAsNumber,new:$("f-new").checked,variations:!!$("f-variations")?.checked,different:$("f-kind").value==="text"&&!!$("f-different")?.checked};
  if(data.kind==="text"&&!data.text.trim())return showProblem("Enter a message.");
  $("problem").hidden=true;
  try{
    const verdict=await query("simulate",gid,data);
    result.innerHTML=verdict.matches?.length>1?ruleDecision(verdict.matches,verdict.action):
      "<strong>"+esc(verdict.action)+"</strong><br>"+esc(verdict.reason);
    result.hidden=false;
  } catch(e){ showProblem(e.message) }
}

function nameReview(r){
  if(!r||r.status!=="pending")return toast("Review changed. Check the inbox.");
  const gid=r.gid,g=findGroup(gid),active=demo()||activeGroup(g);
  const who='<p>'+nameOf(r.author)+' · #'+r.mid+'</p>';
  const line=(action,label,bad=false)=>deskBtn("name-"+action,label+icon("right"),bad?"line bad":"line");
  const live=active&&deskLive(gid);
  pane("Review name",room(gid)+who+'<div class="note">'+esc(r.body)+'</div>'+
    (active?'<div class="sheet">'+(r.memberKey?line("profile","View profile"):"")+line("allow","Allow this name")+
      (live?line("warn","Warn in group")+line("ban","Block posting",true)+
        (deskLive(gid,"kick")?line("kick","Remove member",true):""):"")+'</div>'+
      (live?(deskLive(gid,"kick")?"":"<p>Removing a member requires Admin.</p>"):"<p>Warnings, blocks and removal require Live.</p>"):"<p>Connect to this group first.</p>"));
  wire("name-profile",()=>deskProfile(gid,{id:r.mid,key:r.memberKey},()=>nameReview(r)));
  const info={
    allow:["Allow this name","Only this member can use this spelling without a flag. Other rules still apply.","Name allowed"],
    warn:["Warn in group","Everyone will see a request to choose a different name.","Warning sent"],
    ban:["Block posting","This member stays in the group. Posts stay blocked until you lift the ban in Members.","Posting blocked"],
    kick:["Remove member","Past messages stay. This member will need to rejoin.","Member removed"]
  };
  for(const [action,[title,detail,done]] of Object.entries(info)){
    wire("name-"+action,()=>{
      pane(title+"?",room(gid)+who+"<p>"+detail+"</p>"+deskEnd(deskBtn("confirmName",title,
        ["ban","kick"].includes(action)?"danger solid":"primary")),()=>nameReview(r));
      wire("confirmName",()=>send("nameDecision",r.id,(demo()?"Demo · ":"")+done,true,{action,version:r.revision}));
    });
  }
}

function memberPanel(gid,mid) {
  const m=roster?.gid===gid&&roster.items.find(m=>m.mid===mid);
  if(!m)return showProblem("Member unavailable or protected.");
  const s=stats(gid,mid);
  target={...m,gid,revision:s.revision,mid};
  const g=findGroup(gid),canAct=demo()||(isLive(gid)&&!roleProblem(g));
  const line=(key,text,style="")=>button(key,text+icon("right"),"line "+style);
  const status=m.external?"Blocked in SimpleX":s.until!==null?expiry(s.until,s.renameBlock):"";
  const wait=postingWait(gid,m);
  dialog(m.name,`<div class="place">${nameOf(roomLabel(gid))} · ${demo()?"Demo":canAct?"Live":"Preview"}</div>
    <p>${plural(s.strikes,"strike")} · ${plural(s.warnings,"warning")}</p>
    ${offenseProgress(gid,mid)}
    ${status?'<div class="note warn">'+status+'</div>':""}
    ${wait?'<div class="sheet postingWait"><p id="waitMessage">'+waitLabel(wait)+'</p>'+
      (!status&&canRelease(wait)?'<button id="allowPosting" class="line">Allow posting now'+icon("right")+'</button>':"")+'</div>':""}
    ${roleHint(g,"live")}
    <div class="sheet">
      <button id="openProfile" class="line">Profile & messages${icon("right")}</button>
      ${line("memberHistory","Member history")}${line("memberNote","Private notes")}${line("trust",m.trusted?"Trusted · Edit exceptions":"Trust this member")}
    </div>
    ${canAct?'<div class="sheet memberActions">'+line("warn","Warn in group")+line("strike","Add strike")+
        (s.strikes?line("undo","Undo last strike"):"")+(s.warnings?line("unwarn","Forgive last warning"):"")+
        (s.steps?line("resetSteps","Reset escalation"):"")+(m.external?"":s.until!==null?line("lift","Lift ban"):line("ban","Ban posts","bad"))+"</div>":""}
    ${canAct?"":"<p>Warnings, strikes and bans need Live.</p>"}`);
  $("openProfile").onclick=()=>deskProfile(gid,{id:mid,key:m.identity,name:m.name});
  if($("allowPosting"))$("allowPosting").onclick=()=>send("allowPosting",gid,"Posting allowed",true,
    {mid,identity:m.identity,deadline:wait.deadline});
}
function confirmMember(action){
  const {name,gid,mention}=target;
  const problem=roleProblem(findGroup(gid),action);
  if(problem)return showProblem(problem);
  const [title,description,label]={
    warn:["Warn in group","Everyone in the group can see this.","Send warning"],
    strike:["Add strike?","Private record only. No automatic ban.","Add strike"],
    unwarn:["Forgive warning?","Removes the latest warning from the count. Sent messages and escalation steps stay.","Forgive"],
    resetSteps:["Reset escalation?","Clear this member’s offenses. Active blocks stay in place.","Reset offenses"],
    undo:["Undo last strike?","The strike count will drop by one.","Undo strike"],
    ban:["Ban posts","Hides this member’s posts for everyone. They stay in the group.","Ban posts"],
    lift:["Lift posting ban?","New posts will be visible to the group.","Lift ban"]
  }[action];
  let fields="";
  if(action==="warn"){
    fields=field("Message",'<textarea id="warningText" maxlength="240" rows="2">Please follow the group rules.</textarea>')+
      '<div class="note" id="outgoing"></div>';
  } else if(action==="ban"){
    fields=field("Duration",'<select id="f-length"></select>')+
      '<p>Timed bans end while Vena is Live. If paused, they end when Live resumes.</p>';
  }
  dialog(title,`<div class="place">${nameOf(name)} · ${nameOf(roomLabel(gid))}</div>
    <p>${description}</p>${fields}${demo()?'<p>Demo only.</p>':roleHint(findGroup(gid),action)}
    <div class="end">${cancel}${button("applyMember",label,action==="ban"?"danger solid":"primary")}</div>`);
  target.action=action;
  if(action==="warn"){
    $("warningText").oninput=()=>{$("outgoing").textContent=mention+" "+$("warningText").value.trim()};
    $("warningText").oninput();
  }
  if(action==="ban"){
    for(const n of [300,3600,86400,604800,0]) $("f-length").add(new Option(durations[n],String(n),false,n===3600));
  }
}
async function applyMember(){
  const {action,mid,identity,mention,revision,gid}=target;
  const change={action,mid,identity,mention,revision};
  if(action==="warn")change.reason=$("warningText").value;
  if(action==="ban")change.duration=Number($("f-length").value);
  const ok=await send("member",gid,(demo()?"Demo · ":"")+actions[action],true,change);
  if(ok&&tab==="members")await loadRoster(gid);
}
async function handleTool(action,id,b){
  switch(action){
    case "replies":await openReplies(id);break;
    case "groupSection":await openGroupSection(id,b.dataset.section);break;
    case "raidView":editPanel(id,"raid");break;
    case "editRule":editPanel(Number(toolGroup),b.dataset.key);break;
    case "saveRules":await saveRule();break;
    case "nameReview":nameReview(state.cases.find(r=>r.id===id));break;
    case "revokeName":{
      const gid=edit.gid,e=state.policies[gid].nameExceptions.find(e=>e.id===id);
      if(!e)return showProblem("Exception changed. Reopen this rule.");
      pane("Revoke exception?",room(gid)+'<p>'+nameOf(e.name)+' · #'+e.mid+'</p><p>Check this name again. Any match goes to the Inbox.</p>'+
        deskEnd(deskBtn("revokeYes","Revoke","primary")),()=>editPanel(gid,"names"));
      wire("revokeYes",()=>send("revokeName",gid,"Exception removed",true,{permission:id}));break;
    }
    case "ruleTools":ruleTools(id);break;
    case "testRules":testPanel(id);break;
    case "runTest":await runSample(id);break;
    case "memberHistory":await memberRecords("history");break;
    case "memberNote":await memberRecords("note");break;
    case "trust":await memberRecords("trust");break;
    case "member":memberPanel(Number(toolGroup),id);break;
    case "caseMember":{
      const r=state.cases.find(r=>r.id===id);
      if(!findGroup(r.gid))return toast("Connect to the group first.");
      await loadRoster(r.gid,r.mid);break;
    }
    case "refreshMembers":await loadRoster(id);break;
    case "warn":case "strike":case "undo":case "unwarn":case "resetSteps":case "ban":case "lift":confirmMember(action);break;
    case "applyMember":await applyMember();break;
    case "thumbnail":{
      const image=new Image();
      image.alt="Image preview";
      image.className="thumbnail";
      image.onerror=()=>{b.textContent="Preview unavailable"};
      image.onload=()=>b.replaceWith(image);
      image.src="/api/thumbnail/"+id;
      break;
    }
  }
}
