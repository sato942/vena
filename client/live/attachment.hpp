// SPDX-License-Identifier: AGPL-3.0-only
// Included only in standalone Personal. The UI gets names and review tickets,
// never the managed paths, file keys or an executable link.
static wstring managedFiles,transferTemp;
static std::thread fileWorker;
static std::atomic<bool> fileBusy{false};
static bool initFiles(){
 auto dir=migrated?folder+L"\\Migrated":folder;
 if(!realEntry(dir,true)||!encryptFile||!decryptFile)return false;
 for(auto sub:{L"\\simplex_v1_files",L"\\simplex_v1_assets",L"\\temp"}){
    auto path=dir+sub;
    if(!migrated&&!CreateDirectoryW(path.c_str(),nullptr)&&GetLastError()!=ERROR_ALREADY_EXISTS)return false;
    if(!realEntry(path,true))return false;
 }
 if(!pathsFor(dir))return false;
 managedFiles=dir+L"\\simplex_v1_files";
 transferTemp=dir+L"\\temp";
 return true;
}
static bool plainName(const string& text,wstring& value){
 if(!safeName(text,value))return false;
 for(auto ch:value)if((ch>=0x202a&&ch<=0x202e)||(ch>=0x2066&&ch<=0x2069)||ch==0x200f||ch==0x200e)return false;
 return true;
}
static string prettySize(uint64_t n){
 char label[60];
 if(n<1024)return to_string(n)+" B";
 const double base=n<1048576?1024.:n<1073741824?1048576.:1073741824.;
 sprintf_s(label,"%.1f %s",n/base,n<1048576?"KiB":n<1073741824?"MiB":"GiB");
 return label;
}
static string fileLabel(J f){
 auto obj=get(f,"fileStatus");
 auto state=type(obj);
 if(get(f,"fileProhibited"))return "Unavailable";
 if(state=="rcvInvitation")return "Download";
 if(state=="sndComplete"||state=="rcvComplete"||field(f,"fileProtocol")=="local")return "Save a copy";
 if(state=="sndCancelled"||state=="rcvCancelled")return "Cancelled";
 if(state=="rcvAborted"||state=="sndError"||state=="rcvError")return "Failed";
 if(state=="sndWarning"||state=="rcvWarning")return "Delayed";
 if(state=="sndStored"||state=="rcvAccepted")return "Queued";
 if(state=="sndTransfer"||state=="rcvTransfer"){
    bool outgoing=state=="sndTransfer";
    auto n=yyjson_get_uint(get(obj,outgoing?"sndProgress":"rcvProgress"));
    auto total=yyjson_get_uint(get(obj,outgoing?"sndTotal":"rcvTotal"));
    string status=outgoing?"Uploading":"Downloading";
    if(total)status+=" "+to_string((int)(100.*std::min(n,total)/total))+"%";
    return status;
 }
 return "Unavailable";
}
static void describeFile(Row& row,J file){
 wstring name;
 auto raw=field(file,"fileName");
 row.text[7]=plainName(raw,name)?raw:"Attachment";
 row.text[8]=prettySize(yyjson_get_uint(get(file,"fileSize")))+"  ·  "+fileLabel(file);
}
static bool diskFile(const wstring& path){
 if(path.size()<4||path.substr(1,2)!=L":\\"||path.find(L':',2)!=wstring::npos)return false;
 auto drive=GetDriveTypeW(path.substr(0,3).c_str());
 if(drive!=DRIVE_FIXED&&drive!=DRIVE_REMOVABLE)return false;
 auto slash=path.find_last_of(L'\\');
 wstring name;
 if(!plainName(utf(path.substr(slash+1)),name))return false;
 // The system picker can return short directory names. Keep exports and uploads
 // outside the active store, including its key, archive staging and managed files.
 for(size_t start=3,i=path.find(L'\\',start);i!=wstring::npos;start=i+1,i=path.find(L'\\',start)){
    if(i==start||path[i-1]==L'.'||path[i-1]==L' '||!realEntry(path.substr(0,i),true))return false;
 }
 wchar_t parent[32768];
 DWORD count=GetLongPathNameW(path.substr(0,slash+1).c_str(),parent,32768);
 if(!count||count>=32768||folder.empty())return false;
 if(count>folder.size()&&parent[folder.size()]==L'\\'&&
    !_wcsnicmp(folder.c_str(),parent,folder.size()))return false;
 return true;
}
struct OpenFileRef {
 HANDLE h=INVALID_HANDLE_VALUE;
 BY_HANDLE_FILE_INFORMATION info{};
 ~OpenFileRef(){if(h!=INVALID_HANDLE_VALUE)CloseHandle(h);}
 bool open(const wstring& path){
    h=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
    return h!=INVALID_HANDLE_VALUE&&GetFileType(h)==FILE_TYPE_DISK&&GetFileInformationByHandle(h,&info)&&
       !(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
 }
 uint64_t size()const{return (uint64_t(info.nFileSizeHigh)<<32)+info.nFileSizeLow;}
 bool matches(const BY_HANDLE_FILE_INFORMATION& other)const{
    return info.dwVolumeSerialNumber==other.dwVolumeSerialNumber&&info.nFileIndexHigh==other.nFileIndexHigh&&
       info.nFileIndexLow==other.nFileIndexLow&&info.nFileSizeHigh==other.nFileSizeHigh&&
       info.nFileSizeLow==other.nFileSizeLow&&!CompareFileTime(&info.ftLastWriteTime,&other.ftLastWriteTime);
 }
};
static wstring freeFileName(const wstring& name){
 auto dot=name.find_last_of(L'.');
 if(dot==0)dot=wstring::npos;
 for(int n=0;n<=1000;n++){
    auto candidate=n==0?name:name.substr(0,dot)+L" ("+std::to_wstring(n)+L")"+(dot==wstring::npos?L"":name.substr(dot));
    auto path=managedFiles+L"\\"+candidate;
    if(GetFileAttributesW(path.c_str())==INVALID_FILE_ATTRIBUTES&&GetLastError()==ERROR_FILE_NOT_FOUND)return candidate;
 }
 return {};
}
static wstring stageIn(const wstring& parent){
 GUID id{};wchar_t name[42];
 if(CoCreateGuid(&id)!=S_OK||!StringFromGUID2(id,name,42))return {};
 auto path=parent+L"\\Vena-"+name+L".tmp";
 HANDLE h=CreateFileW(path.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(h==INVALID_HANDLE_VALUE)return {};
 CloseHandle(h);
 return path;
}
struct PendingFile {
 string ref,ticket,quote;
 wstring source,name;
 BY_HANDLE_FILE_INFORMATION info{};
};
static PendingFile pendingFile;
struct FileReview {
 string ref,item,file,shared,ticket,name,servers;
 int action=0;
 bool revoke=false;
 bool matches(const FileReview& other)const{
    return ref==other.ref&&item==other.item&&file==other.file&&shared==other.shared&&
           name==other.name&&action==other.action&&servers==other.servers&&revoke==other.revoke;
 }
};
static FileReview reviewedFile;
static bool selectUpload(const Job& job){
 auto reject=[&](string why){notice(6,why,80,job.ref);return false;};
 pendingFile={};
 OpenFileRef file;
 if(!diskFile(job.path)||!file.open(job.path))return reject("Choose a local file you can read.");
 if(!file.size())return reject("Choose a non-empty file.");
 auto name=freeFileName(job.path.substr(job.path.find_last_of(L'\\')+1));
 if(name.empty())return reject("Choose a shorter file name.");
 if(!job.item.empty()&&!digits(job.item))return reject("Select a reply again.");
 pendingFile={job.ref,to_string(++serial),job.item,job.path,name,file.info};
 Event e{16};auto& r=e.head;
 r.num[0]=80;r.num[1]=81;r.text[0]=job.ref;r.text[1]=pendingFile.ticket;
 r.text[2]=utf(name);r.text[3]=prettySize(file.size());r.text[4]=job.item;
 publish(std::move(e));return false;
}
static bool sendUpload(const Job& job){
 auto reject=[&](string why){notice(6,why,81,job.ref);return false;};
 if(job.body.size()>12000)return reject("Shorten the caption.");
 if(pendingFile.ref!=job.ref||pendingFile.ticket!=job.item||job.item.empty())return reject("Choose the file again.");
 if(fileBusy)return reject("A file is being prepared.");
 if(fileWorker.joinable())fileWorker.join();
 fileBusy=true;
 fileWorker=std::thread([](PendingFile file,string caption,string bindings){
    auto fail=[&](string why){fileBusy=false;notice(6,std::move(why),81,file.ref);};
    OpenFileRef input;
    if(!diskFile(file.source)||!input.open(file.source)||!input.matches(file.info))
       return fail("File changed. Choose it again.");
    auto tmp=stageIn(transferTemp);
    if(tmp.empty())return fail("Cannot prepare the file.");
    auto raw=encryptFile(controller,utf(file.source).c_str(),utf(tmp).c_str());
    auto doc=raw?yyjson_read(raw,strlen(raw),0):nullptr;
    if(raw){SecureZeroMemory(raw,strlen(raw));releaseResult(raw);}
    auto result=doc?yyjson_doc_get_root(doc):nullptr;
    auto args=get(result,"cryptoArgs");
    string payload;
    if(type(result)=="result"&&get(args,"fileKey")&&get(args,"fileNonce"))payload=encoded(args);
    yyjson_doc_free(doc);
    if(stopping||payload.empty()){
       DeleteFileW(tmp.c_str());return fail("Could not prepare the encrypted copy.");
    }
    string msg="{\"msgContent\":{\"type\":\"file\",\"text\":"+json(caption)+"}";
    if(!file.quote.empty())msg+=",\"quotedItemId\":"+file.quote;
    msg+=",\"fileSource\":{\"filePath\":"+json(utf(file.name))+",\"cryptoArgs\":"+payload+"}";
    eraseSecret(payload);
    {
       std::lock_guard<std::mutex> guard(lock);
       if(stopping){DeleteFileW(tmp.c_str());fileBusy=false;return;}
       jobs.push_back({86,file.ref,std::move(msg),utf(file.name),tmp,std::move(bindings)});
       cv.notify_one();
    }
 },std::move(pendingFile),job.body,job.bindings);
 pendingFile={};return false;
}
static bool postUpload(const Job& job){
 fileBusy=false;
 auto reject=[&](string why){notice(6,why,81,job.ref);return false;};
 string names="{}";
 if(!job.bindings.empty()){
    auto body=job.body+"}";
    auto doc=yyjson_read(body.data(),body.size(),0);
    auto caption=doc?get(yyjson_doc_get_root(doc),"msgContent"):nullptr;
    bool ok=caption&&mentions::encode(job.ref,field(caption,"text"),job.bindings,"",names);
    yyjson_doc_free(doc);
    if(!ok){DeleteFileW(job.path.c_str());return reject(mentions::retry);}
 }
 wstring name;
 if(stopping||selected!=job.ref||!plainName(job.item,name)||!realEntry(managedFiles,true)||
    !MoveFileExW(job.path.c_str(),(managedFiles+L"\\"+name).c_str(),MOVEFILE_WRITE_THROUGH)){
    DeleteFileW(job.path.c_str());return reject("File not sent. Choose it again.");
 }
 string commandText="/_send "+job.ref+" json ["+job.body+",\"mentions\":"+names+"}]";
 Answer sent(commandText);eraseSecret(commandText);
 if(sent.tag!="newChatItems"||!yyjson_arr_size(get(sent.result,"chatItems"))){
    // If the response was lost the core may still own the encrypted file.
    if(!sent.error.empty()||!sent.storeError.empty())DeleteFileW((managedFiles+L"\\"+name).c_str());
    return reject("Send unconfirmed. Check the chat.");
 }
 history={};
 notice(5,"",81,job.ref);return true;
}
static bool tagDownload(const wstring& path){
 // Preserve Windows' Internet-zone warning on a separately saved plaintext file.
 auto stream=CreateFileW((path+L":Zone.Identifier").c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(stream==INVALID_HANDLE_VALUE)return false;
 const char mark[]="[ZoneTransfer]\r\nZoneId=3\r\n";DWORD n=0;
 bool ok=WriteFile(stream,mark,sizeof mark-1,&n,nullptr)&&n==sizeof mark-1;
 CloseHandle(stream);return ok;
}
static bool saveAttachment(const Job& job,J source,uint64_t expected){
 wstring name;
 auto reject=[&](string why){notice(6,std::move(why),85,job.ref);return false;};
 if(!plainName(field(source,"filePath"),name))return reject("File unavailable on this device.");
 if(fileBusy)return reject("A file is being prepared.");
 if(fileWorker.joinable())fileWorker.join();
 auto args=get(source,"cryptoArgs");
 auto key=field(args,"fileKey"),nonce=field(args,"fileNonce");
 if(args&&(key.empty()||nonce.empty()))return reject("File unavailable on this device.");
 fileBusy=true;
 fileWorker=std::thread([](Job save,wstring src,string key,string nonce,uint64_t size){
    auto done=[&](bool ok){
       eraseSecret(key);eraseSecret(nonce);fileBusy=false;
       notice(ok?5:6,ok?"Copy saved.":"Choose a new name on a local NTFS drive.",85,save.ref);
    };
    auto& dest=save.path;
    OpenFileRef original;
    if(!diskFile(dest)||GetFileAttributesW(dest.c_str())!=INVALID_FILE_ATTRIBUTES||
       !realEntry(managedFiles,true)||!original.open(src))return done(false);
    auto tmp=stageIn(dest.substr(0,dest.find_last_of(L'\\')));
    if(tmp.empty())return done(false);
    bool ok=false;
    if(!key.empty()){
       auto raw=decryptFile(utf(src).c_str(),key.c_str(),nonce.c_str(),utf(tmp).c_str());
       ok=raw&&!*raw;if(raw)releaseResult(raw);
    }else ok=CopyFileW(src.c_str(),tmp.c_str(),FALSE)!=FALSE;
    if(ok){
       OpenFileRef check;
       ok=check.open(tmp)&&check.size()==size;
    }
    ok=ok&&!stopping&&tagDownload(tmp)&&MoveFileExW(tmp.c_str(),dest.c_str(),MOVEFILE_WRITE_THROUGH);
    if(!ok)DeleteFileW(tmp.c_str());
    done(ok);
 },job,managedFiles+L"\\"+name,std::move(key),std::move(nonce),expected);
 return false;
}
static string fileHost(J v){
 string value=str(v);
 auto at=value.find_last_of('@');
 if(at!=string::npos)value.erase(0,at+1);
 auto stop=value.find_first_of(",:/");
 if(stop!=string::npos)value.resize(stop);
 if(value.size()>253||value.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")!=string::npos)return "";
 return value;
}
static string serverSummary(J list){
 string out;
 size_t i,n;J v;
 yyjson_arr_foreach(list,i,n,v){
    auto value=fileHost(v);
    if(value.empty())continue;
    if(!out.empty())out+=", ";
    out+=value;
    if(out.size()>260)break;
 }
 return out;
}
static bool attachmentAction(const Job& job){
 if(job.op==86)return postUpload(job);
 auto reject=[&](string why){notice(6,std::move(why),job.op,job.ref);return false;};
 if(!target(job.ref)||job.ref!=selected)return reject("Reopen this chat.");
 if(managedFiles.empty()||!realEntry(managedFiles,true)||!realEntry(transferTemp,true))
    return reject("File storage unavailable.");
 if(job.op==80)return selectUpload(job);
 if(job.op==81)return sendUpload(job);
 if(!digits(job.item))return reject("Select a file.");
 Answer info("/_get item info "+job.ref+" "+job.item);
 auto wrap=get(info.result,"chatItem"),item=get(wrap,"chatItem"),meta=get(item,"meta");
 auto f=get(item,"file"),servers=get(get(info.result,"chatItemInfo"),"fileXftpServers");
 string raw=field(f,"fileName"),id=number(f,"fileId");
 if(info.tag!="chatItemInfo"||number(get(info.result,"user"),"userId")!=user||
    describe(get(wrap,"chatInfo")).text[0]!=job.ref||number(meta,"itemId")!=job.item||
    get(meta,"itemDeleted")||get(f,"fileProhibited")||!digits(id))return reject("File no longer available.");
 wstring name;
 if(!plainName(raw,name))return reject("Unsupported file name.");
 auto status=type(get(f,"fileStatus"));
 bool incoming=type(get(item,"chatDir"))=="groupRcv"||type(get(item,"chatDir"))=="directRcv";
 int action=0;
 if(incoming&&status=="rcvInvitation")action=83;
 else if(status=="rcvAccepted"||status=="rcvTransfer"||status=="sndStored"||status=="sndTransfer"||
         status=="sndWarning"||status=="rcvWarning")action=84;
 else if((status=="sndComplete"||status=="rcvComplete"||status=="sndCancelled")&&get(f,"fileSource"))action=85;
 auto size=yyjson_get_uint(get(f,"fileSize"));
 FileReview review{job.ref,job.item,id,field(meta,"itemSharedMsgId"),"",raw,encoded(servers),action};
 auto protocol=field(f,"fileProtocol");
 review.revoke=!incoming&&status=="sndComplete"&&(protocol=="xftp"||protocol=="XFTP");
 if(job.op==82){
    review.ticket=to_string(++serial);reviewedFile=review;
    Event e{16};auto& h=e.head;h.num[0]=82;h.num[1]=action;h.num[2]=incoming;h.num[3]=review.revoke;
    h.text[0]=job.ref;h.text[1]=review.ticket;h.text[2]=raw;h.text[3]=prettySize(size);
    h.text[4]=job.item;h.text[5]=fileLabel(f);h.text[6]=serverSummary(servers);
    publish(std::move(e));return false;
 }
 bool revoke=review.revoke&&job.op==84;
 if((action!=job.op&&!revoke)||!review.matches(reviewedFile)||job.body!=reviewedFile.ticket||job.body.empty())
    return reject("Transfer changed. Select the file again.");
 if(job.op==85)return saveAttachment(job,get(f,"fileSource"),size);
 if(job.op==83){
    Answer receive("/freceive "+id+" approved_relays=on encrypt=on");
    if(receive.tag!="rcvFileAccepted")return reject("Download not started. Check the offer.");
 }else{
    Answer cancel("/fcancel "+id);
    if(cancel.tag!="rcvFileCancelled"&&cancel.tag!="sndFileCancelled")
       return reject("Could not cancel. Check the transfer.");
 }
 reviewedFile={};
 notice(5,job.op==83?"Download accepted.":revoke?"Stop sharing requested.":"Transfer cancelled.",job.op,job.ref);
 return true;
}
// The only sources of paths are a local Windows file dialog and the isolated lab.
static wstring chooseDiskFile(bool save,const string& name,bool photo=false){
#ifdef VENA_LAB
 wchar_t path[1024]={};
 if(!GetModuleFileNameW(nullptr,path,1024))return {};
 auto root=wstring(path);
 return root.substr(0,root.find_last_of(L'\\'))+(photo?L"\\Portrait.png":save?L"\\Export.bin":L"\\Studio sample.bin");
#else
 IFileDialog* dlg=nullptr;
 if(FAILED(CoCreateInstance(save?CLSID_FileSaveDialog:CLSID_FileOpenDialog,nullptr,CLSCTX_INPROC_SERVER,
                            IID_PPV_ARGS(&dlg))))return {};
 FILEOPENDIALOGOPTIONS opts=FOS_FORCEFILESYSTEM|FOS_NOCHANGEDIR|FOS_PATHMUSTEXIST|
    FOS_DONTADDTORECENT|FOS_NODEREFERENCELINKS|(save?0:FOS_FILEMUSTEXIST);
 wstring filename,out;
 if(save&&plainName(name,filename))dlg->SetFileName(filename.c_str());
 COMDLG_FILTERSPEC types[]={{L"Pictures",L"*.jpg;*.jpeg;*.png"}};
 if(photo)dlg->SetFileTypes(1,types);
 dlg->SetTitle(photo?L"Choose a picture":save?L"Save a new copy":L"Attach a file");
 if(SUCCEEDED(dlg->SetOptions(opts))&&SUCCEEDED(dlg->Show(win))){
    IShellItem* item=nullptr;PWSTR raw=nullptr;
    if(SUCCEEDED(dlg->GetResult(&item))){
       if(SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH,&raw))){out=raw;CoTaskMemFree(raw);}
       item->Release();
    }
 }
 dlg->Release();return out;
#endif
}
