package id.qpeo.local;
public final class PreviewLifecycleTest {
    private static void require(boolean v) { if (!v) throw new AssertionError(); }
    public static void main(String[] args) {
        PreviewLifecycle p = new PreviewLifecycle();
        require(!p.visible());
        p.start(); long normal = p.token(); require(p.accepts(normal));
        // onPause / PiP transition doesn't stop observation.
        require(p.accepts(normal));
        p.stop(); require(!p.accepts(normal));
        p.start(); long next = p.token(); require(p.accepts(next) && !p.accepts(normal));
        p.destroy(); p.start(); require(!p.visible() && !p.accepts(next));
        require(PreviewLifecycle.frameState("ready",true,true).equals("live"));
        require(PreviewLifecycle.frameState("ready",false,true).equals("render"));
        require(PreviewLifecycle.frameState("ready",true,false).equals("waiting"));
        require(PreviewLifecycle.frameState("waiting",true,true).equals("waiting"));
        require(PreviewLifecycle.frameState("closed",true,true).equals("closed"));
        System.out.println("Preview lifecycle: PASS (visible pause, stop/resume generations, destruction, fresh/lost/closed frame)");
    }
}
