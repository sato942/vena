// SPDX-License-Identifier: AGPL-3.0-only
#ifndef VENA_LAB
#error "Disposable stores only"
#endif
// Only included by the isolated channel lab. No external profiles or links.
namespace channel_test {
static void* peers[3]={};
static string addresses[2],invite;
static string call(void* peer,const string& cmd){
 auto p=command(peer,cmd.c_str());
 if(!p)return {};
 auto doc=yyjson_read(p,strlen(p),0);releaseResult(p);
 if(!doc)return {};
 auto result=get(yyjson_doc_get_root(doc),"result");
 string value=type(result);
 if(value=="userContactLinkCreated")value=field(get(result,"connLinkContact"),"connShortLink");
 if(value=="userServers"){
    value.clear();
    size_t i,n;J provider;
    yyjson_arr_foreach(get(result,"userServers"),i,n,provider){
       size_t j,m;J row;
       yyjson_arr_foreach(get(provider,"chatRelays"),j,m,row){
          if(field(row,"address")==addresses[0]&&flag(row,"enabled"))value=number(row,"chatRelayId");
       }
    }
 }
 if(value=="groupRelays"){
    auto relay=yyjson_arr_get_first(get(result,"groupRelays"));
    if(field(relay,"relayStatus")=="active")value="active";
 }
 if(value=="chatMsgContent"){
    auto msg=get(result,"msgContent");
    if(type(msg)=="chat"&&type(get(msg,"chatLink"))=="group")value=encoded(msg);
 }
 if(value=="groupMembers"){
    auto me=get(get(get(result,"group"),"groupInfo"),"membership");
    value=active(field(me,"memberStatus"))?field(me,"memberRole"):"";
 }
 if(value=="apiChat"){
    value.clear();
    size_t i,n;J item;
    yyjson_arr_foreach(get(get(result,"chat"),"chatItems"),i,n,item){
       if(field(get(item,"meta"),"itemText")=="Studio bulletin"){value="received";break;}
    }
 }
 yyjson_doc_free(doc);
 return value;
}
static bool start(int i,const string& name){
 if(peers[i])return false;
 BYTE key[32];char secret[65]={};
 if(BCryptGenRandom(nullptr,key,sizeof key,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return false;
 for(size_t j=0;j<sizeof key;j++)sprintf_s(secret+2*j,3,"%02x",key[j]);
 SecureZeroMemory(key,sizeof key);
 auto path=folder+L"\\lab-peer-"+std::to_wstring(i);
 auto raw=openStore(utf(path).c_str(),secret,"yesUp",&peers[i]);
 SecureZeroMemory(secret,sizeof secret);
 if(!raw)return false;
 releaseResult(raw);
 auto p=peers[i];
 string body="{\"profile\":{\"displayName\":"+json(name)+",\"fullName\":\"\"},\"pastTimestamp\":false,"
             "\"clientService\":false,\"userChatRelay\":"+(i==2?"false":"true")+"}";
 return p&&call(p,"/_create user "+body)=="activeUser"&&call(p,"/_start main=on")=="chatStarted";
}
static bool ready=false;
static bool prepare(){
 if(ready)return true;
 if(!arg(L"--channels")||!start(0,"Labone")||!start(1,"Labtwo"))return false;
 for(int i=0;i<2;i++){
    addresses[i]=call(peers[i],"/_address 1");
    if(addresses[i].size()<20)return false;
 }
 Answer a("/relays name=Labone "+addresses[0]+" name=Labtwo "+addresses[1]);
 ready=a.tag=="cmdOk";
 return ready;
}
static bool copy(const char* value,size_t length){
 if(!ready||length<20||length>4096||!invite.empty())return false;
 invite.assign(value,length);return true;
}
static int subscribe(int step){
 if(step==21){
    if(!ready||invite.empty()||!start(2,"Visitor"))return 0;
    auto result=call(peers[2],"/connect "+invite);
    eraseSecret(invite);
    if(result.empty()||result=="chatCmdError")return 3;
 }
 if(!peers[2])return 0;
 for(int i=0;i<400;i++){
    if(step==21){
       auto role=call(peers[2],"/_members #1");
       if(!role.empty()&&role!="chatCmdError")return role=="observer"?1:2;
    }else if(call(peers[2],"/_get chat #1 count=20")=="received")return 1;
    Sleep(100);
 }
 return 4;
}
// A second sender must receive the first channel as a card before it can
// create and return its own. Never take a target from arguments or disk.
static int returnCard(void* p,const string& id){
 if(!ready||!p||!digits(id))return 2;
 if(call(p,"/relays name=Labone "+addresses[0])!="cmdOk")return 3;
 auto relayId=call(p,"/_servers 1");
 if(!digits(relayId))return 4;
 if(call(p,"/_public group 1 "+relayId+" {\"displayName\":\"Gallery\",\"fullName\":\"\"}")!="publicGroupCreated")return 5;
 for(int i=0;i<200;i++){
    if(call(p,"/_get relays #1")=="active"){
       auto card=call(p,"/_share chat content #1 @"+id);
       if(card.empty()||card.front()!='{')return 6;
       auto tag=call(p,"/_send @"+id+" json [{\"msgContent\":"+card+",\"mentions\":{}}]");
       eraseSecret(card);
       return tag=="newChatItems"?1:7;
    }
    Sleep(100);
 }
 return 8;
}
static void close(){
 for(auto& peer:peers)if(peer){
    call(peer,"/_stop");
    auto raw=closeStore(peer);if(raw)releaseResult(raw);peer=nullptr;
 }
 for(auto& a:addresses)eraseSecret(a);
 eraseSecret(invite);
}
}
