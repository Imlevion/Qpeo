package id.qpeo.runtime;
import java.nio.file.*;
/** Run the identical Android importer against the full distro image on CI. */
public final class RootfsImportProbe {
    public static void main(String[] args)throws Exception{
        Path archive=Paths.get(args[0]),parent=Paths.get(args[1]);
        RootfsInstaller.extract(Files.newInputStream(archive),parent,args[2]);
        Path interpreter=parent.resolve("rootfs/usr/bin/python3");
        if(!Files.isSymbolicLink(interpreter)||!Files.isExecutable(interpreter))
            throw new IllegalStateException("Imported guest interpreter is not executable");
        System.out.println("Actual Debian ARM64 archive imported through Qpeo Java installer: PASS");
    }
}
