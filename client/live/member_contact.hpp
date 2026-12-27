// SPDX-License-Identifier: AGPL-3.0-only
// Standalone Personal. The core owns the links. The interface receives short-lived
// choices and never assembles a command from a member's name or contact address.
struct InviteGroup {
 string ref,name,ticket,source;
 Person me;
};
static std::vector<InviteGroup> inviteGroups;
static bool inviteGroupInfo(J group,const string& source,InviteGroup& out){
 auto me=person(get(group,"membership"));
 out.ref="#"+number(group,"groupId");
 out.name=field(group,"localDisplayName");
 if(!target(out.ref)||out.ref==source||out.name.empty()||flag(group,"useRelays")||
    !active(me.status)||level(me.role)<5||me.blocked||!digits(me.profile)||me.profile!=me.contactProfile)return false;
 out.me=std::move(me);return true;
}
static bool memberContactAction(const Job& job){
 const auto& ref=job.ref;
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(!target(ref)||ref!=selected)return fail("Open the chat again.");
 if(job.op==105){
    if(ref[0]!='@'||!target(job.body)||job.body[0]!='#')return fail("Review the request again.");
    auto row=directoryChat(ref);
    if(row.num[0]!=4||row.text[5]!=job.body)return fail("This request changed.");
    Answer a("/_accept member contact "+ref);
    if(a.tag!="memberContactAccepted"||!sameUser(a)||"@"+number(get(a.result,"contact"),"contactId")!=ref)
       return fail("Could not confirm acceptance. Refresh the chat.");
    notice(5,"Connecting…",job.op,ref);return true;
 }
 Directory group;
 if(ref!=roster.ref||job.item.empty()||!group.fetch(ref)||group.name!=roster.name||
    !group.me.same(roster.me))return fail("Membership changed. Select again.");
 auto prior=std::find_if(roster.people.begin(),roster.people.end(),[&](const Person& p){return p.ticket==job.item;});
 if(prior==roster.people.end())return fail("Select this member again.");
 auto current=std::find_if(group.people.begin(),group.people.end(),[&](const Person& p){return p.same(*prior);});
 if(current==group.people.end()||!active(current->status)||current->id==group.me.id)
    return fail("Membership changed. Select again.");
 const Person& p=*current;
 const string unavailable="Direct messages unavailable for this member.";
 if(job.op==103||job.op==104){
    if(!group.canContact(p)||!group.regular)return fail("You can’t invite through this group.");
    if(job.op==103){
       inviteGroups.clear();
       Answer a("/_groups "+user);
       auto list=get(a.result,"groups");
       if(a.tag!="groupsList"||!sameUser(a)||!yyjson_is_arr(list))return fail("Could not load groups.");
       Event e{22};e.head.num[0]=103;e.head.text[0]=ref;e.head.text[1]=job.item;
       size_t i,n;J entry;
       yyjson_arr_foreach(list,i,n,entry){
          InviteGroup g;
          if(!inviteGroupInfo(entry,ref,g))continue;
          g.source=job.item;g.ticket=to_string(++serial);
          Row r;r.text[0]=g.ticket;r.text[1]=g.name;r.text[2]=g.me.role;
          inviteGroups.push_back(std::move(g));
          e.rows.push_back(std::move(r));
       }
       publish(std::move(e));return false;
    }
    auto options=std::move(inviteGroups);
    inviteGroups.clear();
    auto pos=job.body.find(':');
    if(pos==string::npos)return fail("Choose the group again.");
    auto role=job.body.substr(pos+1);
    for(const auto& g:options)if(g.ticket==job.body.substr(0,pos)&&g.source==job.item){
       Answer a("/_members "+g.ref);
       auto dest=get(a.result,"group");
       InviteGroup fresh;
       if(a.tag!="groupMembers"||!sameUser(a)||!inviteGroupInfo(get(dest,"groupInfo"),ref,fresh)||
          g.ref!=fresh.ref||g.name!=fresh.name||!fresh.me.same(g.me))return fail("Group changed. Choose again.");
       if(!canGrant(fresh.me,role))return fail("Check your invitation role.");
       size_t i,n;J item;
       yyjson_arr_foreach(get(dest,"members"),i,n,item){
          Person member=person(item);
          if((active(member.status)||pending(member)||member.status=="invited")&&
             ((digits(p.contact)&&p.contact==member.contact)||(digits(p.profile)&&member.profile==p.profile)))
             return fail("Already invited or in this group.");
       }
       Answer sent("/_add "+g.ref+" "+ref+" "+p.id+" "+role);
       if(sent.tag!="sentGroupInvitationViaGroup"||!sameUser(sent)||
          "#"+number(get(sent.result,"groupInfo"),"groupId")!=g.ref||
          "#"+number(get(sent.result,"viaGroupInfo"),"groupId")!=ref||
          number(get(sent.result,"viaMember"),"groupMemberId")!=p.id||
          field(get(sent.result,"member"),"memberRole")!=role)return fail("Invitation unconfirmed. Check the destination.");
       notice(5,"Invitation sent.",job.op,ref);return true;
    }
    return fail("Choose the group again.");
 }
 string contact=p.contact;
 bool prepared=false;
 if(digits(contact)){
    Answer chat("/_get chat @"+contact+" count=1");
    auto info=get(get(chat.result,"chat"),"chatInfo");
    auto c=get(info,"contact");
    if(chat.tag!="apiChat"||!sameUser(chat)||type(info)!="direct"||number(c,"contactId")!=contact)
       return fail("Could not check the contact.");
    // A previous send can stop after creation. Resume that exact binding only.
    prepared=number(c,"contactGroupMemberId")==p.id&&!flag(c,"contactGrpInvSent")&&
       field(c,"contactStatus")=="active"&&!get(c,"groupDirectInv")&&
       type(get(get(c,"activeConn"),"connStatus"))=="new";
    if(!prepared){
       if(job.op!=101||describe(info).text[0]!="@"+contact)return fail("Check the existing chat.");
       extraChat="@"+contact;
       notice(5,"",job.op,extraChat);return true;
    }
 }
 if(!group.canContact(p))return fail(unavailable);
 if(job.op==101){
    Event e{22};e.head.num[0]=101;e.head.text[0]=ref;e.head.text[1]=job.item;
    e.head.text[2]=group.me.name;
    publish(std::move(e));return false;
 }
 if(job.op!=102||job.body.size()>4000)return fail("Use a shorter message.");
 auto matches=[&](const Answer& a){
    auto m=get(a.result,"member");
    return sameUser(a)&&"#"+number(get(a.result,"groupInfo"),"groupId")==ref&&
        number(m,"groupMemberId")==p.id&&field(m,"memberId")==p.identity;
 };
 if(!prepared){
    Answer created("/_create member contact "+ref+" "+p.id);
    auto c=get(created.result,"contact");
    contact=number(c,"contactId");
    if(created.tag!="newMemberContact"||!matches(created)||!digits(contact)||
       number(c,"contactGroupMemberId")!=p.id||flag(c,"contactGrpInvSent"))
       return fail("Could not prepare this chat. Refresh Members.");
 }
 Answer sent("/_invite member contact @"+contact+
     (job.body.empty()?"":" json {\"type\":\"text\",\"text\":"+json(job.body)+"}"));
 auto c=get(sent.result,"contact");
 if(sent.tag!="newMemberContactSentInv"||!matches(sent)||number(c,"contactId")!=contact||
    !flag(c,"contactGrpInvSent")){
    listPeople(ref);
    return fail("Request unconfirmed. Check Members before retrying.");
 }
 extraChat="@"+contact;
 notice(5,"Chat requested.",job.op,extraChat);return true;
}
