// SPDX-License-Identifier: AGPL-3.0-only
// Run only the fixed Vena operator command on a known SSH host. The worker has
// no access to chat events, the personal controller or Guard credentials.
static std::thread hostingWorker;
static std::atomic<bool> hostingBusy{false};
static bool operatorLogin(const string& value){
 auto at=value.find('@');
 if(!at||at==string::npos||at>64||value.size()>220||value.size()<=at+1||
    value.front()=='-'||value[at+1]=='-')return false;
 const char* chars="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-";
 return value.substr(0,at).find_first_not_of(string(chars)+"_")==string::npos&&
        value.find_first_not_of(chars,at+1)==string::npos;
}
struct HostHandle {
 HANDLE value=nullptr;
 void close(){if(value&&value!=INVALID_HANDLE_VALUE)CloseHandle(value);value=nullptr;}
 ~HostHandle(){close();}
};
static bool operatorPipe(const string& login,const string& request,string& reply,bool applying){
 if(!operatorLogin(login)||request.empty()||request.size()>2047)return false;
 wchar_t sys[MAX_PATH]={};UINT len=GetSystemDirectoryW(sys,MAX_PATH);
 if(!len||len>=MAX_PATH)return false;
 wstring exe=wstring(sys)+L"\\OpenSSH\\ssh.exe";
 wstring command=L"\""+exe+L"\" -F none -T -o BatchMode=yes -o StrictHostKeyChecking=yes"
   L" -o UpdateHostKeys=no -o ForwardAgent=no -o ClearAllForwardings=yes -o ConnectTimeout=7"
   L" -o PreferredAuthentications=publickey -o ServerAliveInterval=10 -o ServerAliveCountMax=2 "
   +wstring(login.begin(),login.end())+L" python3 -I -B ~/vena/hosting/agent.py";
 SECURITY_ATTRIBUTES sa={sizeof sa,nullptr,TRUE};
 HostHandle inRead,inWrite,outRead,outWrite,errors,child;
 if(!CreatePipe(&inRead.value,&inWrite.value,&sa,4096)||
    !CreatePipe(&outRead.value,&outWrite.value,&sa,8192)||
    !SetHandleInformation(inWrite.value,HANDLE_FLAG_INHERIT,0)||
    !SetHandleInformation(outRead.value,HANDLE_FLAG_INHERIT,0))return false;
 errors.value=CreateFileW(L"NUL",GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,nullptr);
 if(errors.value==INVALID_HANDLE_VALUE)return false;
 STARTUPINFOEXW si={};si.StartupInfo.cb=sizeof si;si.StartupInfo.dwFlags=STARTF_USESTDHANDLES;
 si.StartupInfo.hStdInput=inRead.value;si.StartupInfo.hStdOutput=outWrite.value;si.StartupInfo.hStdError=errors.value;
 SIZE_T bytes=0;InitializeProcThreadAttributeList(nullptr,1,0,&bytes);
 std::vector<unsigned char> buf(bytes);
 si.lpAttributeList=(LPPROC_THREAD_ATTRIBUTE_LIST)buf.data();
 if(!InitializeProcThreadAttributeList(si.lpAttributeList,1,0,&bytes))return false;
 HANDLE handles[]={inRead.value,outWrite.value,errors.value};
 PROCESS_INFORMATION pi={};
 BOOL ok=UpdateProcThreadAttribute(si.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                    handles,sizeof handles,nullptr,nullptr)&&
   CreateProcessW(exe.c_str(),&command[0],nullptr,nullptr,TRUE,CREATE_NO_WINDOW|EXTENDED_STARTUPINFO_PRESENT,
                  nullptr,sys,&si.StartupInfo,&pi);
 DeleteProcThreadAttributeList(si.lpAttributeList);
 if(!ok)return false;
 child.value=pi.hProcess;CloseHandle(pi.hThread);inRead.close();outWrite.close();errors.close();
 DWORD written=0;
 string line=request+"\n";
 ok=WriteFile(inWrite.value,line.data(),(DWORD)line.size(),&written,nullptr)&&written==line.size();
 inWrite.close();
 auto until=GetTickCount64()+(applying?530000:30000);
 while(ok&&!stopping&&GetTickCount64()<until){
    DWORD wait=WaitForSingleObject(child.value,40);
    if(wait==WAIT_FAILED)break;
    DWORD n=0;
    if(PeekNamedPipe(outRead.value,nullptr,0,nullptr,&n,nullptr)&&n){
       if(reply.size()+n>8192)break;
       auto begin=reply.size();reply.resize(begin+n);
       DWORD got=0;
       if(!ReadFile(outRead.value,&reply[begin],n,&got,nullptr)||got!=n)break;
    }
    if(wait==WAIT_OBJECT_0){
       DWORD code=1;
       return GetExitCodeProcess(child.value,&code)&&code==0&&!reply.empty();
    }
 }
 // End only this Vena-owned SSH client. A remote change may have completed.
 TerminateProcess(child.value,1);
 return false;
}
struct OperatorPlan {string login,service,ticket,body;bool restore=false;};
static OperatorPlan reviewed;
static bool hostService(const string& name){return name=="smp"||name=="xftp"||name=="guard";}
// Compare complete addresses, including the server identity and password.
// Only local digests cross the thread boundary. The SSH request carries no
// information about the personal account or its server choices.
using SavedServers=std::map<string,bool>;
static bool readServerDigests(J groups,const string& kind,SavedServers& saved){
 if(!yyjson_is_arr(groups)||(kind!="smp"&&kind!="xftp"))return false;
 size_t i,n;J group;
 yyjson_arr_foreach(groups,i,n,group){
    auto provider=get(group,"operator"),list=get(group,kind=="smp"?"smpServers":"xftpServers");
    if(!yyjson_is_arr(list)||(provider&&!yyjson_is_bool(get(provider,"enabled"))))return false;
    size_t j,m;J row;
    yyjson_arr_foreach(list,j,m,row){
       if(!yyjson_is_bool(get(row,"deleted")))return false;
       if(flag(row,"deleted"))continue;
       auto addr=field(row,"server");
       auto digest=reviewDigest(addr);
       eraseSecret(addr);
       if(digest.empty()||!yyjson_is_bool(get(row,"enabled")))return false;
       saved[digest]|=(!provider||flag(provider,"enabled"))&&flag(row,"enabled");
    }
 }
 return true;
}
static bool validHostedAddress(const string& kind,const string& endpoint,const string& addr){
 if((kind!="smp"&&kind!="xftp")||endpoint.empty()||endpoint.size()>259||
    endpoint.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:")!=string::npos)
    return false;
 auto prefix=kind+"://";
 auto start=prefix.size(),pass=start+45,at=pass+48;
 return addr.size()==at+1+endpoint.size()&&addr.compare(0,start,prefix)==0&&
    addr.compare(start+43,2,"=:")==0&&addr[at]=='@'&&addr.compare(at+1,string::npos,endpoint)==0&&
    addr.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_",start)==start+43&&
    addr.find_first_not_of("0123456789abcdef",pass)==at;
}
static void hostingTask(Job job,SavedServers saved){
 Event e{15};auto& h=e.head;
 h.text[0]=job.ref;h.text[5]=job.item;h.num[0]=job.op;
 auto done=[&](string why=""){
    h.text[1]=std::move(why);
    if(!stopping)publish(std::move(e));
    hostingBusy=false;
 };
 if(!operatorLogin(job.ref))return done("Enter your SSH login as user@host.");
 auto kind=job.item;
 auto op=job.op;
 if(op!=70&&!hostService(kind))return done("Choose a service.");
 string service=",\"service\":"+json(kind);
 string request,change,verb;
 if(op==70)request="{\"op\":\"status\"}";
 else if(op==76){
    if(reviewed.login!=job.ref||reviewed.service!=kind||reviewed.ticket.empty()||reviewed.ticket!=job.body)
       return done("Review this change again.");
    request=reviewed.body;
 }else if(op==77||op==137){
    if(kind=="guard")return done("Guard uses separate sign-in.");
    request="{\"op\":\"address\""+service+"}";
 }else{
    const char* verbs[]={"install","stop","start","restart","retry"};
    if(op>=71&&op<=75)verb=verbs[op-71];
    else if(op==78)verb="backup";
    else if(op==112)verb="update";
    else if(op==113)verb="rollback";
    else if(op==133)verb="restore";
    else return done("Unknown change.");
    change=service+",\"action\":"+json(verb);
    if(op==133){
       if(job.body.size()!=64||job.body.find_first_not_of("0123456789abcdef")!=string::npos)
          return done("Enter the 64-character review code.");
       change+=",\"receipt\":"+json(job.body);
    }
    if(op==71&&kind!="guard"){
       auto sep=job.body.find('|');
       if(!sep||sep==string::npos||sep>253)return done("Enter a hostname.");
       change+=",\"name\":"+json(job.body.substr(0,sep));
       if(kind=="xftp"){
          auto quota=job.body.substr(sep+1);
          if(!digits(quota)||quota.size()>4)return done("Choose a file limit.");
          change+=",\"quota\":"+quota;
       }
    }
    request="{\"op\":\"plan\""+change+"}";
 }
 bool restoring=op==76&&reviewed.restore;
 reviewed={};
 string reply;
#ifdef VENA_LAB
 // Never invoke SSH, use real hosts, or write the clipboard in disposable UI tests.
 if(job.ref=="check@lab.invalid"&&op==70)
    reply=R"({"ok":true,"free":23,"total":50,"services":[{"id":"smp","state":"Unavailable","issue":"ports"},{"id":"guard","name":"127.0.0.1","port":18473,"state":"Responding","quota":0},{"id":"xftp","name":"files.example.org","port":443,"quota":5,"state":"Stopped","staged":true,"recovery":true}]})";
 else if(job.ref=="check@lab.invalid"&&op==73&&kind=="xftp")
    reply=R"({"ok":true,"action":"start","target":"v7.2.1 / 886847ec4ff8","service":"xftp","name":"files.example.org","port":443,"quota":5,"staged":true,"recovery":true,"ticket":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","until":1999999999})";
 else if(job.ref!="operator@lab.invalid")return done("Check your SSH key and known host.");
 else if(op==137&&kind=="smp")reply="{\"ok\":true,\"address\":"+json("smp://"+string(43,'A')+"=:"+string(48,'b')+"@chat.example.org")+"}";
 else if(op==70)reply=R"({"ok":true,"free":23,"total":50,"services":[{"id":"smp","name":"chat.example.org","state":"Listening","port":5223,"quota":0,"binding":"all","restarts":2},{"id":"guard","name":"127.0.0.1","port":18473,"state":"Responding","quota":0}]})";
 else if(op==71)reply=R"({"ok":true,"action":"install","service":"xftp","quota":5,"name":"files.example.org","ipv4":"192.0.2.5","port":443,"ticket":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","until":1999999999})";
 else if(op==133&&kind=="xftp"&&request.find("\"receipt\":\""+string(64,'a')+"\"")!=string::npos)
    reply=R"({"ok":true,"action":"restore","service":"xftp","quota":5,"name":"files.example.org","port":443,"files":29,"target":"v7.2.1 / 886847ec4ff8","recovery":true,"ticket":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","until":1999999999})";
 else if(restoring&&kind=="xftp"&&request.find("\"receipt\":\""+string(64,'a')+"\"")!=string::npos)
    reply=R"({"ok":true,"free":22,"total":50,"services":[{"id":"xftp","name":"files.example.org","port":443,"quota":5,"state":"Stopped","staged":true,"recovery":true,"version":"v7.2.1 / 886847ec4ff8"}]})";
 else if(op==78&&kind=="guard")reply=R"({"ok":true,"action":"backup","service":"guard","name":"127.0.0.1","port":18473,"recipient":"0123456789ABCDEF0123456789ABCDEF01234567","ticket":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","until":1999999999})";
 else if((op==112||op==113||op==73)&&kind=="guard"){
    auto a=op==112?"Source 12459911aaaa":"Source 3914abcde222";
    auto b=op==113?"Source 12459911aaaa":"Source 3914abcde222";
    reply="{\"ok\":true,\"action\":"+json(verb)+",\"current\":"+json(a)+",\"target\":"+json(b)+
          R"(,"service":"guard","name":"127.0.0.1","port":18473,"staged":true,"compatible":false,"ticket":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","until":1999999999})";
 }
 else if(op==76&&kind=="guard"&&request.find("\"update\"")!=string::npos)
    reply=R"({"ok":true,"free":23,"total":50,"services":[{"id":"guard","name":"127.0.0.1","port":18473,"state":"Stopped","quota":0,"version":"Source 3914abcde222","staged":true,"rollback":true}]})";
 else if(op==76&&kind=="guard"&&(request.find("\"backup\"")!=string::npos||request.find("\"rollback\"")!=string::npos))
    reply=R"({"ok":true,"free":23,"total":50,"services":[{"id":"guard","name":"127.0.0.1","port":18473,"state":"Stopped","quota":0,"backup":"guard-20260117T124549Z-bf4b9a0d6b","version":"Source 12459911aaaa","update":true}]})";
 else if(op==76)reply=R"({"ok":false,"error":"Plan changed. Review again."})";
 else return done("Test request refused.");
#else
 if(!operatorPipe(job.ref,request,reply,op==76||op==133)){
    eraseSecret(reply);
    return done(op==76?"Connection lost. Refresh before retrying.":"Check SSH access and the host setup.");
 }
#endif
 std::unique_ptr<yyjson_doc,decltype(&yyjson_doc_free)> doc(
     yyjson_read(reply.data(),reply.size(),0),&yyjson_doc_free);
 eraseSecret(reply);
 J data=doc?yyjson_doc_get_root(doc.get()):nullptr;
 if(!flag(data,"ok")){
    auto why=field(data,"error");
    if(why.empty()||why.size()>86||why.find_first_not_of(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789., -'")!=string::npos)
       why="Check your Vena host.";
    return done(why);
 }
 if(op==70||op==76){
    J list=get(data,"services");
    if(!yyjson_is_arr(list)||yyjson_arr_size(list)>3)return done("Check the host response.");
    h.num[1]=(int)yyjson_get_uint(get(data,"free"));
    h.num[2]=(int)yyjson_get_uint(get(data,"total"));
    SYSTEMTIME local={};GetLocalTime(&local);
    char clock[12];sprintf_s(clock,"%02u:%02u",(unsigned)local.wHour,(unsigned)local.wMinute);
    h.text[2]=clock;
    size_t i,n;J obj;
    std::map<string,bool> seen;
    bool prepared=false;
    yyjson_arr_foreach(list,i,n,obj){
       Row r;r.text[0]=field(obj,"id");r.text[1]=field(obj,"name");r.text[2]=field(obj,"state");
       r.text[3]=number(obj,"port");r.text[4]=number(obj,"quota");
       r.text[6]=field(obj,"version");
       r.num[0]=flag(obj,"update");r.num[1]=flag(obj,"rollback");r.num[2]=flag(obj,"staged");
       r.num[3]=flag(obj,"recovery");
       if(r.text[0]==kind&&r.text[2]=="Stopped"&&r.num[2]&&r.num[3])prepared=true;
       if(!hostService(r.text[0])||!seen.emplace(r.text[0],true).second||r.text[1].size()>253||
          r.text[2].empty()||r.text[2].size()>24||r.text[6].size()>36)return done("Check the service.");
       auto binding=field(obj,"binding");
       if(binding=="local"||binding=="all")r.text[7]=binding;
       auto issue=field(obj,"issue");
       if(!issue.empty())r.text[8]=issue.size()<=16?issue:"inspect";
       auto restarts=get(obj,"restarts");
       if(yyjson_is_uint(restarts)&&yyjson_get_uint(restarts)<=2147483647)
           r.text[9]=to_string(yyjson_get_uint(restarts));
       auto tag=field(obj,"backup");
       auto offset=r.text[0].size()+1;
       if(tag.size()==offset+27&&tag.rfind(r.text[0]+"-",0)==0){
          auto date=tag.substr(offset,16);
          if(date[8]=='T'&&date[15]=='Z'&&date.find_first_not_of("0123456789TZ")==string::npos){
             r.text[5]=date.substr(0,4)+"-"+date.substr(4,2)+"-"+date.substr(6,2)+"  "+date.substr(9,2)+":"+date.substr(11,2)+" UTC";
          }
       }
       e.rows.push_back(std::move(r));
    }
    if(restoring&&!prepared)return done("Restore unconfirmed. Check the host before retrying.");
 }else if(op==77||op==137){
    auto addr=field(data,"address");
    if(!validHostedAddress(kind,job.body,addr)){
       eraseSecret(addr);return done("Server address changed. Refresh Hosting.");
    }
    if(op==137){
       auto key=reviewDigest(addr);
       eraseSecret(addr);
       if(key.empty())return done("Could not compare addresses.");
       auto found=saved.find(key);
       h.num[1]=found==saved.end()?0:found->second?2:1;
       return done();
    }
    h.text[6]=std::move(addr);
 }else{
    auto ticket=field(data,"ticket"),until=number(data,"until");
    if(ticket.size()!=64||!digits(until)||field(data,"service")!=kind||field(data,"action")!=verb)return done("Check the plan.");
    h.text[2]=ticket;h.text[3]=field(data,"name");h.text[4]=field(data,"ipv4");
    h.text[7]=field(data,"current");h.text[8]=field(data,"target");
    h.num[3]=flag(data,"compatible");h.num[4]=flag(data,"staged");
    h.num[5]=flag(data,"recovery");
    if(op==133){
       auto files=get(data,"files");
       if(!h.num[5]||h.text[3].empty()||h.text[3].size()>253||h.text[8].empty()||
          !yyjson_is_uint(files)||!yyjson_get_uint(files)||yyjson_get_uint(files)>2147483647)
          return done("Check the recovered files.");
       h.num[6]=(int)yyjson_get_uint(files);
    }
    if(h.text[7].size()>36||h.text[8].size()>36||
       ((op==112||op==113)&&(h.text[7].empty()||h.text[8].empty()))||
       (op==73&&h.num[4]&&h.text[8].empty()))return done("Check the version.");
    if(op==78){
       auto fp=field(data,"recipient");
       if((fp.size()!=40&&fp.size()!=64)||
          fp.find_first_not_of("0123456789ABCDEF")!=string::npos)return done("Check the backup key.");
       for(size_t i=0;i<fp.size();i+=4){
          if(i)h.text[6]+=" ";
          h.text[6]+=fp.substr(i,4);
       }
    }
    h.num[1]=(int)yyjson_get_uint(get(data,"port"));
    h.num[2]=(int)yyjson_get_uint(get(data,"quota"));
    reviewed={job.ref,kind,ticket,"{\"op\":\"apply\""+change+",\"ticket\":"+json(ticket)+",\"until\":"+until+"}",op==133};
 }
 done();
}
static bool hostingRequest(const Job& job){
 if(hostingBusy){
    Event e{15};e.head.text[0]=job.ref;e.head.text[1]="A host request is still running.";
    e.head.num[0]=job.op;publish(std::move(e));return false;
 }
 if(hostingWorker.joinable())hostingWorker.join();
 SavedServers saved;
 if(job.op==137){
    Answer a("/_servers "+user);
    if(a.tag!="userServers"||!sameUser(a)||!readServerDigests(get(a.result,"userServers"),job.item,saved)){
       Event e{15};e.head.text[0]=job.ref;e.head.text[1]="Could not read this profile’s servers.";
       e.head.num[0]=job.op;publish(std::move(e));return false;
    }
 }
 hostingBusy=true;hostingWorker=std::thread(hostingTask,job,std::move(saved));
 return false;
}
