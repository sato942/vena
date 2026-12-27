// SPDX-License-Identifier: AGPL-3.0-only
package vena.desktop;

import chat.simplex.common.AppLock;
import chat.simplex.common.DesktopAppKt;
import chat.simplex.common.SingleInstanceKt;
import chat.simplex.common.model.*;
import chat.simplex.common.views.helpers.DBMigrationResult;
import java.util.*;
import java.util.regex.*;
import java.util.concurrent.CancellationException;
import kotlinx.coroutines.*;
import kotlinx.serialization.json.*;
import static kotlinx.serialization.json.JsonElementKt.JsonPrimitive;

// A capability for a single, already authorized Desktop session. No application
// database handle, passphrase, remote control session or second event reader.
final class Profile {
    static final ChatModel model=ChatModel.INSTANCE;
    static final ChatController desktop=ChatController.INSTANCE;
    static final String DENY="{}";
    static final Pattern READ=Pattern.compile("/_get chat ([@#][1-9][0-9]{0,17}) count=([1-9][0-9]{0,2})");
    static final Pattern POST=Pattern.compile("/_send ([@#][1-9][0-9]{0,17}) json (\\[.*\\])");
    final long user;
    final Long controller;
    final boolean light;
    volatile boolean revoked;
    String selected="";
    Set<Long> replyTargets=Set.of();

    static boolean ready() {
        User account=model.getCurrentUser().getValue();
        return SingleInstanceKt.getSingleInstanceLock() && desktop.hasChatCtrl()
            && model.getChatDbStatus().getValue() instanceof DBMigrationResult.OK
            && Boolean.TRUE.equals(model.getChatRunning().getValue())
            && !Boolean.TRUE.equals(model.getChatDbChanged().getValue())
            && !Boolean.TRUE.equals(model.getCtrlInitInProgress().getValue())
            && !Boolean.TRUE.equals(model.getDbMigrationInProgress().getValue())
            && !Boolean.TRUE.equals(model.getSwitchingUsersAndHosts().getValue())
            && model.getCurrentRemoteHost().getValue()==null
            && Boolean.TRUE.equals(DesktopAppKt.getSimplexWindowState().getWindowVisible().getValue())
            && Boolean.TRUE.equals(AppLock.INSTANCE.getUserAuthorized().getValue())
            && !Boolean.TRUE.equals(AppLock.INSTANCE.getLaFailed().getValue())
            && account!=null && !account.getHidden() && account.getRemoteHostId()==null && account.getActiveUser();
    }
    Profile(boolean light) {
        if(!ready())throw new IllegalStateException();
        user=model.getCurrentUser().getValue().getUserId();
        controller=desktop.getChatCtrl();
        this.light=light;
    }
    boolean active(){
        return !revoked && ready() && Objects.equals(controller,desktop.getChatCtrl())
            && model.getCurrentUser().getValue().getUserId()==user;
    }
    static JsonObject obj(Object... fields){
        var data=new LinkedHashMap<String,JsonElement>();
        for(int i=0;i<fields.length;i+=2){
            Object v=fields[i+1];
            if(v!=null)data.put((String)fields[i],v instanceof JsonElement e?e:v instanceof Number num?
                JsonPrimitive(num):v instanceof Boolean b?JsonPrimitive(b):JsonPrimitive(v.toString()));
        }
        return new JsonObject(data);
    }
    static String result(JsonObject value){return obj("result",value).toString();}
    static boolean enabled(ChatInfo info){
        return info.getSndReady() && info.getSendMsgEnabled() && !info.getSendAsGroup();
    }
    static JsonObject describe(Chat chat){
        ChatInfo info=chat.getChatInfo();
        if(chat.getRemoteHostId()!=null || info.getChatDeleted())return null;
        if(info instanceof ChatInfo.Direct direct){
            Contact c=direct.getContact();
            if(c.getActiveConn()==null)return null;
            return obj("type","direct","contact",obj("contactId",c.getContactId(),"localDisplayName",c.getChatViewName(),
                "activeConn",obj("connStatus",obj("type",enabled(info)?"ready":"unavailable"))));
        }
        if(info instanceof ChatInfo.Group g && g.getGroupChatScope()==null){
            var group=g.getGroupInfo();
            var me=group.getMembership();
            if(!me.getMemberCurrent())return null;
            return obj("type","group","groupInfo",obj("groupId",group.getGroupId(),"localDisplayName",group.getChatViewName(),
                "membership",obj("memberStatus",enabled(info)?"connected":"read only","memberRole",me.getMemberRole().getMemberRole())));
        }
        return null;
    }
    String list(){
        var items=new ArrayList<JsonElement>();
        for(Chat chat:model.getChatsContext().getChats().getValue().toList()){
            var info=describe(chat);
            if(info!=null)items.add(obj("chatInfo",info,"chatStats",obj("unreadCount",chat.getChatStats().getUnreadCount())));
        }
        return result(obj("type","apiChats","chats",new JsonArray(items)));
    }
    static boolean secret(List<FormattedText> parts){
        return parts!=null && parts.stream().anyMatch(p->p.getFormat() instanceof Format.Secret);
    }
    static String status(CIStatus s){
        if(s instanceof CIStatus.SndRcvd)return "sndRcvd";
        if(s instanceof CIStatus.SndSent)return "sndSent";
        if(s instanceof CIStatus.SndNew)return "sndNew";
        if(s instanceof CIStatus.SndWarning)return "sndWarning";
        if(s instanceof CIStatus.SndErrorAuth || s instanceof CIStatus.CISSndError)return "sndError";
        return "";
    }
    // Project display fields only. In particular, no connection links, files,
    // local paths, deleted bodies, disappearing messages or hidden text.
    static JsonObject message(ChatItem row, Set<Long> replyable){
        var meta=row.getMeta();
        var dir=row.getChatDir();
        var body=row.getContent().getMsgContent();
        boolean deleted=meta.getItemDeleted()!=null;
        if(!deleted && body==null)return null;
        boolean plain=!deleted && body instanceof MsgContent.MCText && meta.getItemTimed()==null &&
            !secret(row.getFormattedText()) && row.getFile()==null;
        if(plain)replyable.add(row.getId());
        var sender=dir instanceof CIDirection.GroupRcv group ?
            obj("type","groupRcv","groupMember",obj("localDisplayName",group.getGroupMember().getLocalDisplayName())):
            obj("type",dir.getSent()?"directSnd":"directRcv");
        return obj("chatDir",sender,"meta",obj("itemId",row.getId(),"itemTs",meta.getItemTs(),
            "itemEdited",meta.getItemEdited(),"itemStatus",obj("type",status(meta.getItemStatus())),
            "itemDeleted",deleted?true:null),
            "content",obj("msgContent",obj("type","text","text",plain?body.getText():"View in SimpleX")),
            "quotedItem",plain && row.getQuotedItem()!=null ? obj("content",obj("text","Reply")):null);
    }
    CR execute(CC cmd) throws InterruptedException {
        API response=BuildersKt.runBlocking(Dispatchers.getIO(),(scope,next)->{
            if(!active())throw new CancellationException();
            return desktop.sendCmd(null,cmd,null,0,false,next);
        });
        return active() && response instanceof API.Result ok?ok.getRes():null;
    }
    String history(String key,int count) throws InterruptedException {
        if(count>700 || model.getChat(key)==null)return DENY;
        selected="";replyTargets=Set.of();
        ChatType kind=key.startsWith("@")?ChatType.Direct:ChatType.Group;
        var cmd=new CC.ApiGetChat(kind,Long.parseLong(key.substring(1)),null,null,new ChatPagination.Last(count),"");
        if(!(execute(cmd) instanceof CR.ApiChat response) || response.getUser().getUserId()!=user)return DENY;
        Chat chat=response.getChat();
        JsonObject info=describe(chat);
        if(info==null || !key.equals(chat.getId()))return DENY;
        var rows=new ArrayList<JsonElement>();
        var ids=new HashSet<Long>();
        for(ChatItem item:chat.getChatItems()){
            var shown=message(item,ids);
            rows.add(shown==null?obj():shown);
        }
        selected=key;
        replyTargets=ids;
        return result(obj("type","apiChat","chat",obj("chatInfo",info,"chatItems",new JsonArray(rows))));
    }
    String send(String key,String payload) throws InterruptedException {
        if(!selected.equals(key))return DENY;
        Chat chat=model.getChat(key);
        if(chat==null || describe(chat)==null || !enabled(chat.getChatInfo()))return DENY;
        if(!(SimpleXAPIKt.getJson().parseToJsonElement(payload) instanceof JsonArray list) || list.size()!=1 ||
            !(list.get(0) instanceof JsonObject post) || !(post.get("msgContent") instanceof JsonObject body) ||
            !JsonPrimitive("text").equals(body.get("type")) || !(body.get("text") instanceof JsonPrimitive text) ||
            !text.isString() || text.getContent().isBlank() || text.getContent().length()>12000)return DENY;
        Long reply=null;
        if(post.containsKey("quotedItemId")){
            reply=Long.valueOf(post.get("quotedItemId").toString());
            if(!replyTargets.contains(reply))return DENY;
        }
        var msg=new ComposedMessage(null,reply,new MsgContent.MCText(text.getContent()),Map.of());
        var kind=key.startsWith("@")?ChatType.Direct:ChatType.Group;
        var cmd=new CC.ApiSendMessages(kind,Long.parseLong(key.substring(1)),null,false,false,null,false,List.of(msg));
        if(!(execute(cmd) instanceof CR.NewChatItems sent) || sent.getUser().getUserId()!=user || sent.getChatItems().size()!=1)return DENY;
        var item=sent.getChatItems().get(0);
        // Never retry a send. Acknowledgement comes from the engine, independently
        // of the Desktop UI update.
        BuildersKt.runBlocking(Dispatchers.getMain(),(scope,next)->{
            if(!active())return kotlin.Unit.INSTANCE;
            return model.addSentChatItem(model.getChatsContext(),null,item.getChatInfo(),item.getChatItem(),next);
        });
        return result(obj("type","newChatItems","chatItems",new JsonArray(List.of(obj()))));
    }
    String request(String line) throws InterruptedException {
        if(!active() || line.indexOf('\0')>=0)return DENY;
        if(line.equals("/user"))return result(obj("type","activeUser","user",obj("userId",user,
            "localDisplayName",model.getCurrentUser().getValue().getLocalDisplayName(),"light",light)));
        if(line.equals("/_get chats "+user+" {\"type\":\"filters\",\"favorite\":false,\"unread\":false}"))return list();
        Matcher read=READ.matcher(line);
        if(read.matches())return history(read.group(1),Integer.parseInt(read.group(2)));
        Matcher post=POST.matcher(line);
        if(post.matches())return send(post.group(1),post.group(2));
        return DENY;
    }
}
