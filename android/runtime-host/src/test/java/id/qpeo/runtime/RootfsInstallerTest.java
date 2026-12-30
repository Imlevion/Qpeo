package id.qpeo.runtime;
import org.junit.Test;
import static org.junit.Assert.*;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.zip.GZIPOutputStream;
import org.apache.commons.compress.archivers.tar.*;

public class RootfsInstallerTest {
    static void file(TarArchiveOutputStream t,String name,byte[] data)throws Exception{
        TarArchiveEntry e=new TarArchiveEntry(name);e.setSize(data.length);e.setMode(04755);t.putArchiveEntry(e);t.write(data);t.closeArchiveEntry();
    }
    static byte[] image(String bad)throws Exception{
        ByteArrayOutputStream b=new ByteArrayOutputStream();
        try(TarArchiveOutputStream t=new TarArchiveOutputStream(new GZIPOutputStream(b))){
            file(t,"usr/bin/python3.11",new byte[]{1,2,3});
            TarArchiveEntry link=new TarArchiveEntry("usr/bin/python3",TarConstants.LF_SYMLINK);link.setLinkName("python3.11");t.putArchiveEntry(link);t.closeArchiveEntry();
            TarArchiveEntry alias=new TarArchiveEntry("usr/bin/python-alias",TarConstants.LF_LINK);alias.setLinkName("usr/bin/python3.11");t.putArchiveEntry(alias);t.closeArchiveEntry();
            if("traversal".equals(bad))file(t,"../escaped",new byte[]{1});
            if("duplicate".equals(bad))file(t,"usr/bin/python3.11",new byte[]{9});
            if("symlink-parent".equals(bad))file(t,"usr/bin/python3/escaped",new byte[]{1});
            if("hardlink".equals(bad)){TarArchiveEntry e=new TarArchiveEntry("bad",TarConstants.LF_LINK);e.setLinkName("../outside");t.putArchiveEntry(e);t.closeArchiveEntry();}
        }return b.toByteArray();
    }
    static String sha(byte[] b)throws Exception{return RootfsInstaller.hex(MessageDigest.getInstance("SHA-256").digest(b));}
    @Test public void validAndTransactional()throws Exception{
        Path p=Files.createTempDirectory("qpeo-rootfs-test");try{
            byte[] img=image("");RootfsInstaller.extract(new ByteArrayInputStream(img),p,sha(img));
            Path root=p.resolve("rootfs");assertArrayEquals(new byte[]{1,2,3},Files.readAllBytes(root.resolve("usr/bin/python3.11")));
            assertTrue(Files.isSymbolicLink(root.resolve("usr/bin/python3")));
            assertTrue(Files.isExecutable(root.resolve("usr/bin/python3.11")));
            // Android permits symbolic links but denies native hardlink creation.
            Path alias=root.resolve("usr/bin/python-alias");
            assertTrue(Files.isSymbolicLink(alias));assertEquals(Paths.get("python3.11"),Files.readSymbolicLink(alias));
            assertArrayEquals(new byte[]{1,2,3},Files.readAllBytes(alias));
            try{RootfsInstaller.extract(new ByteArrayInputStream(img),p,sha(img));fail("overwrite");}catch(IOException ok){}
        }finally{RootfsInstaller.delete(p);}
    }
    @Test public void rejectsUntrustedArchives()throws Exception{
        for(String bad:new String[]{"traversal","duplicate","symlink-parent","hardlink","digest"}){
            Path p=Files.createTempDirectory("qpeo-rootfs-test");try{
                byte[] img=image(bad);
                try{RootfsInstaller.extract(new ByteArrayInputStream(img),p,bad.equals("digest")?"0".repeat(64):sha(img));fail(bad);}
                catch(IOException expected){assertFalse(Files.exists(p.resolve("rootfs")));assertFalse(Files.exists(p.resolve("escaped")));}
            }finally{RootfsInstaller.delete(p);}
        }
    }
}
