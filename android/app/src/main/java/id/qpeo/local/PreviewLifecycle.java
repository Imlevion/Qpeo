package id.qpeo.local;

/** Visible activity lifecycle and generation guard, independent of Android APIs. */
final class PreviewLifecycle {
    private boolean visible, destroyed;
    private long generation;
    void start() { if (!destroyed && !visible) { visible = true; generation++; } }
    void stop() { if (visible) { visible = false; generation++; } }
    void destroy() { stop(); destroyed = true; }
    boolean visible() { return visible && !destroyed; }
    long token() { return generation; }
    boolean accepts(long token) { return visible() && token == generation; }
    /** A transient missing frame may show the prior frame, but never as live. */
    static String frameState(String phase, boolean live, boolean hasImage) {
        if ("closed".equals(phase)) return "closed";
        if ("ready".equals(phase) && hasImage) return live ? "live" : "render";
        return "waiting";
    }
}
