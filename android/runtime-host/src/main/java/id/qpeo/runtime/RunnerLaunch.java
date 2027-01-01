package id.qpeo.runtime;
import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;

final class RunnerLaunch {
    static Path base(Context c){return c.getFilesDir().toPath().resolve("linux");}
    static boolean installed(Context c){return Files.isDirectory(base(c).resolve("rootfs"),LinkOption.NOFOLLOW_LINKS);}
    static boolean binaries(Context c){
        File nativeDir=new File(c.getApplicationInfo().nativeLibraryDir);
        return new File(nativeDir,"libqpeoproot.so").canExecute()&&new File(nativeDir,"libqpeoproot-loader.so").canExecute();
    }
    static Path graphicsDir(Context c)throws IOException{
        Path p=c.getCacheDir().toPath().resolve("g");
        if(Files.exists(p,LinkOption.NOFOLLOW_LINKS)&&(!Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(p)))throw new IOException("Invalid graphics directory");
        Files.createDirectories(p);return p;
    }
    static boolean graphicsAvailable(Context c){return new File(c.getApplicationInfo().nativeLibraryDir,"libqpeovirgl.so").canExecute();}
    static Process startGraphics(Context c)throws IOException{
        if(!graphicsAvailable(c))throw new IOException("VirGL server not installed");
        Path socket=graphicsDir(c).resolve(".virgl_test");Files.deleteIfExists(socket);
        ProcessBuilder pb=new ProcessBuilder(new File(c.getApplicationInfo().nativeLibraryDir,"libqpeovirgl.so").getAbsolutePath(),
            "--no-fork","--use-egl-surfaceless","--use-gles","--socket-path",socket.toString());
        pb.redirectErrorStream(true);pb.directory(c.getCacheDir());
        return pb.start();
    }
    // Never follow links from the Linux guest when refreshing packaged tools.
    private static void tools(Context c,String asset,Path dst)throws IOException{
        String[] entries=c.getAssets().list(asset);
        if(entries==null||entries.length==0)throw new IOException("Missing tool directory");
        for(String name:entries){
            if(name.isEmpty()||name.equals(".")||name.equals("..")||name.contains("/"))throw new IOException("Invalid tool path");
            Path path=dst.resolve(name);
            String child=asset+"/"+name;
            String[] children=c.getAssets().list(child);
            if(children!=null&&children.length>0){
                if(!Files.exists(path,LinkOption.NOFOLLOW_LINKS))Files.createDirectory(path);
                if(!Files.isDirectory(path,LinkOption.NOFOLLOW_LINKS))throw new IOException("Invalid tool directory");
                tools(c,child,path);
            }else{
                Path temp=Files.createTempFile(dst,"install-",".tmp");
                try{
                    try(InputStream in=c.getAssets().open(child)){Files.copy(in,temp,StandardCopyOption.REPLACE_EXISTING);}
                    if(asset.endsWith("/bin")&&!temp.toFile().setExecutable(true,true))throw new IOException("Cannot mark tool executable");
                    Files.move(temp,path,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                }finally{Files.deleteIfExists(temp);}
            }
        }
    }
    static Process start(Context c)throws Exception{
        if(!installed(c)||!binaries(c))throw new IOException("Verified Linux image or packaged native loader missing.");
        Path root=base(c).resolve("rootfs");
        Path opt=root.resolve("opt"),dir=opt.resolve("qpeo");
        for(Path p:new Path[]{opt,dir}){
            if(Files.exists(p,LinkOption.NOFOLLOW_LINKS)){if(Files.isSymbolicLink(p)||!Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS))throw new IOException("Invalid guest directory");}
            else Files.createDirectory(p);
        }
        tools(c,"tools",dir);
        Path code=dir.resolve("companion.py"),tmp=Files.createTempFile(dir,"companion-",".py");
        try(InputStream in=c.getAssets().open("companion.py")){Files.copy(in,tmp,StandardCopyOption.REPLACE_EXISTING);}
        Files.move(tmp,code,StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
        String nativeDir=c.getApplicationInfo().nativeLibraryDir;
        // Only explicit device bindings; no shared Android storage, Qpeo directory, or host root bind.
        List<String> args=new ArrayList<>(Arrays.asList(nativeDir+"/libqpeoproot.so","--kill-on-exit","--link2symlink","--sysvipc","-0","-r",root.toString(),"-w","/root",
            "-b","/dev/null","-b","/dev/zero","-b","/dev/random","-b","/dev/urandom","-b","/proc",
            "/usr/bin/python3","-u","/opt/qpeo/companion.py","--root","/root/.qpeo-companion","--stop-on-stdin"));
        boolean gpu=graphicsAvailable(c);
        if(gpu){
            // Stock Mesa vtest clients use /tmp/.virgl_test. Bind a private
            // runtime-owned temporary directory (not Android shared storage).
            Files.deleteIfExists(graphicsDir(c).resolve(".virgl_test"));
            int command=args.indexOf("/usr/bin/python3");
            args.add(command,"-b");args.add(command+1,graphicsDir(c)+":/tmp");
        }
        ProcessBuilder pb=new ProcessBuilder(args);pb.directory(c.getFilesDir());pb.redirectErrorStream(true);
        Map<String,String> env=pb.environment();env.clear();
        env.put("PROOT_LOADER",nativeDir+"/libqpeoproot-loader.so");
        env.put("PROOT_TMP_DIR",c.getCacheDir().getAbsolutePath());
        env.put("HOME","/root");env.put("PATH","/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin");
        if(gpu)env.put("QPEO_VIRGL_SOCKET","/tmp/.virgl_test");
        env.put("LANG","C.UTF-8");env.put("TMPDIR","/tmp");
        return pb.start();
    }
}
