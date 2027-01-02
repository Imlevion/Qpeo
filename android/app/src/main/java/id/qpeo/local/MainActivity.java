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
    private CoastOpening opening;
    private long startingUntil;
    private final Runnable openingTimeout=()->{if(this.loaded!=null)revealOpening();};
    private void revealOpening(){ui.removeCallbacks(openingTimeout);opening.reveal();}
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
                ui.removeCallbacks(openingTimeout);ui.postDelayed(openingTimeout,14000);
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
        FrameLayout root = new FrameLayout(this); root.setBackgroundColor(Color.rgb(255,246,220));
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
        settings.setTextZoom(Math.round(getResources().getConfiguration().fontScale*100));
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
            @Override public void onPageStarted(WebView w,String url,android.graphics.Bitmap favicon) {
                // Main frame only. A preferences reload leaves the local service and tunnel intact.
                if(loaded!=null && Uri.parse(loaded).buildUpon().fragment(null).build().equals(Uri.parse(url).buildUpon().fragment(null).build())){
                    if(opening.getVisibility()!=android.view.View.VISIBLE) opening.reset();
                    ui.removeCallbacks(openingTimeout);
                    ui.postDelayed(openingTimeout,14000);
                }
            }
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
        opening=new CoastOpening(this,()->{
            boolean muted=getSharedPreferences("studio",MODE_PRIVATE).getBoolean("muted",false);
            view.evaluateJavascript("window.enterStudio && window.enterStudio("+muted+")",null);
        });
        io.execute(opening::loadArt);
        root.setBackgroundColor(opening.paper);root.addView(opening,new FrameLayout.LayoutParams(-1,-1));setContentView(root);root.requestApplyInsets();
        getWindow().setStatusBarColor(opening.paper);getWindow().setNavigationBarColor(opening.paper);
        if(opening.paper==Color.parseColor("#171d3f"))getWindow().getDecorView().setSystemUiVisibility(0);
        if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED
                && !getPreferences(0).getBoolean("workflow_notifications_asked",false)){
            getPreferences(0).edit().putBoolean("workflow_notifications_asked",true).apply();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},9);
        }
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
        status.setVisibility(android.view.View.GONE); launch.setVisibility(android.view.View.GONE);opening.reset();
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
        if ("qpeo://copy-diagnostics".equals(u.toString()) && loaded!=null) {
            try{
                String value=Python.getInstance().getModule("qpeo_android").callAttr("diagnostics").toString();
                ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Qpeo safe diagnostics",value));
                Toast.makeText(this,words("App status copied","Status aplikasi disalin"),Toast.LENGTH_SHORT).show();
            }catch(Exception ex){Toast.makeText(this,words("Could not copy app status","Status aplikasi gagal disalin"),Toast.LENGTH_LONG).show();}
            return true;
        }
        if ("qpeo://native-managed".equals(u.toString()) && loaded!=null) {openManagedRuntime();return true;}
        if ("qpeo://native-config".equals(u.toString()) && loaded!=null) {showNativeConfig();return true;}
        if ("qpeo://runtime-config".equals(u.toString()) && loaded!=null) {
            showRuntimeConfig();return true;
        }
        if ("qpeo://visual-preview".equals(u.toString()) && loaded!=null) {
            startActivity(new Intent(this,PreviewActivity.class));return true;
        }
        if (loaded!=null && "qpeo://open-provider-app".equals(u.toString())) {
            try { openProviderApp(Python.getInstance().getModule("qpeo_android").callAttr("connection_value","provider").toString()); }
            catch(Exception ex){Toast.makeText(this,"Choose an AI provider first.",Toast.LENGTH_LONG).show();}
            return true;
        }
        if (loaded!=null && ("qpeo://open-project".equals(u.toString()) || "qpeo://copy-project".equals(u.toString()) || "qpeo://open-project-web".equals(u.toString()))) {
            try {
                JSONObject data=new JSONObject(Python.getInstance().getModule("qpeo_android").callAttr("project_handoff").toString());
                String provider=data.getString("provider"),prompt=data.getString("prompt");
                if(data.has("tag")){
                    if(NativeChat.live==null){
                        new AlertDialog.Builder(this).setTitle("Qpeo Native Chat")
                            .setMessage("Aktifkan Qpeo Native Chat di Aksesibilitas. Kembali dan pilih Lanjut di aplikasi AI. Akses ini dapat membaca layar. Perintah dan hasil dikirim otomatis hingga Stop.")
                            .setNegativeButton("Batal",null)
                            .setPositiveButton("Aksesibilitas",(dialog,id)->startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS))).show();
                        return true;
                    }
                    NativeChat.live.arm(provider,data.getString("tag"));
                }
                ClipboardManager clipboard=(ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                ClipData clip=ClipData.newPlainText("Qpeo project prompt",prompt);
                if(Build.VERSION.SDK_INT>=33){
                    PersistableBundle extras=new PersistableBundle();
                    extras.putBoolean(ClipDescription.EXTRA_IS_SENSITIVE,true);
                    clip.getDescription().setExtras(extras);
                }
                clipboard.setPrimaryClip(clip);
                Toast.makeText(this,data.has("tag")?"Tempel prompt di chat aplikasi AI. Tidak perlu MCP.":"Project prompt copied. Paste in your existing or a new chat with Qpeo enabled.",Toast.LENGTH_LONG).show();
                if ("qpeo://open-project-web".equals(u.toString())) {
                    String url=ProviderDestination.webChat(provider);
                    if(url!=null)openBrowser(Uri.parse(url));
                } else if("qpeo://open-project".equals(u.toString()) && ProviderDestination.appPackage(provider)!=null) {
                    openProviderApp(provider);
                }
            }catch(ActivityNotFoundException ex){Toast.makeText(this,"Prompt copied. Open your AI app manually.",Toast.LENGTH_LONG).show();}
            catch(Exception ex){Toast.makeText(this,"Activate your project before opening AI.",Toast.LENGTH_LONG).show();}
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
            android.app.Dialog dialog=new android.app.Dialog(this);
            dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
            android.view.Window window=dialog.getWindow();
            window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            window.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            ScrollView scroll=new ScrollView(this);
            LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);
            int pad=StudioStyle.dp(card,20);card.setPadding(pad,pad,pad,pad);
            card.setBackground(StudioStyle.paper(card,StudioStyle.CREAM,0,24));scroll.addView(card);
            TextView title=new TextView(this);title.setText("ngrok token");title.setTextColor(StudioStyle.INK);
            title.setTextSize(24);title.setTypeface(null,android.graphics.Typeface.BOLD);card.addView(title);
            TextView note=new TextView(this);note.setText("Encrypted on this device. Stop the tunnel before changing accounts.");
            note.setTextColor(0xff486263);note.setTextSize(15);note.setPadding(0,pad/2,0,pad);card.addView(note);
            input.setTextColor(StudioStyle.INK);input.setHintTextColor(0xff627574);input.setTextSize(16);input.setSingleLine(true);
            input.setBackground(StudioStyle.paper(input,Color.WHITE,0xff96bcaf,14));input.setPadding(pad,pad*3/4,pad,pad*3/4);card.addView(input);
            LinearLayout row=new LinearLayout(this);row.setPadding(0,pad,0,pad);
            Button cancel=new Button(this),save=new Button(this),forget=new Button(this);
            cancel.setText("Cancel");save.setText("Save token");forget.setText("Forget saved token");
            StudioStyle.action(cancel,StudioStyle.MINT);StudioStyle.action(save,StudioStyle.GOLD);StudioStyle.action(forget,StudioStyle.CREAM);
            forget.setTextColor(0xff9e402f);
            LinearLayout.LayoutParams left=new LinearLayout.LayoutParams(0,-2,1);left.rightMargin=StudioStyle.dp(card,12);
            row.addView(cancel,left);row.addView(save,new LinearLayout.LayoutParams(0,-2,1.3f));card.addView(row);card.addView(forget);
            dialog.setContentView(scroll);dialog.show();
            window.setLayout(Math.min(StudioStyle.dp(card,440),getResources().getDisplayMetrics().widthPixels-2*pad),-2);
            cancel.setOnClickListener(v->dialog.dismiss());
            save.setOnClickListener(v->{
                String value=input.getText().toString().trim();
                if(!value.matches("[A-Za-z0-9._~-]{20,512}")){input.setError("Paste only the authtoken");return;}
                saveToken(value,dialog);
            });
            forget.setOnClickListener(v->{
                if(!Boolean.TRUE.equals(forget.getTag())){forget.setTag(true);forget.setText("Tap again to forget");return;}
                saveToken("",dialog);
            });
            return true;
        }
        if (loaded!=null && ("qpeo://sound-off".equals(u.toString()) || "qpeo://sound-on".equals(u.toString()))){
            getSharedPreferences("studio",MODE_PRIVATE).edit().putBoolean("muted","qpeo://sound-off".equals(u.toString())).apply();
            return true;
        }
        if ("qpeo://scene-ready".equals(u.toString()) && loaded!=null){
            boolean muted=getSharedPreferences("studio",MODE_PRIVATE).getBoolean("muted",false);
            view.evaluateJavascript("window.syncStudioSound && window.syncStudioSound("+muted+")",null);
            revealOpening();return true;
        }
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
            try { if(ai)openBrowser(u);else startActivity(new Intent(Intent.ACTION_VIEW,u).addCategory(Intent.CATEGORY_BROWSABLE)); }
            catch (ActivityNotFoundException ex) { Toast.makeText(this,"Browser unavailable",Toast.LENGTH_LONG).show(); }
        }
        return true;
    }
    private void openProviderApp(String provider) {
        String pkg=ProviderDestination.appPackage(provider);
        if(pkg==null){Toast.makeText(this,"Open your MCP client manually.",Toast.LENGTH_LONG).show();return;}
        Intent i=getPackageManager().getLaunchIntentForPackage(pkg);
        if(i!=null){
            try {startActivity(i);return;}catch(ActivityNotFoundException | SecurityException ignored){}
        }
        // Do not silently open a browser or override the clipboard.
        Toast.makeText(this,"AI app unavailable. Open it manually or use the web option.",Toast.LENGTH_LONG).show();
    }
    private void openBrowser(Uri uri) {
        Intent target=new Intent(Intent.ACTION_VIEW,uri).addCategory(Intent.CATEGORY_BROWSABLE);
        Intent generic=new Intent(Intent.ACTION_VIEW,Uri.parse("https://example.com")).addCategory(Intent.CATEGORY_BROWSABLE);
        android.content.pm.ResolveInfo browser=getPackageManager().resolveActivity(generic,PackageManager.MATCH_DEFAULT_ONLY);
        if(browser!=null && browser.activityInfo!=null && !"android".equals(browser.activityInfo.packageName)
                && !ProviderDestination.isAiPackage(browser.activityInfo.packageName)){
            target.setPackage(browser.activityInfo.packageName);
            try{startActivity(target);return;}catch(ActivityNotFoundException ignored){target.setPackage(null);}
        }
        startActivity(Intent.createChooser(target,"Choose browser"));
    }
    private static final int MANAGED_RUNTIME=6401;
    private boolean managedRuntimeTrusted(){
        try{
            return getPackageManager().checkSignatures(getPackageName(),"id.qpeo.runtime")==android.content.pm.PackageManager.SIGNATURE_MATCH
                &&getPackageManager().getApplicationInfo("id.qpeo.runtime",0).uid!=android.os.Process.myUid();
        }catch(Exception e){return false;}
    }
    private boolean indonesian(){
        try{return "id".equals(Python.getInstance().getModule("qpeo_android").callAttr("preferences").callAttr("get","language").toString());}
        catch(Exception ignored){return false;}
    }
    private String words(String en,String id){return indonesian()?id:en;}
    private void openManagedRuntime(){
        if(!managedRuntimeTrusted()){Toast.makeText(this,words("Install the matching Qpeo Runtime APK first. You can skip this for basic Python and JavaScript.","Pasang APK Qpeo Runtime yang sesuai dulu. Untuk Python dasar dan JavaScript, lewati saja."),Toast.LENGTH_LONG).show();return;}
        Intent i=new Intent().setClassName("id.qpeo.runtime","id.qpeo.runtime.SetupActivity").putExtra("idLanguage",indonesian());
        try{startActivityForResult(i,MANAGED_RUNTIME);}
        catch(Exception e){Toast.makeText(this,"Could not open trusted runtime extension.",Toast.LENGTH_LONG).show();}
    }
    private void showNativeConfig(){showConnection(false);}
    private void showRuntimeConfig(){showConnection(true);}
    private void showConnection(boolean cloud){
        Dialog dialog=new Dialog(this);
        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        android.view.Window w=dialog.getWindow();
        w.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        w.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        ScrollView scroll=new ScrollView(this);
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);
        int pad=StudioStyle.dp(card,20);card.setPadding(pad,pad,pad,pad);
        card.setBackground(StudioStyle.paper(card,StudioStyle.CREAM,0,24));scroll.addView(card);
        TextView title=new TextView(this);title.setText(cloud?words("Cloud server","Server cloud"):words("Link Termux","Hubungkan Termux"));
        title.setTextSize(23);title.setTextColor(StudioStyle.INK);title.setTypeface(null,1);card.addView(title);
        TextView note=new TextView(this);note.setTextSize(15);note.setTextColor(0xff415f61);note.setPadding(0,pad/2,0,pad);
        note.setText(cloud?words("Only for your own Qpeo Modal server. Uploads need separate approval per project and may cost money.","Khusus server Qpeo Modal milikmu. Unggahan perlu izin per proyek dan bisa berbayar."):
        words("Using Qpeo Runtime? Skip this. Otherwise paste the key shown by Qpeo in Termux. Code can access files and networks available to Termux.","Pakai Qpeo Runtime? Lewati ini. Jika pakai Termux, tempel kunci dari Qpeo di Termux. Kode dapat mengakses file dan jaringan Termux."));card.addView(note);
        EditText endpoint=new EditText(this),secret=new EditText(this);
        endpoint.setHint("https://…modal.run");secret.setHint(words("Access key","Kunci akses"));
        for(EditText field:new EditText[]{endpoint,secret}){
            if(field==endpoint&&!cloud)continue;
            field.setSingleLine(true);field.setInputType(field==secret?129:17);field.setSaveEnabled(false);
            field.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
            field.setBackground(StudioStyle.paper(field,Color.WHITE,0xff96bcaf,14));field.setTextColor(StudioStyle.INK);field.setHintTextColor(0xff627574);field.setTextSize(16);
            field.setPadding(pad,pad*3/4,pad,pad*3/4);card.addView(field);((LinearLayout.LayoutParams)field.getLayoutParams()).bottomMargin=pad/2;
        }
        Button save=new Button(this),cancel=new Button(this),remove=new Button(this);
        save.setText(words("Save connection","Simpan koneksi"));cancel.setText(words("Cancel","Batal"));remove.setText(words("Forget saved key","Hapus kunci tersimpan"));
        for(Button action:new Button[]{save,cancel,remove}){
            StudioStyle.action(action,action==save?StudioStyle.GOLD:action==cancel?StudioStyle.MINT:StudioStyle.CREAM);
            card.addView(action);((LinearLayout.LayoutParams)action.getLayoutParams()).topMargin=pad/2;
        }
        remove.setTextColor(0xff923e31);cancel.setOnClickListener(v->dialog.dismiss());
        save.setOnClickListener(v->{
            String value=secret.getText().toString().trim();
            if(value.isEmpty()||(cloud&&endpoint.getText().toString().trim().isEmpty())){secret.setError(words("Complete the fields","Lengkapi isian"));return;}
            if(cloud)saveRuntime(endpoint.getText().toString().trim(),value,dialog);else saveNative(value,dialog);
        });
        remove.setOnClickListener(v->{
            if(remove.getTag()==null){remove.setTag(true);remove.setText(words("Tap again to forget","Ketuk lagi untuk menghapus"));return;}
            if(cloud)saveRuntime("","",dialog);else saveNative("",dialog);
        });
        dialog.setContentView(scroll);dialog.show();w.setLayout(Math.min(StudioStyle.dp(card,440),getResources().getDisplayMetrics().widthPixels-2*pad),-2);
    }
    private void saveNative(String key,Dialog dialog){
        try{Python.getInstance().getModule("qpeo_android").callAttr("save_native_config",key);dialog.dismiss();view.evaluateJavascript("refresh()",null);}
        catch(Exception e){Toast.makeText(this,"Check pairing key and finish active project first.",Toast.LENGTH_LONG).show();}
    }
    private void saveRuntime(String url,String key,Dialog dialog){
        try{
            Python.getInstance().getModule("qpeo_android").callAttr("save_runtime_config",url,key);
            dialog.dismiss();view.evaluateJavascript("refresh()",null);
        }catch(Exception e){Toast.makeText(this,"Check runner URL/key and finish any active project first.",Toast.LENGTH_LONG).show();}
    }
    private void saveToken(String value,android.app.Dialog dialog){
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
    @Override protected void onResume() { super.onResume(); view.getSettings().setTextZoom(Math.round(getResources().getConfiguration().fontScale*100)); view.onResume(); if(loaded!=null)view.evaluateJavascript("refresh()",null); ui.removeCallbacks(refresh); ui.post(refresh); }
    @Override protected void onPause() { ui.removeCallbacks(refresh); view.onPause(); super.onPause(); }
    @Override protected void onDestroy() { ui.removeCallbacks(refresh); ui.removeCallbacks(openingTimeout); view.destroy(); io.shutdown(); super.onDestroy(); }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request,result,data);
        if(request==MANAGED_RUNTIME){
            if(result==RESULT_OK&&data!=null&&managedRuntimeTrusted()){
                try{
                    String key=data.getStringExtra("pairing");
                    if(key==null||!key.matches("[A-Za-z0-9_-]{43}"))throw new SecurityException();
                    Python.getInstance().getModule("qpeo_android").callAttr("save_native_config",key,true);
                    Toast.makeText(this,"Runtime connected. Enable Linux in the project.",Toast.LENGTH_LONG).show();
                    view.evaluateJavascript("refresh()",null);
                }catch(Exception e){Toast.makeText(this,"Finish pending jobs and turn off Linux before reconnecting.",Toast.LENGTH_LONG).show();}
            }
            return;
        }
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
