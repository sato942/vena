// SPDX-License-Identifier: AGPL-3.0-only
// On-demand room access only. The chat worker snapshots the local membership.
// This separate worker owns all HTTP requests and room sessions. No admin cookies.
struct GuardSession {
 string origin,secret,bot,member;
 bool manage=false;
 std::vector<Person> choices;
 Person target;
 ~GuardSession(){eraseSecret(secret);}
};
static unsigned long long guardSerial=0;
static std::map<string,GuardSession> guardSessions;
static std::thread guardWorker;
static std::atomic<bool> guardBusy{false};
struct Internet {
 HINTERNET handle;
 ~Internet(){if(handle)WinHttpCloseHandle(handle);}
 operator HINTERNET()const{return handle;}
};
struct GuardReply {
 yyjson_doc* doc=nullptr;
 DWORD status=0;
 ~GuardReply(){yyjson_doc_free(doc);}
 J fetch(const GuardSession& server,const string& body){
    if(server.origin.size()>300||server.secret.empty()||server.secret.size()>80||
       server.secret.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")!=string::npos)
       return nullptr;
    auto& url=server.origin;
    bool tls=url.rfind("https://",0)==0;
    if(!tls&&url.rfind("http://127.0.0.1:",0)!=0)return nullptr;
    auto authority=url.substr(tls?8:7);
    if(authority.empty()||authority.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.-:")!=string::npos)return nullptr;
    auto colon=authority.find(':');
    auto host=authority.substr(0,colon);
    if(host.empty()||(!tls&&host!="127.0.0.1"))return nullptr;
    unsigned port=443;
    if(colon!=string::npos){
       auto value=authority.substr(colon+1);
       if(value.size()>5||!digits(value))return nullptr;
       port=(unsigned)atoi(value.c_str());
       if(!port||port>65535)return nullptr;
    }
    wstring name(host.begin(),host.end());
    Internet net{WinHttpOpen(L"Vena Personal",WINHTTP_ACCESS_TYPE_NO_PROXY,
        WINHTTP_NO_PROXY_NAME,WINHTTP_NO_PROXY_BYPASS,0)};
    if(!net||!WinHttpSetTimeouts(net,3500,4000,5000,6000))return nullptr;
    Internet connection{WinHttpConnect(net,name.c_str(),(INTERNET_PORT)port,0)};
    if(!connection)return nullptr;
    Internet request{WinHttpOpenRequest(connection,L"POST",L"/api/room",nullptr,
          WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,tls?WINHTTP_FLAG_SECURE:0)};
    DWORD disable=WINHTTP_DISABLE_COOKIES|WINHTTP_DISABLE_REDIRECTS|WINHTTP_DISABLE_AUTHENTICATION;
    if(!request||!WinHttpSetOption(request,WINHTTP_OPTION_DISABLE_FEATURE,&disable,sizeof disable))return nullptr;
    wstring header=L"Content-Type: application/json\r\nAuthorization: Vena-Room ";
    header.append(server.secret.begin(),server.secret.end());
    BOOL sent=WinHttpSendRequest(request,header.c_str(),(DWORD)header.size(),
          (void*)body.data(),(DWORD)body.size(),(DWORD)body.size(),0);
    SecureZeroMemory(&header[0],header.size()*sizeof(wchar_t));
    if(!sent||!WinHttpReceiveResponse(request,nullptr))return nullptr;
    DWORD size=sizeof status;
    if(!WinHttpQueryHeaders(request,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,
          WINHTTP_HEADER_NAME_BY_INDEX,&status,&size,WINHTTP_NO_HEADER_INDEX)||status!=200)return nullptr;
    auto start=GetTickCount64();
    string result;
    char buf[8192];DWORD count=0;
    while(!stopping&&GetTickCount64()-start<10000&&result.size()<768*1024){
       if(!WinHttpReadData(request,buf,sizeof buf,&count))break;
       if(!count){doc=yyjson_read(result.data(),result.size(),0);break;}
       result.append(buf,count);
    }
    eraseSecret(result);SecureZeroMemory(buf,sizeof buf);
    return doc?yyjson_doc_get_root(doc):nullptr;
 }
};
static bool hasGuard(const Directory& group,const string& bot){
 for(const auto& p:group.people)
    if(p.identity==bot&&p.id!=group.me.id&&level(p.role)>=4&&active(p.status)&&!p.blocked)return true;
 return false;
}
static void reviewRoom(Job job,Directory group){
 const auto& ref=job.ref;
 Event e{14};Row& h=e.head;h.text[0]=ref;h.num[6]=job.op;
 auto finish=[&](int status,string message=""){
    h.num[0]=status;h.text[1]=std::move(message);
    if(job.op==61)eraseSecret(job.body);
    guardBusy=false;
    if(!stopping)publish(std::move(e));
 };
 if(job.op==61){
    auto space=job.body.find(' ');
    if(space==string::npos)return finish(0,"Paste the entire code from Guard.");
    GuardSession temp;
    temp.origin=job.body.substr(0,space);temp.secret=job.body.substr(space+1);
    eraseSecret(job.body);
    GuardReply reply;
    auto paired=reply.fetch(temp,"{\"op\":\"pair\"}");
    if(!paired)return finish(0,reply.status==401?"Code expired. Create a new one.":"Check the code and Guard connection.");
    temp.bot=field(paired,"bot");temp.member=group.me.identity;
    eraseSecret(temp.secret);temp.secret=field(paired,"session");
    if(temp.secret.empty()||temp.bot.empty()||!hasGuard(group,temp.bot))
       return finish(0,"Guard doesn’t match this group.");
    guardSessions.erase(ref);
    guardSessions.emplace(ref,temp);
 }
 auto at=guardSessions.find(ref);
 if(at==guardSessions.end())return finish(0);
 auto& auth=at->second;
 if(auth.member!=group.me.identity||!hasGuard(group,auth.bot)){
    guardSessions.erase(at);
    return finish(0,"Membership changed. Pair again.");
 }
 if(job.op==62){
    GuardReply reply;
    bool done=flag(reply.fetch(auth,"{\"op\":\"disconnect\"}"),"disconnected");
    guardSessions.erase(at);
    return finish(0,done?"Disconnected.":"Link forgotten. Revoke access in Guard.");
 }
 auto problem=[&](DWORD status,bool action){
    if(status==401||status==403){
       guardSessions.erase(ref);
       return finish(0,"Access ended. Pair again.");
    }
    return finish(-1,action?"Check Guard before retrying this review.":
                            "Guard unavailable. Check the connection.");
 };
 auto member=",\"member\":"+json(auth.member);
 // Build the picker locally. Only the selected membership goes to Guard.
 auto choices=std::move(auth.choices);
 auto prior=std::move(auth.target);
 auth.target={};
 if(job.op==68||job.op==69||job.op==79){
    if(!auth.manage||level(group.me.role)<5)return finish(-1,"Member access requires Admin or Owner.");
    h.num[7]=1;
    if(job.op==68){
       for(auto& p:group.people){
          if(p.id==group.me.id||p.identity.empty()||!active(p.status)||level(p.role)<1||level(p.role)>3)continue;
          p.ticket=to_string(++guardSerial);
          Row r;r.text[0]=p.ticket;r.text[1]=p.name;r.text[2]=p.role;r.num[0]=p.blocked;
          e.rows.push_back(std::move(r));
          auth.choices.push_back(std::move(p));
       }
       return finish(1);
    }
    if(job.op==69){
       auto match=std::find_if(choices.begin(),choices.end(),[&](const Person& p){return p.ticket==job.item;});
       if(match==choices.end())return finish(-1,"Select the member again.");
       prior=std::move(*match);
    }
    if(prior.identity.empty()||std::none_of(group.people.begin(),group.people.end(),
         [&](const Person& p){return p.same(prior);}))return finish(-1,"Membership changed. Select again.");
    GuardReply reply;
    if(job.op==79){
       if(job.item.size()!=22||job.item.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=string::npos)
          return finish(-1,"Review this member again.");
       auto body="{\"op\":\"applyMember\""+member+",\"choice\":"+json(job.item)+",\"live\":true,\"confirm\":true";
       if(!job.body.empty())body+=",\"reason\":"+json(job.body);
       if(!flag(reply.fetch(auth,body+"}"),"handled")){
          if(reply.status==401||reply.status==403)return problem(reply.status,true);
          return finish(-1,"Action unconfirmed. Check Guard before retrying.");
       }
       return finish(1);
    }
    auto result=reply.fetch(auth,"{\"op\":\"record\""+member+",\"target\":"+json(prior.identity)+"}");
    if(reply.status==409)return finish(-1,"Member unavailable. Check Guard.");
    if(!result)return problem(reply.status,false);
    if(field(result,"name").empty()||!yyjson_is_bool(get(result,"live"))||!yyjson_is_arr(get(result,"choices"))||
       !yyjson_is_uint(get(result,"warnings"))||!yyjson_is_uint(get(result,"strikes"))||!yyjson_is_uint(get(result,"steps")))
       return finish(-1,"Unexpected member record.");
    h.num[1]=flag(result,"live");
    h.text[3]=prior.name;
    h.text[4]="Warnings "+number(result,"warnings")+" · Strikes "+number(result,"strikes")+" · Steps "+number(result,"steps");
    h.text[5]=field(result,"status");
    h.text[6]=field(result,"name");
    size_t i,n;J option;
    yyjson_arr_foreach(get(result,"choices"),i,n,option){
       Row r;
       r.text[0]=field(option,"label");r.text[1]=field(option,"hint");r.text[2]=field(option,"token");
       r.num[0]=flag(option,"warning");r.num[1]=flag(option,"block");
       if(i>=16||!h.num[1]||r.text[0].empty()||r.text[1].empty()||r.text[2].size()!=22)
          return finish(-1,"Unexpected member action.");
       e.rows.push_back(std::move(r));
    }
    auth.target=std::move(prior);
    return finish(1);
 }
 if(job.op==66||job.op==67||job.op==132){
    if(level(group.me.role)<5)return finish(-1,"Rule changes require Admin or Owner.");
    string body="{\"op\":\"policy\""+member+"}";
    auto ticket=[](const string& v){return v.size()==22&&v.find_first_not_of(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")==string::npos;};
    if(job.op==132){
       if(!ticket(job.item)||job.body.size()>5||(job.body!="0"&&!digits(job.body)))return finish(-1,"Check the limit.");
       body="{\"op\":\"previewLimit\""+member+",\"choice\":"+json(job.item)+",\"value\":"+job.body+"}";
    }
    if(job.op==67){
       if(!ticket(job.item)||(job.body!="0"&&job.body!="1"))return finish(-1,"Check the rule again.");
       body="{\"op\":\"applyPolicy\""+member+",\"choice\":"+json(job.item)+",\"confirm\":true,\"live\":"+(job.body=="1"?"true":"false")+"}";
    }
    GuardReply reply;
    auto result=reply.fetch(auth,body);
    if(reply.status==409)return finish(-1,"Rules or permissions changed. Refresh and review again.");
    if(job.op==132){
       if(!result)return problem(reply.status,false);
       auto option=get(result,"option");
       h.text[3]=field(result,"source");
       h.text[4]=field(option,"label");
       h.text[5]=field(option,"hint");
       h.text[6]=field(option,"token");
       h.num[1]=flag(result,"live");h.num[2]=flag(option,"current");
       if(h.text[3]!=job.item||!yyjson_is_bool(get(result,"live"))||!yyjson_is_bool(get(option,"current"))||
          h.text[4].empty()||h.text[5].empty()||(!h.text[6].empty()&&(!ticket(h.text[6])||h.num[2])))
          return finish(-1,"Review the limit again.");
       return finish(1);
    }
    if(!result||!yyjson_is_arr(get(result,"rules"))||!yyjson_is_bool(get(result,"live"))){
       if(reply.status==401||reply.status==403)return problem(reply.status,false);
       return finish(-1,job.op==67?"Change unconfirmed. Check Guard before retrying.":"Could not load rules.");
    }
    h.num[1]=flag(result,"live");h.num[2]=1;h.num[5]=1;
    for(auto key:{"rules","steps"}){
      auto rules=get(result,key);
      if(!rules)continue;
      if(!yyjson_is_arr(rules))return finish(-1,"Unexpected rule data.");
      size_t i,n;J rule;
      yyjson_arr_foreach(rules,i,n,rule){
       auto range=get(rule,"limit");
       size_t j,m;J option;
       yyjson_arr_foreach(get(rule,"choices"),j,m,option){
          Row r;
          r.text[0]=field(rule,"area");r.text[1]=field(rule,"label");r.text[2]=field(rule,"value");
          r.text[3]=field(option,"label");r.text[4]=field(option,"token");r.text[5]=field(option,"hint");
          r.text[6]=field(rule,"section");r.text[7]=field(rule,"subject");r.text[8]=field(rule,"summary");
          r.num[0]=flag(option,"current");
          if(i>=96||j>=24||r.text[0].empty()||r.text[1].empty()||r.text[2].empty()||r.text[3].empty())
             return finish(-1,"Unexpected rule data.");
          // Older Guard versions only offer presets.
          if(j==0&&range){
             auto low=get(range,"low"),high=get(range,"high");
             auto a=yyjson_get_uint(low),b=yyjson_get_uint(high);
             if(!yyjson_is_uint(low)||!yyjson_is_uint(high)||b==0||b>99999||a>b||
                field(range,"unit").empty()||!ticket(field(range,"token")))return finish(-1,"Unexpected rule range.");
             Row custom=r;
             custom.text[3]="Custom…";custom.text[4]=field(range,"token");
             custom.text[5]=to_string(a)+"–"+to_string(b)+" "+field(range,"unit");
             custom.num[0]=0;custom.num[1]=(int)a;custom.num[2]=(int)b;
             e.rows.push_back(std::move(custom));
          }
          e.rows.push_back(std::move(r));
       }
      }
    }
    if(e.rows.empty())return finish(-1,"No rules available.");
    return finish(1);
 }
 if(job.op==63||job.op==64){
    bool full=job.body.size()>1&&job.body[0]=='1';
    if(!digits(job.item)||job.body.size()<2||!digits(job.body.substr(1)))return finish(-1,"Reopen this review.");
    string action=job.op==63?"keep":"remove";
    auto body="{\"op\":"+json(action)+member+",\"id\":"+job.item+",\"version\":"+job.body.substr(1)+
        ",\"confirm\":true,\"fullDelete\":"+(full?"true":"false")+"}";
    GuardReply decided;
    if(!flag(decided.fetch(auth,body),"handled"))return problem(decided.status,true);
    h.text[2]=job.op==63?"Kept":"Removal requested";
 }
 string page=job.op==65&&digits(job.item)?",\"before\":"+job.item:"";
 GuardReply reply;
 auto result=reply.fetch(auth,"{\"op\":\"inbox\""+member+page+"}");
 if(!result||!yyjson_is_arr(get(result,"cases")))return problem(reply.status,false);
 h.num[1]=flag(result,"live");h.num[2]=flag(result,"review");
 h.num[3]=flag(result,"fullDelete");h.num[4]=flag(result,"more");
 h.num[5]=level(group.me.role)>=5&&h.num[2]&&flag(result,"editRules");
 auth.manage=level(group.me.role)>=5&&h.num[2]&&flag(result,"manageMembers");
 h.num[7]=auth.manage;
 size_t i,n;J item;
 yyjson_arr_foreach(get(result,"cases"),i,n,item){
    Row r;r.text[0]=field(item,"id");r.text[1]=field(item,"author");
    r.text[2]=field(item,"reason");r.text[3]=field(item,"body");r.text[4]=number(item,"version");
    if(!digits(r.text[0])||!digits(r.text[4])||i>=30)return finish(-1,"Unexpected review data.");
    r.num[0]=h.num[2]&&flag(item,"keep");
    r.num[1]=h.num[2]&&h.num[1]&&flag(item,"remove");
    r.num[2]=(int)yyjson_get_uint(get(item,"copies"));
    e.rows.push_back(std::move(r));
 }
 finish(1);
}
static bool guardRequest(const Job& job){
 auto fail=[&](string why){
    Event e{14};e.head.text[0]=job.ref;e.head.text[1]=std::move(why);
    e.head.num[0]=-1;e.head.num[6]=job.op;publish(std::move(e));return false;
 };
 if(guardBusy)return fail("Guard is busy. Retry in a moment.");
 Directory group;
 if(job.ref!=selected||!group.fetch(job.ref)||group.me.identity.empty()||group.me.blocked||level(group.me.role)<4)
    return fail("Check your moderator role.");
 if(group.channel)return fail("Guard is unavailable for channels.");
 if(guardWorker.joinable())guardWorker.join();
 guardBusy=true;
 guardWorker=std::thread(reviewRoom,job,std::move(group));
 return false;
}
