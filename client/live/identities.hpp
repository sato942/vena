// SPDX-License-Identifier: AGPL-3.0-only
// The controller belongs to the command worker. Profile choices are freshly
// resolved here. Never pass a password hash or a hidden profile to the view.
struct Identity {
 string id,stamp,name,full,ticket;
 bool current=false;
 string image;
 bool same(const Identity& other)const{
    return id==other.id&&stamp==other.stamp&&name==other.name&&full==other.full&&current==other.current;
 }
};
struct IdentityBook {
 string active,ticket;
 std::vector<Identity> rows;
 const Identity* find(const string& id)const{
    for(auto& row:rows)if(row.id==id)return &row;
    return nullptr;
 }
 bool read(){
    Answer a("/users");
    auto list=get(a.result,"users");
    if(a.tag!="usersList"||!yyjson_is_arr(list))return false;
    size_t i,n;J entry;
    yyjson_arr_foreach(list,i,n,entry){
       auto p=get(entry,"user"),profile=get(p,"profile");
       bool current=flag(p,"activeUser");
       if(!p||get(p,"viewPwdHash")||flag(p,"userChatRelay")||flag(p,"clientService")){
          if(current)return false;
          continue;
       }
       auto id=number(p,"userId"),agent=field(p,"agentUserId"),cid=number(p,"userContactId");
       // The native 7.1.7.0 core serializes this SDK integer as a decimal string.
       if(yyjson_is_uint(get(p,"agentUserId")))agent=number(p,"agentUserId");
       auto name=field(p,"localDisplayName");
       if(!digits(id)||!digits(agent)||!digits(cid)||name.empty()||find(id))return false;
       if(current){
          if(!active.empty())return false;
          active=id;
       }
       rows.push_back({id,id+"/"+agent+"/"+cid,name,field(profile,"fullName"),"",current,field(profile,"image")});
    }
    if(active.empty())return false;
    Answer who("/user");
    auto me=get(who.result,"user");
    return who.tag=="activeUser"&&flag(me,"activeUser")&&number(me,"userId")==active&&
        !get(me,"viewPwdHash")&&field(me,"localDisplayName")==find(active)->name;
 }
 void show(int op,string deleted=""){
    ticket=to_string(++serial);
    Event e{23};
    e.head.num[0]=op;e.head.text[0]=ticket;e.head.text[1]=find(active)->stamp;e.head.text[2]=std::move(deleted);
    for(auto& p:rows){
       p.ticket=to_string(++serial);
       Row r;
       r.text[0]=p.ticket;r.text[1]=p.name;r.text[2]=p.full;r.num[0]=p.current;
       r.num[8]=pictures::remember(p.image);
       e.rows.push_back(std::move(r));
    }
    publish(std::move(e));
 }
};
static IdentityBook identities;
// Only the active profile's room grants are reachable by the Guard worker.
// Swap after joining it. A return to a profile still checks membership and
// server authorization again and cannot resume an outstanding confirmation.
static std::map<string,decltype(guardSessions)> parkedGuard;
static void resetProfileState(const string& from,const string& to){
 pictures::clear();pictureReview={};
 selected.clear();extraChat.clear();history={};lookup={};
 clearPeople();channels::clear();postBatch::clear();inviteGroups.clear();account={};inspected={};conversation={};
 connection.clear();shareReview.clear();reviewedFile={};pendingFile={};
 if(!guardSessions.empty())parkedGuard[from]=std::move(guardSessions);
 guardSessions.clear();
 auto returning=parkedGuard.find(to);
 if(returning!=parkedGuard.end()){
    guardSessions.swap(returning->second);
    parkedGuard.erase(returning);
 }
 reviewed={};
 networkSnapshot.clear();networkTicket.clear();
}
static bool identityAction(const Job& job){
 auto fail=[&](string message){notice(6,std::move(message),job.op);return false;};
 auto unknown=[](){
    // A missing acknowledgement is not proof that the old account is active.
    // Stop accepting commands and never paint new data over the old identity.
    stopping=true;
    notice(8,"Could not confirm the active profile. Close and reopen Vena.");
    return false;
 };
 IdentityBook before;
 if(!before.read())return fail("Could not check profiles. Try again.");
 if(before.active!=user)return unknown();
 if(job.op==106){
    identities=std::move(before);
    identities.show(106);return false;
 }
 if(fileBusy||hostingBusy||guardBusy)return fail("Wait for the current task to finish.");
 // Completion flags may lead the final posted result. Put those results before
 // the new identity, and never join a busy helper on the window thread.
 if(fileWorker.joinable())fileWorker.join();
 if(guardWorker.joinable())guardWorker.join();
 if(hostingWorker.joinable())hostingWorker.join();
 auto stale=[&](){return fail("Profiles changed. Choose again.");};
 auto old=identities.find(user);
 if(!old||!old->same(*before.find(user)))return stale();
 string cmd,expected,removed,stamp;
 if(job.op==108){
    if(job.item.empty()||job.item!=identities.ticket)return stale();
    if(job.body.empty()||job.body.size()>96)return fail("Choose a shorter display name.");
    cmd="/_create user {\"profile\":{\"displayName\":"+json(job.body)+
        ",\"fullName\":\"\"},\"pastTimestamp\":false,\"userChatRelay\":false,\"clientService\":false}";
 }else{
    const Identity* choice=nullptr;
    for(auto& p:identities.rows)if(p.ticket==job.item&&!job.item.empty())choice=&p;
    if(!choice||choice->current||choice->id==user)return stale();
    auto found=before.find(choice->id);
    if(!found||!choice->same(*found))return stale();
    if(job.op==107){
       expected=choice->id;
       cmd="/_user "+expected;
    }else if(job.op==109){
       if(job.body!=choice->name||(job.ref!="on"&&job.ref!="off"))return fail("Type the exact profile name.");
       removed=choice->id;stamp=choice->stamp;
       cmd="/_delete user "+removed+" del_smp="+job.ref;
    }else return stale();
 }
 Answer result(cmd);
 IdentityBook after;
 if(!after.read())return unknown();
 if(job.op==109){
    if(after.active!=user)return unknown();
    if(!after.find(removed))parkedGuard.erase(stamp);
    if(result.tag!="cmdOk"||after.find(removed))return fail("Deletion unconfirmed. Reopen Profiles.");
    identities=std::move(after);
    identities.show(109,std::move(stamp));return false;
 }
 auto id=number(get(result.result,"user"),"userId");
 if(result.tag!="activeUser"||id!=after.active||id==user||(!expected.empty()&&expected!=id)||
    (job.op==108&&(before.find(id)||after.find(id)->name!=job.body))){
    if(after.active!=user)return unknown();
    return fail(job.op==108?"Try a different display name.":"Could not switch profiles.");
 }
 auto p=after.find(id);
 resetProfileState(old->stamp,p->stamp);
 user=id;identities={};
 Event e{24};e.head.num[0]=job.op;e.head.text[0]=p->name;e.head.text[1]=p->stamp;
 e.head.num[8]=pictures::remember(p->image);
 publish(std::move(e));
 return true;
}
