// SPDX-License-Identifier: AGPL-3.0-only
// Private to the standalone worker. Publish only the effective values that
// this version understands. The view cannot submit a profile or a JSON path.
namespace permissions {
enum Mode { Switch, MinimumRole, Expiry, Duration, Review };
struct Feature {const char* key;int page;Mode mode;};
static constexpr Feature features[]={
 {"review",0,Review},{"history",0,Switch},
 {"directMessages",1,MinimumRole},{"voice",1,MinimumRole},{"files",1,MinimumRole},
 {"simplexLinks",1,MinimumRole},{"reactions",1,Switch},
 {"timedMessages",2,Expiry},{"fullDelete",2,Switch},{"signMessages",2,Switch},
 {"reports",3,Switch},{"support",3,Switch},
 {"sessions",4,MinimumRole},{"comments",4,Duration}
};
struct Snapshot {
 string account,ref,name;
 Person owner;
 std::map<string,string> values;
};
static Snapshot last;
static void clear(){last={};}
static bool seconds(const string& s){
 return digits(s)&&(s.size()<10||(s.size()==10&&s<="2147483647"));
}
static string value(J info,const Feature& f){
 if(f.mode==Review){
    if(flag(info,"useRelays"))return {};
    auto admission=get(get(info,"groupProfile"),"memberAdmission");
    if(admission&&!yyjson_is_obj(admission))return {};
    if(!get(admission,"review"))return "off";
    return field(admission,"review")=="all"?"on":"";
 }
 auto p=get(get(info,"fullGroupPreferences"),f.key);
 auto enabled=field(p,"enable");
 if(enabled=="off")return enabled;
 if(enabled!="on")return {};
 if(f.mode==MinimumRole&&get(p,"role")){
    auto role=field(p,"role");
    return level(role)?role:"";
 }
 if(f.mode==Expiry||f.mode==Duration){
    const char* key=f.mode==Expiry?"ttl":"duration";
    if(!get(p,key))return "on";
    string limit=number(p,key);
    return seconds(limit)?limit:"";
 }
 return "on";
}
static bool valid(const Feature& f,const string& v){
 if(v=="off"||v=="on")return true;
 if(f.mode==MinimumRole)return level(v)>0;
 return (f.mode==Expiry||f.mode==Duration)&&seconds(v);
}
static bool ownerInfo(J info,const string& ref,Person& owner){
 owner=person(get(info,"membership"));
 return "#"+number(info,"groupId")==ref&&owner.role=="owner"&&active(owner.status)&&
        !owner.blocked&&digits(owner.id)&&!owner.identity.empty()&&
        yyjson_is_obj(get(info,"groupProfile"))&&yyjson_is_obj(get(info,"fullGroupPreferences"));
}
static void send(const Job& job,J info,const Person& owner,string note={}){
 Event e{26};
 last={user,job.ref,field(info,"localDisplayName"),owner,{}};
 e.head.num[0]=job.op;e.head.text[0]=job.ref;e.head.text[1]=last.name;e.head.text[2]=std::move(note);
 for(const auto& f:features){
    auto current=value(info,f);
    if(current.empty())continue;
    Row row;
    row.text[0]=f.key;row.text[1]=current;row.text[2]=to_string(++serial);
    row.num[0]=f.page;row.num[1]=f.mode;
    last.values.emplace(row.text[2],f.key+string(":")+current);
    e.rows.push_back(std::move(row));
 }
 publish(std::move(e));
}
static yyjson_mut_val* object(yyjson_mut_doc* doc,yyjson_mut_val* parent,const char* key){
 auto obj=yyjson_mut_obj_get(parent,key);
 if(!obj)obj=yyjson_mut_obj_add_obj(doc,parent,key);
 return yyjson_mut_is_obj(obj)?obj:nullptr;
}
// Start with the latest sparse profile. Editing one permission must never
// replace other features, a future option, the image or the command tree.
static string merge(J info,const Feature& f,const string& v){
 std::unique_ptr<yyjson_mut_doc,decltype(&yyjson_mut_doc_free)> store(yyjson_mut_doc_new(nullptr),&yyjson_mut_doc_free);
 auto doc=store.get();
 auto profile=yyjson_val_mut_copy(doc,get(info,"groupProfile"));
 if(!profile||!valid(f,v))return {};
 yyjson_mut_doc_set_root(doc,profile);
 if(f.mode==Review){
    auto admission=object(doc,profile,"memberAdmission");
    if(!admission)return {};
    yyjson_mut_obj_remove_key(admission,"review");
    if(v=="on"&&!yyjson_mut_obj_add_str(doc,admission,"review","all"))return {};
    if(!yyjson_mut_obj_size(admission))yyjson_mut_obj_remove_key(profile,"memberAdmission");
 }else{
    auto prefs=object(doc,profile,"groupPreferences");
    if(!prefs)return {};
    auto p=yyjson_mut_obj_get(prefs,f.key);
    if(!p){
       p=yyjson_val_mut_copy(doc,get(get(info,"fullGroupPreferences"),f.key));
       if(!p||!yyjson_mut_obj_add_val(doc,prefs,f.key,p))return {};
    }
    if(!yyjson_mut_is_obj(p))return {};
    yyjson_mut_obj_remove_key(p,"enable");
    if(!yyjson_mut_obj_add_str(doc,p,"enable",v=="off"?"off":"on"))return {};
    if(f.mode==MinimumRole){
       yyjson_mut_obj_remove_key(p,"role");
       if(level(v)&&!yyjson_mut_obj_add_str(doc,p,"role",v.c_str()))return {};
    }
    if((f.mode==Expiry||f.mode==Duration)&&v!="off"){
       const char* key=f.mode==Expiry?"ttl":"duration";
       yyjson_mut_obj_remove_key(p,key);
       if(v!="on"&&!yyjson_mut_obj_add_uint(doc,p,key,strtoul(v.c_str(),nullptr,10)))return {};
    }
 }
 auto raw=yyjson_mut_write(doc,0,nullptr);
 if(!raw)return {};
 string result(raw);free(raw);return result;
}
static bool request(const Job& job){
 const auto& ref=job.ref;
 auto fail=[&](string why){last={};notice(6,std::move(why),job.op,ref);return false;};
 if(ref!=selected||!target(ref)||ref[0]!='#'||roster.ref!=ref)return fail("Reopen Members.");
 Answer members("/_members "+ref);
 auto info=get(get(members.result,"group"),"groupInfo");
 Person owner;
 if(members.tag!="groupMembers"||!sameUser(members)||!ownerInfo(info,ref,owner)||
    !roster.me.same(owner)||field(info,"localDisplayName")!=roster.name)return fail("Check your owner role and reopen Members.");
 if(job.op==114){send(job,info,owner);return false;}
 auto old=std::move(last);last={};
 auto found=old.values.find(job.item);
 if(job.op!=115||old.account!=user||old.ref!=ref||old.name!=roster.name||!owner.same(old.owner)||
    found==old.values.end())return fail("Reopen permissions before saving.");
 const Feature* feature=nullptr;
 for(const auto& f:features)if(found->second==string(f.key)+":"+value(info,f))feature=&f;
 if(!feature){send(job,info,owner,"Changed elsewhere. Review again.");return false;}
 if(!valid(*feature,job.body)||job.body==value(info,*feature)){
    send(job,info,owner,"Check the selected value.");return false;
 }
 auto profile=merge(info,*feature,job.body);
 if(profile.empty())return fail("Could not prepare the change.");
 Answer updated("/_group_profile "+ref+" "+profile);
 auto next=get(updated.result,"toGroup");
 Person after;
 if(updated.tag!="groupUpdated"||!sameUser(updated)||!ownerInfo(next,ref,after)||!owner.same(after)||
    value(next,*feature)!=job.body)return fail("Change unconfirmed. Check the group.");
 send(job,next,after,"Saved.");
 listPeople(ref);
 return true;
}
}
