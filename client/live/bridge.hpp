// SPDX-License-Identifier: AGPL-3.0-only
// One controller, one serialized command worker and one blocking event reader.
// No SDK calls, disk access or JSON parsing in the window procedure.
#include "yyjson.h"
#include <string>
#include <vector>
#include <deque>
#include <mutex>
#include <thread>
#include <condition_variable>
#include <atomic>
#include <algorithm>
#include <chrono>
#include <memory>
#include <shlobj.h>
#include <bcrypt.h>
#include <wincrypt.h>
#ifndef VENA_SHARED
#include <map>
#include <unordered_map>
#include <unordered_set>
#include <winhttp.h>
#include "miniz.h"
#endif

namespace sx {
using std::string;
using std::wstring;
using std::to_string;
using J=yyjson_val*;
static J get(J value,const char*key){return yyjson_obj_get(value,key);}
static string str(J v){
 const char* s=yyjson_get_str(v);
 return s?string(s,yyjson_get_len(v)):"";
}
static string field(J v,const char*key){return str(get(v,key));}
static bool fitsDescription(const string& value){
 return value.size()<=8000&&value.find('\0')==string::npos;
}
static string type(J v){return field(v,"type");}
static string number(J v,const char*key){
 auto value=get(v,key);
 if(yyjson_is_raw(value))return string(yyjson_get_raw(value),yyjson_get_len(value));
 return to_string(yyjson_get_uint(value));
}
static bool flag(J v,const char*key){return yyjson_get_bool(get(v,key));}
static string json(const string& s){
 yyjson_mut_doc* d=yyjson_mut_doc_new(nullptr);
 yyjson_mut_doc_set_root(d,yyjson_mut_strn(d,s.data(),s.size()));
 char* p=yyjson_mut_write(d,0,nullptr);
 string result=p?p:"null";free(p);yyjson_mut_doc_free(d);return result;
}
static bool digits(const string& n){return !n.empty() && n.size()<=19 && n[0]!='0' && n.find_first_not_of("0123456789")==string::npos;}
static bool target(const string& n){return n.size()>1 && (n[0]=='@'||n[0]=='#') && digits(n.substr(1));}
static string utf(const wstring& s){
 int len=WideCharToMultiByte(CP_UTF8,0,s.c_str(),-1,nullptr,0,nullptr,nullptr);
 if(!len)return "";
 string out(len,0);
 WideCharToMultiByte(CP_UTF8,0,s.c_str(),-1,&out[0],len,nullptr,nullptr);
 out.pop_back();return out;
}
struct MessageTime {
 uint64_t seconds=0;
 int day=0;
 string date;
};
static string shortTime(const string& s,MessageTime* stamp=nullptr){
 SYSTEMTIME utc={},local={};
 int y,m,d,h,n,sec;
 if(sscanf(s.c_str(),"%d-%d-%dT%d:%d:%d",&y,&m,&d,&h,&n,&sec)!=6)return "";
 utc.wYear=y;utc.wMonth=m;utc.wDay=d;utc.wHour=h;utc.wMinute=n;utc.wSecond=sec;
 if(!SystemTimeToTzSpecificLocalTime(nullptr,&utc,&local))return "";
 SYSTEMTIME today;GetLocalTime(&today);
 char buf[48];
 bool sameDay=today.wYear==local.wYear && today.wMonth==local.wMonth && today.wDay==local.wDay;
 if(stamp){
    FILETIME ft{};
    if(!SystemTimeToFileTime(&utc,&ft))return "";
    stamp->seconds=((uint64_t(ft.dwHighDateTime)<<32)+ft.dwLowDateTime)/10000000;
    stamp->day=local.wYear*10000+local.wMonth*100+local.wDay;
    const char* months[]={"","Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"};
    if(sameDay)stamp->date="Today";
    else stamp->date=string(months[local.wMonth])+" "+to_string(local.wDay)+", "+to_string(local.wYear);
 }
 if(sameDay||stamp)
   sprintf_s(buf,"%02u:%02u",local.wHour,local.wMinute);
 else sprintf_s(buf,"%04u-%02u-%02u  %02u:%02u",local.wYear,local.wMonth,local.wDay,local.wHour,local.wMinute);
 return buf;
}
// The UI gets immutable snapshots, never pointers into the engine or its JSON.
struct Row {string text[10];int num[9]={};};
struct Event {int kind; Row head;std::vector<Row> rows;std::vector<BYTE> image;};
struct Job {int op;string ref,body,item;wstring path;string bindings;};
static std::deque<Job> jobs;
static std::deque<int> pictureQueue;
static std::deque<Event> updates;
static std::mutex lock;
static std::condition_variable cv;
static std::thread engine;
static std::atomic<bool> stopping{false};
static bool changed=false;
#ifndef VENA_SHARED
// Protected by lock from submission until the window consumes the result.
static bool profileChange=false;
#endif
static void publish(Event e){
 bool wake;
 {
   std::lock_guard<std::mutex> l(lock);
   wake=updates.empty();
   updates.push_back(std::move(e));
 }
 if(wake)PostMessageW(win,WM_APP+64,0,0);
}
static void notice(int kind,string text="",int op=0,string ref=""){
 Event e{kind};e.head.text[0]=std::move(text);e.head.text[1]=std::move(ref);
 e.head.num[0]=op;publish(std::move(e));
}
#ifdef VENA_SHARED
#include "pipes.hpp"
#else
static wstring folder;
static HANDLE exclusive=INVALID_HANDLE_VALUE;
static bool openFolder(){
#ifdef VENA_LAB
 wchar_t path[1024]={};if(!GetModuleFileNameW(nullptr,path,1024))return false;
 folder=wstring(path);folder.resize(folder.find_last_of(L'\\'));folder+=L"\\Disposable";
#else
 PWSTR local=nullptr;
 if(FAILED(SHGetKnownFolderPath(FOLDERID_LocalAppData,0,nullptr,&local)))return false;
 folder=wstring(local)+L"\\VenaPersonal";CoTaskMemFree(local);
#endif
 if(!CreateDirectoryW(folder.c_str(),nullptr)&&GetLastError()!=ERROR_ALREADY_EXISTS)return false;
 DWORD attrs=GetFileAttributesW(folder.c_str());
 if(attrs==INVALID_FILE_ATTRIBUTES||attrs&FILE_ATTRIBUTE_REPARSE_POINT)return false;
 exclusive=CreateFileW((folder+L"\\instance.lock").c_str(),GENERIC_READ|GENERIC_WRITE,0,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
 return exclusive!=INVALID_HANDLE_VALUE;
}
static bool exists(const wchar_t*name){return GetFileAttributesW((folder+name).c_str())!=INVALID_FILE_ATTRIBUTES;}
static bool databaseKey(char (&secret)[65]){
 BYTE key[32]={};
 const wstring file=folder+L"\\profile.key";
 if(exists(L"\\profile.key")){
   HANDLE h=CreateFileW(file.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
   if(h==INVALID_HANDLE_VALUE)return false;
   BYTE buf[4096];DWORD n=0;
   bool ok=ReadFile(h,buf,sizeof buf,&n,nullptr)!=0;CloseHandle(h);
   DATA_BLOB from{n,buf},to{};
   if(!ok||!CryptUnprotectData(&from,nullptr,nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&to))return false;
   ok=to.cbData==sizeof key;
   if(ok)memcpy(key,to.pbData,sizeof key);
   SecureZeroMemory(to.pbData,to.cbData);LocalFree(to.pbData);
   if(!ok)return false;
 }else{
   if(exists(L"\\personal_chat.db")||exists(L"\\personal_agent.db"))return false;
   if(BCryptGenRandom(nullptr,key,sizeof key,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return false;
   DATA_BLOB from{sizeof key,key},to{};
   if(!CryptProtectData(&from,L"Vena Personal",nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&to))return false;
   HANDLE h=CreateFileW(file.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
   DWORD n=0;
   bool ok=h!=INVALID_HANDLE_VALUE && WriteFile(h,to.pbData,to.cbData,&n,nullptr) && n==to.cbData && FlushFileBuffers(h);
   if(h!=INVALID_HANDLE_VALUE)CloseHandle(h);
   LocalFree(to.pbData);
   if(!ok)return false;
 }
 for(unsigned i=0;i<sizeof key;i++)sprintf_s(secret+i*2,3,"%02x",key[i]);
 SecureZeroMemory(key,sizeof key);return true;
}
static void (*releaseResult)(void*);
static char* (*parseMarkdown)(const char*);
static char* (*command)(void*,const char*);
static char* (*receive)(void*,int);
static char* (*closeStore)(void*);
static void* controller;
static char* (*encryptFile)(void*,const char*,const char*);
static char* (*decryptFile)(const char*,const char*,const char*,const char*);
static char* (*openStore)(const char*,const char*,const char*,void**);
static bool migrated=false;
static bool init(){
 wchar_t path[1024]={};
 if(!GetModuleFileNameW(nullptr,path,1000))return false;
 wstring file=wstring(path);file.resize(file.find_last_of(L'\\'));file+=L"\\core\\libsimplex.dll";
 auto dll=LoadLibraryExW(file.c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
 if(!dll)return false;
 auto boot=(void(*)(int*,char***))GetProcAddress(dll,"hs_init_with_rtsopts");
 openStore=(decltype(openStore))GetProcAddress(dll,"chat_migrate_init");
 command=(decltype(command))GetProcAddress(dll,"chat_send_cmd");
 parseMarkdown=(decltype(parseMarkdown))GetProcAddress(dll,"chat_parse_markdown");
 receive=(decltype(receive))GetProcAddress(dll,"chat_recv_msg_wait");
 closeStore=(decltype(closeStore))GetProcAddress(dll,"chat_close_store");
 encryptFile=(decltype(encryptFile))GetProcAddress(dll,"chat_encrypt_file");
 decryptFile=(decltype(decryptFile))GetProcAddress(dll,"chat_decrypt_file");
 releaseResult=(void(*)(void*))GetProcAddress(GetModuleHandleW(L"ucrtbase.dll"),"free");
 if(!boot||!openStore||!command||!receive||!closeStore||!releaseResult)return false;
 char a[]="vena",b[]="+RTS",c[]="-A4m",d[]="-H16m",e[]="--install-signal-handlers=no";
 char* args[]={a,b,c,d,e,nullptr},**argv=args;int argc=5;
 boot(&argc,&argv);
 if(exists(L"\\Migrated")){migrated=true;return true;}
 char key[65]={};
 if(exists(L"\\personal_chat.db")!=exists(L"\\personal_agent.db")||!databaseKey(key))return false;
 char* raw=openStore(utf(folder+L"\\personal").c_str(),key,"yesUp",&controller);
 SecureZeroMemory(key,sizeof key);
 if(!raw)return false;
 auto doc=yyjson_read(raw,strlen(raw),0);releaseResult(raw);
 bool ok=doc && type(yyjson_doc_get_root(doc))=="ok" && controller;
 yyjson_doc_free(doc);return ok;
}
#endif
struct Answer {
 yyjson_doc* doc=nullptr;
 J result=nullptr;
 string tag,error,storeError;
 explicit Answer(const string& cmd,yyjson_read_flag flags=0){
#ifdef VENA_SHARED
    auto text=request(cmd);
    doc=yyjson_read(text.data(),text.size(),flags);
#else
    char* text=command(controller,cmd.c_str());if(!text)return;
    doc=yyjson_read(text,strlen(text),flags);releaseResult(text);
#endif
    if(doc){
      auto root=yyjson_doc_get_root(doc);
      result=get(root,"result");tag=type(result);error=type(get(get(root,"error"),"errorType"));
      storeError=type(get(get(root,"error"),"storeError"));
    }
 }
 ~Answer(){yyjson_doc_free(doc);}
 Answer(const Answer&)=delete;
};
static string user,selected;
#ifdef VENA_SHARED
static int history=70;
#else
// Use raw item IDs, including events without a message row, to cross gaps.
struct HistoryWindow {string center,first,last,divider;};
static HistoryWindow history;
struct HistoryLookup {
 string chat,term,older,newer;
 std::vector<string> hits;
};
static HistoryLookup lookup;
#include "pictures.hpp"
#include "people.hpp"
#include "permissions.hpp"
#include "account.hpp"
#include "commands.hpp"
#include "group_menu.hpp"
static bool membersChanged=false;
#include "migration.hpp"
#ifdef VENA_CHANNEL_LAB
#include "relay_test.hpp"
#endif
#include "channels.hpp"
#include "guard.hpp"
static string reviewDigest(const string& key);
#include "hosting.hpp"
#include "network.hpp"
static void pump(){
 while(!stopping){
    char* reply=receive(controller,350000);
    if(!reply){notice(6,"Message reader stopped. Restart Vena.");return;}
    bool refresh=false,membership=false;
    if(reply[0]){
       auto doc=yyjson_read(reply,strlen(reply),0);
       auto ev=doc?get(yyjson_doc_get_root(doc),"event"):nullptr;
       if(doc&&!ev)ev=get(yyjson_doc_get_root(doc),"result");
       auto tag=type(ev);
       membership=tag.find("Member")!=string::npos || tag.find("member")!=string::npos ||
                  tag=="groupUpdated" || tag=="groupDeleted" || tag=="joinedGroup";
       refresh=tag!="hostConnected" && tag!="hostDisconnected" && tag!="connectionsDiff" && tag!="serverConnected" && tag!="serverDisconnected";
       yyjson_doc_free(doc);
    }
    releaseResult(reply);
    if(refresh){
      std::lock_guard<std::mutex> guard(lock);changed=true;
      membersChanged|=membership;cv.notify_one();
    }
 }
}

#endif
// Reference prefixes come from the native protocol. Never address a message by name.
static Row describe(J info,bool bulk=false){
 Row r;
 string kind=type(info);
 if(kind=="group"&&!get(info,"groupChatScope")){
   auto group=get(info,"groupInfo"),me=get(group,"membership");
   r.text[0]="#"+number(group,"groupId");r.text[1]=field(group,"localDisplayName");
   string role=field(me,"memberRole"),status=field(me,"memberStatus");
   bool member=status=="creator"||status=="connected"||status=="complete";
   bool writer=role=="owner"||role=="admin"||role=="moderator"||role=="member"||role=="author";
   r.text[2]=member?role:(status=="invited"?"Invitation":(status.find("pending")==0?"Awaiting approval":status));
   r.num[0]=status=="invited"?2:member&&writer?0:1;
   r.num[2]=member&&(role=="admin"||role=="owner");
   auto personal=number(me,"memberContactProfileId"),profile=number(get(me,"memberProfile"),"profileId");
   r.num[5]=!personal.empty()&&!profile.empty()&&personal!=profile;
   auto published=get(get(group,"groupProfile"),"publicGroup");
   r.num[4]=member&&!field(published,"groupLink").empty();
   r.num[6]=member&&flag(group,"useRelays")?(field(published,"groupType")=="channel"?2:1):0;
   if(r.num[6])r.num[2]=0;
#ifndef VENA_SHARED
   r.num[8]=pictures::of(get(group,"groupProfile"),bulk);
#endif
 }else if(kind=="direct"){
   auto c=get(info,"contact"),conn=get(c,"activeConn");
   auto state=field(c,"contactStatus");
   bool archived=state=="deletedByUser"||state=="deleted";
   if(!conn&&!archived)return r; // Includes the suggested service contact on a fresh profile.
   string status=type(get(conn,"connStatus"));
   r.text[0]="@"+number(c,"contactId");r.text[1]=field(c,"localDisplayName");
   r.num[0]=!archived&&(status=="ready"||status=="sndReady")?0:1;
   r.text[2]=archived?"History only":r.num[0]?"Connecting":"Direct message";
#ifndef VENA_SHARED
   r.num[8]=pictures::of(get(c,"profile"),bulk);
   auto invite=get(c,"groupDirectInv");
   auto group=number(invite,"fromGroupId_");
   if(invite&&state=="active"&&status=="prepared"&&!flag(invite,"groupDirectInvStartedConnection")&&digits(group)){
      r.num[0]=4;r.text[2]="Chat request";r.text[5]="#"+group;
   }
#endif
 }else if(kind=="contactRequest"){
   auto c=get(info,"contactRequest");
   r.text[0]="?"+number(c,"contactRequestId");r.text[1]=field(c,"localDisplayName");
   r.text[2]="Contact request";r.num[0]=3;
 }
#ifdef VENA_SHARED
 // Desktop handles requests, read status, and managing membership.
 if(r.num[0]>=2)return Row{};
 r.num[2]=0;
#endif
 return r;
}
#ifndef VENA_SHARED
// Cleared conversations may still be opened from Contacts.
static string extraChat;
static Row directoryChat(const string& ref){
 if(!target(ref))return {};
 Answer a("/_get chat "+ref+" count=1");
 if(a.tag!="apiChat"||number(get(a.result,"user"),"userId")!=user)return {};
 auto row=describe(get(get(a.result,"chat"),"chatInfo"));
 return row.text[0]==ref?row:Row{};
}
#endif
static bool chats(){
 Answer r("/_get chats "+user+" {\"type\":\"filters\",\"favorite\":false,\"unread\":false}");
 if(r.tag!="apiChats")return false;
#ifndef VENA_SHARED
 if(number(get(r.result,"user"),"userId")!=user)return false;
 pictures::beginList();
#endif
 Event out{3};
 J entry;size_t i,n;
 yyjson_arr_foreach(get(r.result,"chats"),i,n,entry){
   auto row=describe(get(entry,"chatInfo"),true);
   if(row.text[0].empty())continue;
   row.num[1]=(int)yyjson_get_uint(get(get(entry,"chatStats"),"unreadCount"));
   row.num[7]=(int)yyjson_get_uint(get(get(entry,"chatStats"),"unreadMentions"));
   out.rows.push_back(std::move(row));
 }
#ifndef VENA_SHARED
 if(!extraChat.empty()){
    for(auto& row:out.rows)if(row.text[0]==extraChat){extraChat.clear();break;}
    if(!extraChat.empty()){
       auto row=directoryChat(extraChat);
       if(!row.text[0].empty())out.rows.push_back(std::move(row));
       else extraChat.clear();
    }
 }
#endif
 publish(std::move(out));return true;
}
#ifndef VENA_SHARED
// Reading visible items changes a single badge. Fetching every chat for
// each wheel step is expensive on large profiles. Initial supplies stats.
static bool refreshUnread(const string& ref){
 Answer a("/_get chat "+ref+" initial=1");
 auto chat=get(a.result,"chat");
 if(a.tag!="apiChat"||!sameUser(a)||describe(get(chat,"chatInfo")).text[0]!=ref)return false;
 auto count=get(get(chat,"chatStats"),"unreadCount");
 auto after=get(get(a.result,"navInfo"),"afterUnread");
 if(!yyjson_is_uint(count)||!yyjson_is_uint(after)||yyjson_get_uint(after)>yyjson_get_uint(count)||
    yyjson_get_uint(count)>2147483647)return false;
 Event e{27};e.head.text[0]=ref;e.head.num[0]=(int)yyjson_get_uint(count);
 e.head.num[1]=(int)yyjson_get_uint(get(get(chat,"chatStats"),"unreadMentions"));
 publish(std::move(e));return true;
}
// Bind an in-memory review to its exact contents without keeping another
// copy of message text or embedded media after the worker returns.
static string reviewDigest(const string& key){
 BYTE digest[32];DWORD size=sizeof digest;
 if(key.empty()||key.size()>MAXDWORD||
    !CryptHashCertificate2(BCRYPT_SHA256_ALGORITHM,0,nullptr,(BYTE*)key.data(),(DWORD)key.size(),digest,&size)||
    size!=sizeof digest)return "";
 const char* hex="0123456789abcdef";
 string token;token.reserve(64);
 for(auto c:digest){token+=hex[c>>4];token+=hex[c&15];}
 return token;
}
#include "mentions.hpp"
#include "attachment.hpp"
#include "share.hpp"
static const string symbols[]={"👍","👎","😀","😢","❤","🚀"};
#endif
static string timerLabel(J meta){
 auto ttl=yyjson_get_uint(get(get(meta,"itemTimed"),"ttl"));
 if(!ttl)return "";
 if(ttl%86400==0)return to_string(ttl/86400)+"d";
 if(ttl%3600==0)return to_string(ttl/3600)+"h";
 if(ttl%60==0)return to_string(ttl/60)+"m";
 return to_string(ttl)+"s";
}
#ifndef VENA_SHARED
static bool allowsTimer(J info){
 if(type(info)=="group"){
    auto group=get(info,"groupInfo");
    return !flag(group,"useRelays")&&field(get(get(group,"fullGroupPreferences"),"timedMessages"),"enable")=="on";
 }
 auto prefs=get(get(info,"contact"),"mergedPreferences");
 auto enabled=get(get(prefs,"timedMessages"),"enabled");
 return type(info)=="direct"&&flag(enabled,"forUser")&&flag(enabled,"forContact");
}
static bool timerReady(const string& ref,const string& ttl){
 if(selected!=ref||(ttl!="60"&&ttl!="300"&&ttl!="3600"&&ttl!="86400"))return false;
 Answer fresh("/_get chat "+ref+" count=1");
 auto info=get(get(fresh.result,"chat"),"chatInfo");
 auto room=describe(info);
 return fresh.tag=="apiChat"&&sameUser(fresh)&&room.text[0]==ref&&room.num[0]==0&&allowsTimer(info);
}
#endif
// Keep identity checks on the worker. Equal member names alone never combine rows.
struct MessageRun {
 string author;
 uint64_t seconds=0;
 int day=0,count=0;
 void append(std::vector<Row>& rows,Row row,J item){
    auto meta=get(item,"meta"),dir=get(item,"chatDir");
    MessageTime stamp;
    row.text[2]=shortTime(field(meta,"itemTs"),&stamp);
    auto timer=row.num[0]!=2?timerLabel(meta):string{};
    if(!timer.empty())row.text[2]+="  ·  "+timer+" timer";
    bool edited=flag(meta,"itemEdited");
    if(edited)row.text[2]+="  ·  edited";
    if(stamp.day!=day&&(day!=0||stamp.date!="Today"))row.text[9]=stamp.date;
    auto direction=type(dir);
    string who;
    if(direction=="groupRcv"){
       auto id=number(get(dir,"groupMember"),"groupMemberId");
       if(digits(id))who="m"+id;
    }else if(direction=="directRcv"||direction=="directSnd"||direction=="groupSnd")who=direction;
    bool plain=row.num[0]!=2&&timer.empty()&&!edited&&!get(item,"quotedItem")&&!get(meta,"itemForwarded")&&
       !get(item,"file")&&type(get(get(item,"content"),"msgContent"))=="text"&&
       (row.text[5].empty()||row.text[5]=="Sent"||row.text[5]=="Received");
    if(plain&&!who.empty()&&author==who&&stamp.day!=0&&stamp.day==day&&stamp.seconds>=seconds&&
       stamp.seconds-seconds<300&&count<6&&!rows.empty()&&rows.back().text[1]==row.text[1]){
       // Bit 1 hides the repeated header. Bit 2 tightens the space below.
       rows.back().num[6]|=2;row.num[6]=1;count++;
    }else count=1;
    day=stamp.day;seconds=stamp.seconds;author=plain?std::move(who):"";
    rows.push_back(std::move(row));
 }
};
// A receipt confirms delivery. It cannot say whether the recipient read it.
static string sentLabel(J status){
 auto code=type(status);
 bool partial=field(status,"sndProgress")=="partial";
 if(code=="sndSent")return partial?"Partly sent":"Sent";
 if(code=="sndRcvd"||code=="rcvd"){
    auto receipt=field(status,"msgRcptStatus");
    if(receipt=="badMsgHash")return "Receipt mismatch";
    if(receipt!="ok")return "Unverified receipt";
    return partial?"Partly received":"Received";
 }
 if(code=="sndNew"||code=="new")return "Sending";
 if(code=="sndErrorAuth"||code=="sndError"||code=="error")return "Failed";
 if(code=="sndWarning"||code=="warning")return "Warning";
 if(code=="sent")return "Sent";
 if(code=="forwarded")return "Forwarded";
 if(code=="inactive")return "Inactive";
 return "";
}
static bool messageRow(Row& r,J item,const string& contact){
 auto meta=get(item,"meta"),dir=get(item,"chatDir"),content=get(item,"content");
 auto k=type(dir);
 bool mine=k=="directSnd"||k=="groupSnd";
 r.text[0]=number(meta,"itemId");
 r.text[1]=mine?"You":k=="groupRcv"?field(get(dir,"groupMember"),"localDisplayName"):contact;
 r.num[0]=mine?1:0;
 if(get(meta,"itemDeleted")||type(content)=="sndDeleted"||type(content)=="rcvDeleted"){
   r.text[3]="Message deleted";r.num[0]=2;return true;
 }
 auto msg=get(content,"msgContent");
 if(!msg){
    if(type(content)=="sndGroupInvitation"||type(content)=="rcvGroupInvitation"){
       r.text[3]="Group invitation";r.num[0]=2;return true;
    }
    return false;
 }
 r.text[3]=field(msg,"text");
#ifndef VENA_SHARED
 if(get(item,"file"))describeFile(r,get(item,"file"));
 else if(!describeCard(r,msg))
#endif
 {
 if(type(msg)!="text")r.text[3]="["+type(msg)+"] "+r.text[3];
 if(r.text[3].empty())r.text[3]="Unsupported message";
 }
 if(get(item,"quotedItem"))r.text[4]=field(get(get(item,"quotedItem"),"content"),"text");
 if(mine)r.text[5]=sentLabel(get(meta,"itemStatus"));
 r.num[1]=mine&&flag(meta,"editable")&&type(msg)=="text"&&r.text[3].size()<4000;
 r.num[2]=mine&&flag(meta,"deletable");
 size_t i,n;J reaction;
 yyjson_arr_foreach(get(item,"reactions"),i,n,reaction){
   auto symbol=field(get(reaction,"reaction"),"emoji");
#ifndef VENA_SHARED
   if(flag(reaction,"userReacted")){
      if(symbol=="❤️")symbol="❤";
      for(int j=0;j<6;j++)if(symbol==symbols[j])r.num[7]|=1<<j;
   }
#endif
   if(symbol=="\xe2\x9d\xa4"||symbol=="\xe2\x9d\xa4\xef\xb8\x8f"){
      r.num[3]=(int)yyjson_get_uint(get(reaction,"totalReacted"));
      r.num[4]=flag(reaction,"userReacted");
   }else if(!symbol.empty()&&symbol.size()<=12&&r.text[6].size()<90){
      r.text[6]+=symbol+" "+number(reaction,"totalReacted")+"    ";
   }
 }
 return true;
}
// Motion: 0 refresh, 1 earlier, 2 newer, 3 latest, 4 search result, 5 first open.
static bool transcript(int motion=0,const string& hit={}){
 if(!target(selected))return true;
#ifdef VENA_SHARED
 Answer a("/_get chat "+selected+" count="+to_string(history));
#else
 constexpr size_t page=70;
 auto center=motion==1?history.first:motion==2?history.last:motion==3?string{}:motion==4?hit:history.center;
 if((motion==1||motion==2)&&!digits(center))return false;
 // One extra item on each side tells us whether another page exists.
 string range=motion==5?" initial=":(center.empty()?"":" around="+center)+" count=";
 Answer a("/_get chat "+selected+range+to_string(page+1));
#endif
 if(a.tag!="apiChat")return false;
#ifndef VENA_SHARED
 if(number(get(a.result,"user"),"userId")!=user)return false;
#endif
 auto chat=get(a.result,"chat");
 Event out{4};out.head=describe(get(chat,"chatInfo"));
 if(out.head.text[0]!=selected)return false;
#ifndef VENA_SHARED
 auto ci=get(chat,"chatInfo");
 if(allowsTimer(ci))out.head.text[7]="timer";
 auto member=get(get(ci,"groupInfo"),"membership");
 auto conn=get(get(ci,"contact"),"activeConn");
 int mine=type(ci)=="group"?pictures::of(get(member,"memberProfile")):
     conn&&!get(conn,"customUserProfileId")?pictures::of(get(get(a.result,"user"),"profile")):0;
#endif
 size_t i,n;J item;
 auto items=get(chat,"chatItems");
 if(!yyjson_is_arr(items))return false;
#ifdef VENA_SHARED
 out.head.num[3]=yyjson_arr_size(items)>=(size_t)history && history<700;
#else
 const size_t size=yyjson_arr_size(items);
 auto idAt=[&](size_t index){return number(get(yyjson_arr_get(items,index),"meta"),"itemId");};
 size_t begin=0,end=size;
 string divider=motion==3?"":history.divider;
 if(motion==5){
    auto first=number(get(chat,"chatStats"),"minUnreadItemId");
    if(digits(first)){
       size_t pivot=0;
       while(pivot<size&&idAt(pivot)!=first)++pivot;
       if(pivot==size)return false;
       // Stay on the live tail whenever the first unread fits on it.
       if(size-pivot>page||yyjson_get_uint(get(get(a.result,"navInfo"),"afterTotal")))center=first;
       divider=first;
    }
 }
 if(!center.empty()){
    size_t pivot=0;
    while(pivot<size&&idAt(pivot)!=center)++pivot;
    if(pivot==size||size>2*page+3)return false;
    begin=pivot>page?pivot-page:0;
    end=std::min(size,pivot+page+1);
 }else if(size>page)begin=size-page;
 HistoryWindow window{center};
 window.divider=divider;
 if(begin<end){
    window.first=idAt(begin);window.last=idAt(end-1);
    if(!digits(window.first)||!digits(window.last))return false;
 }
 out.head.num[3]=begin>0;
 out.head.num[5]=end<size||yyjson_get_uint(get(get(a.result,"navInfo"),"afterTotal"))>0;
 out.head.num[6]=motion;
 out.head.num[7]=!center.empty();
 if(motion==4)out.head.text[6]=center;
#endif
 MessageRun run;
 yyjson_arr_foreach(items,i,n,item){
#ifndef VENA_SHARED
   if(i<begin||i>=end)continue;
#endif
   Row row;
   if(!messageRow(row,item,out.head.text[1])){run.author.clear();continue;}
#ifndef VENA_SHARED
   auto dir=get(item,"chatDir");
   auto direction=type(dir);
   row.num[8]=direction=="groupSnd"||direction=="directSnd"?mine:direction=="groupRcv"?
       pictures::of(get(get(dir,"groupMember"),"memberProfile")):direction=="directRcv"?out.head.num[8]:0;
   const bool unread=type(get(get(item,"meta"),"itemStatus"))=="rcvNew"&&digits(row.text[0]);
   const bool boundary=!divider.empty()&&row.text[0]==divider;
   if(boundary)run.author.clear();
#endif
   run.append(out.rows,std::move(row),item);
#ifndef VENA_SHARED
   // The low two bits are the grouped message layout.
   if(unread)out.rows.back().num[6]|=4;
   if(boundary)out.rows.back().num[6]|=8;
   if(direction=="groupRcv"&&out.rows.back().num[0]!=2&&flag(get(item,"meta"),"userMention"))
      out.rows.back().num[6]|=16;
#endif
 }
#ifndef VENA_SHARED
 if(motion==4&&std::none_of(out.rows.begin(),out.rows.end(),
    [&](const Row& r){return r.text[0]==center&&r.num[0]!=2;}))return false;
 history=std::move(window);
 shortcuts::append(out,ci);
#endif
 publish(std::move(out));return true;
}
#ifndef VENA_SHARED
// Search on explicit request. Neither editing the query nor drawing a result
// touches the store. Keep cursor IDs and the last set of hits on this worker.
static bool searchHistory(const Job& job){
 auto fail=[&](string reason){
    notice(6,std::move(reason),job.op,job.ref);return false;
 };
 if(!target(job.ref)||job.ref!=selected)return fail("Reopen this chat.");
 if(job.op==14){
    if(lookup.chat!=selected||!digits(job.item)||
       std::find(lookup.hits.begin(),lookup.hits.end(),job.item)==lookup.hits.end()||
       !transcript(4,job.item))return fail("Message unavailable. Search again.");
    lookup={};
    return false;
 }
 if(job.body.empty()||job.body.size()>1024||job.body.find_first_of("\r\n\0",0,3)!=string::npos)
    return fail("Enter a shorter, single-line search.");
 bool forward=job.item=="newer";
 string page;
 if(!job.item.empty()){
    const auto& id=forward?lookup.newer:lookup.older;
    if(lookup.chat!=selected||lookup.term!=job.body||!digits(id))return fail("Search again.");
    page=string(forward?" after=":" before=")+id;
 }
 Answer a("/_get chat "+selected+page+" count=31 search="+job.body);
 auto chat=get(a.result,"chat"),items=get(chat,"chatItems");
 Row room=describe(get(chat,"chatInfo"));
 if(a.tag!="apiChat"||number(get(a.result,"user"),"userId")!=user||
    room.text[0]!=selected||!yyjson_is_arr(items)||yyjson_arr_size(items)>31)return fail("Search unavailable.");
 size_t size=yyjson_arr_size(items);
 size_t first=!forward&&size>30?1:0,end=forward&&size>30?30:size;
 HistoryLookup next{selected,job.body};
 auto idAt=[&](size_t i){return number(get(yyjson_arr_get(items,i),"meta"),"itemId");};
 if(first<end){
    if(forward||first>0)next.older=idAt(first);
    if(end<size||job.item=="older")next.newer=idAt(end-1);
 }
 Event e{25};e.head.text[0]=selected;e.head.text[1]=job.body;
 e.head.num[0]=digits(next.older);e.head.num[1]=digits(next.newer);
 for(size_t i=end;i>first;--i){
    auto item=yyjson_arr_get(items,i-1);
    Row row;
    if(!messageRow(row,item,room.text[1])||row.num[0]==2||!digits(row.text[0]))continue;
    // Cards can carry private links. Show only the card title.
    Row hit;
    hit.text[0]=row.text[0];hit.text[1]=row.text[1];
    hit.text[2]=!row.text[7].empty()&&(row.num[5]||row.text[3].empty())?row.text[7]:row.text[3];
    hit.text[3]=shortTime(field(get(item,"meta"),"itemTs"));
    next.hits.push_back(row.text[0]);e.rows.push_back(std::move(hit));
 }
 lookup=std::move(next);
 publish(std::move(e));return false;
}
#endif
static bool view(){
 if(transcript())return true;
#ifndef VENA_SHARED
 // A timed or locally deleted anchor can disappear while the window is open.
 if(!history.center.empty()&&transcript(3)){
    notice(6,"History changed. Showing the latest messages.",14,selected);
    return true;
 }
#endif
 return false;
}
static bool startSession(){
 Answer who("/user");
 if(who.tag!="activeUser")return false;
 auto me=get(who.result,"user");
#ifndef VENA_SHARED
 if(!flag(me,"activeUser")||get(me,"viewPwdHash")||flag(me,"userChatRelay")||flag(me,"clientService")){
    networkStartupError="Choose a visible personal profile in SimpleX before migration.";
    return false;
 }
#endif
 user=number(me,"userId");
 if(!digits(user))return false;
#ifdef VENA_DESKTOP
 notice(1,field(me,"localDisplayName"),flag(me,"light")?4:3);
#elif defined(VENA_SHARED)
 notice(1,field(me,"localDisplayName"),2);
#else
 if(!restoreNetwork()){
    networkStartupError="Could not restore network.prefs. Chat did not start. Check your saved network settings.";
    return false;
 }
 initFiles();
 Answer start("/_start main=on snd_files=on");
 if(start.tag!="chatStarted"&&start.tag!="chatRunning")return false;
 Event opened{1};opened.head.text[0]=field(me,"localDisplayName");opened.head.num[0]=exists(L"\\light")?1:0;
 opened.head.num[8]=pictures::of(get(me,"profile"));publish(std::move(opened));
#endif
 if(!chats())notice(6,"Could not load chats. Refresh to retry.");
#ifdef VENA_DESKTOP
 else SetPropW(win,L"VenaDesktopReady",(HANDLE)1);
#endif
 return true;
}
static bool validLink(const string& link){
 if(link.empty()||link.size()>4095)return false;
 for(unsigned char c:link)if(c<=32||c==127)return false;
 return link.find("simplex:/")==0||link.find("https://")==0;
}
#ifndef VENA_SHARED
#include "item.hpp"
#include "post_batch.hpp"
#include "connect.hpp"
#include "catalog.hpp"
#include "member_contact.hpp"
#include "picture_edit.hpp"
#include "identities.hpp"
#endif
static bool handle(const Job& job){
 int op=job.op;
 const auto& ref=job.ref;const auto& body=job.body;const auto& id=job.item;
 auto reject=[&](string why){notice(6,std::move(why),op,ref);return false;};
 auto success=[&](string message){notice(5,std::move(message),op,ref);return true;};
#ifdef VENA_SHARED
 if(op==12)return false;
 if(op!=3&&op!=5&&op!=9&&op!=14)return reject("Use SimpleX Desktop for this action.");
#else
 if(op==134)return mentions::list(job);
 if(op==135||op==136)return postBatch::request(job);
 if((op>=16&&op<=19)||op==131)return peopleAction(job);
 if((op>=40&&op<=51)||op==126)return accountAction(job);
 if(op==15||(op>=52&&op<=54))return inspectItem(job);
 if((op>=60&&op<=69)||op==79||op==132)return guardRequest(job);
 if((op>=70&&op<=78)||op==112||op==113||op==133||op==137)return hostingRequest(job);
 if(op>=80&&op<=86)return attachmentAction(job);
 if(op==87||op==88)return shareAction(job);
 if(op==4||op==89||op==90)return connectionAction(job);
 if((op>=91&&op<=97)||op==111)return catalogRequest(job);
 if(op>=98&&op<=100)return networkRequest(job);
 if(op>=101&&op<=105)return memberContactAction(job);
 if(op>=106&&op<=109)return identityAction(job);
 if(op==110||(op==14&&body=="result"))return searchHistory(job);
 if(op==11||(op>=21&&op<=23))return groupLinkAction(job);
 if(op==24)return editGroupProfile(job);
 if(op>=123&&op<=125)return pictureAction(job);
 if(op>=127&&op<=130)return groupMenu::request(job);
 if(op==114||op==115)return permissions::request(job);
 if(op>=116&&op<=122)return channels::request(job);
 if(op==20){
    if(selected!=ref||ref.size()<2||ref[0]!='?'||!digits(ref.substr(1)))return reject("Select a contact request.");
    Answer r("/_reject "+ref.substr(1));
    if(r.tag!="contactRequestRejected")return reject("Request unavailable. Refresh to check.");
    return success("Request declined.");
 }
 if(op==12){
    const wstring path=folder+L"\\light";
    if(body=="1"){
      HANDLE f=CreateFileW(path.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,0,nullptr);
      if(f!=INVALID_HANDLE_VALUE)CloseHandle(f);
    }else DeleteFileW(path.c_str());
    return false;
 }
#endif
 if(op==3){
    bool request=ref.size()>1&&ref[0]=='?'&&digits(ref.substr(1));
    if(!ref.empty()&&!target(ref)&&!request)return reject("Select a chat.");
#ifndef VENA_SHARED
    const bool opening=ref!=selected;
    if(opening){clearPeople();channels::clear();postBatch::clear();shareReview.clear();conversation={};history={};lookup={};}
    if(ref!=extraChat)extraChat.clear();
#else
    if(ref!=selected)history=70;
#endif
    selected=ref;
#ifndef VENA_SHARED
    if(opening&&target(selected)&&transcript(5))return false;
#endif
    if(!view())return reject("History unavailable. Refresh to retry.");
    return false;
 }
 if(op==14){
    if(selected!=ref||!target(ref))return reject("Reopen the conversation.");
#ifdef VENA_SHARED
    history=std::min(history+70,700);return true;
#else
    int motion=body=="latest"?3:body=="newer"?2:1;
    if(!transcript(motion))return reject("Couldn’t load this page. Refresh to try again.");
    return false;
#endif
 }
 if(op==9)return true;
#ifndef VENA_SHARED
 if(op==2){
    Answer link("/_connect "+user+(body=="on"?" incognito=on":""));
    J inv=get(link.result,"connLinkInvitation");
    string address=field(inv,"connShortLink");if(address.empty())address=field(inv,"connFullLink");
    if(link.tag!="invitation"||address.empty())return reject("Cannot create a link. Check your connection.");
    notice(7,address,op);return true;
 }
 if(op==10){
    if(body.empty()||body.size()>120||body.find_first_of("\r\n\0",0,3)!=string::npos)
       return reject("Choose a short group name.");
    bool privateGroup=job.item=="incognito";
    if(!privateGroup&&!job.item.empty())return reject("Check the group identity.");
    Answer create("/_group "+user+(privateGroup?" incognito=on":"")+" {\"displayName\":"+json(body)+",\"fullName\":\"\"}");
    if(create.tag!="groupCreated")return reject("Choose another group name.");
    auto group=get(create.result,"groupInfo");
    auto owner=person(get(group,"membership"));
    auto groupId=number(group,"groupId");
    if(!sameUser(create)||!digits(groupId)||owner.role!="owner"||!digits(owner.profile)||
       !digits(owner.contactProfile)||privateGroup!=(owner.profile!=owner.contactProfile))
       return reject("Check the created group before inviting anyone.");
    notice(5,privateGroup?"Incognito group created.":"Group created.",op,"#"+groupId);return true;
 }
#endif
 if(op==6){
    bool request=ref.size()>1&&ref[0]=='?'&&digits(ref.substr(1));
    if(!request&&(!target(ref)||ref[0]!='#'))return reject("This invitation is no longer available.");
    Answer join(request?"/_accept "+ref.substr(1):"/_join "+ref);
    if(join.tag!=(request?"acceptingContactRequest":"userAcceptedGroupSent"))return reject("Could not accept. Refresh this chat.");
    return success("Accepted. Connecting…");
 }
 if(!target(ref))return reject("Chat unavailable.");
#ifndef VENA_SHARED
 if(op==13){
    if(ref!=selected||body.empty()||body.find_first_not_of("0123456789,")!=string::npos)return false;
    Answer read("/_read chat items "+ref+" "+body);
    if(read.tag=="itemsReadForChat"&&sameUser(read)&&!refreshUnread(ref))chats();
    return false;
 }
#endif
 if(op!=138&&!id.empty()&&!digits(id))return reject("Message unavailable.");
 if(op==5||op==7||op==138){
    if(body.empty()||body.size()>12000)return reject("Shorten the message.");
    string names="{}";
#ifndef VENA_SHARED
    if(!mentions::encode(ref,body,job.bindings,op==7?id:"",names))return reject(mentions::retry);
#endif
    string msg="{\"msgContent\":{\"type\":\"text\",\"text\":"+json(body)+"},\"mentions\":"+names;
    if(op!=7){
       string quote=id,ttl;
#ifndef VENA_SHARED
       if(op==138){
          auto colon=id.find(':');
          if(colon==string::npos)return reject("Choose a timer.");
          ttl=id.substr(0,colon);quote=id.substr(colon+1);
          if(!quote.empty()&&!digits(quote))return reject("Select the reply again.");
          // The core accepts ttl even when disabled and can send an untimed item.
          if(!timerReady(ref,ttl))return reject("Timer unavailable. Check chat settings.");
       }
#endif
       if(!quote.empty())msg+=",\"quotedItemId\":"+quote;
       Answer send("/_send "+ref+(ttl.empty()?"":" ttl="+ttl)+" json ["+msg+"}]");
       if(send.tag!="newChatItems"||!yyjson_arr_size(get(send.result,"chatItems")))return reject("Send failed. Your draft is still here.");
#ifndef VENA_SHARED
       if(ref==selected)history={};
       if(op==138){
          auto sent=yyjson_arr_get_first(get(send.result,"chatItems"));
          auto meta=get(get(sent,"chatItem"),"meta");
          if(!sameUser(send)||describe(get(sent,"chatInfo")).text[0]!=ref||number(get(meta,"itemTimed"),"ttl")!=ttl)
             return success("Sent. Timer unconfirmed. Check the message.");
       }
#endif
    }else{
       if(id.empty())return reject("Select a message to edit.");
       Answer edit("/_update item "+ref+" "+id+" json "+msg+"}");
       if(edit.tag!="chatItemUpdated")return reject("Edit failed. Check this message.");
    }
    return success("");
 }
 if(op==8&&!id.empty()){
    string symbol="\xe2\x9d\xa4";
#ifndef VENA_SHARED
    if(body.size()>3&&body.back()>='0'&&body.back()<='5')symbol=symbols[body.back()-'0'];
    if(ref!=selected)return reject("Reopen this chat.");
#endif
    Answer react("/_reaction "+ref+" "+id+(body=="on"||body.find("on:")==0?" on ":" off ")+"{\"type\":\"emoji\",\"emoji\":"+json(symbol)+"}");
    if(react.tag!="chatItemReaction")return reject("Reaction unavailable.");
    return success("");
 }
 return reject("Action unavailable.");
}

static void run(){
#ifdef VENA_SHARED
 if(!attach()){notice(8,"Open the launcher beside the runtime folder.");return;}
 std::thread reader(pump);
 bool ready=startSession();
 if(!ready&&!stopping&&!disconnected)notice(8,"Shared session unavailable.");
#else
 if(!openFolder()){notice(8,"Vena is already open or this profile is unavailable.");return;}
 if(!init()){notice(8,"Cannot open the core or unlock this profile. Keep the profile folder intact.");return;}
 bool ready=false;
 {
   Transfer transfer;
   if(!migrated && Answer("/user").tag=="activeUser")ready=startSession();
   else if(migrated || (Answer("/user").error=="noActiveUser" && noProfiles())){
      if(migrated)notice(9,"",23);
      else notice(2);
      while(!stopping){
         Job job;
         {std::unique_lock<std::mutex> l(lock);cv.wait(l,[]{return stopping||!jobs.empty();});
          if(stopping)break;job=std::move(jobs.front());jobs.pop_front();}
         if(job.op>=30 && job.op<=33){
            auto outcome=transfer.step(job);
            eraseSecret(job.body);
            if(outcome==Transfer::Done){
               ready=startSession();
               if(ready&&transfer.activated)notice(5,"Check your chats before finalizing in SimpleX.");
               break;
            }
            if(outcome==Transfer::Failed)break;
            continue;
         }
         if(job.op!=1||migrated||transfer.inProgress())continue;
         if(job.body.empty()||job.body.size()>96){notice(6,"Use a shorter display name.",1);continue;}
         Answer create("/_create user {\"profile\":{\"displayName\":"+json(job.body)+",\"fullName\":\"\"},\"pastTimestamp\":false,\"userChatRelay\":false,\"clientService\":false}");
         if(create.tag!="activeUser"){notice(6,"Try a different display name.",1);continue;}
         ready=startSession();break;
      }
   }
 }
#endif
 if(ready){
#ifndef VENA_SHARED
    std::thread reader(pump);
    constexpr int interval=80;
#else
    constexpr int interval=24;
#endif
    auto last=GetTickCount64();
    for(;;){
       Job job{};bool refresh=false,refreshPeople=false;int picture=0;
       {
          std::unique_lock<std::mutex> l(lock);
          cv.wait(l,[]{return stopping||changed||!jobs.empty()||!pictureQueue.empty();});
          if(stopping&&jobs.empty())break;
          auto elapsed=GetTickCount64()-last;
          if(jobs.empty()&&changed&&elapsed<interval)
            cv.wait_for(l,std::chrono::milliseconds(interval-elapsed),[]{return stopping||!jobs.empty();});
          if(!jobs.empty()){job=std::move(jobs.front());jobs.pop_front();}
          else if(!changed&&!pictureQueue.empty()){picture=pictureQueue.front();pictureQueue.pop_front();}
          refresh=changed;changed=false;
#ifndef VENA_SHARED
          refreshPeople=membersChanged;membersChanged=false;
#endif
       }
       if(job.op)refresh=handle(job)||refresh;
#ifndef VENA_SHARED
       if(picture)pictures::load(picture);
       if(job.op==4||job.op==15||job.op==61||job.op==86||job.op==89)eraseSecret(job.body);
       if((refreshPeople||job.op==9)&&!roster.ref.empty()&&!stopping)listPeople(selected);
#endif
       if(refresh&&!stopping){
          bool ok=view();ok=chats()&&ok;
          if(!ok)notice(6,"Refresh failed. Check this conversation.");
          last=GetTickCount64();
       }
    }
#ifdef VENA_SHARED
 }
 disconnected=true;
 CloseHandle(outputPipe);
 CancelSynchronousIo(reader.native_handle());
 reader.join();
#else
    reader.join();
    if(fileWorker.joinable())fileWorker.join();
#ifdef VENA_CHANNEL_LAB
    channel_test::close();
#endif
    connection.clear();
    Answer stop("/_stop");
 }else if(!stopping)notice(8,networkStartupError.empty()?"Startup failed. Reopen Vena to try again.":networkStartupError);
 if(controller){
    auto msg=closeStore(controller);
    if(!msg||msg[0])MessageBoxW(nullptr,L"Could not confirm that Vena closed the profile cleanly. Keep its files in place.",L"Vena",MB_OK|MB_ICONWARNING);
    if(msg)releaseResult(msg);
    controller=nullptr;
 }
#endif
}
static Event current{};
static Row* cursor=nullptr;
static string link;
} // namespace sx

FN void vena_start(){sx::engine=std::thread(sx::run);}
FN int vena_avatar(int id,int x,int y,int size,int radius){
#ifdef VENA_SHARED
 return 0;
#else
 return sx::pictures::draw(id,x,y,size,radius);
#endif
}
FN void vena_finish(){
 sx::stopping=true;
#ifdef VENA_SHARED
 sx::replyReady.notify_all();
#endif
 {std::lock_guard<std::mutex> l(sx::lock);sx::cv.notify_all();}
 if(sx::engine.joinable())sx::engine.join();
#ifndef VENA_SHARED
 if(sx::guardWorker.joinable())sx::guardWorker.join();
 if(sx::hostingWorker.joinable())sx::hostingWorker.join();
 sx::guardSessions.clear();
 sx::parkedGuard.clear();
 sx::pictures::tiles.clear();
#endif
 for(auto& j:sx::jobs)if(j.op>=30 && !j.body.empty())SecureZeroMemory(&j.body[0],j.body.size());
#ifndef VENA_SHARED
 if(sx::exclusive!=INVALID_HANDLE_VALUE)CloseHandle(sx::exclusive);
#endif
}
FN int vena_transfer(int op){
#ifdef VENA_SHARED
 return 0;
#else
 if(op<30||op>33)return 0;
 std::lock_guard<std::mutex> guard(sx::lock);
 if((!sx::jobs.empty()&&op!=33)||sx::stopping)return 0;
 if(op==30||op==33)sx::cancelTransfer=op==33;
 sx::jobs.emplace_back();
 auto& j=sx::jobs.back();j.op=op;
 if(op==30||op==31){
   wchar_t raw[4098]={};
   int n=GetWindowTextW(edit,raw,4098);
   int size=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,raw,n,nullptr,0,nullptr,nullptr);
   if(size>0&&n<VENA_LIMIT){
     j.body.resize(size);
     WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,raw,n,&j.body[0],size,nullptr,nullptr);
   }
   SecureZeroMemory(raw,sizeof raw);
   SetWindowTextW(edit,L"");
   SendMessageW(edit,EM_EMPTYUNDOBUFFER,0,0);
 }
 sx::cv.notify_one();return 1;
#endif
}
FN int vena_request(int op,const char*ref,size_t rl,const char*body,size_t bl,const char*item,size_t il){
 std::lock_guard<std::mutex> l(sx::lock);
 if(sx::jobs.size()>=32||sx::stopping)return 0;
#ifndef VENA_SHARED
 if(sx::profileChange)return 0;
 if(op>=107&&op<=109)sx::profileChange=true;
#endif
 if(op==3&&!sx::jobs.empty()&&sx::jobs.back().op==3)sx::jobs.pop_back();
 sx::jobs.push_back({op,std::string(ref,rl),std::string(body,bl),std::string(item,il)});
#ifndef VENA_SHARED
 if(op==5||op==7||op==81||op==138){
    auto& job=sx::jobs.back();
    auto pos=job.item.find('|');
    if(pos!=std::string::npos){job.bindings=job.item.substr(pos+1);job.item.resize(pos);}
 }
#endif
 sx::cv.notify_one();return 1;
}
FN int vena_guard_pair(const char*ref,size_t len){
#ifdef VENA_SHARED
 return 0;
#else
 if(focusMode!=32||GetWindowTextLengthW(edit)>400)return 0;
 wchar_t raw[402]={};
 int n=GetWindowTextW(edit,raw,402);
 SetWindowTextW(edit,L"");SendMessageW(edit,EM_EMPTYUNDOBUFFER,0,0);
 char value[402]={};
 int size=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,raw,n,value,401,nullptr,nullptr);
 SecureZeroMemory(raw,sizeof raw);
 int ok=size>0?vena_request(61,ref,len,value,size,"",0):0;
 SecureZeroMemory(value,sizeof value);return ok;
#endif
}
FN int vena_file_picker(int op,const char* ref,size_t rl,const char* item,size_t il,
                        const char* token,size_t tl,const char* name,size_t nl){
#ifdef VENA_SHARED
 return -1;
#else
 if(op!=80&&op!=85&&op!=123)return -1;
 auto path=sx::chooseDiskFile(op==85,std::string(name,nl),op==123);
 if(path.empty())return 0;
 std::lock_guard<std::mutex> guard(sx::lock);
 if(sx::jobs.size()>=32||sx::stopping||sx::profileChange)return -1;
 sx::jobs.push_back({op,std::string(ref,rl),std::string(token,tl),std::string(item,il),std::move(path)});
 sx::cv.notify_one();return 1;
#endif
}
FN int vena_pop(){
 std::unique_lock<std::mutex> l(sx::lock);
#ifndef VENA_SHARED
 if(sx::current.kind==15||sx::current.kind==28)sx::eraseSecret(sx::current.head.text[6]);
#endif
 if(sx::updates.empty())return 0;
 sx::current=std::move(sx::updates.front());sx::updates.pop_front();
 sx::cursor=&sx::current.head;
#ifndef VENA_SHARED
 auto op=sx::cursor->num[0];
 if(sx::current.kind==24||((sx::current.kind==6||sx::current.kind==23)&&op>=107&&op<=109))
    sx::profileChange=false;
 if(sx::current.kind==24||sx::current.kind==8)sx::eraseSecret(sx::link);
 bool reset=sx::current.kind==24||sx::current.kind==8;
 if(reset)sx::pictureQueue.clear();
 l.unlock();
 if(reset)sx::pictures::tiles.clear();
 if(sx::current.kind==30||sx::current.kind==29)sx::pictures::install(sx::current);
#endif
 if(sx::current.kind==7)sx::link=sx::cursor->text[0];
 if(sx::current.kind==12)sx::link=sx::cursor->text[3];
 return sx::current.kind;
}
FN int vena_rows(){return (int)sx::current.rows.size();}
FN void vena_row(int i){
 sx::cursor=i<0||i>=(int)sx::current.rows.size()?&sx::current.head:&sx::current.rows[i];
}
FN int vena_number(int k){return k<0||k>=9?0:sx::cursor->num[k];}
FN int vena_string(int k,char* dest,size_t len){
 if(k<0||k>=10)return 0;
 const auto& data=sx::cursor->text[k];
 if(data.size()>len)return -1;
 if(!data.empty())memcpy(dest,data.data(),data.size());
 return (int)data.size();
}
FN int vena_active(){return GetForegroundWindow()==win&&!IsIconic(win);}
#ifndef VENA_SHARED
static int copyPrivateText(const char* value,size_t length){
 if(length==0||length>16384||memchr(value,0,length))return 0;
 int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value,(int)length,nullptr,0);
 if(n<1)return 0;
#ifdef VENA_LAB
 // Synthetic copy checks must leave the actual clipboard alone.
#ifdef VENA_CHANNEL_LAB
 if(sx::current.kind==28&&sx::current.head.num[0]==121)
    return sx::channel_test::copy(value,length);
#endif
 return std::string(value,length)=="Come in when you're ready.";
#else
 if(!vena_active())return 0;
 UINT exclude=RegisterClipboardFormatW(L"ExcludeClipboardContentFromMonitorProcessing");
 if(!exclude||!OpenClipboard(win))return 0;
 bool ok=false;
 auto tag=GlobalAlloc(GMEM_MOVEABLE|GMEM_ZEROINIT,sizeof(DWORD));
 auto text=GlobalAlloc(GMEM_MOVEABLE|GMEM_ZEROINIT,(n+1)*sizeof(wchar_t));
 if(tag&&text){
    if(auto out=(wchar_t*)GlobalLock(text)){
       bool copied=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value,(int)length,out,n)==n;
       GlobalUnlock(text);
       if(copied&&EmptyClipboard()&&SetClipboardData(exclude,tag)){
          tag=nullptr;
          if(SetClipboardData(CF_UNICODETEXT,text)){text=nullptr;ok=true;}
       }
    }
 }
 if(tag)GlobalFree(tag);
 if(text)GlobalFree(text);
 CloseClipboard();return ok;
#endif
}
#endif
FN int vena_copy_message(const char* value,size_t length){
#ifdef VENA_SHARED
 return 0;
#else
 return copyPrivateText(value,length);
#endif
}
FN int vena_copy_server(){
#if defined(VENA_SHARED) || defined(VENA_LAB)
 return 0;
#else
 if(sx::current.kind!=15||sx::current.head.num[0]!=77||!vena_active())return 0;
 auto& secret=sx::current.head.text[6];
 int ok=copyPrivateText(secret.data(),secret.size());
 sx::eraseSecret(secret);
 return ok;
#endif
}
FN int vena_copy(){
 if(sx::link.empty()||!OpenClipboard(win))return 0;
 wchar_t str[8192];int len=wide(sx::link.data(),sx::link.size(),str,8192);
 size_t bytes=(len+1)*sizeof(wchar_t);
 auto block=GlobalAlloc(GMEM_MOVEABLE,bytes);bool ok=false;
 if(block){
    if(auto p=GlobalLock(block)){
       memcpy(p,str,bytes);GlobalUnlock(block);
       if(EmptyClipboard()&&SetClipboardData(CF_UNICODETEXT,block))ok=true;
    }
    if(!ok)GlobalFree(block);
 }
 CloseClipboard();return ok;
}
