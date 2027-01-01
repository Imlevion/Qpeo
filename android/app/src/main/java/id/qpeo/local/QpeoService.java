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

    @Override public IBinder onBind(Intent i) { return null; }
    @Override public int onStartCommand(Intent intent, int flags, int id) {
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
                while (!stopping && adapter.callAttr("running").toBoolean()) Thread.sleep(500);
            } catch (Exception ex) {
                error = "Qpeo foreground service interrupted. " + ex.getClass().getSimpleName();
                health.edit().putString("last_event",System.currentTimeMillis()+" "+error).apply();
            } finally {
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
