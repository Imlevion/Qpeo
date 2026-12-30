package id.qpeo.local;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.*;
import android.graphics.Color;
import android.graphics.Insets;
import android.provider.DocumentsContract;
import android.view.WindowInsets;
import org.json.JSONObject;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.Python;
import java.io.*;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

public class MainActivity extends Activity {
    private WebView view;
    private TextView status;
    private Button launch;
    private FrameLayout shell;
    private Opening opening;
    private boolean revealing;
    private long startingUntil;
    private final class Opening extends android.view.View {
        final android.graphics.Paint ink=new android.graphics.Paint(3);
        final android.graphics.Path drop=new android.graphics.Path();
        final long born=android.os.SystemClock.uptimeMillis();
        final int paper;
        Opening(){super(MainActivity.this);
            int h=java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY);
            paper=Color.parseColor(h>=19||h<5?"#171d3f":h>=17?"#ffdbc2":"#fff6dc");setBackgroundColor(paper);
            setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        }
        @Override protected void onDraw(android.graphics.Canvas c){
            super.onDraw(c);
            float w=getWidth(),h=getHeight(),u=Math.min(w,h);
            float t=(android.os.SystemClock.uptimeMillis()-born)/1000f;
            float k=Math.min(1,t/.66f),e=1-(1-k)*(1-k)*(1-k);
            float x=w*.5f,y=h*(.15f+.32f*e)+(float)Math.sin(t*3)*u*.009f;
            float r=u*.058f,stretch=1+.22f*(float)Math.sin(k*Math.PI);
            c.save();c.translate(x,y);c.scale(r,r*stretch);
            drop.reset();drop.moveTo(0,-1.55f);drop.cubicTo(-.23f,-.79f,-1.02f,-.18f,-1.02f,.39f);
            drop.cubicTo(-1.02f,1.05f,-.45f,1.31f,0,1.31f);drop.cubicTo(.45f,1.31f,1.02f,1.05f,1.02f,.39f);
            drop.cubicTo(1.02f,-.18f,.23f,-.79f,0,-1.55f);drop.close();
            ink.setShader(new android.graphics.LinearGradient(-.6f,-1f,.8f,1.25f,new int[]{0xffffe49a,0xffffbd25,0xffdf7820},null,android.graphics.Shader.TileMode.CLAMP));
            ink.setStyle(android.graphics.Paint.Style.FILL);c.drawPath(drop,ink);ink.setShader(null);
            ink.setColor(0xaffffff0);c.drawOval(-.65f,-.16f,-.36f,.53f,ink);c.restore();
            // Three ripples, phased smoothly with the falling drop. Geometry stays tiny on every screen.
            for(int i=0;i<3;i++){
                float q=(Math.max(0,t-.31f)*.67f+i/3f)%1f;
                ink.setStyle(android.graphics.Paint.Style.STROKE);ink.setStrokeWidth(Math.max(1,u*.003f));
                ink.setColor(Color.argb((int)(95*(1-q)*e),207,143,44));
                float a=u*(.05f+.19f*q),b=a*.25f,cy=h*.59f;
                c.drawOval(x-a,cy-b,x+a,cy+b,ink);
            }
            ink.setStyle(android.graphics.Paint.Style.FILL);
            if(isShown()&&!revealing)postInvalidateOnAnimation();
        }
    }
    private void revealOpening(){
        if(revealing||opening==null||opening.getVisibility()!=android.view.View.VISIBLE)return;
        revealing=true;
        opening.animate().alpha(0f).setDuration(360).setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator())
            .withEndAction(()->{opening.setVisibility(android.view.View.GONE);opening.setAlpha(1f);}).start();
    }
    private volatile String loaded;
    private String studioUrl() {
        String entry=loaded;
        return entry==null ? "" : Uri.parse(entry).buildUpon().fragment(null).path("/studio.html").build().toString();
    }
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private static final int EXPORT = 2, PICK_FOLDER = 3;
    private final Runnable refresh = new Runnable() {
        public void run() {
            String endpoint = QpeoService.url;
            if (endpoint != null && !endpoint.equals(loaded)) {
                loaded = endpoint; status.setVisibility(android.view.View.GONE);
                launch.setVisibility(android.view.View.GONE); view.setVisibility(android.view.View.VISIBLE);
                view.loadUrl(endpoint);
                ui.postDelayed(()->{if(endpoint.equals(loaded)&&!revealing)revealOpening();},14000);
            } else if (endpoint == null && !QpeoService.started && (QpeoService.error!=null||android.os.SystemClock.uptimeMillis()>=startingUntil)) {
                loaded = null; opening.setVisibility(android.view.View.GONE);view.setVisibility(android.view.View.GONE); status.setVisibility(android.view.View.VISIBLE);
                launch.setVisibility(android.view.View.VISIBLE);
                status.setText(QpeoService.error == null ? "Qpeo is ready." : QpeoService.error);
            }
            ui.postDelayed(this, loaded==null?60:750);
        }
    };
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        startingUntil=android.os.SystemClock.uptimeMillis()+4500;
        if(!QpeoService.started)startForegroundService(new Intent(this,QpeoService.class));
        FrameLayout root = new FrameLayout(this);shell=root; root.setBackgroundColor(Color.rgb(255,246,220));
        // SDK 35 edge-to-edge: keep interactive controls clear of system bars and cutouts.
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
            } else {
                v.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());
            }
            return insets;
        });
        LinearLayout failure=new LinearLayout(this);failure.setOrientation(LinearLayout.VERTICAL);failure.setGravity(android.view.Gravity.CENTER);
        status = new TextView(this);status.setTextColor(Color.rgb(27,26,28));status.setPadding(24,24,24,24);status.setTextSize(18);status.setGravity(android.view.Gravity.CENTER);
        status.setVisibility(android.view.View.GONE);failure.addView(status,new LinearLayout.LayoutParams(-1,-2));
        launch = new Button(this);launch.setText("Open Qpeo");launch.setOnClickListener(v -> startRuntime());launch.setVisibility(android.view.View.GONE);failure.addView(launch);
        root.addView(failure,new FrameLayout.LayoutParams(-1,-1));
        view = new WebView(this); view.setVisibility(android.view.View.GONE);
        WebSettings settings = view.getSettings(); settings.setJavaScriptEnabled(true); settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false); settings.setAllowContentAccess(false); settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        settings.setMediaPlaybackRequiresUserGesture(false);
        view.setBackgroundColor(Color.rgb(248,245,235));
        getWindow().getDecorView().setSystemUiVisibility(android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        view.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onJsAlert(WebView w,String url,String message,JsResult result){
                new AlertDialog.Builder(MainActivity.this,android.R.style.Theme_Material_Light_Dialog_Alert).setTitle("Qpeo").setMessage(message)
                    .setPositiveButton("OK",(d,i)->result.confirm()).setOnCancelListener(d->result.cancel()).show();return true;
            }
            @Override public boolean onJsConfirm(WebView w,String url,String message,JsResult result){
                new AlertDialog.Builder(MainActivity.this,android.R.style.Theme_Material_Light_Dialog_Alert).setTitle("Qpeo").setMessage(message)
                    .setPositiveButton("Continue",(d,i)->result.confirm()).setNegativeButton("Cancel",(d,i)->result.cancel())
                    .setOnCancelListener(d->result.cancel()).show();return true;
            }
        });
        view.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) {
                if (!r.isForMainFrame()) return !r.getUrl().toString().equals(studioUrl());
                return navigate(r.getUrl());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView w, WebResourceRequest r) {
                if (r.isForMainFrame() || !"GET".equals(r.getMethod()) || !r.getUrl().toString().equals(studioUrl())) return null;
                try {
                    java.util.Map<String,String> headers=new java.util.HashMap<>();
                    headers.put("Content-Security-Policy","default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'");
                    headers.put("Cache-Control","no-store");
                    return new WebResourceResponse("text/html","UTF-8",200,"OK",headers,getAssets().open("studio.html"));
                } catch(IOException ex) { return null; }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView w, String u) { return navigate(Uri.parse(u)); }
        });
        root.addView(view,new FrameLayout.LayoutParams(-1,-1));
        opening=new Opening();root.setBackgroundColor(opening.paper);root.addView(opening,new FrameLayout.LayoutParams(-1,-1));setContentView(root);root.requestApplyInsets();
        getWindow().setStatusBarColor(opening.paper);getWindow().setNavigationBarColor(opening.paper);
        if(opening.paper==Color.parseColor("#171d3f"))getWindow().getDecorView().setSystemUiVisibility(0);
        if(Build.VERSION.SDK_INT>=33)getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,this::onBackPressed);
    }
    @Override public void onBackPressed(){
        if(loaded==null){moveTaskToBack(true);return;}
        view.evaluateJavascript("window.qpeoBack ? window.qpeoBack() : false",result->{
            if(!"true".equals(result))moveTaskToBack(true);
        });
    }
    private void startRuntime() {
        if (QpeoService.started) return;
        startingUntil=android.os.SystemClock.uptimeMillis()+4500;
        status.setVisibility(android.view.View.GONE); launch.setVisibility(android.view.View.GONE);revealing=false;opening.setAlpha(1f);opening.setVisibility(android.view.View.VISIBLE);opening.invalidate();
        startForegroundService(new Intent(this,QpeoService.class));
    }
    private boolean navigate(Uri u) {
        if (loaded != null && u.toString().equals(loaded)) return false;
        if (("qpeo://copy-url".equals(u.toString()) || "qpeo://copy-key".equals(u.toString()) || "qpeo://copy-client-id".equals(u.toString()) || "qpeo://copy-client-secret".equals(u.toString())) && loaded != null) {
            boolean key=!"qpeo://copy-url".equals(u.toString());
            String kind="qpeo://copy-client-id".equals(u.toString())?"client_id":"qpeo://copy-client-secret".equals(u.toString())?"client_secret":key?"key":"url";
            try{
                String value=Python.getInstance().getModule("qpeo_android").callAttr("connection_value",kind).toString();
                ClipData clip=ClipData.newPlainText("Qpeo "+kind,value);
                if(key && Build.VERSION.SDK_INT>=33){
                    PersistableBundle extra=new PersistableBundle();extra.putBoolean(ClipDescription.EXTRA_IS_SENSITIVE,true);clip.getDescription().setExtras(extra);
                }
                ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(clip);
                Toast.makeText(this,key?"Key copied. Only paste in connector settings.":"MCP URL copied.",Toast.LENGTH_SHORT).show();
            }catch(Exception ex){Toast.makeText(this,"Connection is not ready.",Toast.LENGTH_SHORT).show();}
            return true;
        }
        if ("qpeo://account".equals(u.toString()) && loaded!=null) {
            try { startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://dashboard.ngrok.com/get-started/your-authtoken"))); }
            catch(ActivityNotFoundException ex){Toast.makeText(this,"Browser unavailable",Toast.LENGTH_LONG).show();}
            return true;
        }
        if ("qpeo://token".equals(u.toString()) && loaded!=null) {
            EditText input=new EditText(this);
            input.setHint("ngrok authtoken");
            input.setInputType(129);input.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
            input.setSaveEnabled(false);
            AlertDialog dialog=new AlertDialog.Builder(this,android.R.style.Theme_Material_Light_Dialog_Alert).setTitle("ngrok account")
                .setMessage("Paste your ngrok authtoken here. It stays encrypted on this device. Close your tunnel before changing accounts.")
                .setView(input).setPositiveButton("Save",null).setNegativeButton("Cancel",null)
                .setNeutralButton("Forget",null).create();
            dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
            dialog.show();
            dialog.getButton(-1).setOnClickListener(v->{
                String value=input.getText().toString().trim();
                if(!value.matches("[A-Za-z0-9._~-]{20,512}")){input.setError("Paste only the authtoken");return;}
                saveToken(value,dialog);
            });
            dialog.getButton(-3).setOnClickListener(v->saveToken("",dialog));
            return true;
        }
        if ("qpeo://scene-ready".equals(u.toString()) && loaded!=null){revealOpening();return true;}
        if ("qpeo://minimize".equals(u.toString()) && loaded!=null){moveTaskToBack(true);return true;}
        if ("qpeo://storage".equals(u.toString()) && loaded != null) { requestStorage(); return true; }
        if ("qpeo://export".equals(u.toString()) && loaded != null) {
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip").putExtra(Intent.EXTRA_TITLE,"qpeo-project.zip");
            startActivityForResult(i, EXPORT); return true;
        }
        boolean ai = "https".equals(u.getScheme()) && ("claude.ai".equals(u.getHost())||"chatgpt.com".equals(u.getHost())||"gemini.google.com".equals(u.getHost())) && u.getPort() == -1 && u.getUserInfo()==null;
        boolean preview = "http".equals(u.getScheme()) && "127.0.0.1".equals(u.getHost()) &&
            u.getPort() > 0 && u.getPath()!=null && u.getPath().matches("/[A-Za-z0-9_-]{30,80}/index\\.html") && u.getFragment()==null;
        if (ai || preview) {
            try { startActivity(new Intent(Intent.ACTION_VIEW,u).addCategory(Intent.CATEGORY_BROWSABLE)); }
            catch (ActivityNotFoundException ex) { Toast.makeText(this,"Browser unavailable",Toast.LENGTH_LONG).show(); }
        }
        return true;
    }
    private void saveToken(String value,AlertDialog dialog){
        try{
            Device.save(this,value);dialog.dismiss();
            view.evaluateJavascript("accountSaved(" + (!value.isEmpty()) + ")",null);
        }catch(Exception e){Toast.makeText(this,"Could not update Android Keystore",Toast.LENGTH_LONG).show();}
    }
    private void requestStorage() {
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION|Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
        try { startActivityForResult(i,PICK_FOLDER); }
        catch(ActivityNotFoundException ex){Toast.makeText(this,"Android folder picker unavailable.",Toast.LENGTH_LONG).show();}
    }
    @Override protected void onResume() { super.onResume(); view.onResume(); view.resumeTimers(); ui.removeCallbacks(refresh); ui.post(refresh); }
    @Override protected void onPause() { ui.removeCallbacks(refresh); view.onPause(); view.pauseTimers(); super.onPause(); }
    @Override protected void onDestroy() { opening.animate().cancel();ui.removeCallbacks(refresh); view.destroy(); io.shutdown(); super.onDestroy(); }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request,result,data);
        if(request==PICK_FOLDER && result==RESULT_OK && data!=null && data.getData()!=null){
            Uri tree=data.getData();
            try{
                if(!"com.android.externalstorage.documents".equals(tree.getAuthority()))throw new IllegalArgumentException("Pilih folder penyimpanan HP, bukan cloud.");
                String treeId=DocumentsContract.getTreeDocumentId(tree);
                if(treeId.endsWith(":")||treeId.matches("(?i)^[^:]+:Android(?:/.*)?$"))throw new IllegalArgumentException("Pilih folder proyek tertentu.");
                int flags=data.getFlags()&(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                if(flags!=(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION))throw new SecurityException("Izin baca/tulis folder diperlukan.");
                getContentResolver().takePersistableUriPermission(tree,flags);
                io.execute(()->{
                    try{
                        String json=Python.getInstance().getModule("qpeo_android").callAttr("select_tree",tree.toString()).toString();
                        JSONObject selected=new JSONObject(json);
                        String js="androidStorageReady("+JSONObject.quote(selected.getString("path"))+","+JSONObject.quote(selected.getString("label"))+")";
                        runOnUiThread(()->{if(loaded!=null)view.evaluateJavascript(js,null);});
                    }catch(Exception ex){runOnUiThread(()->{Toast.makeText(this,"Choose a local project folder.",Toast.LENGTH_LONG).show();});}
                });
            }catch(Exception ex){Toast.makeText(this,"Choose a local folder with read and write access.",Toast.LENGTH_LONG).show();}
            return;
        }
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
                runOnUiThread(() -> Toast.makeText(this,"Project exported",Toast.LENGTH_LONG).show());
            } catch (Exception ex) {
                runOnUiThread(() -> Toast.makeText(this,"Save the project first or choose another location.",Toast.LENGTH_LONG).show());
            } finally { if (zip!=null) zip.delete(); }
        });
    }
}
