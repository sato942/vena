// SPDX-License-Identifier: AGPL-3.0-only
// Standalone worker only. Addresses and group member IDs stay on the worker.
// Each visible action is tied to a particular snapshot, never a name or list index.
struct Person {
 string id,identity,name,role,status,ticket;
 bool blocked=false;
 string contact,profile,contactProfile;
 bool connected=false;
 int portrait=0;
 string batchTicket;
 bool same(const Person& other)const{
    return id==other.id && identity==other.identity && name==other.name &&
           role==other.role && status==other.status && blocked==other.blocked &&
           contact==other.contact && profile==other.profile && contactProfile==other.contactProfile;
 }
};
static int level(const string& role){
 const char* roles[]={"observer","author","member","moderator","admin","owner"};
 for(int i=0;i<6;i++)if(role==roles[i])return i+1;
 return 0;
}
static bool active(const string& status){
 return status=="creator"||status=="connected"||status=="complete";
}
static bool pending(const Person& p){
 return p.status=="pending_approval"||p.status=="pending_review";
}
static Person person(J m){
 auto state=type(get(get(m,"activeConn"),"connStatus"));
 return {number(m,"groupMemberId"),field(m,"memberId"),field(m,"localDisplayName"),
         field(m,"memberRole"),field(m,"memberStatus"),"",flag(m,"blockedByAdmin"),
         number(m,"memberContactId"),number(get(m,"memberProfile"),"profileId"),number(m,"memberContactProfileId"),
         state=="ready"||state=="sndReady",pictures::of(get(m,"memberProfile"),true)};
}
static const char *const groupFields[]={"displayName","fullName","shortDescr","description","chatLayout"};
static bool fitsGroupField(int index,const string& value){
 return index==3?fitsDescription(value):value.size()<=4095&&value.find_first_of("\r\n\0",0,3)==string::npos;
}
struct Directory {
 string ref,name,image,photoTicket;
 string details[5];
 Person me;
 bool direct=false,regular=false,channel=false;
 std::vector<Person> people;
 // Check the active account, group and current membership before every update.
 bool fetch(const string& key){
   if(key!=selected||!target(key)||key[0]!='#')return false;
   Answer a("/_members "+key);
   auto g=get(a.result,"group"),info=get(g,"groupInfo");
   if(a.tag!="groupMembers"||number(get(a.result,"user"),"userId")!=user||
      "#"+number(info,"groupId")!=key||!yyjson_is_arr(get(g,"members")))return false;
   ref=key;name=field(info,"localDisplayName");me=person(get(info,"membership"));
   if(!active(me.status)||!digits(me.id)||!level(me.role))return false;
   auto dm=get(get(info,"fullGroupPreferences"),"directMessages");
   auto minimum=field(dm,"role");
   int rank=level(me.role);
   channel=flag(info,"useRelays");
   direct=!me.blocked&&rank>=2&&!channel&&field(dm,"enable")=="on"&&
       (minimum.empty()||(level(minimum)>0&&rank>=level(minimum)));
   regular=digits(me.profile)&&me.profile==me.contactProfile;
   if(rank==6){
      auto profile=get(info,"groupProfile");
      image=field(profile,"image");
      for(int i=0;i<5;i++)details[i]=field(profile,groupFields[i]);
   }
   people.push_back(me);
   size_t i,n;J item;
   yyjson_arr_foreach(get(g,"members"),i,n,item){
     Person p=person(item);
     if(!digits(p.id)||p.id==me.id||"#"+number(item,"groupId")!=key||
        p.status=="removed"||p.status=="deleted"||p.status=="rejected"||
        p.status=="left"||p.status=="unknown"||p.role=="relay")continue;
     people.push_back(std::move(p));
   }
   return true;
 }
 bool canContact(const Person& p)const{
   return direct&&p.id!=me.id&&active(p.status)&&p.connected&&!p.blocked&&!p.identity.empty();
 }
 // 0 view, 1 block, 2 manage, 3 invitation, 4 approve, 5 approve or decline, 6 self.
 int access(const Person& p)const{
   if(p.id==me.id)return 6;
   const int mine=level(me.role),other=level(p.role);
   if(mine<4||me.blocked||other==0)return 0;
   if(pending(p))return mine>=5?5:4;
   if(other>mine)return 0;
   if(p.status=="invited")return mine>=5?3:0;
   if(!active(p.status))return 0;
   return mine>=5?2:1;
 }
};
static Directory roster;
static std::vector<Person> candidates;
struct InvitationScope {string ref,name;Person me;};
static InvitationScope invitation;
static unsigned long long serial=0;
struct LinkSnapshot {string ref,id,role,ticket;};
static LinkSnapshot lastLink;
namespace permissions {static void clear();}
namespace groupMenu {static void clear();}
static void clearPeople(){roster={};candidates.clear();invitation={};lastLink={};permissions::clear();groupMenu::clear();}
static bool sameUser(const Answer& a){return number(get(a.result,"user"),"userId")==user;}
static bool canGrant(const Person& me,const string& role,bool approve=false){
 const int mine=level(me.role),rank=level(role);
 // The core can report Author but its memberRole command parser rejects it.
 if(me.blocked||!active(me.status)||!rank||role=="author")return false;
 return (mine>=5&&rank<=mine)||(approve&&mine==4&&rank<=3);
}
static bool listPeople(const string& ref){
 Directory fresh;
 if(!fresh.fetch(ref)){
    clearPeople();notice(6,"Members unavailable. Refresh this group.",16,ref);return false;
 }
 // Pending requests first. Keep the core's order within each role.
 std::stable_sort(fresh.people.begin(),fresh.people.end(),[](const Person&a,const Person&b){
    if(pending(a)!=pending(b))return pending(a);
    return level(a.role)>level(b.role);
 });
 Event e{10};e.head.text[0]=ref;e.head.text[1]=fresh.name;
 e.head.num[0]=level(fresh.me.role);
 if(fresh.me.role=="owner"){
    fresh.photoTicket=fresh.ref==roster.ref&&fresh.name==roster.name&&fresh.me.same(roster.me)&&fresh.image==roster.image?
       roster.photoTicket:to_string(++serial);
    e.head.text[7]=fresh.photoTicket;
    e.head.num[6]=!fresh.image.empty();e.head.num[8]=pictures::remember(fresh.image);
    for(int i=0;i<5;i++){
       auto& value=fresh.details[i];
       // The native field is single-line. Never offer a truncated edit.
       if(!fitsGroupField(i,value))e.head.num[i+1]=1;
       else e.head.text[i+2]=value;
    }
 }
 // Keep single-person confirmations bound to one roster refresh. During a
 // longer multi-selection, an unrelated join can leave unchanged rows valid.
 std::unordered_map<string,const Person*> prior;
 if(fresh.ref==roster.ref&&fresh.name==roster.name&&fresh.me.same(roster.me)&&fresh.channel==roster.channel)
    for(const auto& p:roster.people)if(!p.batchTicket.empty())prior.emplace(p.id,&p);
 for(auto& p:fresh.people){
    Row r;
    p.ticket=to_string(++serial);
    r.text[0]=p.ticket;r.text[1]=p.name;r.text[2]=p.role;
    r.text[3]=pending(p)?"Request":p.status=="invited"?"Invited":
        p.blocked?"Blocked":active(p.status)?"":"Connecting";
    r.num[0]=fresh.access(p);r.num[1]=p.blocked;
    if(r.num[0]==1||r.num[0]==2){
       auto old=prior.find(p.id);
       p.batchTicket=old!=prior.end()&&old->second->same(p)?old->second->batchTicket:to_string(++serial);
       r.text[4]=p.batchTicket;
    }
    r.num[8]=p.portrait;
    if(p.id!=fresh.me.id&&active(p.status)){
       r.num[2]=digits(p.contact)?1:fresh.canContact(p)?2:0;
       r.num[3]=fresh.canContact(p)&&fresh.regular;
    }
    e.rows.push_back(std::move(r));
 }
 roster=std::move(fresh);publish(std::move(e));return true;
}
static std::vector<Person> contacts(){
 std::vector<Person> result;
 Answer a("/_contacts "+user);
 if(a.tag!="contactsList"||number(get(a.result,"user"),"userId")!=user)return result;
 size_t i,n;J item;
 yyjson_arr_foreach(get(a.result,"contacts"),i,n,item){
    auto status=type(get(get(item,"activeConn"),"connStatus"));
    auto id=number(item,"contactId");
    if(digits(id)&&(status=="ready"||status=="sndReady")&&!flag(item,"contactDeleted"))
       result.push_back({id,number(item,"contactProfileId"),field(item,"localDisplayName"),"member","contact",""});
 }
 return result;
}
// A batch is a single SDK operation. Validate the entire selection before sending
// and match the exact set of returned members, in any order, before reporting success.
static bool membersConfirmed(J result,const string& tag,const string& action,std::unordered_set<string> expected){
 auto members=get(result,"members");
 if(expected.empty()||yyjson_arr_size(members)!=expected.size())return false;
 size_t i,n;J m;
 yyjson_arr_foreach(members,i,n,m)if(!expected.erase(number(m,"groupMemberId")))return false;
 if(tag=="membersRoleUser")return field(result,"toRole")==action;
 if(tag=="membersBlockedForAllUser")return yyjson_is_bool(get(result,"blocked"))&&flag(result,"blocked")== (action=="block");
 return tag=="userDeletedMembers"&&yyjson_is_bool(get(result,"withMessages"))&&flag(result,"withMessages")== (action=="removePosts");
}
static bool batchAction(const Job& job,const Directory& now){
 const auto& ref=job.ref;
 auto reject=[&](const string& why){
    listPeople(ref);notice(6,why,job.op,ref);return false;
 };
 auto stale=[&](){return reject("Membership changed. Select again.");};
 if(roster.ref!=ref||roster.name!=now.name||!roster.me.same(now.me)||roster.channel!=now.channel)return stale();
 const auto action=job.body=="owner:OWNER"?string("owner"):job.body;
 bool block=action=="block"||action=="unblock",remove=action=="remove"||action=="removePosts";
 if(!block&&!remove&&(!canGrant(now.me,action)||job.body=="owner"))return reject("Check the selected role.");
 std::unordered_map<string,const Person*> shown,current;
 for(const auto& p:roster.people)if(!p.batchTicket.empty())shown.emplace(p.batchTicket,&p);
 for(const auto& p:now.people)current.emplace(p.id,&p);
 std::unordered_set<string> ids;
 string targets;
 size_t pos=0;
 while(true){
    auto end=job.item.find(',',pos);
    auto ticket=shown.find(job.item.substr(pos,end-pos));
    if(ticket==shown.end())return stale();
    const Person& p=*ticket->second;
    auto match=current.find(p.id);
    if(match==current.end()||!p.same(*match->second)||!ids.emplace(p.id).second)return stale();
    auto access=now.access(p);
    if(block){
       if((access!=1&&access!=2)||p.blocked==(action=="block"))return stale();
    }else if(access!=2||p.role==action)return stale();
    if(!targets.empty())targets+=',';
    targets+=p.id;
    if(end==string::npos)break;
    pos=end+1;
 }
 if(ids.size()<2)return reject("Select at least two members.");
 string cmd,tag,done;
 auto target=ref+" "+targets;
 if(block){
    cmd="/_block "+target+" blocked="+(action=="block"?"on":"off");
    tag="membersBlockedForAllUser";done=action=="block"?"Members blocked for everyone.":"Members unblocked.";
 }else if(remove){
    cmd="/_remove "+target+(action=="removePosts"?" messages=on":"");
    tag="userDeletedMembers";done="Members removed.";
 }else{
    cmd="/_member role "+target+" "+action;tag="membersRoleUser";done="Roles changed.";
 }
 Answer result(cmd);
 bool ok=result.tag==tag&&sameUser(result)&&"#"+number(get(result.result,"groupInfo"),"groupId")==ref&&
    membersConfirmed(result.result,tag,action,std::move(ids));
 listPeople(ref);
 notice(ok?5:6,ok?done:"Unconfirmed. Check members before retrying.",job.op,ref);
 return true;
}
static bool peopleAction(const Job& job){
 const auto& ref=job.ref;
 const auto pos=job.body.find(':');
 const auto action=job.body.substr(0,pos);
 const auto role=pos==string::npos?string():job.body.substr(pos+1);
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(job.op==16&&ref.empty()){clearPeople();return false;}
 if(ref!=selected||!target(ref)||ref[0]!='#')return fail("Reopen this group.");
 if(job.op==16){listPeople(ref);return false;}
 if(job.op==17){
    candidates.clear();invitation={};
    Directory group;
    if(!group.fetch(ref)||level(group.me.role)<5||group.me.blocked)return fail("Admin access required.");
    if(group.channel)return fail("Share the channel link instead.");
    if(!group.regular)return fail("Use your regular profile to invite people.");
    invitation={ref,group.name,group.me};
    candidates=contacts();
    Event e{11};e.head.text[0]=ref;e.head.text[1]=group.name;
    e.head.num[0]=level(group.me.role);
    std::unordered_set<string> existing;
    for(const auto& m:group.people)
       if(!m.contact.empty()&&(active(m.status)||pending(m)||m.status=="invited"))existing.insert(m.contact);
    for(auto& p:candidates){
       if(existing.count(p.id))continue;
       Row r;p.ticket=to_string(++serial);r.text[0]=p.ticket;r.text[1]=p.name;
       e.rows.push_back(std::move(r));
    }
    publish(std::move(e));return false;
 }
 if(job.item.empty())return fail("Select a member again.");
 Directory now;
 if(!now.fetch(ref))return fail("Check your membership and try again.");
 if(job.op==131)return batchAction(job,now);
 string cmd,tag,done,expected;
 if(job.op==18){
    if(now.channel)return fail("Share the channel link instead.");
    if(action!="invite"||!canGrant(now.me,role))return fail("Check your invitation role.");
    if(!now.regular||invitation.ref!=ref||invitation.name!=now.name||!invitation.me.same(now.me))
       return fail("Group changed. Choose again.");
    auto current=contacts();
    for(const auto& p:candidates)if(p.ticket==job.item)
       for(const auto& c:current)if(c.same(p)){
          for(const auto& m:now.people)if(m.contact==p.id&&(active(m.status)||pending(m)||m.status=="invited"))
             return fail("Already invited or in this group.");
          expected=p.id;cmd="/_add "+ref+" "+p.id+" "+role;
       }
    if(cmd.empty())return fail("Contact changed. Choose again.");
    candidates.clear();invitation={};
    tag="sentGroupInvitation";done="Invitation sent.";
 }else{
    if(pos!=string::npos&&action!="approve")return fail("Check the selected action.");
    auto stale=[&](){listPeople(ref);return fail("Membership changed. Select again.");};
    if(roster.ref!=ref||roster.name!=now.name||!roster.me.same(now.me))return stale();
    const Person* found=nullptr;
    for(const auto& p:roster.people)if(p.ticket==job.item){found=&p;break;}
    if(!found)return stale();
    const auto& p=*found;
    if(std::none_of(now.people.begin(),now.people.end(),[&](const Person& c){return c.same(p);}))return stale();
    int access=now.access(p);
    expected=p.id;
    auto target=ref+" "+p.id;
    if(action=="leave"&&access==6){
       cmd="/_leave "+ref;tag="leftMemberUser";done="You left the group.";
    }else if(action=="approve"&&(access==4||access==5)&&canGrant(now.me,role,true)){
       cmd="/_accept member "+target+" "+role;tag="memberAccepted";done="Request approved.";
    }else if((action=="remove"&&(access==2||access==3||access==5))||(action=="removePosts"&&access==2)){
       cmd="/_remove "+target+(action=="removePosts"?" messages=on":"");tag="userDeletedMembers";
       done=access==5?"Request declined.":access==3?"Invitation withdrawn.":"Member removed.";
    }else if((access==1||access==2)&&action==(p.blocked?"unblock":"block")){
       cmd="/_block "+target+" blocked="+(p.blocked?"off":"on");
       tag="membersBlockedForAllUser";done=p.blocked?"Member unblocked.":"Member blocked for everyone.";
    }else if((access==2||access==3)&&canGrant(now.me,action)&&action!=p.role){
       cmd="/_member role "+target+" "+action;tag="membersRoleUser";done="Role changed.";
    }else return fail("That action is unavailable.");
 }
 Answer result(cmd);
 bool ok=result.tag==tag&&sameUser(result)&&"#"+number(get(result.result,"groupInfo"),"groupId")==ref;
 if(ok&&(tag=="membersRoleUser"||tag=="membersBlockedForAllUser"||tag=="userDeletedMembers")){
    ok=membersConfirmed(result.result,tag,action,{expected});
 }else if(ok&&tag=="sentGroupInvitation"){
    ok=number(get(result.result,"contact"),"contactId")==expected&&field(get(result.result,"member"),"memberRole")==role;
 }else if(ok&&tag=="memberAccepted"){
    auto member=get(result.result,"member");
    ok=number(member,"groupMemberId")==expected;
    if(field(member,"memberStatus")=="pending_review")done="Sent for moderator review.";
    else ok=ok&&field(member,"memberRole")==role;
 }
 if(!ok)return fail("Change unconfirmed. Refresh before trying again.");
 if(action=="leave")clearPeople();
 else if(roster.ref==ref)listPeople(ref);
 notice(5,done,job.op,ref);return true;
}
static bool groupLinkAction(const Job& job){
 const auto& ref=job.ref;
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(ref!=selected||!target(ref)||ref[0]!='#')return fail("Reopen the group.");
 Answer check("/_get chat "+ref+" count=1");
 auto group=get(get(get(check.result,"chat"),"chatInfo"),"groupInfo"),me=get(group,"membership");
 if(check.tag!="apiChat"||!sameUser(check)||"#"+number(group,"groupId")!=ref||
    !active(field(me,"memberStatus"))||level(field(me,"memberRole"))<5)return fail("Check your group role.");
 if(flag(group,"useRelays"))return fail("Share the channel link instead.");
 Answer old("/_get link "+ref);
 bool missing=old.storeError=="groupLinkNotFound";
 if(!missing&&old.tag!="groupLink")return fail("Could not check the link. Check your role.");
 auto existing=get(old.result,"groupLink");
 auto id=field(existing,"groupLinkId"),role=field(existing,"acceptMemberRole");
 std::unique_ptr<Answer> update;
 J result=existing;
 if(job.op!=11){
    if(lastLink.ref!=ref||job.item!=lastLink.ticket||lastLink.id!=id||lastLink.role!=role||
       missing!=(job.op==21)||(!missing&&id.empty()))return fail("Link changed. Open Invite again.");
    if(job.op==23){
       Answer del("/_delete link "+ref);
       if(del.tag!="groupLinkDeleted")return fail("Revocation unconfirmed. Check the link.");
       lastLink={};
       notice(5,"Group link revoked.",23,ref);return true;
    }
    if(job.body!="member"&&job.body!="observer")return fail("Choose a link role.");
    update.reset(new Answer((missing?"/_create link ":"/_set link role ")+ref+" "+job.body));
    if(update->tag!=(missing?"groupLinkCreated":"groupLink"))return fail("Link change unconfirmed. Check your role.");
    result=get(update->result,"groupLink");
    if(field(result,"acceptMemberRole")!=job.body)return fail("Check the link role in SimpleX.");
    missing=false;
 }
 auto inv=get(result,"connLinkContact");
 auto address=field(inv,"connShortLink");if(address.empty())address=field(inv,"connFullLink");
 if(!missing&&(address.empty()||field(result,"groupLinkId").empty()))return fail("Could not read the link.");
 lastLink={ref,field(result,"groupLinkId"),field(result,"acceptMemberRole"),to_string(++serial)};
 Event e{7};e.head.num[0]=job.op;e.head.text[0]=address;e.head.text[1]=ref;
 e.head.text[2]=lastLink.role;e.head.text[3]=lastLink.ticket;
 publish(std::move(e));return false;
}
static bool editGroupProfile(const Job& job){
 const auto& ref=job.ref;
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(ref!=selected||ref!=roster.ref||roster.me.role!="owner"||roster.me.blocked)
    return fail("Reopen Members to check your role.");
 if(job.item.size()<2||job.item[1]!=':'||job.item[0]<'0'||job.item[0]>'4')
    return fail("Reopen the group profile.");
 int index=job.item[0]-'0';
 const char* key=groupFields[index];
 auto original=job.item.substr(2);
 if(!fitsGroupField(index,original)||original!=roster.details[index])return fail("Group profile changed. Reopen it.");
 static constexpr size_t bytes[]={120,1024,640,8000,8};
 if((index==0&&job.body.empty())||job.body.size()>bytes[index]||!fitsGroupField(index,job.body))
    return fail(index==3?"Shorten the welcome message.":"Choose shorter single-line text.");
 if(index==4&&!job.body.empty()&&job.body!="classic"&&job.body!="terminal")return fail("Choose a layout.");
 if(job.body==original)return fail("No changes to save.");
 Answer a("/_members "+ref);
 auto info=get(get(a.result,"group"),"groupInfo");
 auto profile=get(info,"groupProfile");
 if(a.tag!="groupMembers"||number(get(a.result,"user"),"userId")!=user||"#"+number(info,"groupId")!=ref||
    !roster.me.same(person(get(info,"membership")))||field(info,"localDisplayName")!=roster.name||
    !yyjson_is_obj(profile)||field(profile,key)!=original)return fail("Group profile changed. Reopen it.");
 // Merge a single field into the latest profile. Keep image, admission,
 // preferences, channel settings and other unedited metadata intact.
 auto doc=yyjson_mut_doc_new(nullptr);
 auto copy=yyjson_val_mut_copy(doc,profile);
 yyjson_mut_doc_set_root(doc,copy);
 bool changed=copy&&((index>=2&&job.body.empty())?yyjson_mut_obj_remove_key(copy,key)!=nullptr:
    yyjson_mut_obj_put(copy,yyjson_mut_str(doc,key),yyjson_mut_str(doc,job.body.c_str())));
 auto raw=changed?yyjson_mut_write(doc,0,nullptr):nullptr;
 yyjson_mut_doc_free(doc);
 if(!raw)return fail("Could not update the group.");
 string cmd="/_group_profile "+ref+" "+raw;free(raw);
 Answer result(cmd);
 auto updated=get(result.result,"toGroup");
 if(result.tag!="groupUpdated"||!sameUser(result)||"#"+number(updated,"groupId")!=ref||
    field(get(updated,"groupProfile"),key)!=job.body)
    return fail("Change unconfirmed. Check the group.");
 listPeople(ref);
 notice(5,index==0?"Group renamed.":"Group profile updated.",24,ref);return true;
}
