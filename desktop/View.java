// SPDX-License-Identifier: AGPL-3.0-only
package vena.desktop;

import static vena.desktop.Profile.model;
import androidx.compose.runtime.snapshots.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import kotlin.Unit;

// The child inherits two anonymous, point-to-point pipes. One request may be
// outstanding. A zero-length notification asks the view to fetch a fresh page.
final class View implements AutoCloseable {
    static final int LIMIT=16*1024*1024;
    final Profile profile;
    final Process child;
    final DataInputStream in;
    final DataOutputStream out;
    final AtomicBoolean pending=new AtomicBoolean();
    final AtomicBoolean closed=new AtomicBoolean();
    final Semaphore wake=new Semaphore(0);
    final ObserverHandle changes;


    View(Profile profile,ProcessBuilder builder) throws IOException {
        this.profile=profile;
        if(!profile.active())throw new IOException("Session unavailable");
        child=builder.redirectError(ProcessBuilder.Redirect.DISCARD).start();
        in=new DataInputStream(new BufferedInputStream(child.getInputStream()));
        out=new DataOutputStream(new BufferedOutputStream(child.getOutputStream()));
        var ctx=model.getChatsContext();
        changes=Snapshot.Companion.registerApplyObserver((set,snapshot)->{
            for(Object obj:set){
                if(obj==ctx.getChats() || obj==ctx.getChats().getValue()
                   || obj==ctx.getChatItems() || obj==ctx.getChatItems().getValue()){
                    if(pending.compareAndSet(false,true))wake.release();
                    break;
                }
            }
            return Unit.INSTANCE;
        });
        Thread.ofPlatform().name("Vena updates").daemon().start(this::notifyChild);
        Thread.ofPlatform().name("Vena requests").daemon().start(this::serve);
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
                if(closed.get() || !profile.active()) break;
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
            while(!closed.get() && profile.active()) {
                int size=in.readInt();
                if(size<=0 || size>96*1024) break;
                byte[] bytes=new byte[size];
                in.readFully(bytes);
                if(closed.get()) break;
                String response=profile.request(new String(bytes,StandardCharsets.UTF_8));
                if(closed.get() || !profile.active()) break;
                frame(response.getBytes(StandardCharsets.UTF_8));
            }
        } catch(IOException | InterruptedException e) {
            // The child is free to disconnect independently.
        } finally {close();}
    }
    public void close() {
        if(!closed.compareAndSet(false,true)) return;
        profile.revoked=true;
        changes.dispose();
        wake.release();
        // Revocation closes the view even if the worker was blocked on a long response.
        if(child.isAlive())child.destroy();
        try {out.close();} catch(IOException ignored) {}
    }
}
