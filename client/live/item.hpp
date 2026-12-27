// SPDX-License-Identifier: AGPL-3.0-only
// Read a single item for the details sheet. The worker checks the chat and
// version again before removing anything, even when a row has moved on screen.
struct ItemCheck {
 string ref,id,shared,author,version,ticket;
 bool moderate=false,full=false;
 bool same(const ItemCheck& other)const{
    return ref==other.ref&&id==other.id&&shared==other.shared&&author==other.author&&
           version==other.version&&moderate==other.moderate&&full==other.full;
 }
};
static ItemCheck inspected;
static ItemCheck itemCheck(const string& ref,J info,J item,bool writable){
 auto meta=get(item,"meta"),dir=get(item,"chatDir"),author=get(dir,"groupMember");
 ItemCheck check{ref,number(meta,"itemId"),field(meta,"itemSharedMsgId"),field(author,"memberId"),field(meta,"updatedAt")};
 // An edit can leave meta.updatedAt identical on 7.1.7.0. Compare the
 // actual content, attachments and identity as well as the record version.
 auto content=encoded(get(item,"content"));
 auto file=get(item,"file");
 if(content.empty())check.version.clear();
 if(!check.version.empty())check.version=reviewDigest(check.version+"\n"+type(dir)+"\n"+
    encoded(get(author,"localDisplayName"))+"\n"+number(file,"fileId")+"\n"+
    encoded(get(file,"fileName"))+"\n"+encoded(get(item,"mentions"))+"\n"+content);
 if(type(dir)=="groupRcv"&&!check.author.empty()&&writable){
    auto group=get(info,"groupInfo"),me=get(group,"membership");
    int rank=level(field(me,"memberRole")),their=level(field(author,"memberRole"));
    auto pref=get(get(group,"fullGroupPreferences"),"fullDelete");
    check.full=field(pref,"enable")=="on"&&rank>=level(field(pref,"role"));
    check.moderate=rank>=4&&their>0&&rank>their&&!flag(me,"blockedByAdmin")&&active(field(author,"memberStatus"));
 }
 return check;
}
static string routeLabel(J obj){
 if(!yyjson_is_bool(get(obj,"sentViaProxy")))return "";
 return flag(obj,"sentViaProxy")?" · Via proxy":" · No proxy";
}
// Delivery rows are read-only. Keep identifiers, links, the forwarded body
// and raw errors out of the interface, even if the original is still local.
static void deliveryRows(Event& out,J meta,J detail,const std::map<string,string>& names){
 auto add=[&](string name,string note){
    Row r;r.num[2]=1;r.text[0]=std::move(name);r.text[1]=std::move(note);
    out.rows.push_back(std::move(r));
 };
 auto status=get(meta,"itemStatus");
 string label=sentLabel(status);
 if(type(status)=="rcvNew")label="Unread here";
 if(type(status)=="rcvRead")label="Read here";
 out.head.text[5]=(label.empty()?"Status unavailable":label)+routeLabel(meta);
 auto timer=timerLabel(meta);
 if(!timer.empty())add("Message timer",timer);
 auto origin=get(meta,"itemForwarded");
 auto kind=type(origin);
 if(!kind.empty()){
    out.head.num[4]=1;
    string name=(kind=="contact"||kind=="group"||kind=="groupLink")?field(origin,"chatName"):"";
    add("Forwarded from",name.empty()?"Unknown source":name);
    auto local=get(detail,"forwardedFromChatItem"),previous=get(get(local,"chatItem"),"meta");
    auto id=number(origin,"chatItemId");
    auto info=get(local,"chatInfo");
    auto chatId=number(origin,kind=="contact"?"contactId":"groupId");
    bool same=(kind=="contact"&&type(info)=="direct"&&number(get(info,"contact"),"contactId")==chatId)||
              (kind=="group"&&type(info)=="group"&&number(get(info,"groupInfo"),"groupId")==chatId);
    if(same&&digits(chatId)&&digits(id)&&!get(previous,"itemDeleted")&&number(previous,"itemId")==id){
       auto time=shortTime(field(previous,"itemTs"));
       if(!time.empty())add("Original message",time);
    }
 }
 size_t i,n;J v;
 yyjson_arr_foreach(get(detail,"fileXftpServers"),i,n,v){
    string host=fileHost(v);
    if(!host.empty())add("File server",host);
 }
 yyjson_arr_foreach(get(detail,"memberDeliveryStatuses"),i,n,v){
    auto name=names.find(number(v,"groupMemberId"));
    auto state=sentLabel(get(v,"memberDeliveryStatus"));
    add(name==names.end()||name->second.empty()?"Unknown member":name->second,
        (state.empty()?"Status unavailable":state)+routeLabel(v));
 }
}
static bool inspectItem(const Job& job){
 const string& ref=job.ref;
 auto fail=[&](string why){notice(6,std::move(why),job.op,ref);return false;};
 if(!target(ref)||ref!=selected||!digits(job.item))return fail("Reopen this chat.");
 Answer answer("/_get item info "+ref+" "+job.item);
 auto wrap=get(answer.result,"chatItem"),info=get(wrap,"chatInfo"),item=get(wrap,"chatItem");
 auto meta=get(item,"meta"),dir=get(item,"chatDir"),author=get(dir,"groupMember");
 auto room=describe(info);
 if(answer.tag!="chatItemInfo"||room.text[0]!=ref||number(meta,"itemId")!=job.item||
    number(get(answer.result,"user"),"userId")!=user||get(meta,"itemDeleted")||
    !get(get(item,"content"),"msgContent"))return fail("This message is no longer available.");
 if(job.op==15){
    Row current;
    if(room.num[0]!=0||!messageRow(current,item,"")||!current.num[2]||
       to_string(current.text[3].size())+":"+current.text[3]+current.text[7]!=job.body)
       return fail("Message changed. Open it again.");
    Answer removed("/_delete item "+ref+" "+job.item+" broadcast");
    if(removed.tag!="chatItemsDeleted")return fail("Delete failed. Check this message.");
    notice(5,"Deletion requested.",job.op,ref);
    return true;
 }
 auto check=itemCheck(ref,info,item,room.num[0]==0);
 if(job.op==52){
    Event out{13};Row& h=out.head;
    check.ticket=to_string(++serial);
    h.num[0]=52;h.num[1]=check.moderate;h.num[2]=check.full;h.num[3]=room.num[0]==0;
    h.text[0]=ref;h.text[1]=job.item;h.text[2]=check.ticket;
    h.text[3]=type(dir)=="groupRcv"?field(author,"localDisplayName"):type(dir)=="directRcv"?room.text[1]:"You";
    h.text[4]=shortTime(field(meta,"itemTs"));
    size_t i,n;J v;
    for(const auto& sym:symbols){
       Row r;r.text[0]=sym;
       yyjson_arr_foreach(get(item,"reactions"),i,n,v){
          auto emoji=field(get(v,"reaction"),"emoji");
          if(emoji==sym||(sym=="❤"&&emoji=="❤️")){
             r.num[0]=flag(v,"userReacted");r.num[1]=(int)yyjson_get_uint(get(v,"totalReacted"));
          }
       }
       out.rows.push_back(std::move(r));
    }
    auto detail=get(answer.result,"chatItemInfo");
    yyjson_arr_foreach(get(detail,"itemVersions"),i,n,v){
       Row r;r.text[0]=field(get(v,"msgContent"),"text");r.text[1]=shortTime(field(v,"itemVersionTs"));
       out.rows.push_back(std::move(r));
    }
    if(out.rows.size()==6){
       Row r;r.text[0]=field(get(get(item,"content"),"msgContent"),"text");r.text[1]=h.text[4];
       out.rows.push_back(std::move(r));
    }
    std::map<string,string> names;
    if(type(dir)=="groupSnd"&&yyjson_arr_size(get(detail,"memberDeliveryStatuses"))){
       Directory group;
       if(group.fetch(ref))for(auto& p:group.people)names.emplace(p.id,std::move(p.name));
    }
    deliveryRows(out,meta,detail,names);
    inspected=std::move(check);publish(std::move(out));return false;
 }
 if(!check.same(inspected)||check.version.empty()||job.body!=inspected.ticket||job.body.empty())
    return fail("Message changed. Reopen details.");
 if(job.op==54){
    if(!check.moderate)return fail("You can’t moderate this message.");
    Directory fresh;
    if(!fresh.fetch(ref)||fresh.me.blocked||level(fresh.me.role)<4)return fail("Check your current role.");
    bool valid=false;
    for(const auto& p:fresh.people){
       if(p.identity==check.author&&p.id==number(author,"groupMemberId")&&active(p.status)&&
          level(p.role)>0&&level(p.role)<level(fresh.me.role))valid=true;
    }
    if(!valid)return fail("The author’s membership changed.");
 }
 if(job.op!=53&&job.op!=54)return fail("Unknown message action.");
 Answer result(job.op==54?"/_delete member item "+ref+" "+job.item:
                            "/_delete item "+ref+" "+job.item+" internal");
 inspected={};
 if(result.tag!="chatItemsDeleted"||yyjson_arr_size(get(result.result,"chatItemDeletions"))!=1)
    return fail("Removal unconfirmed. Refresh the chat.");
 notice(5,job.op==54?"Moderation sent.":"Deleted for you.",job.op,ref);return true;
}
