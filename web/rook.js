// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
const $ = id => document.getElementById(id);
let modal;
let installation;
window.addEventListener("beforeinstallprompt",event=>{
  event.preventDefault();
  installation=event;
  if(document.getElementById("installApp"))$("installApp").hidden=false;
});
window.addEventListener("appinstalled",()=>{
  installation=null;
  if($("installApp"))$("installApp").hidden=true;
});
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});

// Apply the saved choice before the stylesheet paints the first frame.
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const themeKey = "rook.theme";
let themeChoice;
try { themeChoice = localStorage.getItem(themeKey) ?? localStorage.getItem("scout.theme"); } catch { /* Storage may be disabled. */ }
function applyTheme() {
  const dark = themeChoice === "dark" || (themeChoice !== "light" && systemDark.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]').content = dark ? "#20201f" : "#efede8";
  const toggle = $("theme");
  if (toggle) {
    toggle.title = dark ? "Switch to light mode" : "Switch to dark mode";
    toggle.setAttribute("aria-label", toggle.title);
    toggle.innerHTML = icon(dark ? "sun" : "moon");
  }
}
applyTheme();
systemDark.addEventListener("change", applyTheme);
window.addEventListener("storage", event => {
  if (event.key === themeKey || event.key === null) {
    themeChoice = event.newValue;
    applyTheme();
  }
});

const shapes = {
  messages:'<path d="M5 4h14a2 2 0 012 2v10a2 2 0 01-2 2H9l-6 4V6a2 2 0 012-2Z"/><path d="M8 9h8m-8 4h5"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
  moon:'<path d="M20.8 13.4A9 9 0 0 1 10.6 3.2a9 9 0 1 0 10.2 10.2Z"/>',
  settings: '<path d="M9.5 3l.5-1h4l.6 2.3 2 .9 2.2-1.1 2.8 3-1.3 2.3.8 2.2 1.4 1v2.3l-2.5 1-1 1.6.4 2-3.5 2-1.9-1.7h-3.6l-1.7 1.6-3.6-2 .4-2.2-.9-1.7L2 15v-4l2.5-1 .8-1.8-1-2.2L8 3.5l1.5.9z"/><circle cx="12" cy="12" r="3.3"/>',
  down:'<path d="m6 9 6 6 6-6"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  check:'<path d="m5 12 4 4 10-10"/>',
  trash:'<path d="M3 6h18M9 6V3h6v3m-10 0 1 14q0 1 2 1h8q2 0 2-1l1-14M10 10v7m4-7v7"/>',
  group:'<circle cx="9" cy="8" r="3.5"/><path d="M2 20v-1a7 5 0 0 1 14 0v1M16 5a3.5 3.5 0 0 1 0 6.5M18 15q4 1 4 5"/>',
  history:'<path d="M3 4v6h6M3.4 10A9 9 0 1 1 4 16M12 7v5l3 2"/>',
  inbox:'<path d="M3 13 6 4h12l3 9v6q0 1-1 1H4q-1 0-1-1z"/><path d="M3 13h5l2 3h4l2-3h5"/>',
  copy:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V4q0-1-1-1H5q-2 0-2 2v9q0 1 2 1"/>',
  flag:'<path d="M5 22V4q4-3 8 0t7 0v10q-3 3-7 0t-8 0"/>',
  link:'<path d="M9 15l6-6M7 12l-2 2a4 4 0 0 0 6 6l3-3M10 7l3-3a4 4 0 0 1 6 6l-2 2"/>',
  shield:'<path d="M12 2q5 3 9 3v7q0 6-9 10-9-4-9-10V5q4 0 9-3Z"/><path d="m8 12 3 3 5-6"/>',
  plug:'<path d="M9 3v5m6-5v5M5 8h14M7 8v4a5 5 0 0 0 10 0V8m-5 9v4"/>',
  right:'<path d="m9 6 6 6-6 6"/>',
  words:'<path d="M3 19 9 5l6 14M5 15h8m8-5v9m0-7c-5-6-8 7-2 6l2-1"/>',
  rate:'<circle cx="12" cy="14" r="8"/><path d="M10 2h4m-2 0v4m0 8 4-4m2-2 2-2"/>',
  new:'<circle cx="9" cy="8" r="4"/><path d="M2 20a7 6 0 0 1 14 0m3-14v6m-3-3h6"/>',
  media:'<rect x="3" y="3" width="18" height="18" rx="3"/><path d="m3 17 5-5 4 4 4-6 5 6"/><circle cx="9" cy="8" r="1"/>',
  test:'<path d="M8 3h8M10 3v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8"/>',
};
function icon(key) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes[key]}</svg>`;
}
const esc = val => String(val).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const nameOf = val => `<bdi>${esc(val)}</bdi>`;
function button(action, label, cls="", id="") {
  return `<button data-action="${action}" data-id="${id}" class="${cls}">${label}</button>`;
}
let state, tab="pending", group="", busy=false, offline=false, stopped=false, dialogView="", tick, lastRender="";
const openCases = new Set();
const demo = () => state?.mode === "demo";
const isLive = gid => state.groups.some(g => g.id === gid && g.live);
const groupView = (view=tab) => view==="messages"||view==="manage"||view==="rules"||view==="members";
const joinedGroups = () => state.groups.filter(g=>demo()||activeGroup(g));
let roomLabels=new Map(), filterOptions="";
// Customizable selects need a separate text box to truncate long names before the arrow.
const selectLabel='<button><selectedcontent></selectedcontent></button>';
const roomLabel=(gid,fallback)=>roomLabels.get(String(gid))??fallback;

function groupLabels(){
  const rooms=new Map(state.groups.map(g=>[String(g.id),g.name]));
  for(const r of [...state.cases,...state.events]){
    if(!rooms.has(String(r.gid)))rooms.set(String(r.gid),r.room);
  }
  const seen=new Set(["all groups"]),duplicate=new Set();
  for(const name of rooms.values()){
    const key=name.trim().toLowerCase();
    if(seen.has(key))duplicate.add(key);
    seen.add(key);
  }
  for(const [id,name] of rooms){
    if(duplicate.has(name.trim().toLowerCase()))rooms.set(id,`${name} #${id}`);
  }
  return rooms;
}

function openView(view){
  if(view===tab)return;
  if(groupView(view)&&!groupView()){
    // Enter from a specific filter, or open the sole joined group. Never guess among several.
    const choices=joinedGroups();
    resetTools();
    if(group)toolGroup=choices.some(g=>String(g.id)===group)?group:"";
    else if(choices.length===1)toolGroup=String(choices[0].id);
  }else if(!groupView(view))resetTools();
  else requestNumber++;
  tab=view;
  render();
}
const ago = stamp => {
  const mins = Math.floor((Date.now()/1000-stamp)/60);
  if (mins < 1) return "Just now";
  if (mins < 60) return mins+"m ago";
  if (mins < 1440) return Math.floor(mins/60)+"h ago";
  return Math.floor(mins/1440)+"d ago";
};
const demoPortraits = [
'<rect width="48" height="48" fill="#edab76"/><path d="M4 49Q7 35 24 35T44 49" fill="#532d22"/><rect x="13" y="7" width="24" height="32" rx="12" fill="#ffdbaf"/><path d="M12 27Q2 14 13 8T35 6q8 4 2 13l-5-5q-6 5-16 5v8" fill="#44271a"/><circle cx="13" cy="25" r="3" fill="#ffdbaf"/><path d="M26 30q3 3 6-1" stroke="#48271b" stroke-width="1.6" fill="none"/><g fill="#382218"><circle cx="23" cy="23" r="1.5"/><circle cx="33" cy="23" r="1.5"/></g>',
'<rect width="48" height="48" fill="#efb4ab"/><path d="M7 48Q0 6 23 7q22-2 18 41" fill="#50242a"/><circle fill="#50242a" cx="31" cy="9" r="8"/><path d="M6 48q4-12 18-12t19 12" fill="#bf5544"/><rect x="11" y="11" width="23" height="27" rx="11" fill="#d68a63"/><path d="M9 22Q19 20 23 12q4 9 13 10V10H11" fill="#50242a"/><g fill="#482717"><circle cx="16" cy="24" r="1.4"/><circle cx="26" cy="24" r="1.4"/></g><path d="M17 30q3 3 6 0" fill="none" stroke="#50242a" stroke-width="1.5"/><circle cx="34" cy="30" r="2" fill="#ffe49b"/>',
'<rect width="48" height="48" fill="#c1c99a"/><path d="M6 48q4-13 18-13t19 13" fill="#54602c"/><rect x="12" y="9" width="24" height="30" rx="12" fill="#f0c898"/><path d="M11 25Q3 10 13 9q3-8 11-5 7-3 11 3 10 1 3 16l-4-8-6 4-4-5-5 4-3-2Z" fill="#423a27"/><g fill="none" stroke="#423a27" stroke-width="1.7"><circle cx="19" cy="24" r="4"/><circle cx="31" cy="24" r="4"/><path d="M23 24h4M22 32q3 2 6-1"/></g>'];
function avatar(row) {
  const face = demo() && demoPortraits[["Felix","Maya","Jules"].indexOf(row.author)];
  if (face) return `<svg class="avatar" viewBox="0 0 48 48" aria-hidden="true">${face}</svg>`;
  return `<span class="avatar initial" aria-hidden="true">${esc(Array.from(row.author)[0] || "?")}</span>`;
}
// Highlight links for review without turning untrusted messages into clickable links.
function reviewText(text) {
  return String(text).split(/(https?:\/\/[^\s]+)/gi)
    .map((part,i)=>i%2 ? '<span class="url">'+esc(part)+'</span>' : esc(part)).join("");
}
function ruleDecision(matches, action="") {
  const [winner,...others]=matches;
  const title=action||winner.action;
  const top='<div class="ruleWinner"><span>'+esc(winner.rule)+'</span><strong>'+esc(title)+'</strong></div>'+
    '<div dir="auto">'+esc(winner.reason)+'</div>';
  if(!others.length)return top;
  return top+'<div class="alsoMatched">Also matched</div>'+others.map(m=>
    '<div class="ruleMatch"><span>'+esc(m.rule)+'</span><span>'+esc(m.action)+'</span></div>'+
    '<div class="matchReason" dir="auto">'+esc(m.reason)+'</div>').join("");
}
function whyButton(id,matches,label=matches?.length>1?matches.length+" rules":"Why flagged"){
  return `<button class="plain" data-action="details" data-id="${id}" aria-controls="reason-${id}" aria-expanded="${openCases.has(id)}">${label}${icon("down")}</button>`;
}
function burstDetails({posts,effects}){
  const groups=new Map();
  for(const p of posts){
    const key=JSON.stringify([p.status,p.matches]);
    if(!groups.has(key))groups.set(key,{...p,bodies:new Map()});
    const bodies=groups.get(key).bodies;
    bodies.set(p.body,(bodies.get(p.body)||0)+p.copies);
  }
  const rules=Array.from(groups.values(),p=>{
    const texts=Array.from(p.bodies,([body,n])=>'<div dir="auto">'+(n>1?n+' × ':"")+reviewText(body)+'</div>').join("");
    const decision=p.matches.length?ruleDecision(p.matches,"Rule action · "+p.matches[0].action):"";
    return '<div class="burstGroup">'+decision+'<div class="burstPosts">'+texts+'</div></div>';
  }).join("");
  const confirmed=effects.map(e=>esc(actions[e.action]||e.action)+(e.detail?" · "+esc(e.detail):"")).join("\n");
  return rules+(confirmed?'<div class="matchConfirmation">'+confirmed+'</div>':"");
}
function burstCard(r){
  const {total,removed,effects}=r.burst;
  const parts=[total+" messages"+(removed===total?" removed":"")];
  if(removed&&removed<total)parts.push(removed+" removed");
  const labels={warn:"1 warning",strike:"1 strike",ban:"Posting blocked",kick:"Member removed"};
  for(const e of effects)parts.push(labels[e.action]||e.action);
  if(!removed&&!effects.length)parts.push("No new penalty");
  const id=r.burst_id,expanded=openCases.has(id);
  return `<article class="burst">
    <div class="meta">${avatar(r)}
      <div class="by">${button("caseMember",nameOf(r.author)+icon("right"),"name author",r.id)}
        <div class="groupname">${nameOf(roomLabel(r.gid,r.room))}</div></div>
      <time title="${new Date(r.changed*1000).toLocaleString()}">${ago(r.changed)}</time>
    </div>
    <div class="actions"><strong>${esc(parts.join(" · "))}</strong>${whyButton(id,null,"Details")}</div>
    <div class="note" id="reason-${id}" ${expanded?"":"hidden"}>${burstDetails(r.burst)}</div>
  </article>`;
}
function renderCard(r) {
  if(r.burst)return burstCard(r);
  const history = r.status !== "pending";
  const [shape, reason] = {raid:["group","Join surge"],coordinated:["group","Coordinated spam"],similar:["messages","Similar messages"],flood:["copy","Identical links"],repeat:["copy","Identical text"],report:["flag","Member report"],links:["link","All links"],link:["link","Suspicious link"],words:["words","Blocked phrase"],disguised:["words","Disguised word"],site:["link",r.matches?.[0]?.rule==="Unlisted domains"?"Unlisted domain":"Blocked domain"],rate:["rate","Message speed"],wait:["new","Posting wait"],new:["new","New member"],media:["media","Attachment"]}[r.kind] || ["flag","Review"];
  const nameCase=r.kind==="reserved"||r.kind==="lookalike";
  const planned=r.plan||(r.planned?"Remove in Live":"");
  const explanation=!history&&planned?"\n"+(nameCase?"New matches · ":"")+planned:"";
  const selected=history&&r.matches?.length?"Rule action · "+r.matches[0].action:planned;
  const decision=r.matches?.length?ruleDecision(r.matches,selected):esc(r.reason+explanation);
  const confirmation=r.followup?.detail&&r.followup.action!=="ban"?'<div class="matchConfirmation">'+esc(actions[r.followup.action])+' · '+esc(r.followup.detail)+'</div>':"";
  const pendingBlock=r.renameDue?'<div class="note warn">Warned · Block at '+new Date(r.renameDue*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})+" unless renamed.</div>":"";
  const combined={warn:"Removed + warned",strike:"Removed + strike",ban:"Removed + blocked",kick:"Post + member removed"}[r.followup?.action];
  const outcome = {kept:nameCase?"Dismissed":"Kept", removed:"Removed", automatic:combined||"Auto-removed",cleared:"Cleared",allowed:"Name allowed"}[r.status];
  const status = history ? `<span class="result ${r.status}">${icon(nameCase||r.status==="kept"?"check":"trash")}${outcome}</span>`
    : nameCase?`<span class="badge ${r.kind}">${icon("shield")}${r.kind==="reserved"?"Reserved name":"Lookalike"}</span>`
    : `<span class="badge ${r.kind}">${icon(shape)}${reason}${r.copies>1?" ×"+r.copies:""}</span>`;
  const expanded = openCases.has(r.id);
  const keep = r.kind==="report" && state.desk && findGroup(r.gid) ? button("reportKeep",icon("check")+"Keep…","primary",r.id) : button("keep",icon("check")+"Keep","primary",r.id);
  const remove = r.copies && r.identified ? button("remove",icon("trash")+"Remove"+(r.copies>1?" "+r.copies:""),"danger",r.id) : "";
  const tools = history ? (r.status==="kept"?button("reopen","Reopen","",r.id):"")
    : nameCase?button("keep",r.renameDue?"Cancel block":"Dismiss","",r.id)+button("nameReview","Review","primary",r.id):keep+remove;
  return `<article>
    <div class="meta">${avatar(r)}
      <div class="by">${r.identified && r.copies ? button("caseMember",nameOf(r.author)+icon("right"),"name author",r.id) : '<div class="name">'+nameOf(r.author)+'</div>'}<div class="groupname">${nameOf(roomLabel(r.gid,r.room))}</div></div>
      ${status}<time title="${new Date(r.changed*1000).toLocaleString()}">${ago(r.changed)}</time>
    </div>
    <p class="body" dir="auto">${reviewText(r.body)}</p>${pendingBlock}
    ${r.media==="image"?button("thumbnail",icon("media")+"View preview","previewButton",r.id):""}
    <div class="note" id="reason-${r.id}" ${expanded?"":"hidden"}>${decision}${confirmation}</div>
    ${r.error&&!history?' <div class="note warn">'+esc(r.error)+'</div>':""}
    <div class="actions">
      ${whyButton(r.id,r.matches)}
      <div class="end">${tools}</div>
    </div>
  </article>`;
}
function render() {
  const error = offline?"Can’t reach Vena. Check your connection and make sure Vena is running.":state?.error;
  $("warning").hidden = !error;
  $("warning").textContent = error || "";
  if (!state) return;
  const single=groupView(),choices=joinedGroups();
  roomLabels=groupLabels();
  if(group&&!roomLabels.has(group))group="";
  if(single&&toolGroup&&!choices.some(g=>String(g.id)===toolGroup)){
    resetTools();
    if(modal.open&&dialogView!=="settings")closeDialog();
    toast("Group unavailable. Choose another group.");
  }
  const selected=single?toolGroup:group;
  const current=selected&&findGroup(Number(selected));
  const live = state.groups.filter(g=>g.live).length;
  const focused=activeGroup(current);
  $("mode").textContent = focused ? (current.live?"Live":"Preview") : live ? `Live · ${live} group${live===1?"":"s"}` :
    ({demo:"Demo mode",preview:"Preview",offline:"Offline",starting:"Starting…"})[state.mode];
  if(state.groups.some(g=>g.replies&&(!focused||g.id===current.id)))$("mode").textContent+=" · Replies on";
  $("mode").className = (focused?current.live:live) ? "running" : state.mode === "offline" ? "offline" : "";
  $("connect").hidden = state.demoOnly||!["demo","offline"].includes(state.mode);
  $("filter").hidden=single||!roomLabels.size;
  $("switchGroup").hidden=!single||!current||choices.length<2;
  if(!single){
    const options='<option value="">All groups</option>'+[...roomLabels].map(([id,name])=>`<option value="${id}">${esc(name)}</option>`).join("");
    if(filterOptions!==options){
      $("group").innerHTML=selectLabel+options;
      filterOptions=options;
    }
    $("group").value=group;
  }
  accessBanner(state.groups.filter(g=>selected?String(g.id)===selected:!single));
  ruleAccess();
  const surges=state.groups.filter(g=>g.protection&&(!selected||String(g.id)===selected));
  $("surge").hidden=!surges.length;
  const banner=surges.map(g=>button("raidView",esc(roomLabel(g.id)+" · "+raidStatus(g))+icon("right"),"plain",g.id)).join("");
  if($("surge").innerHTML!==banner)$("surge").innerHTML=banner;
  const title={messages:"Messages",pending:"Inbox",manage:"Group settings",rules:"Rules",members:"Members",history:"Activity"}[tab];
  const heading=single&&current ? (tab==="manage"?"":title+(tab==="rules"?" for ":tab==="messages"?" in ":" of "))+nameOf(roomLabel(selected)) : title;
  if($("viewTitle").innerHTML!==heading)$("viewTitle").innerHTML=heading;
  const cases=state.cases.filter(r=>!group||String(r.gid)===group);
  const count=cases.filter(r=>r.status==="pending").length;
  renderQueues(current,count);
  $("pending").innerHTML=icon("inbox")+'Inbox <span class="count">'+count+'</span>';
  $("messages").innerHTML=icon("messages")+"Messages";
  $("rules").innerHTML=icon("shield")+"Rules";
  $("manage").innerHTML=icon("settings")+"Group";
  $("members").innerHTML=icon("group")+"Members";
  $("history").innerHTML=icon("history")+"Activity";
  for (const t of ["pending","rules","members","history","manage","messages"]) $(t).setAttribute("aria-pressed",String(t===tab));
  document.title=(count?"("+count+") ":"")+"Vena Guard · "+$("viewTitle").textContent;
  const visible = cases.filter(r=>(r.status==="pending")===(tab==="pending"));
  if(tab==="history"){
    const removals=new Map();
    visible.forEach((r,i)=>{if(r.status==="automatic")removals.set(r.id,i)});
    for(const e of state.events){
      if(group&&String(e.gid)!==group)continue;
      const i=removals.get(e.case_id);
      if(i!==undefined)visible[i]={...visible[i],followup:e,changed:e.stamp};
      else visible.push({...e,changed:e.stamp});
    }
    visible.sort((a,b)=>b.changed-a.changed);
  }
  if(single){
    renderTools(choices);
    return;
  }
  const signature=JSON.stringify([tab,visible,demo(),Math.floor(Date.now()/60000),state.mode,[...roomLabels],group,state.groups]);
  if(signature!==lastRender) {
    let empty=tab==="history"?["No activity yet","Your moderation decisions will appear here."]:
      ["All caught up","No messages need your attention."];
    let call="";
    if(tab==="pending"&&!group&&!roomLabels.size) {
      empty = state.mode==="offline"?["Vena is offline","Start SimpleX to check for new messages."]:
        state.mode==="starting"?["Starting Vena","Opening the local SimpleX profile…"]:
        ["Add your first group","Connect your profile and invite Vena to a group."];
      if(state.mode!=="starting") call=button("setup","Set up SimpleX","primary");
    } else if (tab==="pending" && demo()) call=button("reset","Reset demo");
    $("list").innerHTML=visible.length?visible.map(r=>r.action?eventCard(r):renderCard(r)).join(""):
      `<div class="empty">${icon(tab==="pending"?"shield":"history")}<h2>${empty[0]}</h2><p>${empty[1]}</p>${call}</div>`;
    lastRender=signature;
  }
  $("foot").innerHTML=icon("shield")+(demo()?"Sample data · No live actions":state.mode==="offline"?"Offline. Saved reviews only.":
    focused?(current.live?"Live moderation for this group.":"Preview only. Nothing is removed."):
    live?"Live moderation · "+live+" group"+(live===1?"":"s"):"Preview only. Nothing is removed.");
}
function toast(message) {
  clearTimeout(tick);
  $("toast").textContent=message;
  $("toast").hidden=false;
  tick=setTimeout(()=>$("toast").hidden=true,3600);
}
function dialog(title,body,view="") {
  $("toast").hidden=true;
  dialogView=view;
  $("title").textContent=title;
  const about = state?.sourceUrl ? `<div class="about">
    <div><a href="${esc(state.sourceUrl)}" target="_blank" rel="noopener noreferrer">Source code</a>
      <a href="/LICENSE" target="_blank" rel="noopener noreferrer">AGPL-3.0-only</a></div>
    <small>Vena ${esc(state.version)} · © 2026 Rook contributors · No warranty</small>
  </div>` : "";
  const account=state?.access;
  const access='<button id="installApp" data-action="install" '+(installation?"":"hidden")+'>Install Vena</button>'+
    (account?.canPair?button("devices","Pair device"):"")+
    (account?.signOut?button("signOut","Sign out","plain"):"")+
    (account?.signOut?"":button("quit","Quit Vena","plain"));
  const quit=view==="settings" ? '<hr>'+about+'<div class="accountActions">'+access+'</div>' : "";
  $("panel").oninput=null;
  $("panel").innerHTML=body+quit+'<div class="note warn" id="problem" role="alert" hidden></div>';
  if(!modal.open) modal.showModal();
  modal.scrollTop=0;
}
function closeDialog() {modal.close();dialogView=""}
const cancel = button("close","Cancel");
function setup() {
  if(state.mode==="preview"||state.mode==="starting") return settings();
  dialog("Connect SimpleX",`<p>Vena Guard uses its own SimpleX profile. Your personal chats stay separate.</p>
    <p>Open a one-time invitation in SimpleX, then invite the bot as a moderator.</p>
    <div class="note">You’ll start in preview. Automatic removal and direct alerts are off until you enable them.</div>
    <div class="end">${cancel}${button("connect","Start in preview","primary")}</div>`,state.mode==="offline"?"settings":"");
}
const roleGuide = `<details class="roleGuide"><summary>Which role does Vena need?</summary>
  <p><strong>Member</strong> · Review matches, test rules and optionally send automatic replies.</p>
  <p><strong>Moderator</strong> · Receive reports. Enable Live for removals, warnings, strikes and posting bans.</p>
  <p><strong>Admin</strong> · Set a posting wait, invite people, manage links, change roles and remove members.</p>
  <p><strong>Owner</strong> · Edit the profile, welcome message, admission and permissions. Can delete the group.</p>
</details>`;
function settings() {
  if (demo()) return dialog("Vena settings",`<div class="note">Demo only. Rules and member actions stay here.</div>
    ${roleGuide}<p>${state.demoOnly?"This demo can’t connect to SimpleX.":"Live moderation starts off for every group."}</p><div class="end">${button("reset","Reset demo")}${state.demoOnly?"":button("setup","Connect SimpleX","primary")}</div>`,"settings");
  if(state.mode==="offline") return setup();
  if(state.mode==="starting") return dialog("Starting Vena","<p>Opening your SimpleX profile. This can take a moment.</p>","settings");
  const groups=state.groups.map(g=>{
    let tool="",status=roleName(g.role)+" · "+(g.live?"Live":"Preview");
    const problem=activeGroup(g)&&roleProblem(g,ruleRole(state.policies?.[g.id]?.config||{}));
    if(g.status==="invited") tool='<div class="inviteActions">'+button("join","Join group","primary",g.id)+button("rejectGroup","Decline","plain",g.id)+'</div>';
    else if (g.live) tool=button("disable","Turn off","",g.id);
    else if (activeGroup(g)&&!problem) tool=button("enable","Enable live","",g.id);
    if(!activeGroup(g))status=g.status==="invited"?"Invitation":"Waiting for connection";
    return `<div class="pair"><div>${nameOf(g.name)}<span>${esc(status)} · #${g.id}</span></div>${tool}</div>
      ${g.replies?'<div class="note">Automatic replies on</div>':""}
      ${problem?'<div class="note warn">'+esc(problem)+'</div>':""}`;
  }).join("");
  const link=state.link ? `<div class="pair"><input id="link" aria-label="One-time invitation" readonly value="${esc(state.link)}">${button("copy","Copy")}</div>` :
    button("invite",state.contacts.length?"New one-time link":"Create one-time link");
  const options=state.contacts.map(c=>`<option value="${c.id}" ${c.id===state.recipient?"selected":""}>${esc(c.name)} · #${c.id}</option>`).join("");
  const eligible=state.groups.filter(g=>g.eligible);
  const rooms=state.roomAccess && eligible.length ? `<details class="more roomGrant"><summary>Connect Vena Personal</summary>
    <p>Choose access for one group. A new code replaces its previous connection.</p>
    <label>Group<select id="roomGrant">${eligible.map(g=>`<option value="${g.id}">${esc(g.name)} · #${g.id}</option>`).join("")}</select></label>
    <label>Access<select id="roomScope"><option value="read">Read only</option><option value="review">Keep posts and remove in Live</option>
      <optgroup label="Admin or Owner"><option value="rules">Review and edit rules</option><option value="members">Review and manage members</option>
      <option value="both">Review, rules and members</option></optgroup></select></label>
    ${state.access.canPair?'<label>Connection<select id="roomEndpoint"><option value="local">This PC</option><option value="remote">Remote HTTPS</option></select></label>':""}
    <div class="groupActions">${button("roomCode","Create code")}${button("roomRevoke","Disconnect","plain")}</div></details>` : "";
  dialog("SimpleX settings",`
    <div class="pair"><h3>Pair your profile</h3>${button("guardServers","Network","plain")}</div>
    <p>Open the link privately in SimpleX. Invite <strong>${nameOf(state.profileName||"Vena Guard")}</strong>${state.profileName && state.profileName!=="Vena Guard"?" (your moderation bot)":""} to your group as a moderator.</p>${link}
    <hr><div class="pair"><h3>Groups</h3>${button("refresh","Refresh","plain")}</div>
    ${groups||"<p>Waiting for a group invitation.</p>"}
    <div class="groupActions">${state.requires?.profile?button("newGroup","Create group"):""}${state.desk?button("joinLink","Join by link"):""}</div>
    ${state.departed?.length?'<details class="more"><summary>Past groups</summary>'+state.departed.map(g=>'<div class="pair"><div>'+nameOf(g.name)+'</div>'+button("forgetGroup","Delete local copy","danger",g.id)+'</div>').join("")+'</details>':""}
    ${rooms}${roleGuide}<hr>
    <h3>Private alerts</h3>
    <p>Get a SimpleX reminder when a review arrives, at most once a minute. No message content is shared.</p>
    ${options?`<div class="pair"><select id="contact" aria-label="Private alert recipient">${selectLabel}<option value="">Off</option>${options}</select>${button("alerts","Apply")}</div>`:"<p>Connect your profile first.</p>"}
    ${"daily" in state?button("daily","Daily summary · "+(state.daily==null?"Off":String(state.daily).padStart(2,"0")+":00"),"plain"):""}
    <p>Live, replies and alerts turn off at restart.</p>`,"settings");
}

let networkRequest=0;
async function guardNetwork(){
  const request=++networkRequest, token=state.token;
  const current=()=>request===networkRequest&&token===state.token&&modal.open&&dialogView==="guardNetwork";
  const back=button("settings","Back");
  dialog("Guard network",`<p role="status">Reading server settings…</p><div class="end">${back}</div>`,"guardNetwork");
  try {
    const servers=await query("guardServers",null);
    if(!current())return;
    const section=(label,group)=>{
      const count=group.filter(row=>row.enabled).length;
      const items=group.slice().sort((a,b)=>Number(b.enabled)-Number(a.enabled));
      return `<details class="more serverList"><summary>${label} · ${count} enabled</summary>
        ${items.map(row=>`<div class="serverEntry"><bdi>${esc(row.host||"Address hidden")}</bdi><small>${row.custom?"Custom · ":""}${row.enabled?"On":"Off"}</small></div>`).join("")||"<p>No servers configured.</p>"}
        </details>`;
    };
    dialog("Guard network",`<h3>${nameOf(state.profileName||"Vena Guard")}</h3>
      <p>Saved servers for this bot. Enabled servers may be offline.</p>
      ${section("Messages",servers.smpServers)}${section("Files",servers.xftpServers)}${section("Channel relays",servers.chatRelays)}
      <div class="end">${back}${button("guardServers","Refresh","primary")}</div>`,"guardNetwork");
  }catch(e){
    if(current())dialog("Guard network",`<p role="alert">${esc(e.message)}</p>
      <div class="end">${back}${button("guardServers","Retry","primary")}</div>`,"guardNetwork");
  }
}

function deletionText(full){
  return full?"SimpleX will request full deletion for everyone.":"SimpleX will mark the posts as deleted. Members can still reveal them.";
}
function confirmRemoval(id) {
  const r=state.cases.find(r=>r.id===id);
  if (!r) return;
  const g=findGroup(r.gid),problem=roleProblem(g,"remove");
  const room=nameOf(roomLabel(r.gid,r.room));
  if (problem||(!demo() && !isLive(r.gid))) return dialog("Live moderation is off",`${roleHint(g,"remove")}<p>${problem?"Check Vena’s role in Settings.":"Enable Live to remove posts in "+room+". Its removal rules will also run."}</p><div class="end">${cancel}${button("settings","Settings","primary")}</div>`);
  const what=r.copies===1?"this message":r.copies+" messages";
  dialog("Remove "+what+"?",`<p>From ${nameOf(r.author)} in ${room}</p>
    <div class="body" dir="auto">${esc(r.body)}</div>
    ${roleHint(g,"remove")}
    <p>${demo()?"This affects only the demo.":deletionText(g.fullDelete)}</p>
    <div class="end">${cancel}${button("confirmRemove","Remove","danger solid",id)}</div>`);
  modal.dataset.version=String(r.revision);
  modal.dataset.fullDelete=String(!!g?.fullDelete);
}
let generation=0;
function returnToLogin(){
  stopped=true;
  generation++;
  document.body.hidden=true;
  if(modal?.open)modal.close();
  location.replace("/");
}
async function rookFetch(path, options) {
  const response=await fetch(path, options);
  if(response.status===401){
    returnToLogin();
    throw new Error("Sign in again.");
  }
  return response;
}
async function roomCode(id,scope,remote){
  const g=findGroup(id);
  if(!g?.eligible)return showProblem("Check Guard’s role in this group.");
  const editRules=scope==="rules"||scope==="both",manageMembers=scope==="members"||scope==="both";
  const review=scope==="review"||editRules||manageMembers;
  const rights=editRules&&manageMembers?"Review, rules and members":manageMembers?"Review and manage members":editRules?"Review and edit rules":review?"Review posts":"Read only";
  try{
    const pairing=await query("pairRoom",id,{review,remote,editRules,manageMembers,confirm:true});
    dialog("Connect Vena Personal",`<p>${nameOf(g.name)} · #${id} · ${rights}</p>
      ${editRules||manageMembers?`<p>Admin or Owner only.${editRules?" Saved rules apply immediately in Live.":""}${manageMembers?" Live allows public warnings, strikes, escalation resets and posting blocks.":""}</p>`:""}
      <p>In Vena Personal, open this group and select the shield. Paste this code within 5 minutes.</p>
      <div class="pair"><input id="personalCode" aria-label="Private pairing code" type="password" readonly autocomplete="off">${button("copyRoom","Copy code")}</div>
      <p>Keep it private. Access lasts up to 12 hours or until Guard restarts.</p>
      <div class="end">${button("roomRevoke","Disconnect","plain",id)}${button("settings","Done","primary")}</div>`);
    const el=$("personalCode");
    el.value=pairing.url+" "+pairing.code;
    const clear=()=>{el.value="";el.placeholder="Code expired"};
    modal.addEventListener("close",clear,{once:true});
    setTimeout(clear,pairing.seconds*1000);
  }catch(e){showProblem(e.message)}
}
async function pairDevice(){
  try{
    const pairing=await query("pairDevice",null);
    dialog("Pair a device",'<p>Scan with your other device or open the address below.</p>'+
      '<div class="pairDevice"><img width="164" height="164" src="'+esc(pairing.qr)+'" alt="Vena address">'+
      '<span>'+esc(pairing.url)+'</span><strong id="deviceCode">'+esc(pairing.code)+'</strong></div>'+
      '<p>Enter this code within 5 minutes. Only pair devices you trust. They get full moderation access.</p>'+
      '<div class="end">'+button("revokeDevices","Disconnect all","plain")+button("settings","Done","primary")+'</div>');
    const el=$("deviceCode");
    setTimeout(()=>{if(el.isConnected)el.textContent="Code expired"},pairing.seconds*1000);
  }catch(e){showProblem(e.message)}
}
async function poll() {
  if (busy||stopped) return;
  const check=++generation;
  try {
    const response=await rookFetch("/api/state");
    if(!response.ok) throw Error();
    const next=await response.json();
    if(check!==generation) return;
    const changed=state?.token!==next.token;
    const updatePanel = dialogView==="settings"&&modal.open &&
      JSON.stringify([state?.groups,state?.contacts,state?.mode,state?.link,state?.recipient,state?.daily])!==JSON.stringify([next.groups,next.contacts,next.mode,next.link,next.recipient,next.daily]);
    if(changed){closeDialog(); openCases.clear(); group="";tab="pending";lastRender="";resetTools()}
    state=next; offline=false; render();
    if(updatePanel) settings();
  } catch {
    if(!stopped&&check===generation){offline=true;render()}
  }
}
async function send(op,id,after,confirm=false,extra={}) {
  if (busy) return;
  const gid=op==="remove"?state.cases.find(r=>r.id===id)?.gid:id;
  const feature=op==="allowPosting"?"role":op==="member"?extra.action:op==="enable"?"live":op==="remove"||(op==="rules"&&confirm)?"remove":null;
  if(feature&&!demo()){
    const problem=roleProblem(findGroup(gid),feature);
    if(problem)return showProblem(problem);
    if(op!=="enable"&&!isLive(gid))return showProblem("Live is off. Open Settings to check this group.");
  }
  busy=true;
  generation++;
  const pressed=document.activeElement;
  if(pressed?.tagName==="BUTTON") pressed.disabled=true;
  try {
    const version=op==="remove"?Number(modal.dataset.version):state.cases.find(r=>r.id===id)?.revision;
    const response=await rookFetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Rook":state.token},body:JSON.stringify({op,id,confirm,version,...extra})});
    const next=await response.json();
    if(!response.ok) throw new Error(next.message);
    if(op==="quit"){
      stopped=true;
      closeDialog();
      document.title="Vena stopped";
      document.querySelector(".toptools").remove();
      document.querySelector("nav").remove();
      document.querySelector("main").innerHTML='<section class="empty">'+icon("shield")+'<h2>Vena stopped</h2><p>You can close this tab. Launch Vena to open the inbox again.</p></section>';
      return;
    }
    if(next.token!==state.token){openCases.clear(); group="";tab="pending";lastRender="";resetTools()}
    state=next;offline=false;render();
    if(after==="settings") settings();
    else {closeDialog(); if(after)toast(after)}
    return true;
  } catch (e) {
    const message=e instanceof TypeError?"Server unavailable. Check Vena and refresh.":e.message;
    if(modal.open){$("problem").hidden=false;$("problem").textContent=message}
    else toast(message);
  } finally {
    if(pressed)pressed.disabled=false;
    busy=false;
  }
}
document.addEventListener("DOMContentLoaded", () => {
  if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
  modal = document.querySelector("dialog");
  $("settings").innerHTML = icon("settings");
  $("close").innerHTML = icon("close");
  $("filterIcon").innerHTML = icon("group");
  $("downIcon").innerHTML = icon("down");
  $("connect").innerHTML = icon("plug") + '<span>Connect<span class="long"> SimpleX</span></span>';
  applyTheme();
  $("theme").onclick = () => {
    themeChoice = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme();
    try { localStorage.setItem(themeKey, themeChoice); } catch { /* This tab still works. */ }
  };
  $("group").onchange=e=>{
    if(groupView())return;
    group=e.target.value;
    requestNumber++;
    render();
  };
  modal.addEventListener("close",()=>{
    if(modal.open)return;
    dialogView="";
    edit=target=null;
    $("title").textContent="";
    $("panel").oninput=null;
    $("panel").replaceChildren();
    delete modal.dataset.version;
    delete modal.dataset.rulesRevision;
  });
  poll();
  setInterval(poll,3000);
});
document.addEventListener("click",async e=>{
  const b=e.target.closest("button[data-action]");
  if(!b||busy||!state) return;
  const action=b.dataset.action, id=Number(b.dataset.id)||null;
  switch(action) {
    case "pending": case "messages": case "history": case "rules": case "members": case "manage":
      openView(action);break;
    case "switchGroup":
      resetTools();render();
      $("list").querySelector('[data-action="chooseGroup"]')?.focus();
      break;
    case "chooseGroup":
      if(!groupView()||!joinedGroups().some(g=>g.id===id))return;
      resetTools();toolGroup=String(id);render();$(tab).focus();break;
    case "settings": settings();break;
    case "guardServers": await guardNetwork();break;
    case "roomCode":
      b.disabled=true;
      await roomCode(Number($("roomGrant").value),$("roomScope").value,$("roomEndpoint")?.value==="remote");
      b.disabled=false;break;
    case "copyRoom":{
      const field=$("personalCode");
      if(!field.value)return showProblem("Create a new code.");
      try{await navigator.clipboard.writeText(field.value);b.textContent="Copied"}
      catch{field.type="text";field.select();showProblem("Copy the selected code manually.")}
      break;
    }
    case "roomRevoke":{
      const gid=id||Number($("roomGrant").value),g=findGroup(gid);
      if(!g)return showProblem("Choose a group.");
      dialog("Disconnect Personal?",`<p>End access to ${nameOf(g.name)} · #${gid} and cancel any unused code.</p>
        <div class="end">${button("settings","Cancel","plain")}${button("roomRevokeNow","Disconnect","danger",gid)}</div>`);
      break;
    }
    case "roomRevokeNow":
      try{await query("revokeRoom",id,{confirm:true});settings();toast("Personal disconnected")}
      catch(e){showProblem(e.message)}
      break;
    case "install":{
      const offer=installation;
      installation=null;b.hidden=true;
      if(offer)await offer.prompt();
      break;
    }
    case "devices": await pairDevice();break;
    case "revokeDevices":
      dialog("Disconnect all devices?","<p>Remote sessions and the pairing code will expire. This local window stays open.</p>"+
        '<div class="end">'+cancel+button("confirmRevoke","Disconnect all","primary")+'</div>');break;
    case "confirmRevoke":
      try{await query("revokeDevices",null,{confirm:true});settings();toast("Remote devices disconnected")}
      catch(err){showProblem(err.message)}break;
    case "signOut":
      try{
        const response=await rookFetch("/api/logout",{method:"POST"});
        if(!response.ok)throw Error();
        returnToLogin();
      }catch{showProblem("Couldn’t sign out. Check your connection.")}break;
    case "setup": setup();break;
    case "quit": dialog("Quit Vena?","<p>Stop the local server and any active moderation. Your real inbox and SimpleX identity stay on this computer.</p>"+'<div class="end">'+cancel+button("confirmQuit","Quit Vena","primary")+'</div>');break;
    case "confirmQuit": await send("quit",null,null,true);break;
    case "close": closeDialog();break;
    case "details": {
      if(openCases.has(id))openCases.delete(id);else openCases.add(id);
      b.setAttribute("aria-expanded",String(openCases.has(id)));
      $("reason-"+id).hidden=!openCases.has(id);break;
    }
    case "reportKeep": deskKeep(id); break;
    case "keep": case "reopen": {
      const waiting=state.cases.find(r=>r.id===id)?.renameDue;
      await send(action,id,waiting?"Scheduled block cancelled":action==="keep"?"Closed · Reopen from Activity":"Returned to review");break;
    }
    case "remove": confirmRemoval(id);break;
    case "confirmRemove": await send("remove",id,demo()?"Removed from demo":"SimpleX confirmed the removal request",true,{fullDelete:modal.dataset.fullDelete==="true"});break;
    case "reset": await send("reset",null,"Demo reset");break;
    case "checkRole": await send("refresh",null,"Role checked");break;
    case "joinLink": return deskLink();
    case "rejectGroup":case "forgetGroup":return deskForget(action,id);
    case "newGroup":
      dialog("Create group",'<p>Vena will be the Owner. The group starts empty in Preview.</p>'+field("Group name",'<input id="newName" dir="auto" maxlength="128" required>')+check("incognito","Use an incognito profile",false)+
        '<div class="end">'+cancel+button("createGroup","Create group","primary")+'</div>');
      break;
    case "createGroup":
      if($("newName").reportValidity())await send("newGroup",null,"settings",true,{name:$("newName").value,incognito:$("f-incognito").checked});
      break;
    case "connect":case "refresh":case "invite":case "join":case "disable": await send(action,id,"settings");break;
    case "enable": {
      const g=state.groups.find(g=>g.id===id);
      const required=ruleRole(state.policies[id].config);
      if(roleProblem(g,required))return showProblem(roleProblem(g,required));
      dialog("Enable live moderation?",`<p>${nameOf(g.name)} · #${id}</p>${roleHint(g,"live")}${liveSummary(id)}
        <div class="note warn">Resumes timed bans and checks for corrected names. Removals can’t be undone.</div>
        <div class="end">${cancel}${button("confirmLive","Enable live","primary",id)}</div>`);
      modal.dataset.rulesRevision=String(state.policies[id].revision);
      break;
    }
    case "confirmLive": await send("enable",id,"settings",true,{revision:Number(modal.dataset.rulesRevision)});break;
    case "copy":
      try {await navigator.clipboard.writeText(state.link);b.textContent="Copied"}
      catch {$("link").select();b.textContent="Copy manually"}
      break;
    case "daily":return dailySettings();
    case "alerts": {
      const cid=Number($("contact").value);
      if(!cid){await send("alerts",null,"settings");break}
      const c=state.contacts.find(c=>c.id===cid);
      dialog("Send private alerts?",`<p>Check that ${nameOf(c.name)} (#${cid}) is your own SimpleX contact. Vena will send a short notice when a review arrives.</p>
        <div class="end">${cancel}${button("confirmAlerts","Send alerts","primary",cid)}</div>`);break;
    }
    case "confirmAlerts": await send("alerts",id,"settings",true);break;
    default: await handleTool(action,id,b);
  }
});
