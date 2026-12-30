package id.qpeo.runtime;

import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermission;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.GZIPInputStream;
import org.apache.commons.compress.archivers.tar.*;

/** Installer for a user-authorized, hash-pinned rootfs. No device files or setuid bits are imported. */
public final class RootfsInstaller {
    static final long MAX_ARCHIVE=2L*1024*1024*1024, MAX_EXPANDED=5L*1024*1024*1024;
    static final int MAX_ENTRIES=250000;
    private static Path path(Path root,String raw)throws IOException {
        while(raw.startsWith("./"))raw=raw.substring(2);
        if(raw.equals(".")||raw.isEmpty())return root;
        if(raw.startsWith("/")||raw.contains("\\")||raw.indexOf('\0')>=0||raw.length()>4096)throw new IOException("Unsafe archive path");
        for(String p:raw.split("/"))if(p.equals("..")||p.equals("."))throw new IOException("Unsafe archive path");
        Path target=root.resolve(raw).normalize();
        if(!target.startsWith(root))throw new IOException("Archive path escaped");
        return target;
    }
    private static void mkdir(Path root,Path p)throws IOException{
        if(p==null||p.equals(root))return;
        mkdir(root,p.getParent());
        if(Files.exists(p,LinkOption.NOFOLLOW_LINKS)){
            if(Files.isSymbolicLink(p)||!Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS))throw new IOException("Unsafe archive directory");
        }else Files.createDirectory(p);
    }
    private static void permissions(Path p,int mode)throws IOException{
        // Only the 9 ordinary permission bits; deliberately discard setuid/setgid/sticky.
        Set<PosixFilePermission> perms=EnumSet.noneOf(PosixFilePermission.class);
        PosixFilePermission[] order=PosixFilePermission.values();
        for(int i=0;i<9;i++)if((mode&(1<<(8-i)))!=0)perms.add(order[i]);
        Files.setPosixFilePermissions(p,perms);
    }
    static String hex(byte[] v){StringBuilder s=new StringBuilder();for(byte b:v)s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();}
    private static final class Link {
        final Path path;final String target;final boolean symbolic;
        Link(Path p,String t,boolean s){path=p;target=t;symbolic=s;}
    }
    public static void extract(InputStream input,Path parent,String expected)throws Exception{
        if(expected==null||!expected.matches("[a-fA-F0-9]{64}"))throw new IOException("Supply the trusted SHA-256 checksum");
        Files.createDirectories(parent);parent=parent.toRealPath();
        Path destination=parent.resolve("rootfs");
        if(Files.exists(destination,LinkOption.NOFOLLOW_LINKS))throw new IOException("Linux environment already installed");
        Path stage=Files.createTempDirectory(parent,"rootfs-stage-"),archive=Files.createTempFile(parent,"rootfs-payload-",".tar.gz");
        boolean committed=false;
        String phase="Read and verify archive",entry="";
        Exception failure=null;
        try{
            MessageDigest sha=MessageDigest.getInstance("SHA-256");long size=0;
            try(InputStream in=input;OutputStream out=Files.newOutputStream(archive)){
                byte[] b=new byte[65536];int n;
                while((n=in.read(b))!=-1){size+=n;if(size>MAX_ARCHIVE)throw new IOException("Compressed image too large");sha.update(b,0,n);out.write(b,0,n);}
            }
            if(!hex(sha.digest()).equalsIgnoreCase(expected))throw new IOException("Rootfs SHA-256 mismatch");
            phase="Extract archive";
            List<Link> links=new ArrayList<>();Map<Path,Integer> dirs=new LinkedHashMap<>();Set<Path> names=new HashSet<>();
            long expanded=0;int count=0;
            try(TarArchiveInputStream tar=new TarArchiveInputStream(new GZIPInputStream(Files.newInputStream(archive)))){
                TarArchiveEntry e;
                while((e=tar.getNextTarEntry())!=null){
                    entry=e.getName();
                    if(++count>MAX_ENTRIES)throw new IOException("Too many archive entries");
                    Path target=path(stage,e.getName());
                    if(target.equals(stage)){if(!e.isDirectory())throw new IOException("Invalid root record");continue;}
                    if(!names.add(target))throw new IOException("Duplicate archive path");
                    mkdir(stage,target.getParent());
                    if(e.isBlockDevice()||e.isCharacterDevice()||e.isFIFO())throw new IOException("Special files are not allowed");
                    if(e.isDirectory()){mkdir(stage,target);dirs.put(target,e.getMode());}
                    else if(e.isSymbolicLink()||e.isLink()){
                        String t=e.getLinkName();if(t==null||t.isEmpty()||t.indexOf('\0')>=0||t.length()>4096)throw new IOException("Invalid link");
                        links.add(new Link(target,t,e.isSymbolicLink()));
                    }else if(e.isFile()){
                        long n=e.getSize();if(n<0||expanded>MAX_EXPANDED-n)throw new IOException("Expanded image too large");expanded+=n;
                        try(OutputStream out=Files.newOutputStream(target,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){
                            byte[] b=new byte[65536];long remaining=n;
                            while(remaining>0){int k=tar.read(b,0,(int)Math.min(remaining,b.length));if(k<0)throw new EOFException("Truncated rootfs");out.write(b,0,k);remaining-=k;}
                        }
                        permissions(target,e.getMode());
                    }else throw new IOException("Special files are not allowed");
                }
            }
            // Android SELinux neverallows hardlink creation for ordinary apps.
            // Use PRoot-compatible relative symlinks to verified regular files.
            // Do not follow or create links outside the staging tree.
            phase="Translate archive hardlinks";
            for(Link l:links)if(!l.symbolic){
                entry=stage.relativize(l.path).toString();
                Path t=path(stage,l.target);if(!Files.isRegularFile(t,LinkOption.NOFOLLOW_LINKS)||!t.toRealPath().startsWith(stage))throw new IOException("Unsafe hardlink");
                Files.createSymbolicLink(l.path,l.path.getParent().relativize(t));
            }
            // Symlinks are deliberately last: never traverse a guest link from the host extractor.
            phase="Create archive symlinks";
            for(Link l:links)if(l.symbolic){entry=stage.relativize(l.path).toString();Files.createSymbolicLink(l.path,Paths.get(l.target));}
            phase="Apply directory permissions";
            for(Map.Entry<Path,Integer> d:dirs.entrySet()){entry=stage.relativize(d.getKey()).toString();permissions(d.getKey(),d.getValue()|0700);}
            // The guest's /usr/bin/python3 may be a link; require a regular versioned interpreter.
            phase="Validate native interpreter";entry="";
            Path usr=stage.resolve("usr/bin");
            if(Files.isSymbolicLink(stage.resolve("usr"))||Files.isSymbolicLink(usr)||!Files.isDirectory(usr,LinkOption.NOFOLLOW_LINKS))throw new IOException("Invalid Linux image");
            try(DirectoryStream<Path> probes=Files.newDirectoryStream(usr,"python3.*")){
                boolean python=false;for(Path p:probes)if(p.getFileName().toString().matches("python3\\.[0-9]+")&&Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS))python=true;
                if(!python)throw new IOException("Rootfs missing native Python");
            }
            phase="Commit verified rootfs";entry="";
            Files.move(stage,destination,StandardCopyOption.ATOMIC_MOVE);committed=true;
        }catch(Exception e){
            failure=new IOException(phase+(entry.isEmpty()?"":" ["+entry+"]")+": "+e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),e);
            throw failure;
        }finally{
            // Preserve the actual import failure rather than replacing it with
            // a cleanup exception (for example if a device runs out of space).
            try{Files.deleteIfExists(archive);}catch(IOException e){if(failure!=null)failure.addSuppressed(e);else throw e;}
            finally{if(!committed)try{delete(stage);}catch(IOException e){if(failure!=null)failure.addSuppressed(e);else throw e;}}
        }
    }
    static void delete(Path p)throws IOException {
        if(Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS)){try(DirectoryStream<Path> d=Files.newDirectoryStream(p)){for(Path c:d)delete(c);}}
        Files.deleteIfExists(p);
    }
}
