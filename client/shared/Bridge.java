// SPDX-License-Identifier: AGPL-3.0-only
package vena;

import static vena.Lab.*;
import androidx.compose.runtime.snapshots.*;
import chat.simplex.common.model.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.*;
import kotlin.Unit;
import kotlinx.coroutines.*;
import kotlinx.serialization.json.*;

// One child capability, conveyed only by the pair of inherited anonymous pipes.
// Positive length = UTF-8 message. Zero = the current view is out of date.
final class Bridge implements AutoCloseable {
    static final int LIMIT=16*1024*1024;
    static final String DENIED="{}";
    static final Pattern HISTORY=Pattern.compile("/_get chat ([@#][1-9][0-9]{0,17}) count=([1-9][0-9]{0,2})");
    static final Pattern POST=Pattern.compile("/_send ([@#][1-9][0-9]{0,17}) json (\\[.*\\])");
    final Process child;
    final DataInputStream in;
    final DataOutputStream out;
    final AtomicBoolean pending=new AtomicBoolean();
    final AtomicBoolean closed=new AtomicBoolean();
    final Semaphore wake=new Semaphore(0);
    final ObserverHandle changes;

    Bridge(ProcessBuilder builder) throws IOException {
        if(!active()) throw new IOException("Profile unavailable");
        child=builder.redirectError(ProcessBuilder.Redirect.DISCARD).start();
        in=new DataInputStream(new BufferedInputStream(child.getInputStream()));
        out=new DataOutputStream(new BufferedOutputStream(child.getOutputStream()));
        var ctx=model.getChatsContext();
        // No pipe write, database access or history comparison on the Compose thread.
        changes=Snapshot.Companion.registerApplyObserver((set, snapshot)->{
            for (Object obj:set) {
                if (obj==ctx.getChats() || obj==ctx.getChats().getValue()
                    || obj==ctx.getChatItems() || obj==ctx.getChatItems().getValue()
                    || obj==model.getCurrentUser() || obj==model.getCurrentRemoteHost()
                    || obj==model.getShowAuthScreen() || obj==model.getChatRunning()
                    || obj==desktop.getAppPrefs().getPerformLA().getState()) {
                    if (pending.compareAndSet(false,true)) wake.release();
                    break;
                }
            }
            return Unit.INSTANCE;
        });
        Thread.ofPlatform().name("Vena updates").daemon().start(this::notifyChild);
        Thread.ofPlatform().name("Vena requests").daemon().start(this::serve);
    }

    static boolean allowed(String ref) {
        Chat chat=model.getChat(ref);
        return chat!=null && chat.getRemoteHostId()==null;
    }
    static boolean plainText(String payload) {
        try {
            JsonArray list=(JsonArray)SimpleXAPIKt.getJson().parseToJsonElement(payload);
            if (list.size()!=1) return false;
            JsonObject post=(JsonObject)list.get(0);
            JsonObject content=(JsonObject)post.get("msgContent");
            JsonPrimitive text=(JsonPrimitive)content.get("text");
            var quote=post.get("quotedItemId");
            return post.size()==(quote==null?2:3) && (quote==null||quote.toString().matches("[1-9][0-9]{0,17}"))
                && post.get("mentions") instanceof JsonObject m && m.isEmpty()
                && content.size()==2 && "\"text\"".equals(content.get("type").toString())
                && text.isString() && !text.getContent().isBlank() && text.getContent().length()<=12000;
        } catch (RuntimeException e) {return false;}
    }

    // No general command console. Store operations, links, admin actions, profile
    // changes, attachments and read receipts remain with Desktop.
    static String request(String cmd) throws InterruptedException {
        if (!active() || cmd.indexOf('\0')>=0) return DENIED;
        if (cmd.equals("/user") || cmd.equals("/_get chats "+user+
                " {\"type\":\"filters\",\"favorite\":false,\"unread\":false}")) return command(cmd);
        Matcher read=HISTORY.matcher(cmd);
        if(read.matches() && Integer.parseInt(read.group(2))<=700 && allowed(read.group(1))) return command(cmd);
        Matcher write=POST.matcher(cmd);
        if(!write.matches() || !allowed(write.group(1)) || !plainText(write.group(2))) return DENIED;
        String raw=command(cmd);
        // A successful send is a command result, not an incoming event. Apply
        // it through Desktop's sent-item path exactly once. Never retry a send.
        try {
            if(active() && result(raw) instanceof CR.NewChatItems items) {
                for (AChatItem item:items.getChatItems()) publish(item);
            }
        } catch(RuntimeException e) {
            // The core has already accepted or rejected this transaction.
            // Returning its original result prevents a misleading retry.
            System.err.println("Could not apply outgoing item to Desktop");
        }
        return raw;
    }

    static void publish(AChatItem item) throws InterruptedException {
        BuildersKt.runBlocking(Dispatchers.getMain(),(scope,next)->
            model.addSentChatItem(model.getChatsContext(),null,item.getChatInfo(),item.getChatItem(),next));
    }

    private synchronized void frame(byte[] data) throws IOException {
        if(data.length>LIMIT) throw new IOException("Response too large");
        out.writeInt(data.length);
        out.write(data);
        out.flush();
    }
    private void notifyChild() {
        try {
            while(!closed.get()) {
                wake.acquire();
                if(closed.get() || !active()) break;
                // The native side coalesces bursts while an earlier query is in flight.
                pending.set(false);
                frame(new byte[0]);
            }
        } catch(InterruptedException | IOException e) {
            // Closed pipe, the owner stays available.
        } finally {close();}
    }
    private void serve() {
        try {
            while(!closed.get() && active()) {
                int size=in.readInt();
                if(size<=0 || size>96*1024) break;
                byte[] bytes=new byte[size];
                in.readFully(bytes);
                if(closed.get())break;
                String response=request(new String(bytes,StandardCharsets.UTF_8));
                if(closed.get() || !active()) break;
                frame(response.getBytes(StandardCharsets.UTF_8));
            }
        } catch(IOException | InterruptedException e) {
            // The child is free to disconnect independently.
        } finally {close();}
    }
    public void close() {
        if(!closed.compareAndSet(false,true)) return;
        changes.dispose();
        wake.release();
        try {out.close();} catch(IOException ignored) {}
    }
}
