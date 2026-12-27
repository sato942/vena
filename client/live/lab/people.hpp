// SPDX-License-Identifier: AGPL-3.0-only
#ifndef VENA_LAB
#error "Disposable profiles only"
#endif
// A second, independent controller connects only to the freshly generated fixture.
// No externally supplied address, database path or existing identity is accepted.
static void* peer=nullptr;
// Measure a decoded snapshot entering the actual Blood list handler. No controller or network.
FN int vena_sample(int count,int turn){
 static double started;
 static std::vector<double> samples;
 if(!arg(L"--list-bench"))return 0;
 if(count==0)return 1;
 if(count>0){
    sx::Event e{3};e.rows.reserve(count);
    for(int j=0;j<count;j++){
       int id=(j+turn*7)%count+1;
       sx::Row r;r.text[0]="#"+std::to_string(id);r.text[1]="Lab "+std::to_string(id);
       r.text[2]="member";r.num[1]=id%20;
       e.rows.push_back(std::move(r));
    }
    sx::publish(std::move(e));started=now();return 1;
 }
 auto ms=now()-started;
 if(turn>0)samples.push_back(ms);
 if(turn==60){
    std::sort(samples.begin(),samples.end());
    FILE* f=_wfopen(L"list.csv",L"a");
    if(!f)return 0;
    if(count==-100)fprintf(f,"chats,median_ms,p95_ms,worst_ms\n");
    fprintf(f,"%d,%.4f,%.4f,%.4f\n",-count,samples[29],samples[56],samples.back());
    fclose(f);samples.clear();
 }
 return 1;
}
static std::string peerRequest(const std::string& cmd){
 auto raw=sx::command(peer,cmd.c_str());
 if(!raw)return {};
 auto doc=yyjson_read(raw,strlen(raw),0);sx::releaseResult(raw);
 auto result=sx::type(sx::get(yyjson_doc_get_root(doc),"result"));
 yyjson_doc_free(doc);return result;
}
FN int vena_peer(int step){
 if(!arg(L"--network"))return 0;
 if(step==0)return 1;
 if(step==1){
   if(peer||sx::link.empty())return 0;
   // Use a short-lived random database key. Both fixtures live next to the lab executable.
   BYTE key[32];char secret[65]={};
   if(BCryptGenRandom(nullptr,key,sizeof key,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return 0;
   for(size_t i=0;i<sizeof key;i++)sprintf_s(secret+2*i,3,"%02x",key[i]);
   SecureZeroMemory(key,sizeof key);
   char* raw=sx::openStore(sx::utf(sx::folder+L"\\peer").c_str(),secret,"yesUp",&peer);
   SecureZeroMemory(secret,sizeof secret);
   if(!raw)return 0;
   sx::releaseResult(raw);
   if(!peer||peerRequest("/_create user {\"profile\":{\"displayName\":\"Linden\",\"fullName\":\"\"},\"pastTimestamp\":false,\"userChatRelay\":false,\"clientService\":false}")!="activeUser")return 0;
   if(peerRequest("/_start main=on")!="chatStarted")return 0;
   return !peerRequest("/connect "+sx::link).empty();
 }
 if(step==2&&peer){
    auto end=GetTickCount64()+45000;
    while(GetTickCount64()<end){
       auto event=sx::receive(peer,300000);
       if(!event)return 0;
       bool invitation=strstr(event,"receivedGroupInvitation")!=nullptr;
       sx::releaseResult(event);
       if(invitation)return peerRequest("/_join #1")=="userAcceptedGroupSent";
    }
 }
 if(step==3&&peer){
    peerRequest("/_stop");
    char* raw=sx::closeStore(peer);peer=nullptr;
    bool ok=raw&&!*raw;if(raw)sx::releaseResult(raw);
    return ok;
 }
 if(step==4&&peer){
    return peerRequest("/_send #1 json [{\"msgContent\":{\"type\":\"text\",\"text\":\"Check this post\"},\"mentions\":{}}]")=="newChatItems";
 }
 return 0;
}
