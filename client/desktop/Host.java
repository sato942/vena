// SPDX-License-Identifier: AGPL-3.0-only
package vena.desktop;

import androidx.compose.runtime.snapshots.*;
import chat.simplex.common.*;
import chat.simplex.common.model.ChatModel;
import chat.simplex.common.ui.theme.ThemeKt;
import chat.simplex.desktop.MainKt;
import com.sun.jna.platform.win32.*;
import java.awt.*;
import java.awt.event.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.swing.*;
import kotlin.Unit;

// Use the official, version-matched desktop entry point for all profile handling.
// The optional view is created only once Desktop itself authorizes the active user.
public final class Host {
    private static final ScheduledExecutorService worker=Executors.newSingleThreadScheduledExecutor(
        Thread.ofPlatform().name("Vena lifecycle").daemon().factory());
    private static final AtomicBoolean first=new AtomicBoolean(true);
    private static volatile boolean quitting;
    private static volatile Window window;
    static volatile View view;
    static ObserverHandle observer;
    static Path binary;
    static String digest;

    private static boolean intact() throws Exception {
        return Files.isRegularFile(Backup.real(binary),LinkOption.NOFOLLOW_LINKS) &&
            HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(binary))).equalsIgnoreCase(digest);
    }
    static void requireBinary(Path file,String expected) throws Exception {
        binary=file;
        digest=expected;
        if(!intact())throw new IllegalStateException();
    }
    static void warn(String message){
        EventQueue.invokeLater(()->JOptionPane.showMessageDialog(window,message,"Vena",JOptionPane.WARNING_MESSAGE));
    }
    private static void attach(boolean manual){
        if(quitting || window==null || !window.isShowing())return;
        try {
            var old=view;
            if(old!=null && old.child.isAlive()){
                if(!manual)return;
                old.close();
                return;
            }
            if(!Profile.ready()){
                if(manual)warn("Unlock SimpleX and select a visible profile on this PC, then press F8.");
                return;
            }
            if(!intact())throw new IllegalStateException();
            var account=new Profile(ThemeKt.getCurrentColors().getValue().getColors().isLight());
            if(!account.active() || quitting)return;
            var app=new ProcessBuilder(binary.toString()).directory(binary.getParent().toFile());
            var candidate=new View(account,app);
            view=candidate;
            if(!account.active() || quitting)candidate.close();
        } catch(Exception error){
            warn("Could not open Vena. Keep the original files together. SimpleX is still available.");
        }
    }
    private static void attemptFirst(){
        if(!first.get() || quitting || window==null || !Profile.ready())return;
        if(first.compareAndSet(true,false)){
            // Never guess between different visible profiles.
            if(Profile.model.getUsers().stream().filter(u->!u.getUser().getHidden()).limit(2).count()>1){
                warn("Select the profile you want in SimpleX and press F8 to connect Vena.");
            } else attach(false);
        }
    }
    private static void observe(){
        ChatModel m=ChatModel.INSTANCE;
        var auth=AppLock.INSTANCE;
        var state=DesktopAppKt.getSimplexWindowState();
        observer=Snapshot.Companion.registerApplyObserver((set,snapshot)->{
            for(Object obj:set){
                if(obj==m.getCurrentUser() || obj==m.getSwitchingUsersAndHosts() || obj==m.getCurrentRemoteHost()
                    || obj==m.getChatRunning() || obj==m.getChatDbStatus() || obj==m.getChatDbChanged()
                    || obj==m.getDbMigrationInProgress() || obj==m.getCtrlInitInProgress()
                    || obj==auth.getUserAuthorized() || obj==auth.getLaFailed() || obj==state.getWindowVisible()){
                    View current=view;
                    if(current!=null && !current.closed.get() && (!current.profile.active() || obj==m.getSwitchingUsersAndHosts())){
                        current.profile.revoked=true;
                        worker.execute(current::close);
                    }
                    if(first.get())worker.execute(Host::attemptFirst);
                    break;
                }
            }
            return Unit.INSTANCE;
        });
        worker.execute(Host::attemptFirst);
    }
    static void runDesktop(){
        Runtime.getRuntime().addShutdownHook(new Thread(()->{
            quitting=true;
            if(observer!=null)observer.dispose();
            worker.shutdownNow();
            if(view!=null)view.close();
        }));
        Toolkit.getDefaultToolkit().addAWTEventListener(e->{
            if(e.getID()!=WindowEvent.WINDOW_OPENED || window!=null ||
               !(e.getSource() instanceof androidx.compose.ui.awt.ComposeWindow w))return;
            window=w;
            EventQueue.invokeLater(()->{
                if(!SingleInstanceKt.getSingleInstanceLock())return;
                observe();
                KeyboardFocusManager.getCurrentKeyboardFocusManager().addKeyEventDispatcher(key->{
                    if(key.getKeyCode()!=KeyEvent.VK_F8 || key.getModifiersEx()!=0 ||
                       KeyboardFocusManager.getCurrentKeyboardFocusManager().getActiveWindow()!=window)return false;
                    if(key.getID()==KeyEvent.KEY_RELEASED && !quitting){
                        first.set(false);
                        worker.execute(()->attach(true));
                    }
                    return true;
                });
            });
        },AWTEvent.WINDOW_EVENT_MASK);
        MainKt.main(new String[0]);
    }
    public static void main(String[] args) {
        try {
            Path data=Path.of(Shell32Util.getFolderPath(ShlObj.CSIDL_APPDATA),"SimpleX");
            Path state=Path.of(Shell32Util.getFolderPath(ShlObj.CSIDL_LOCAL_APPDATA),"VenaDesktop");
            if(args.length!=0 || !data.equals(Path.of(System.getenv("AppData"),"SimpleX")))
                throw new IllegalStateException();
            Path bin=Path.of(Host.class.getProtectionDomain().getCodeSource().getLocation().toURI()).getParent();
            try(var manifest=Host.class.getResourceAsStream("/view.sha256")){
                requireBinary(bin.resolve("VenaView.exe"),new String(Objects.requireNonNull(manifest).readAllBytes(),
                    java.nio.charset.StandardCharsets.US_ASCII).trim());
            }
            Backup.prepare(data,state);
        } catch(FileAlreadyExistsException busy){
            JOptionPane.showMessageDialog(null,"SimpleX is already open. Quit it from its tray menu before launching both apps.",
                "Vena",JOptionPane.INFORMATION_MESSAGE);
            System.exit(2);
        } catch(Exception failure){
            JOptionPane.showMessageDialog(null,"Could not verify the app, existing profile or backup. SimpleX was not started.",
                "Vena",JOptionPane.ERROR_MESSAGE);
            System.exit(1);
        }
        runDesktop();
    }
}
