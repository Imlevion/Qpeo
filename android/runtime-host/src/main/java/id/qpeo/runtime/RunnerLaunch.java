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
    static Process start(Context c)throws Exception{
        if(!installed(c)||!binaries(c))throw new IOException("Verified Linux image or packaged native loader missing.");
        Path root=base(c).resolve("rootfs");
        Path opt=root.resolve("opt"),dir=opt.resolve("qpeo");
        for(Path p:new Path[]{opt,dir}){
            if(Files.exists(p,LinkOption.NOFOLLOW_LINKS)){if(Files.isSymbolicLink(p)||!Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS))throw new IOException("Invalid guest directory");}
            else Files.createDirectory(p);
        }
        Path code=dir.resolve("companion.py"),tmp=Files.createTempFile(dir,"companion-",".py");
        try(InputStream in=c.getAssets().open("companion.py")){Files.copy(in,tmp,StandardCopyOption.REPLACE_EXISTING);}
        Files.move(tmp,code,StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
        String nativeDir=c.getApplicationInfo().nativeLibraryDir;
        // Only explicit device bindings; no shared Android storage, Qpeo directory, or host root bind.
        List<String> args=Arrays.asList(nativeDir+"/libqpeoproot.so","--kill-on-exit","--link2symlink","--sysvipc","-0","-r",root.toString(),"-w","/root",
            "-b","/dev/null","-b","/dev/zero","-b","/dev/random","-b","/dev/urandom","-b","/proc",
            "/usr/bin/python3","-u","/opt/qpeo/companion.py","--root","/root/.qpeo-companion","--stop-on-stdin");
        ProcessBuilder pb=new ProcessBuilder(args);pb.directory(c.getFilesDir());pb.redirectErrorStream(true);
        Map<String,String> env=pb.environment();env.clear();
        env.put("PROOT_LOADER",nativeDir+"/libqpeoproot-loader.so");
        env.put("PROOT_TMP_DIR",c.getCacheDir().getAbsolutePath());
        env.put("HOME","/root");env.put("PATH","/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin");
        env.put("LANG","C.UTF-8");env.put("TMPDIR","/tmp");
        return pb.start();
    }
}
