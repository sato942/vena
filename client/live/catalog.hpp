// SPDX-License-Identifier: AGPL-3.0-only
// Standalone only. Keep the directory off the startup and event refresh paths.
static bool directoryRequest(const Job& job){
 const bool groups=job.op!=91, mutual=job.op==93;
 auto fail=[&](){notice(6,"Could not load the list. Try again.",job.op,job.ref);return false;};
 if(mutual&&(job.ref!=selected||!target(job.ref)||job.ref[0]!='@'))return fail();
 Answer a((groups?"/_groups ":"/_contacts ")+user+(mutual?" "+job.ref:""));
 auto list=get(a.result,groups?"groups":"contacts");
 if(a.tag!=(groups?"groupsList":"contactsList")||number(get(a.result,"user"),"userId")!=user||!yyjson_is_arr(list))return fail();
 Event e{19};e.head.num[0]=job.op;e.head.text[0]=job.ref;
 size_t i,n;J item;
 yyjson_arr_foreach(list,i,n,item){
    Row r;
    auto profile=get(item,groups?"groupProfile":"profile");
    r.num[8]=pictures::of(profile,true);
    r.text[0]=(groups?"#":"@")+number(item,groups?"groupId":"contactId");
    r.text[1]=field(item,"localDisplayName");
    if(!target(r.text[0])||r.text[1].empty())continue;
    r.text[3]=field(profile,"fullName");
    r.text[4]=field(profile,"displayName");
    if(groups){
       auto me=get(item,"membership");
       auto state=field(me,"memberStatus");
       r.text[2]=active(state)?field(me,"memberRole"):state=="invited"?"Invitation":
           state.find("pending")==0?"Awaiting approval":state;
    }else{
       auto state=field(item,"contactStatus");
       auto conn=get(item,"activeConn");
       if(state=="deletedByUser"||state=="deleted")r.text[2]="History only";
       else if(!conn)r.text[2]="No connection";
       else if(get(conn,"customUserProfileId"))r.text[2]="Incognito";
       else r.text[2]="Contact";
    }
    e.rows.push_back(std::move(r));
 }
 std::stable_sort(e.rows.begin(),e.rows.end(),[](const Row& a,const Row& b){return a.text[1]<b.text[1];});
 publish(std::move(e));return false;
}
static const char* const prefKeys[]={"timedMessages","fullDelete","reactions","voice","files","calls","sessions"};
static int prefIndex(const string& key){
 for(int i=0;i<7;i++)if(key==prefKeys[i])return i;
 return -1;
}
// Custom data is replaced as a whole. Keep foreign keys (including exact JSON
// number tokens) on the worker. The UI only sees this client's own string.
static constexpr char noteKey[]="app.vena.personal.note";
static bool validNote(const string& text){
 return text.size()<=960&&text.find_first_of("\n\r\0",0,3)==string::npos&&
    std::count_if(text.begin(),text.end(),[](unsigned char c){return (c&0xc0)!=0x80;})<=240;
}
static bool mergeNote(const string& data,const string& note,string& result){
 if(!validNote(note)||data.empty())return false;
 auto src=yyjson_read(data.data(),data.size(),YYJSON_READ_NUMBER_AS_RAW);
 if(!src)return false;
 auto d=yyjson_mut_doc_new(nullptr);
 auto root=yyjson_val_mut_copy(d,yyjson_doc_get_root(src));
 bool ok=yyjson_mut_is_obj(root);
 if(ok){
    yyjson_mut_doc_set_root(d,root);
    yyjson_mut_obj_remove_key(root,noteKey);
    if(!note.empty())ok=yyjson_mut_obj_add_str(d,root,noteKey,note.c_str());
    if(ok&&yyjson_mut_obj_size(root)){
       auto raw=yyjson_mut_write(d,0,nullptr);
       if(raw){result=raw;free(raw);}else ok=false;
    }else result.clear();
 }
 yyjson_mut_doc_free(d);yyjson_doc_free(src);
 return ok;
}
struct ConversationData {
 string ref,name,title,full,bio,identity,created,profile,connectionId,role,status,ticket,prefs,memberId;
 string customData,note;
 bool writable=false,incognito=false,group=false,archived=false;
 int receive=0,send=0,removal=0;
 std::vector<Row> features;
 bool read(const string& key){
    if(!target(key)||key!=selected)return false;
    ref=key;group=key[0]=='#';
    Answer a(group?"/_get chat "+key+" count=1":"/_info "+key,YYJSON_READ_NUMBER_AS_RAW);
    if(a.tag!=(group?"apiChat":"contactInfo")||number(get(a.result,"user"),"userId")!=user)return false;
    auto info=get(get(a.result,"chat"),"chatInfo");
    auto obj=group?get(info,"groupInfo"):get(a.result,"contact");
    if(number(obj,group?"groupId":"contactId")!=key.substr(1))return false;
    auto data=get(obj,"customData"),saved=get(data,noteKey);
    if(!data)customData="{}";
    else if(yyjson_is_obj(data)&&(!saved||(yyjson_is_str(saved)&&validNote(str(saved))))){
       customData=encoded(data);
       note=str(saved);
    }
    auto p=get(obj,group?"groupProfile":"profile");
    name=field(obj,"localDisplayName");title=field(p,"displayName");full=field(p,"fullName");
    bio=field(p,"shortDescr");
    auto longText=field(p,"description");
    if(!longText.empty()&&longText!=bio){
       if(!bio.empty())bio+="\n\n";
       bio+=longText;
    }
    created=field(obj,"createdAt");
    if(name.empty()||!p)return false;
    if(group){
       auto self=get(obj,"membership");
       auto me=person(self);
       incognito=digits(me.profile)&&digits(me.contactProfile)&&me.profile!=me.contactProfile;
       role=field(self,"memberRole");status=field(self,"memberStatus");
       memberId=field(self,"memberId");
       identity=field(get(self,"memberProfile"),"displayName");
       if(active(status)&&role=="owner")removal=3;
       else if(status=="left"||status=="removed"||status=="deleted"||status=="rejected")removal=2;
       return !memberId.empty()&&!status.empty();
    }
    auto conn=get(obj,"activeConn"),custom=get(a.result,"customUserProfile");
    connectionId=number(conn,"connId");
    profile=number(p,"profileId");
    incognito=custom||get(conn,"customUserProfileId");
    identity=field(get(get(a.result,"user"),"profile"),"displayName");
    if(incognito)identity=field(custom,"displayName");
    auto stats=get(a.result,"connectionStats_");if(!stats)stats=get(a.result,"connectionStats");
    receive=static_cast<int>(yyjson_arr_size(get(stats,"rcvQueuesInfo")));
    send=static_cast<int>(yyjson_arr_size(get(stats,"sndQueuesInfo")));
    status=field(obj,"contactStatus");
    archived=status=="deletedByUser"||status=="deleted";
    auto state=type(get(conn,"connStatus"));
    writable=status=="active"&&digits(connectionId)&&(state=="ready"||state=="sndReady");
    if(archived)removal=2;
    else if(conn&&status=="active")removal=1;
    auto settings=get(obj,"userPreferences"),merged=get(obj,"mergedPreferences");
    prefs=encoded(settings);
    for(auto key:prefKeys){
       auto entry=get(merged,key);
       if(!entry)continue;
       auto current=get(settings,key),mine=get(get(entry,"userPreference"),"preference");
       auto enabled=get(entry,"enabled");
       Row row;
       row.text[0]=key;
       row.text[1]=field(current,"allow");
       row.text[2]=field(mine,"allow");
       row.text[3]=field(get(entry,"contactPreference"),"allow");
       if(get(current,"ttl"))row.text[4]=number(current,"ttl");
       row.num[0]=flag(enabled,"forUser");row.num[1]=flag(enabled,"forContact");
       features.push_back(std::move(row));
    }
    return true;
 }
 bool matches(const ConversationData& a)const{
    return ref==a.ref&&name==a.name&&title==a.title&&created==a.created&&profile==a.profile&&
       identity==a.identity&&incognito==a.incognito&&connectionId==a.connectionId&&status==a.status&&
       role==a.role&&memberId==a.memberId&&removal==a.removal&&prefs==a.prefs;
 }
 void display(int op){
    ticket=to_string(++serial);
    Event e{20};auto& h=e.head;
    h.text[0]=ref;h.text[1]=name;h.text[2]=full;
    h.text[3]=bio.size()>16000||bio.find('\0')!=string::npos?"View this description in SimpleX.":bio;
    h.text[4]=ticket;h.text[5]=identity;h.text[6]=role;h.text[7]=status;h.text[8]=title;
    h.text[9]=created.substr(0,10);
    h.num[0]=op;h.num[1]=writable;h.num[2]=incognito;h.num[3]=receive;h.num[4]=send;h.num[5]=removal;
    h.num[6]=!customData.empty();
    e.rows=features;
    if(!note.empty()){
       Row r;r.text[0]=noteKey;r.text[1]=note;e.rows.push_back(std::move(r));
    }
    publish(std::move(e));
 }
};
static ConversationData conversation;
static string changedPreferences(const ConversationData& before,const string& key,const string& choice,const string& ttl){
 if(prefIndex(key)<0||(choice!="default"&&choice!="no"&&choice!="yes"&&choice!="always"))return {};
 bool available=false;
 for(const auto& row:before.features)if(row.text[0]==key)available=true;
 if(!available)return {};
 if(key=="timedMessages"&&choice=="always")return {};
 if(!ttl.empty()&&(key!="timedMessages"||choice!="yes"||!digits(ttl)||ttl.size()>9))return {};
 auto src=yyjson_read(before.prefs.data(),before.prefs.size(),0);
 if(!src)return {};
 auto d=yyjson_mut_doc_new(nullptr);
 auto root=yyjson_val_mut_copy(d,yyjson_doc_get_root(src));
 yyjson_mut_doc_set_root(d,root);
 bool ok=yyjson_mut_is_obj(root);
 if(choice=="default")yyjson_mut_obj_remove_key(root,key.c_str());
 else{
    auto setting=yyjson_mut_obj_get(root,key.c_str());
    if(!setting)setting=yyjson_mut_obj_add_obj(d,root,key.c_str());
    yyjson_mut_obj_remove_key(setting,"allow");
    ok=ok&&yyjson_mut_obj_add_str(d,setting,"allow",choice.c_str());
    if(key=="timedMessages"){
       yyjson_mut_obj_remove_key(setting,"ttl");
       if(!ttl.empty())ok=ok&&yyjson_mut_obj_add_uint(d,setting,"ttl",std::stoull(ttl));
    }
 }
 auto raw=ok?yyjson_mut_write(d,0,nullptr):nullptr;
 string result=raw?raw:"";free(raw);yyjson_mut_doc_free(d);yyjson_doc_free(src);return result;
}
static bool removeConversation(const Job& job,const ConversationData& reviewed){
 auto fail=[&](string message){notice(6,std::move(message),96,job.ref);return false;};
 // Group deletion ignores the direct chat mode. Never translate a clear
 // request into deletion, even when the user is an owner.
 string mode,message;
 if(reviewed.group){
    if(reviewed.removal==3&&job.body=="end DELETE")message="Group ended.";
    else if(reviewed.removal==2&&job.body=="history")message="Local history deleted.";
    else return fail("Check your role and review this group again.");
    mode="full";
 }else if(reviewed.removal==1){
    if(job.body=="messages"){mode="messages";message="Chat cleared. Contact kept.";}
    if(job.body=="entity"||job.body=="entity notify"){
       mode=job.body=="entity"?"entity notify=off":"entity";message="Contact removed. History kept.";
    }
    if(job.body=="full"||job.body=="full notify"){
       mode=job.body=="full"?"full notify=off":"full";message="Contact and chat removed.";
    }
 }else if(reviewed.removal==2&&job.body=="history"){
    mode="full notify=off";message="Local history deleted.";
 }
 if(mode.empty())return fail("Reopen chat details.");
 conversation={};
 Answer a("/_delete "+job.ref+" "+mode);
 bool ok=reviewed.group?
    a.tag=="groupDeletedUser"&&"#"+number(get(a.result,"groupInfo"),"groupId")==job.ref&&
       yyjson_is_bool(get(a.result,"localDeletion"))&&flag(a.result,"localDeletion")==(reviewed.removal==2):
    a.tag=="contactDeleted"&&"@"+number(get(a.result,"contact"),"contactId")==job.ref;
 if(!ok||number(get(a.result,"user"),"userId")!=user){
    fail("Deletion unconfirmed. Refresh to check.");
    return true;
 }
 clearPeople();shareReview.clear();extraChat.clear();selected.clear();history={};lookup={};
 notice(5,std::move(message),96,job.ref);
 return true;
}
static bool catalogRequest(const Job& job){
 if(job.op<=93)return directoryRequest(job);
 auto fail=[&](string why){notice(6,std::move(why),job.op,job.ref);return false;};
 if(job.op==97){
    if(directoryChat(job.ref).text[0].empty())return fail("This chat has no connection.");
    extraChat=job.ref;
    notice(5,"",97,job.ref);
    return true;
 }
 ConversationData before;
 if(!before.read(job.ref))return fail("Reopen this chat to check its details.");
 if(job.op==94){conversation=std::move(before);conversation.display(job.op);return false;}
 if(job.item.empty()||conversation.ticket!=job.item||!before.matches(conversation))
    return fail("Details changed. Reopen this chat.");
 if(job.op==111){
    string data;
    if(before.customData!=conversation.customData||!mergeNote(before.customData,job.body,data))
       return fail("Note unavailable or changed. Reopen details.");
    Answer saved("/_set custom "+job.ref+(data.empty()?"":" "+data));
    ConversationData after;
    if(saved.tag!="cmdOk"||!after.read(job.ref)||!before.matches(after)||after.note!=job.body||
       after.customData.empty())return fail("Save unconfirmed. Reopen details to check.");
    conversation=std::move(after);conversation.display(job.op);
    return false;
 }
 if(job.op==96)return removeConversation(job,before);
 if(job.op!=95||!before.writable||before.group)return fail("This action is unavailable.");
 auto split=job.body.find(' ');
 if(split==string::npos)return fail("Choose a preference.");
 auto key=job.body.substr(0,split),choice=job.body.substr(split+1);
 auto part=choice.find(' ');
 string ttl;
 if(part!=string::npos){ttl=choice.substr(part+1);choice.resize(part);}
 auto next=changedPreferences(before,key,choice,ttl);
 if(next.empty())return fail("Check this preference.");
 Answer saved("/_set prefs "+job.ref+" "+next);
 if(saved.tag!="contactPrefsUpdated"||number(get(saved.result,"user"),"userId")!=user||
    "@"+number(get(saved.result,"toContact"),"contactId")!=job.ref)
    return fail("Change unconfirmed. Reopen details to check.");
 ConversationData after;
 if(!after.read(job.ref))return fail("Could not check the saved preference.");
 bool checked=false;
 for(auto& row:after.features)if(row.text[0]==key){
    checked=row.text[1]==(choice=="default"?"":choice)&&row.text[4]==ttl;
 }
 if(!checked)return fail("The saved preference differs. Reopen details.");
 conversation=std::move(after);conversation.display(job.op);return true;
}
