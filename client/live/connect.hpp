// SPDX-License-Identifier: AGPL-3.0-only
// One outstanding link review per standalone controller. The UI receives only
// display fields and a ticket. Never turn pasted text into general commands.
struct ConnectionReview {
 string ticket,link,source,item,signature,kind,action,full,shortLink,name,details,contact,data,route,known,verification;
 bool business=false,relay=false,channel=false;
 void clear(){
    eraseSecret(link);eraseSecret(signature);eraseSecret(full);eraseSecret(shortLink);eraseSecret(data);
    *this={};
 }
 bool same(const ConnectionReview& other)const{
    return kind==other.kind&&action==other.action&&full==other.full&&shortLink==other.shortLink&&
       name==other.name&&details==other.details&&contact==other.contact&&data==other.data&&
       route==other.route&&verification==other.verification&&signature==other.signature;
 }
 bool canWrite()const{return !data.empty()&&!relay&&action=="ok";}
 bool inspect(const string& value,const string& ref,const string& id){
    if(!validLink(value))return false;
    source=ref;item=id;link=value;
    if(!item.empty()){
       if(!target(source)||selected!=source||!digits(item))return false;
       Answer info("/_get item info "+source+" "+item);
       auto wrap=get(info.result,"chatItem"),entry=get(wrap,"chatItem"),meta=get(entry,"meta");
       if(info.tag!="chatItemInfo"||number(get(info.result,"user"),"userId")!=user||
          describe(get(wrap,"chatInfo")).text[0]!=source||number(meta,"itemId")!=item||get(meta,"itemDeleted"))return false;
       auto msg=get(get(entry,"content"),"msgContent");
       Row card;
       if(!describeCard(card,msg)||card.text[3]!=value)return false;
       signature=encoded(get(msg,"ownerSig"));
    }
    string cmd="/_connect plan "+user+" "+link;
    if(!signature.empty())cmd+=" sig="+signature;
    Answer plan(cmd);eraseSecret(cmd);
    if(plan.tag!="connectionPlan"||number(get(plan.result,"user"),"userId")!=user)return false;
    auto conn=get(plan.result,"connLink"),body=get(plan.result,"connectionPlan");
    full=field(conn,"connFullLink");shortLink=field(conn,"connShortLink");
    kind=type(body);
    bool group=kind=="groupLink";
    if(!group&&kind!="invitationLink"&&kind!="contactAddress")return false;
    auto state=get(body,(kind+"Plan").c_str());
    action=type(state);verification=type(get(state,"ownerVerification"));
    if(verification=="failed"){action="failed";return true;}
    auto profileData=get(state,group?"groupSLinkData_":"contactSLinkData_");
    auto info=get(state,"groupSLinkInfo_");
    if(!profileData)profileData=get(state,group?"groupSLinkData":"contactSLinkData");
    if(!info)info=get(state,"groupSLinkInfo");
    data=encoded(profileData);route=encoded(info);
    business=flag(profileData,"business");
    relay=group&&info&&!flag(info,"direct");
    auto groupInfo=get(state,"groupInfo"),ct=get(state,"contact");
    if(!ct)ct=get(state,"contact_");
    if(!groupInfo)groupInfo=get(state,"groupInfo_");
    auto profile=get(profileData,group?"groupProfile":"profile");
    if(!profile)profile=group?get(groupInfo,"groupProfile"):get(ct,"profile");
    channel=group&&field(get(profile,"publicGroup"),"groupType")=="channel";
    name=field(profile,"displayName");
    details=field(profile,"fullName");
    if(details.empty())details=field(profile,"shortDescr");
    contact=number(ct,"contactId");
    if(action=="known"||action=="connectingProhibit"||action=="connecting"){
       string found=group?"#"+number(groupInfo,"groupId"):"@"+contact;
       if(target(found))known=found;
    }
    if(action=="ok"||action=="contactViaAddress"){
       if(full.empty()||full.find_first_of(" \t\r\n")!=string::npos||
          shortLink.find_first_of(" \t\r\n")!=string::npos||(relay&&data.empty())||
          (action=="contactViaAddress"&&!digits(contact)))return false;
    }
    return !action.empty();
 }
 void display(){
    ticket=to_string(++serial);
    Event e{18};auto& row=e.head;
    row.text[0]=ticket;row.text[1]=kind;row.text[2]=action;
    row.text[3]=name;row.text[4]=details;row.text[5]=known;
    row.num[0]=business;row.num[1]=relay;row.num[2]=canWrite();row.num[3]=verification=="verified";
    row.num[4]=channel;
    publish(std::move(e));
 }
 string connect(bool incognito,const string& note){
    string mode=incognito?" incognito=on":"";
    string links=full+(shortLink.empty()?"":" "+shortLink);
    string cmd;
    if(action=="contactViaAddress"){
       cmd="/_connect contact "+user+mode+" "+contact;
    }else if(action!="ok")return {};
    else if(!data.empty()&&(kind=="groupLink"||business||!note.empty())){
       bool group=kind=="groupLink";
       string prepare=string(group?"/_prepare group ":"/_prepare contact ")+user+" "+links+
          (relay?" direct=off ":" ")+data;
       Answer prepared(prepare);eraseSecret(prepare);
       if(prepared.tag!="newPreparedChat"||number(get(prepared.result,"user"),"userId")!=user)return {};
       auto info=get(get(prepared.result,"chat"),"chatInfo");
       if(group||business){
          auto gid=number(get(info,"groupInfo"),"groupId");
          if(type(info)!="group"||!digits(gid))return {};
          cmd="/_connect group #"+gid+mode;
       }else{
          auto cid=number(get(info,"contact"),"contactId");
          if(type(info)!="direct"||!digits(cid))return {};
          cmd="/_connect contact @"+cid+mode;
       }
       if(!note.empty())cmd+=" json {\"type\":\"text\",\"text\":"+json(note)+"}";
    }else if(shortLink.empty()&&link==full){
       cmd=string("/connect ")+(incognito?"incognito ":"")+link;
    }else cmd="/_connect "+user+mode+" "+links;
    Answer started(cmd);eraseSecret(cmd);eraseSecret(links);
    if(number(get(started.result,"user"),"userId")!=user)return {};
    return started.tag;
 }
};
static ConnectionReview connection;
static bool connectionAction(const Job& job){
 auto reject=[&](string why){connection.clear();notice(6,std::move(why),job.op);return false;};
 if(job.op==90){connection.clear();return false;}
 if(job.op==4){
    connection.clear();
    if(job.body.find("/file#")!=string::npos)return reject("Use migration on a fresh Vena profile.");
    if(!validLink(job.body))return reject("Paste a SimpleX invitation, address or group link.");
    if(!connection.inspect(job.body,job.ref,job.item))return reject("Can’t check this link. Check the link and your connection.");
    connection.display();return false;
 }
 if(job.ref.empty()||connection.ticket!=job.ref||(job.item!="on"&&job.item!="off")||
    (!job.body.empty()&&!connection.canWrite())||job.body.size()>1200||
    (connection.action!="ok"&&connection.action!="contactViaAddress"))return reject("Check this link again.");
 ConnectionReview verified;
 bool current=verified.inspect(connection.link,connection.source,connection.item)&&connection.same(verified);
 connection.clear();
 if(!current){verified.clear();return reject("Link changed or expired. Check it again.");}
 auto result=verified.connect(job.item=="on",job.body);verified.clear();
 if(result=="contactAlreadyExists")notice(5,"Already connected.",89);
 else if(result=="sentInvitation"||result=="sentConfirmation"||result=="sentInvitationToContact"||
         result=="startedConnectionToContact"||result=="startedConnectionToGroup")
    notice(5,"Connection started.",89);
 else notice(6,"Connection unconfirmed. Check your chats before retrying.",89);
 return true;
}
