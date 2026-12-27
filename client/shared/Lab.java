// SPDX-License-Identifier: AGPL-3.0-only
package vena;

import chat.simplex.common.model.*;
import chat.simplex.common.platform.*;
import chat.simplex.common.views.helpers.DBMigrationResult;
import chat.simplex.common.views.onboarding.OnboardingStage;
import chat.simplex.common.views.onboarding.WhatsNewViewKt;
import chat.simplex.common.ui.theme.*;
import chat.simplex.common.views.call.RcvCallInvitation;
import chat.simplex.common.views.chatlist.ChatListNavLinkViewKt;
import java.io.*;
import java.lang.reflect.Proxy;
import java.nio.file.*;
import java.security.SecureRandom;
import java.util.*;
import kotlin.Unit;
import kotlin.coroutines.*;
import kotlinx.coroutines.*;
import javax.swing.*;

// A separate entry point for the installed Desktop libraries. No registry, URI,
// single-instance, migration or update handlers from the regular launcher.
public final class Lab {
    static long ctrl, user, group;
    static Path root;
    static ChatController desktop;
    static ChatModel model;
    static final String NAME = "VenaLab";
    static final String ROOM = "Shared room";

    // Fail before loading any SimpleX classes if the child environment was not isolated.
    static void isolate() throws IOException {
        Path home = Path.of(System.getProperty("user.home")).toRealPath();
        if (!home.getFileName().toString().matches("VenaLab-[0-9a-fA-F-]{36}") ||
            !home.equals(Path.of(System.getenv("USERPROFILE")).toRealPath()) ||
            !home.equals(Path.of(System.getProperty("java.io.tmpdir")).toRealPath()) ||
            !home.equals(Path.of(System.getenv("TEMP")).toRealPath()) ||
            !home.equals(Path.of(System.getenv("TMP")).toRealPath()) ||
            !home.resolve("roaming").equals(Path.of(System.getenv("APPDATA")).toAbsolutePath()) ||
            !home.resolve("local").equals(Path.of(System.getenv("LOCALAPPDATA")).toAbsolutePath()))
            throw new IOException("A new test directory is required");
        Files.createDirectory(home.resolve("roaming"));
        Files.createDirectory(home.resolve("local"));
        Files.createDirectory(home.resolve("roaming/SimpleX"));
        root = home;
    }

    // The upstream desktop settings normally receive these default platform hooks
    // from the packaged launcher. Delegate to Kotlin's compiled interface defaults.
    static PlatformInterface defaults() throws Exception {
        Class<?> api = PlatformInterface.class;
        Class<?> impl = Class.forName(api.getName() + "$DefaultImpls");
        return (PlatformInterface)Proxy.newProxyInstance(api.getClassLoader(),new Class<?>[]{api},
            (obj, method, args) -> {
                if (method.getDeclaringClass() == Object.class) return switch(method.getName()) {
                    case "equals" -> obj == args[0];
                    case "hashCode" -> System.identityHashCode(obj);
                    default -> "Vena test desktop";
                };
                Class<?>[] types = new Class<?>[method.getParameterCount()+1];
                Object[] call = new Object[types.length];
                types[0] = api;
                call[0] = obj;
                System.arraycopy(method.getParameterTypes(),0,types,1,types.length-1);
                if (args != null) System.arraycopy(args,0,call,1,args.length);
                return impl.getMethod(method.getName(),types).invoke(null,call);
            });
    }

    // No desktop notifications for disposable messages.
    static final class Quiet extends chat.simplex.common.platform.NtfManager {
        public boolean notifyCallInvitation(RcvCallInvitation call){return false;}
        public boolean hasNotificationsForChat(String id){return false;}
        public void cancelNotificationsForChat(String id){}
        public void cancelNotificationsForUser(long id){}
        public void displayNotification(UserLike user,String id,String name,String body,String image,List actions){}
        public void cancelCallNotification(){}
        public void cancelAllNotifications(){}
        public void showMessage(String title,String message){}
        public void androidCreateNtfChannelsMaybeShowAlert(){}
    }
    interface Operation<T> { Object run(Continuation<? super T> next); }
    static <T> T await(Operation<T> op) throws InterruptedException {
        return BuildersKt.runBlocking(EmptyCoroutineContext.INSTANCE,(scope,next)->op.run(next));
    }
    static String command(String cmd) {
        return CoreKt.chatSendCmdRetry(ctrl,cmd,0);
    }
    static CR result(String raw) {
        API r = SimpleXAPIKt.getJson().decodeFromString(API.Companion.serializer(),raw);
        if (r instanceof API.Result ok) return ok.getRes();
        throw new IllegalStateException("Desktop command failed");
    }
    static void open() throws Exception {
        isolate();
        Path res=Path.of(System.getProperty("compose.application.resources.dir")).toRealPath();
        for (String name : List.of("libcrypto-3-x64.dll","libsimplex.dll","libapp-lib.dll",
                                    "vlc/libvlccore.dll","vlc/libvlc.dll"))
            System.load(res.resolve(name).toString());
        System.setProperty("jna.library.path",res.resolve("vlc").toString());
        CoreKt.initHS();
        PlatformKt.setPlatform(defaults());
        NtfManagerKt.setNtfManager(new Quiet());
        Path prefix = root.resolve("roaming/SimpleX/simplex_v1");
        if (!prefix.equals(Path.of(Files_desktopKt.getDbAbsolutePrefixPath())) ||
            !root.resolve("roaming/SimpleX").equals(Files_desktopKt.getPreferencesDir().toPath()) ||
            !Files.notExists(Path.of(prefix+"_agent.db")) || !Files.notExists(Path.of(prefix+"_chat.db")))
            throw new IOException("Refusing an existing store");
        Files.createDirectories(Files_desktopKt.getTmpDir().toPath());
        desktop = ChatController.INSTANCE;
        model = ChatModel.INSTANCE;
        AppPreferences prefs = desktop.getAppPrefs();
        prefs.getPrivacyDeliveryReceiptsSet().getSet().invoke(true);
        prefs.getOnboardingStage().getSet().invoke(OnboardingStage.OnboardingComplete);
        prefs.getCloseBehavior().getSet().invoke(CloseBehavior.Quit);
        WhatsNewViewKt.setLastVersionDefault(model);
        prefs.getOneHandUICardShown().getSet().invoke(true);
        prefs.getAddressCreationCardShown().getSet().invoke(true);
        prefs.getGetStakeBannerDismissed().getSet().invoke(true);
        prefs.getSupporterBannerShown().getSet().invoke(true);
        prefs.getAppUpdateNoticeShown().getSet().invoke(true);
        var theme = new ThemeOverrides("test",DefaultTheme.DARK,new ThemeColors(),null)
            .withUpdatedColor(ThemeColor.PRIMARY,"#ffff715d")
            .withUpdatedColor(ThemeColor.PRIMARY_VARIANT,"#ffe74735")
            .withUpdatedColor(ThemeColor.PRIMARY_VARIANT2,"#ffcc5845")
            .withUpdatedColor(ThemeColor.SECONDARY,"#ffed9c6e")
            .withUpdatedColor(ThemeColor.SECONDARY_VARIANT,"#ffd7724b")
            .withUpdatedColor(ThemeColor.BACKGROUND,"#ff232121")
            .withUpdatedColor(ThemeColor.SURFACE,"#ff1c1a1a")
            .withUpdatedColor(ThemeColor.SENT_MESSAGE,"#ff633627")
            .withUpdatedColor(ThemeColor.SENT_QUOTE,"#ff87402c");
        String dark=DefaultTheme.DARK.getThemeName();
        prefs.getCurrentThemeIds().getSet().invoke(Map.of(dark,theme.getThemeId()));
        prefs.getThemeOverrides().getSet().invoke(List.of(theme));
        ThemeManager.INSTANCE.applyTheme(dark);

        // Never persist the lab database key or accept an external path or key.
        byte[] key=new byte[32];
        new SecureRandom().nextBytes(key);
        Object[] init=CoreKt.chatMigrateInit(prefix.toString(),HexFormat.of().formatHex(key),"error");
        Arrays.fill(key,(byte)0);
        if (!(init[1] instanceof Long id) || id==0) throw new IOException("Cannot open test store");
        ctrl=id;
        desktop.setChatCtrl(ctrl);
        model.getChatDbEncrypted().setValue(true);
        model.getChatDbStatus().setValue(DBMigrationResult.OK.INSTANCE);
        Lab.<Unit>await(c->desktop.apiSetAppFilePaths(Files_desktopKt.getAppFilesDir().toString(),
            Files_desktopKt.getCoreTmpDir().toString(),Files_desktopKt.getWallpapersDir().getParent(),
            Files_desktopKt.getRemoteHostsDir().toString(),ctrl,c));
        result(command("/_create user {\"profile\":{\"displayName\":\""+NAME+"\",\"fullName\":\"\"},"
                     +"\"userChatRelay\":false,\"clientService\":false,\"pastTimestamp\":false}"));
        User owner=await(c->desktop.apiGetActiveUser(null,null,c));
        if (owner==null || !owner.getLocalDisplayName().equals(NAME)) throw new IOException("Unexpected identity");
        user=owner.getUserId();
        Lab.<Unit>await(c->desktop.startChat(owner,c));
        CR.GroupCreated created=(CR.GroupCreated)result(command("/_group "+user+" {\"displayName\":\""+ROOM+"\",\"fullName\":\"\"}"));
        group=created.getGroupInfo().getGroupId();
        List<Chat> chats=await(c->desktop.apiGetChats(null,c));
        SwingUtilities.invokeAndWait(()->model.getChatsContext().updateChats(chats,null));
        Lab.<Unit>await(c->ChatListNavLinkViewKt.openGroupChat(null,group,c));
        if (!active()) throw new IOException("Test session unavailable");
    }

    static boolean active() {
        User current=model.getCurrentUser().getValue();
        return current!=null && current.getUserId()==user && Objects.equals(ctrl, desktop.getChatCtrl())
            && Boolean.TRUE.equals(model.getChatRunning().getValue())
            && model.getCurrentRemoteHost().getValue()==null
            && !Boolean.TRUE.equals(model.getShowAuthScreen().getValue())
            && !Boolean.TRUE.equals(desktop.getAppPrefs().getPerformLA().getGet().invoke());
    }

    static void shutdown() {
        if(ctrl!=0 && desktop!=null && Objects.equals(ctrl,desktop.getChatCtrl())) {
            command("/_stop");
            desktop.setChatCtrl(null);
            CoreKt.chatCloseStore(ctrl);
            ctrl=0;
        }
    }
}
