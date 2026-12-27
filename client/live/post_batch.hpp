// SPDX-License-Identifier: AGPL-3.0-only
// The worker owns the reviewed identity and version of each eligible message.
// Re-read the whole window in one request before a single bulk operation.
namespace postBatch {
struct Snapshot {
 string ref,anchor,mode,account,room,actor,ticket;
 std::map<string,ItemCheck> checks;
};
static Snapshot pending;
static void clear(){pending={};}
static bool scan(Snapshot& out,Event* display){
 Answer a("/_get chat "+out.ref+" around="+out.anchor+" count=70");
 auto chat=get(a.result,"chat"),info=get(chat,"chatInfo"),items=get(chat,"chatItems");
 auto room=describe(info);
 if(a.tag!="apiChat"||!sameUser(a)||room.text[0]!=out.ref||!yyjson_is_arr(items))return false;
 out.room=room.text[1];out.account=user;
 auto me=get(get(info,"groupInfo"),"membership");
 out.actor=field(me,"memberId");
 bool moderate=out.mode=="moderate",broadcast=out.mode=="broadcast";
 if((moderate||broadcast)&&room.num[0]!=0)return false;
 std::map<string,string> allowed;
 if(moderate){
    Directory fresh;
    if(out.ref.front()!='#'||!fresh.fetch(out.ref)||fresh.me.blocked||out.actor.empty()||
       out.actor!=fresh.me.identity||field(me,"memberRole")!=fresh.me.role||level(fresh.me.role)<4)return false;
    for(const auto& p:fresh.people)
       if(active(p.status)&&level(p.role)>0&&level(p.role)<level(fresh.me.role)&&!p.identity.empty())
          allowed.emplace(p.id,p.identity);
 }
 for(size_t i=yyjson_arr_size(items);i>0;i--){
    auto item=yyjson_arr_get(items,i-1),meta=get(item,"meta");
    if(get(meta,"itemDeleted")||!get(get(item,"content"),"msgContent"))continue;
    auto check=itemCheck(out.ref,info,item,room.num[0]==0);
    if(!digits(check.id)||check.version.empty())continue;
    if(moderate){
       auto member=get(get(item,"chatDir"),"groupMember");
       auto auth=allowed.find(number(member,"groupMemberId"));
       if(!check.moderate||auth==allowed.end()||auth->second!=check.author||check.shared.empty())continue;
    }
    Row row;
    if(!messageRow(row,item,out.room)||row.num[0]==2||(broadcast&&(!row.num[2]||check.shared.empty())))continue;
    if(!out.checks.emplace(check.id,check).second)return false;
    if(display){
       row.text[2]=shortTime(field(meta,"itemTs"));
       if(row.num[5])row.text[3]="";
       // Use the public card label and omit its connection string.
       Row summary;summary.text[0]=check.id;summary.text[1]=row.text[1];summary.text[2]=row.text[2];
       summary.text[3]=row.text[3];summary.text[4]=row.text[7];
       display->rows.push_back(std::move(summary));
    }
 }
 return out.checks.count(out.anchor)>0;
}
static bool request(const Job& job){
 auto fail=[&](string why){notice(6,std::move(why),job.op,job.ref);return false;};
 const auto& ref=job.ref;
 if(!target(ref)||ref!=selected)return fail("Reopen the chat.");
 if(job.op==135){
    clear();
    if(!digits(job.item)||(job.body!="internal"&&job.body!="moderate"&&job.body!="broadcast"))
       return fail("Reopen the message.");
    Snapshot view{ref,job.item,job.body};
    Event e{33};
    if(!scan(view,&e))return fail("Message or permissions changed. Check the chat.");
    if(e.rows.size()<2)return fail("No other eligible messages nearby.");
    view.ticket=to_string(++serial);
    e.head.text[0]=ref;e.head.text[1]=view.anchor;e.head.text[2]=view.ticket;
    e.head.text[3]=view.room;e.head.text[4]=view.mode;
    e.head.num[0]=view.checks.at(view.anchor).full;
    pending=std::move(view);
    publish(std::move(e));return false;
 }
 auto last=std::move(pending);clear();
 if(last.ref!=ref||last.account!=user||last.ticket.empty()||job.item!=last.ticket||job.body.empty()||
    job.body.size()>2820||job.body.back()==',')return fail("Select the messages again.");
 std::unordered_set<string> ids;
 for(size_t from=0;from<job.body.size();){
    auto end=job.body.find(',',from);
    auto id=job.body.substr(from,end-from);
    if(!digits(id)||!last.checks.count(id)||!ids.insert(id).second)return fail("Check your selection.");
    if(end==string::npos)break;
    from=end+1;
 }
 if(ids.size()<2)return fail("Select two or more messages.");
 Snapshot now{ref,last.anchor,last.mode};
 const char* changed="Messages or permissions changed. Select again.";
 if(!scan(now,nullptr)||now.room!=last.room||now.actor!=last.actor)return fail(changed);
 for(const auto& id:ids){
    auto found=now.checks.find(id);
    if(found==now.checks.end()||!last.checks.at(id).same(found->second))return fail(changed);
 }
 bool moderate=last.mode=="moderate";
 Answer removed(moderate?"/_delete member item "+ref+" "+job.body:
                         "/_delete item "+ref+" "+job.body+" "+last.mode);
 auto deleted=get(removed.result,"chatItemDeletions");
 bool ok=removed.tag=="chatItemsDeleted"&&sameUser(removed)&&yyjson_arr_size(deleted)==ids.size();
 size_t i,n;J change;
 yyjson_arr_foreach(deleted,i,n,change){
    auto old=get(change,"deletedChatItem");
    if(describe(get(old,"chatInfo")).text[0]!=ref||
       !ids.erase(number(get(get(old,"chatItem"),"meta"),"itemId")))ok=false;
 }
 inspected={};
 if(!ok||!ids.empty())notice(6,"Some removals are unconfirmed. Check the chat.",job.op,ref);
 else notice(5,moderate?"Moderation sent.":last.mode=="internal"?"Deleted for you.":"Deletion requested.",job.op,ref);
 return true;
}
}
