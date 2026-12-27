// SPDX-License-Identifier: AGPL-3.0-only
"use strict";
// Local settings stay separate from changes to the group's SimpleX profile.
function toolRow(action,gid,title,detail,symbol="settings",status=""){
  return `<button class="row" data-action="${action}" data-id="${gid}">
    <span class="pict">${icon(symbol)}</span><span class="rowtext"><strong>${esc(title)}</strong><small>${esc(detail)}</small></span>
    ${status?'<span class="decision">'+esc(status)+'</span>':""}${icon("right")}</button>`;
}
async function openReplies(gid){
  const current=waitPane("Automatic replies");
  try{
    const data=await query("replies",gid);
    if(!current())return;
    const {rows,revision,on}=data, opts={revision,active:on};
    const label=()=>'<div class="place">'+nameOf(roomLabel(gid))+' · Replies '+(on?"on":"off")+'</div>';
    async function commit(op,extra={},confirm=false){
      if(await send(op,gid,null,confirm,{...opts,...extra}))await openReplies(gid);
    }
    function list(){
      pane("Automatic replies",label()+'<p>Anyone in this group can type a command. Replies work independently of Live moderation.</p>'+
        (data.error?'<div class="note warn">'+esc(data.error)+'</div>':"")+
        '<div class="sheet">'+rows.map((r,i)=>deskBtn("cmd"+i,'<span class="rowtext"><strong>/'+esc(r.key)+'</strong> · '+esc(r.label)+'</span><small class="minRole">'+(r.enabled?(on?"On":"Ready"):!r.reply&&r.key!=="help"?"Set up":"Off")+'</small>'+icon("right"),"line")).join("")+'</div>'+
        '<div class="buttonRow">'+deskBtn("cmdAdd","Add command")+deskBtn("cmdToggle",on?"Turn replies off":"Turn replies on",on?"":"primary")+'</div>'+
        '<details class="more"><summary>Show buttons in SimpleX</summary><p>Optional · Requires Owner and Live. Review the group menu before publishing.</p>'+deskBtn("cmdMenu","Open command menu")+'</details>');
      rows.forEach((r,i)=>wire("cmd"+i,()=>editor(i)));
      wire("cmdAdd",()=>editor(rows.length));
      wire("cmdMenu",()=>openGroupSection(gid,"advanced"));
      wire("cmdToggle",()=>{
        if(on)return commit("replyOff");
        const enabled=rows.filter(r=>r.enabled);
        if(!enabled.length)return showProblem("Enable at least one command.");
        pane("Turn replies on?",label()+'<p>'+esc(enabled.map(r=>"/"+r.key).join(" · "))+'</p><div class="note">'+
          (demo()?"Demo only. Nothing will be sent.":"Vena will send public replies, even in Preview. Moderation stays unchanged. Replies turn off at restart.")+
          '</div>'+deskEnd(deskBtn("cmdYes","Turn replies on","primary")),list);
        wire("cmdYes",()=>commit("replyOn",{},true));
      });
    }
    function editor(i){
      const r=rows[i]||{key:"",label:"",reply:"",enabled:true},built=i<5;
      const help=r.key==="help";
      pane(r.key?"/"+r.key:"New command",label()+
        (built?"":field("Command",'<input id="cmdKey" maxlength="33" placeholder="/server" value="'+esc(r.key)+'">'))+
        field("Button name",'<input id="cmdName" maxlength="60" dir="auto" placeholder="Server information" value="'+esc(r.label)+'">')+
        field("Vena’s reply",'<textarea id="cmdText" rows="4" maxlength="2000" dir="auto" placeholder="'+
          (help?"Leave blank to list enabled commands":"Write what members should see")+'">'+esc(r.reply)+'</textarea>')+
        (help?"<p>Vena includes a link to its source code.</p>":"")+
        check("cmdActive","Enabled",r.enabled)+
        (on?'<p>Changes affect public replies immediately.</p>':"")+
        '<div class="note" id="cmdPreview" hidden></div><div class="buttonRow">'+deskBtn("cmdTest","Test reply")+deskBtn("cmdSave",on?"Apply now":"Save","primary")+'</div>'+
        (rows[i]&&!built?deskBtn("cmdDelete","Delete command","plain bad"):""),list);
      function draft(){
        const next=rows.slice();
        next[i]={key:built?r.key:$("cmdKey").value.trim().replace(/^\//,""),label:$("cmdName").value,reply:$("cmdText").value,enabled:$("f-cmdActive").checked};
        return next;
      }
      $("panel").oninput=()=>{$("cmdPreview").hidden=true;$("problem").hidden=true};
      wire("cmdTest",async()=>{
        const next=draft(),out=$("cmdPreview");next[i].enabled=true;
        try{
          const result=await query("replyTest",gid,{rows:next,text:"/"+next[i].key});
          out.textContent="Preview · Nothing sent\n"+result.text;out.hidden=false;
        }catch(e){if(out.isConnected)showProblem(e.message)}
      });
      wire("cmdSave",()=>commit("replySave",{rows:draft()},on));
      wire("cmdDelete",()=>{
        pane("Delete /"+r.key+"?",label()+"<p>The shortcut in SimpleX stays until you update the menu.</p>"+deskEnd(deskBtn("cmdRemove","Delete","danger")),()=>editor(i));
        wire("cmdRemove",()=>commit("replySave",{rows:rows.filter((_,j)=>i!==j)},true));
      });
    }
    list();
  }catch(e){if(current())pane("Automatic replies","<p>"+esc(e.message)+"</p>")}
}

const exemptions={words:"Blocked words",links:"All links",lure:"Suspicious links",sites:"Domain restrictions",rate:"Message speed",new:"Posting wait",media:"Images & files",flood:"Identical messages",similar:"Similar messages",raid:"Extra raid wait",coordinated:"Coordinated spam"};
async function memberRecords(kind){
  const {gid,mid,identity,name}=target,live=isLive(gid);
  const back=()=>memberPanel(gid,mid);
  const title=kind==="history"?"Member history":kind==="trust"?"Trusted member":"Private notes";
  const current=waitPane(title,back);
  try{
    const file=await query("memberFile",gid,{mid,identity});
    if(!current())return;
    const label='<div class="place">'+nameOf(name)+' · '+nameOf(roomLabel(gid))+'</div>';
    if(kind==="history"){
      const verbs={...actions,pending:"Flagged for review",kept:"Kept",removed:"Post removed",automatic:"Auto-removed"};
      const rows=file.history.map(e=>'<div class="threadPost"><div class="postHead"><strong>'+esc(verbs[e.action]||e.action)+'</strong><time>'+stamp(e.stamp)+'</time></div>'+
        (e.detail?'<div class="postText" dir="auto">'+esc(e.detail)+'</div>':"")+'</div>').join("");
      pane(title,label+"<p>Last 7 days · Up to 200 entries</p>"+(rows||"<p>No recent activity.</p>"),back);
      return;
    }
    const trust=kind==="trust";
    const fields=trust?'<p>Skip selected rules for this member. Reports always reach your inbox.</p>'+
        Object.entries(exemptions).map(([k,v])=>check(k,v,file.skips.includes(k))).join(""):
        '<p>Saved in Vena. Never sent to the group.</p>'+field("Moderator notes",'<textarea id="memberNote" maxlength="2000" dir="auto" rows="5">'+esc(file.note)+'</textarea>');
    pane(title,label+fields+deskEnd(deskBtn("fileSave",trust&&live?"Apply live":"Save","primary")),back);
    wire("fileSave",async()=>{
      const data=trust?{skips:Object.keys(exemptions).filter(k=>$("f-"+k).checked)}:{note:$("memberNote").value};
      if(await send("memberSave",gid,"Saved",trust&&live,{mid,identity,revision:file.revision,...data})){
        if(tab==="members")await loadRoster(gid);
      }
    });
  }catch(e){if(current())pane(title,"<p>"+esc(e.message)+"</p>",back)}
}

async function dailySettings(){
  const current=waitPane("Daily summary",settings);
  try{
    const recipient=state.recipient,contact=state.contacts.find(c=>c.id===recipient);
    const result=await query("digestPreview",null);
    if(!current())return;
    const times=Object.fromEntries(Array.from({length:24},(_,v)=>[v,String(v).padStart(2,"0")+":00"]));
    pane("Daily summary",'<p>Preview · Counts only</p><div class="note">'+esc(result.text)+'</div>'+
      (contact?'<p>Send privately to '+nameOf(contact.name)+' · #'+contact.id+'. Turns off at restart.</p>'+
        field(state.access?.signOut?"Vena time ("+esc(state.timeZone)+")":"Local time",choice("daily",state.daily??9,times))+
        '<div class="buttonRow">'+(state.daily==null?"":deskBtn("summaryOff","Turn off"))+deskBtn("summaryOn",state.daily==null?"Enable daily summary":"Save time","primary")+'</div>':
        '<p>Choose and apply a private alert contact first.</p>'),settings);
    wire("summaryOn",()=>send("daily",recipient,"settings",true,{hour:Number($("f-daily").value)}));
    wire("summaryOff",()=>send("daily",null,"settings",false,{hour:null}));
  }catch(e){if(current())pane("Daily summary","<p>"+esc(e.message)+"</p>",settings)}
}

const presets={
  Relaxed:{limit:0,seconds:30,rate_action:"review",flood:"review",similar_action:"off"},
  Balanced:{limit:10,seconds:10,rate_action:"review",flood:"remove",similar_action:"review"},
  Strict:{limit:5,seconds:10,rate_action:"remove",flood:"remove",similar_action:"review"}
};
function explainRules(c){
  const lines=[];
  if(c.words.length)lines.push("Blocked words · "+matchActions(c,false).text);
  if(protectsNames(c))lines.push("Name protection · "+matchActions(c,true).text);
  lines.push(...postSummary(c));
  lines.push("One action per post. The strongest wins. For blocks, the longest wins.");
  lines.push("One warning or strike per member every 30s. Removals and blocks still apply.");
  if(c.allowed.length)lines.push("Allowed domains skip link checks. Other rules still apply.");
  lines.push("Review · Member reports.");
  if(c.escalate)lines.push(escalationSummary(c));
  if(c.expire_days)lines.push("Warnings and strikes expire after "+dayLabel(c.expire_days)+".");
  return '<ul class="explanations">'+lines.map(line=>'<li>'+esc(line)+'</li>').join("")+'</ul>';
}
function ruleTools(gid){
  const {config,revision}=state.policies[gid],live=isLive(gid);
  const sources=joinedGroups().filter(g=>g.id!==gid);
  const label='<div class="place">'+nameOf(roomLabel(gid))+' · '+(demo()?"Demo":live?"Live":"Preview")+'</div>';
  const select=field("Start with",choice("preset","Custom",{Custom:"Custom · Current rules",Relaxed:"Relaxed",Balanced:"Balanced",Strict:"Strict",
    ...Object.fromEntries(sources.map(g=>["source"+g.id,"Copy from "+esc(roomLabel(g.id))]))}));
  pane("Presets & copy",label+select+'<div id="ruleDraft"></div><div class="end">'+cancel+deskBtn("applyDraft","Apply","primary")+'</div>');
  function update(){
    const key=$("f-preset").value,source=sources.find(g=>key==="source"+g.id);
    const next=source?state.policies[source.id].config:key==="Custom"?config:{...config,...presets[key]};
    const required=ruleRole(next),issue=roleProblem(findGroup(gid),required);
    const info=key==="Custom"?"Edit individual rules on the Rules page.":source?
      "Replace this group’s rules, including reserved names and escalation. Replies and member exceptions stay separate.":
      "Changes message speed and repeat actions. Keeps raid protection and posting waits.";
    $("ruleDraft").innerHTML='<p>'+esc(info)+'</p>'+
      (source?'<details class="more"><summary>Review lists</summary>'+["words","allowed","blocked","reserved_names"].map(k=>'<p>'+({words:"Words",allowed:"Allowed",blocked:"Blocked",reserved_names:"Reserved names"})[k]+" · "+esc(next[k].join(", ")||"None")+"</p>").join("")+'</details>':"")+
      explainRules(next)+(issue?'<div class="note warn">'+esc(issue)+'</div>':"");
    const apply=$("applyDraft");
    apply.hidden=key==="Custom";
    apply.disabled=!!(live&&issue);
    apply.textContent=live?"Apply live":source?"Copy rules":"Apply preset";
    apply.onclick=()=>{
      if(!findGroup(gid)||isLive(gid)!==live||state.policies[gid]?.revision!==revision)return showProblem("Group changed. Reopen presets.");
      send("rules",gid,"Rules updated",live,{config:next,revision});
    };
  }
  $("f-preset").onchange=update;update();
}
