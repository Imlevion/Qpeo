package id.qpeo.local;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.*;
import android.graphics.Color;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.Python;
import java.io.*;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

public class MainActivity extends Activity {
    private WebView view;
    private TextView status;
    private Button launch, export;
    private String loaded;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private static final int EXPORT = 2;
    private final Runnable refresh = new Runnable() {
        public void run() {
            String endpoint = QpeoService.url;
            if (endpoint != null && !endpoint.equals(loaded)) {
                loaded = endpoint; status.setVisibility(android.view.View.GONE);
                launch.setVisibility(android.view.View.GONE); view.setVisibility(android.view.View.VISIBLE);
                view.loadUrl(endpoint);
            } else if (endpoint == null && !QpeoService.started) {
                loaded = null; view.setVisibility(android.view.View.GONE); status.setVisibility(android.view.View.VISIBLE);
                launch.setVisibility(android.view.View.VISIBLE);
                status.setText(QpeoService.error == null ? "Qpeo lokal siap dibuka." : QpeoService.error);
            }
            export.setEnabled(endpoint != null);
            ui.postDelayed(this, 500);
        }
    };
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL); root.setBackgroundColor(Color.rgb(16,26,34));
        export = new Button(this); export.setText("Ekspor proyek ZIP"); export.setAllCaps(false); export.setEnabled(false);
        export.setOnClickListener(v -> {
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip").putExtra(Intent.EXTRA_TITLE,"qpeo-project.zip");
            startActivityForResult(i, EXPORT);
        });
        root.addView(export);
        status = new TextView(this); status.setTextColor(Color.WHITE); status.setPadding(24,24,24,24); status.setText("Membuka Qpeo lokal…"); root.addView(status);
        launch = new Button(this); launch.setText("Buka Qpeo"); launch.setOnClickListener(v -> startRuntime()); launch.setVisibility(android.view.View.GONE); root.addView(launch);
        view = new WebView(this); view.setVisibility(android.view.View.GONE);
        WebSettings settings = view.getSettings(); settings.setJavaScriptEnabled(true); settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false); settings.setAllowContentAccess(false); settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        view.setWebChromeClient(new WebChromeClient());
        view.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) {
                return navigate(r.getUrl());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView w, String u) { return navigate(Uri.parse(u)); }
        });
        root.addView(view,new LinearLayout.LayoutParams(-1,0,1)); setContentView(root);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},1);
        startRuntime();
    }
    private void startRuntime() {
        if (QpeoService.started) return;
        status.setText("Membuka Qpeo lokal…"); launch.setVisibility(android.view.View.GONE);
        startForegroundService(new Intent(this,QpeoService.class));
    }
    private boolean navigate(Uri u) {
        if (loaded != null && u.toString().equals(loaded)) return false;
        boolean claude = "https".equals(u.getScheme()) && "claude.ai".equals(u.getHost()) && u.getPort() == -1;
        boolean preview = "http".equals(u.getScheme()) && "127.0.0.1".equals(u.getHost()) &&
            u.getPort() > 0 && u.getPath()!=null && u.getPath().matches("/[A-Za-z0-9_-]{30,80}/index\\.html") && u.getFragment()==null;
        if (claude || preview) {
            try { startActivity(new Intent(Intent.ACTION_VIEW,u).addCategory(Intent.CATEGORY_BROWSABLE)); }
            catch (ActivityNotFoundException ex) { Toast.makeText(this,"Browser tidak tersedia",Toast.LENGTH_LONG).show(); }
        }
        return true;
    }
    @Override protected void onResume() { super.onResume(); ui.removeCallbacks(refresh); ui.post(refresh); }
    @Override protected void onPause() { ui.removeCallbacks(refresh); super.onPause(); }
    @Override protected void onDestroy() { ui.removeCallbacks(refresh); view.destroy(); io.shutdown(); super.onDestroy(); }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request,result,data);
        if (request!=EXPORT || result!=RESULT_OK || data==null || data.getData()==null) return;
        Uri target=data.getData();
        io.execute(() -> {
            File zip = null;
            try {
                zip = new File(Python.getInstance().getModule("qpeo_android").callAttr("export_project").toString());
                try (InputStream input = new FileInputStream(zip); OutputStream output = getContentResolver().openOutputStream(target,"wt")) {
                    if (output==null) throw new IOException("Destination unavailable");
                    byte[] buffer=new byte[65536]; int count;
                    while ((count=input.read(buffer))!=-1) output.write(buffer,0,count);
                }
                runOnUiThread(() -> Toast.makeText(this,"Proyek diekspor",Toast.LENGTH_LONG).show());
            } catch (Exception ex) {
                runOnUiThread(() -> Toast.makeText(this,"Simpan proyek terlebih dahulu atau pilih lokasi lain.",Toast.LENGTH_LONG).show());
            } finally { if (zip!=null) zip.delete(); }
        });
    }
}
