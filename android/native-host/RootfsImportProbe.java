package id.qpeo.runtime;
import java.nio.file.*;
import java.util.zip.GZIPInputStream;
import org.apache.commons.compress.archivers.tar.*;
/** Run the identical Android importer against the full distro image on CI. */
public final class RootfsImportProbe {
    public static void main(String[] args)throws Exception{
        Path archive=Paths.get(args[0]),parent=Paths.get(args[1]);
        RootfsInstaller.extract(Files.newInputStream(archive),parent,args[2]);
        Path interpreter=parent.resolve("rootfs/usr/bin/python3");
        if(!Files.isSymbolicLink(interpreter)||!Files.isExecutable(interpreter))
            throw new IllegalStateException("Imported guest interpreter is not executable");
        // Check every hardlink in the real image, not just a synthetic fixture.
        Path root=parent.toRealPath().resolve("rootfs");
        int aliases=0;
        try(TarArchiveInputStream tar=new TarArchiveInputStream(new GZIPInputStream(Files.newInputStream(archive)))){
            TarArchiveEntry entry;
            while((entry=tar.getNextTarEntry())!=null)if(entry.isLink()){
                Path alias=root.resolve(entry.getName()).normalize(),target=root.resolve(entry.getLinkName()).normalize();
                if(!Files.isSymbolicLink(alias)||Files.readSymbolicLink(alias).isAbsolute()
                        ||!alias.getParent().resolve(Files.readSymbolicLink(alias)).normalize().equals(target)
                        ||!Files.isRegularFile(target,LinkOption.NOFOLLOW_LINKS))
                    throw new IllegalStateException("Invalid Android-compatible alias: "+entry.getName());
                aliases++;
            }
        }
        if(aliases==0)throw new IllegalStateException("Expected hardlinks in distributed rootfs");
        System.out.println("All "+aliases+" archive hardlinks translated to verified relative symlinks: PASS");
        System.out.println("Actual Debian ARM64 archive imported through Qpeo Java installer: PASS");
    }
}
