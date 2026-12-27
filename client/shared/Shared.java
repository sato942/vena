// SPDX-License-Identifier: AGPL-3.0-only
package vena;

import chat.simplex.common.DesktopAppKt;
import java.awt.*;
import java.awt.event.*;
import java.io.*;
import java.nio.file.*;
import java.util.concurrent.*;
import javax.swing.*;

// A Desktop window from the installed UI libraries owns this disposable profile.
// Vena may close and reopen without disturbing Desktop's event receiver.
public final class Shared {
    static volatile Bridge session;
    static final ExecutorService lifecycle=Executors.newSingleThreadExecutor(
        Thread.ofPlatform().daemon().name("Vena session").factory());
    static volatile boolean exiting;
    static volatile boolean visible;

    static Path binary() throws Exception {
        return Path.of(Shared.class.getProtectionDomain().getCodeSource().getLocation().toURI())
            .getParent().resolve("VenaShared.exe");
    }
    static void toggle() {
        lifecycle.execute(()->{
            try {
                if(exiting) return;
                if(session!=null && session.child.isAlive()) {
                    boolean revoke=!session.closed.get();
                    session.close();
                    if(!session.child.waitFor(2,TimeUnit.SECONDS))session.child.destroy();
                    if(revoke)return;
                }
                if(Lab.active()) session=new Bridge(new ProcessBuilder(binary().toString()).directory(Lab.root.toFile()));
            } catch(Exception problem) {error("Could not open Vena. Keep the files together and press F8 to retry.",problem);}
        });
    }
    static void error(String message, Throwable problem) {
        if(Boolean.getBoolean("vena.diagnostics")) problem.printStackTrace();
        else SwingUtilities.invokeLater(()->JOptionPane.showMessageDialog(null,message,"Vena shared test",JOptionPane.WARNING_MESSAGE));
    }

    static void show(Runnable ready) {
        Toolkit.getDefaultToolkit().addAWTEventListener(e->{
            if(e.getID()!=WindowEvent.WINDOW_OPENED || visible ||
               !(e.getSource() instanceof androidx.compose.ui.awt.ComposeWindow window)) return;
            visible=true;
            EventQueue.invokeLater(()->{
                Rectangle work=GraphicsEnvironment.getLocalGraphicsEnvironment().getMaximumWindowBounds();
                window.setBounds(work.x,work.y,work.width/2,work.height);
                window.setTitle("SimpleX   ·   Temporary test   ·   F8 toggles Vena");
                ready.run();
            });
        },AWTEvent.WINDOW_EVENT_MASK);
        KeyboardFocusManager.getCurrentKeyboardFocusManager().addKeyEventDispatcher(e->{
            if(e.getKeyCode()!=KeyEvent.VK_F8 || e.getModifiersEx()!=0) return false;
            if(e.getID()==KeyEvent.KEY_RELEASED) toggle();
            return true;
        });
        DesktopAppKt.showApp();
    }

    static void stop() {
        exiting=true;
        lifecycle.shutdown();
        try {
            lifecycle.awaitTermination(2,TimeUnit.SECONDS);
            if(session!=null) {
                session.close();
                if(!session.child.waitFor(3,TimeUnit.SECONDS)) session.child.destroy();
            }
        } catch(InterruptedException interrupted) { Thread.currentThread().interrupt(); }
        Lab.shutdown();
    }
    public static void main(String[] args) {
        try {
            Lab.open();
            Runtime.getRuntime().addShutdownHook(new Thread(Shared::stop));
            show(Shared::toggle);
        } catch(Throwable problem) {
            if(Boolean.getBoolean("vena.diagnostics")) problem.printStackTrace();
            else JOptionPane.showMessageDialog(null,"Could not start the temporary test. Check SimpleX Desktop 7.1.10 and Java 25.",
                "Vena shared test",JOptionPane.ERROR_MESSAGE);
            System.exit(1);
        }
    }
}
