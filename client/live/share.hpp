// SPDX-License-Identifier: AGPL-3.0-only
// Standalone Personal. A share command prepares content bound to one destination.
// Only the separate, confirmed send can put that content on the wire.
struct ShareReview {
 string ticket,source,chat,to,card;
 bool signedCard=false;
 void clear(){eraseSecret(card);ticket.clear();}
};
static ShareReview shareReview;
static string cardName(J link){
 auto kind=type(link);
 if(kind!="contact"&&kind!="group"&&kind!="invitation")return {};
 return field(get(link,kind=="group"?"groupProfile":"profile"),"displayName");
}
static bool describeCard(Row& row,J msg){
 if(type(msg)!="chat")return false;
 auto link=get(msg,"chatLink");
 auto name=cardName(link);
 auto kind=type(link);
 auto url=field(link,kind=="invitation"?"invLink":"connLink");
 if(name.empty()||url.empty()||url.size()>4095||url.find_first_of(" \r\n\t")!=string::npos)return false;
 row.num[5]=kind=="group"?2:1;
 row.text[7]=name;
 bool channel=field(get(get(link,"groupProfile"),"publicGroup"),"groupType")=="channel";
 row.text[8]=kind=="group"?(channel?"Channel":"Public group"):kind=="invitation"?"Invitation":"SimpleX address";
 row.text[3]=url;
 return true;
}
static bool shareAction(const Job& job){
 auto reject=[&](string why){shareReview.clear();notice(6,std::move(why),job.op,job.ref);return false;};
 if(!target(job.ref)||selected!=job.ref)return reject("Reopen this chat.");
 const string& source=job.item;
 bool address=source.empty();
 if(!address&&(!target(source)||source[0]!='#'||source==job.ref))return reject("Choose another group.");
 if(job.op==88&&(shareReview.ticket.empty()||shareReview.ticket!=job.body||
    shareReview.chat!=job.ref||shareReview.source!=source))return reject("Review the card again.");
 Answer dest("/_get chat "+job.ref+" count=1");
 auto room=describe(get(get(dest.result,"chat"),"chatInfo"));
 if(dest.tag!="apiChat"||room.text[0]!=job.ref||room.num[0]!=0||room.text[1].empty()||
    number(get(dest.result,"user"),"userId")!=user)return reject("This chat is unavailable.");
 Answer a((address?"/_share address ":"/_share chat content "+source+" ")+job.ref);
 auto msg=get(a.result,"msgContent"),link=get(msg,"chatLink");
 auto name=cardName(link);
 if(a.tag!="chatMsgContent"||number(get(a.result,"user"),"userId")!=user||
    type(msg)!="chat"||type(link)!=(address?"contact":"group")||name.empty()||field(link,"connLink").empty()||
    field(msg,"text")!=field(link,"connLink"))
    return reject(address?"Check your address in Settings. A short link is required.":"This group can’t be shared.");
 auto card=encoded(link);
 bool signedCard=get(msg,"ownerSig")!=nullptr;
 if(card.empty())return reject("Card unavailable.");
 if(job.op==87){
    shareReview.clear();
    shareReview={to_string(++serial),source,job.ref,room.text[1],std::move(card),signedCard};
    Event e{17};auto& r=e.head;
    r.text[0]=job.ref;r.text[1]=shareReview.ticket;r.text[2]=name;r.text[3]=room.text[1];r.text[4]=source;
    r.text[5]=field(get(link,address?"profile":"groupProfile"),"fullName");
    r.num[0]=field(get(get(link,"groupProfile"),"publicGroup"),"groupType")=="channel";
    publish(std::move(e));return false;
 }
 // The core can generate a fresh signature each time. Compare what it signed.
 if(card!=shareReview.card||room.text[1]!=shareReview.to||signedCard!=shareReview.signedCard)
    return reject("Details changed. Review again.");
 shareReview.clear();
 string cmd="/_send "+job.ref+" json [{\"msgContent\":"+encoded(msg)+",\"mentions\":{}}]";
 Answer sent(cmd);eraseSecret(cmd);
 if(sent.tag!="newChatItems"||!yyjson_arr_size(get(sent.result,"chatItems")))
    return reject("Send unconfirmed. Check this chat.");
 notice(5,"Card sent.",88,job.ref);return true;
}
