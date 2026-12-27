// SPDX-License-Identifier: AGPL-3.0-only
// Standalone Personal. Only the worker handles configured relay addresses.
// The selection uses per-view tickets, never names, positions or pasted IDs.
namespace channels {
struct Relay {
 string id,address,name,provider,status,ticket;
 bool same(const Relay& r)const{
    return id==r.id&&address==r.address&&name==r.name&&provider==r.provider;
 }
};
struct State {
 string account,actor,ref,id,link,name,domain,access,ticket;
 bool verified=false,broadcast=false;
 Person member;
 std::vector<Relay> current,choices;
 bool owner()const{return member.role=="owner"&&!member.blocked;}
 bool matches(const State& other)const{
    return account==other.account&&ref==other.ref&&name==other.name&&id==other.id&&link==other.link&&
           broadcast==other.broadcast&&member.same(other.member);
 }
};
static State last;
static void clear(){last={};}
static bool linkText(const string& link){
 return !link.empty()&&link.size()<=4096&&link.find_first_of(" \r\n\t\0",0,5)==string::npos;
}
static Relay relay(J obj){
 Relay r;
 r.id=number(obj,"chatRelayId");
 r.name=field(get(obj,"relayProfile"),"displayName");
 r.address=field(obj,"address");
 return r;
}
static bool configured(State& s){
#ifdef VENA_CHANNEL_LAB
 if(!channel_test::prepare())return false;
#endif
 Answer a("/_servers "+user);
 auto servers=get(a.result,"userServers");
 if(a.tag!="userServers"||!sameUser(a)||!yyjson_is_arr(servers))return false;
 s.account=user;s.actor=field(get(get(a.result,"user"),"profile"),"displayName");
 if(s.actor.empty())return false;
 size_t i,n;J entry;
 yyjson_arr_foreach(servers,i,n,entry){
    auto provider=get(entry,"operator");
    if(provider&&!flag(provider,"enabled"))continue;
    size_t j,m;J obj;
    yyjson_arr_foreach(get(entry,"chatRelays"),j,m,obj){
       if(flag(obj,"deleted")||!flag(obj,"enabled"))continue;
       Relay r=relay(obj);
#ifdef VENA_CHANNEL_LAB
       if(r.address!=channel_test::addresses[0]&&r.address!=channel_test::addresses[1])continue;
#endif
       if(!digits(r.id)||!linkText(r.address)||r.name.empty()||r.name.size()>512)continue;
       auto used=[&](const Relay& other){return r.id==other.id||r.address==other.address;};
       if(std::any_of(s.current.begin(),s.current.end(),used)||std::any_of(s.choices.begin(),s.choices.end(),used))continue;
       r.provider=field(provider,"tradeName");
       if(r.provider.empty())r.provider="Custom relay";
       s.choices.push_back(std::move(r));
    }
 }
 return true;
}
static bool inspect(const string& ref,State& s){
 if(selected!=ref||!target(ref)||ref[0]!='#')return false;
 Answer a("/_get relays "+ref);
 auto g=get(a.result,"groupInfo"),list=get(a.result,"groupRelays");
 auto p=get(get(g,"groupProfile"),"publicGroup");
 if(a.tag!="groupRelays"||!sameUser(a)||"#"+number(g,"groupId")!=ref||!flag(g,"useRelays")||
    !yyjson_is_arr(list))return false;
 s.broadcast=field(p,"groupType")=="channel";
 if(!s.broadcast&&field(p,"groupType")!="group")return false;
 s.account=user;s.ref=ref;s.name=field(g,"localDisplayName");s.member=person(get(g,"membership"));
 s.id=field(p,"publicGroupId");s.link=field(p,"groupLink");
 if(s.name.empty()||s.id.empty()||!linkText(s.link)||!active(s.member.status)||!level(s.member.role)||
    s.member.identity.empty()||!digits(s.member.id))return false;
 auto access=get(p,"publicGroupAccess");
 s.access=encoded(access);
 s.domain=field(get(access,"groupDomainClaim"),"domain");
 s.verified=!s.domain.empty()&&flag(g,"groupDomainVerified");
 size_t i,n;J item;
 yyjson_arr_foreach(list,i,n,item){
    auto r=relay(get(item,"userChatRelay"));
    r.status=field(item,"relayStatus");
    if(r.name.empty())r.name="Unnamed relay";
    s.current.push_back(std::move(r));
 }
 return true;
}
static void present(int op,State s,string note={},bool copy=false){
 Event e{28};
 s.ticket=to_string(++serial);
 auto& h=e.head;h.num[0]=op;h.num[1]=s.owner();h.num[2]=s.verified;h.num[3]=s.broadcast;
 h.text[0]=s.ref;h.text[1]=s.name;h.text[2]=s.ticket;h.text[3]=s.domain;h.text[4]=std::move(note);
 h.text[5]=s.actor;
 if(copy)h.text[6]=s.link;
 for(auto& r:s.current){
    Row row;row.text[0]=r.name;row.text[1]=r.status;
    e.rows.push_back(std::move(row));
 }
 for(auto& r:s.choices){
    Row row;r.ticket=to_string(++serial);
    row.text[0]=r.name;row.text[1]=r.provider;row.text[2]=r.ticket;
    e.rows.push_back(std::move(row));
 }
 last=std::move(s);
 publish(std::move(e));
}
static bool display(int op,const string& ref,string note={}){
 State s;
 if(!inspect(ref,s))return false;
 if(s.owner()&&!configured(s)){
    s.choices.clear();
    if(note.empty())note="Relay choices unavailable. Refresh to retry.";
 }
 present(op,std::move(s),std::move(note));return true;
}
// Re-read configured and already attached relays immediately before committing.
static string selection(const State& old,const State& fresh,const string& list){
 if(list.empty()||list.size()>16384||list.back()==','||old.actor!=fresh.actor)return {};
 string ids;
 std::map<string,bool> used;
 for(size_t start=0;start<list.size();){
    auto end=list.find(',',start);
    auto token=list.substr(start,end-start);
    if(!digits(token)||!used.emplace(token,true).second)return {};
    auto it=std::find_if(old.choices.begin(),old.choices.end(),[&](const Relay& r){return r.ticket==token;});
    if(it==old.choices.end()||std::none_of(fresh.choices.begin(),fresh.choices.end(),
          [&](const Relay& r){return r.same(*it);}))return {};
    if(!ids.empty())ids+=",";
    ids+=it->id;
    if(end==string::npos)break;
    start=end+1;
 }
 return ids;
}
static bool create(const Job& job,State& old){
 auto fail=[&](string why){notice(6,std::move(why),117);return false;};
 const auto& name=job.body;
 const bool incognito=job.ref=="incognito";
 State fresh;
 if((!incognito&&!job.ref.empty())||old.account!=user||!old.ref.empty()||name.empty()||name.size()>120||
    name.find_first_of("\r\n\0",0,3)!=string::npos||!configured(fresh))return fail("Check the channel name and profile.");
 auto ids=selection(old,fresh,job.item);
 if(ids.empty())return fail("Relay choices changed. Choose again.");
 Answer made("/_public group "+user+(incognito?" incognito=on ":" ")+ids+
             " {\"displayName\":"+json(name)+",\"fullName\":\"\"}");
 if(made.tag=="publicGroupCreationFailed")return fail("Relays declined setup. Check your choices.");
 auto info=get(made.result,"groupInfo");
 auto me=person(get(info,"membership"));
 auto id=number(info,"groupId");
 if(made.tag!="publicGroupCreated"||!sameUser(made)||!digits(id)||!flag(info,"useRelays")||
    me.role!="owner"||!active(me.status)||!digits(me.profile)||!digits(me.contactProfile)||
    incognito!=(me.profile!=me.contactProfile)||!yyjson_arr_size(get(made.result,"groupRelays"))){
    fail("Creation unconfirmed. Check your chats.");return true;
 }
 notice(5,"Channel created. Check relay status.",117,"#"+id);return true;
}
static string registration(const State& s,const string& domain){
 if(domain.size()>253||domain.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-")!=string::npos)return {};
 const string raw=s.access.empty()?"{\"domainWebPage\":false,\"allowEmbedding\":false}":s.access;
 auto src=yyjson_read(raw.data(),raw.size(),0);
 if(!src)return {};
 auto doc=yyjson_doc_mut_copy(src,nullptr);
 yyjson_doc_free(src);
 auto access=yyjson_mut_doc_get_root(doc);
 if(!yyjson_mut_is_obj(access)){yyjson_mut_doc_free(doc);return {};}
 yyjson_mut_obj_remove_key(access,"groupDomainClaim");
 if(!domain.empty()){
    auto claim=yyjson_mut_obj_add_obj(doc,access,"groupDomainClaim");
    if(!claim||!yyjson_mut_obj_add_str(doc,claim,"domain",domain.c_str())){yyjson_mut_doc_free(doc);return {};}
 }
 auto out=yyjson_mut_write(doc,0,nullptr);
 yyjson_mut_doc_free(doc);
 if(!out)return {};
 string result(out);free(out);return result;
}
static bool request(const Job& job){
 State old=std::move(last);clear();
 const string& ref=job.ref;
 int op=job.op;
 auto fail=[&](string why){notice(6,std::move(why),op,ref);return false;};
 if(op==116){
    State s;
    if(!configured(s))return fail("Couldn’t load your relays.");
    present(op,std::move(s));return false;
 }
 if(op==117)return create(job,old);
 if(op==118){
    if(!display(op,ref))return fail("Channel unavailable. Reopen the chat.");
    return false;
 }
 State s;
 if(old.account!=user||old.ref!=ref||!inspect(ref,s)||!old.matches(s))
    return fail("Channel changed. Refresh to check.");
 if(op==119){
    if(!s.owner()||!configured(s))return fail("Recheck ownership and relays.");
    auto ids=selection(old,s,job.item);
    if(ids.empty())return fail("Relay choices changed. Refresh to check.");
    Answer changed("/_add relays "+ref+" "+ids);
    bool ok=changed.tag=="groupRelaysAdded"&&sameUser(changed)&&
       "#"+number(get(changed.result,"groupInfo"),"groupId")==ref;
    // A partial result can still have added some relays. Always reload.
    if(!display(op,ref,ok?"Relays invited. Refresh for status.":"Check the relay list. Some additions may have failed."))
       fail("Refresh to check the channel.");
    return true;
 }
 if(job.item!=old.ticket||job.item.empty())return fail("Refresh the channel before continuing.");
 if(op==121){
    if(s.owner()&&!configured(s))s.choices.clear();
    present(op,std::move(s),{},true);return false;
 }
 if(old.access!=s.access)return fail("Channel name settings changed. Refresh.");
 if(op==120&&!s.domain.empty()){
    Answer result("/_verify domain "+ref);
    auto info=get(result.result,"groupInfo");
    bool accepted=result.tag=="groupDomainVerified"&&sameUser(result)&&"#"+number(info,"groupId")==ref;
    string note=!accepted?"Couldn’t verify the name. Try again.":
       flag(info,"groupDomainVerified")&&!get(result.result,"verificationFailure")?
       "The registered name matches this channel.":"This name does not match the channel.";
    if(!display(op,ref,note))return fail("Refresh to check the name.");
    return true;
 }
 if(op==122&&s.owner()&&s.domain!=job.body){
    auto data=registration(s,job.body);
    if(data.empty())return fail("Check the registered name.");
    Answer result("/_public group access "+ref+" "+data);
    bool ok=result.tag=="groupUpdated"&&sameUser(result)&&"#"+number(get(result.result,"toGroup"),"groupId")==ref;
    State after;
    if(!inspect(ref,after))return fail("Refresh to check the name.");
    ok=ok&&after.domain==job.body;
    if(after.owner()&&!configured(after))after.choices.clear();
    present(op,std::move(after),ok?"Channel name settings saved.":"Check the name registered to this channel.");
    return true;
 }
 return fail("Refresh the channel before continuing.");
}
}
