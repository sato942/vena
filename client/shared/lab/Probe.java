// SPDX-License-Identifier: AGPL-3.0-only
package vena;

import static vena.Lab.*;
import chat.simplex.common.model.*;
import chat.simplex.common.views.chatlist.ChatListNavLinkViewKt;
import chat.simplex.common.DesktopAppKt;
import java.io.*;
import java.awt.*;
import java.awt.event.WindowEvent;
import java.awt.event.KeyEvent;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import kotlin.Unit;

// Test-only entry point. Commands operate only on the new test identity.
// Never include this class in the application.
public final class Probe {
    static void report(String s) {
        System.out.println("VTEST:"+s);
        System.out.flush();
    }
    static long contact() {
        for(Chat chat:model.getChats().getValue())
            if(chat.getChatInfo() instanceof ChatInfo.Direct d &&
               d.getContact().getLocalDisplayName().equals("TestPeer")) return d.getContact().getContactId();
        return 0;
    }
    static String reply(String op) throws Exception {
        if(op.equals("state"))return model.getChatId().getValue()+" "+model.getChatsContext().getChatItems().getValue().size()
            +" "+(Shared.session==null?0:Shared.session.child.pid())+" "+contact();
        if(op.equals("invite"))return command("/_connect "+user);
        if(op.equals("add")&&contact()!=0)return command("/_add #"+group+" "+contact()+" member");
        if(op.equals("direct")&&contact()!=0){
            Lab.<Unit>await(c->ChatListNavLinkViewKt.openDirectChat(null,contact(),c));return "ok";
        }
        if(op.equals("group")){
            Lab.<Unit>await(c->ChatListNavLinkViewKt.openGroupChat(null,group,c));return "ok";
        }
        if(op.equals("toggle")){
            Shared.toggle();Shared.lifecycle.submit(()->{}).get(4,TimeUnit.SECONDS);
            return Long.toString(Shared.session.child.pid());
        }
        if(op.equals("shortcut")){
            EventQueue.invokeAndWait(()->{
                var w=DesktopAppKt.getSimplexWindowState().getWindow();
                for(int event:new int[]{KeyEvent.KEY_PRESSED,KeyEvent.KEY_RELEASED}) {
                    var key=new KeyEvent(w,event,System.currentTimeMillis(),0,KeyEvent.VK_F8,KeyEvent.CHAR_UNDEFINED);
                    KeyboardFocusManager.getCurrentKeyboardFocusManager().dispatchEvent(key);
                }
            });
            Shared.lifecycle.submit(()->{}).get(4,TimeUnit.SECONDS);
            return Long.toString(Shared.session.child.pid());
        }
        if(op.equals("guard")){
            for(String blocked:List.of("/_stop","/_get chat #0 count=5","/_delete item #1 1 broadcast",
                "/_get chat #1 count=701","/_send #1 json [{}]","/_get chats 2 {}","/_send #1 json [{\"fileSource\":{}}]"))
                if(!Bridge.DENIED.equals(Bridge.request(blocked)))throw new AssertionError("Unexpected command");
            return "ok";
        }
        if(op.startsWith("count ")) {
            long count=model.getChatsContext().getChatItems().getValue().toList().stream()
                .filter(row->row.getMeta().getItemText().equals(op.substring(6))).count();
            return String.valueOf(count);
        }
        if(op.startsWith("send ")) {
            String text=op.substring(5);
            boolean dm=model.getChatId().getValue().equals("@"+contact());
            ComposedMessage msg=new ComposedMessage(null,null,new MsgContent.MCText(text),Map.of());
            List<AChatItem> posts=await(c->desktop.apiSendMessages(null,dm?ChatType.Direct:ChatType.Group,
                dm?contact():group,null,false,false,null,false,List.of(msg),c));
            if(posts==null||posts.size()!=1)throw new AssertionError("Send failed");
            Bridge.publish(posts.get(0));
            return "ok";
        }
        return "unknown";
    }

    public static void main(String[] args) {
        try {
            Lab.open();
            Runtime.getRuntime().addShutdownHook(new Thread(Shared::stop));
            Shared.show(()->Thread.ofPlatform().daemon().start(()->{
                try (var in=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))) {
                    report("ready");
                    String op;
                    while((op=in.readLine())!=null && !op.equals("exit")) report(reply(op));
                } catch(Throwable failed) {failed.printStackTrace();}
                finally {
                    EventQueue.invokeLater(()->{
                        var w=DesktopAppKt.getSimplexWindowState().getWindow();
                        w.dispatchEvent(new WindowEvent(w,WindowEvent.WINDOW_CLOSING));
                    });
                }
            }));
        } catch(Throwable failed) {
            failed.printStackTrace();
            System.exit(1);
        }
    }
}
