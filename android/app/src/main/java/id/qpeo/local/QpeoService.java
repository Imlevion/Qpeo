package id.qpeo.local;

import android.app.*;
import android.content.*;
import android.os.*;
import com.chaquo.python.Python;
import com.chaquo.python.PyObject;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

public class QpeoService extends Service {
    static volatile String url, error;
    static volatile boolean started;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile boolean stopping;
    private PyObject adapter;
    private static final int NOTICE = 10;

    private static final int PAIR_NOTICE = 11;
    private static final String PAIR = "id.qpeo.local.PAIR_DECISION";
    private final java.util.concurrent.atomic.AtomicReference<Intent> decision =
            new java.util.concurrent.atomic.AtomicReference<>();
    private volatile String shown = "";

    private Notification.Action pairingAction(String nonce, boolean allow) {
        Intent i = new Intent(this, QpeoService.class).setAction(PAIR)
                .setData(android.net.Uri.parse("qpeo-pair://decision/"+nonce+"/"+(allow?"yes":"no")))
                .putExtra("nonce",nonce).putExtra("allow",allow);
        PendingIntent pi = PendingIntent.getService(this, 2, i,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_ONE_SHOT);
        Notification.Action.Builder b = new Notification.Action.Builder(null,allow?"Izinkan":"Tolak",pi);
        if (Build.VERSION.SDK_INT >= 31) b.setAuthenticationRequired(true);
        return b.build();
    }
    private String requestId="", providerId="";
    private void syncPairing(NotificationManager nm, PendingIntent open) throws Exception {
        Intent tap=decision.getAndSet(null);
        if (tap!=null && !shown.isEmpty() && shown.equals(tap.getStringExtra("nonce"))) {
            if (!getSystemService(KeyguardManager.class).isDeviceLocked() && !stopping)
                adapter.callAttr("decide_pairing",providerId,requestId,tap.getBooleanExtra("allow",false));
            shown=""; nm.cancel(PAIR_NOTICE);
        }
        String raw=adapter.callAttr("pairing_notice").toString();
        if ("busy".equals(raw)) return;
        if (raw.isEmpty() || stopping || !nm.areNotificationsEnabled()) {
            if (!shown.isEmpty()) { shown=""; nm.cancel(PAIR_NOTICE); }
            return;
        }
        org.json.JSONObject req=new org.json.JSONObject(raw);
        if (!shown.isEmpty() && requestId.equals(req.getString("id"))) return;
        requestId=req.getString("id"); providerId=req.getString("provider_id");
        String nonce=java.util.UUID.randomUUID().toString();
        Notification note=new Notification.Builder(this,"pairing")
                .setSmallIcon(R.drawable.ic_qpeo_status)
                .setContentTitle("Hubungkan "+req.getString("provider")+" ke Qpeo?")
                .setContentText("Cocokkan kode "+req.getString("code")+" sebelum mengizinkan.")
                .setVisibility(Notification.VISIBILITY_SECRET).setTimeoutAfter(req.getLong("ttl"))
                .setContentIntent(open).setOngoing(true)
                .addAction(pairingAction(nonce,false)).addAction(pairingAction(nonce,true)).build();
        nm.notify(PAIR_NOTICE,note);
        shown=nonce;
    }

    @Override public IBinder onBind(Intent i) { return null; }
    @Override public int onStartCommand(Intent intent, int flags, int id) {
        if (intent!=null && PAIR.equals(intent.getAction())) {
            if (started && !stopping && !shown.isEmpty() && shown.equals(intent.getStringExtra("nonce")))
                decision.compareAndSet(null,intent);
            if (!started) stopSelf(id);
            return START_NOT_STICKY;
        }
        if ("STOP".equals(intent == null ? "" : intent.getAction())) {
            halt(); return START_NOT_STICKY;
        }
        if (started) return START_NOT_STICKY;
        started = true; url = null; error = null;
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("runtime", "Qpeo local", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent stop = PendingIntent.getService(this, 1, new Intent(this, QpeoService.class).setAction("STOP"), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification notification = new Notification.Builder(this, "runtime")
                .setSmallIcon(R.drawable.ic_qpeo_status)
                .setContentTitle("Qpeo is running")
                .setContentText("Local workspace • tap to open")
                .setContentIntent(open).setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "Stop", stop).build()).build();
        startForeground(NOTICE, notification);
        worker.execute(() -> {
            SharedPreferences health=getSharedPreferences("qpeo_service_health",MODE_PRIVATE);
            long last=health.getLong("started_at",0);
            if(last!=0) health.edit().putString("last_event","Unclean shutdown after service start "+last).apply();
            health.edit().putLong("started_at",System.currentTimeMillis()).commit();
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                adapter = Python.getInstance().getModule("qpeo_android");
                if (stopping) return;
                String tunnel = new File(getApplicationInfo().nativeLibraryDir, "libqpeorelay.so").getAbsolutePath();
                url = adapter.callAttr("start", getFilesDir()+"/home", getCacheDir().getAbsolutePath(), tunnel, getApplicationContext()).toString();
                try {
                    nm.createNotificationChannel(new NotificationChannel("pairing","Persetujuan MCP",NotificationManager.IMPORTANCE_HIGH));
                } catch (RuntimeException ignored) { /* In-app consent remains available. */ }
                while (!stopping && adapter.callAttr("running").toBoolean()) {
                    try { syncPairing(nm,open); }
                    catch (Exception ignored) { /* A notification failure must not stop MCP. */ }
                    Thread.sleep(500);
                }
            } catch (Exception ex) {
                error = "Qpeo foreground service interrupted. " + ex.getClass().getSimpleName();
                health.edit().putString("last_event",System.currentTimeMillis()+" "+error).apply();
            } finally {
                shown=""; decision.set(null);
                try { nm.cancel(PAIR_NOTICE); } catch (RuntimeException ignored) {}
                if (adapter != null) try { adapter.callAttr("stop_and_wait"); } catch (Exception ignored) {}
                health.edit().remove("started_at").commit();
                url = null;
                new Handler(Looper.getMainLooper()).post(this::stopSelf);
            }
        });
        return START_NOT_STICKY;
    }
    private void halt() { stopping = true; url = null; }
    @Override public void onTimeout(int startId, int fgsType) {
        getSharedPreferences("qpeo_service_health",MODE_PRIVATE).edit()
            .putString("last_event",System.currentTimeMillis()+" Android foreground service timeout").apply();
        halt();stopSelf();
    }
    @Override public void onDestroy() {
        stopping = true;
        RenderOverlay.dismiss();
        worker.shutdown();
        started = false; url = null;
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
