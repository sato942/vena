// SPDX-License-Identifier: AGPL-3.0-only
// Group mentions are explicit selections. Plain pasted text has no recipient.
namespace mentions {
constexpr auto retry="Mention changed. Choose the member again or remove the @name.";
static string handle(const string& name){
 return name.find(' ')==string::npos?"@"+name:"@'"+name+"'";
}
static bool eligible(const Directory& dir,const Person& p){
 return p.id!=dir.me.id&&active(p.status)&&!p.blocked&&!p.identity.empty()&&
    shortcuts::displayable(p.name,400)&&p.name.front()!='\''&&
    (p.name.find(' ')==string::npos||p.name.find('\'')==string::npos);
}
// A draft may outlive a directory refresh or a profile switch. Bind it
// to both identities and the local name without handing raw IDs to the UI.
static string binding(const Directory& dir,const Person& p){
 auto key=user+"\n"+dir.ref+"\n"+dir.me.identity+"\n"+p.id+"\n"+p.identity+"\n"+p.name;
 BYTE digest[32];DWORD size=sizeof digest;
 if(!CryptHashCertificate2(BCRYPT_SHA256_ALGORITHM,0,nullptr,(BYTE*)key.data(),(DWORD)key.size(),digest,&size)||
    size!=sizeof digest)return "";
 const char* hex="0123456789abcdef";
 string token;token.reserve(64);
 for(auto c:digest){token+=hex[c>>4];token+=hex[c&15];}
 return token;
}
static bool load(Directory& dir,const string& ref){
 return dir.fetch(ref)&&!dir.channel&&!dir.me.blocked&&!dir.me.identity.empty()&&level(dir.me.role)>=2;
}
static bool list(const Job& job){
 Event e{32};e.head.text[0]=job.ref;e.head.text[1]=job.item;
 Directory dir;
 if(parseMarkdown&&load(dir,job.ref)){
    e.head.num[0]=1;
    for(const auto& p:dir.people)if(eligible(dir,p)){
       Row row;row.text[1]=binding(dir,p);
       if(row.text[1].empty())continue;
       row.text[0]=p.name;row.text[2]=p.role;row.text[3]=handle(p.name);row.num[8]=p.portrait;
       e.rows.push_back(std::move(row));
    }
 }
 publish(std::move(e));return false;
}
static bool encode(const string& ref,const string& text,const string& tags,const string& edit,string& out){
 out="{}";
 if(tags.empty()&&(edit.empty()||text.find('@')==string::npos||ref.front()!='#'))return true;
 if(!parseMarkdown||ref!=selected||ref.empty()||ref.front()!='#')return false;
 auto raw=parseMarkdown(text.c_str());
 auto doc=raw?yyjson_read(raw,strlen(raw),0):nullptr;
 if(raw)releaseResult(raw);
 if(!doc)return false;
 std::unordered_set<string> names;
 size_t i,n;J part;
 yyjson_arr_foreach(get(yyjson_doc_get_root(doc),"formattedText"),i,n,part){
    auto format=get(part,"format");
    if(type(format)=="mention")names.insert(field(format,"memberName"));
 }
 yyjson_doc_free(doc);
 if(names.empty())return true;
 std::map<string,string> chosen;
 for(size_t start=0,end;start<tags.size();start=end+1){
    end=tags.find('\n',start);
    if(end==string::npos||end-start<=65||tags[start+64]!='@')return false;
    auto name=tags.substr(start+65,end-start-65);
    if(name.size()>2&&name.front()=='\''&&name.back()=='\'')name=name.substr(1,name.size()-2);
    if(names.count(name))chosen[name]=tags.substr(start,64);
 }
 std::map<string,std::pair<string,string>> prior;
 if(!edit.empty()){
    // The item-info endpoint can omit the map even for a real mention.
    Answer old("/_get chat "+ref+" around="+edit+" count=0");
    auto chat=get(old.result,"chat"),row=yyjson_arr_get_first(get(chat,"chatItems")),meta=get(row,"meta");
    if(old.tag!="apiChat"||!sameUser(old)||describe(get(chat,"chatInfo")).text[0]!=ref||
       number(meta,"itemId")!=edit||get(meta,"itemDeleted")||type(get(row,"chatDir"))!="groupSnd")return false;
    J key,value;
    yyjson_obj_foreach(get(row,"mentions"),i,n,key,value){
       auto name=str(key);
       if(names.count(name)&&!chosen.count(name))
          prior[name]={number(get(value,"memberRef"),"groupMemberId"),field(value,"memberId")};
    }
 }
 if(chosen.empty()&&prior.empty())return true;
 Directory dir;
 if(!load(dir,ref))return false;
 string entries;
 for(const auto& p:dir.people){
    auto fresh=chosen.find(p.name);auto saved=prior.find(p.name);
    if(fresh==chosen.end()&&saved==prior.end())continue;
    if(!eligible(dir,p))return false;
    if(fresh!=chosen.end()){
       if(binding(dir,p)!=fresh->second)return false;
       chosen.erase(fresh);
    }else{
       if(saved->second.first!=p.id||saved->second.second!=p.identity)return false;
       prior.erase(saved);
    }
    if(!entries.empty())entries+=",";
    entries+=json(p.name)+":"+p.id;
 }
 if(!chosen.empty()||!prior.empty())return false;
 out="{"+entries+"}";return true;
}
}
