// SPDX-License-Identifier: AGPL-3.0-only
package vena.desktop;

import com.sun.jna.platform.win32.Crypt32Util;
import java.io.*;
import java.nio.channels.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;
import static java.nio.file.StandardOpenOption.*;
import static java.nio.file.LinkOption.NOFOLLOW_LINKS;

// One offline checkpoint before first use. No export of plaintext to disk,
// no automatic restore and no interaction with SimpleX database internals.
final class Backup {
    static final String FILE="Before-Vena.zip.dpapi";
    static final String LOCK="simplex.started";
    static final int LIMIT=48*1024*1024;
    private static final int NO_UI=1;
    static final List<String> REQUIRED=List.of("simplex_v1_agent.db","simplex_v1_chat.db","settings.properties");

    static Path real(Path p) throws IOException {
        if(!p.isAbsolute() || !p.normalize().equals(p) || !p.toRealPath().equals(p) || Files.isSymbolicLink(p))
            throw new IOException("Indirect path");
        return p;
    }
    static void requireProfile(Path source) throws IOException {
        real(source);
        for(String name:REQUIRED) {
            Path file=real(source.resolve(name));
            if(!Files.isRegularFile(file,NOFOLLOW_LINKS) || Files.size(file)==0) throw new IOException("Incomplete store");
        }
        if(!Files.isRegularFile(source.resolve(LOCK),NOFOLLOW_LINKS)) throw new IOException("No lock file");
    }
    static void prepare(Path source,Path state) throws Exception {
        requireProfile(source);
        Files.createDirectories(state);
        real(state);
        if(state.startsWith(source) || source.startsWith(state)) throw new IOException("Overlapping paths");
        try(FileChannel lock=FileChannel.open(real(source.resolve(LOCK)),READ,WRITE,NOFOLLOW_LINKS);
            FileLock acquired=lock.tryLock(0,1,false)){
            if(acquired==null) throw new FileAlreadyExistsException(LOCK);
            Path archive=state.resolve(FILE);
            if(Files.exists(archive,NOFOLLOW_LINKS)){
                if(!Files.isRegularFile(real(archive),NOFOLLOW_LINKS) || Files.size(archive)<100)
                    throw new IOException("Invalid checkpoint");
                return;
            }
            create(source,state,archive);
        }
    }
    private static List<Path> paths(Path source) throws IOException {
        List<Path> files=new ArrayList<>();
        try(var stream=Files.walk(source)){
            for(Path path:(Iterable<Path>)stream::iterator){
                real(path);
                if(Files.isDirectory(path,NOFOLLOW_LINKS))continue;
                if(!Files.isRegularFile(path,NOFOLLOW_LINKS))throw new IOException("Unsupported entry");
                if(path.equals(source.resolve(LOCK)))continue;
                files.add(path);
            }
        }
        return files.stream().sorted().toList();
    }
    private static String entry(Path root,Path p){return root.relativize(p).toString().replace('\\','/');}
    private static void create(Path source,Path state,Path target) throws Exception {
        var files=paths(source);
        long bytes=0;
        var zip=new ByteArrayOutputStream();
        try(ZipOutputStream out=new ZipOutputStream(zip)){
            for(Path file:files){
                if((bytes+=Files.size(file))>LIMIT)throw new IOException("Use a full offline export for a large store");
                out.putNextEntry(new ZipEntry(entry(source,file)));
                try(InputStream in=Files.newInputStream(file,NOFOLLOW_LINKS)){
                    if(in.transferTo(out)!=Files.size(file))throw new IOException("File changed");
                }
                out.closeEntry();
            }
        }
        byte[] plain=zip.toByteArray();
        byte[] protectedBytes;
        try {protectedBytes=Crypt32Util.cryptProtectData(plain,NO_UI);}
        finally {Arrays.fill(plain,(byte)0);}
        Path partial=Files.createTempFile(state,"checkpoint-",".tmp");
        try {
            try(FileChannel channel=FileChannel.open(partial,WRITE,NOFOLLOW_LINKS)){
                var buffer=java.nio.ByteBuffer.wrap(protectedBytes);
                while(buffer.hasRemaining())channel.write(buffer);
                channel.force(true);
            }
            byte[] verified=Crypt32Util.cryptUnprotectData(Files.readAllBytes(partial),NO_UI);
            try(ZipInputStream in=new ZipInputStream(new ByteArrayInputStream(verified))){
                for(Path file:files){
                    var item=in.getNextEntry();
                    if(item==null || !entry(source,file).equals(item.getName()))throw new IOException("Entry mismatch");
                    byte[] original=Files.readAllBytes(real(file)), copy=in.readAllBytes();
                    try {if(!MessageDigest.isEqual(original,copy))throw new IOException("Content mismatch");}
                    finally {Arrays.fill(original,(byte)0);Arrays.fill(copy,(byte)0);}
                }
                if(in.getNextEntry()!=null || !paths(source).equals(files))throw new IOException("Store changed");
            } finally {Arrays.fill(verified,(byte)0);}
            Files.move(partial,target);
        } finally {Files.deleteIfExists(partial);}
    }
}
