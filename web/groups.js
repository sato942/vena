// SPDX-License-Identifier: AGPL-3.0-only
// One editor per dialog. No native group data, contact lists or invitation URLs in local storage.
const names={
  displayName:"Group name",fullName:"Full name",description:"Welcome message",shortDescr:"Short description",
  chatLayout:"Group chat layout",image:"Group image",directMessages:"Direct messages",fullDelete:"Delete for everyone",
  timedMessages:"Disappearing messages",reactions:"Reactions",voice:"Voice messages",files:"Files & media",
  simplexLinks:"SimpleX links",reports:"Member reports",support:"Chat with admins",history:"Show recent history to new members",
  sessions:"Start sessions",comments:"Keep comments open",signMessages:"Sign messages by default",
  review:"Review everyone joining by link",
  commands:"Command menu",favorite:"Add to Vena’s favorites",notifications:"Notify Vena about",receipts:"Send delivery receipts",retention:"Keep messages for",
  alias:"Nickname for this group",tags:"Chat lists",layout:"Chat layout",theme:"Chat colors"
};
const layout={"":"Default",classic:"Classic",terminal:"Terminal"};
const audience={off:"Off",on:"Everyone",author:"Authors and above",member:"Members and above",moderator:"Moderators and above",admin:"Admins and owners",owner:"Owners only"};
const unlimited={timedMessages:"On, no default timer",comments:"On, no time limit"};
const preferenceHelp={
  local:"These settings belong to Vena’s SimpleX profile. Your private review alerts stay the same.",
  alias:"Only Vena uses this name. Members still see the group’s original name.",
  tags:"Choose which of Vena’s chat lists include this group.",
  appearance:"Change how this chat looks for Vena. Members keep their own settings.",
  retention:"A time limit removes older messages from Vena’s history. Other members keep theirs."
};
const order={
  profile:["displayName","fullName","shortDescr","description","chatLayout","image"],
  admission:["review","history"],
  permissions:["directMessages","voice","files","simplexLinks","timedMessages","fullDelete","reactions","signMessages","reports","support","sessions","comments"],
  advanced:["commands"],
  local:["notifications","receipts","favorite"],appearance:["layout","theme"],
  alias:["alias"],retention:["retention"],tags:["tags"]
};
const choices={
  theme:{custom:"Custom…",keep:"Keep current",leaf:"Leaf",amber:"Amber",default:"Reset colors and wallpaper"},
  notifications:{all:"All messages",mentions:"Mentions only",none:"Muted"},
  receipts:{default:"Profile default",on:"On",off:"Off"},chatLayout:layout,layout,
  directMessages:audience,voice:audience,files:audience,simplexLinks:audience,sessions:audience
};
const commonTimes={0:"Off",60:"1 minute",300:"5 minutes",3600:"1 hour",28800:"8 hours",86400:"1 day",604800:"1 week",2592000:"30 days"};
const warning={
  clear:"Only Vena loses this group’s chat history. Reviews stay in the inbox but may lose the original posts.",
  leave:"Vena leaves this group and stops monitoring it. Rejoining requires a new invitation or link.",
  delete:"Delete this group for everyone. This cannot be undone.",
  revoke:"The current invitation link will stop working.",
  retention:"A shorter period can immediately erase older messages, including originals needed for reviews."
};
const keyWord={clear:"CLEAR",delete:"DELETE",leave:"LEAVE",revoke:"REVOKE"};
const el=id=>document.getElementById(id);
const rolesFor=(role,approve=false)=>Object.fromEntries(["observer","member","moderator","admin","owner"]
  .filter(r=>(roleRanks[r]||0)<=(approve&&role==="moderator"?0:roleRanks[role])).map(r=>[r,roleName(r)]));
const input=(key,v,max=256)=>`<input id="f-${key}" maxlength="${max}" dir="auto" value="${esc(v)}">`;
const area=(key,v,count=4)=>`<textarea id="f-${key}" dir="auto" rows="${count}" maxlength="10000">${esc(v)}</textarea>`;

function timing(k,v){
  const list={...commonTimes};
  if(k==="retention")Object.assign(list,{"-1":"Profile default",0:"Forever",7776000:"3 months",31536000:"1 year"});
  if(unlimited[k])list.on=unlimited[k];

  if(!Object.hasOwn(list,v))list[v]=v+" seconds";
  list.custom="Custom…";
  return field(names[k],choice(k,v,list))+`<div id="custom-${k}" hidden>${field("Seconds",number(k+"Seconds",3600,k==="retention"?60:1,2147483647,"Seconds"))}</div>`;
}
function renderField(k,v,all){
  if(k==="receipts")return all.large?'<p>Delivery receipts are off for groups over 20 members.</p>':
    field(names[k],choice(k,v,choices.receipts))+'<p>When on, senders can see that Vena received their messages.</p>';
  if(k==="tags")return all.available.length?all.available.map(t=>check("tag"+t.id,esc(t.name),v.includes(t.id))).join(""):'<p>Vena has no chat lists yet.</p>';
  if(k==="theme")return field(names[k],choice(k,"keep",choices.theme))+themeEditor(all);
  if(v===undefined)return "";
  if(k==="image")return `<div class="field"><span>Group image</span>
    <canvas id="picture" width="128" height="128" hidden></canvas>
    <input id="f-image" aria-label="Group image" type="file" accept="image/jpeg,image/png,image/webp">
    ${v?check("removeImage","Remove current image",false):""}</div>`;
  if(k==="commands")return '<div id="f-commands" dir="auto"></div>';
  if(k==="description")return field(names[k],area(k,v));
  if(unlimited[k]||k==="retention")return timing(k,v);
  if(choices[k]){
    const list={...choices[k]};
    if(!Object.hasOwn(list,v))list[v]=roleName(v);
    return field(names[k],choice(k,v,list));
  }
  if(typeof v==="boolean")return check(k,names[k],v);
  return field(names[k],input(k,v,k==="shortDescr"?160:256));
}

function commandSummary(items){
  return items.map(item=>item.type==="menu"?
    item.label+" › "+commandSummary(item.commands):
    item.label+" → /"+item.keyword+(item.params?" "+item.params:"")).join("\n")||"No buttons set up.";
}

function menuEditor(parent,items,depth=0){
  const group=document.createElement("div");
  parent.appendChild(group);
  const add=entry=>{
    const node=document.createElement("div");
    node.className="commandEntry";
    node.dataset.kind=entry.type;
    const fieldFor=(name,caption,hint="")=>`<label class="field"><span>${caption}</span><input data-param="${name}" placeholder="${hint}" value="${esc(entry[name]||"")}" maxlength="100" dir="auto"></label>`;
    const menu=entry.type==="menu";
    node.innerHTML=fieldFor("label",menu?"Submenu name":"Button text",menu?"Help":"Group rules")+
      (menu?'<div class="nested"></div>':fieldFor("keyword","Command without /","rules")+fieldFor("params","Extra text · optional"))+
      '<button type="button" class="plain bad">Remove '+(menu?"submenu":"button")+'</button>';
    node.lastElementChild.onclick=()=>node.remove();
    group.appendChild(node);
    if(menu)menuEditor(node.querySelector(".nested"),entry.commands,depth+1);
  };
  items.forEach(add);
  const tools=document.createElement("div");
  tools.className="commandTools";
  parent.appendChild(tools);
  for(const type of depth<3?["command","menu"]:["command"]){
    const plus=document.createElement("button");
    plus.className="plain";
    plus.textContent=type==="command"?"+ Button":"+ Submenu";
    plus.onclick=()=>{add({type,commands:[]});group.lastElementChild.querySelector("input").focus()};
    tools.appendChild(plus);
  }
  parent.values=()=>Array.from(group.children,node=>{
    const entry={type:node.dataset.kind};
    for(const input of node.querySelectorAll(":scope > label > input")){
      const value=input.value.trim();
      if(value||input.dataset.param!=="params")entry[input.dataset.param]=value;
    }
    if(entry.type==="menu")entry.commands=node.querySelector(".nested").values();
    return entry;
  });
}

async function scaledImage(file,canvas){
  if(file.size>16000000)throw Error("Choose an image under 16 MB.");
  const bitmap=await createImageBitmap(file);
  const side=Math.min(bitmap.width,bitmap.height);
  const ctx=canvas.getContext("2d");
  ctx.clearRect(0,0,128,128);
  ctx.drawImage(bitmap,(bitmap.width-side)/2,(bitmap.height-side)/2,side,side,0,0,128,128);
  bitmap.close();
  canvas.hidden=false;
  for(const q of [.9,.75,.58,.4,.22]){
    const src=canvas.toDataURL("image/jpeg",q);
    if(src.length<=12500)return src;
  }
  throw Error("Choose a simpler photo.");
}

function themeEditor(values){
  const colors={accent:"Accent",background:"Background",title:"Title",menus:"Menus",sentMessage:"Sent message",
    receivedMessage:"Received message",sentReply:"Sent reply",receivedReply:"Received reply",
    accentVariant:"Accent variant",accentVariant2:"Second accent",secondary:"Secondary",secondaryVariant:"Secondary variant"};
  return '<div hidden id="themeEditor"><p>Use warm or green hex colors. Blank keeps the current color.</p>'+
    ["light","dark"].map(mode=>'<details class="more"><summary>'+(mode==="dark"?"Dark":"Light")+' colors</summary><div class="colorFields">'+
       Object.entries(colors).map(([key,label])=>field(label,'<input placeholder="'+esc(values.colors?.[mode]?.[key]?.replace(/^#../,"#")||"#BD451F")+
       '" data-mode="'+mode+'" data-color="'+key+'" pattern="#[0-9a-fA-F]{6}" maxlength="7">')).join("")+'</div></details>').join("")+
    field("Wallpaper · warm monochrome",'<input type="file" id="wallpaperFile" accept="image/jpeg,image/png,image/webp">')+
    '<canvas id="wallpaperPreview" hidden></canvas>'+(values.wallpaper?check("clearWall","Remove wallpaper",false):"")+'</div>';
}

export async function open(gid,section,snap){
  const {role,revision,values:v}=snap;
  const group=roomLabel(gid,snap.name);
  const isDemo=demo(),live=isDemo||snap.live;
  const ctx=`<div class="place">${nameOf(group)} · ${isDemo?"Demo":live?"Live":"Preview"} · ${roleName(role)}</div>`;
  const can=action=>live&&roleRanks[role]>=roleRanks[minimum(action)];
  const note=action=>{
    if((roleRanks[role]||0)<roleRanks[minimum(action)])return `<div class="note warn">Requires ${roleName(minimum(action))}. You can view these settings.</div>`;
    return live?"":'<div class="note">Preview only. Enable Live in Settings to make changes.</div>';
  };
  const local=preferenceHelp[section]?`<p>${preferenceHelp[section]}</p>`:"";
  const act=(label,id="continue",danger=false)=>`<button id="${id}" class="${danger?"danger solid":"primary"}">${label}</button>`;
  const end=html=>`<div class="end">${html?cancel+html:button("close","Close")}</div>`;
  const show=(title,body)=>dialog(title,ctx+body,"nativeGroup");
  const bind=(id,fn)=>{if(el(id))el(id).onclick=fn};
  const roleChoice=(id,selected,list)=>field("Role",choice(id,selected,list));

  function confirm(action,changes,summary,word=keyWord[action]){
    if(!can(action))return showProblem("Check Vena’s role and Live mode.");
    const danger=!!word||action==="kick"||action==="block";
    const label={link:v.url?"Change join role":"Create link",shortLink:"Create short link",invite:"Send invitation",kick:"Remove",role:"Change role",
      approve:"Approve",hide:"Apply",block:"Apply",revoke:"Revoke link",clear:"Clear Vena’s history",leave:"Leave group",delete:"Delete group"}[action]||"Save changes";
    const notice=warning[action]||"";
    const scope=action==="hide"?"Only Vena’s view changes.":"This changes the SimpleX group.";
    const reminder=isDemo?"<p>Demo only.</p>":action==="clear"?"":local||`<p>${scope}</p>`;
    show(label+"?",`${summary}${notice?'<div class="note warn">'+notice+'</div>':""}
      ${reminder}
      ${word?field("Type "+word+" to confirm",input("typed","",10)):""}
      ${end(act(label,"execute",danger))}`);
    bind("execute",async()=>{
      if(!modal.open||dialogView!=="nativeGroup"||Number(toolGroup)!==gid||(!isDemo&&!isLive(gid)))
        return showProblem("Group or mode changed. Open this setting again.");
      const typed=el("f-typed")?.value;
      if(word&&word!==typed)return showProblem("Type "+word+" to confirm.");
      const ok=await send("groupApply",gid,isDemo?"Demo updated":"SimpleX confirmed the change",true,
          {section,action,revision,typed,changes,source:v.via});
      if(!ok)return;
      if(section==="people"){
        roster=null;
        if(tab==="members")await loadRoster(gid);
      }
      if((action==="link"||action==="shortLink"||section==="people")&&Number(toolGroup)===gid&&tab==="manage")await openGroupSection(gid,section);
    });
  }

  if(section==="people"){
    const items=v.members;
    const pending=m=>["pending_review","pending_approval"].includes(m.status);
    const status=m=>pending(m)?esc(m.nameWarning||"Join request"):m.status==="invited"?"Invited":roleName(m.role)+(m.blocked?" · Blocked":"")+(m.hidden?" · Hidden":"");
    show("Manage members",'<div class="memberTools">'+(can("block")?deskBtn("bulkMembers","Select"):"")+(isDemo||roleRanks[role]>=2?deskBtn("former","Former members","plain"):"")+'</div>'+ `<input type="search" id="personFilter" class="wide" placeholder="Find a member" aria-label="Find a member"><div id="rosterList"></div>`);
    bind("bulkMembers",()=>deskBatch(gid));
    bind("former",()=>deskQueue("former",gid));
    const render=()=>{
      const filter=el("personFilter").value.toLowerCase();
      const rows=items.filter(m=>m.name.toLowerCase().includes(filter)).sort((a,b)=>Number(pending(b))-Number(pending(a))||a.name.localeCompare(b.name));
      el("rosterList").innerHTML=rows.length?'<div class="sheet">'+rows.map(m=>`<button class="row" data-person="${m.id}"><span class="rowtext"><strong>${nameOf(m.name)}</strong><small>${status(m)} · #${m.id}</small></span>${icon("right")}</button>`).join("")+'</div>':"<p>No members found.</p>";
    };
    el("personFilter").oninput=render;
    render();
    el("rosterList").onclick=e=>{
      const row=e.target.closest("[data-person]");
      const m=row&&items.find(i=>i.id===Number(row.dataset.person));
      if(!m)return;
      const target={id:m.id,key:m.key};
      const action=pending(m)?"approve":"role";
      const allowed=(roleRanks[role]||0)>=(roleRanks[m.role]||0);
      const list=rolesFor(role,pending(m));
      const title=`<p>${nameOf(m.name)} · #${m.id} · ${status(m)}</p>`;
      const line=(id,text,danger=false)=>`<button class="line ${danger?"bad":""}" id="${id}">${text}${icon("right")}</button>`;
      const normal=activeGroup(m)||m.status==="connected";
      let controls=normal||pending(m)?'<div class="sheet">'+line("profileInfo","Profile & messages")+'</div>':"";
      if(allowed&&can(action)){
        if(m.role==="author")list.author="Author";
        controls+='<div class="inlineAction">'+roleChoice("role",pending(m)?"member":m.role,list)+
          act(pending(m)?"Approve request":"Change role","setRole")+'</div>';
      }else controls+=!allowed?'<div class="note">Higher role protected.</div>':note(action);
      if(live){
        const options=[
          normal&&can("hide")?line("hide",m.hidden?"Show posts to Vena":"Hide posts from Vena"):"",
          normal&&can("block")&&!roleRanks[m.role]?line("block",m.blocked?"Unblock for everyone":"Block for everyone"):"",
          allowed&&can("kick")?line("kick",pending(m)?"Decline request":m.status==="invited"?"Cancel invitation":"Remove member",true):""
        ].join("");
        if(options)controls+='<hr><div class="sheet">'+options+'</div>';
        if(allowed&&!can("kick"))controls+="<p>Removal requires Admin.</p>";
      }
      show(m.name,title+controls);
      bind("profileInfo",()=>deskProfile(gid,m,()=>openGroupSection(gid,"people")));
      const owner=m.role==="owner";
      bind("setRole",()=>{
        const next=el("f-role").value;
        if(!pending(m)&&m.role===next)return showProblem("Choose a different role.");
        const warn=owner||next==="owner";
        confirm(action,{...target,role:next},title+"<p>New role · "+roleName(next)+"</p>"+(warn?'<div class="note warn">Owners can change every setting and delete the group.</div>':""),warn?"OWNER":"");
      });
      bind("hide",()=>confirm("hide",{...target,value:!m.hidden},title+"<p>"+(m.hidden?"Show":"Hide")+" this person’s posts on Vena only.</p>"));
      bind("block",()=>confirm("block",{...target,value:!m.blocked},title+"<p>"+(m.blocked?"Unblock this member for everyone, including blocks set by another moderator.":"Hide future posts from everyone until unblocked.")+"</p>"));
      bind("kick",()=>{
        if(normal&&!owner){
          show("Remove member",title+check("withPosts","Also remove their messages",false)+end(act("Continue")));
          bind("continue",()=>{
            const withPosts=el("f-withPosts").checked;
            confirm("kick",{...target,withPosts},title+"<p>"+(withPosts?"Remove this member. "+deletionText(snap.fullDelete):"Remove this member. Keep their messages.")+"</p>",withPosts?"REMOVE":"");
          });
        }else confirm("kick",target,title+"<p>"+(pending(m)?"Decline this join request.":m.status==="invited"?"Cancel this invitation.":"Remove this member.")+"</p>",owner?"OWNER":"");
      });
    };
    return;
  }
  if(section==="link"){
    const showLink=v.url?field("Invitation link",'<input id="groupLink" readonly value="'+esc(v.url)+'">')+
      '<div class="buttonRow">'+(v.full!==v.url?'<button id="fullLink">Full link</button>':can("shortLink")?'<button id="shortLink">Create short link</button>':"")+'<button id="qrLink">QR code</button><button id="copyLink">Copy link</button></div>':"<p>Vena has no group link for this group.</p>";
    show("Group link",showLink+note("link")+`<fieldset ${can("link")?"":"disabled"}>${field("People join as",choice("role",v.role||"member",{observer:"Observer",member:"Member"}))}</fieldset>`+
      end(can("link")?((v.url?'<button class="danger" id="revoke">Revoke</button>':"")+act(v.url?"Change role":"Create link")):""));
    bind("qrLink",()=>deskQR(gid,snap,el("groupLink").value===v.full,()=>openGroupSection(gid,"link")));
    bind("copyLink",async()=>{const link=el("groupLink");try{await navigator.clipboard.writeText(link.value);if(el("copyLink"))el("copyLink").textContent="Copied"}catch{link.select()}});
    bind("fullLink",()=>{const full=el("groupLink").value===v.full;el("groupLink").value=full?v.url:v.full;el("fullLink").textContent=full?"Full link":"Short link";el("copyLink").textContent="Copy link"});
    bind("revoke",()=>confirm("revoke",{},""));
    bind("shortLink",()=>confirm("shortLink",{},"<p>Add a short version of Vena’s group link.</p>"));
    bind("continue",()=>{
      const next=el("f-role").value;
      if(next===v.role)return showProblem("Choose a different role.");
      confirm("link",{role:next},"<p>New members using this link join as "+roleName(next)+".</p>");
    });
    return;
  }
  if(section==="invite"){
    const sources=joinedGroups().filter(g=>g.id!==gid);
    const from=sources.length?field("Invite from",'<select id="f-source"><option value="">Vena’s contacts</option>'+
        sources.map(g=>`<option value="${g.id}" ${g.id===v.via?"selected":""}>${esc(roomLabel(g.id))}</option>`).join("")+'</select>'):"";
    show("Invite someone",note("invite")+from+(v.contacts.length?`<fieldset ${can(section)?"":"disabled"}>
      <div class="digest">${v.contacts.map(c=>check("invite"+c.id,esc(c.name)+" · #"+c.id,false)).join("")}</div>
      ${roleChoice("role","member",rolesFor(role))}</fieldset>`+end(can("invite")?act("Continue"):""):"<p>No eligible people here.</p>"));
    if(el("f-source"))el("f-source").onchange=e=>openGroupSection(gid,section,Number(e.target.value)||null);
    bind("continue",()=>{
      const selected=v.contacts.filter(c=>el("f-invite"+c.id).checked),next=el("f-role").value;
      if(!selected.length||selected.length>50)return showProblem("Choose 1 to 50 people.");
      confirm("invite",{ids:selected.map(c=>c.id),role:next},`<p>Invite as ${roleName(next)}${v.via?" via "+nameOf(roomLabel(v.via)):""}.</p>`+
        '<div class="digest">'+selected.map(c=>'<p>'+nameOf(c.name)+' · #'+c.id+'</p>').join("")+'</div>'+
        (next==="owner"?'<div class="note warn">Owners can delete the group.</div>':""),next==="owner"?"OWNER":"");
    });
    return;
  }
  if(keyWord[section]){
    const copy=section==="delete"&&role==="owner"?
      '<p>Optional text download from Vena’s history. Excludes attachments, reports and private chats.</p>'+deskBtn("saveCopy","Save text copy"):"";
    if(can(section))confirm(section,{},copy);
    else show(groupLabelsUI[section],note(section)+`<p>${warning[section]}</p>`+copy+end(""));
    bind("saveCopy",()=>saveConversation(gid));
    return;
  }

  const fields=order[section];
  const missingMenu=section==="advanced"&&!Array.isArray(v.commands);
  const enabled=can(section)&&!missingMenu;
  const extra=section==="admission"?"<p>Review applies to people who use a group link.</p>":
    section==="advanced"?'<p>A <strong>Group rules</strong> button lets members send <code>/rules</code> in the group. Set the answer in <strong>Automatic replies</strong>. Publishing buttons does not turn replies on.</p>':"";
  const sections=section==="permissions"?["sessions","comments"]:[];
  const render=keys=>keys.map(k=>renderField(k,v[k],v)).join("");
  const more=render(sections);
  const editor=missingMenu?"<p>Menu unavailable in SimpleX.</p>":render(fields.filter(k=>!sections.includes(k)))+
    (more?`<details class="more"><summary>Sessions and comments</summary>${more}</details>`:"");
  show(groupLabelsUI[section],local+extra+note(section)+`<fieldset ${enabled?"":"disabled"}>${editor}</fieldset>`+
       end(enabled&&(section!=="tags"||v.available.length)?act("Review changes"):""));
  let photo,loading=false,picture;
  if(section==="tags"&&enabled){
    el("panel").querySelector("fieldset").insertAdjacentHTML("afterend",deskBtn("editLists","Manage lists","plain"));
    bind("editLists",()=>deskLists(gid,snap));
  }
  if(section==="appearance"){
    el("f-theme").onchange=()=>el("themeEditor").hidden=el("f-theme").value!=="custom";
    el("wallpaperFile").onchange=async e=>{
      const file=e.target.files[0];if(!file)return;
      loading=true;picture=undefined;
      try{
        const image=await createImageBitmap(file),canvas=el("wallpaperPreview");
        if(!canvas){image.close();return}
        const scale=Math.min(1,1000/Math.max(image.width,image.height));
        canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
        const ctx=canvas.getContext("2d");ctx.filter="grayscale(1) sepia(0.22)";ctx.drawImage(image,0,0,canvas.width,canvas.height);
        image.close();canvas.hidden=false;
        for(const quality of [.84,.65,.45]){
          const value=canvas.toDataURL("image/jpeg",quality);
          if(value.length<500000){picture=value;break}
        }
        if(!picture)showProblem("Choose a smaller photo.");
        if(el("f-clearWall"))el("f-clearWall").checked=false;
      }catch{showProblem("Choose a valid photo.")}
      finally{loading=false}
    };
  }
  if(el("f-commands")){
    if(enabled){
      const menu=el("f-commands");
      menuEditor(menu,v.commands);
      menu.insertAdjacentHTML("beforebegin",deskBtn("fromReplies","Generate from replies")+
        "<p>Replace the draft with enabled commands. Review before saving. Other buttons will be replaced.</p>");
      bind("fromReplies",async()=>{
        try{
          const {rows}=await query("replies",gid);
          if(!menu.isConnected)return;
          const buttons=rows.filter(r=>r.enabled).map(r=>({type:"command",label:r.label,keyword:r.key}));
          if(!buttons.length)return showProblem("Enable a command in Automatic replies first.");
          menu.replaceChildren();
          menuEditor(menu,buttons);
        }catch(e){if(menu.isConnected)showProblem(e.message)}
      });
    }
    else el("f-commands").textContent=commandSummary(v.commands);
  }
  if(el("picture")){
    const canvas=el("picture");
    if(v.image&&/^data:image\/(png|jpeg);base64,/.test(v.image)){
      try{
        const raw=Uint8Array.from(atob(v.image.split(",")[1]),c=>c.charCodeAt(0));
        const bitmap=await createImageBitmap(new Blob([raw]));
        canvas.getContext("2d").drawImage(bitmap,0,0,128,128);canvas.hidden=false;bitmap.close();
      }catch{}
    }
    if(!canvas.isConnected)return;
    el("f-image").onchange=async e=>{
      const file=e.target.files[0];if(!file)return;
      loading=true;e.target.disabled=true;
      try{photo=await scaledImage(file,canvas);if(canvas.isConnected&&el("f-removeImage"))el("f-removeImage").checked=false}
      catch{if(canvas.isConnected)showProblem("Choose a smaller JPEG, PNG or WebP.")}
      finally{loading=false;e.target.disabled=false}
    };
  }
  for(const k of fields){
    if(el("custom-"+k))el("f-"+k).onchange=e=>el("custom-"+k).hidden=e.target.value!=="custom";
  }
  bind("continue",()=>{
    if(loading)return showProblem("Wait for the image to finish.");
    const changes={},lines=[];
    for(const key of fields){
      const control=el("f-"+key);
      if(!control&&key!=="tags")continue;
      let val;
      if(key==="image"){
        if(el("f-removeImage")?.checked)val="";
        else if(photo)val=photo;
        else continue;
      }else if(key==="commands"){
        val=control.values();
      }else if(key==="tags"){
        val=v.available.filter(t=>el("f-tag"+t.id).checked).map(t=>t.id);
      }else if(control.type==="checkbox")val=control.checked;
      else if(unlimited[key]||typeof v[key]==="number"){
        if(control.value==="custom"){
          const seconds=el("f-"+key+"Seconds");
          if(!seconds.checkValidity()){
            const details=seconds.closest("details");
            if(details)details.open=true;
            seconds.reportValidity();
            return;
          }
          val=seconds.valueAsNumber;
        }else val=control.value==="on"?"on":Number(control.value);
      }else val=control.value;
      if(key==="theme"&&val==="keep"||JSON.stringify(val)===JSON.stringify(v[key]))continue;
      if(key==="theme"&&val==="custom"){
        changes.colors={light:{},dark:{}};
        for(const input of el("themeEditor").querySelectorAll("[data-color]")){
          const {mode,color}=input.dataset;
          if(!input.value.trim())continue;
          if(!input.reportValidity())return;
          changes.colors[mode][color]=input.value.trim();
        }
        if(el("f-clearWall")?.checked)changes.picture="";
        else if(picture)changes.picture=picture;
        lines.push("<p>Custom colors"+(changes.picture===undefined?"":changes.picture?" and new wallpaper":" and remove wallpaper")+"</p>");
      }
      changes[key]=val;
      const display=x=>{
        if(key==="image")return x?"Image selected":"None";
        if(key==="commands")return commandSummary(x);
        if(key==="tags")return v.available.filter(t=>x.includes(t.id)).map(t=>t.name).join(", ")||"None";
        if(typeof x==="boolean")return x?"On":"Off";
        if(x==="on"&&unlimited[key])return unlimited[key];
        if(typeof x==="number")return Array.from(control.options).find(o=>o.value===String(x))?.text||x+" seconds";
        return choices[key]?.[x]||x||"Empty";
      };
      const old=key==="theme"?"":key==="commands"?display(v[key])+"\n↓\n":display(v[key])+" → ";
      const actual=key==="image"&&val?"New image":display(val);
      lines.push(`<div class="changeLine"><strong>${names[key]}</strong><div dir="auto">${esc(old+actual)}</div></div>`);
    }
    if(!lines.length)return showProblem("No changes to save.");
    if(changes.history)lines.push('<div class="note warn">New members can see recent group messages.</div>');

    if(changes.fullDelete)lines.push('<div class="note warn">Members can fully delete messages for everyone.</div>');
    confirm(section,changes,lines.join(""));
  });
}
