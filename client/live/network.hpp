// SPDX-License-Identifier: AGPL-3.0-only
// The core's network settings are session-scoped. Save only four validated
// choices, never a network configuration, server URL, proxy or credential.
static const char* const netFields[]={"smpProxyMode","smpProxyFallback","smpWebPortServers","sessionMode"};
static const char* const netChoices[][4]={
 {"never","unprotected","unknown","always"},
 {"allow","allowProtected","prohibit",nullptr},
 {"off","preset","all",nullptr},
 {"session","entity","user","server"}
};
static string networkDefaults,networkTicket,networkSnapshot,networkStartupError;
static bool validNetwork(const string& s){
 if(s.size()!=4)return false;
 for(int i=0;i<4;i++)if(s[i]<'0'||s[i]>'3'||!netChoices[i][s[i]-'0'])return false;
 return true;
}
static string networkCodes(J cfg){
 string s;
 for(int i=0;i<4;i++){
    auto val=field(cfg,netFields[i]);
    for(int j=0;j<4;j++)if(netChoices[i][j]&&val==netChoices[i][j]){s+=char('0'+j);break;}
 }
 return validNetwork(s)?s:string{};
}
static string netRead(){
 Answer a("/network");
 return a.tag=="networkConfig"?networkCodes(get(a.result,"networkConfig")):"";
}
static bool applyNetwork(J cfg,const string& codes){
 if(!validNetwork(codes)||!yyjson_is_obj(cfg))return false;
 auto d=yyjson_mut_doc_new(nullptr);
 if(!d)return false;
 auto root=yyjson_val_mut_copy(d,cfg);
 yyjson_mut_doc_set_root(d,root);
 bool ok=root!=nullptr;
 for(int i=0;ok&&i<4;i++){
    yyjson_mut_obj_remove_key(root,netFields[i]);
    ok=yyjson_mut_obj_add_str(d,root,netFields[i],netChoices[i][codes[i]-'0']);
 }
 auto raw=ok?yyjson_mut_write(d,0,nullptr):nullptr;
 yyjson_mut_doc_free(d);
 if(!raw)return false;
 string cmd=string("/_network ")+raw;
 SecureZeroMemory(raw,strlen(raw));free(raw);
 Answer a(cmd);eraseSecret(cmd);
 return a.tag=="cmdOk"&&netRead()==codes;
}
static const wstring netFile=L"\\network.prefs";
static bool storeNetwork(const string& codes){
 if(!validNetwork(codes))return false;
 string payload="VenaNet1"+codes;
 DATA_BLOB data{DWORD(payload.size()),(BYTE*)payload.data()},out{};
 if(!CryptProtectData(&data,L"Vena network",nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&out))return false;
 auto tmp=folder+netFile+L"."+std::to_wstring(GetCurrentProcessId())+L".tmp";
 HANDLE f=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
 DWORD n=0;
 bool ok=f!=INVALID_HANDLE_VALUE&&WriteFile(f,out.pbData,out.cbData,&n,nullptr)&&n==out.cbData&&FlushFileBuffers(f);
 LocalFree(out.pbData);
 if(f!=INVALID_HANDLE_VALUE){
    CloseHandle(f);
    if(ok)ok=MoveFileExW(tmp.c_str(),(folder+netFile).c_str(),MOVEFILE_WRITE_THROUGH|MOVEFILE_REPLACE_EXISTING)!=0;
    if(!ok)DeleteFileW(tmp.c_str());
 }
 return ok;
}
static bool restoreNetwork(){
 auto path=folder+netFile;
 auto attr=GetFileAttributesW(path.c_str());
 if(attr==INVALID_FILE_ATTRIBUTES)return GetLastError()==ERROR_FILE_NOT_FOUND;
 if(attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))return false;
 HANDLE f=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
 if(f==INVALID_HANDLE_VALUE)return false;
 BYTE bytes[4096];DWORD n=0;
 bool ok=ReadFile(f,bytes,sizeof bytes,&n,nullptr)&&n>0&&n<sizeof bytes;
 CloseHandle(f);
 DATA_BLOB data{n,bytes},out{};
 if(!ok||!CryptUnprotectData(&data,nullptr,nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&out))return false;
 string payload((char*)out.pbData,out.cbData);
 LocalFree(out.pbData);
 if(payload.size()!=12||payload.substr(0,8)!="VenaNet1"||!validNetwork(payload.substr(8)))return false;
 Answer a("/network");
 auto cfg=get(a.result,"networkConfig");
 networkDefaults=networkCodes(cfg);
 if(a.tag!="networkConfig"||networkDefaults.empty())return false;
 return networkDefaults==payload.substr(8)||applyNetwork(cfg,payload.substr(8));
}
// Keep the first hostname only. Discard user info, paths, query parameters,
// alternate addresses, credentials, fingerprints and ports before publishing.
static string serverHost(const string& address,int kind){
 string prefix=kind==0?"smp://":kind==1?"xftp://":"https://";
 if(address.compare(0,prefix.size(),prefix)!=0)return {};
 auto begin=prefix.size();
 auto end=address.find_first_of("/?#",begin);
 string authority=address.substr(begin,end-begin);
 auto at=authority.find('@');
 if(at!=string::npos){
    if(kind==2||at!=authority.rfind('@'))return {};
    authority.erase(0,at+1);
 }else if(kind!=2)return {};
 auto host=authority.substr(0,authority.find_first_of(",:"));
 if(host.empty()||host.size()>253||host.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")!=string::npos)return {};
 return host;
}
static bool listServers(){
 Answer a("/_servers "+user);
 auto ops=get(a.result,"userServers");
 if(a.tag!="userServers"||number(get(a.result,"user"),"userId")!=user||!yyjson_is_arr(ops))return false;
 Event e{21};e.head.num[0]=100;
 const char* const groups[]={"smpServers","xftpServers","chatRelays"};
 size_t i,n;J entry;
 yyjson_arr_foreach(ops,i,n,entry){
    auto op=get(entry,"operator");
    string provider=field(op,"tradeName");
    for(int kind=0;kind<3;kind++){
       auto list=get(entry,groups[kind]);
       size_t j,m;J s;
       yyjson_arr_foreach(list,j,m,s){
          if(flag(s,"deleted"))continue;
          Row r;
          r.num[0]=kind;
          r.num[1]=flag(s,"enabled")&&(!op||flag(op,"enabled"));
          r.num[2]=flag(s,"preset");
          auto host=serverHost(field(s,kind==2?"address":"server"),kind);
          r.text[0]=host.empty()?"Address hidden":host;
          r.text[1]=provider.empty()?"Custom":provider;
          e.rows.push_back(std::move(r));
       }
    }
 }
 publish(std::move(e));return true;
}
static bool networkRequest(const Job& job){
 auto fail=[&](string msg){notice(6,std::move(msg),job.op);return false;};
 if(job.op==100){
    if(!listServers())return fail("Could not load servers. Try again.");
    return false;
 }
 Answer current("/network");
 auto cfg=get(current.result,"networkConfig");
 auto codes=networkCodes(cfg);
 if(current.tag!="networkConfig"||codes.empty())return fail("Network settings unavailable.");
 if(networkDefaults.empty())networkDefaults=codes;
 if(job.op==99){
    if(job.item.empty()||job.item!=networkTicket||networkSnapshot!=codes||!validNetwork(job.body))
       return fail("Review network settings again.");
    networkTicket.clear();
    if(job.body!=codes){
       if(!applyNetwork(cfg,job.body)||!storeNetwork(job.body)){
          if(netRead()!=codes&&!applyNetwork(cfg,codes)){
             Answer pause("/_stop");
             notice(8,"Network settings could not be verified. Close Vena and reopen it.");
             stopping=true;
             return false;
          }
          return fail("Could not save. Previous settings restored.");
       }
       codes=job.body;
    }
 }
 networkTicket=to_string(++serial);networkSnapshot=codes;
 Event e{21};e.head.num[0]=job.op;
 e.head.text[0]=networkTicket;e.head.text[1]=codes;e.head.text[2]=networkDefaults;
 publish(std::move(e));return false;
}
