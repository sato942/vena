// SPDX-License-Identifier: AGPL-3.0-only
// Included inside sx, only in standalone Vena. The startup worker owns the
// controller until the user confirms a move. Never read the Desktop profile.
static void eraseSecret(string& value){
 if(!value.empty())SecureZeroMemory(&value[0],value.size());
 value.clear();
}
static bool noProfiles(){
 Answer users("/users");
 auto list=get(users.result,"users");
 return users.tag=="usersList" && yyjson_is_arr(list) && !yyjson_arr_size(list);
}
static bool shutdownStore(){
 if(!controller)return true;
 auto res=closeStore(controller);controller=nullptr;
 bool ok=res&&!res[0];if(res)releaseResult(res);
 return ok;
}
static bool openAt(const wstring& prefix,const string& key,bool create){
 if(controller||key.empty())return false;
 auto text=openStore(utf(prefix).c_str(),key.c_str(),create?"yesUp":"error",&controller);
 auto doc=text?yyjson_read(text,strlen(text),0):nullptr;
 bool ok=doc&&type(yyjson_doc_get_root(doc))=="ok"&&controller;
 yyjson_doc_free(doc);if(text)releaseResult(text);
 if(!ok)shutdownStore();
 return ok;
}
static bool realEntry(const wstring& path,bool dir){
 DWORD a=GetFileAttributesW(path.c_str());
 return a!=INVALID_FILE_ATTRIBUTES && !(a&FILE_ATTRIBUTE_REPARSE_POINT) &&
     bool(a&FILE_ATTRIBUTE_DIRECTORY)==dir;
}
static bool pathsFor(const wstring& dir){
 return Answer("/set file paths {\"appFilesFolder\":"+json(utf(dir+L"\\simplex_v1_files"))+
    ",\"appTempFolder\":"+json(utf(dir+L"\\temp"))+
    ",\"appAssetsFolder\":"+json(utf(dir+L"\\simplex_v1_assets"))+"}").tag=="cmdOk";
}
static bool pairPresent(const wstring& dir){
 return realEntry(dir,true)&&realEntry(dir+L"\\simplex_v1_chat.db",false)&&
    realEntry(dir+L"\\simplex_v1_agent.db",false)&&realEntry(dir+L"\\simplex_v1_files",true)&&
    realEntry(dir+L"\\simplex_v1_assets",true)&&realEntry(dir+L"\\temp",true);
}
static string checkProfile(const wstring& dir,bool installed=false){
 if(!pairPresent(dir)||!pathsFor(dir))return "";
 Answer users("/users"),who("/user");
 auto list=get(users.result,"users"),account=get(who.result,"user");
 auto id=number(account,"userId");
 // The incoming archive must contain exactly one identity. After activation,
 // Personal can create more profiles in the already installed store.
 if(users.tag!="usersList"||!yyjson_arr_size(list)||(!installed&&yyjson_arr_size(list)!=1)||who.tag!="activeUser"||
    !digits(id)||!flag(account,"activeUser")||get(account,"viewPwdHash")||
    flag(account,"userChatRelay")||flag(account,"clientService"))return "";
 size_t activeUsers=0,idx,total;J entry;
 yyjson_arr_foreach(list,idx,total,entry){
    auto p=get(entry,"user");
    if(flag(p,"activeUser")){
       if(number(p,"userId")!=id||get(p,"viewPwdHash"))return "";
       ++activeUsers;
    }
 }
 if(activeUsers!=1)return "";
 Answer roster("/_get chats "+id+" {\"type\":\"filters\",\"favorite\":false,\"unread\":false}");
 auto rows=get(roster.result,"chats");
 if(roster.tag!="apiChats"||!yyjson_is_arr(rows))return "";
 size_t count=0,i,n;J row;
 yyjson_arr_foreach(rows,i,n,row){
   auto info=get(row,"chatInfo");
   if(type(info)=="group"||(type(info)=="direct"&&get(get(info,"contact"),"activeConn")))++count;
 }
 auto name=field(account,"localDisplayName");
 if(name.empty()||name.size()>256||name.find_first_of("\r\n")!=string::npos)return "";
 return name+"   ·   "+to_string(count)+(count==1?" chat":" chats");
}

static constexpr uint64_t transferLimit=512ULL*1024*1024;
static constexpr uint64_t extractedLimit=1024ULL*1024*1024;
struct WriteTarget{HANDLE handle;uint64_t offset=0;uint64_t size;};
static size_t writePart(void* p,mz_uint64 offset,const void* data,size_t len){
 auto& dst=*(WriteTarget*)p;
 DWORD wrote=0;
 if(stopping||offset!=dst.offset||len>dst.size-dst.offset||len>MAXDWORD||
    !WriteFile(dst.handle,data,(DWORD)len,&wrote,nullptr)||wrote!=len)return 0;
 dst.offset+=len;return len;
}
// No generic unzip. Only the exact SimpleX database pair and single-level
// attachment/wallpaper names can be created. Refuse collisions and devices.
static bool safeName(const string& part,wstring& name){
 if(part.empty()||part.size()>768||part.back()=='.'||part.back()==' '||
    part.find_first_of("\\/:*?\"<>|")!=string::npos)return false;
 for(unsigned char c:part)if(c<32)return false;
 wchar_t s[256];
 int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,part.data(),(int)part.size(),s,255);
 if(n<=0)return false;
 name.assign(s,n);
 auto stem=name.substr(0,name.find(L'.'));
 while(!stem.empty()&&stem.back()==' ')stem.pop_back();
 if(stem.empty())return false;
 CharUpperBuffW(&stem[0],(DWORD)stem.size());
 return stem!=L"CON"&&stem!=L"PRN"&&stem!=L"AUX"&&stem!=L"NUL"&&stem!=L"CONIN$"&&stem!=L"CONOUT$"&&
     !(stem.size()==4&&(stem.substr(0,3)==L"COM"||stem.substr(0,3)==L"LPT")&&
         wcschr(L"0123456789¹²³",stem.back()));
}
static bool unpackEntries(mz_zip_archive& z,const wstring& dest){
 auto entries=mz_zip_reader_get_num_files(&z);
 if(entries<2||entries>20000)return false;
 string files="simplex_v1_files/",walls="simplex_v1_assets/wallpapers/";
 for(auto child:{L"\\simplex_v1_files",L"\\simplex_v1_assets",L"\\simplex_v1_assets\\wallpapers",L"\\temp"})
   if(!CreateDirectoryW((dest+child).c_str(),nullptr))return false;
 uint64_t total=0;
 for(mz_uint i=0;i<entries;i++){
   mz_zip_archive_file_stat meta{};
   if(stopping||!mz_zip_reader_file_stat(&z,i,&meta)||!meta.m_is_supported||meta.m_is_encrypted||
      ((meta.m_external_attr>>16)&0170000)==0120000||meta.m_uncomp_size>extractedLimit-total)return false;
   total+=meta.m_uncomp_size;
   string path=meta.m_filename;
   if(mz_zip_reader_get_filename(&z,i,nullptr,0)!=path.size()+1)return false;
   if(meta.m_is_directory){
     if(path!=files&&path!=walls&&path!="simplex_v1_assets/")return false;
     continue;
   }
   wstring target;
   if(path=="simplex_v1_agent.db"||path=="simplex_v1_chat.db"){
     if(!meta.m_uncomp_size)return false;
     target=dest+L"\\"+wstring(path.begin(),path.end());
   }else{
     auto prefix=path.rfind(files,0)==0?files:walls;
     wstring name;
     if(path.rfind(prefix,0)!=0||!safeName(path.substr(prefix.size()),name))return false;
     target=dest+(prefix==files?L"\\simplex_v1_files\\":L"\\simplex_v1_assets\\wallpapers\\")+name;
   }
   HANDLE f=CreateFileW(target.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
   if(f==INVALID_HANDLE_VALUE)return false;
   WriteTarget out{f,0,meta.m_uncomp_size};
   bool complete=mz_zip_reader_extract_to_callback(&z,i,writePart,&out,0)&&out.offset==out.size&&FlushFileBuffers(f);
   CloseHandle(f);if(!complete)return false;
 }
 return pairPresent(dest);
}
static bool unpack(const wstring& file,const wstring& target){
 if(!realEntry(file,false)||!CreateDirectoryW(target.c_str(),nullptr))return false;
 FILE* in=_wfopen(file.c_str(),L"rb");if(!in)return false;
 mz_zip_archive z{};
 bool ok=false;
 if(mz_zip_reader_init_cfile(&z,in,0,MZ_ZIP_FLAG_DO_NOT_SORT_CENTRAL_DIRECTORY)){
   ok=unpackEntries(z,target);
   mz_zip_reader_end(&z);
 }
 fclose(in);return ok;
}
static std::atomic<bool> cancelTransfer{false};
static const char* receiveArchive(const wstring& tmp,string& uri){
 const char* fail="Download failed. Check the link and try again.";
 if(uri.size()>4094||uri.find_first_of(" \t\r\n")!=string::npos||
    !(uri.rfind("simplex:/file#",0)==0||uri.rfind("https://simplex.chat/file#",0)==0))
    return "Paste a SimpleX migration link.";
 // No user data in the disposable transfer controller.
 BYTE random[32]={};
 if(BCryptGenRandom(nullptr,random,32,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return fail;
 char secret[65]={};
 for(int i=0;i<32;i++)sprintf_s(secret+2*i,3,"%02x",random[i]);
 SecureZeroMemory(random,sizeof random);
 string k=secret;SecureZeroMemory(secret,sizeof secret);
 bool opened=openAt(tmp+L"\\download",k,true);eraseSecret(k);
 if(!opened||!pathsFor(tmp))return fail;
 string cmd="/_download info "+uri;Answer info(cmd);eraseSecret(cmd);
 auto net=get(get(info.result,"fileMeta"),"networkConfig");
 if(info.tag!="standaloneFileInfo"||!yyjson_is_obj(net))return "Use a link from Archive and upload in SimpleX.";
 auto mode=field(net,"hostMode");
 if((get(net,"networkProxy")&&!yyjson_is_null(get(net,"networkProxy")))||
    (get(net,"socksProxy")&&!yyjson_is_null(get(net,"socksProxy")))||
    !(mode=="public"||(mode=="onionViaSocks"&&!flag(net,"requiredHostMode"))))
    return "Unsupported network settings. Use SimpleX.";
 Answer who("/_create user {\"profile\":{\"displayName\":\"Transfer\",\"fullName\":\"\"},\"pastTimestamp\":false,\"userChatRelay\":false,\"clientService\":false}");
 auto id=number(get(who.result,"user"),"userId");
 if(!digits(id)||Answer("/_start main=on").tag!="chatStarted")return fail;
 wstring file=tmp+L"\\archive.zip";
 cmd="/_download "+id+" "+uri+" "+utf(file);
 Answer response(cmd);eraseSecret(cmd);eraseSecret(uri);
 if(response.tag!="rcvStandaloneFileCreated")return fail;
 auto end=GetTickCount64()+180000;
 while(!stopping&&!cancelTransfer&&GetTickCount64()<end){
    auto raw=receive(controller,250000);
    if(!raw)return fail;
    auto doc=yyjson_read(raw,strlen(raw),0);
    releaseResult(raw);
    auto root=doc?yyjson_doc_get_root(doc):nullptr;
    auto ev=get(root,"event");if(!ev)ev=get(root,"result");
    string tag=type(ev);
    auto bytes=yyjson_get_uint(get(ev,"totalSize"));
    bool done=tag=="rcvStandaloneFileComplete";
    bool error=tag=="rcvFileError"||tag=="rcvFileCancelled"||get(root,"error");
    yyjson_doc_free(doc);
    WIN32_FILE_ATTRIBUTE_DATA fileInfo{};
    if(GetFileAttributesExW(file.c_str(),GetFileExInfoStandard,&fileInfo)){
        if(fileInfo.nFileSizeHigh||fileInfo.nFileSizeLow>transferLimit)bytes=transferLimit+1;
    }
    if(bytes>transferLimit)return "This archive exceeds 512 MB. Use SimpleX.";
    if(done)return nullptr;
    if(error)return fail;
 }
 return fail;
}

// Remove only files in a directory created by this attempt. Never follow links.
static void cleanStage(const wstring& path,int depth=0){
 if(depth>6||!realEntry(path,true))return;
 WIN32_FIND_DATAW f{};
 HANDLE scan=FindFirstFileW((path+L"\\*").c_str(),&f);
 if(scan!=INVALID_HANDLE_VALUE){
    do{
       if(!wcscmp(f.cFileName,L".")||!wcscmp(f.cFileName,L"..")||
          (f.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT))continue;
       wstring item=path+L"\\"+f.cFileName;
       if(f.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)cleanStage(item,depth+1);
       else DeleteFileW(item.c_str());
    }while(FindNextFileW(scan,&f));
    FindClose(scan);
 }
 RemoveDirectoryW(path.c_str());
}
// A single directory rename without replacement commits the pair and files.
// No network session is started on imported data before that decision.
struct Transfer {
 enum Status {Waiting,Done,Failed};
 wstring tmp;
 const wstring dest=folder+L"\\Migrated";
 string key;
 bool activated=false;
 bool inProgress()const{return !tmp.empty();}
 void clear(){
    eraseSecret(key);
    if(!tmp.empty()&&tmp.rfind(folder+L"\\Move-",0)==0&&realEntry(tmp,true)){
       cleanStage(tmp);
    }
    tmp.clear();
 }
 ~Transfer(){clear();}
 Status show(int box,const string& text=""){
    notice(9,text,box);return Waiting;
 }
 Status reject(const string& text){
    clear();return show(19,text);
 }
 Status step(Job& job){
    if(migrated){
       if(job.op!=31)return Waiting;
       if(!pairPresent(dest))return Failed;
       if(!openAt(dest+L"\\simplex_v1",job.body,false))
           return show(23,"Check the passphrase and database version.");
       if(checkProfile(dest,true).empty())return Failed;
       return Done;
    }
    if(job.op==33){clear();return show(0);}
    if(job.op==30&&tmp.empty()){
       if(exists(L"\\Migrated")||!noProfiles())return Failed;
       GUID id{};wchar_t name[41];
       if(CoCreateGuid(&id)!=S_OK||!StringFromGUID2(id,name,41))return reject("Could not prepare a transfer folder.");
       auto dir=folder+L"\\Move-"+name;
       if(!CreateDirectoryW(dir.c_str(),nullptr))return reject("Could not create a transfer folder.");
       tmp=dir;
       auto original=controller;controller=nullptr;
       auto error=receiveArchive(tmp,job.body);
       if(controller){Answer stop("/_stop");}
       bool ok=shutdownStore();controller=original;
       if(cancelTransfer||stopping){clear();return show(0);}
       if(error||!ok)return reject(error?error:"Could not close the download. Try again.");
       if(!unpack(tmp+L"\\archive.zip",tmp+L"\\ready"))
          return reject("Invalid or unsupported SimpleX archive.");
       DeleteFileW((tmp+L"\\archive.zip").c_str());
       return show(21);
    }
    auto dir=tmp+L"\\ready";
    if(tmp.empty()||!pairPresent(dir))return Failed;
    if(job.op==31&&key.empty()){
       auto original=controller;controller=nullptr;
       bool opened=openAt(dir+L"\\simplex_v1",job.body,false);
       string summary=opened?checkProfile(dir):"";
       bool ok=shutdownStore();controller=original;
       if(!opened)return show(21,"Check the passphrase and database version.");
       if(summary.empty()||!ok)return reject("Use a single visible profile with this version.");
       key.swap(job.body);
       return show(22,summary);
    }
    if(job.op==32&&!key.empty()){
       if(stopping||!noProfiles()||exists(L"\\Migrated")||!shutdownStore())return Failed;
       if(!MoveFileExW(dir.c_str(),dest.c_str(),MOVEFILE_WRITE_THROUGH))return Failed;
       migrated=activated=true;
       if(!openAt(dest+L"\\simplex_v1",key,false)||checkProfile(dest).empty())return Failed;
       clear();return Done;
    }
    return Failed;
 }
};
