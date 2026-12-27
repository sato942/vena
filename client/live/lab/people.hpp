// SPDX-License-Identifier: AGPL-3.0-only
#ifndef VENA_LAB
#error "Disposable profiles only"
#endif
// A second, independent controller connects only to the freshly generated fixture.
// No externally supplied address, database path or existing identity is accepted.
static void* peer=nullptr;
static void* firstPeer=nullptr;
// Local projection fixture. Run before the lab starts either controller.
static int sampleTranscript(){
 sx::Event e{4};e.head.text[0]="#7";e.head.text[2]="member";
 sx::MessageRun run;
 const char* body[]={"I'll bring the paper.","And pencils.","We have plenty of ink.","I'll open the studio.",
    "Which room are we in?","The print room, next to the courtyard.","See you at noon!","The door is open.",
    "Come in when you're ready.","I saved a spot for you."};
 for(int j=0;j<10;j++){
    bool me=j==4||j==6;
    auto name=j<3||j==5?"Rowan":"Linden";
    std::string dir=me?"{\"type\":\"groupSnd\"}":"{\"type\":\"groupRcv\",\"groupMember\":{\"groupMemberId\":"+
       std::to_string(j==2?6:j<2?5:j==5?5:3)+",\"localDisplayName\":"+sx::json(name)+"}}";
    auto date=std::string(j<7?"2025-08-08":"2025-08-09")+"T09:"+(j<3?"15":j<7?"26":"35")+":00Z";
    auto raw="{\"chatDir\":"+dir+",\"meta\":{\"itemId\":"+std::to_string(j+1)+",\"itemTs\":"+sx::json(date)+
       ",\"itemStatus\":{\"type\":\"sndSent\"},\"editable\":true,\"deletable\":true},\"content\":{\"msgContent\":{\"type\":\"text\",\"text\":"+sx::json(body[j])+"}}"+
       (j==5?",\"quotedItem\":{\"content\":{\"text\":\"Which room are we in?\"}}":"")+"}";
    auto doc=yyjson_read(raw.data(),raw.size(),0);if(!doc)return 0;
    auto item=yyjson_doc_get_root(doc);
    sx::Row row;
    if(!sx::messageRow(row,item,"")){yyjson_doc_free(doc);return 0;}
    run.append(e.rows,std::move(row),item);yyjson_doc_free(doc);
 }
 sx::publish(std::move(e));return 1;
}
static int sampleDelivery(){
 const char* raw=R"({
    "meta":{"itemStatus":{"type":"sndRcvd","msgRcptStatus":"ok","sndProgress":"partial"},
            "itemForwarded":{"type":"contact","chatName":"Rowan","contactId":6,"chatItemId":45}},
    "forwardedFromChatItem":{"chatInfo":{"type":"direct","contact":{"contactId":6}},
      "chatItem":{"meta":{"itemId":45,"itemTs":"2025-08-08T09:15:00Z"}}},
    "fileXftpServers":["xftp://example@test.invalid:443","unsafe host"],
    "memberDeliveryStatuses":[
      {"groupMemberId":1,"memberDeliveryStatus":{"type":"rcvd","msgRcptStatus":"ok"},"sentViaProxy":true},
      {"groupMemberId":2,"memberDeliveryStatus":{"type":"sent"}},
      {"groupMemberId":3,"memberDeliveryStatus":{"type":"rcvd","msgRcptStatus":"badMsgHash"}},
      {"groupMemberId":4,"memberDeliveryStatus":{"type":"new"}},
      {"groupMemberId":5,"memberDeliveryStatus":{"type":"error"}}]
 })";
 auto doc=yyjson_read(raw,strlen(raw),0);if(!doc)return 0;
 auto info=yyjson_doc_get_root(doc);
 sx::Event e{13};e.head.text[0]="#7";e.head.text[1]="5";e.head.text[3]="You";
 e.rows.resize(7);e.rows.back().text[0]="Which room are we in?";
 sx::deliveryRows(e,sx::get(info,"meta"),info,{{"1","Linden"},{"2","Rowan"},{"3","Ash"},{"4","Olive"}});
 yyjson_doc_free(doc);
 sx::publish(std::move(e));return 1;
}
// No controller runs during the benchmark. Exercise both cache limits, then
// warm a real PNG thumbnail for a repeatable sidebar draw comparison.
static int warmPicture(){
 using namespace sx::pictures;
 clear();tiles.clear();
 auto first=remember("data:image/png;base64,invalid",true);
 for(int i=0;i<5000;i++)remember("data:image/png;base64,"+std::string(4096,'A')+std::to_string(i),true);
 if(!first||!index.count(first)||bytes>12*1024*1024||index.size()>=5000)return 0;
 beginList();beginList();
 if(!index.empty()||!sources.empty()||bytes)return 0;
 Codec codec;
 Bytes mark(iconData,iconData+sizeof(iconData)),bad(100,0);
 if(!codec.prepare(bad).empty())return 0;
 auto encoded=codec.prepare(mark);
 int id=remember(encoded);
 sx::Event e{29};
 if(id<=0||!unpack(encoded,e.image)||unpack("https://example.invalid/image",bad))return 0;
 for(int i=0;i<128;i++){
    e.head.num[8]=id+128-i;install(e);
    if(tiles.size()>96)return 0;
 }
 if(tiles.size()!=96)return 0;
 tiles.clear();e.head.num[8]=id;install(e);
 return tiles.at(id).brush?id:0;
}
// Measure a decoded snapshot entering the actual Blood list handler. No controller or network.
FN int vena_sample(int count,int turn){
 if(count==0&&turn==42){
    const char* raw=R"({"type":"group","groupInfo":{"fullGroupPreferences":{"commands":[
       {"type":"command","label":"Group rules","keyword":"rules"},
       {"type":"menu","label":"Help","commands":[
          {"type":"command","label":"Find an answer","keyword":"faq","params":"<question>"},
          {"type":"command","label":"Report a problem","keyword":"report","params":"<message>"}]},
       {"type":"command","label":"Opening hours","keyword":"hours"},
       {"type":"command","label":"أهلا","keyword":"مرحبا"},
       {"type":"command","label":"Unusable","keyword":"two\nlines"},
       {"type":"command","label":"Unusable","keyword":"fake","params":"x\ry"}]}}})";
    auto doc=yyjson_read(raw,strlen(raw),0);
    if(!doc)return 0;
    sx::Event e{4};e.head.text[0]="#1";e.head.text[2]="owner";e.head.num[2]=1;
    sx::shortcuts::append(e,yyjson_doc_get_root(doc));yyjson_doc_free(doc);
    if(e.head.num[1]!=5)return 0;
    sx::publish(std::move(e));return 1;
 }
 if(count==0&&turn==41&&edit==paragraph){
    return SetWindowTextW(edit,(std::wstring(7996,L'x')+L"\r\n\r\n\u0645").c_str());
 }
 if(count==0&&turn==40&&edit==paragraph)return (GetWindowLongPtrW(edit,GWL_STYLE)&ES_READONLY)?1:0;
 if(count==0&&turn==38&&edit==paragraph){
    return SetWindowTextW(edit,std::wstring(9000,L'\u0645').c_str());
 }
 if(count==0&&turn==43&&focusMode>=134&&focusMode<=136){
    SendMessageW(edit,WM_KEYDOWN,VK_TAB,1);
    int command=queued;queued=0;return command;
 }
 if(count==0&&turn==39&&(edit==paragraph||(focusMode>=134&&focusMode<=136))){
    BYTE keys[256]={};
    if(!GetKeyboardState(keys))return 0;
    auto prior=keys[VK_CONTROL];keys[VK_CONTROL]=0x80;
    if(!SetKeyboardState(keys))return 0;
    int command=vena_keypress(VK_RETURN);
    keys[VK_CONTROL]=prior;SetKeyboardState(keys);
    return command;
 }
 if(count==0&&turn==34)return sampleDelivery();
 static HANDLE networkFile=INVALID_HANDLE_VALUE;
 if(count==0&&turn==15)return arg(L"--outgoing")?1:arg(L"--incoming")?2:0;
 if(count==0&&turn==16)return arg(L"--profiles")?1:arg(L"--profiles-restart")?2:0;
 if(count==0&&turn==17)return arg(L"--history")?1:0;
 if(count==0&&turn==28)return arg(L"--admission")?1:0;
 if(count==0&&turn==44)return arg(L"--bulk")?1:0;
 if(count==0&&turn==51)return arg(L"--mentions")?1:0;
 if(count==0&&turn==49)return arg(L"--posts")?1:0;
 if(count==0&&turn==54)return arg(L"--timers")?1:0;
 if(count==0&&turn==55)return arg(L"--expiry")?1:0;
 if(count==0&&turn==50){
    using namespace sx;
    for(string kind:{"smp","xftp"}){
       auto addr=kind+"://"+string(43,'A')+"=:"+string(48,'b')+"@chat.example.org";
       if(!validHostedAddress(kind,"chat.example.org",addr)||validHostedAddress(kind,"other.example.org",addr)||
          validHostedAddress(kind,"chat.example.org",addr+"/")||
          !validHostedAddress(kind,"chat.example.org:5443",addr+":5443"))return 0;
       auto list=kind=="smp"?"smpServers":"xftpServers";
       for(int mode=0;mode<4;mode++){
          string raw=string("[{\"operator\":{\"enabled\":")+(mode==1?"false":"true")+"},\""+list+
             "\":[{\"enabled\":"+(mode==2?"false":"true")+",\"deleted\":"+(mode==3?"true":"false")+
             ",\"server\":"+json(addr)+"}]}]";
          auto doc=yyjson_read(raw.data(),raw.size(),0);
          SavedServers saved;
          bool ok=doc&&readServerDigests(yyjson_doc_get_root(doc),kind,saved);
          yyjson_doc_free(doc);
          auto changed=addr;
          changed[changed.find('@')-1]='a';
          if(!ok||saved.size()!=(mode==3?0:1)||saved.count(reviewDigest(changed)))return 0;
          if(mode!=3&&(!saved.count(reviewDigest(addr))||saved.at(reviewDigest(addr))!=(mode==0)))return 0;
       }
    }
    return 1;
 }
 if(count==0&&turn==52){SendMessageW(edit,EM_SETSEL,6,6);return 1;}
 if(count==0&&turn==47){
    dirty=0;
    SendMessageW(edit,WM_CHAR,L'@',1);
    return dirty;
 }
 if(count==0&&turn==48){
    SendMessageW(edit,WM_KEYDOWN,VK_TAB,1);
    int cmd=queued;queued=0;return cmd;
 }
 if(count==0&&turn==29)return arg(L"--unread")?1:0;
 if(count==0&&turn==30)return arg(L"--channels")?1:0;
 if(count==0&&turn==18){mouseX=W-80;mouseY=220;wheel=240;return 1;}
 if(count==0&&turn==19){mouseX=W-80;mouseY=220;wheel=-240;return 1;}
 if(count==0&&turn==20){
    const std::string foreign=R"({"other":{"flags":[false,1,null],"ratio":1.000000000000004001,"total":987654321098765432123456}})";
    std::string added,changed,removed;
    return sx::mergeNote(foreign,"one",added)&&sx::mergeNote(added,"two",changed)&&
       sx::mergeNote(changed,"",removed)&&removed==foreign&&
       !sx::mergeNote("[]","no",added)&&!sx::mergeNote("{}",std::string(241,'x'),added);
 }
 if(count==0&&turn==13){
    networkFile=CreateFileW((sx::folder+sx::netFile).c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    return networkFile!=INVALID_HANDLE_VALUE;
 }
 if(count==0&&turn==14){
    if(networkFile!=INVALID_HANDLE_VALUE)CloseHandle(networkFile);
    networkFile=INVALID_HANDLE_VALUE;return 1;
 }
 if(count==0&&turn==11){
    if(arg(L"--net-restored"))return 1;
    if(arg(L"--net-damaged"))return 2;
    if(arg(L"--net-defaults"))return 3;
    return 0;
 }
 if(count==0&&turn==12){
    return sx::serverHost("smp://id:secret@relay.example,hidden.onion:5223/path?token",0)=="relay.example"&&
       sx::serverHost("xftp://id:secret@files.example:443",1)=="files.example"&&
       sx::serverHost("https://groups.example/private?k=key",2)=="groups.example"&&
       sx::serverHost("https://account:secret@invalid/path",2).empty()&&
       sx::serverHost("smp://secret",0).empty()&&sx::serverHost("smp://key@x@another",0).empty();
 }
 if(count==0&&turn==7)return sampleTranscript();
 if(count==0&&turn==24){
    sx::Event e{3};
    int n=0;
    for(auto name:{"Workshop","Linden","Print Club","Rowan","Atelier","Studio Nine","Sketchbook","Ash"}){
       bool direct=n==1||n==3||n==7;
       sx::Row r;r.text[0]=std::string(direct?"@":"#")+std::to_string(n+7);
       r.text[1]=name;r.text[2]=direct?"Direct message":"member";
       r.num[1]=n==2?3:n==7?1:0;e.rows.push_back(std::move(r));++n;
    }
    sx::publish(std::move(e));return 1;
 }
 if(count==0&&turn==25){mouseX=36;mouseY=220;wheel=-120;return 1;}
 if(count==0&&(turn==26||turn==27||turn==32||turn==33)){
    static std::vector<uint32_t> partial;
    GdiFlush();
    auto p=static_cast<uint32_t*>(pixels);
    if(turn==26){partial.assign(p,p+bw*bh);return paintWidth==px(323);}
    if(turn==32){partial.assign(p,p+bw*bh);return paintWidth<bw&&paintArea.left>0&&paintArea.top>0;}
    if(partial.size()!=size_t(bw*bh)||paintWidth!=bw)return 0;
    for(size_t i=0;i<partial.size();i++)if((partial[i]^p[i])&0xffffff)return 0;
    partial.clear();return 1;
 }
 static double started;
 static std::vector<double> samples;
 static const bool scroll=arg(L"--scroll-bench");
 if(scroll){
    if(count==0)return 2;
    if(count>0&&turn<0){
       sx::Event e{4};e.head.text[0]="#1";e.head.text[2]="member";e.rows.reserve(count);
       int shift=-turn-1;
       for(int j=shift;j<count+shift;j++){
          sx::Row r;r.text[0]=std::to_string(j+1);r.text[1]=(j%2?"Rowan":"Linden");r.text[2]="12:34";
          r.text[3]="Studio entry "+std::to_string(j+1)+"   The workshop starts at noon. Please bring your notes and a sketchbook.";
          if(j%7==0)r.text[4]="Does anyone have the schedule?";
          if(j%5==0)r.num[3]=2;
          if(shift&&j==count-2)r.text[3]=std::string(350,'R')+" edited";
          e.rows.push_back(std::move(r));
       }
       sx::publish(std::move(e));return 1;
    }
    if(count>0){mouseX=470;mouseY=320;wheel=turn%20<10?-38:38;started=now();return 1;}
    auto elapsed=now()-started;
    if(turn>0)samples.push_back(elapsed);
    if(turn==100){
       std::sort(samples.begin(),samples.end());
       FILE* f=_wfopen(L"scroll.csv",L"a");if(!f)return 0;
       if(count==-70)fprintf(f,"messages,median_ms,p95_ms,worst_ms\n");
       fprintf(f,"%d,%.4f,%.4f,%.4f\n",-count,samples[49],samples[94],samples.back());
       fclose(f);samples.clear();
    }
    return 1;
 }
 if(!arg(L"--list-bench"))return 0;
 if(count==0&&turn==35)return warmPicture();
 if(count==0&&turn==37){
    sx::pictures::tiles.clear();sx::pictures::clear();
    return sx::pictureQueue.empty();
 }
 if(count==0&&(turn==21||turn==22)){mouseX=175;mouseY=385;wheel=turn==21?120:-120;return 1;}
 if(count==0&&turn==8){started=now();return 1;}
 if(count==0&&(turn==9||turn==23||turn==31||turn==36||turn==45||turn==46||turn==53)){
    samples.push_back(now()-started);
    if(samples.size()==61){
       samples.erase(samples.begin());
       std::sort(samples.begin(),samples.end());
       FILE* f=_wfopen(L"list.csv",L"a");
       if(!f)return 0;
       const char* name=turn==23?"sidebar":turn==31?"refine":turn==36?"pictures":
                        turn==45?"members":turn==46?"select":turn==53?"mentions":"search";
       fprintf(f,"%s_5000,%.4f,%.4f,%.4f\n",name,samples[29],samples[56],samples.back());
       fclose(f);samples.clear();
    }
    return 1;
 }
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
static int incomingSample(){
 auto root=sx::folder.substr(0,sx::folder.find_last_of(L'\\'));
 auto dest=sx::utf(root+L"\\Received.bin");
 auto end=GetTickCount64()+45000;
 std::string id,ref;
 while(GetTickCount64()<end){
    auto raw=sx::receive(peer,300000);
    if(!raw)return 0;
    auto doc=yyjson_read(raw,strlen(raw),0);
    sx::releaseResult(raw);
    if(!doc)continue;
    auto event=sx::get(yyjson_doc_get_root(doc),"event");
    if(!event)event=sx::get(yyjson_doc_get_root(doc),"result");
    auto tag=sx::type(event);
    if(tag=="newChatItems"&&id.empty()){
       size_t i,n;sx::J v;
       yyjson_arr_foreach(sx::get(event,"chatItems"),i,n,v){
          auto item=sx::get(v,"chatItem"),file=sx::get(item,"file");
          if(sx::field(file,"fileName")!="Studio sample.bin"||
             sx::field(sx::get(sx::get(item,"content"),"msgContent"),"text")!="Test caption")continue;
          id=sx::number(file,"fileId");
          ref=sx::describe(sx::get(v,"chatInfo")).text[0];
       }
       if(!id.empty()&&peerRequest("/freceive "+id+" approved_relays=on encrypt=off "+dest)!="rcvFileAccepted"){
          yyjson_doc_free(doc);return 2;
       }
    }
    yyjson_doc_free(doc);
    if(tag=="rcvFileComplete"&&sx::target(ref)){
       auto sent=peerRequest("/_send "+ref+" json [{\"fileSource\":{\"filePath\":"+sx::json(dest)+
          "},\"msgContent\":{\"type\":\"file\",\"text\":\"Sample reply\"},\"mentions\":{}}]");
       if(sent!="newChatItems")return 3;
       return 1;
    }
    if(tag=="rcvFileError")return 4;
 }
 return id.empty()?5:6;
}
static int checkMemberContact(int step){
 using namespace sx;
 auto value=[](string cmd,auto readValue){
    auto raw=command(peer,cmd.c_str());
    if(!raw)return string{};
    auto doc=yyjson_read(raw,strlen(raw),0);releaseResult(raw);
    if(!doc)return string{};
    auto result=readValue(get(yyjson_doc_get_root(doc),"result"));
    yyjson_doc_free(doc);return result;
 };
 if(step==40||step==41||step==42){
    for(int j=0;j<160;j++){
       auto state=value("/_get chat #1 count=30",[&](J r){
          string timer;
          bool standard=false;
          J row;size_t i,n;
          yyjson_arr_foreach(get(get(r,"chat"),"chatItems"),i,n,row){
             auto text=field(get(get(row,"content"),"msgContent"),"text");
             auto ttl=number(get(get(row,"meta"),"itemTimed"),"ttl");
             if(text=="Timer test"){
                if(ttl!=(step==40?"300":"60")||!get(row,"quotedItem"))return string("wrong");
                timer=number(get(row,"meta"),"itemId");
             }
             if(text=="Normal post"){
                if(ttl!="600")return string("wrong");
                standard=true;
             }
          }
          if(step==42)return string(timer.empty()&&standard?"ok":"");
          return standard?timer:string{};
       });
       if(step==42&&state=="ok")return 1;
       if(!state.empty()){
          if(!digits(state))return 2;
          if(step==41)return peerRequest("/_read chat items #1 "+state)=="itemsReadForChat";
          return 1;
       }
       Sleep(125);
    }
    return 0;
 }
 if(step==35){
    for(int i=1;i<=5;i++){
       string msg="{\"msgContent\":{\"type\":\"text\",\"text\":\"Workshop "+to_string(i)+"\"},\"mentions\":{}}";
       if(peerRequest("/_send #1 json ["+msg+"]")!="newChatItems")return 0;
    }
    return 1;
 }
 if(step==36){
    auto id=value("/_get chat #1 count=40",[](J r){
       J row;size_t i,n;
       yyjson_arr_foreach(get(get(r,"chat"),"chatItems"),i,n,row){
          if(field(get(get(row,"content"),"msgContent"),"text")=="Workshop 4")
             return number(get(row,"meta"),"itemId");
       }
       return string{};
    });
    return digits(id)&&peerRequest("/_update item #1 "+id+
       " json {\"msgContent\":{\"type\":\"text\",\"text\":\"Workshop revised\"},\"mentions\":{}}")=="chatItemUpdated";
 }
 if(step>=37&&step<=39){
    for(int j=0;j<160;j++){
       auto state=value("/_get chat #1 count=40",[&](J r){
          J row;size_t i,n;int keep=0,moderated=0,own=0,removed=0;
          yyjson_arr_foreach(get(get(r,"chat"),"chatItems"),i,n,row){
             auto text=field(get(get(row,"content"),"msgContent"),"text");
             if(get(get(row,"meta"),"itemDeleted")){removed++;continue;}
             if(text=="Check this post"||text=="Workshop 1"||text=="Workshop 2"||text=="Workshop 3")keep++;
             if(text=="Workshop revised"||text=="Workshop 5")moderated++;
             if(text=="Owner one"||text=="Owner two")own++;
          }
          return string(keep==4&&moderated==0&&own==(step==38?2:0)&&removed>=(step==39?4:2)?"ok":"");
       });
       if(!state.empty())return 1;
       Sleep(125);
    }
    return 0;
 }
 if((step>=30&&step<=32)||step==34){
    string text=step==30?"Hi @Cedar there":step==31?"Welcome @Cedar!":step==34?"File for @Cedar":"Plain @Cedar text";
    for(int j=0;j<160;j++){
       auto state=value("/_get chat #1 count=30",[&](J r){
          auto chat=get(r,"chat"),me=get(get(get(chat,"chatInfo"),"groupInfo"),"membership");
          J row;size_t i,n;
          yyjson_arr_foreach(get(chat,"chatItems"),i,n,row){
             if(field(get(get(row,"content"),"msgContent"),"text")!=text)continue;
             if(step==34&&type(get(get(row,"content"),"msgContent"))!="file")return string("wrong");
             auto tags=get(row,"mentions"),recipient=get(tags,"Cedar");
             bool ping=flag(get(row,"meta"),"userMention");
             if(step==32)return string(!ping&&!yyjson_obj_size(tags)?"ok":"wrong");
             return string(ping&&yyjson_obj_size(tags)==1&&field(me,"memberId")==field(recipient,"memberId")&&
                number(me,"groupMemberId")==number(get(recipient,"memberRef"),"groupMemberId")?"ok":"wrong");
          }
          return string{};
       });
       if(!state.empty())return state=="ok"?1:2;
       Sleep(125);
    }
    return 0;
 }
 if(step==33){
    auto id=value("/_members #1",[](J r){
       J p;size_t i,n;
       yyjson_arr_foreach(get(get(r,"group"),"members"),i,n,p){
          if(field(p,"localDisplayName")=="Rowan")return number(p,"groupMemberId");
       }
       return string{};
    });
    if(!digits(id))return 0;
    return peerRequest("/_send #1 json [{\"msgContent\":{\"type\":\"text\",\"text\":\"Thanks @Rowan!\"},\"mentions\":{\"Rowan\":"+id+"}}]")=="newChatItems";
 }
 if(step==27){
    for(int j=0;j<100;++j){
       auto label=value("/_members #1",[](J r){
          auto info=get(get(r,"group"),"groupInfo");
          auto items=get(get(info,"fullGroupPreferences"),"commands");
          auto folder=yyjson_arr_get(items,0);
          auto first=yyjson_arr_get(get(folder,"commands"),0);
          if(field(first,"keyword")!="faq"||field(first,"params")!="<question>")return string{};
          return field(folder,"label");
       });
       if(label=="Help desk")return 1;
       Sleep(200);
    }
    return 0;
 }
 if(step==26){
    auto contact=value("/_contacts 1",[](J r){
       size_t i,n;J c;
       yyjson_arr_foreach(get(r,"contacts"),i,n,c){
          auto p=get(c,"profile");
          if(field(p,"displayName")=="Elm"&&field(p,"description")=="First line\n\nمرحبا")return field(p,"image");
       }
       return string{};
    });
    auto group=value("/_members #1",[](J r){
       auto info=get(get(r,"group"),"groupInfo");
       auto p=get(info,"groupProfile");
       auto commands=get(get(info,"fullGroupPreferences"),"commands");
       auto menu=yyjson_arr_get(commands,0);
       auto command=yyjson_arr_get(get(menu,"commands"),0);
       if(yyjson_arr_size(commands)!=2||field(menu,"label")!="Guides"||
          field(command,"keyword")!="faq"||field(command,"params")!="<question>"||
          field(yyjson_arr_get(commands,1),"keyword")!="rules")return string{};
       return field(p,"displayName")=="Workshop"?field(p,"image"):string{};
    });
    pictures::Bytes pixels;
    if(contact.empty()||contact!=group||!pictures::unpack(group,pixels))return 0;
    pictures::Codec codec; pictures::Bytes expected(iconData,iconData+sizeof(iconData));
    return codec.prepare(expected)==contact;
 }
 if(step==19&&arg(L"--unread")){
    for(int i=0;i<300;i++){
       auto ref=value("/_get chats 1 {\"type\":\"filters\",\"favorite\":false,\"unread\":false}",[](J r){
          size_t j,n;J row;
          yyjson_arr_foreach(get(r,"chats"),j,n,row){
             J c=get(get(row,"chatInfo"),"contact");
             if(field(c,"localDisplayName")=="Rowan"&&type(get(get(c,"activeConn"),"connStatus"))=="ready")
                 return "@"+number(c,"contactId");
          }
          return string{};
       });
       if(!ref.empty()&&digits(ref.substr(1))){
          string batch;
          for(int j=1;j<=76;j++){
             if(j>1)batch+=",";
             batch+="{\"msgContent\":{\"type\":\"text\",\"text\":\"Studio note "+to_string(j)+"\"},\"mentions\":{}}";
          }
          return peerRequest("/_send "+ref+" json ["+batch+"]")=="newChatItems";
       }
       Sleep(100);
    }
    return 0;
 }
 if(step==18||step==29){
    for(int i=0;i<300;i++){
       auto status=value("/_members #1",[](J r){
          auto me=get(get(get(r,"group"),"groupInfo"),"membership");
          return active(field(me,"memberStatus"))?field(me,"memberRole"):"";
       });
       if(status=="observer")return 1;
       if(step==18&&!status.empty())return 0;
       Sleep(100);
    }
    return 0;
 }
 if(step==12){
    if(peerRequest("/_group 1 {\"displayName\":\"Print Room\",\"fullName\":\"\",\"groupPreferences\":{\"directMessages\":{\"enable\":\"on\"}}}")!="groupCreated")return 0;
    auto url=value("/_create link #1 member",[](J r){
       auto links=get(get(r,"groupLink"),"connLinkContact");
       auto shortLink=field(links,"connShortLink");
       return shortLink.empty()?field(links,"connFullLink"):shortLink;
    });
    if(url.empty())return 0;
    vena_put(url.data(),url.size());eraseSecret(url);
    return 1;
 }
 if(step==14){
    auto id=value("/_members #1",[](J r){
       auto list=get(get(r,"group"),"members");
       return yyjson_arr_size(list)==1?number(yyjson_arr_get_first(list),"groupMemberId"):"";
    });
    if(!digits(id))return 0;
    auto target=value("/_create member contact #1 "+id,[](J r){return number(get(r,"contact"),"contactId");});
    return digits(target)&&peerRequest("/_invite member contact @"+target+" json {\"type\":\"text\",\"text\":\"Private hello\"}")=="newMemberContactSentInv";
 }
 if(step==17)return peerRequest("/_group_profile #1 {\"displayName\":\"Print Room\",\"fullName\":\"\",\"groupPreferences\":{\"directMessages\":{\"enable\":\"off\"}}}")=="groupUpdated";
 auto end=GetTickCount64()+25000;
 while(GetTickCount64()<end){
    auto found=value("/_get chats 1 {\"type\":\"filters\",\"favorite\":false,\"unread\":false}",[&](J r){
       size_t i,n;J chat;
       yyjson_arr_foreach(get(r,"chats"),i,n,chat){
          auto info=get(chat,"chatInfo"),g=get(info,"groupInfo"),c=get(info,"contact");
          if(step==13&&field(g,"localDisplayName")=="Studio"&&field(get(g,"membership"),"memberStatus")=="invited"
             &&field(get(g,"membership"),"memberRole")=="observer")
              return string("invited");
          if(field(c,"localDisplayName")!="Rowan")continue;
          if(step==15&&get(c,"groupDirectInv"))return number(c,"contactId");
          if(step==16&&type(get(get(c,"activeConn"),"connStatus"))=="ready")return number(c,"contactId");
       }
       return string{};
    });
    if(step==13&&found=="invited")return 1;
    if(step==15&&digits(found)){
       if(peerRequest("/_accept member contact @"+found)!="memberContactAccepted")return 0;
       auto body=value("/_get chat @"+found+" count=5",[](J r){
          size_t i,n;J post;
          yyjson_arr_foreach(get(get(r,"chat"),"chatItems"),i,n,post){
             auto msg=get(get(post,"content"),"msgContent");
             if(field(msg,"text")=="Private hello")return string("seen");
          }
          return string{};
       });
       return body=="seen";
    }
    if(step==16&&digits(found))return 1;
    Sleep(100);
 }
 return 0;
}
FN int vena_peer(int step){
 static std::string lastInvitation;
 if(!arg(L"--network"))return 0;
#ifdef VENA_CHANNEL_LAB
 if(step==21||step==22)return sx::channel_test::subscribe(step);
 if(step==24&&peer)return sx::channel_test::call(peer,
    "/_send #1 json [{\"msgContent\":{\"type\":\"text\",\"text\":\"Gallery news\"},\"mentions\":{}}]")=="newChatItems";
#endif
 if(step==0)return 1;
 if(step>=40&&step<=42&&arg(L"--timers")&&peer)return checkMemberContact(step);
 if(step>=35&&step<=39&&arg(L"--posts")&&peer)return checkMemberContact(step);
 if(step>=30&&step<=34&&arg(L"--mentions")&&peer&&firstPeer)return checkMemberContact(step);
 if(step==28&&arg(L"--bulk")&&peer&&!firstPeer){
    firstPeer=peer;peer=nullptr;step=1;
 }
 if(step==29&&arg(L"--bulk")&&peer&&firstPeer){
    bool ok=checkMemberContact(step);
    std::swap(peer,firstPeer);
    ok=ok&&checkMemberContact(step);
    std::swap(peer,firstPeer);
    return ok;
 }
 if(step==1||step==7||step==12){
   if(peer||(step==1&&sx::link.empty()))return 0;
   if(sx::diskFile(sx::folder+L"\\export.bin")||sx::diskFile(sx::managedFiles+L"\\sample.bin"))return 0;
   // Use a short-lived random database key. Both fixtures live next to the lab executable.
   BYTE key[32];char secret[65]={};
   if(BCryptGenRandom(nullptr,key,sizeof key,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return 0;
   for(size_t i=0;i<sizeof key;i++)sprintf_s(secret+2*i,3,"%02x",key[i]);
   SecureZeroMemory(key,sizeof key);
   char* raw=sx::openStore(sx::utf(sx::folder+(firstPeer?L"\\peer2":L"\\peer")).c_str(),secret,"yesUp",&peer);
   SecureZeroMemory(secret,sizeof secret);
   if(!raw)return 0;
   sx::releaseResult(raw);
   std::string photo;
   if(step==7){
      sx::pictures::Codec codec;sx::pictures::Bytes rgba,data(iconData,iconData+sizeof(iconData));
      if(!codec.square(data,rgba,true))return 0;
      auto jpeg=codec.encode(rgba,96,false);
      if(jpeg.empty()||!sx::pictures::unpack(jpeg,rgba))return 0;
      photo=",\"image\":"+sx::json(jpeg);
      photo+=R"(,"preferences":{"commands":[{"type":"command","label":"Studio schedule","keyword":"schedule"}]})";
   }
   auto name=sx::json(firstPeer?"Cedar":"Linden");
   if(!peer||peerRequest("/_create user {\"profile\":{\"displayName\":"+name+",\"fullName\":\"\""+photo+"},\"pastTimestamp\":false,\"userChatRelay\":false,\"clientService\":false}")!="activeUser")return 0;
   if(peerRequest("/_start main=on")!="chatStarted")return 0;
   if(step==1)return !peerRequest("/connect "+sx::link).empty();
 }
 if(((step>=12&&step<=19)||step==26||step==27)&&peer)return checkMemberContact(step);
 if(step==9&&peer&&!lastInvitation.empty()){
    vena_put(lastInvitation.data(),lastInvitation.size());
    sx::eraseSecret(lastInvitation);return 1;
 }
 if((step==7||step==10)&&peer){
      auto invite=sx::command(peer,"/_connect 1");
      if(!invite)return 0;
      auto doc=yyjson_read(invite,strlen(invite),0);sx::releaseResult(invite);
      if(!doc)return 0;
      auto result=sx::get(yyjson_doc_get_root(doc),"result");
      auto links=sx::get(result,"connLinkInvitation");
      auto url=sx::field(links,"connShortLink");
      if(url.empty())url=sx::field(links,"connFullLink");
      yyjson_doc_free(doc);
      if(url.empty())return 0;
      vena_put(url.data(),url.size());
      if(step==7)lastInvitation=url;
      sx::eraseSecret(url);
      return 1;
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
 if(step==3&&(peer||firstPeer)){
    sx::eraseSecret(lastInvitation);
    bool ok=true;
    while(peer||firstPeer){
       if(!peer)std::swap(peer,firstPeer);
       peerRequest("/_stop");
       char* raw=sx::closeStore(peer);peer=nullptr;
       ok=ok&&raw&&!*raw;if(raw)sx::releaseResult(raw);
    }
    return ok;
 }
 if(step==4&&peer){
    // The host can see a connected member before the joiner can post.
    // Wait for the joiner's own membership, then issue the message only once.
    auto end=GetTickCount64()+30000;
    while(GetTickCount64()<end){
       auto raw=sx::command(peer,"/_members #1");
       if(!raw)return 0;
       auto doc=yyjson_read(raw,strlen(raw),0);sx::releaseResult(raw);
       if(!doc)return 0;
       auto result=sx::get(yyjson_doc_get_root(doc),"result");
       auto group=sx::get(sx::get(result,"group"),"groupInfo");
       auto ready=sx::active(sx::field(sx::get(group,"membership"),"memberStatus"));
       yyjson_doc_free(doc);
       if(ready)return peerRequest("/_send #1 json [{\"msgContent\":{\"type\":\"text\",\"text\":\"Check this post\"},\"mentions\":{}}]")=="newChatItems";
       Sleep(120);
    }
    return 2;
 }
 if(step==5&&peer)return incomingSample();
 if((step==6||step==8||step==11||step==23||step==25)&&peer){
    auto end=GetTickCount64()+40000;
    while(GetTickCount64()<end){
       auto raw=sx::receive(peer,300000);
       if(!raw)return 0;
       auto doc=yyjson_read(raw,strlen(raw),0);sx::releaseResult(raw);
       if(!doc)continue;
       auto ev=sx::get(yyjson_doc_get_root(doc),"event");
       if(!ev)ev=sx::get(yyjson_doc_get_root(doc),"result");
       bool found=false;
       if(step==11&&sx::type(ev)=="contactConnected"){
          auto name=sx::field(sx::get(sx::get(ev,"contact"),"profile"),"displayName");
          found=!name.empty()&&name!="Elm"&&name!="Rowan";
       }
       if(sx::type(ev)=="newChatItems"){
          size_t i,n;sx::J entry;
          yyjson_arr_foreach(sx::get(ev,"chatItems"),i,n,entry){
             auto item=sx::get(entry,"chatItem"),msg=sx::get(sx::get(item,"content"),"msgContent");
             sx::Row row;
             if(step==25&&sx::type(sx::get(item,"chatDir"))=="groupRcv"&&
                sx::field(msg,"text")=="Delivery check"&&
                sx::number(sx::get(sx::get(entry,"chatInfo"),"groupInfo"),"groupId")=="1")found=true;
             if(sx::type(sx::get(item,"chatDir"))!="directRcv")continue;
             if(step==8&&sx::field(msg,"text")=="Hello Linden")found=true;
             if(step==6&&sx::describeCard(row,msg)&&row.num[5]==1&&row.text[7]=="Elm"&&!row.text[3].empty())found=true;
#ifdef VENA_CHANNEL_LAB
             if(step==23&&sx::describeCard(row,msg)&&row.num[5]==2&&row.text[7]=="Studio"){
                auto id=sx::number(sx::get(sx::get(entry,"chatInfo"),"contact"),"contactId");
                yyjson_doc_free(doc);
                return sx::channel_test::returnCard(peer,id);
             }
#endif
          }
       }
       yyjson_doc_free(doc);
       if(found)return 1;
    }
 }
 return 0;
}
